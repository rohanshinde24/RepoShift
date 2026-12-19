import logging
import multiprocessing
import os
import threading
import time
import uuid

from .analysis import compiler, targeted_context
from .core import (
    RETRY_FAMILY,
    ROOT,
    apply_patch,
    atomic_json,
    check,
    git,
    prepare_source,
    probe_path,
    profile_materials,
    recipe,
    resolve_image,
    snapshot,
    tree,
    validate_source,
)
from .diagnostics import record_build_progress, typescript_build_diagnostics
from .engine import assert_compatible
from .migration import (
    analyze_repository,
    artifact_migration,
    build_receipt,
    compare_profile_builds,
    configuration_migration,
    migration_assertions,
    plan_migration,
    retry_verification_receipt,
)
from .planning import validate_plan
from .provider import local_model_identity, propose
from .regression import capture_probe, compare_probes
from .scoped_edits import FULL_FILE, MODE, ScopedProposal, policy_hash, validate_edit_mode
from .store import TASK_LEASE_MS, Store
from .transformations import deterministic_patch

logger = logging.getLogger(__name__)
RUN_DEADLINE_SECONDS = 900


def patch_changes_files(files: dict[str, str], patch: dict) -> bool:
    return any(files.get(edit["path"]) != edit["content"] for edit in patch["edits"])


def _require_retry_patch(files, manifest, patch):
    if patch != deterministic_patch(files, manifest) or not patch["edits"]:
        raise ValueError("Retry API patch differs from the trusted source and dependency edits")


def _retry_checkpoint_patch(saved, tasks, before, manifest):
    if not isinstance(saved, list) or len(saved) > 1 or len(tasks) != 1:
        raise ValueError("Invalid or duplicate Retry API checkpoint patch")
    if not saved:
        return None
    item = saved[0]
    if not isinstance(item, dict) or set(item) != {"task", "patch"} or item["task"] != tasks[0]["id"]:
        raise ValueError("Retry API checkpoint patch does not own the frozen task")
    _require_retry_patch(before, manifest, item["patch"])
    return item["patch"]


def _publication_review(run, publication, retry_profile):
    checkpoint = run["checkpoint"]
    expected = {
        "runId": str(run["id"]),
        "targetTree": publication["targetTree"],
        "implementationHash": checkpoint["implementationHash"],
        "profileHash": checkpoint["profileHash"],
        "decision": "approved",
    }
    if retry_profile:
        expected.update(
            sourceCommit=publication["baseCommit"],
            planHash=checkpoint["planHash"],
            capabilityHash=checkpoint["capabilityHash"],
        )
    return expected


def implementation_identity() -> str:
    """Fingerprint engine/helper code, built output and declared dependency inputs."""
    return snapshot(
        {
            **{
                name: (ROOT / name).read_text()
                for name in ("package.json", "package-lock.json", "pyproject.toml", "requirements-dev.lock")
            },
            **{
                f"{directory}/{name}": content
                for directory in ("reposhift", "src", "dist")
                for name, content in tree(ROOT / directory).items()
            },
        }
    )


def _heartbeat(stop: threading.Event, interval: float, action, errors: list):
    last_renewal = time.monotonic()
    while not stop.wait(interval):
        try:
            action()
        except Exception as exc:
            if isinstance(exc, RuntimeError) or time.monotonic() - last_renewal >= 50:
                errors.append(exc)
                stop.set()
                return
            logger.warning("Run heartbeat temporarily unavailable: %s", exc)
        else:
            last_renewal = time.monotonic()


def _task_heartbeat(stop, store, task, errors, lease_ms=TASK_LEASE_MS, interval=3.0, retry_interval=1.0):
    last_renewal = time.monotonic()
    delay = interval
    while not stop.wait(delay):
        try:
            store.heartbeat_task(task, lease_ms=lease_ms)
        except Exception as exc:
            if stop.is_set():
                return
            elapsed = time.monotonic() - last_renewal
            logger.warning(
                "Task heartbeat failed for %s/%s fence %s after %.1fs: %s",
                task["run_id"],
                task["id"],
                task["fence"],
                elapsed,
                exc,
            )
            if isinstance(exc, RuntimeError) or elapsed >= lease_ms / 1000 - interval:
                errors.append(exc)
                stop.set()
                return
            delay = retry_interval
        else:
            last_renewal = time.monotonic()
            delay = interval


