"""Offline checks for explicit capability and deterministic patch selection."""

import pytest

from reposhift import python_retry, retry_upgrade
from reposhift.capabilities import compile_proposal, inspect_capability, list_capabilities
from reposhift.core import RETRY_FAMILY, digest, snapshot
from reposhift.reasoning import ReasoningSession
from reposhift.transformations import deterministic_patch

SOURCE = "client.py"
METADATA = "requirements.txt"
DIRECT = "from urllib3.util.retry import Retry\npolicy = Retry(method_whitelist={'GET'})\n"
ALIASED = "from requests.packages.urllib3.util.retry import Retry\npolicy = Retry(method_whitelist={'GET'})\n"
V1 = python_retry.CAPABILITY["id"]
V2 = retry_upgrade.CAPABILITY["id"]


def planning_case(tmp_path, requirement, *, source=DIRECT):
    (tmp_path / SOURCE).write_text(source)
    (tmp_path / METADATA).write_text(requirement + "\n")
    (tmp_path / "test_client.py").write_text("# Upstream test body remains protected.\n")
    session = ReasoningSession(tmp_path, "Modernize Retry and update its compatibility declaration.")
    session.accept(
        {
            "actions": [
                {
                    "name": "find_dependency_usages",
                    "arguments": {"dependency": "urllib3", "symbol": "Retry"},
                },
                {"name": "read_manifest", "arguments": {"path": METADATA}},
                {"name": "inspect_capability", "arguments": {"capability_id": V1}},
                {"name": "inspect_capability", "arguments": {"capability_id": V2}},
            ],
            "proposal": None,
        }
    )
    assert len(session.receipts) == 4
    return session


def proposal(session, selected, *, attested=None):
    attested = selected if attested is None else attested
    evidence = [
        item["evidenceId"]
        for item in session.receipts
        if item["tool"] != "inspect_capability" or item["data"]["id"] == attested
    ]
    return {
        "status": "proposed",
        "source_snapshot": session.repository.source_snapshot,
        "capability_id": selected,
        "source_paths": [SOURCE],
        "dependency_paths": [METADATA],
        "evidence_ids": evidence,
        "claims": [],
        "uncertainties": [],
    }


def test_registry_distinguishes_existing_version_upgrade_from_missing_dependency():
    entries = {item["id"]: item for item in list_capabilities()}
    assert entries[V1]["version"] == 1 and entries[V2]["version"] == 2
    assert entries[V2]["planningStatus"] == "source-discoverable"
    assert inspect_capability(V1)["identity"] == python_retry.capability_hash()
    assert inspect_capability(V2)["identity"] == retry_upgrade.capability_hash()
    assert inspect_capability(V2)["executionStatus"] == "planning-only"


def test_existing_range_compiles_only_with_the_selected_v2_capability(tmp_path):
    session = planning_case(tmp_path, "urllib3>=1.21.1,<2,!=1.26.12")
    repository = session.repository
    files = repository.snapshot_files()
    with pytest.raises(ValueError, match="conflicts"):
        compile_proposal(proposal(session, V1), repository, session.receipts)
    with pytest.raises(ValueError, match="selected capability identity"):
        compile_proposal(proposal(session, V2, attested=V1), repository, session.receipts)

    result = compile_proposal(proposal(session, V2), repository, session.receipts)
    assert result["status"] == "host-valid-proposal" and not result["executionAuthorized"]
    manifest = result["capabilityContract"]
    assert manifest["version"] == 2 and manifest["transformer"] == V2
    assert manifest["capabilityHash"] == retry_upgrade.capability_hash()
    assert result["canonicalTasks"][0]["transformation"] == V2
    assert result["plan"]["tasks"][0]["operations"] == [
        {"path": path, "kind": "replace", "expectedHash": digest(files[path])} for path in (SOURCE, METADATA)
    ]
    patch = deterministic_patch(files, manifest)
    assert patch == {
        "base_hash": snapshot(files),
        "edits": [
            {"path": SOURCE, "content": DIRECT.replace("method_whitelist", "allowed_methods")},
            {"path": METADATA, "content": "urllib3>=1.26.7,<3,!=1.26.12\n"},
        ],
    }
    assert (tmp_path / SOURCE).read_text() == DIRECT
    with pytest.raises(ValueError, match="capability identity"):
        deterministic_patch(files, {**manifest, "capabilityHash": python_retry.capability_hash()})
    incomplete = {**proposal(session, V2), "dependency_paths": []}
    with pytest.raises(ValueError, match="scope"):
        compile_proposal(incomplete, repository, session.receipts)


def test_v1_missing_dependency_still_compiles_and_uses_original_patch(tmp_path):
    session = planning_case(tmp_path, "requests>=2.31.0")
    files = session.repository.snapshot_files()
    result = compile_proposal(proposal(session, V1), session.repository, session.receipts)
    manifest = result["capabilityContract"]
    assert manifest["version"] == 1 and manifest["transformer"] == V1
    assert manifest["capabilityHash"] == python_retry.capability_hash()
    assert result["canonicalTasks"][0]["transformation"] == V1
    patch = deterministic_patch(files, manifest)
    assert patch["edits"] == [
        *python_retry.transform(files, [SOURCE])["edits"],
        *python_retry.dependency_patch(files, [METADATA])["edits"],
    ]
    wrong = {**manifest, "transformer": V2}
    with pytest.raises(ValueError, match="capability identity"):
        deterministic_patch(files, wrong)


def test_v2_alias_is_refused_by_both_compiler_and_deterministic_dispatch(tmp_path):
    session = planning_case(tmp_path, "urllib3<2", source=ALIASED)
    with pytest.raises(ValueError, match="Requests alias identity"):
        compile_proposal(proposal(session, V2), session.repository, session.receipts)
    manifest = {
        "family": RETRY_FAMILY,
        "sourcePaths": [SOURCE],
        "dependencyFiles": [METADATA],
        "transformer": V2,
        "capabilityHash": retry_upgrade.capability_hash(),
    }
    files = session.repository.snapshot_files()
    with pytest.raises(ValueError, match="direct urllib3 imports"):
        deterministic_patch(files, manifest)
    v1_manifest = {
        **manifest,
        "transformer": V1,
        "capabilityHash": python_retry.capability_hash(),
    }
    assert deterministic_patch({**files, METADATA: "requests>=2.17.3"}, v1_manifest)["edits"]
