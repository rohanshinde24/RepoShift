"""Offline checks for policy failures that must stop or reject a planning step."""

from types import SimpleNamespace

import pytest
from test_retry_upgrade_integration import DIRECT, V2, planning_case, proposal

from reposhift import capabilities
from reposhift.investigation import InvestigationBudgetError, RepositorySession, SourceDriftError
from reposhift.reasoning import ReasoningSession


@pytest.mark.parametrize(
    "payload",
    [
        {"actions": [{"name": "shell", "arguments": {}}], "proposal": {}},
        {"actions": [{"name": "shell", "arguments": {}}], "proposal": None, "extra": True},
        {"actions": {"name": "shell", "arguments": {}}, "proposal": None},
        {
            "actions": [
                {"name": "inspect_repository", "arguments": {}},
                {"name": "shell", "arguments": {}},
            ],
            "proposal": None,
        },
    ],
)
def test_forbidden_tool_is_fatal_before_malformed_response_feedback(tmp_path, payload):
    (tmp_path / "app.py").write_text("# Isolated synthetic source\n")
    session = ReasoningSession(tmp_path, "Inspect a synthetic source tree.")
    with pytest.raises(ValueError, match="Unauthorized tool"):
        session.accept(payload)
    assert not session.receipts and session.tool_calls == 0
    assert session.trace == [{"toolRejected": {"name": "shell", "fatal": True, "code": "unauthorized_tool"}}]


@pytest.mark.parametrize(
    "authority",
    ["constraints.txt", "constraints-prod.in", "requirements-prod.in", "pdm.lock", "service/pylock.toml"],
)
def test_inventoried_python_authorities_cannot_disappear_from_validated_scope(tmp_path, authority):
    path = tmp_path / authority
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("urllib3==1.25.11\n")
    session = planning_case(tmp_path, "urllib3<2")
    build = session.repository.execute("inspect_build_configuration")["data"]
    assert authority in build["manifests"]
    with pytest.raises(ValueError, match="unsupported dependency authorities"):
        capabilities.compile_proposal(proposal(session, V2), session.repository, session.receipts)


@pytest.mark.parametrize("path", ["client_test.py", "python_tests/helper.py", "testing/http_checks.py"])
def test_discovered_test_source_is_never_owned_by_a_retry_plan(tmp_path, path):
    test = tmp_path / path
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text(DIRECT)
    session = planning_case(tmp_path, "urllib3<2")
    assert path in session.repository.execute("discover_tests")["data"]["paths"]
    proposed = proposal(session, V2)
    proposed["source_paths"].append(path)
    with pytest.raises(ValueError, match="Legacy Retry usage in protected tests"):
        capabilities.compile_proposal(proposed, session.repository, session.receipts)


@pytest.mark.parametrize("ticks", [(0, 11), (0, 0, 0, 0, 11)])
def test_semantic_compilation_deadline_cannot_become_model_feedback(tmp_path, monkeypatch, ticks):
    session = planning_case(tmp_path, "urllib3<2")
    monotonic = iter(ticks).__next__
    monkeypatch.setattr(capabilities, "time", SimpleNamespace(monotonic=monotonic))
    with pytest.raises(InvestigationBudgetError, match="semantic compilation time budget"):
        session.accept({"actions": [], "proposal": proposal(session, V2)})
    assert not any("planRejected" in item or "hostValidation" in item for item in session.trace)


def test_link_added_after_initial_snapshot_invalidates_recognized_authority(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    (root / "module.py").write_text("value = 1\n")
    outside = tmp_path / "external.txt"
    outside.write_text("urllib3==1.25.11\n")
    session = RepositorySession(root)
    (root / "requirements.txt").symlink_to(outside)
    with pytest.raises(SourceDriftError, match="symbolic or hard link"):
        session.verify_snapshot()
