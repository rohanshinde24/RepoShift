"""Model-selected negative grounds checked against source-bound runtime evidence."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from .capabilities import (
    PlanProposal,
    compile_proposal,
    inspect_capability,
    list_capabilities,
    unsupported_dependency_authorities,
)
from .core import RETRY_ANALYSIS_CONTRACT, digest
from .transformations import RETRY_ADAPTERS

POLICIES = ("unspecified", "preserve", "allow-range-change")


class SourceProposal(PlanProposal):
    status: Literal["proposed"]


class CapabilityGround(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reason: Literal["capability-unavailable"]
    capability_evidence_id: str


class SemanticGround(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reason: Literal["incomplete-semantic-analysis", "no-matching-legacy-usage"]
    capability_evidence_id: str
    analysis_evidence_id: str


class DependencyGround(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reason: Literal["dependency-policy", "unsupported-dependency-metadata"]
    capability_evidence_id: str
    analysis_evidence_id: str
    manifest_evidence_ids: list[str] = Field(min_length=1, max_length=10)


DecisionGround = CapabilityGround | SemanticGround | DependencyGround


class AbstentionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["unsupported"]
    source_snapshot: str = Field(pattern="^[0-9a-f]{64}$")
    grounds: list[DecisionGround] = Field(min_length=1, max_length=4)


class ClarificationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["needs-clarification"]
    source_snapshot: str = Field(pattern="^[0-9a-f]{64}$")
    grounds: list[DependencyGround] = Field(min_length=1, max_length=4)
    questions: list[Literal["dependency-change-permission", "supported-dependency-range"]] = Field(
        min_length=1, max_length=2
    )


RuntimeDecision = SourceProposal | AbstentionDecision | ClarificationDecision
DECISION = TypeAdapter(Annotated[RuntimeDecision, Field(discriminator="status")])


def _negative(decision, session, receipts, aliases, policy):
    files = session.snapshot_files()
    if decision["source_snapshot"] != session.source_snapshot:
        raise ValueError("Decision source snapshot is stale")
    known = {item["evidenceId"]: item for item in receipts}

    def receipt(ref, tool):
        ref = aliases.get(ref, ref)
        item = known.get(ref)
        if not item or item["tool"] != tool:
            raise ValueError(f"Ground requires a known {tool} receipt")
        if item["sourceSnapshot"] != session.source_snapshot:
            raise ValueError("Decision evidence belongs to another source snapshot")
        return ref, item["data"]

    checked = []
    groups = set()
    shared_coverage = set()
    for ground in decision["grounds"]:
        cap_ref, cap = receipt(ground["capability_evidence_id"], "inspect_capability")
        if cap != inspect_capability(cap["id"]):
            raise ValueError("Capability evidence does not match the current registry")
        if cap.get("planningGroup"):
            groups.add(cap["planningGroup"])
        ground["capability_evidence_id"] = cap_ref
        adapter = RETRY_ADAPTERS.get(cap["id"])
        reason = ground["reason"]
        facts = {"capabilityId": cap["id"], "planningStatus": cap["planningStatus"]}
        if reason == "capability-unavailable":
            if adapter is not None or cap["planningStatus"] == "source-discoverable":
                raise ValueError(
                    "Selected capability is available for source planning; "
                    "execution status is not planning support"
                )
            if ground.get("analysis_evidence_id") is not None or ground.get("manifest_evidence_ids"):
                raise ValueError("Capability availability requires only its registry receipt")
            explanation = "The selected capability has no generalized source-plan compiler."
        else:
            if adapter is None:
                raise ValueError("This ground requires a registered source-planning adapter")
            analysis_ref, analysis = receipt(ground["analysis_evidence_id"], "find_dependency_usages")
            ground["analysis_evidence_id"] = analysis_ref
            if analysis.get("dependency") != "urllib3" or analysis.get("symbol") != "Retry":
                raise ValueError(
                    "Analysis evidence does not match the selected adapter's dependency and symbol"
                )
            if (
                cap.get("analysisContract") != RETRY_ANALYSIS_CONTRACT
                or analysis.get("analysisContract") != RETRY_ANALYSIS_CONTRACT
            ):
                raise ValueError("Semantic evidence does not establish this capability's analysis contract")
            facts["analysisStatus"] = analysis["status"]
            if reason == "incomplete-semantic-analysis":
                if analysis["status"] != "partial" or not analysis.get("uncertainty"):
                    raise ValueError("Cited semantic analysis is not incomplete")
                if ground.get("manifest_evidence_ids"):
                    raise ValueError("Semantic incompleteness requires capability and analysis receipts only")
                facts["diagnostics"] = analysis["uncertainty"]
                explanation = (
                    "The cited semantic analysis is incomplete and cannot satisfy this compiler's "
                    "complete-analysis prerequisite. This does not establish absence of usages."
                )
            elif reason == "no-matching-legacy-usage":
                if analysis["status"] != "supported" or analysis.get("legacyCount") != 0:
                    raise ValueError(
                        "No-match ground requires complete supported analysis with zero legacy occurrences"
                    )
                if ground.get("manifest_evidence_ids"):
                    raise ValueError("No-match ground requires capability and analysis receipts only")
                facts.update(legacyCount=0, semanticScope=analysis["scope"])
                explanation = (
                    "Complete analysis found no supported legacy occurrences "
                    "within the declared semantic scope. "
                    "This does not establish absence of all dependency usage."
                )
            else:
                session.require_complete_coverage("python")
                if analysis["status"] != "supported" or analysis.get("legacyCount", 0) <= 0:
                    raise ValueError("Dependency grounds require complete supported legacy-usage evidence")
                manifests = {}
                refs = []
                for ref in ground["manifest_evidence_ids"]:
                    identity, data = receipt(ref, "read_manifest")
                    path = data["path"]
                    if path in manifests or path not in files or data.get("sha256") != digest(files[path]):
                        raise ValueError("Duplicate, stale or invalid dependency authority evidence")
                    manifests[path] = data
                    refs.append(identity)
                ground["manifest_evidence_ids"] = refs
                dependencies = [p for p in ("requirements.txt", "setup.py") if p in files]
                unsupported = unsupported_dependency_authorities(files)
                if not set(dependencies) <= manifests.keys() or (not dependencies and not unsupported):
                    raise ValueError("Ground lacks read_manifest evidence for each root dependency authority")
                if unsupported:
                    if (
                        reason != "unsupported-dependency-metadata"
                        or not set(unsupported) <= manifests.keys()
                    ):
                        raise ValueError(
                            "Unsupported dependency authorities need their own metadata ground and receipts"
                        )
                    facts["unsupportedAuthorities"] = unsupported
                    explanation = (
                        "The selected compiler does not support the evidenced dependency authorities."
                    )
                else:
                    try:
                        edits = adapter.dependency_patch(files, dependencies)["edits"]
                    except ValueError as exc:
                        if reason != "unsupported-dependency-metadata":
                            raise ValueError(
                                "Cannot establish a permission blocker: "
                                "selected metadata contract is unsupported"
                            ) from exc
                        facts["metadataDiagnostic"] = str(exc)[:400]
                        explanation = "The selected compiler rejects the frozen dependency metadata."
                    else:
                        if reason != "dependency-policy":
                            raise ValueError("Selected compiler supports this dependency metadata")
                        if not edits or policy == "allow-range-change":
                            raise ValueError(
                                "No dependency-permission blocker exists for this capability and user policy"
                            )
                        declarations = [
                            d
                            for path, manifest in manifests.items()
                            if path in dependencies
                            for d in manifest.get("declaredDependencies", [])
                            if d["name"].lower().replace("_", "-") == "urllib3"
                        ]
                        facts.update(
                            dependencyPolicy=policy,
                            changedMetadata=sorted(e["path"] for e in edits),
                            rangeClarificationNeeded=not declarations
                            or any(not d.get("constraint") for d in declarations),
                        )
                        explanation = (
                            "The selected capability requires metadata changes "
                            "disallowed by the user dependency policy."
                        )
        if reason in {"dependency-policy", "unsupported-dependency-metadata"}:
            sibling_checks = []
            for sibling in list_capabilities():
                sibling_id = sibling["id"]
                if (
                    sibling.get("planningGroup") != cap.get("planningGroup")
                    or sibling.get("analysisContract") != cap.get("analysisContract")
                    or sibling_id not in RETRY_ADAPTERS
                ):
                    continue
                if unsupported:
                    blocker = "unsupported-dependency-metadata"
                else:
                    try:
                        sibling_edits = RETRY_ADAPTERS[sibling_id].dependency_patch(files, dependencies)[
                            "edits"
                        ]
                    except ValueError:
                        blocker = "unsupported-dependency-metadata"
                    else:
                        blocker = (
                            "dependency-policy" if sibling_edits and policy != "allow-range-change" else None
                        )
                sibling_checks.append({"capabilityId": sibling_id, "blocker": blocker})
                if blocker:
                    shared_coverage.add(sibling_id)
            facts["siblingChecks"] = sibling_checks
        if reason in {"incomplete-semantic-analysis", "no-matching-legacy-usage"}:
            siblings = [
                item["id"]
                for item in list_capabilities()
                if item.get("analysisContract") == cap.get("analysisContract")
                and cap.get("analysisContract") is not None
                and item.get("planningGroup") == cap.get("planningGroup")
                and item["planningStatus"] == "source-discoverable"
            ]
            facts["coveredCapabilities"] = siblings
            shared_coverage.update(siblings)
        checked.append({"reason": reason, "facts": facts, "explanation": explanation})
    covered = [item["facts"]["capabilityId"] for item in checked]
    if len(covered) != len(set(covered)):
        raise ValueError("Select one blocking ground per capability, without duplicates")
    required = {
        item["id"]
        for item in list_capabilities()
        if item.get("planningGroup") in groups and item["planningStatus"] == "source-discoverable"
    }
    if not required <= set(covered) | shared_coverage:
        raise ValueError(
            "Negative decision has not ruled out every source-planning sibling in the selected planningGroup"
        )
    reasons = {item["reason"] for item in checked}
    questions = decision.get("questions", [])
    if decision["status"] == "needs-clarification":
        if "dependency-policy" not in reasons or not questions or len(questions) != len(set(questions)):
            raise ValueError(
                "Clarification requires an evidenced dependency-policy blocker and distinct question codes"
            )
        if "dependency-change-permission" in questions and policy != "unspecified":
            raise ValueError(
                "Do not re-ask explicit dependency permission; ask for the supported range if unresolved"
            )
        if "supported-dependency-range" in questions and not any(
            item["reason"] == "dependency-policy" and item["facts"]["rangeClarificationNeeded"]
            for item in checked
        ):
            raise ValueError(
                "The dependency range is already declared; do not ask a redundant range question"
            )
    elif questions or ("dependency-policy" in reasons and policy != "preserve"):
        raise ValueError(
            "Dependency permission is a clarification, not unsupported capability; "
            "unsupported results have no questions"
        )
    return {
        "status": "clarification-required" if decision["status"] == "needs-clarification" else "abstained",
        "decisionSchemaVersion": 3,
        "decision": decision,
        "groundedReasons": checked,
        "questions": [
            {
                "dependency-change-permission": "May the declared dependency compatibility range change?",
                "supported-dependency-range": (
                    "Which dependency versions must remain supported "
                    "while preserving the current dependency policy?"
                ),
            }[question]
            for question in questions
        ],
        "executionAuthorized": False,
        "groundingValidation": (
            "Host-checked selected-capability prerequisites; "
            "broader objective suitability requires independent review"
        ),
    }


def compile_decision(value, session, receipts, aliases, dependency_policy):
    if dependency_policy not in POLICIES:
        raise ValueError("Invalid user dependency policy")
    decision = DECISION.validate_python(value).model_dump()
    if decision["status"] != "proposed":
        return _negative(decision, session, receipts, aliases, dependency_policy)
    decision["evidence_ids"] = [aliases.get(ref, ref) for ref in decision["evidence_ids"]]
    for claim in decision["claims"]:
        claim["evidence_ids"] = [aliases.get(ref, ref) for ref in claim["evidence_ids"]]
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


def admissible_source_capabilities(receipts, *, files=None, dependency_policy="unspecified"):
    """Advertise canonical preconditions, never an expected migration or agent decision."""
    available = [
        item["id"] for item in list_capabilities() if item["planningStatus"] == "source-discoverable"
    ]
    for item in receipts:
        if item["tool"] != "find_dependency_usages":
            continue
        data = item["data"]
        if (
            data.get("dependency") != "urllib3"
            or data.get("symbol") != "Retry"
            or data.get("analysisContract") != RETRY_ANALYSIS_CONTRACT
        ):
            continue
        if data.get("status") == "partial" or (
            data.get("status") == "supported" and data.get("legacyCount") == 0
        ):
            blocked = {
                cap["id"]
                for cap in list_capabilities()
                if cap.get("analysisContract") == RETRY_ANALYSIS_CONTRACT
            }
            available = [capability for capability in available if capability not in blocked]
    if files is not None:
        dependencies = [path for path in ("requirements.txt", "setup.py") if path in files]
        observed = {
            item["data"].get("path"): item["data"].get("sha256")
            for item in receipts
            if item["tool"] == "read_manifest"
        }
        if dependencies and all(observed.get(path) == digest(files[path]) for path in dependencies):
            unsupported = unsupported_dependency_authorities(files)
            for capability in list(available):
                adapter = RETRY_ADAPTERS.get(capability)
                if adapter is None:
                    continue
                if unsupported:
                    available.remove(capability)
                    continue
                try:
                    edits = adapter.dependency_patch(files, dependencies)["edits"]
                except ValueError:
                    available.remove(capability)
                else:
                    if edits and dependency_policy != "allow-range-change":
                        available.remove(capability)
    return available