def task_worker(run_id: str, stop):
    store = Store()
    owner = f"{os.getpid()}:{uuid.uuid4()}"
    while not stop.is_set():
        run = store.get(run_id)
        if not run or run["state"] in {"COMPLETE", "FAILED", "CANCELLED"} or run["cancel_requested"]:
            return
        assert_compatible(run)
        task = store.claim_task(run_id, owner)
        if not task:
            time.sleep(0.5)
            continue
        heartbeat_stop = threading.Event()
        errors = []
        heartbeat = threading.Thread(
            target=_task_heartbeat,
            args=(heartbeat_stop, store, task, errors),
            daemon=True,
        )
        heartbeat.start()
        patch = None
        provenance = None
        error = None
        try:
            if task["payload"].get("kind") == "read-only-reasoning":
                from .reasoning import azure_reasoning_step

                if run["input"].get("mode") != "planning":
                    raise ValueError("Reasoning task requires a read-only planning run")
                if task["attempts"] != 1:
                    raise ValueError("Interrupted reasoning request must be inspected, never blindly retried")

                def reasoning_guard(errors=errors, heartbeat_stop=heartbeat_stop):
                    if errors or heartbeat_stop.is_set() or stop.is_set():
                        raise RuntimeError("Task lease lost or cancelled")

                proposal = azure_reasoning_step(
                    store, run, task, task["payload"]["messages"], reasoning_guard
                )
            else:
                if run["input"].get("mode") == "planning":
                    raise ValueError("Planning runs cannot dispatch mutation tasks")
                proposal = propose(store, run, task)
            if isinstance(proposal, ScopedProposal):
                patch, provenance = proposal.patch, proposal.provenance
            else:
                patch = proposal
            if errors or heartbeat_stop.is_set() or stop.is_set():
                raise RuntimeError("Task lease lost or cancelled")
        except Exception as exc:
            error = str(exc)[:2000]
        finally:
            heartbeat_stop.set()
            heartbeat.join(timeout=1)
        try:
            if provenance is not None and error is None:
                store.finish_task(task, patch, provenance=provenance)
            else:
                store.finish_task(task, patch if error is None else None, error=error)
        except Exception:
            pass


class WorkerPool:
    def __init__(self, run_id: str, count: int):
        self.context = multiprocessing.get_context("spawn")
        self.stop_event = self.context.Event()
        self.run_id = run_id
        self.workers = []
        self.restarts = 0
        for _ in range(count):
            self._launch()

    def _launch(self):
        process = self.context.Process(target=task_worker, args=(self.run_id, self.stop_event))
        process.start()
        self.workers.append(process)

    def check(self):
        for process in list(self.workers):
            if not process.is_alive():
                process.join(timeout=0)
                self.workers.remove(process)
                if self.restarts < 6:
                    self.restarts += 1
                    self._launch()
        if not self.workers:
            raise RuntimeError("Worker pool exhausted")

    def close(self):
        self.stop_event.set()
        for process in self.workers:
            process.join(timeout=3)
            if process.is_alive():
                process.terminate()
                process.join(timeout=2)
            if process.is_alive():
                process.kill()
                process.join(timeout=1)
        self.workers.clear()


