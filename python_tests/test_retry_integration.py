"""Offline controls for the Retry capability's canonical integration boundaries."""

import json
from copy import deepcopy

import httpx
import pytest

from reposhift import core, github
from reposhift.migration import (
    analyze_repository,
    build_receipt,
    compare_profile_builds,
    migration_assertions,
    plan_migration,
    retry_verification_receipt,
)
from reposhift.planning import validate_plan
from reposhift.provider import propose
from reposhift.python_retry import CAPABILITY, DEPENDENCY_FLOOR, capability_hash
from reposhift.transformations import deterministic_patch
from reposhift.workflow import _publication_review, _require_retry_patch, _retry_checkpoint_patch

PROFILE = "databricks-urllib3-retry"
SOURCE = "workspace/client.py"
DEPENDENCIES = "requirements.txt"
METADATA = "workspace-1.0.dist-info/METADATA"
BEFORE = {
    SOURCE: "from urllib3.util.retry import Retry\npolicy = Retry(method_whitelist=methods)\n",
    DEPENDENCIES: "requests>=2\n",
    "workspace/constants.py": '# DEFAULT_METHOD_WHITELIST in a comment\nvalue = "method_whitelist"\n',
}


@pytest.fixture
def manifest():
    return {
        "id": PROFILE,
        "kind": "repository-profile",
        "language": "python",
        "family": core.RETRY_FAMILY,
        "source": {"repository": "upstream/workspace", "commit": "a" * 40, "tree": "b" * 40},
        "sourcePaths": [SOURCE],
        "dependencyFiles": [DEPENDENCIES],
        "allowedFiles": [SOURCE, DEPENDENCIES],
        "seedFiles": [SOURCE, DEPENDENCIES],
        "allowedNewFiles": [],
        "transformer": CAPABILITY["id"],
        "capabilityHash": capability_hash(),
        "legacyOccurrences": 1,
        "behaviorCases": 5,
        "runtimeVersions": {
            "python": "3.11.18",
            "requests": "2.31.0",
            "baselineUrllib3": "1.26.18",
            "targetUrllib3": "2.2.3",
        },
        "repairLimit": 0,
        "workerLimit": 1,
        "providers": ["deterministic"],
        "manualReview": True,
        "publicationOwner": "rohanshinde24",
        "baselinePhases": True,
        "sharedProfile": core.RETRY_SHARED_PROFILE,
        "sharedFiles": sorted(core.RETRY_SHARED_FILES),
        "runnerImage": "reposhift-offline:fixture",
    }


def write_files(root, files):
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())


def test_canonical_retry_plan_binds_atomic_scope_and_rejects_unowned_runtime_usage(tmp_path, manifest):
    write_files(tmp_path, BEFORE)
    graph = analyze_repository(tmp_path, manifest)
    proposed = plan_migration(graph, manifest)
    contract = validate_plan(proposed, BEFORE, manifest, graph)
    assert len(proposed) == 1 and proposed[0]["kind"] == "deterministic"
    assert proposed[0]["transformation"] == CAPABILITY["id"]
    task = contract.as_dict()["tasks"][0]
    assert not task["dependsOn"] and not task["creates"]
    assert task["operations"] == [
        {"path": path, "kind": "replace", "expectedHash": core.digest(BEFORE[path])}
        for path in (DEPENDENCIES, SOURCE)
    ]
    assert not migration_assertions(BEFORE, manifest)
    patch = deterministic_patch(BEFORE, manifest)
    assert {edit["path"] for edit in patch["edits"]} == set(manifest["allowedFiles"])
    candidate = {**BEFORE, **{edit["path"]: edit["content"] for edit in patch["edits"]}}
    assert migration_assertions(candidate, manifest)
    assert deterministic_patch(candidate, manifest)["edits"] == []
    unowned = {"workspace/other.py": BEFORE[SOURCE]}
    write_files(tmp_path, unowned)
    with pytest.raises(ValueError, match="Unowned legacy urllib3 Retry usage"):
        analyze_repository(tmp_path, manifest)
    assert not migration_assertions({**candidate, **unowned}, manifest)


