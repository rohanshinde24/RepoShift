import json
from types import MappingProxyType

import pytest
from pydantic import ValidationError

from reposhift import advisories
from reposhift.advisories import AdvisoryFinding, RemediationProposal

PYSEC_ID = "PYSEC-2023-444"
CVE_ID = "CVE-2024-123456"
GHSA_ID = "GHSA-2345-cfgm-8qwx"


def finding_input(**overrides):
    return {
        "ecosystem": "PyPI",
        "package": "Example_Pkg",
        "installedVersion": "1!2.0rc1+local",
        "advisoryID": PYSEC_ID,
        "primarySourceURL": f"https://osv.dev/vulnerability/{PYSEC_ID}",
        **overrides,
    }


@pytest.mark.parametrize(
    ("ecosystem", "package", "version", "identifier", "source"),
    [
        ("PyPI", "Example_Pkg", "1!2.0rc1+local", PYSEC_ID, f"https://osv.dev/vulnerability/{PYSEC_ID}"),
        ("Maven", "org.example:dependency", "1.0-SNAPSHOT", CVE_ID, f"https://api.osv.dev/v1/vulns/{CVE_ID}"),
        (
            "npm",
            "@example/test-module",
            "1.0.0-rc.2+build",
            GHSA_ID,
            f"https://github.com/advisories/{GHSA_ID}",
        ),
    ],
)
def test_primary_advisory_shapes_accept_bounded_ecosystem_specific_identifiers(
    ecosystem, package, version, identifier, source
):
    finding = AdvisoryFinding.model_validate(
        finding_input(
            ecosystem=ecosystem,
            package=package,
            installedVersion=version,
            advisoryID=identifier,
            primarySourceURL=source,
        )
    )
    assert finding.model_dump(mode="json") == {
        "ecosystem": ecosystem,
        "package": package,
        "installedVersion": version,
        "advisoryID": identifier,
        "primarySourceURL": source,
        "affectedRanges": [],
        "fixedVersions": [],
        "evidenceStatus": "unverified",
    }


def test_reported_boundaries_are_immutable_and_kept_in_order_without_comparison():
    finding = AdvisoryFinding.model_validate_json(
        json.dumps(
            finding_input(
                affectedRanges=[
                    {
                        "scheme": "ECOSYSTEM",
                        "events": [
                            {"kind": "introduced", "version": "12.0"},
                            {"kind": "fixed", "version": "1.0"},
                            {"kind": "last_affected", "version": "0"},
                        ],
                    }
                ],
                fixedVersions=["10.0", "1.0"],
            )
        )
    )
    version_range = finding.affected_ranges[0]
    assert tuple(item.version for item in version_range.events) == ("12.0", "1.0", "0")
    assert finding.fixed_versions == ("10.0", "1.0")
    assert finding.evidence_status == "unverified"
    with pytest.raises(ValidationError, match="frozen"):
        finding.installed_version = "12.0"
    with pytest.raises(ValidationError, match="frozen"):
        version_range.events[0].version = "1.0"
    assert AdvisoryFinding.model_validate_json(finding.model_dump_json()) == finding


@pytest.mark.parametrize(
    "source",
    [
        f"http://osv.dev/vulnerability/{PYSEC_ID}",
        f"https://osv.dev.evil.invalid/vulnerability/{PYSEC_ID}",
        f"https://osv.dev./vulnerability/{PYSEC_ID}",
        f"https://osv.dev:443/vulnerability/{PYSEC_ID}",
        f"https://osv.dev@evil.invalid/vulnerability/{PYSEC_ID}",
        f"https://username:synthetic-sensitive@osv.dev/vulnerability/{PYSEC_ID}",
        f"https://osv.dev/vulnerability/{PYSEC_ID}?url=https://evil.invalid",
        f"https://osv.dev/vulnerability/{PYSEC_ID}?",
        f"https://osv.dev/vulnerability/{PYSEC_ID}#",
        f"https://osv.dev//vulnerability/{PYSEC_ID}",
        f"https://osv.dev/vulnerability/../vulnerability/{PYSEC_ID}",
        f"https://osv.dev/vulnerability/%50{PYSEC_ID[1:]}",
        f"https://osv.dev/vulnerability/{PYSEC_ID}\n",
        f"https://api.osv.dev/v1/vulns/{PYSEC_ID}/",
        f"https://api.osv.dev/v2/redirect/{PYSEC_ID}",
        f"https://github.com/user/repository/security/advisories/{GHSA_ID}",
        f"https://github.com/advisories/{PYSEC_ID}",
        f"https://osv.dev/vulnerability/{CVE_ID}",
    ],
)
def test_primary_url_rejects_spoofing_and_binds_exact_advisory_id(source):
    with pytest.raises(ValidationError, match="exact primary advisory URL") as error:
        AdvisoryFinding.model_validate(finding_input(primarySourceURL=source))
    assert "synthetic-sensitive" not in str(error.value)


