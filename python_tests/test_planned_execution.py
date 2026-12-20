import json
from pathlib import Path

import pytest

from reposhift import planned_execution as execution
from reposhift.execution_contracts import behavior_factories, declared_requirements


def test_semantic_factory_discovery_has_no_repository_or_symbol_name_configuration():
    files = {
        "another_package/__init__.py": "",
        "another_package/policies.py": (
            "from urllib3.util import Retry as Policy\n"
            "def arbitrary_name():\n"
            "    return Policy(total=3, method_whitelist=list(Policy.DEFAULT_METHOD_WHITELIST)+['POST'])\n"
        ),
    }
    assert behavior_factories(files, ["another_package/policies.py"]) == [
        {
            "path": "another_package/policies.py",
            "module": "another_package.policies",
            "function": "arbitrary_name",
        }
    ]


@pytest.mark.parametrize(
    "body",
    [
        "policy = Retry(method_whitelist={'GET'})\n",
        "def policy(argument):\n    return Retry(method_whitelist={'GET'})\n",
        "@decorator\ndef policy():\n    return Retry(method_whitelist={'GET'})\n",
        "def policy():\n    x = 1\n    return Retry(method_whitelist={'GET'})\n",
        "class Client:\n    def policy(self):\n        return Retry(method_whitelist={'GET'})\n",
    ],
)
def test_uncovered_behavior_cannot_be_waived_by_passing_tests(body):
    files = {"client.py": "from urllib3.util import Retry\n" + body}
    with pytest.raises(ValueError, match="Every owned"):
        behavior_factories(files, ["client.py"])


def test_requirements_are_data_and_dynamic_or_external_sources_cannot_be_executed():
    assert declared_requirements(
        {
            "setup.py": (
                "raise RuntimeError('must never execute')\n"
                "from setuptools import setup\nsetup(install_requires=['requests>=2.20'])\n"
            )
        }
    ) == ["requests>=2.20"]
    for requirement in (
        "-r other.txt",
        "requests @ https://example.invalid/a.whl",
        "requests[security]",
        "requests; python_version>'3'",
    ):
        with pytest.raises(ValueError):
            declared_requirements({"requirements.txt": requirement})


def test_full_tree_identity_includes_binary_hidden_metadata_modes_and_protected_files(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("excluded VCS credential boundary")
    (tmp_path / ".gitignore").write_text("build/\n")
    (tmp_path / "asset.bin").write_bytes(b"\x00\xff")
    (tmp_path / "test_app.py").write_text("assert True\n")
    before = execution.capture_tree(tmp_path)
    assert set(before) == {".gitignore", "asset.bin", "test_app.py"}
    (tmp_path / "asset.bin").write_bytes(b"\x00\xfe")
    assert execution.tree_identity(before) != execution.tree_identity(execution.capture_tree(tmp_path))
    (tmp_path / "asset.bin").write_bytes(b"\x00\xff")
    (tmp_path / "test_app.py").chmod(0o700)
    assert execution.tree_identity(before) != execution.tree_identity(execution.capture_tree(tmp_path))


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "secret", "secret-directory"])
def test_full_execution_input_cannot_smuggle_excluded_inputs(tmp_path, kind):
    original = tmp_path / "source.py"
    original.write_text("x=1\n")
    if kind == "symlink":
        (tmp_path / "link.py").symlink_to(original)
    elif kind == "hardlink":
        import os

        os.link(original, tmp_path / "link.py")
    elif kind == "secret":
        (tmp_path / ".env").write_text("not a real secret")
    else:
        (tmp_path / ".aws").mkdir()
    with pytest.raises((ValueError, OSError)):
        execution.capture_tree(tmp_path)


def test_full_tree_bounds_directories_even_when_model_inventory_excludes_them(tmp_path, monkeypatch):
    hidden = tmp_path / ".github"
    hidden.mkdir()
    (hidden / "first").mkdir()
    (hidden / "second").mkdir()
    monkeypatch.setattr(execution, "CAPTURE_MAX_ENTRIES", 2)
    with pytest.raises(ValueError, match="entry/time budget"):
        execution.capture_tree(tmp_path)