def test_deterministic_worker_uses_canonical_patch_without_model_or_source_execution(
    tmp_path, monkeypatch, manifest
):
    write_files(tmp_path, {"manifest.json": json.dumps(manifest)})
    monkeypatch.setattr("reposhift.provider.recipe_root", lambda _recipe_id: tmp_path)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Deterministic Retry must never execute source or dispatch a model")

    monkeypatch.setattr("subprocess.Popen", forbidden)
    monkeypatch.setattr("reposhift.provider.local_model_request", forbidden)
    run = {"input": {"provider": "deterministic"}}
    task = {"payload": {"recipe": PROFILE, "files": BEFORE, "allowed": manifest["allowedFiles"]}}
    assert propose(None, run, task) == deterministic_patch(BEFORE, manifest)


def test_profile_fingerprint_binds_only_the_fixed_shared_runner_materials(tmp_path, monkeypatch, manifest):
    monkeypatch.setattr(core, "ROOT", tmp_path)
    profile = tmp_path / "profiles" / PROFILE
    shared = tmp_path / "profiles" / core.RETRY_SHARED_PROFILE
    write_files(profile, {"manifest.json": json.dumps(manifest), "baseline.lock": "pinned\n"})
    write_files(shared, {name: f"original {name}\n" for name in core.RETRY_SHARED_FILES})
    before = core.profile_materials(PROFILE)
    assert set(before) == {"manifest.json", "baseline.lock"} | {
        f"shared/{name}" for name in core.RETRY_SHARED_FILES
    }
    write_files(shared, {"unrelated.py": "excluded\n"})
    assert core.profile_materials(PROFILE) == before
    write_files(shared, {"runner.py": "modified\n"})
    assert core.snapshot(core.profile_materials(PROFILE)) != core.snapshot(before)
    manifest["sharedFiles"].append("unrelated.py")
    write_files(profile, {"manifest.json": json.dumps(manifest)})
    with pytest.raises(ValueError, match="Retry API profile contract"):
        core.profile_materials(PROFILE)


@pytest.mark.parametrize("label", ["matching", "missing", "stale"])
def test_retry_resolves_only_an_immutable_image_with_the_current_profile_label(monkeypatch, manifest, label):
    materials = {"manifest.json": json.dumps(manifest), "shared/runner.py": "trusted runner\n"}
    expected = core.snapshot(materials)
    found = {"matching": expected, "missing": "<no value>", "stale": "f" * 64}[label]
    image_id = "sha256:" + "1" * 64
    calls = []

    def inspect(argv):
        calls.append(argv)
        return {"code": 0, "output": f"{image_id} {found}\n"}

    monkeypatch.setattr(core, "recipe", lambda _recipe_id: manifest)
    monkeypatch.setattr(core, "profile_materials", lambda _recipe_id: materials)
    monkeypatch.setattr(core, "command", inspect)
    if label == "matching":
        assert core.resolve_image(PROFILE) == image_id
    else:
        with pytest.raises(RuntimeError, match="current profile materials"):
            core.resolve_image(PROFILE)
    assert calls == [
        [
            "docker",
            "image",
            "inspect",
            manifest["runnerImage"],
            "--format",
            '{{.Id}} {{index .Config.Labels "io.reposhift.profile-sha256"}}',
        ]
    ]


def test_retry_submission_requires_deterministic_plan_and_authorized_fork(monkeypatch, manifest):
    monkeypatch.setattr(core, "recipe", lambda _recipe_id: manifest)
    monkeypatch.setenv("REPOSHIFT_GITHUB_REPOSITORY", "rohanshinde24/safe-fork")
    monkeypatch.setenv("GITHUB_TOKEN", "offline-fixture")
    request = {
        "recipe": PROFILE,
        "provider": "deterministic",
        "repository": manifest["source"]["repository"],
        "baseRef": manifest["source"]["commit"],
        "configuration": "C",
        "publish": True,
    }
    core.validate_source(request)
    for override in ({"provider": "reference"}, {"configuration": "A"}):
        with pytest.raises(ValueError, match="deterministic source-bound plan"):
            core.validate_source({**request, **override})
    monkeypatch.setenv("REPOSHIFT_GITHUB_REPOSITORY", manifest["source"]["repository"])
    with pytest.raises(ValueError, match="authorized fork owner"):
        core.validate_source(request)


