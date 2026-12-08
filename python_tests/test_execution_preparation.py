"""Offline preparation checks. All container commands use an offline stub."""

import json
from copy import deepcopy

import pytest

from reposhift import execution_preparation as draft
from reposhift import python_retry, retry_upgrade
from reposhift.capabilities import compile_proposal
from reposhift.investigation import RepositorySession, SourceDriftError


@pytest.mark.parametrize("req", ["requests", "requests>=2.17.3,<3", "Requests==2.31.0"])
def test_visible_declarations_admit_the_fixed_matrix(req):
    files = {
        "requirements.txt": f"{req}\n",
        "setup.py": (
            "from setuptools import setup\n"
            "setup(install_requires=['requests>=2.17.3'], python_requires='>=3.8')\n"
        ),
        "pyproject.toml": "[project]\nrequires-python = '>=3.10,<3.12'\n",
        "setup.cfg": "[options]\npython_requires = >=3.11.18\n",
    }
    assert draft.select_retry_environment(files, uses_requests_alias=True).requests == "2.31.0"


@pytest.mark.parametrize(
    "files,diagnostic",
    [
        ({"requirements.txt": "requests==2.16.0\n"}, "excludes pinned Requests"),
        ({"requirements.txt": 'requests>=2.17.3; python_version >= "3.9"\n'}, "unconditional"),
        ({"requirements.txt": "requests @ https://example.invalid/locked.whl\n"}, "unconditional"),
        ({"requirements.txt": "urllib3>=1.26.7,<3\n"}, "requires an unconditional Requests"),
        ({"requirements.txt": "requests\n", "setup.cfg": "[options]\npython_requires = >=3.12"}, "Python"),
        (
            {"requirements.txt": "requests\n", "pyproject.toml": '[project]\ndynamic = ["requires-python"]'},
            "Dynamic Python",
        ),
        (
            {
                "requirements.txt": "requests>=2.17.3\n",
                "setup.py": "import setuptools\nsetuptools.setup(install_requires=['requests<2.31'])\n",
            },
            "excludes pinned Requests",
        ),
    ],
)
def test_unclear_or_incompatible_matrix_declarations_are_rejected(files, diagnostic):
    with pytest.raises(ValueError, match=diagnostic):
        draft.select_retry_environment(files, uses_requests_alias=True)


@pytest.fixture(params=[python_retry, retry_upgrade], ids=["v1", "v2"])
def planning_artifact(tmp_path, request):
    root = tmp_path
    (root / "client.py").write_text(
        "from urllib3.util.retry import Retry\npolicy = Retry(method_whitelist={'GET'})\n"
    )
    dependency = "urllib3==1.25.11\n" if request.param is retry_upgrade else "requests>=2.17.3\n"
    (root / "requirements.txt").write_text(dependency)
    (root / "test_client.py").write_text("# Frozen original test source\n")
    session = RepositorySession(root)
    capability = request.param.CAPABILITY["id"]
    from reposhift.reasoning import ReasoningSession, ToolAction

    reasoning = ReasoningSession(root, "Modernize the client Retry API.")
    receipts = [
        session.execute("find_dependency_usages", {"dependency": "urllib3", "symbol": "Retry"}),
        session.execute("read_manifest", {"path": "requirements.txt"}),
        reasoning.tool(
            ToolAction.model_validate(
                {"name": "inspect_capability", "arguments": {"capability_id": capability}}
            )
        ),
    ]
    result = compile_proposal(
        {
            "status": "proposed",
            "source_snapshot": session.source_snapshot,
            "capability_id": capability,
            "source_paths": ["client.py"],
            "dependency_paths": ["requirements.txt"],
            "evidence_ids": [item["evidenceId"] for item in receipts],
            "claims": [],
            "uncertainties": [],
        },
        session,
        receipts,
    )
    return root, session, result


def test_preparation_revalidates_and_binds_source_plan_scope_and_capability(planning_artifact):
    root, session, result = planning_artifact
    preparation = draft.prepare_retry_execution(result, session)
    assert not preparation.executionAuthorized
    assert preparation.binding.planHash == result["planHash"]
    assert preparation.binding.sourceSnapshot == session.source_snapshot
    assert preparation.binding.capabilityId == result["proposal"]["capability_id"]
    assert preparation.binding.capabilityHash == result["capabilityContract"]["capabilityHash"]
    assert preparation.editablePaths == ("client.py", "requirements.txt")
    assert preparation.protectedTextHash == draft.core.snapshot(
        {"test_client.py": (root / "test_client.py").read_text()}
    )
    assert "test identities" in preparation.obligations.baseline
    assert "distribution RECORD" in preparation.obligations.wheel

    wrong_plan = {**result, "planHash": "a" * 64}
    with pytest.raises(ValueError, match="Canonical plan"):
        draft.prepare_retry_execution(wrong_plan, session)
    (root / "test_client.py").write_text("# changed test\n")
    with pytest.raises(SourceDriftError):
        draft.prepare_retry_execution(result, session)