def test_sandbox_overrides_profile_entrypoint_and_never_mounts_target_during_environment_probe(
    tmp_path, monkeypatch
):
    calls = []

    def command(args, **kwargs):
        calls.append((args, kwargs))
        if args[1] == "rm":
            return {"code": 0, "output": ""}
        return {
            "code": 0,
            "output": execution.PREFIX
            + json.dumps(
                {
                    "phase": "environment",
                    "environmentLabel": "baseline",
                    "completed": True,
                }
            ),
        }

    monkeypatch.setattr(execution.core, "command", command)

    def guard():
        pass

    execution.sandbox(
        tmp_path, tmp_path / "contract.json", "sha256:" + "a" * 64, "environment", "baseline", guard=guard
    )
    args, options = calls[0]
    assert args[args.index("--network") + 1] == "none"
    assert args[args.index("--pull") + 1] == "never"
    assert args[args.index("--entrypoint") + 1] == "/opt/baseline/bin/python"
    assert args[args.index("--user") + 1] == "1000:1000"
    assert not any("target=/input" in item for item in args)
    assert "--read-only" in args and "no-new-privileges" in args
    assert options["guard"] is guard
    assert calls[-1][0][1] == "rm"


def test_missing_completion_receipt_is_not_success(tmp_path, monkeypatch):
    monkeypatch.setattr(execution.core, "command", lambda *args, **kw: {"code": 0, "output": ""})
    with pytest.raises(ValueError, match="completion receipt"):
        execution.sandbox(
            tmp_path,
            Path("contract.json"),
            "sha256:" + "a" * 64,
            "environment",
            "baseline",
            guard=lambda: None,
        )


def test_manual_review_is_exact_tree_bound_and_cannot_waive_failed_checks(
    isolated_store, tmp_path, monkeypatch
):
    from reposhift import workflow

    store = isolated_store
    monkeypatch.setattr(execution.core, "ROOT", tmp_path)
    monkeypatch.setattr(workflow, "implementation_identity", lambda: "review-code")
    original = {"app.py": (b"before\n", 0o644)}
    candidate = {"app.py": (b"after\n", 0o644)}
    identity = execution.tree_identity(candidate)
    run = store.submit(
        {
            "mode": "planned-execution",
            "provider": "deterministic",
            "publish": False,
            "planningRunId": "planning-parent",
            "planHash": "plan",
            "executionImplementationHash": "code",
            "executionSourceHash": execution.tree_identity(original),
        },
        "review-test",
    )
    run = store.claim("test-owner", run["id"])
    base = tmp_path / ".runs" / str(run["id"]) / "attempt-1"
    for label, files in (("original", original), ("candidate", candidate)):
        (base / label).mkdir(parents=True)
        for name, (raw, mode) in files.items():
            (base / label / name).write_bytes(raw)
            (base / label / name).chmod(mode)
    gates = {
        "originalTestsPassed": True,
        "installedPolicyComparisonPassed": True,
        "wheelIntegrityPassed": True,
        "fullTreePassed": True,
        "negativeControlsPassed": False,
        "candidateTreeHash": identity,
    }
    run["checkpoint"]["executionVerification"] = {"candidateTreeHash": identity, "manualReview": "pending"}
    store.artifact(run, "execution-verification", gates)
    store.save(run, "COMPLETE")
    with pytest.raises(ValueError, match="cannot waive"):
        execution.record_execution_review(store, run["id"], identity, "external-reviewer")
    # A separate completed fixture supplies passing gates; a review never fixes
    # them. This DB mutation is test setup, not a product recovery mechanism.
    from psycopg.types.json import Jsonb

    gates["negativeControlsPassed"] = True
    store.one(
        "UPDATE artifacts SET value=%s WHERE run_id=%s AND name='execution-verification' RETURNING name",
        (Jsonb(gates), run["id"]),
    )
    (base / "candidate" / "app.py").write_bytes(b"tampered\n")
    with pytest.raises(ValueError, match="trees changed"):
        execution.record_execution_review(store, run["id"], identity, "external-reviewer")
    (base / "candidate" / "app.py").write_bytes(b"after\n")
    receipt = execution.record_execution_review(store, run["id"], identity, "external-reviewer")
    assert receipt["passed"] and not receipt["publicationAuthorized"]
    assert execution.record_execution_review(store, run["id"], identity, "external-reviewer") == receipt
    assert store.get(run["id"])["checkpoint"]["executionVerification"]["manualReview"] == "approved"


