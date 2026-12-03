import json
import stat
import tomllib

import pytest

from reposhift import core
from reposhift.core import apply_patch, digest, recipe, snapshot, tree, validate_source
from reposhift.migration import (
    analyze_repository,
    build_receipt,
    compare_builds,
    migration_assertions,
    plan_migration,
)
from reposhift.provider import propose
from reposhift.transformations import explicit_setuptools


def metadata():
    return {
        "setup.cfg": "[metadata]\nname=itsdangerous\n[options]\npython_requires=>=3.7\n",
        "setup.py": 'from setuptools import setup\nsetup(name="itsdangerous")\n',
    }


def patch(files, path, content):
    return {"base_hash": snapshot(files), "edits": [{"path": path, "content": content}]}


def test_declared_addition_is_scoped_and_replay_rejects_a_stale_snapshot(tmp_path):
    (tmp_path / "source.py").write_text("pass\n")
    before = tree(tmp_path)
    addition = patch(before, "pyproject.toml", "[build-system]\n")
    with pytest.raises(ValueError, match="Forbidden file"):
        apply_patch(tmp_path, addition, ["pyproject.toml"])
    assert tree(tmp_path) == before
    apply_patch(tmp_path, addition, ["pyproject.toml"], ["pyproject.toml"])
    assert stat.S_IMODE((tmp_path / "pyproject.toml").stat().st_mode) & 0o111 == 0
    with pytest.raises(ValueError, match="Stale patch"):
        apply_patch(tmp_path, addition, ["pyproject.toml"], ["pyproject.toml"])


@pytest.mark.parametrize("name", ["../escape", ".git/config", "node_modules/new.txt", "missing/new.txt"])
def test_declared_addition_cannot_override_containment_or_missing_parent_policy(tmp_path, name):
    (tmp_path / ".git").mkdir()
    (tmp_path / "node_modules").mkdir()
    before = tree(tmp_path)
    with pytest.raises(ValueError, match="Forbidden file"):
        apply_patch(tmp_path, patch(before, name, "bad"), [name], [name])
    assert tree(tmp_path) == before


def test_addition_validates_all_edits_before_any_write(tmp_path):
    before = tree(tmp_path)
    edits = {
        "base_hash": snapshot(before),
        "edits": [{"path": "pyproject.toml", "content": "good"}, {"path": "../bad", "content": "bad"}],
    }
    with pytest.raises(ValueError):
        apply_patch(tmp_path, edits, ["pyproject.toml"], ["pyproject.toml"])
    assert not (tmp_path / "pyproject.toml").exists()


def test_addition_does_not_overwrite_a_file_created_after_validation(tmp_path, monkeypatch):
    addition = patch({}, "pyproject.toml", "replacement")
    original = core.os.open

    def racing(path, flags, *args, **kwargs):
        if path == tmp_path / "pyproject.toml":
            path.write_text("prior content")
        return original(path, flags, *args, **kwargs)

    monkeypatch.setattr(core.os, "open", racing)
    with pytest.raises(FileExistsError):
        apply_patch(tmp_path, addition, ["pyproject.toml"], ["pyproject.toml"])
    assert (tmp_path / "pyproject.toml").read_text() == "prior content"


