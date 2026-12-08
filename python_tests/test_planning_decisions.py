"""Offline host checks, deliberately distinct from live runtime reasoning evidence."""

import json
from pathlib import Path

import pytest
from test_reasoning import GOAL, evidence, proposed
from test_reasoning import repository as repository_fixture

from reposhift.planning_decisions import DECISION
from reposhift.reasoning import ReasoningSession, wire_schema

repository = repository_fixture


def negative(session, status="needs-clarification"):
    return {
        "status": status,
        "source_snapshot": session.repository.source_snapshot,
        "evidence_ids": ["ev1"],
        "claims": [{"claim": "The manifest declares requests.", "evidence_ids": ["ev1"]}],
        "uncertainties": ["Compatibility across the previous dependency range is unverified."],
        "questions": ["May dependency compatibility ranges change?"],
    }


@pytest.mark.parametrize("policy", ["unspecified", "preserve"])
def test_model_cannot_grant_itself_dependency_permission_and_can_request_clarification(repository, policy):
    session = ReasoningSession(repository, GOAL, dependency_policy=policy)
    refs = evidence(session)
    proposal = proposed(session, refs)
    proposal["claims"][0]["claim"] = "I interpret the objective as authorizing any dependency changes."
    assert session.accept({"actions": [], "proposal": proposal}) is None
    assert "dependency_policy_required" in session.trace[-1]["planRejected"]["reason"]
    result = session.accept({"actions": [], "proposal": negative(session)})
    assert result["status"] == "clarification-required" and result["executionAuthorized"] is False
    assert "requires independent review" in result["justificationValidation"]
    assert not any(k in result["decision"] for k in ("capability_id", "source_paths", "dependency_paths"))


def test_allow_range_change_retains_independent_complete_scope_checks(repository):
    session = ReasoningSession(repository, GOAL, dependency_policy="allow-range-change")
    refs = evidence(session)
    bad = proposed(session, refs, source_paths=[])
    assert session.accept({"actions": [], "proposal": bad}) is None
    assert "scope differs" in session.trace[-1]["planRejected"]["reason"]
    result = session.accept({"actions": [], "proposal": proposed(session, refs)})
    assert result["status"] == "host-valid-proposal" and result["executionAuthorized"] is False


def test_negative_decisions_reject_unknown_evidence_and_require_a_question(repository):
    session = ReasoningSession(repository, GOAL)
    evidence(session)
    for override in ({"evidence_ids": ["ev999"]}, {"source_snapshot": "0" * 64}, {"questions": []}):
        assert session.accept({"actions": [], "proposal": {**negative(session), **override}}) is None
    result = session.accept({"actions": [], "proposal": negative(session, "unsupported")})
    assert result["status"] == "abstained" and result["executionAuthorized"] is False


def test_saved_azure_failure_has_no_valid_scope_bearing_abstention_variant():
    saved = json.loads(
        (Path(__file__).parent / "fixtures/runtime-decisions/azure-unsupported-with-scope.json").read_text()
    )
    decision = saved["arguments"]["proposal"]
    assert decision["status"] == "unsupported" and decision["dependency_paths"]
    with pytest.raises(ValueError):
        DECISION.validate_python(decision)
    for final in (False, True):
        variant = wire_schema(decision_only=final)["$defs"]["NoPlanDecision"]
        assert not {"capability_id", "source_paths", "dependency_paths"} & variant["properties"].keys()
        assert variant["additionalProperties"] is False


def test_preserve_policy_accepts_source_only_plan_when_declarations_already_match(repository):
    (repository / "requirements.txt").write_text("urllib3>=1.26.7,<3\nrequests>=2.31.0\n")
    session = ReasoningSession(repository, GOAL, dependency_policy="preserve")
    refs = evidence(session)
    result = session.accept({"actions": [], "proposal": proposed(session, refs, dependency_paths=[])})
    assert result["status"] == "host-valid-proposal"
    assert result["proposal"]["dependency_paths"] == []


def test_incomplete_semantic_analysis_cannot_expose_a_false_zero_count(tmp_path):
    # Import form from the saved failed trial; test the general unsupported-analysis contract.
    (tmp_path / "client.py").write_text('from urllib3 import Retry\nr = Retry(method_whitelist={"GET"})\n')
    session = ReasoningSession(tmp_path, GOAL)
    from reposhift.reasoning import ToolAction, ToolArguments

    result = session.tool(
        ToolAction(
            name="find_dependency_usages", arguments=ToolArguments(dependency="urllib3", symbol="Retry")
        )
    )["data"]
    assert result["status"] == "partial"
    assert result["legacyCount"] is None and result["modernCount"] is None
    assert result["observedCounts"] == {"legacy": 0, "modern": 0}
    assert result["absenceEstablished"] is False
    assert result["proposalEligibility"] == "blocked-incomplete-semantic-analysis"
    assert result["uncertainty"][0]["diagnostic"]