@pytest.mark.parametrize("mutation", ["source-drift", "implementation-drift", "publication", "inference"])
def test_canonical_child_rejects_drift_and_ungranted_authority_before_execution(
    isolated_store,
    tmp_path,
    monkeypatch,
    mutation,
):
    from reposhift import workflow
    from reposhift.capabilities import compile_proposal
    from reposhift.reasoning import ReasoningSession, ToolAction, ToolArguments

    (tmp_path / "client.py").write_text(
        "from urllib3.util import Retry\ndef policy():\n    return Retry(method_whitelist={'GET'})\n"
    )
    (tmp_path / "requirements.txt").write_text("requests>=2.20\n")
    (tmp_path / "test_client.py").write_text("def test_original():\n    assert True\n")
    reasoner = ReasoningSession(tmp_path, "Modernize Retry; dependency changes permitted")
    for name, args in (
        ("find_dependency_usages", {"dependency": "urllib3", "symbol": "Retry"}),
        ("inspect_capability", {"capability_id": "urllib3-retry-api-v1"}),
        ("read_manifest", {"path": "requirements.txt"}),
    ):
        receipt = reasoner.tool(ToolAction(name=name, arguments=ToolArguments(**args)))
        reasoner.trace.append({"toolResult": receipt})
    result = compile_proposal(
        {
            "status": "proposed",
            "source_snapshot": reasoner.repository.source_snapshot,
            "capability_id": "urllib3-retry-api-v1",
            "source_paths": ["client.py"],
            "dependency_paths": ["requirements.txt"],
            "claims": [],
            "uncertainties": [],
            "evidence_ids": [receipt["evidenceId"] for receipt in reasoner.receipts],
        },
        reasoner.repository,
        reasoner.receipts,
    )
    store = isolated_store
    parent = store.submit(
        {
            "mode": "planning",
            "path": str(tmp_path),
            "sourceSnapshot": reasoner.repository.source_snapshot,
            "goal": reasoner.goal,
            "provider": "azure",
            "publish": False,
        },
        "offline-planning-fixture",
    )
    parent = store.claim("fixture", parent["id"])
    parent["checkpoint"].update(
        planningResult=result, reasoning={"trace": reasoner.trace}, implementationHash="code"
    )
    store.artifact(parent, "planning-result", result)
    store.artifact(parent, "reasoning-trajectory", reasoner.trace)
    store.save(parent, "COMPLETE")
    child = execution.submit_execution(store, parent["id"], "code")
    if mutation == "source-drift":
        (tmp_path / "test_client.py").write_text("# unauthorized change\n")
    elif mutation == "publication":
        child["input"]["publish"] = True
    elif mutation == "inference":
        child["input"]["provider"] = "ollama"
    else:
        child["input"]["executionImplementationHash"] = "changed"
    from psycopg.types.json import Jsonb

    store.one("UPDATE runs SET input=%s WHERE id=%s RETURNING id", (Jsonb(child["input"]), child["id"]))
    child = store.claim("execution-owner", child["id"])
    monkeypatch.setattr(workflow, "implementation_identity", lambda: "code")

    def forbidden(*args, **kwargs):
        pytest.fail("A rejected handoff must not resolve or execute an image")

    monkeypatch.setattr(execution.core, "resolve_image", forbidden)
    finished = workflow.execute(store, child)
    assert finished["state"] == "FAILED"
    assert not any(item["name"] == "execution-verification" for item in store.artifacts(child["id"]))


def test_git_tree_is_binary_safe_and_binds_mode_and_protected_payload():
    from reposhift.planned_delivery import git_tree

    files = {"a.bin": (b"\x00\xff", 0o644), ".gitignore": (b"*.bin\n", 0o644)}
    baseline = git_tree(files)
    assert git_tree(files) == baseline
    assert git_tree({**files, "a.bin": (b"\x00\xfe", 0o644)}) != baseline
    assert git_tree({**files, "a.bin": (b"\x00\xff", 0o755)}) != baseline