def execute(store: Store, run: dict):
    assert_compatible(run)
    assert_compatible(store.get(run["id"]))
    run["error"] = None
    base_dir = ROOT / ".runs" / str(run["id"]) / f"attempt-{run['fence']}"
    checkout = base_dir / "checkout"
    checkout.mkdir(parents=True, exist_ok=True)
    deadline = None
    stopped = threading.Event()
    heartbeat_errors = []
    lease_renewed = [time.monotonic()]
    pool = None

    def beat():
        if store.heartbeat(run):
            raise RuntimeError("Cancelled")
        lease_renewed[0] = time.monotonic()

    heartbeat = threading.Thread(target=_heartbeat, args=(stopped, 1.0, beat, heartbeat_errors), daemon=True)
    heartbeat.start()

    def guard():
        if heartbeat_errors:
            raise heartbeat_errors[0]
        if deadline is None or time.monotonic() > deadline:
            raise TimeoutError("Run deadline exceeded")
        if run["cancel_requested"]:
            raise RuntimeError("Cancelled")
        if time.monotonic() - lease_renewed[0] > 55:
            raise RuntimeError("Run lease renewal timed out")

    def transition(state, detail=None):
        guard()
        store.save(run, state, detail)

    def queued_patch(task_id, files, allowed, context=None, diagnostics=None, original=None):
        store.enqueue(
            run,
            task_id,
            {
                "recipe": manifest["id"],
                "files": files,
                "allowed": allowed,
                "context": context,
                "diagnostics": diagnostics,
                "original": original,
            },
        )
        while True:
            guard()
            pool.check()
            pending = store.task(run["id"], task_id, guard=guard)
            if pending["run_fence"] != run["fence"]:
                raise RuntimeError("Task belongs to stale coordinator")
            if pending["state"] == "FAILED":
                raise RuntimeError(pending["error"] or "Task failed")
            if pending["state"] == "SUCCEEDED" and pending["result"] is not None:
                return pending["result"]
            time.sleep(0.1)

    def accept_repair(repair_id, patch, allowed):
        repair_dir = base_dir / repair_id
        git(checkout, "worktree", "add", "--detach", str(repair_dir), "HEAD")
        apply_patch(repair_dir, patch, allowed, manifest.get("allowedNewFiles", []))
        run["checkpoint"]["patches"].append({"task": repair_id, "patch": patch})
        store.save(run, "REPAIR")
        apply_patch(checkout, patch, allowed, manifest.get("allowedNewFiles", []))
        git(checkout, "add", ".")
        git(checkout, "commit", "--allow-empty", "-m", "Repair")
        store.artifact(run, "graph", analyze_repository(checkout, manifest))

    def measured_probe(name):
        started = time.monotonic_ns()
        try:
            return capture_probe(checkout, manifest["id"], image, guard=guard)
        finally:
            store.artifact(run, name, {"durationMs": (time.monotonic_ns() - started) // 1_000_000})

    def deliver(publication):
        from .github import ManualReviewRequired, publish

        if not run["checkpoint"].get("verification", {}).get("passed"):
            raise ValueError("Publication requires a verified checkpoint")
        transition("PUBLISH")
        store.one(
            "INSERT INTO publish_outbox(run_id,branch) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING run_id",
            (run["id"], f"reposhift/{run['id']}"),
        )
        if run["input"]["provider"] == "azure" or retry_profile:
            review = run["checkpoint"].get("publicationReview", {})
            expected = _publication_review(run, publication, retry_profile)
            if review != expected:
                raise ManualReviewRequired(
                    "Manual review of the exact verified tree is required before publication"
                )

        def publication_guard():
            guard()
            beat()

        receipt = publish(str(run["id"]), run["input"]["recipe"], publication, guard=publication_guard)
        url = receipt["url"]
        # Retain a known remote effect even if cancellation raced with its response.
        store.one("UPDATE publish_outbox SET pr_url=%s WHERE run_id=%s RETURNING run_id", (url, run["id"]))
        store.artifact(run, "pull_request", url)
        store.artifact(run, "publication_receipt", receipt)
        run["checkpoint"]["publishedCommit"] = receipt["head"]

    def write_report():
        latest = store.get(run["id"])
        atomic_json(
            ROOT / ".runs" / str(run["id"]) / "report.json",
            {"run": latest, "artifacts": store.artifacts(run["id"]), "events": store.events(run["id"])},
        )
        return latest

    try:
        age = store.one(
            "SELECT EXTRACT(EPOCH FROM clock_timestamp() - created_at) AS seconds FROM runs WHERE id=%s",
            (run["id"],),
        )["seconds"]
        deadline = time.monotonic() + max(0, RUN_DEADLINE_SECONDS - max(0, float(age)))
        if run["input"]["provider"] == "azure" and os.getenv("REPOSHIFT_ALLOW_PAID") != "1":
            raise RuntimeError("Paid model calls are disabled")
        guard()
        if run["input"].get("mode") == "planning":
            from .reasoning import execute_planning

            pool = WorkerPool(run["id"], 1)
            execute_planning(store, run, guard, transition, implementation_identity(), pool)
            return write_report()
        if run["input"].get("mode") == "planned-delivery":
            from .planned_delivery import execute_delivery

            execute_delivery(store, run, guard, transition, implementation_identity())
            return write_report()
        if run["input"].get("mode") == "planned-execution":
            from .planned_execution import execute_saved_plan

            execute_saved_plan(store, run, guard, transition, implementation_identity(), base_dir)
            return write_report()
        manifest = recipe(run["input"]["recipe"])
        retry_profile = manifest.get("family") == RETRY_FAMILY
        if retry_profile:
            validate_source(run["input"])
            saved_capability = run["checkpoint"].get("capabilityHash")
            if saved_capability != manifest["capabilityHash"] and (
                saved_capability is not None or run["checkpoint"]["patches"] or run["state"] == "PUBLISH"
            ):
                raise ValueError("Retry API capability changed since the checkpoint")
            run["checkpoint"]["capabilityHash"] = manifest["capabilityHash"]
        if run["input"]["provider"] == "azure":
            from .azure_budget import validate_policy

            if manifest["id"] != "fdir-fs-promises":
                raise ValueError("This bounded Azure integration supports only the reviewed fdir migration")
            config = run["checkpoint"].get("modelConfig")
            if config is None:
                budget_id = os.getenv("REPOSHIFT_AZURE_BUDGET_ID")
                if not budget_id:
                    raise RuntimeError("Azure inference requires an enforced spend authorization")
                assigned = store.one("SELECT run_id FROM azure_budgets WHERE id=%s", (budget_id,))
                if not assigned or assigned["run_id"] != run["id"]:
                    raise ValueError(
                        "Azure authorization must be prebound to the intended run before dispatch"
                    )
                policy = store.bind_azure_budget(budget_id, run["id"])
                config = {
                    "azureBudgetId": budget_id,
                    "azurePolicy": policy,
                    "model": policy["deployment"],
                    "editMode": MODE,
                    "editScopePolicyHash": policy_hash(manifest["id"]),
                }
                run["checkpoint"]["modelConfig"] = config
            validate_policy(config.get("azurePolicy"))
            if config.get("editMode") != MODE or config.get("editScopePolicyHash") != policy_hash(
                manifest["id"]
            ):
                raise ValueError("Azure scoped configuration changed")
            if store.bind_azure_budget(config["azureBudgetId"], run["id"]) != config["azurePolicy"]:
                raise ValueError("Azure spend policy changed since the checkpoint")
        if run["input"]["provider"] == "ollama" and "modelConfig" not in run["checkpoint"]:
            config = {
                "model": os.getenv("REPOSHIFT_OLLAMA_MODEL", "qwen2.5:7b"),
                "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 4096},
                "requestTimeoutSeconds": manifest.get("localRequestTimeoutSeconds", 180),
            }
            mode = validate_edit_mode(manifest["id"], os.getenv("REPOSHIFT_MODEL_EDIT_MODE", FULL_FILE))
            config["editMode"] = mode
            if os.getenv("REPOSHIFT_INFERENCE_EXPERIMENT_ID"):
                config["inferenceExperimentId"] = os.environ["REPOSHIFT_INFERENCE_EXPERIMENT_ID"]
            if mode == MODE:
                config["editScopePolicyHash"] = policy_hash(manifest["id"])
            thinking = os.getenv("REPOSHIFT_OLLAMA_THINK")
            if thinking is not None:
                if thinking not in {"0", "1"}:
                    raise ValueError("REPOSHIFT_OLLAMA_THINK must be 0 or 1")
                config["think"] = thinking == "1"
            run["checkpoint"]["modelConfig"] = config
        if run["input"]["provider"] == "ollama":
            config = run["checkpoint"]["modelConfig"]
            mode = validate_edit_mode(manifest["id"], config.get("editMode", FULL_FILE))
            if mode == MODE and config.get("editScopePolicyHash") != policy_hash(manifest["id"]):
                raise ValueError("Expression scope policy changed since the checkpoint")
            if config.get("inferenceExperimentId"):
                assigned = store.one(
                    "SELECT experiment_id FROM inference_experiment_runs WHERE run_id=%s", (run["id"],)
                )
                if not assigned or str(assigned["experiment_id"]) != config["inferenceExperimentId"]:
                    raise ValueError(
                        "Inference experiment must be prebound to the intended run before dispatch"
                    )
            else:
                raise ValueError("Local inference requires a prebound inferenceExperimentId before dispatch")
        if run["input"]["provider"] in {"azure", "ollama"}:
            binding = store.one(
                "SELECT b.experiment_id,e.grant_id FROM inference_experiment_runs b "
                "JOIN inference_experiments e ON e.id=b.experiment_id WHERE b.run_id=%s",
                (run["id"],),
            )
            if binding:
                config = run["checkpoint"]["modelConfig"]
                expected = str(binding["experiment_id"])
                if config.get("inferenceExperimentId", expected) != expected:
                    raise ValueError("Inference experiment changed since the checkpoint")
                config.update(inferenceExperimentId=expected, inferenceGrantId=str(binding["grant_id"]))
                deadline = min(deadline, time.monotonic() + store.inference_deadline_seconds(run["id"]))
        current_implementation = implementation_identity()
        expected_implementation = run["checkpoint"].get("implementationHash")
        store.artifact(
            run,
            f"implementation-attempt-{run['fence']}",
            {
                "expected": expected_implementation,
                "actual": current_implementation,
                "compatible": expected_implementation in (None, current_implementation),
            },
        )
        if expected_implementation not in (None, current_implementation):
            raise ValueError("Implementation changed since the checkpoint; automatic resume refused")
        run["checkpoint"]["implementationHash"] = current_implementation
        if run["input"]["provider"] == "ollama":
            config = run["checkpoint"]["modelConfig"]
            model_digest = local_model_identity(config["model"])
            if config.get("modelDigest", model_digest) != model_digest:
                raise ValueError("Local model digest changed since the checkpoint")
            config["modelDigest"] = model_digest
        # Persist before image resolution, repository intake, workers or publication.
        # Even an interrupted first attempt must retain its actual implementation.
        store.save(run, run["state"])
        if manifest.get("kind") == "repository-profile":
            from .core import recipe_root

            materials = (
                profile_materials(manifest["id"]) if retry_profile else tree(recipe_root(manifest["id"]))
            )
            profile_hash = snapshot(materials)
            if run["checkpoint"].get("profileHash", profile_hash) != profile_hash:
                raise ValueError("Repository profile changed since the checkpoint")
            run["checkpoint"]["profileHash"] = profile_hash
        if run["state"] == "PUBLISH" and run["checkpoint"].get("publication"):
            deliver(run["checkpoint"]["publication"])
            transition("COMPLETE")
            return write_report()
        image = run["checkpoint"].get("image") or resolve_image(manifest["id"])
        run["checkpoint"]["image"] = image
        prepare_source(run["input"], manifest, checkout)
        if run["input"].get("repository"):
            run["checkpoint"]["sourceCommit"] = git(checkout, "rev-parse", "HEAD")
            run["checkpoint"]["sourceTree"] = git(checkout, "rev-parse", "HEAD^{tree}")
        before = tree(checkout)
        if migration_assertions(before, manifest):
            raise ValueError("Requested migration is already complete")
        if not (checkout / ".git").exists():
            git(checkout, "init", "-b", "main")
        else:
            git(checkout, "checkout", "-B", "main")
        git(checkout, "config", "user.name", "RepoShift")
        git(checkout, "config", "user.email", "reposhift@localhost")
        git(checkout, "add", ".")
        git(checkout, "commit", "--allow-empty", "-m", "Run source snapshot")
        base_sha = git(checkout, "rev-parse", "HEAD")
        store.artifact(
            run,
            "base",
            {
                "snapshot": snapshot(before),
                "sha": base_sha,
                "recipe": manifest["id"],
                "version": manifest["version"],
                "provider": run["input"]["provider"],
                "repository": run["input"].get("repository"),
                "sourceCommit": run["input"].get("baseRef"),
            },
        )
        transition("ANALYZE")
        if not run["checkpoint"]["patches"]:
            for phase in ("build", "visible"):
                baseline_phase = (
                    f"baseline-{phase}" if retry_profile and manifest["baselinePhases"] else phase
                )
                result = check(checkout, manifest["id"], baseline_phase, image, guard=guard)
                store.artifact(run, f"baseline-{phase}", result)
                if result["code"]:
                    raise RuntimeError("Baseline repository checks failed")
                if phase == "build" and artifact_migration(manifest):
                    run["checkpoint"]["baselineBuild"] = build_receipt(result, manifest)
        baseline_probe = None
        if probe_path(manifest["id"]) is not None:
            baseline_probe = measured_probe("probe-baseline")
            store.artifact(run, "regression-baseline", baseline_probe)
        graph = analyze_repository(checkout, manifest)
        store.artifact(run, "graph", graph)
        if not retry_profile:
            for saved in run["checkpoint"]["patches"]:
                patch = {**saved["patch"], "base_hash": snapshot(tree(checkout))}
                apply_patch(checkout, patch, manifest["allowedFiles"], manifest.get("allowedNewFiles", []))
            git(checkout, "add", ".")
            git(checkout, "commit", "--allow-empty", "-m", "Restore accepted checkpoint")
        transition("PLAN")
        proposed_tasks = (
            [{"id": "flat", "files": manifest["allowedFiles"], "dependsOn": []}]
            if run["input"].get("configuration") == "A"
            else plan_migration(graph, manifest)
        )
        plan_version = run["checkpoint"].get("planSchemaVersion", 1)
        if type(plan_version) is not int or plan_version != 1:
            raise ValueError("Unsupported checkpoint plan schema")
        contract = validate_plan(proposed_tasks, before, manifest, graph)
        plan_hash = contract.identity()
        if run["checkpoint"].get("planHash", plan_hash) != plan_hash:
            raise ValueError("Migration plan changed since the checkpoint")
        if run["checkpoint"]["patches"] and "planHash" not in run["checkpoint"]:
            raise ValueError("Accepted checkpoint has no frozen migration plan")
        tasks = [task.payload() for task in contract.tasks]
        if retry_profile:
            from .python_retry import CAPABILITY

            saved = _retry_checkpoint_patch(run["checkpoint"]["patches"], tasks, before, manifest)
            if saved is not None:
                apply_patch(checkout, saved, tasks[0]["files"])
                git(checkout, "add", ".")
                git(checkout, "commit", "-m", "Restore accepted checkpoint")
            store.artifact(
                run,
                "capability-v1",
                {
                    "capability": CAPABILITY,
                    "capabilityHash": manifest["capabilityHash"],
                    "planHash": plan_hash,
                },
            )
        run["checkpoint"].update(planHash=plan_hash, planSchemaVersion=1)
        store.artifact(run, "plan", proposed_tasks)
        store.artifact(run, "plan-v1", contract.as_dict())
        store.save(run, "PLAN", {"planHash": plan_hash, "planSchemaVersion": 1})
        transition("EXECUTE")
        completed = {
            item["task"] for item in run["checkpoint"]["patches"] if not item["task"].startswith("repair-")
        }
        worker_limit = 1 if run["input"].get("configuration") == "A" else 2
        worker_limit = min(worker_limit, manifest.get("workerLimit", 2))
        if run["input"]["provider"] == "ollama":
            worker_limit = min(worker_limit, manifest.get("localModelWorkers", 2))
        if run["input"]["provider"] == "azure":
            worker_limit = 1
        run["checkpoint"]["workerLimit"] = worker_limit
        pool = WorkerPool(str(run["id"]), worker_limit)
        while any(task["id"] not in completed for task in tasks):
            guard()
            ready = [
                task
                for task in tasks
                if task["id"] not in completed and all(dep in completed for dep in task["dependsOn"])
            ][:2]
            if not ready:
                raise RuntimeError("DAG cannot make progress")
            commit = git(checkout, "rev-parse", "HEAD")
            for task in ready:
                git(checkout, "worktree", "add", "--detach", str(base_dir / task["id"]), commit)
            # Workers can propose concurrently. Integration stays serial and fenced.
            outputs = []
            for task in ready:
                work = base_dir / task["id"]
                files = tree(work)
                context = (
                    files
                    if run["input"].get("configuration") == "A"
                    else targeted_context(graph, files, task["files"], manifest.get("contextFiles"))
                )
                store.enqueue(
                    run,
                    task["id"],
                    {
                        "recipe": manifest["id"],
                        "files": files,
                        "allowed": task["files"],
                        "context": context,
                    },
                )
                outputs.append((task, work, files))
            for task, work, files in outputs:
                patch = queued_patch(task["id"], files, task["files"])
                if retry_profile:
                    _require_retry_patch(files, manifest, patch)
                apply_patch(work, patch, task["files"], manifest.get("allowedNewFiles", []))
                current = tree(checkout)
                if any(current.get(edit["path"]) != files.get(edit["path"]) for edit in patch["edits"]):
                    raise RuntimeError("Integration conflict")
                current_hash = snapshot(current)
                if retry_profile and current_hash != patch["base_hash"]:
                    raise ValueError("Retry API patch no longer matches the original source base")
                run["checkpoint"]["patches"].append({"task": task["id"], "patch": patch})
                store.save(run, "EXECUTE", {"task": task["id"]})
                apply_patch(
                    checkout,
                    patch if retry_profile else {**patch, "base_hash": current_hash},
                    task["files"],
                    manifest.get("allowedNewFiles", []),
                )
                git(checkout, "add", ".")
                git(checkout, "commit", "--allow-empty", "-m", task["id"])
                completed.add(task["id"])
        while True:
            transition("BUILD")
            build = check(checkout, manifest["id"], "build", image, guard=guard)
            store.artifact(run, f"build-{run['checkpoint']['repairs']}", build)
            diagnostics = (
                typescript_build_diagnostics(build["output"]) if build["code"] and not retry_profile else None
            )
            if diagnostics is not None:
                store.artifact(run, f"build-diagnostics-{run['checkpoint']['repairs']}", diagnostics)
            record_build_progress(run["checkpoint"], diagnostics, build["code"] != 0)
            integrity = {"passed": True, "diagnostic": ""}
            if build["code"] == 0 and artifact_migration(manifest):
                integrity = compare_profile_builds(
                    run["checkpoint"]["baselineBuild"], build, tree(checkout), manifest
                )
                stage = "artifact-integrity" if retry_profile else "packaging"
                store.artifact(run, f"{stage}-{run['checkpoint']['repairs']}", integrity)
            visible = {"code": 1, "output": ""}
            migration = False
            regression = {"passed": None if baseline_probe is None else True, "cases": 0, "diagnostic": ""}
            if build["code"] == 0 and integrity["passed"]:
                transition("TEST")
                visible = check(checkout, manifest["id"], "visible", image, guard=guard)
                store.artifact(run, f"visible-{run['checkpoint']['repairs']}", visible)
                if visible["code"] == 0:
                    migration = migration_assertions(tree(checkout), manifest)
                    store.artifact(run, f"migration-{run['checkpoint']['repairs']}", {"passed": migration})
                    if migration and baseline_probe is not None:
                        try:
                            regression = compare_probes(
                                baseline_probe,
                                measured_probe(f"probe-{run['checkpoint']['repairs']}"),
                            )
                        except (RuntimeError, ValueError) as exc:
                            regression = {
                                "passed": False,
                                "cases": len(baseline_probe),
                                "diagnostic": str(exc)[-2000:],
                            }
                        store.artifact(run, f"regression-{run['checkpoint']['repairs']}", regression)
            if (
                build["code"] == 0
                and visible["code"] == 0
                and migration
                and integrity["passed"]
                and regression["passed"] is not False
            ):
                break
            if run["checkpoint"]["repairs"] >= manifest.get(
                "repairLimit", 3 if run["input"].get("configuration", "C") in {"A", "C"} else 0
            ):
                raise RuntimeError("Repair budget exhausted")
            run["checkpoint"]["repairs"] += 1
            transition("REPAIR")
            repair_id = f"repair-{run['checkpoint']['repairs']}"
            files = tree(checkout)
            if regression["passed"] is False:
                deterministic_edit = compiler(
                    "repair-fallback-catch", before=before, after=files, allowed=manifest["allowedFiles"]
                )
                tool_kind = "rethrow-single-fallback-catch"
                if deterministic_edit is None and regression.get("failureKind") == "error-change":
                    deterministic_edit = compiler(
                        "repair-error-wrapper", before=before, after=files, allowed=manifest["allowedFiles"]
                    )
                    tool_kind = "rethrow-single-error-wrapper"
                if deterministic_edit is not None:
                    patch = {"base_hash": snapshot(files), "edits": [deterministic_edit]}
                    store.artifact(
                        run,
                        f"repair-tool-{run['checkpoint']['repairs']}",
                        {"kind": tool_kind, "file": deterministic_edit["path"]},
                    )
                    accept_repair(repair_id, patch, [deterministic_edit["path"]])
                    continue
            repair_allowed = manifest["allowedFiles"]
            repair_context = (
                targeted_context(graph, files, repair_allowed, manifest.get("contextFiles"))
                if manifest.get("kind") == "repository-profile"
                else None
            )
            original = (
                {name: before[name] for name in repair_allowed if name in before}
                if manifest.get("kind") == "repository-profile"
                else None
            )
            focus_note = ""
            if regression["passed"] is False:
                changed = [
                    name
                    for name in repair_allowed
                    if name in before and name in files and before[name] != files[name]
                ]
                original = {name: before[name] for name in changed}
                focus_note = (
                    " Compare the changed files with originalFiles to preserve behavior "
                    "on the failing probe case."
                    if changed
                    else ""
                )
            if regression.get("failureKind") == "lost-rejection":
                candidates = compiler("fallback-catches", before=before, after=files, allowed=repair_allowed)
                if len(candidates) == 1:
                    repair_allowed = candidates
                    repair_context = {name: files[name] for name in candidates}
                    original = {name: before[name] for name in candidates}
                    focus_note += (
                        f" Focus this repair on {candidates[0]}. A newly introduced catch handler "
                        "returns a fallback value. Propagate the caught error instead."
                    )
                    store.artifact(
                        run,
                        f"repair-focus-{run['checkpoint']['repairs']}",
                        {"reason": "lost-rejection", "allowedFiles": candidates},
                    )
            diagnostics = (
                build["output"]
                + visible["output"]
                + integrity["diagnostic"]
                + (
                    "\n" + "\n".join(compiler("repository-diagnostics", files=files))
                    if manifest["family"] == "fs-repository-promises"
                    else ""
                )
                + regression["diagnostic"]
                + focus_note
                + (
                    "Migration assertion failed. Keep the shared promise-returning readText(path) "
                    "API and update callers to use its one-argument form. "
                    "Do not import node:fs/promises in callers or bypass readText.\n"
                    if not migration
                    and build["code"] == 0
                    and visible["code"] == 0
                    and manifest["family"] == "fs-promises"
                    else "Migration assertion failed. Replace callback fs imports with node:fs/promises "
                    "while keeping the public API and behavior.\n"
                    if not migration
                    and build["code"] == 0
                    and visible["code"] == 0
                    and manifest["family"] == "fs-native-promises"
                    else "Repository migration assertion failed. " + manifest["goal"] + "\n"
                    if not migration
                    and build["code"] == 0
                    and visible["code"] == 0
                    and manifest.get("kind") == "repository-profile"
                    else "Migration assertion failed. Use sdk-v2 object-style quote calls.\n"
                    if not migration and build["code"] == 0 and visible["code"] == 0
                    else ""
                )
            )[-16000:]
            patch = queued_patch(
                repair_id,
                files,
                repair_allowed,
                context=repair_context,
                diagnostics=diagnostics,
                original=original,
            )
            if not patch_changes_files(files, patch):
                store.artifact(
                    run,
                    f"repair-noop-{run['checkpoint']['repairs']}",
                    {"reason": "model-proposed-no-effective-change"},
                )
                patch = queued_patch(
                    f"{repair_id}-retry",
                    files,
                    repair_allowed,
                    context=repair_context,
                    diagnostics=(
                        diagnostics + "\nThe previous repair proposal made no effective change. "
                        "Return a changed allowed file that fixes the reported failure."
                    )[-16000:],
                    original=original,
                )
                if not patch_changes_files(files, patch):
                    raise RuntimeError("Repair produced no effective change after retry")
            accept_repair(repair_id, patch, repair_allowed)
        pool.close()
        pool = None
        transition("VERIFY")
        after = tree(checkout)
        forbidden = sorted(
            name
            for name in set(before) | set(after)
            if before.get(name) != after.get(name) and name not in manifest["allowedFiles"]
        )
        forbidden = sorted(
            set(forbidden)
            | {
                name
                for name in git(checkout, "diff", "--name-only", base_sha, "HEAD").splitlines()
                if name not in manifest["allowedFiles"]
            }
        )
        migration = migration_assertions(after, manifest)
        hidden = False
        if not forbidden and migration:
            hidden_result = check(checkout, manifest["id"], "hidden", image, guard=guard)
            store.artifact(run, "hidden", {key: hidden_result[key] for key in ("code", "durationMs")})
            hidden = hidden_result["code"] == 0
            if hidden and retry_profile:
                try:
                    receipt = retry_verification_receipt(hidden_result, manifest)
                except ValueError as exc:
                    hidden = False
                    store.artifact(run, "retry-verification", {"error": str(exc)})
                else:
                    store.artifact(run, "retry-verification", receipt)
        verification = {
            "passed": not forbidden and migration and regression["passed"] is not False and hidden,
            "forbidden": forbidden,
            "migration": migration,
            "regression": regression["passed"],
            "hidden": hidden,
        }
        if configuration_migration(manifest):
            verification["packaging"] = integrity["passed"]
        if retry_profile:
            verification["artifactIntegrity"] = integrity["passed"]
        run["checkpoint"]["verification"] = verification
        store.artifact(run, "verification", verification)
        if not verification["passed"]:
            raise RuntimeError("Independent verification failed")
        run["checkpoint"]["commit"] = git(checkout, "rev-parse", "HEAD")
        store.artifact(run, "patch", git(checkout, "diff", base_sha, "HEAD"))
        if run["input"].get("publish"):
            if not run["input"].get("repository"):
                raise ValueError("Publication requires an explicit repository and pinned source commit")
            publication = {
                "repository": os.getenv("REPOSHIFT_GITHUB_REPOSITORY", ""),
                "baseCommit": run["checkpoint"]["sourceCommit"],
                "baseTree": run["checkpoint"]["sourceTree"],
                "targetTree": git(checkout, "rev-parse", "HEAD^{tree}"),
                "repairs": run["checkpoint"]["repairs"],
                "evidence": {
                    "patchProvider": run["input"]["provider"],
                    "sourceRepository": run["input"]["repository"],
                    "runnerImage": image,
                    "profileHash": run["checkpoint"].get("profileHash"),
                    "implementationHash": run["checkpoint"]["implementationHash"],
                    "verification": verification,
                    "modelRequests": run["checkpoint"]["requests"],
                    "workerLimit": run["checkpoint"]["workerLimit"],
                    "modelTokens": run["checkpoint"]["tokens"],
                    "modelUsage": run["checkpoint"]["usage"],
                    "checks": [
                        {
                            "name": artifact["name"],
                            **{
                                key: artifact["value"][key]
                                for key in ("code", "durationMs")
                                if key in artifact["value"]
                            },
                        }
                        for artifact in store.artifacts(run["id"])
                        if artifact["name"].startswith(("baseline-", "build-", "visible-"))
                        or artifact["name"] == "hidden"
                    ],
                },
                "edits": [
                    {
                        "path": name,
                        "mode": git(checkout, "ls-tree", "HEAD", "--", name).split()[0],
                        "type": "blob",
                        "content": after[name],
                    }
                    for name in manifest["allowedFiles"]
                    if before.get(name) != after.get(name)
                ],
            }
            if run["checkpoint"].get("modelConfig", {}).get("editMode") == MODE:
                from .scoped_edits import canonical_hash

                publication["evidence"]["modelEditMode"] = MODE
                publication["evidence"]["scopeApplication"] = (
                    "Model-proposed expressions; deterministic host application; surrounding source preserved"
                )
                publication["evidence"]["scopeReceiptHashes"] = {
                    artifact["name"]: canonical_hash(artifact["value"])
                    for artifact in store.artifacts(run["id"])
                    if artifact["name"].startswith("expression-scope-")
                }
            if retry_profile:
                publication["evidence"].update(
                    capabilityId=manifest["transformer"],
                    capabilityHash=manifest["capabilityHash"],
                    planHash=run["checkpoint"]["planHash"],
                )
            if run["input"]["provider"] == "azure":
                config = run["checkpoint"]["modelConfig"]
                policy = config["azurePolicy"]
                publication["evidence"]["azureInference"] = {
                    "model": policy["model"],
                    "version": policy["version"],
                    "deployment": policy["deployment"],
                    "deploymentType": policy["sku"],
                    "region": policy["region"],
                    "budgetId": config["azureBudgetId"],
                    "maximumUsd": "1.00",
                    "maximumCalls": 4,
                    "spendingMicrousd": run["checkpoint"]["azureSpending"],
                    "pricesUsdPerThousandTokens": {
                        name: str(meter["retailPrice"]) for name, meter in policy["meters"].items()
                    },
                }
            prior_publication = run["checkpoint"].get("publication")
            if prior_publication and prior_publication != publication:
                raise ValueError("Publication identity changed since the verified checkpoint")
            run["checkpoint"]["publication"] = publication
            deliver(publication)
        transition("COMPLETE")
    except Exception as exc:
        run["error"] = str(exc)[:2000]
        latest = store.get(run["id"])
        if latest and latest["fence"] == run["fence"]:
            try:
                from .github import transient_publication_error

                retry_publication = latest["state"] == "PUBLISH" and transient_publication_error(exc)
                retry_lease = isinstance(exc, RuntimeError) and str(exc) in {
                    "Run lease lost",
                    "Run lease renewal timed out",
                }
                if not latest["cancel_requested"] and (retry_publication or retry_lease):
                    store.save(
                        run, latest["state"], {"retry": "publication" if retry_publication else "lease"}
                    )
                    store.defer_run(run)
                else:
                    store.save(run, "CANCELLED" if latest["cancel_requested"] else "FAILED")
            except Exception:
                pass
    finally:
        stopped.set()
        if pool:
            pool.close()
        heartbeat.join(timeout=2)
        try:
            git(checkout, "worktree", "prune")
        except Exception:
            pass
    return write_report()


def work_once(store: Store):
    run = store.claim(str(uuid.uuid4()))
    return execute(store, run) if run else None