def test_retry_check_aliases_baseline_image_and_leaves_hidden_verifier_internal(
    tmp_path, monkeypatch, manifest
):
    monkeypatch.setattr(core, "recipe", lambda _recipe_id: manifest)
    commands = []

    def local_command(argv, **_kwargs):
        commands.append(argv)
        return {"code": 0, "output": "offline fake command"}

    monkeypatch.setattr(core, "command", local_command)
    core.check(tmp_path, PROFILE, "baseline-build", {"build": "shared-build-image"})
    assert commands[0][-2:] == ["shared-build-image", "baseline-build"]
    core.check(tmp_path, PROFILE, "hidden", "shared-hidden-image")
    assert commands[2][-2:] == ["shared-hidden-image", "hidden"]
    assert not any("target=/checks/" in argument for argument in commands[2])


def test_retry_recovery_requires_one_exact_original_owned_patch(manifest):
    tasks = [{"id": "task-0", "files": manifest["allowedFiles"]}]
    original = deterministic_patch(BEFORE, manifest)
    entry = {"task": "task-0", "patch": original}
    assert _retry_checkpoint_patch([], tasks, BEFORE, manifest) is None
    assert _retry_checkpoint_patch([entry], tasks, BEFORE, manifest) == original
    with pytest.raises(ValueError, match="duplicate Retry API checkpoint"):
        _retry_checkpoint_patch([entry, entry], tasks, BEFORE, manifest)
    with pytest.raises(ValueError, match="does not own the frozen task"):
        _retry_checkpoint_patch([{**entry, "task": "other"}], tasks, BEFORE, manifest)
    modified = deepcopy(original)
    next(edit for edit in modified["edits"] if edit["path"] == SOURCE)["content"] += "unrelated = True\n"
    for stale in (modified, {**original, "base_hash": "stale"}, {**original, "edits": original["edits"][:1]}):
        with pytest.raises(ValueError, match="trusted source and dependency edits"):
            _require_retry_patch(BEFORE, manifest, stale)
        with pytest.raises(ValueError, match="trusted source and dependency edits"):
            _retry_checkpoint_patch([{**entry, "patch": stale}], tasks, BEFORE, manifest)


def output(receipt):
    return {"code": 0, "output": "REPOSHIFT_PYTHON_SOURCE_RESULT:" + json.dumps(receipt)}


def wheel(files, requirements):
    return {
        "kind": "python-source-build-v1",
        "wheelFiles": {
            SOURCE: core.digest(files[SOURCE]),
            "workspace/constants.py": core.digest(files["workspace/constants.py"]),
            METADATA: core.digest(json.dumps(requirements)),
        },
        "metadata": {
            "name": "workspace",
            "version": "1.0",
            "requiresPython": ">=3.7",
            "requiresDist": sorted(requirements),
            "protectedMetadataSha256": core.digest("protected headers and body"),
        },
    }


def test_source_wheel_integrity_preserves_every_protected_entry_and_semantic_dependency(manifest):
    patch = deterministic_patch(BEFORE, manifest)
    candidate = {**BEFORE, **{edit["path"]: edit["content"] for edit in patch["edits"]}}
    original = wheel(BEFORE, ["Requests>=2"])
    result = wheel(candidate, ["requests >= 2.0", "Urllib3 <3.0, >=1.26.7"])
    assert build_receipt(output(original), manifest) == original
    assert compare_profile_builds(original, output(result), candidate, manifest) == {
        "passed": True,
        "diagnostic": "",
    }
    for field, value in (
        ("protectedMetadataSha256", "0" * 64),
        ("version", "2.0"),
        ("requiresDist", [DEPENDENCY_FLOOR]),
        ("requiresDist", ["requests>=2", "urllib3<3", "urllib3>=1.26.7"]),
    ):
        tampered = {**result, "metadata": {**result["metadata"], field: value}}
        assert not compare_profile_builds(original, output(tampered), candidate, manifest)["passed"]
    for path in (SOURCE, "workspace/constants.py", "new/file.py"):
        tampered = {**result, "wheelFiles": {**result["wheelFiles"], path: "0" * 64}}
        assert not compare_profile_builds(original, output(tampered), candidate, manifest)["passed"]
    with pytest.raises(ValueError, match="exactly one"):
        build_receipt({"code": 0, "output": "fake completion"}, manifest)
    del result["metadata"]["protectedMetadataSha256"]
    with pytest.raises(ValueError, match="distribution metadata"):
        build_receipt(output(result), manifest)


