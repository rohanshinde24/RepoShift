"""Disclosed fault control: real coordinator, PostgreSQL, Docker, and SIGKILL recovery.

The planning input is an engineering fixture, not a live model-generated plan.
Only initial source transformation is fault-injected. No sandbox receipts, repair
proposals, tests, clocks, leases, or verification gates are replaced.
"""

import argparse
import copy
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

from reposhift import core
from reposhift import planned_execution as execution
from reposhift.capabilities import compile_proposal
from reposhift.engine import assert_compatible
from reposhift.execution_contracts import derive_execution_contract
from reposhift.reasoning import ReasoningSession, ToolAction, ToolArguments
from reposhift.store import Store
from reposhift.workflow import execute, implementation_identity

FIXTURE = core.ROOT / "fixtures/planned-repair-two-round/base"
OUTPUT = core.ROOT / "reports/local/typed-repair-controls"


def fixture_plan(store, source):
    reasoning = ReasoningSession(source, "Modernize Retry; dependency changes permitted")
    reasoning.trace.append({"engineeringFixture": {"authoredPlan": True, "modelRequests": 0}})
    for tool, arguments in (
        ("find_dependency_usages", {"dependency": "urllib3", "symbol": "Retry"}),
        ("inspect_capability", {"capability_id": "urllib3-retry-api-v1"}),
        ("read_manifest", {"path": "setup.py"}),
    ):
        receipt = reasoning.tool(ToolAction(name=tool, arguments=ToolArguments(**arguments)))
        reasoning.trace.append({"toolResult": receipt})
    proposal = {
        "status": "proposed",
        "source_snapshot": reasoning.repository.source_snapshot,
        "capability_id": "urllib3-retry-api-v1",
        "source_paths": sorted(
            p.relative_to(source).as_posix()
            for p in (source / "repair_fixture").glob("*.py")
            if p.name != "__init__.py"
        ),
        "dependency_paths": ["setup.py"],
        "claims": [],
        "uncertainties": [],
        "evidence_ids": [receipt["evidenceId"] for receipt in reasoning.receipts],
    }
    result = compile_proposal(proposal, reasoning.repository, reasoning.receipts)
    parent = store.submit(
        {
            "mode": "planning",
            "path": str(source),
            "sourceSnapshot": reasoning.repository.source_snapshot,
            "goal": reasoning.goal,
            "provider": "deterministic",
            "engineeringFixture": True,
            "publish": False,
        },
        str(uuid.uuid4()),
    )
    parent = store.claim("engineering-fixture-plan", parent["id"])
    parent["checkpoint"].update(
        planningResult=result,
        reasoning={"trace": reasoning.trace},
        implementationHash=implementation_identity(),
    )
    store.artifact(parent, "planning-result", result)
    store.artifact(parent, "reasoning-trajectory", reasoning.trace)
    store.save(parent, "COMPLETE")
    return parent


def inject_incomplete_transformation():
    prepare = execution.prepare_saved_plan

    def incomplete(store, parent_id, code):
        report = copy.deepcopy(prepare(store, parent_id, code))
        parent = store.get(parent_id)
        source = Path(parent["input"]["path"])
        from reposhift.investigation import RepositorySession

        contract = derive_execution_contract(
            parent["checkpoint"]["planningResult"], RepositorySession(source).snapshot_files()
        )
        for edit in report["preview"]["edits"]:
            if edit["path"] in contract["sourcePaths"]:
                edit["content"] = (source / edit["path"]).read_text()
        return report

    execution.prepare_saved_plan = incomplete