@pytest.fixture
def saved_runtime_plan(isolated_store, tmp_path):
    from reposhift.capabilities import compile_proposal
    from reposhift.reasoning import ReasoningSession, ToolAction, ToolArguments

    (tmp_path / "client.py").write_text(
        "from urllib3.util import Retry\ndef policy():\n"
        "    return Retry(method_whitelist=list(Retry.DEFAULT_METHOD_WHITELIST)+['POST'])\n"
    )
    (tmp_path / "requirements.txt").write_text("requests>=2.20\n")
    (tmp_path / "test_client.py").write_text("def test_original():\n    assert True\n")
    reasoner = ReasoningSession(tmp_path, "Modernize Retry; dependency changes permitted")
    for name, args in (
        ("find_dependency_usages", {"dependency": "urllib3", "symbol": "Retry"}),
        ("inspect_capability", {"capability_id": "urllib3-retry-api-v1"}),
        ("read_manifest", {"path": "requirements.txt"}),
    ):
        receipt = reasoner.tool(ToolAction(name=name, arguments=ToolArguments(**args)))
        reasoner.trace.append({"toolResult": receipt})
    result = compile_proposal(
        {
            "status": "proposed",
            "source_snapshot": reasoner.repository.source_snapshot,
            "capability_id": "urllib3-retry-api-v1",
            "source_paths": ["client.py"],
            "dependency_paths": ["requirements.txt"],
            "claims": [],
            "uncertainties": [],
            "evidence_ids": [receipt["evidenceId"] for receipt in reasoner.receipts],
        },
        reasoner.repository,
        reasoner.receipts,
    )
    store = isolated_store
    parent = store.submit(
        {
            "mode": "planning",
            "path": str(tmp_path),
            "sourceSnapshot": reasoner.repository.source_snapshot,
            "goal": reasoner.goal,
            "provider": "azure",
            "publish": False,
        },
        "offline-planning-fixture",
    )
    parent = store.claim("fixture", parent["id"])
    parent["checkpoint"].update(
        planningResult=result, reasoning={"trace": reasoner.trace}, implementationHash="code"
    )
    store.artifact(parent, "planning-result", result)
    store.artifact(parent, "reasoning-trajectory", reasoner.trace)
    store.save(parent, "COMPLETE")
    return store, parent, tmp_path


def run_with_doubles(
    saved_runtime_plan,
    monkeypatch,
    tmp_path,
    *,
    failures=0,
    repair_limit=0,
    repair_provider="deterministic",
    legacy_preview=False,
):
    from reposhift import workflow

    store, parent, repo = saved_runtime_plan
    # Execution output must be outside the repository input.
    output = tmp_path.parent / (tmp_path.name + "-runs")
    monkeypatch.setattr(workflow, "ROOT", output)
    monkeypatch.setattr(execution.core, "ROOT", output)
    monkeypatch.setattr(workflow, "implementation_identity", lambda: "code")
    monkeypatch.setattr(execution.core, "resolve_image", lambda image: "sha256:" + "a" * 64)
    monkeypatch.setattr(execution.core, "resolve_immutable_image", lambda image: "sha256:" + "a" * 64)
    monkeypatch.setattr(execution, "compare_wheels", lambda *args: None)
    calls = []
    tests = {"counts": {"tests": 1}, "identities": [["test_client", "test_original"]]}

    def sandbox(root, contract, image, phase, label, **kwargs):
        calls.append((phase, label))
        receipt = {
            "completed": True,
            "environment": {
                "python": execution.PYTHON,
                "urllib3": "1.26.18" if label == "baseline" else "2.2.3",
                "retryApi": {
                    "constructorParameters": ["allowed_methods"],
                    "classAttributes": ["DEFAULT_ALLOWED_METHODS"],
                },
            },
            "tests": tests,
            "behavior": {"policies": ["GET"]},
            "wheel": {},
        }
        if phase == "candidate" and sum(item[0] == "candidate" for item in calls) <= failures:
            receipt.update(completed=False, error={"type": "AssertionError", "message": "policy failure"})
        if phase == "legacy-control":
            receipt.update(
                completed=False,
                behaviorStageReached=True,
                error={"type": "TypeError", "message": "method_whitelist"},
            )
        if phase == "wrong-method-control":
            receipt["behavior"] = {"policies": ["POST"]}
        return receipt

    monkeypatch.setattr(execution, "sandbox", sandbox)
    if legacy_preview:
        import copy

        prepare = execution.prepare_saved_plan

        def incomplete_preview(*args, **kwargs):
            report = copy.deepcopy(prepare(*args, **kwargs))
            for edit in report["preview"]["edits"]:
                if edit["path"].endswith(".py") and edit["path"] != "setup.py":
                    edit["content"] = (repo / edit["path"]).read_text()
            return report

        monkeypatch.setattr(execution, "prepare_saved_plan", incomplete_preview)
    child = execution.submit_execution(
        store, parent["id"], "code", repair_limit=repair_limit, repair_provider=repair_provider
    )
    return store, child, calls, workflow


