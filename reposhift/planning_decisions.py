"""Runtime decisions and user-owned permissions, independent of migration recipes."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from .capabilities import GroundedClaim, PlanProposal, compile_proposal
from .transformations import RETRY_ADAPTERS

POLICIES = ("unspecified", "preserve", "allow-range-change")


class SourceProposal(PlanProposal):
    status: Literal["proposed"]


class NoPlanDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["unsupported", "needs-clarification"]
    source_snapshot: str = Field(pattern="^[0-9a-f]{64}$")
    evidence_ids: list[str] = Field(min_length=1, max_length=24)
    claims: list[GroundedClaim] = Field(min_length=1, max_length=12)
    uncertainties: list[str] = Field(max_length=12)
    questions: list[str] = Field(max_length=4)


RuntimeDecision = SourceProposal | NoPlanDecision
DECISION = TypeAdapter(RuntimeDecision)


def compile_decision(value, session, receipts, aliases, dependency_policy):
    decision = DECISION.validate_python(value).model_dump()
    decision["evidence_ids"] = [aliases.get(ref, ref) for ref in decision["evidence_ids"]]
    for claim in decision["claims"]:
        claim["evidence_ids"] = [aliases.get(ref, ref) for ref in claim["evidence_ids"]]
    if decision["status"] != "proposed":
        session.snapshot_files()
        known = {item["evidenceId"]: item for item in receipts}
        references = set(decision["evidence_ids"])
        references.update(ref for claim in decision["claims"] for ref in claim["evidence_ids"])
        if decision["source_snapshot"] != session.source_snapshot or not references <= known.keys():
            raise ValueError("Unknown decision evidence or source snapshot")
        if any(known[ref]["sourceSnapshot"] != session.source_snapshot for ref in references):
            raise ValueError("Decision evidence belongs to another source snapshot")
        if decision["status"] == "needs-clarification" and not decision["questions"]:
            raise ValueError("A clarification decision requires a concrete user question")
        return {
            "status": "clarification-required"
            if decision["status"] == "needs-clarification"
            else "abstained",
            "decision": decision,
            "executionAuthorized": False,
            "justificationValidation": (
                "Evidence references validated; narrative justification requires independent review"
            ),
        }
    result = compile_proposal(decision, session, receipts)
    adapter = RETRY_ADAPTERS[decision["capability_id"]]
    edits = adapter.dependency_patch(
        session.snapshot_files(), result["capabilityContract"]["dependencyFiles"]
    )["edits"]
    if edits and dependency_policy != "allow-range-change":
        raise ValueError(
            "dependency_policy_required: proposal changes a dependency declaration; "
            f"user dependency policy is {dependency_policy}. Do not infer permission from your own "
            "interpretation. Investigate an alternative without metadata changes, or return an "
            "evidence-backed needs-clarification/unsupported decision."
        )
    return result
