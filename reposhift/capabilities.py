"""Trusted capability metadata and source-bound proposal compilation, never model policy."""

import configparser
import time
import tomllib
from copy import deepcopy

from pydantic import BaseModel, ConfigDict, Field

from . import python_retry, retry_upgrade
from .core import RETRY_ANALYSIS_CONTRACT, RETRY_FAMILY, digest
from .investigation import InvestigationBudgetError, is_python_dependency_authority, is_test_path
from .planning import validate_plan
from .transformations import RETRY_ADAPTERS, requires_requests_alias_probe


class GroundedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    claim: str = Field(min_length=1, max_length=500)
    evidence_ids: list[str] = Field(min_length=1, max_length=8)


class PlanProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: str = Field(pattern="^(proposed|unsupported)$")
    source_snapshot: str = Field(pattern="^[0-9a-f]{64}$")
    capability_id: str | None
    source_paths: list[str] = Field(
        max_length=20,
        description=(
            "Implementation source files needing API edits; exclude dependency/build manifests "
            "even when they are Python files."
        ),
    )
    dependency_paths: list[str] = Field(
        max_length=10,
        description=(
            "Dependency manifest files needing metadata edits; include a setup script here "
            "rather than source_paths when its dependency declaration changes."
        ),
    )
    evidence_ids: list[str] = Field(
        min_length=1,
        max_length=24,
        description=(
            "Include the selected inspect_capability identity receipt, successful semantic usage evidence, "
            "and read_manifest evidence for each dependency authority. "
            "Documentation receipts do not replace capability identity receipts."
        ),
    )
    claims: list[GroundedClaim] = Field(max_length=12)
    uncertainties: list[str] = Field(max_length=12)


_REGISTRY = {
    python_retry.CAPABILITY["id"]: {
        **python_retry.CAPABILITY,
        "ecosystems": ["python", "pip"],
        "planningStatus": "source-discoverable",
        "planningGroup": RETRY_FAMILY,
        "analysisContract": RETRY_ANALYSIS_CONTRACT,
        "generalPlanningLimits": [
            "Direct urllib3 imports only; Requests alias identity requires an environment-bound profile",
            "Literal root requirements/setup declarations; unsupported authorities fail closed",
            "Add a missing urllib3 declaration or keep an existing declaration already equal to the floor",
        ],
        "executionStatus": "trusted-repository-profiles-only",
        "entryPoints": {
            "analyze": "reposhift.python_retry.analyze",
            "transform": "reposhift.python_retry.transform",
        },
        "requiredEvidence": ["resolved Retry usages", "supported dependency declarations", "source snapshot"],
        "unsupported": [
            "ambiguous imports",
            "dynamic Retry usage",
            "unknown dependency metadata",
            "unverified environments",
        ],
        "resources": {"modelCalls": 0, "workerProcesses": 1},
        "identity": python_retry.capability_hash(),
        "compatibilityDocumentation": {
            "id": "urllib3-retry-methods-v1",
            "source": "https://urllib3.readthedocs.io/en/1.26.7/reference/urllib3.util.html#urllib3.util.Retry",
            "facts": [
                "method_whitelist was deprecated in favor of allowed_methods",
                "modern names require the declared urllib3 floor",
            ],
            "trustedPolicy": "urllib3>=1.26.7,<3",
        },
    },
    retry_upgrade.CAPABILITY["id"]: {
        **retry_upgrade.CAPABILITY,
        "ecosystems": ["python", "pip"],
        "planningStatus": "source-discoverable",
        "planningGroup": RETRY_FAMILY,
        "analysisContract": RETRY_ANALYSIS_CONTRACT,
        "generalPlanningLimits": [
            "Direct urllib3 imports only",
            "Upgrade ordinary stable pins or bounds only when the objective permits changing the range",
            "Preserve explicit exclusions; require both fixed candidate versions remain admissible",
            "Literal root requirements/setup declarations; unsupported authorities fail closed",
        ],
        "executionStatus": "planning-only",
        "entryPoints": {
            "analyze": "reposhift.python_retry.analyze",
            "transform": "reposhift.transformations.deterministic_patch",
            "dependencyPatch": "reposhift.retry_upgrade.dependency_patch",
        },
        "requiredEvidence": ["resolved Retry usages", "supported dependency declarations", "source snapshot"],
        "unsupported": [
            "ambiguous or Requests alias imports",
            "dynamic Retry usage",
            "complex or conditional dependency declarations",
            "unverified environments",
        ],
        "resources": {"modelCalls": 0, "workerProcesses": 1},
        "identity": retry_upgrade.capability_hash(),
        "compatibilityDocumentation": {
            "id": "urllib3-retry-dependency-upgrade-v2",
            "source": "https://urllib3.readthedocs.io/en/1.26.7/reference/urllib3.util.html#urllib3.util.Retry",
            "facts": [
                "method_whitelist was deprecated in favor of allowed_methods",
                "Updates a supported existing constraint and retains each explicit exclusion",
            ],
            "trustedPolicy": "urllib3>=1.26.7,<3 plus original explicit exclusions",
        },
    },
    "explicit-setuptools-build": {
        "id": "explicit-setuptools-build",
        "version": 1,
        "ecosystems": ["python", "setuptools"],
        "planningStatus": "profile-required",
        "executionStatus": "itsdangerous-pep517-only",
        "entryPoints": {"transform": "reposhift.transformations.explicit_setuptools"},
        "unsupported": ["arbitrary setup.py", "unreviewed build environments"],
    },
    "maven-java8-release": {
        "id": "maven-java8-release",
        "version": 1,
        "ecosystems": ["java", "maven"],
        "planningStatus": "profile-required",
        "executionStatus": "json-java-release-only",
        "entryPoints": {"transform": "reposhift.transformations.maven_java8_release"},
        "unsupported": ["arbitrary POM layouts", "Gradle"],
    },
    "typescript-filesystem-promises": {
        "id": "typescript-filesystem-promises",
        "version": 1,
        "ecosystems": ["typescript", "npm"],
        "planningStatus": "profile-required",
        "executionStatus": "fdir-fs-promises-and-reviewed-fixtures",
        "entryPoints": {"analyze": "reposhift.analysis.compiler", "propose": "reposhift.provider.propose"},
        "unsupported": ["arbitrary filesystem semantic rewrites"],
    },
    "java-guava-standard-charsets": {
        "id": "java-guava-standard-charsets",
        "version": 0,
        "ecosystems": ["java", "maven"],
        "planningStatus": "investigation-only",
        "executionStatus": "unavailable",
        "proposedTool": "org.openrewrite.java.ChangeType",
        "entryPoints": {},
        "unsupported": ["not yet baseline/semantic-execution validated", "all automatic execution"],
    },
}