def test_runtime_repairs_then_repeats_both_candidate_checks(saved_runtime_plan, monkeypatch, tmp_path):
    store, child, calls, workflow = run_with_doubles(
        saved_runtime_plan,
        monkeypatch,
        tmp_path,
        legacy_preview=True,
        repair_provider="ollama",
        repair_limit=1,
    )

    def repair(files, failure, *, record_usage, **kwargs):
        assert failure["stage"] == "compatibility"
        assert failure["compatibilityMatrix"]["target"]["retryApi"]["constructorParameters"] == [
            "allowed_methods"
        ]
        record_usage({"input": 20, "output": 30})
        assert len(failure["issues"]) == 2
        return {"actions": [failure["availableActions"][0]]}

    monkeypatch.setattr(execution, "propose_repair", repair)
    result = workflow.execute(store, store.claim("worker", child["id"]))
    assert result["state"] == "COMPLETE", result["error"]
    recovery = result["checkpoint"]["plannedRecovery"]
    assert recovery["requests"] == 1 and recovery["calls"][0]["usage"]["output"] == 30
    assert sum(item[0] == "candidate" for item in calls) == 2


def test_runtime_noop_repair_fails_without_changing_protected_files(
    saved_runtime_plan, monkeypatch, tmp_path
):
    store, child, calls, workflow = run_with_doubles(
        saved_runtime_plan,
        monkeypatch,
        tmp_path,
        legacy_preview=True,
        repair_provider="ollama",
        repair_limit=2,
    )
    monkeypatch.setattr(
        execution,
        "propose_repair",
        lambda files, *args, **kw: {
            "edits": [{"path": "client.py", "content": files["client.py"]}],
        },
    )
    result = workflow.execute(store, store.claim("worker", child["id"]))
    assert result["state"] == "FAILED" and "offered" in result["error"]
    assert result["checkpoint"]["plannedRecovery"]["requests"] == 1
    assert not result["checkpoint"]["plannedRecovery"]["repairs"]


@pytest.mark.parametrize("prepared", [False, True])
def test_reclaimed_execution_rebuilds_and_reverifies(saved_runtime_plan, monkeypatch, tmp_path, prepared):
    store, child, calls, workflow = run_with_doubles(saved_runtime_plan, monkeypatch, tmp_path)
    claimed = store.claim("lost-worker", child["id"])
    claimed["checkpoint"]["plannedRecovery"] = {
        "repairs": [],
        "requests": 0,
        "image": "sha256:" + "a" * 64,
        "wheelPreparationUsed": prepared,
    }
    store.save(claimed, "BUILD")
    store.one(
        "UPDATE runs SET lease_until=now()-interval '1 second' WHERE id=%s RETURNING id", (child["id"],)
    )
    result = workflow.execute(store, store.claim("replacement", child["id"]))
    assert result["state"] == "COMPLETE", result["error"]
    assert result["fence"] == 2 and ("baseline", "baseline") in calls
    artifacts = {item["name"]: item["value"] for item in store.artifacts(child["id"])}
    assert artifacts["execution-environment-provenance"]["wheelPreparationUsed"] is prepared
    assert artifacts["execution-environment-provenance"]["wheelPreparationUsedThisAttempt"] is False


