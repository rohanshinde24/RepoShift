import copy

import pytest

from reposhift import core, python_retry
from reposhift.planned_repairs import apply_action, compatibility_diagnostics

SOURCE = (
    "from urllib3.util import Retry as Policy\n"
    "timeout = 15  # protected surrounding source\n"
    "def build():\n"
    "    return Policy(total=3, method_whitelist=list(Policy.DEFAULT_METHOD_WHITELIST)+['POST'])\n"
)
MATRIX = {
    label: {
        "retryApi": {
            "constructorParameters": ["allowed_methods"],
            "classAttributes": ["DEFAULT_ALLOWED_METHODS"],
        }
    }
    for label in ("baseline", "target")
}


def test_combined_diagnostics_find_both_masked_errors_and_apply_atomic_semantic_action():
    files = {"app.py": SOURCE}
    diagnostic = compatibility_diagnostics(files, ["app.py"], MATRIX)
    assert {item["name"] for item in diagnostic["issues"]} == {
        "method_whitelist",
        "DEFAULT_METHOD_WHITELIST",
    }
    assert all(item["unsupportedEnvironments"] == ["baseline", "target"] for item in diagnostic["issues"])
    assert len(diagnostic["availableActions"]) == 1
    before = {"app.py": (SOURCE.encode(), 0o755), "asset.bin": (b"\x00\xff", 0o644)}
    after = apply_action(before, {"actions": diagnostic["availableActions"]}, ["app.py"])
    expected = SOURCE.replace("method_whitelist=", "allowed_methods=").replace(
        "DEFAULT_METHOD_WHITELIST",
        "DEFAULT_ALLOWED_METHODS",
    )
    assert after == {"app.py": (expected.encode(), 0o755), "asset.bin": before["asset.bin"]}
    assert python_retry.assertions({"app.py": expected}, ["app.py"])
    with pytest.raises(ValueError, match="changed"):
        apply_action(after, {"actions": diagnostic["availableActions"]}, ["app.py"])


@pytest.mark.parametrize("mutation", ["path", "sourceHash", "capabilityHash", "tool", "content"])
def test_typed_actions_reject_stale_unowned_and_freeform_inputs(mutation):
    action = compatibility_diagnostics({"app.py": SOURCE}, ["app.py"], MATRIX)["availableActions"][0]
    action = {**action, mutation: "../../outside.py" if mutation == "path" else "x" * 64}
    with pytest.raises(ValueError):
        apply_action({"app.py": (SOURCE.encode(), 0o644)}, {"actions": [action]}, ["app.py"])


def test_atomic_action_is_not_offered_when_either_replacement_is_unsupported():
    matrix = copy.deepcopy(MATRIX)
    matrix["target"]["retryApi"]["classAttributes"] = ["OTHER_ATTRIBUTE"]
    diagnostic = compatibility_diagnostics({"app.py": SOURCE}, ["app.py"], matrix)
    assert len(diagnostic["issues"]) == 2
    assert not diagnostic["availableActions"]


def test_full_source_edits_and_multiple_actions_are_rejected():
    before = {"app.py": (SOURCE.encode(), 0o644)}
    with pytest.raises(ValueError, match="forbidden"):
        apply_action(before, {"edits": [{"path": "app.py", "content": "pass"}]}, ["app.py"])
    action = {
        "tool": "modernize_retry_api",
        "path": "app.py",
        "sourceHash": core.digest(SOURCE),
        "capabilityHash": python_retry.capability_hash(),
    }
    with pytest.raises(ValueError, match="One source-bound"):
        apply_action(before, {"actions": [action, action]}, ["app.py"])


def test_fault_worker_rejects_unbound_run_before_claim_or_artifact(monkeypatch, tmp_path):
    import json

    from control_helpers import load_control_module

    from reposhift.engine import ENGINE, PROTOCOL_VERSION

    control = load_control_module()

    (tmp_path / "control.json").write_text(json.dumps({"runId": "different-run"}))
    row = {
        "id": "run",
        "engine": ENGINE,
        "protocol_version": PROTOCOL_VERSION,
        "input": {"planningRunId": "parent"},
    }
    parent = {
        "id": "parent",
        "engine": ENGINE,
        "protocol_version": PROTOCOL_VERSION,
        "input": {"engineeringFixture": True, "path": str(tmp_path / "source")},
    }

    class Store:
        def get(self, run_id):
            return row if run_id == "run" else parent

        def claim(self, *args):
            pytest.fail("Unbound fault worker must not claim a job")

        def artifact(self, *args):
            pytest.fail("Unbound fault worker must not write artifacts")

    monkeypatch.setattr(control, "Store", Store)
    with pytest.raises(ValueError, match="not bound"):
        control.worker("run", tmp_path, False)


def test_control_retains_preparation_failure_before_worker_exists(monkeypatch, tmp_path):
    import json

    from control_helpers import load_control_module

    control = load_control_module()

    class Store:
        def init(self):
            pass

    def fail(*args):
        raise RuntimeError("fixture preparation rejected")

    monkeypatch.setattr(control, "Store", Store)
    monkeypatch.setattr(control, "fixture_plan", fail)
    monkeypatch.setattr(control, "OUTPUT", tmp_path / "controls")
    monkeypatch.setattr("sys.argv", ["control", "--case", "recovery"])
    with pytest.raises(RuntimeError, match="fixture preparation rejected"):
        control.main()
    reports = list((tmp_path / "controls").glob("*/summary.json"))
    assert len(reports) == 1
    report = json.loads(reports[0].read_text())
    assert report["controlPassed"] is False and report["terminalState"] is None
    assert report["error"]["message"] == "fixture preparation rejected"
