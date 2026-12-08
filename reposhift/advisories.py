"""Read-only contracts for reported advisory evidence and remediation recommendations.

An admitted finding describes what a caller reports. It establishes neither
version applicability nor the authenticity of the source. This module does not
fetch advisories, scan dependencies, compute fixes, or authorize execution.
"""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from .capabilities import inspect_capability

Ecosystem = Literal["PyPI", "Maven", "npm"]
_PACKAGE_NAMES = {
    "PyPI": re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"),
    "Maven": re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*:[A-Za-z0-9_][A-Za-z0-9._-]*"),
    "npm": re.compile(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*"),
}
_GHSA_ALPHABET = "[23456789cfghjmpqrvwx]"
_GHSA = re.compile(rf"GHSA(?:-{_GHSA_ALPHABET}{{4}}){{3}}")
_CVE = re.compile(r"CVE-[0-9]{4}-[0-9]{4,12}")
_OSV = re.compile(r"(?:OSV|PYSEC|MAL)-[0-9]{4}-[0-9]{1,12}")
_VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._!+~-]*")
_CAPABILITY_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

# Only reviewed host code may add a capability and its permitted ecosystems.
_REMEDIATION_ECOSYSTEMS: Mapping[str, frozenset[Ecosystem]] = MappingProxyType({})


def _version_token(value: str) -> str:
    if not _VERSION.fullmatch(value):
        raise ValueError("Expected a literal version token")
    return value


VersionToken = Annotated[str, Field(min_length=1, max_length=128), AfterValidator(_version_token)]


class _Contract(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        revalidate_instances="always",
        validate_by_name=True,
        serialize_by_alias=True,
        hide_input_in_errors=True,
    )


class VersionRangeEvent(_Contract):
    """A version boundary copied from the advisory, without a comparison."""

    kind: Literal["introduced", "fixed", "last_affected", "limit"]
    version: VersionToken


class VersionRangeEvidence(_Contract):
    """The reported range scheme and events as evidence in their given order."""

    scheme: Literal["ECOSYSTEM", "SEMVER"]
    events: tuple[VersionRangeEvent, ...] = Field(min_length=1, max_length=32)


class AdvisoryFinding(_Contract):
    """Caller-supplied evidence for an installed package and an advisory ID."""

    ecosystem: Ecosystem
    package: str = Field(min_length=1, max_length=214)
    installed_version: VersionToken = Field(alias="installedVersion")
    advisory_id: str = Field(alias="advisoryID", min_length=8, max_length=48)
    primary_source_url: str = Field(alias="primarySourceURL", min_length=20, max_length=192)
    affected_ranges: tuple[VersionRangeEvidence, ...] = Field(
        default=(), alias="affectedRanges", max_length=32
    )
    fixed_versions: tuple[VersionToken, ...] = Field(default=(), alias="fixedVersions", max_length=128)
    evidence_status: Literal["unverified"] = Field(default="unverified", alias="evidenceStatus")

    @model_validator(mode="after")
    def validate_advisory_identity(self) -> Self:
        if not _PACKAGE_NAMES[self.ecosystem].fullmatch(self.package):
            raise ValueError("Package does not match the selected ecosystem's identifier syntax")
        identifier = self.advisory_id
        github_id = _GHSA.fullmatch(identifier) is not None
        if not (github_id or _CVE.fullmatch(identifier) or _OSV.fullmatch(identifier)):
            raise ValueError("Unsupported advisory ID syntax")
        permitted = {
            f"https://osv.dev/vulnerability/{identifier}",
            f"https://api.osv.dev/v1/vulns/{identifier}",
        }
        if github_id:
            permitted.add(f"https://github.com/advisories/{identifier}")
        if self.primary_source_url not in permitted:
            raise ValueError("Expected an exact primary advisory URL for this advisory ID")
        return self


class RemediationProposal(_Contract):
    """A recommendation scoped to a reviewed capability, without authority to run it."""

    finding: AdvisoryFinding
    capability_id: str = Field(alias="capabilityId", min_length=1, max_length=96)
    recommendation: str = Field(min_length=1, max_length=1000)
    proposed_version: VersionToken | None = Field(default=None, alias="proposedVersion")
    authorization: Literal["not-authorized"] = "not-authorized"

    @property
    def execution_authorized(self) -> Literal[False]:
        return False

    @model_validator(mode="after")
    def require_supported_remediation_capability(self) -> Self:
        if not _CAPABILITY_ID.fullmatch(self.capability_id):
            raise ValueError("Invalid remediation capability ID syntax")
        try:
            capability = inspect_capability(self.capability_id)
        except ValueError:
            raise ValueError("Remediation capability is not registered") from None
        if capability.get("id") != self.capability_id:
            raise ValueError("Remediation capability registry identity differs from the proposal")
        if capability.get("planningStatus") == "investigation-only" or capability.get("executionStatus") in {
            None,
            "unavailable",
        }:
            raise ValueError("Investigation-only or unavailable capability cannot support remediation")
        if self.finding.ecosystem not in _REMEDIATION_ECOSYSTEMS.get(self.capability_id, frozenset()):
            raise ValueError("No reviewed advisory remediation capability for this ecosystem")
        return self