def test_planned_delivery_requires_review_and_recovers_lost_response(
    saved_runtime_plan,
    monkeypatch,
    tmp_path,
):
    import httpx

    from reposhift import planned_delivery as delivery

    store, child, calls, workflow = run_with_doubles(saved_runtime_plan, monkeypatch, tmp_path)
    result = workflow.execute(store, store.claim("worker", child["id"]))
    assert result["state"] == "COMPLETE", result["error"]
    with pytest.raises(ValueError, match="review"):
        delivery.submit_delivery(store, child["id"], "owner/fork", "upstream/repo", "a" * 40, "code")
    candidate = result["checkpoint"]["executionVerification"]["candidateTreeHash"]
    execution.record_execution_review(store, child["id"], candidate, "test-reviewer")
    submitted = delivery.submit_delivery(store, child["id"], "owner/fork", "upstream/repo", "a" * 40, "code")
    assert (
        delivery.submit_delivery(store, child["id"], "owner/fork", "upstream/repo", "a" * 40, "code")["id"]
        == submitted["id"]
    )
    publications = []

    def publish(run_id, recipe_id, publication, guard):
        guard()
        publications.append(publication)
        if len(publications) == 1:
            raise httpx.ReadError("lost response")
        assert publications[0] == publication
        return {"url": "https://github.com/owner/fork/pull/1", "tree": publication["targetTree"]}

    monkeypatch.setattr("reposhift.github.publish", publish)
    first = workflow.execute(store, store.claim("publisher", submitted["id"]))
    assert first["state"] == "PUBLISH"
    store.one(
        "UPDATE runs SET lease_until=now()-interval '1 second' WHERE id=%s RETURNING id", (submitted["id"],)
    )
    second = workflow.execute(store, store.claim("replacement", submitted["id"]))
    assert second["state"] == "COMPLETE", second["error"]
    assert second["checkpoint"]["pr"].endswith("/pull/1")
    assert len(publications) == 2
    assert publications[0]["evidence"]["environmentPreparation"]["wheelPreparationUsed"] is False
    evidence = publications[0]["evidence"]
    assert evidence["manualReview"]["passed"] is True
    assert evidence["manualReview"]["candidateTreeHash"] == candidate
    assert evidence["manualReview"]["publicationAuthorized"] is False
    assert evidence["verification"]["pending"] == ["manual-exact-tree-review"]
    assert evidence["verification"]["passed"] is False
    assert "explicit" in evidence["deliveryAuthorization"]


def test_recovery_pins_saved_image_before_running_any_container(saved_runtime_plan, monkeypatch, tmp_path):
    store, child, calls, workflow = run_with_doubles(saved_runtime_plan, monkeypatch, tmp_path)
    claimed = store.claim("lost", child["id"])
    claimed["checkpoint"]["plannedRecovery"] = {"repairs": [], "requests": 0, "image": "sha256:" + "b" * 64}
    store.save(claimed, "BUILD")
    store.one(
        "UPDATE runs SET lease_until=now()-interval '1 second' WHERE id=%s RETURNING id", (child["id"],)
    )
    result = workflow.execute(store, store.claim("replacement", child["id"]))
    assert result["state"] == "FAILED" and "image changed" in result["error"]
    assert not calls


def test_recovery_replays_accepted_repair_without_another_model_call(
    saved_runtime_plan, monkeypatch, tmp_path
):
    store, child, calls, workflow = run_with_doubles(
        saved_runtime_plan,
        monkeypatch,
        tmp_path,
        legacy_preview=True,
        repair_provider="ollama",
        repair_limit=1,
    )
    proposals = []

    def repair(files, failure, **kwargs):
        proposals.append(failure)
        return {"actions": [failure["availableActions"][0]]}

    monkeypatch.setattr(execution, "propose_repair", repair)
    save = store.save

    def interrupted_save(run, state, detail=None):
        result = save(run, state, detail)
        if detail and detail.get("acceptedRepair"):
            raise KeyboardInterrupt("injected interruption after durable patch acceptance")
        return result

    monkeypatch.setattr(store, "save", interrupted_save)
    with pytest.raises(KeyboardInterrupt):
        workflow.execute(store, store.claim("lost", child["id"]))
    monkeypatch.setattr(store, "save", save)
    store.one(
        "UPDATE runs SET lease_until=now()-interval '1 second' WHERE id=%s RETURNING id", (child["id"],)
    )
    result = workflow.execute(store, store.claim("replacement", child["id"]))
    assert result["state"] == "COMPLETE", result["error"]
    assert len(proposals) == 1 and result["checkpoint"]["plannedRecovery"]["requests"] == 1
    candidate = execution.core.ROOT / ".runs" / str(child["id"]) / "attempt-2/candidate/client.py"
    assert "allowed_methods=" in candidate.read_text()
    assert "DEFAULT_ALLOWED_METHODS" in candidate.read_text()


