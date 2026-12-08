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