def list_capabilities():
    return [
        {
            key: value[key]
            for key in (
                "id",
                "version",
                "ecosystems",
                "planningStatus",
                "planningGroup",
                "analysisContract",
                "executionStatus",
                "intent",
                "generalPlanningLimits",
                "compatibility",
            )
            if key in value
        }
        for value in _REGISTRY.values()
    ]


def inspect_capability(capability_id):
    if capability_id not in _REGISTRY:
        raise ValueError("Unknown or unauthorized capability")
    return deepcopy(_REGISTRY[capability_id])


def unsupported_dependency_authorities(files):
    """Configuration-only files are not automatically dependency authorities."""
    supported_root = {"requirements.txt", "setup.py", "pyproject.toml", "setup.cfg"}
    unsupported = {
        name for name in files if is_python_dependency_authority(name) and name not in supported_root
    }
    if "pyproject.toml" in files:
        config = tomllib.loads(files["pyproject.toml"])
        project = config.get("project", {})
        tool = config.get("tool", {})
        if (
            not isinstance(project, dict)
            or not isinstance(tool, dict)
            or any(key in project for key in ("dependencies", "optional-dependencies"))
            or set(project.get("dynamic", [])) & {"dependencies", "optional-dependencies"}
            or "poetry" in tool
            or "pdm" in tool
            or "uv" in tool
            or "dependency-groups" in config
        ):
            unsupported.add("pyproject.toml")
    if "setup.cfg" in files:
        config = configparser.ConfigParser(interpolation=None)
        config.read_string(files["setup.cfg"])
        if config.has_option("options", "install_requires") or config.has_section("options.extras_require"):
            unsupported.add("setup.cfg")
    return sorted(unsupported)