def test_cancelled_delivery_cannot_call_publisher(isolated_store, monkeypatch):
    from reposhift import workflow

    store = isolated_store
    child = store.submit(
        {"mode": "planned-delivery", "provider": "deterministic", "publish": True}, "cancel-delivery"
    )
    claimed = store.claim("publisher", child["id"])
    store.cancel(child["id"])

    def forbidden(*args, **kwargs):
        pytest.fail("Cancelled delivery must never reach publisher")

    monkeypatch.setattr("reposhift.github.publish", forbidden)
    assert workflow.execute(store, claimed)["state"] == "CANCELLED"


@pytest.mark.parametrize("provider", ["deterministic", "ollama"])
def test_cli_submits_repair_options_and_separate_reviewed_delivery(
    saved_runtime_plan,
    monkeypatch,
    tmp_path,
    capsys,
    provider,
):
    from reposhift import cli

    store, fixture_child, calls, workflow = run_with_doubles(saved_runtime_plan, monkeypatch, tmp_path)
    monkeypatch.setattr(cli, "Store", lambda: store)
    monkeypatch.setattr(
        "sys.argv",
        [
            "reposhift",
            "execute-plan",
            str(saved_runtime_plan[1]["id"]),
            "--repair-limit",
            "1",
            "--repair-provider",
            provider,
        ],
    )
    cli.main()
    submitted = json.loads(capsys.readouterr().out)
    assert store.get(submitted["id"])["input"]["repairLimit"] == 1
    assert store.get(submitted["id"])["input"]["repairProvider"] == provider
    assert not submitted["publish"]
    completed = workflow.execute(store, store.claim("worker", submitted["id"]))
    assert completed["state"] == "COMPLETE", completed["error"]
    execution.record_execution_review(
        store,
        submitted["id"],
        completed["checkpoint"]["executionVerification"]["candidateTreeHash"],
        "test-reviewer",
    )
    monkeypatch.setattr(
        "sys.argv",
        [
            "reposhift",
            "publish-execution",
            submitted["id"],
            "--repository",
            "owner/fork",
            "--upstream",
            "upstream/project",
            "--base-commit",
            "a" * 40,
        ],
    )
    cli.main()
    publication = store.get(json.loads(capsys.readouterr().out)["id"])
    assert publication["input"]["mode"] == "planned-delivery"
    assert publication["state"] == "QUEUED"


def test_repair_requires_installed_api_observations():
    with pytest.raises(ValueError, match="observed library API"):
        execution.repair_diagnostic({"error": "failure"}, {"baseline": {}, "target": {}})


def test_invalid_api_facts_do_not_consume_repair_request(saved_runtime_plan, monkeypatch, tmp_path):
    store, child, calls, workflow = run_with_doubles(
        saved_runtime_plan,
        monkeypatch,
        tmp_path,
        failures=1,
        repair_limit=1,
    )
    sandbox = execution.sandbox

    def missing_facts(*args, **kwargs):
        result = sandbox(*args, **kwargs)
        if args[3] == "environment":
            result["environment"].pop("retryApi")
        return result

    monkeypatch.setattr(execution, "sandbox", missing_facts)
    result = workflow.execute(store, store.claim("worker", child["id"]))
    assert result["state"] == "FAILED" and "observed library API" in result["error"]
    assert result["checkpoint"]["plannedRecovery"]["requests"] == 0
    assert not result["checkpoint"]["plannedRecovery"].get("calls")


def test_repair_stream_requires_completion_and_preserves_final_usage():
    body = b'{"message":{"content":"part1"},"done":false}\n'
    with pytest.raises(ValueError, match="complete"):
        execution.decode_repair_response(body)
    final = b'{"message":{"content":"part2"},"done":true,"prompt_eval_count":3,"eval_count":2}\n'
    result = execution.decode_repair_response(body + final)
    assert result["message"]["content"] == "part1part2"
    assert result["prompt_eval_count"] == 3 and result["eval_count"] == 2
    with pytest.raises(ValueError, match="exactly once"):
        execution.decode_repair_response(final + final)


