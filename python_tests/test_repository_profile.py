import json

import pytest

from reposhift.analysis import compiler
from reposhift.core import OPAQUE_PREFIX, ROOT, apply_patch, recipe, snapshot, tree, validate_source


def test_profile_requires_the_exact_pinned_source():
    manifest = recipe("fdir-fs-promises")
    request = {
        "recipe": manifest["id"],
        "repository": manifest["source"]["repository"],
        "baseRef": manifest["source"]["commit"],
    }
    validate_source(request)
    for changed in ({"baseRef": "f" * 40}, {"repository": "other/fdir"}, {"baseRef": None}):
        with pytest.raises(ValueError, match="pinned source"):
            validate_source({**request, **changed})


def test_profile_assertions_reject_incomplete_and_marker_only_migrations():
    manifest = recipe("fdir-fs-promises")
    files = tree(ROOT / "profiles/fdir-fs-promises/reference")
    assert compiler("assert", files=files, recipe=manifest)
    incomplete = {**files, manifest["allowedFiles"][0]: "// fs.promises.readdir\nexport {};"}
    assert not compiler("assert", files=incomplete, recipe=manifest)
    callback = files[manifest["allowedFiles"][0]].replace("fs.promises.readdir", "fs.readdir")
    assert not compiler("assert", files={**files, manifest["allowedFiles"][0]: callback}, recipe=manifest)
    assert manifest["source"]["commit"] in json.dumps(manifest)


def test_binary_and_large_assets_are_preserved_and_never_editable(tmp_path):
    binary = b"\x89PNG\r\n\0\xff"
    (tmp_path / "icon.png").write_bytes(binary)
    (tmp_path / "large.txt").write_text("x" * 300000)
    files = tree(tmp_path)
    assert all(value.startswith(OPAQUE_PREFIX) and "\0" not in value for value in files.values())
    with pytest.raises(ValueError, match="Forbidden file"):
        apply_patch(
            tmp_path,
            {"base_hash": snapshot(files), "edits": [{"path": "icon.png", "content": "bad"}]},
            ["icon.png"],
        )
    assert (tmp_path / "icon.png").read_bytes() == binary


def test_profile_explains_cycle_completion_and_visitor_error_regressions():
    files = tree(ROOT / "profiles/fdir-fs-promises/reference")
    path = "src/api/functions/resolve-symlink.ts"
    missing_completion = {
        **files,
        path: files[path].replace("return queue.dequeue(null, state);", "return;", 1),
    }
    diagnostics = compiler("repository-diagnostics", files=missing_completion)
    assert any("cycle-detection" in message and "dequeue" in message for message in diagnostics)
    catches_visitor = {
        **files,
        path: files[path].replace(
            "callback(stat, resolvedPath);",
            "try { callback(stat, resolvedPath); } catch (error) { queue.dequeue(error, state); }",
            1,
        ),
    }
    diagnostics = compiler("repository-diagnostics", files=catches_visitor)
    assert any("visitor exceptions" in message for message in diagnostics)
    assert compiler("repository-diagnostics", files=files) == []


def test_profile_rejects_the_preserved_scoped_candidate_without_changing_it():
    fixture = json.loads((ROOT / "python_tests/fixtures/fdir-scoped-rejected.json").read_text())
    receipt = json.loads((ROOT / "docs/evidence/2026-12-05-m1c-scoped-retry.json").read_text())
    from reposhift.core import digest

    files = {edit["path"]: edit["content"] for edit in fixture["edits"]}
    expected = {
        operation["path"]: operation["resultFileHash"]
        for value in receipt["scopeProvenance"].values()
        for operation in value["operations"]
    }
    assert {path: digest(content) for path, content in files.items()} == expected
    assert fixture["runId"] == receipt["runId"]
    assert not compiler("assert", files=files, recipe=recipe("fdir-fs-promises"))
    diagnostics = compiler("repository-diagnostics", files=files)
    for path in files:
        assert any(path in message and "visitor exceptions" in message for message in diagnostics)