def compile_proposal(proposal, session, receipts):
    """Derive executable operations from trusted rules; model supplies no commands/checkers."""
    proposal = PlanProposal.model_validate(proposal)
    files = session.snapshot_files()
    session.require_complete_coverage("python")
    deadline = time.monotonic() + 10
    if proposal.source_snapshot != session.source_snapshot:
        raise ValueError("Proposal source snapshot is stale")
    known = {receipt["evidenceId"]: receipt for receipt in receipts}
    references = set(proposal.evidence_ids)
    references.update(ref for claim in proposal.claims for ref in claim.evidence_ids)
    if not references <= known.keys():
        raise ValueError("Unknown proposal evidence")
    if any(known[key]["sourceSnapshot"] != session.source_snapshot for key in references):
        raise ValueError("Evidence belongs to another source snapshot")
    if proposal.status == "unsupported":
        if proposal.capability_id is not None or proposal.source_paths or proposal.dependency_paths:
            raise ValueError("Unsupported result cannot authorize a capability or files")
        return {"status": "abstained", "executionAuthorized": False, "proposal": proposal.model_dump()}
    adapter = RETRY_ADAPTERS.get(proposal.capability_id)
    if adapter is None:
        raise ValueError("Capability has no generalized source contract compiler")
    capability = adapter.CAPABILITY
    identity = adapter.capability_hash()
    evidence = [known[key] for key in proposal.evidence_ids]
    usages = [item["data"] for item in evidence if item["tool"] == "find_dependency_usages"]
    capabilities = [item["data"] for item in evidence if item["tool"] == "inspect_capability"]
    if not any(
        item.get("dependency") == "urllib3"
        and item.get("symbol") == "Retry"
        and item.get("status") == "supported"
        and item.get("legacyCount", 0) > 0
        for item in usages
    ):
        raise ValueError("Proposal lacks successful urllib3 Retry usage evidence")
    if not any(
        item.get("id") == capability["id"] and item.get("identity") == identity for item in capabilities
    ):
        raise ValueError("Proposal lacks selected capability identity evidence")
    manifest_evidence = {
        item["data"].get("path"): item["data"].get("sha256")
        for item in evidence
        if item["tool"] == "read_manifest"
    }
    if not manifest_evidence:
        raise ValueError("Proposal lacks source, capability or dependency evidence")
    sources = []
    occurrence_count = 0
    for path in sorted(files):
        if time.monotonic() >= deadline:
            raise InvestigationBudgetError("Host semantic compilation time budget exceeded")
        if not path.endswith(".py"):
            continue
        result = python_retry.analyze(files, [path])
        if result["legacyCount"]:
            if requires_requests_alias_probe(files[path]):
                raise ValueError("Requests alias identity requires a pinned environment-bound profile")
            if is_test_path(path):
                raise ValueError(
                    "Legacy Retry usage in protected tests requires explicit unsupported handling"
                )
            sources.append(path)
            occurrence_count += result["legacyCount"]
    if not sources:
        raise ValueError("No supported legacy Retry usage")
    dependencies = [name for name in ("requirements.txt", "setup.py") if name in files]
    if not dependencies:
        raise ValueError("No supported dependency declaration")
    if any(manifest_evidence.get(path) != digest(files[path]) for path in dependencies):
        raise ValueError("Proposal lacks evidence for each dependency authority")
    if unsupported_dependency_authorities(files):
        raise ValueError("Multiple or unsupported dependency authorities need a reviewed adapter")
    edits = adapter.dependency_patch(files, dependencies)["edits"]
    changed_dependencies = sorted(edit["path"] for edit in edits)
    if (
        sorted(proposal.source_paths) != sources
        or len(set(proposal.source_paths)) != len(sources)
        or sorted(proposal.dependency_paths) != changed_dependencies
    ):
        raise ValueError(
            "Proposed scope differs from independently discovered complete source/dependency scope"
        )
    owned = sorted(sources + changed_dependencies)
    manifest = {
        "id": "runtime-python-retry-proposal",
        "version": capability["version"],
        "family": RETRY_FAMILY,
        "transformer": capability["id"],
        "capabilityHash": identity,
        "allowedFiles": owned,
        "allowedNewFiles": [],
        "seedFiles": owned,
        "sourcePaths": sources,
        "dependencyFiles": dependencies,
        "legacyOccurrences": occurrence_count,
        "providers": ["deterministic"],
    }
    task = {
        "id": "task-0",
        "files": owned,
        "dependsOn": [],
        "creates": [],
        "kind": "deterministic",
        "transformation": capability["id"],
        "evidence": [{"path": path, "sha256": digest(files[path])} for path in owned],
    }
    contract = validate_plan([task], files, manifest, {"edges": []})
    if time.monotonic() >= deadline:
        raise InvestigationBudgetError("Host semantic compilation time budget exceeded")
    return {
        "status": "host-valid-proposal",
        "plan": contract.as_dict(),
        "planHash": contract.identity(),
        "canonicalTasks": [task],
        "capabilityContract": manifest,
        "proposal": proposal.model_dump(),
        "executionAuthorized": False,
        "executionBlockers": [
            "No trusted general environment preparation template",
            "No approved application behavior verification adapter",
        ],
        "verificationObligations": capability["verification"],
        "narrativeClaims": (
            "Untrusted explanation; only structured source/scope/capability facts independently validated"
        ),
    }