def good_probe(version):
    return {
        "versions": {"python": "3.11.18", "requests": "2.31.0", "urllib3": version},
        "aliasIdentity": True,
        "defaultAllowedMethods": ["DELETE", "GET", "HEAD", "OPTIONS", "PUT", "TRACE"],
        "policy": {
            "retry": {"get429": True, "post429": True, "patch429": False, "get500": False},
            "remaining": [1, 0],
            "backoff": [0, 2],
            "exhausted": True,
        },
        "legacyControl": "equivalent-in-baseline" if version == "1.26.18" else "removed-in-target",
    }


def test_fixed_command_matrix_and_receipt_do_not_mount_or_authorize_application(
    planning_artifact, monkeypatch
):
    _, session, result = planning_artifact
    preparation = draft.prepare_retry_execution(result, session)
    calls = []
    image_id = "sha256:" + "9" * 64
    monkeypatch.setattr(draft.core, "resolve_image", lambda _profile: image_id)

    def isolated_command(args, *, timeout, guard=None):
        calls.append((args, timeout, guard))
        if args[1] == "rm":
            return {"code": 0, "output": ""}
        return {"code": 0, "output": draft._PROBE_PREFIX + json.dumps(good_probe(args[-1]))}

    monkeypatch.setattr(draft.core, "command", isolated_command)

    def owner():
        return None

    receipt = draft.probe_retry_environment(preparation, guard=owner)
    assert receipt.binding == preparation.binding and receipt.imageId == image_id
    assert not receipt.applicationVerified and not receipt.executionAuthorized
    assert [entry[0][1] for entry in calls] == ["run", "rm", "run", "rm"]
    runs = [(args, timeout, guard) for args, timeout, guard in calls if args[1] == "run"]
    assert [args[-1] for args, _, _ in runs] == ["1.26.18", "2.2.3"]
    for args, timeout, guard in runs:
        assert args[args.index("--network") + 1] == "none"
        assert args[args.index("--user") + 1] == "1000:1000"
        assert args[args.index("--pull") + 1] == "never"
        assert "--read-only" in args and "--mount" not in args and "-v" not in args
        assert timeout == 20 and guard is owner
        compile(args[-2], "trusted-embedded-probe", "exec")


def test_probe_rejects_success_without_complete_expected_evidence():
    with pytest.raises(ValueError, match="completion receipt"):
        draft._library_receipt({"code": 0, "output": ""}, "1.26.18")
    incorrect = deepcopy(good_probe("2.2.3"))
    incorrect["policy"]["retry"]["post429"] = False
    with pytest.raises(ValueError, match="behavior or identity"):
        draft._library_receipt({"code": 0, "output": draft._PROBE_PREFIX + json.dumps(incorrect)}, "2.2.3")


@pytest.mark.parametrize("pin", ["3.10.16", "3.11", "3.11.18\n3.12.0"])
def test_interpreter_pin_must_admit_the_exact_prepared_environment(pin):
    with pytest.raises(ValueError, match="Interpreter pin"):
        draft.select_retry_environment({".python-version": pin}, uses_requests_alias=False)
    assert draft.select_retry_environment({".python-version": "3.11.18\n"}, uses_requests_alias=False)


def test_preparation_preview_is_source_bound_and_all_application_gates_remain_pending(planning_artifact):
    root, session, result = planning_artifact
    from reposhift.reasoning import ReasoningSession, ToolAction, ToolArguments

    reasoner = ReasoningSession(root, "Offline contract verification")
    for name, arguments in [
        ("find_dependency_usages", {"dependency": "urllib3", "symbol": "Retry"}),
        ("inspect_capability", {"capability_id": result["proposal"]["capability_id"]}),
        ("read_manifest", {"path": "requirements.txt"}),
    ]:
        reasoner.tool(ToolAction(name=name, arguments=ToolArguments(**arguments)))
    report = draft.preparation_report(result, session, reasoner.receipts, provenance={"runId": "offline"})
    assert report["binding"]["planHash"] == result["planHash"]
    assert sorted(edit["path"] for edit in report["preview"]["edits"]) == ["client.py", "requirements.txt"]
    assert report["verificationContract"]["completedChecks"] == []
    assert not report["executionAuthorized"] and not report["publicationAuthorized"]
    assert not report["applicationVerified"]
    changed = deepcopy(result)
    changed["capabilityContract"]["allowedFiles"].append("test_client.py")
    with pytest.raises(ValueError, match="recompiled"):
        draft.preparation_report(changed, session, reasoner.receipts, provenance={})