def worker(run_id, output, crash):
    store = Store()
    control = json.loads((output / "control.json").read_text())
    run = store.get(run_id)
    assert_compatible(run)
    parent = store.get(run["input"].get("planningRunId"))
    assert_compatible(parent)
    source = output / "source"
    fixture_hash = execution.tree_identity(execution.capture_tree(FIXTURE))
    if (
        control.get("runId") != str(run["id"])
        or control.get("planningRunId") != str(parent["id"])
        or parent["input"].get("engineeringFixture") is not True
        or Path(parent["input"]["path"]).resolve() != source.resolve()
        or control.get("fixtureHash") != fixture_hash
        or execution.tree_identity(execution.capture_tree(source)) != fixture_hash
        or run["input"].get("executionSourceHash") != fixture_hash
        or run["input"].get("mode") != "planned-execution"
        or run["input"].get("repairProvider") != "deterministic"
        or run["input"].get("publish") is not False
        or run["input"].get("repairLimit") != (1 if control.get("case") == "budget" else 2)
        or control.get("harnessHash") != core.digest(Path(__file__).read_bytes())
        or (crash and control.get("case") != "recovery")
    ):
        raise ValueError("Fault worker is not bound to its exact engineered fixture run")
    claimed = store.claim("real-repair-control", run_id)
    if claimed is None:
        raise RuntimeError("Control run is not claimable")
    inject_incomplete_transformation()
    store.artifact(
        claimed,
        f"control-intervention-{claimed['fence']}",
        {
            "source": "engineering fixture plan",
            "fault": "restore original owned sources in initial preview",
            "sandboxMocked": False,
            "modelUsed": False,
            "verificationChanged": False,
        },
    )
    if crash:
        save = store.save

        def stop_after_commit(run, state, detail=None):
            result = save(run, state, detail)
            if detail and detail.get("acceptedRepair") == 1:
                core.atomic_json(
                    output / "killed-worker.json",
                    {"pid": os.getpid(), "round": 1, "signal": "SIGKILL", "fence": run["fence"]},
                )
                os.kill(os.getpid(), signal.SIGKILL)
            return result

        store.save = stop_after_commit
    result = execute(store, claimed)
    print(
        json.dumps({"runId": str(result["id"]), "state": result["state"], "error": result["error"]}),
        flush=True,
    )