def test_addition_rejects_symlink_parent_and_keeps_external_directory_untouched(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        apply_patch(root, patch({}, "link/new", "bad"), ["link/new"], ["link/new"])
    assert list(outside.iterdir()) == []


def test_reviewed_recipe_emits_valid_toml_without_model_or_repository_execution(monkeypatch):
    manifest = recipe("itsdangerous-pep517")
    files = metadata()

    def forbidden(*args, **kwargs):
        raise AssertionError("Deterministic transformation must not execute a process or call a model")

    monkeypatch.setattr("subprocess.Popen", forbidden)
    run = {"input": {"provider": "deterministic"}}
    task = {"payload": {"recipe": manifest["id"], "files": files, "allowed": manifest["allowedFiles"]}}
    result = propose(None, run, task)
    assert result["base_hash"] == snapshot(files)
    assert [edit["path"] for edit in result["edits"]] == ["pyproject.toml"]
    content = result["edits"][0]["content"]
    parsed = tomllib.loads(content)
    assert set(parsed) == {"build-system"}
    assert parsed["build-system"]["build-backend"] == "setuptools.build_meta"
    assert not migration_assertions(files, manifest)
    assert migration_assertions({**files, "pyproject.toml": content}, manifest)
    assert explicit_setuptools({**files, "pyproject.toml": content}, manifest)["edits"] == []


def test_deterministic_preconditions_reject_custom_setup_code_and_existing_manifests():
    manifest = recipe("itsdangerous-pep517")
    files = metadata()
    with pytest.raises(ValueError, match="shim"):
        explicit_setuptools({**files, "setup.py": files["setup.py"] + 'raise RuntimeError("bad")'}, manifest)
    with pytest.raises(ValueError, match="overwritten"):
        explicit_setuptools({**files, "pyproject.toml": '[build-system]\nbuild-backend="other"\n'}, manifest)
    source = {
        "recipe": manifest["id"],
        "repository": manifest["source"]["repository"],
        "baseRef": manifest["source"]["commit"],
        "provider": "deterministic",
    }
    validate_source(source)
    with pytest.raises(ValueError, match="fixed reviewed"):
        validate_source({**source, "goal": "Change public APIs"})
    with pytest.raises(ValueError, match="Provider"):
        validate_source({**source, "provider": "ollama"})
    with pytest.raises(ValueError, match="no reviewed"):
        validate_source({"recipe": "sdk-options", "provider": "deterministic"})


def test_configuration_plan_distinguishes_existing_evidence_from_planned_addition(tmp_path):
    for name, content in metadata().items():
        (tmp_path / name).write_text(content)
    manifest = recipe("itsdangerous-pep517")
    graph = analyze_repository(tmp_path, manifest)
    assert graph["kind"] == "configuration" and "pyproject.toml" not in graph["files"]
    tasks = plan_migration(graph, manifest)
    assert len(tasks) == 1 and tasks[0]["creates"] == ["pyproject.toml"]
    assert {evidence["path"] for evidence in tasks[0]["evidence"]} == {"setup.cfg", "setup.py"}
    assert tasks[0]["kind"] == "deterministic" and tasks[0]["dependsOn"] == []


def test_artifact_comparison_allows_only_the_declared_bootstrap_bookkeeping_change():
    sources = "src/package.egg-info/SOURCES.txt"
    before = {
        "wheelFiles": {"package.py": digest("module")},
        "sdistFiles": {"setup.cfg": digest("metadata"), sources: digest("old list")},
        "sdistSources": ["setup.cfg"],
    }
    after = {
        "wheelFiles": before["wheelFiles"],
        "sdistFiles": {
            **before["sdistFiles"],
            "pyproject.toml": digest("manifest"),
            sources: digest("new list"),
        },
        "sdistSources": ["pyproject.toml", "setup.cfg"],
    }
    assert compare_builds(before, after, "manifest", sources)["passed"]
    assert not compare_builds(
        before, {**after, "wheelFiles": {"package.py": digest("changed")}}, "manifest", sources
    )["passed"]
    assert not compare_builds(before, {**after, "sdistSources": ["pyproject.toml"]}, "manifest", sources)[
        "passed"
    ]
    assert not compare_builds(before, after, "different manifest", sources)["passed"]


@pytest.mark.parametrize(
    "output",
    [
        "",
        "early exit",
        'REPOSHIFT_PACKAGE_RESULT:{"kind":"package-build-v1"}',
        "REPOSHIFT_PACKAGE_RESULT:{}\nREPOSHIFT_PACKAGE_RESULT:{}",
    ],
)
def test_packaging_receipt_rejects_successful_exit_without_completed_artifacts(output):
    with pytest.raises(ValueError):
        build_receipt({"code": 0, "output": output})


def test_packaging_receipt_requires_typed_file_identities():
    receipt = {
        "kind": "package-build-v1",
        "wheelFiles": {"x": digest("x")},
        "sdistFiles": {"x": digest("x")},
        "sdistSources": ["x"],
    }
    assert build_receipt({"output": "REPOSHIFT_PACKAGE_RESULT:" + json.dumps(receipt)}) == receipt
    for malformed in (["x"], {"../outside": digest("x")}, {"x": "not-a-hash"}):
        with pytest.raises(ValueError):
            build_receipt(
                {"output": "REPOSHIFT_PACKAGE_RESULT:" + json.dumps({**receipt, "wheelFiles": malformed})}
            )


def test_independent_runtime_check_normalizes_whitespace_without_relaxing_support():
    import importlib.util

    from reposhift.core import ROOT

    spec = importlib.util.spec_from_file_location(
        "package_check", ROOT / "profiles/itsdangerous-pep517/hidden.py"
    )
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.assert_runtime_requirement(">=3.7", ">= 3.7")
    for wrong in (">=3.6", ">=3.8", ">=3.7,<4"):
        with pytest.raises(AssertionError):
            checker.assert_runtime_requirement(wrong, wrong)
