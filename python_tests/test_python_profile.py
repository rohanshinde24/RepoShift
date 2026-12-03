import json
import shutil
import uuid

from reposhift import core
from reposhift.core import ROOT, git, recipe, recipe_root
from reposhift.workflow import execute


def test_real_python_package_delivery_and_zero_exit_negative_controls(isolated_store, monkeypatch, tmp_path):
    store = isolated_store
    manifest = recipe("itsdangerous-pep517")
    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "0")
    submitted = store.submit(
        {
            "recipe": manifest["id"],
            "provider": "deterministic",
            "configuration": "C",
            "repository": manifest["source"]["repository"],
            "baseRef": manifest["source"]["commit"],
        },
        str(uuid.uuid4()),
    )
    result = execute(store, store.claim("python-package-integration", submitted["id"]))
    checkpoint = result["checkpoint"]
    assert result["state"] == "COMPLETE", result["error"]
    assert checkpoint["requests"] == checkpoint["tokens"] == checkpoint["repairs"] == 0
    assert checkpoint["verification"]["passed"] and checkpoint["verification"]["packaging"]
    assert len(checkpoint["patches"]) == 1
    checkout = ROOT / ".runs" / str(result["id"]) / "attempt-1" / "checkout"
    assert (
        git(checkout, "diff", "--name-status", manifest["source"]["commit"], checkpoint["commit"])
        == "A\tpyproject.toml"
    )
    artifacts = {artifact["name"]: artifact["value"] for artifact in store.artifacts(result["id"])}
    assert artifacts["packaging-0"]["passed"]
    assert set(artifacts["hidden"]) == {"code", "durationMs"}
    assert artifacts["hidden"]["code"] == 0
    for stage in ("baseline-visible", "visible-0"):
        lines = [
            json.loads(line)
            for line in artifacts[stage]["output"].splitlines()
            if line.startswith('{"kind": "upstream-tests-v1"')
        ]
        assert lines == [
            {"kind": "upstream-tests-v1", "tests": 297, "failures": 0, "errors": 0, "skipped": 0}
        ]

    # Adversarial controls are separate scratch inputs, never the delivered repository.
    control = tmp_path / "early-exit-source"
    git(checkout, "worktree", "add", "--detach", str(control), manifest["source"]["commit"])
    try:
        (control / "tests/test_itsdangerous/__init__.py").write_text("import os; os._exit(0)\n")
        negative = core.check(control, manifest["id"], "visible", checkpoint["image"])
        assert negative["code"] != 0 and "upstream.xml" in negative["output"]
    finally:
        git(checkout, "worktree", "remove", "--force", str(control))

    fake_profile = tmp_path / "fake-check"
    fake_profile.mkdir()
    shutil.copyfile(recipe_root(manifest["id"]) / "manifest.json", fake_profile / "manifest.json")
    (fake_profile / "hidden.py").write_text("import os; os._exit(0)\n")
    monkeypatch.setattr(core, "recipe_root", lambda _recipe: fake_profile)
    negative = core.check(checkout, manifest["id"], "hidden", checkpoint["image"])
    assert negative["code"] != 0 and "Independent verification did not complete" in negative["output"]