def main():
    if sys.flags.optimize:
        raise RuntimeError("Validation requires Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=["two-round", "budget", "recovery"], default="two-round")
    parser.add_argument("--worker")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--crash", action="store_true")
    args = parser.parse_args()
    if args.worker:
        if args.output is None or not args.output.resolve().is_relative_to(OUTPUT.resolve()):
            parser.error("Worker output must be a control directory")
        worker(args.worker, args.output, args.crash)
        return
    store = Store()
    store.init()
    output = OUTPUT / str(uuid.uuid4())
    output.mkdir(parents=True)
    print("Control:", output, flush=True)
    core.atomic_json(output / "control.json", {"case": args.case, "status": "preparing-fixture"})
    run = None
    metadata = {"case": args.case, "scope": "controlled synthetic repair; not a benchmark"}
    try:
        source = output / "source"
        shutil.copytree(
            FIXTURE, source, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc")
        )
        fixture_hash = execution.tree_identity(execution.capture_tree(source))
        parent = fixture_plan(store, source)
        run = execution.submit_execution(
            store,
            parent["id"],
            implementation_identity(),
            acquire_wheels=True,
            repair_limit=1 if args.case == "budget" else 2,
        )
        metadata = {
            "case": args.case,
            "runId": str(run["id"]),
            "planningRunId": str(parent["id"]),
            "fixtureHash": fixture_hash,
            "harnessHash": core.digest(Path(__file__).read_bytes()),
            "planningFixtureModelGenerated": False,
            "scope": "controlled synthetic two-file repair; not a benchmark or model success",
        }
        core.atomic_json(output / "control.json", metadata)
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            str(run["id"]),
            "--output",
            str(output),
        ]
        with (output / "worker-1.log").open("w") as log:
            child = subprocess.run(
                command + (["--crash"] if args.case == "recovery" else []),
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=600,
                check=False,
            )
        if args.case == "recovery":
            assert child.returncode == -signal.SIGKILL
            assert (output / "killed-worker.json").exists()
            deadline = time.monotonic() + 75
            while time.monotonic() < deadline:
                expired = store.one("SELECT lease_until<now() AS expired FROM runs WHERE id=%s", (run["id"],))
                if expired["expired"]:
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError("Killed worker lease did not expire naturally")
            with (output / "worker-2.log").open("w") as log:
                child = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=600, check=False
                )
        assert child.returncode == 0, (
            output / ("worker-2.log" if args.case == "recovery" else "worker-1.log")
        ).read_text()
        result = store.get(run["id"])
        artifacts = {item["name"]: item["value"] for item in store.artifacts(run["id"])}
        core.atomic_json(output / "run.json", json.loads(json.dumps(result, default=str)))
        core.atomic_json(output / "artifacts.json", artifacts)
        core.atomic_json(output / "events.json", json.loads(json.dumps(store.events(run["id"]), default=str)))
        recovery = result["checkpoint"]["plannedRecovery"]
        core.atomic_json(
            output / "summary.json",
            {
                **metadata,
                "controlPassed": False,
                "outcome": "control-incomplete",
                "terminalState": result["state"],
                "error": result["error"],
                "rounds": recovery.get("rounds", 0),
                "modelRequests": recovery["requests"],
                "fence": result["fence"],
                "image": recovery.get("image"),
            },
        )
        expected_state = "FAILED" if args.case == "budget" else "COMPLETE"
        assert result["state"] == expected_state, result["error"]
        assert recovery["requests"] == 0 and not recovery.get("calls")
        assert recovery["rounds"] == (1 if args.case == "budget" else 2)
        assert len(recovery["repairs"]) == recovery["rounds"]
        if args.case == "budget":
            assert "repair budget exhausted" in result["error"]
            assert "execution-verification" not in artifacts
        else:
            verification = artifacts["execution-verification"]
            for gate in (
                "originalTestsPassed",
                "installedPolicyComparisonPassed",
                "wheelIntegrityPassed",
                "fullTreePassed",
                "negativeControlsPassed",
            ):
                assert verification[gate] is True
            assert result["fence"] == (2 if args.case == "recovery" else 1)
            assert len(artifacts["planned-repair-diagnostic-1"]["issues"]) == 4
            assert len(artifacts["planned-repair-diagnostic-2"]["issues"]) == 2
        core.atomic_json(
            output / "summary.json",
            {
                **metadata,
                "controlPassed": True,
                "outcome": "expected-budget-failure" if args.case == "budget" else "verified",
                "terminalState": result["state"],
                "rounds": recovery["rounds"],
                "modelRequests": 0,
                "fence": result["fence"],
                "image": recovery["image"],
            },
        )
        print(json.dumps(json.loads((output / "summary.json").read_text()), indent=2))

    except BaseException as error:
        observed = None
        try:
            if run is not None:
                observed = store.get(run["id"])
                core.atomic_json(output / "run.json", json.loads(json.dumps(observed, default=str)))
                core.atomic_json(
                    output / "artifacts.json",
                    {item["name"]: item["value"] for item in store.artifacts(run["id"])},
                )
                core.atomic_json(
                    output / "events.json", json.loads(json.dumps(store.events(run["id"]), default=str))
                )
        except Exception as snapshot_error:
            metadata["snapshotError"] = {
                "type": type(snapshot_error).__name__,
                "message": str(snapshot_error),
            }
        recovery = (observed or {}).get("checkpoint", {}).get("plannedRecovery", {})
        core.atomic_json(
            output / "summary.json",
            {
                **metadata,
                "controlPassed": False,
                "outcome": "control-failed",
                "terminalState": (observed or {}).get("state"),
                "error": {"type": type(error).__name__, "message": str(error)},
                "rounds": recovery.get("rounds", 0),
                "modelRequests": recovery.get("requests", 0),
                "fence": (observed or {}).get("fence"),
                "image": recovery.get("image"),
            },
        )
        raise


if __name__ == "__main__":
    main()