@pytest.mark.parametrize("identifier", ["CVE-2024-123", "GHSA-aaaa-bbbb-cccc", "OSV/2023/123", "OSV-2024-𝟡"])
def test_advisory_ids_reject_unsupported_or_unbounded_syntax(identifier):
    with pytest.raises(ValidationError, match="Unsupported advisory ID"):
        AdvisoryFinding.model_validate(
            finding_input(
                advisoryID=identifier, primarySourceURL=f"https://osv.dev/vulnerability/{identifier}"
            )
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"ecosystem": "pypi"},
        {"ecosystem": "Maven", "package": "module-without-group"},
        {"ecosystem": "npm", "package": "@scope/path/extra"},
        {"package": "path/to/module"},
        {"package": "name\n"},
        {"installedVersion": 7},
        {"installedVersion": True},
        {"installedVersion": ">=1.0"},
        {"installedVersion": "1.0\n"},
        {"evidenceStatus": "verified"},
        {"affectedRanges": []},
        {"fixedVersions": ("1.0",) * 129},
        {"fixedVersions": (123,)},
        {"applicable": True},
        {"trustedAuthorization": True},
    ],
)
def test_advisory_contract_refuses_malformed_types_and_trust_escalation(overrides):
    with pytest.raises(ValidationError):
        AdvisoryFinding.model_validate(finding_input(**overrides))


def test_nested_range_extra_fields_and_unbounded_events_are_refused():
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AdvisoryFinding.model_validate_json(
            json.dumps(
                finding_input(
                    affectedRanges=[
                        {
                            "scheme": "SEMVER",
                            "events": [{"kind": "fixed", "version": "2.0", "verified": True}],
                        }
                    ]
                )
            )
        )
    with pytest.raises(ValidationError, match="at most 32"):
        AdvisoryFinding.model_validate_json(
            json.dumps(
                finding_input(
                    affectedRanges=[
                        {"scheme": "SEMVER", "events": [{"kind": "fixed", "version": "2.0"}] * 33}
                    ]
                )
            )
        )


def proposal_input(capability_id, **overrides):
    return {
        "finding": AdvisoryFinding.model_validate(finding_input()),
        "capabilityId": capability_id,
        "recommendation": "Review an upgrade once applicability and compatibility have been checked.",
        "proposedVersion": "2.0",
        **overrides,
    }


@pytest.mark.parametrize(
    ("capability", "reason"),
    [
        ("invented-remediation", "not registered"),
        ("java-guava-standard-charsets", "Investigation-only or unavailable"),
        ("urllib3-retry-api-v1", "No reviewed advisory remediation"),
        ("maven-java8-release", "No reviewed advisory remediation"),
        ("../capability", "Invalid remediation capability ID"),
    ],
)
def test_current_capabilities_cannot_authorize_advisory_remediation(capability, reason):
    with pytest.raises(ValidationError, match=reason):
        RemediationProposal.model_validate(proposal_input(capability))


def test_proposal_cannot_supply_host_registry_or_authorization():
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        RemediationProposal.model_validate(
            proposal_input("invented-remediation", capability={"planningStatus": "source-discoverable"})
        )
    with pytest.raises(ValidationError, match="not-authorized"):
        RemediationProposal.model_validate(proposal_input("urllib3-retry-api-v1", authorization="authorized"))


def test_future_host_registered_recommendation_still_cannot_authorize_execution(monkeypatch):
    capability_id = "synthetic-advisory-remediation"
    monkeypatch.setattr(
        advisories,
        "inspect_capability",
        lambda _: {
            "id": capability_id,
            "planningStatus": "profile-required",
            "executionStatus": "profile-only",
        },
    )
    monkeypatch.setattr(
        advisories, "_REMEDIATION_ECOSYSTEMS", MappingProxyType({capability_id: frozenset({"PyPI"})})
    )

    proposal = RemediationProposal.model_validate(proposal_input(capability_id))
    assert proposal.authorization == "not-authorized"
    assert proposal.execution_authorized is False
    assert proposal.finding.evidence_status == "unverified"

    maven_finding = AdvisoryFinding.model_validate(
        finding_input(ecosystem="Maven", package="org.example:dependency")
    )
    with pytest.raises(ValidationError, match="No reviewed advisory remediation"):
        RemediationProposal.model_validate(proposal_input(capability_id, finding=maven_finding))

    unvalidated_finding = proposal.finding.model_copy(
        update={"primary_source_url": f"https://example.invalid/vulnerability/{PYSEC_ID}"}
    )
    with pytest.raises(ValidationError, match="exact primary advisory URL"):
        RemediationProposal.model_validate(proposal_input(capability_id, finding=unvalidated_finding))
