"""Offline host checks, deliberately distinct from live runtime reasoning evidence."""

import json
from pathlib import Path

import pytest
from test_reasoning import GOAL, evidence, proposed
from test_reasoning import repository as repository_fixture

from reposhift.planning_decisions import DECISION
from reposhift.reasoning import ReasoningSession, ToolAction, ToolArguments, wire_schema

repository = repository_fixture


def negative(session, status="needs-clarification"):
    extra = session.tool(
        ToolAction(
            name="inspect_capability", arguments=ToolArguments(capability_id="urllib3-retry-upgrade-v2")
        )
    )
    return {
        "status": status,
        "source_snapshot": session.repository.source_snapshot,
        "grounds": [
            {
                "reason": "dependency-policy",
                "capability_evidence_id": "ev2",
                "analysis_evidence_id": "ev1",
                "manifest_evidence_ids": ["ev3"],
            },
            {
                "reason": "dependency-policy",
                "capability_evidence_id": extra["evidenceId"],
                "analysis_evidence_id": "ev1",
                "manifest_evidence_ids": ["ev3"],
            },
        ],
        "questions": [
            "dependency-change-permission"
            if session.dependency_policy == "unspecified"
            else "supported-dependency-range"
        ],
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
    assert "requires independent review" in result["groundingValidation"]
    assert result["groundedReasons"][0]["reason"] == "dependency-policy"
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
    bad = negative(session)
    bad["grounds"][0]["capability_evidence_id"] = "ev999"
    assert session.accept({"actions": [], "proposal": bad}) is None
    for override in ({"source_snapshot": "0" * 64}, {"questions": []}, {"questions": [""]}):
        assert session.accept({"actions": [], "proposal": {**negative(session), **override}}) is None
    bad = negative(session, "unsupported")
    bad["questions"] = []
    assert session.accept({"actions": [], "proposal": bad}) is None
    assert "questions" in session.trace[-1]["planRejected"]["reason"]
    bad.pop("questions")
    assert session.accept({"actions": [], "proposal": bad}) is None
    assert "clarification" in session.trace[-1]["planRejected"]["reason"]


def test_saved_azure_failure_has_no_valid_scope_bearing_abstention_variant():
    saved = json.loads(
        (Path(__file__).parent / "fixtures/runtime-decisions/azure-unsupported-with-scope.json").read_text()
    )
    decision = saved["arguments"]["proposal"]
    assert decision["status"] == "unsupported" and decision["dependency_paths"]
    with pytest.raises(ValueError):
        DECISION.validate_python(decision)
    for final in (False, True):
        variant = wire_schema(decision_only=final)["$defs"]["AbstentionDecision"]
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


def partial_decision(session):
    session.bootstrap()
    analysis = session.tool(
        ToolAction(
            name="find_dependency_usages", arguments=ToolArguments(dependency="urllib3", symbol="Retry")
        )
    )
    caps = [r for r in session.receipts if r["tool"] == "inspect_capability"]
    return {
        "status": "unsupported",
        "source_snapshot": session.repository.source_snapshot,
        "grounds": [
            {
                "reason": "incomplete-semantic-analysis",
                "capability_evidence_id": r["evidenceId"],
                "analysis_evidence_id": analysis["evidenceId"],
            }
            for r in caps
        ],
    }


def test_partial_ground_reports_limitation_not_absence_and_never_authorizes_edits(tmp_path):
    (tmp_path / "service.py").write_text('from urllib3 import Retry\nx = Retry(method_whitelist={"GET"})\n')
    session = ReasoningSession(tmp_path, GOAL, dependency_policy="allow-range-change")
    decision = partial_decision(session)
    result = session.accept({"actions": [], "proposal": decision})
    assert result["status"] == "abstained" and not result["executionAuthorized"]
    assert result["decisionSchemaVersion"] == 3 and len(result["groundedReasons"]) == 2
    assert all("does not establish absence" in g["explanation"] for g in result["groundedReasons"])
    assert "claims" not in result["decision"] and "uncertainties" not in result["decision"]
    assert result["groundedReasons"][0]["facts"]["diagnostics"][0]["path"] == "service.py"


def test_supported_source_cannot_be_laundered_into_incomplete_or_unavailable_ground(repository):
    session = ReasoningSession(repository, GOAL, dependency_policy="allow-range-change")
    decision = partial_decision(session)
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "not incomplete" in session.trace[-1]["planRejected"]["reason"]
    for ground in decision["grounds"]:
        ground.update(reason="capability-unavailable")
        ground.pop("analysis_evidence_id")
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "available for source planning" in session.trace[-1]["planRejected"]["reason"]


def test_permission_cannot_be_invented_or_reasked_when_already_explicit(repository):
    session = ReasoningSession(repository, GOAL, dependency_policy="allow-range-change")
    evidence(session)
    assert session.accept({"actions": [], "proposal": negative(session)}) is None
    assert "No dependency-permission blocker" in session.trace[-1]["planRejected"]["reason"]
    session = ReasoningSession(repository, GOAL, dependency_policy="preserve")
    evidence(session)
    decision = negative(session)
    decision["questions"] = ["dependency-change-permission"]
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "Do not re-ask" in session.trace[-1]["planRejected"]["reason"]


def test_one_failed_sibling_does_not_prove_all_available_capabilities_unsupported(repository):
    (repository / "requirements.txt").write_text("urllib3==1.25.11\nrequests>=2.31.0\n")
    session = ReasoningSession(repository, GOAL, dependency_policy="allow-range-change")
    refs = evidence(session)
    decision = {
        "status": "unsupported",
        "source_snapshot": session.repository.source_snapshot,
        "grounds": [
            {
                "reason": "unsupported-dependency-metadata",
                "capability_evidence_id": refs[1],
                "analysis_evidence_id": refs[0],
                "manifest_evidence_ids": [refs[2]],
            }
        ],
    }
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "every source-planning sibling" in session.trace[-1]["planRejected"]["reason"]
    sibling = session.tool(
        ToolAction(
            name="inspect_capability", arguments=ToolArguments(capability_id="urllib3-retry-upgrade-v2")
        )
    )
    decision["grounds"].append({**decision["grounds"][0], "capability_evidence_id": sibling["evidenceId"]})
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "supports this dependency metadata" in session.trace[-1]["planRejected"]["reason"]


def test_irrelevant_receipts_duplicates_and_other_source_evidence_cannot_support_ground(tmp_path):
    (tmp_path / "a.py").write_text('from urllib3 import Retry\nx = Retry(method_whitelist={"GET"})\n')
    session = ReasoningSession(tmp_path, GOAL)
    decision = partial_decision(session)
    from copy import deepcopy

    for change in ("wrong-tool", "duplicate", "wrong-query", "other-source"):
        value = deepcopy(decision)
        if change == "wrong-tool":
            value["grounds"][0]["analysis_evidence_id"] = value["grounds"][0]["capability_evidence_id"]
        if change == "duplicate":
            value["grounds"].append(value["grounds"][0])
        if change == "wrong-query":
            receipt = session.tool(
                ToolAction(
                    name="find_dependency_usages",
                    arguments=ToolArguments(dependency="requests", symbol="Retry"),
                )
            )
            value["grounds"][0]["analysis_evidence_id"] = receipt["evidenceId"]
        if change == "other-source":
            session.receipts[-1]["sourceSnapshot"] = "0" * 64
            value["grounds"][0]["analysis_evidence_id"] = session.receipts[-1]["evidenceId"]
        assert session.accept({"actions": [], "proposal": value}) is None


@pytest.mark.parametrize("filename", ["azure-partial-false-absence.json", "azure-paissa-extra-claims.json"])
def test_saved_citation_laundering_responses_cannot_be_counted_as_grounded_decisions(filename):
    saved = json.loads((Path(__file__).parent / "fixtures/runtime-decisions" / filename).read_text())
    proposal = saved["arguments"]["proposal"]
    assert proposal["status"] == "unsupported" and proposal["claims"] and proposal["evidence_ids"]
    with pytest.raises(ValueError):
        DECISION.validate_python(proposal)


def test_unsupported_metadata_ground_requires_actual_authority_evidence(tmp_path):
    (tmp_path / "client.py").write_text(
        'from urllib3.util.retry import Retry\nx=Retry(method_whitelist={"GET"})\n'
    )
    (tmp_path / "pyproject.toml").write_text('[project]\nname="sample"\ndependencies=["urllib3"]\n')
    session = ReasoningSession(tmp_path, GOAL)
    session.bootstrap()
    usage = session.tool(
        ToolAction(
            name="find_dependency_usages", arguments=ToolArguments(dependency="urllib3", symbol="Retry")
        )
    )
    manifest = next(r for r in session.receipts if r["tool"] == "read_manifest")
    caps = [r for r in session.receipts if r["tool"] == "inspect_capability"]
    decision = {
        "status": "unsupported",
        "source_snapshot": session.repository.source_snapshot,
        "grounds": [
            {
                "reason": "unsupported-dependency-metadata",
                "capability_evidence_id": r["evidenceId"],
                "analysis_evidence_id": usage["evidenceId"],
                "manifest_evidence_ids": [manifest["evidenceId"]],
            }
            for r in caps
        ],
    }
    result = session.accept({"actions": [], "proposal": decision})
    assert result["status"] == "abstained"
    assert all(g["facts"]["unsupportedAuthorities"] == ["pyproject.toml"] for g in result["groundedReasons"])
    manifest["data"]["sha256"] = "0" * 64
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "stale or invalid" in session.trace[-1]["planRejected"]["reason"]


@pytest.mark.parametrize("capability_id", ["urllib3-retry-api-v1", "urllib3-retry-upgrade-v2"])
def test_planning_only_status_is_not_an_unavailable_capability(repository, capability_id):
    session = ReasoningSession(repository, GOAL)
    cap = session.tool(
        ToolAction(name="inspect_capability", arguments=ToolArguments(capability_id=capability_id))
    )
    decision = {
        "status": "unsupported",
        "source_snapshot": session.repository.source_snapshot,
        "grounds": [
            {
                "reason": "capability-unavailable",
                "capability_evidence_id": cap["evidenceId"],
            }
        ],
    }
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "available for source planning" in session.trace[-1]["planRejected"]["reason"]


def test_known_blocked_source_choice_is_removed_from_wire_without_choosing_negative_reason(tmp_path):
    from reposhift.planning_decisions import admissible_source_capabilities

    (tmp_path / "client.py").write_text('from urllib3 import Retry\nx=Retry(method_whitelist={"GET"})\n')
    session = ReasoningSession(tmp_path, GOAL)
    assert len(admissible_source_capabilities(session.receipts)) == 2
    decision = partial_decision(session)
    assert admissible_source_capabilities(session.receipts) == []
    request = json.loads(session.request()[-1]["content"])
    assert request["sourceCapabilities"] == [] and "expectedReason" not in request
    for final in (False, True):
        schema = wire_schema(decision_only=final, source_capabilities=[])
        assert "SourceProposal" not in schema["$defs"]
        assert "SemanticGround" in schema["$defs"]
    assert session.accept({"actions": [], "proposal": decision})["status"] == "abstained"


def test_no_match_ground_is_scoped_and_cannot_be_used_with_partial_analysis(tmp_path):
    from reposhift.planning_decisions import admissible_source_capabilities

    (tmp_path / "client.py").write_text("value=1\n")
    session = ReasoningSession(tmp_path, GOAL)
    decision = partial_decision(session)
    for g in decision["grounds"]:
        g["reason"] = "no-matching-legacy-usage"
    result = session.accept({"actions": [], "proposal": decision})
    assert result["status"] == "abstained"
    assert all("within the declared semantic scope" in g["explanation"] for g in result["groundedReasons"])
    assert admissible_source_capabilities(session.receipts) == []
    (tmp_path / "client.py").write_text('from urllib3 import Retry\nx=Retry(method_whitelist={"GET"})\n')
    session = ReasoningSession(tmp_path, GOAL)
    decision = partial_decision(session)
    for g in decision["grounds"]:
        g["reason"] = "no-matching-legacy-usage"
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "zero legacy occurrences" in session.trace[-1]["planRejected"]["reason"]


def test_unknown_search_does_not_hide_supported_capabilities(repository):
    from reposhift.planning_decisions import admissible_source_capabilities

    session = ReasoningSession(repository, GOAL)
    session.tool(
        ToolAction(
            name="find_dependency_usages", arguments=ToolArguments(dependency="requests", symbol="Retry")
        )
    )
    assert len(admissible_source_capabilities(session.receipts)) == 2
    with pytest.raises(ValueError):
        wire_schema(source_capabilities=["invented"])
    with pytest.raises(ValueError):
        wire_schema(source_capabilities="wrong type")


def test_semantic_wire_cannot_request_unused_metadata_and_shared_proof_covers_siblings(tmp_path):
    saved = json.loads(
        (Path(__file__).parent / "fixtures/runtime-decisions/azure-ground-irrelevant-fields.json").read_text()
    )
    assert saved["arguments"]["proposal"]["grounds"][0]["manifest_evidence_ids"]
    with pytest.raises(ValueError):
        DECISION.validate_python(saved["arguments"]["proposal"])
    (tmp_path / "client.py").write_text('from urllib3 import Retry\nx=Retry(method_whitelist={"GET"})\n')
    session = ReasoningSession(tmp_path, GOAL)
    decision = partial_decision(session)
    decision["grounds"] = decision["grounds"][:1]
    result = session.accept({"actions": [], "proposal": decision})
    assert result["status"] == "abstained"
    assert set(result["groundedReasons"][0]["facts"]["coveredCapabilities"]) == {
        "urllib3-retry-api-v1",
        "urllib3-retry-upgrade-v2",
    }
    assert "manifest_evidence_ids" not in wire_schema()["$defs"]["SemanticGround"]["properties"]


def test_range_clarification_is_not_invented_for_explicitly_declared_range(repository):
    (repository / "requirements.txt").write_text("urllib3==1.25.11\nrequests>=2.31.0\n")
    session = ReasoningSession(repository, GOAL, dependency_policy="preserve")
    evidence(session)
    decision = negative(session)
    decision["grounds"][0]["reason"] = "unsupported-dependency-metadata"
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "already declared" in session.trace[-1]["planRejected"]["reason"]
    decision.update(status="unsupported")
    decision.pop("questions")
    assert session.accept({"actions": [], "proposal": decision})["status"] == "abstained"


def test_semantic_contract_identity_is_required_before_sharing_blockers(tmp_path):
    (tmp_path / "a.py").write_text('from urllib3 import Retry\nx=Retry(method_whitelist={"GET"})\n')
    session = ReasoningSession(tmp_path, GOAL)
    decision = partial_decision(session)
    receipt = next(r for r in session.receipts if r["tool"] == "find_dependency_usages")
    receipt["data"]["analysisContract"] = "different-semantics"
    assert session.accept({"actions": [], "proposal": decision}) is None
    assert "analysis contract" in session.trace[-1]["planRejected"]["reason"]


def test_observed_metadata_and_policy_gate_wire_before_last_call(repository):
    from reposhift.planning_decisions import admissible_source_capabilities

    session = ReasoningSession(repository, GOAL, dependency_policy="preserve")
    assert (
        len(
            admissible_source_capabilities(
                session.receipts, files=session.repository.snapshot_files(), dependency_policy="preserve"
            )
        )
        == 2
    )
    evidence(session)
    assert (
        admissible_source_capabilities(
            session.receipts, files=session.repository.snapshot_files(), dependency_policy="preserve"
        )
        == []
    )
    assert (
        len(
            admissible_source_capabilities(
                session.receipts,
                files=session.repository.snapshot_files(),
                dependency_policy="allow-range-change",
            )
        )
        == 2
    )
    decision = negative(session)
    decision["grounds"] = decision["grounds"][:1]
    result = session.accept({"actions": [], "proposal": decision})
    assert result["status"] == "clarification-required"
    checks = result["groundedReasons"][0]["facts"]["siblingChecks"]
    assert len(checks) == 2 and all(c["blocker"] == "dependency-policy" for c in checks)


def test_wire_evidence_choices_are_typed_and_explicit_policy_filters_clarification(repository):
    session = ReasoningSession(repository, GOAL, dependency_policy="preserve")
    evidence(session)
    schema = wire_schema(
        decision_only=True,
        source_capabilities=[],
        evidence_choices=session.evidence_choices(),
        question_choices=session.question_choices(),
    )
    semantic = schema["$defs"]["SemanticGround"]["properties"]
    assert semantic["capability_evidence_id"]["enum"] == ["ev2"]
    assert semantic["analysis_evidence_id"]["enum"] == ["ev1"]
    dependency = schema["$defs"]["DependencyGround"]["properties"]
    assert dependency["manifest_evidence_ids"]["items"]["enum"] == ["ev3"]
    assert schema["$defs"]["ClarificationDecision"]["properties"]["questions"]["items"]["enum"] == [
        "supported-dependency-range"
    ]
    assert "questions" not in schema["$defs"]["AbstentionDecision"]["properties"]
    session.dependency_policy = "allow-range-change"
    schema = wire_schema(
        decision_only=True, source_capabilities=[], question_choices=session.question_choices()
    )
    assert "ClarificationDecision" not in schema["$defs"]


def test_grounding_feedback_reports_selected_disposition_not_unrelated_positive_fields(repository):
    session = ReasoningSession(repository, GOAL)
    evidence(session)
    value = negative(session, "unsupported")
    assert session.accept({"actions": [], "proposal": value}) is None
    reason = session.trace[-1]["planRejected"]["reason"]
    assert "questions" in reason and "SourceProposal.source_paths" not in reason


def test_saved_positive_request_fits_original_token_room_without_relaxing_limits():
    from copy import deepcopy

    from reposhift.azure_budget import text_request_token_bound
    from reposhift.investigation import InvestigationBudgetError
    from reposhift.reasoning import fit_request_context

    saved = json.loads(
        (Path(__file__).parent / "fixtures/runtime-decisions/azure-positive-context-budget.json").read_text()
    )
    old = saved["body"]
    room = saved["remainingTokenRoom"]
    with pytest.raises(InvestigationBudgetError):
        fit_request_context(old, room)
    body = deepcopy(old)

    def remove_titles(x):
        if isinstance(x, dict):
            return {k: remove_titles(v) for k, v in x.items() if k != "title"}
        if isinstance(x, list):
            return [remove_titles(v) for v in x]
        return x

    for tool in body["tools"]:
        tool["function"]["parameters"] = remove_titles(tool["function"]["parameters"])
    context = json.loads(old["messages"][-1]["content"])
    generated = wire_schema(
        decision_only=False,
        source_capabilities=context["sourceCapabilities"],
        evidence_choices=context["evidenceChoicesByTool"],
        question_choices=[],
    )
    assert generated == body["tools"][0]["function"]["parameters"]
    body["tools"][0]["function"]["parameters"] = generated
    fitted = fit_request_context(body, room)
    assert fitted["max_completion_tokens"] == 8000
    assert text_request_token_bound(fitted) <= room < 100000
    before = json.loads(old["messages"][-1]["content"])
    after = json.loads(fitted["messages"][-1]["content"])
    for field in (
        "objective",
        "dependencyPolicy",
        "sourceSnapshot",
        "sourceCapabilities",
        "evidenceChoicesByTool",
    ):
        assert before[field] == after[field]
    assert all("title" not in str(schema) for schema in [wire_schema()])