@pytest.mark.parametrize("limit,state,rounds", [(2, "COMPLETE", 2), (1, "FAILED", 1)])
def test_two_file_typed_progress_and_budget(isolated_store, tmp_path, monkeypatch, limit, state, rounds):
    import shutil

    from control_helpers import load_control_module

    from reposhift.core import ROOT

    fixture_plan = load_control_module().fixture_plan

    source = tmp_path / "source"
    shutil.copytree(ROOT / "fixtures/planned-repair-two-round/base", source)
    parent = fixture_plan(isolated_store, source)
    store, child, calls, workflow = run_with_doubles(
        (isolated_store, parent, source),
        monkeypatch,
        tmp_path,
        repair_limit=limit,
        legacy_preview=True,
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Registered deterministic repairs must not call a model")

    monkeypatch.setattr(execution, "propose_repair", forbidden)
    result = workflow.execute(store, store.claim("typed-worker", child["id"]))
    assert result["state"] == state, result["error"]
    recovery = result["checkpoint"]["plannedRecovery"]
    assert recovery["rounds"] == len(recovery["repairs"]) == rounds
    assert recovery["requests"] == 0 and not recovery.get("calls")
    artifacts = {item["name"]: item["value"] for item in store.artifacts(child["id"])}
    assert len(artifacts["planned-repair-diagnostic-1"]["issues"]) == 4
    if state == "COMPLETE":
        assert len(artifacts["planned-repair-diagnostic-2"]["issues"]) == 2
        assert artifacts["execution-verification"]["fullTreePassed"]
    else:
        assert "budget exhausted" in result["error"]
        assert "execution-verification" not in artifacts


@pytest.mark.parametrize("action_id", ["0", "invented"])
def test_azure_repair_uses_bound_budget_and_only_applies_offered_action(
    saved_runtime_plan, monkeypatch, tmp_path, action_id
):
    import httpx
    from test_azure_budget import policy as azure_policy

    from reposhift import azure_budget
    from reposhift.spending import create_experiment, create_grant, typed_repair_identity

    store, child, _, workflow = run_with_doubles(
        saved_runtime_plan,
        monkeypatch,
        tmp_path,
        repair_provider="azure",
        repair_limit=1,
        legacy_preview=True,
    )
    grant = create_grant(store, "offline-repair-grant", "1" * 64)
    experiment = create_experiment(
        store,
        grant["id"],
        "offline-repair-case",
        "Verify typed repair spend and selection",
        typed_repair_identity(child["input"]),
    )
    budget = store.create_azure_budget("offline-repair-budget", azure_policy(), experiment["id"])
    for key, value in (("planningRunId", "different-plan"), ("repairProvider", "deterministic")):
        different = store.submit({**child["input"], key: value}, "denied-repair-" + key)
        with pytest.raises(ValueError, match="exact typed repair"):
            store.bind_azure_budget(budget["id"], different["id"])
    store.bind_azure_budget(budget["id"], child["id"])
    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
    monkeypatch.setenv("REPOSHIFT_AZURE_BUDGET_ID", str(budget["id"]))
    monkeypatch.setattr(azure_budget, "verify_live_policy", lambda policy: None)
    monkeypatch.setattr(azure_budget, "authentication_headers", lambda policy: {})

    def post(url, **kwargs):
        assert store.azure_spending(budget["id"])["unknown_microusd"] > 0
        assert "from urllib3" not in json.dumps(kwargs["json"])
        return httpx.Response(
            200,
            json={
                "model": "gpt-4.1-mini-2025-04-14",
                "usage": {"prompt_tokens": 100, "completion_tokens": 10},
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "tool_calls": [
                                {
                                    "type": "function",
                                    "function": {
                                        "name": "select_repair",
                                        "arguments": json.dumps({"actionId": action_id}),
                                    },
                                }
                            ]
                        },
                    }
                ],
            },
        )

    monkeypatch.setattr(azure_budget.httpx, "post", post)
    result = workflow.execute(store, store.claim("repair-worker", child["id"]))
    assert result["state"] == ("COMPLETE" if action_id == "0" else "FAILED"), result["error"]
    assert result["checkpoint"]["requests"] == 1
    assert store.azure_spending(budget["id"])["unknown_microusd"] == 0
    assert bool(result["checkpoint"]["plannedRecovery"]["repairs"]) == (action_id == "0")