def test_independent_retry_receipt_requires_positive_completion_in_both_installed_environments(manifest):
    def environment(label, urllib3):
        root = f"/tmp/installed-{label}"
        return {
            "python": "3.11.18",
            "requests": "2.31.0",
            "urllib3": urllib3,
            "source_root": root,
            "source_module": f"{root}/{SOURCE}",
            "adaptations": ["Exercise configured Retry policy on loopback."],
        }

    receipt = {
        "kind": "retry-independent-complete",
        "nonce": "a" * 64,
        "environments": {
            "baseline": environment("baseline", "1.26.18"),
            "target": environment("target", "2.2.3"),
        },
        "casesPerEnvironment": 5,
    }
    marker = "REPOSHIFT_RETRY_COMPLETE:"
    printed = marker + json.dumps(receipt)
    assert retry_verification_receipt({"code": 0, "output": printed}, manifest) == receipt
    for result in (
        {"code": 0, "output": "Early exit 0"},
        {"code": 0, "output": printed + "\n" + printed},
        {"code": 1, "output": printed},
    ):
        with pytest.raises(ValueError, match="completed receipt"):
            retry_verification_receipt(result, manifest)
    for patch in (
        {"nonce": "wrong"},
        {"casesPerEnvironment": 4},
        {"environments": {"target": receipt["environments"]["target"]}},
    ):
        with pytest.raises(ValueError, match="verification receipt"):
            changed = {**receipt, **patch}
            retry_verification_receipt({"code": 0, "output": marker + json.dumps(changed)}, manifest)
    for key, value in (("urllib3", "1.26.18"), ("source_root", "/tmp/repository"), ("source_module", [])):
        changed = deepcopy(receipt)
        changed["environments"]["target"][key] = value
        with pytest.raises(ValueError, match="target Retry verification environment"):
            retry_verification_receipt({"code": 0, "output": marker + json.dumps(changed)}, manifest)


def test_retry_review_binds_source_plan_and_capability_while_azure_shape_stays_identical():
    run = {
        "id": "test-run",
        "checkpoint": {
            "profileHash": "profile",
            "implementationHash": "implementation",
            "planHash": "plan",
            "capabilityHash": "capability",
        },
    }
    publication = {"targetTree": "tree", "baseCommit": "base"}
    legacy = _publication_review(run, publication, False)
    assert legacy == {
        "runId": "test-run",
        "targetTree": "tree",
        "implementationHash": "implementation",
        "profileHash": "profile",
        "decision": "approved",
    }
    assert _publication_review(run, publication, True) == {
        **legacy,
        "sourceCommit": "base",
        "planHash": "plan",
        "capabilityHash": "capability",
    }


@pytest.mark.parametrize(
    "unsafe_fork", ["wrong-owner", "direct-upstream", "not-fork", "wrong-parent", "wrong-id"]
)
def test_retry_github_refuses_untrusted_fork_before_any_mutation(monkeypatch, manifest, unsafe_fork):
    source = manifest["source"]
    repository = {
        "wrong-owner": "different/fork",
        "direct-upstream": source["repository"],
    }.get(unsafe_fork, "rohanshinde24/offline-fork")
    calls = []

    def respond(request):
        calls.append((request.method, request.url.path))
        assert request.url.path == f"/repos/{repository}"
        return httpx.Response(
            200,
            json={
                "fork": unsafe_fork != "not-fork",
                "full_name": "rohanshinde24/wrong-name" if unsafe_fork == "wrong-id" else repository,
                "parent": {
                    "full_name": "different/workspace"
                    if unsafe_fork == "wrong-parent"
                    else source["repository"]
                },
            },
        )

    client = httpx.Client
    monkeypatch.setattr(
        github.httpx, "Client", lambda **kwargs: client(**kwargs, transport=httpx.MockTransport(respond))
    )
    monkeypatch.setattr(github, "recipe", lambda _recipe_id: manifest)
    monkeypatch.setenv("GITHUB_TOKEN", "offline-fixture")
    monkeypatch.setenv("REPOSHIFT_GITHUB_REPOSITORY", repository)
    with pytest.raises(ValueError, match="authorized fork owner|not a fork"):
        github.publish(
            "offline-run",
            PROFILE,
            {
                "repository": repository,
                "baseCommit": source["commit"],
                "baseTree": source["tree"],
                "targetTree": "c" * 40,
            },
        )
    if unsafe_fork in {"wrong-owner", "direct-upstream"}:
        assert calls == []
    else:
        assert calls == [("GET", f"/repos/{repository}")]
