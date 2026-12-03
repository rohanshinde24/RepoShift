"""Java adapter contracts plus actual Maven/JAR integration and false-success controls."""

import copy
import json
import shutil
import uuid

import pytest

from reposhift import core
from reposhift.core import ROOT, digest, git, recipe, snapshot, validate_source
from reposhift.migration import (
    analyze_repository,
    build_receipt,
    compare_profile_builds,
    migration_assertions,
    plan_migration,
)
from reposhift.provider import propose
from reposhift.transformations import deterministic_patch
from reposhift.workflow import execute


def original_pom():
    # Public-domain fixture copied from the pinned, untouched upstream tree.
    manifest = recipe("json-java-release")
    content = (ROOT / "python_tests/data/json-java-original-pom.xml").read_text()
    assert digest(content) == manifest["sourcePomSha256"]
    return content


def test_java_rule_is_scoped_idempotent_and_never_calls_a_model(monkeypatch):
    manifest = recipe("json-java-release")
    files = {"pom.xml": original_pom()}
    patch = deterministic_patch(files, manifest)
    assert patch["base_hash"] == snapshot(files)
    assert [edit["path"] for edit in patch["edits"]] == ["pom.xml"]
    result = {"pom.xml": patch["edits"][0]["content"]}
    assert digest(result["pom.xml"]) == manifest["resultPomSha256"]
    assert not migration_assertions(files, manifest) and migration_assertions(result, manifest)
    assert deterministic_patch(result, manifest)["edits"] == []
    monkeypatch.setattr("reposhift.provider.httpx.post", lambda *_a, **_k: pytest.fail("Model contacted"))
    task = {"payload": {"recipe": manifest["id"], "files": files, "allowed": ["pom.xml"]}}
    assert propose(None, {"input": {"provider": "deterministic"}}, task) == patch


@pytest.mark.parametrize(
    "change",
    [
        lambda value: value.replace("<source>1.8</source>", "<source>11</source>"),
        lambda value: value.replace("<compilerArgs>", "<release>11</release><compilerArgs>"),
        lambda value: value.replace(
            "<plugins>", "<plugins><plugin><artifactId>maven-compiler-plugin</artifactId></plugin>"
        ),
        lambda value: value.replace(
            "<properties>", "<properties><maven.compiler.release>17</maven.compiler.release>"
        ),
        lambda value: value.replace("<modelVersion>", "<!DOCTYPE project><modelVersion>"),
    ],
)
def test_java_rule_rejects_unreviewed_or_competing_configuration(change):
    with pytest.raises(ValueError, match="reviewed input"):
        deterministic_patch({"pom.xml": change(original_pom())}, recipe("json-java-release"))


def test_java_profile_rejects_unpinned_source_models_and_custom_goals(tmp_path):
    manifest = recipe("json-java-release")
    data = {
        "recipe": manifest["id"],
        "repository": manifest["source"]["repository"],
        "baseRef": manifest["source"]["commit"],
        "provider": "deterministic",
    }
    validate_source(data)
    for changed in (
        {"baseRef": "a" * 40},
        {"provider": "reference"},
        {"provider": "ollama"},
        {"goal": "Other"},
    ):
        with pytest.raises(ValueError):
            validate_source({**data, **changed})
    (tmp_path / "pom.xml").write_text(original_pom())
    graph = analyze_repository(tmp_path, manifest)
    tasks = plan_migration(graph, manifest)
    assert graph["kind"] == "configuration" and graph["edges"] == []
    assert tasks[0]["creates"] == [] and tasks[0]["evidence"] == graph["evidence"]
    assert "no target-language semantic graph" in graph["scope"]


def receipt():
    return {
        "kind": "java-build-v1",
        "apiSha256": "a" * 64,
        "classes": {"org/json/JSONObject.class": "b" * 64},
        "classVersions": {"org/json/JSONObject.class": 52},
        "resources": {"META-INF/MANIFEST.MF": "c" * 64},
        "jarEntries": [
            "META-INF/MANIFEST.MF",
            "META-INF/maven/org.json/json/pom.xml",
            "org/json/JSONObject.class",
        ],
        "embeddedPomSha256": recipe("json-java-release")["sourcePomSha256"],
        "dependencyInventorySha256": "d" * 64,
    }


def output(value):
    return {"code": 0, "output": "REPOSHIFT_JAVA_RESULT:" + json.dumps(value)}


def test_java_artifact_parity_rejects_api_resources_membership_and_target_changes():
    manifest = recipe("json-java-release")
    before = build_receipt(output(receipt()), manifest)
    after = {**before, "embeddedPomSha256": manifest["resultPomSha256"]}
    assert compare_profile_builds(before, output(after), {}, manifest)["passed"]
    for field in ("apiSha256", "dependencyInventorySha256", "embeddedPomSha256"):
        assert not compare_profile_builds(before, output({**after, field: "f" * 64}), {}, manifest)["passed"]
    changed = copy.deepcopy(after)
    changed["resources"]["META-INF/MANIFEST.MF"] = "f" * 64
    assert not compare_profile_builds(before, output(changed), {}, manifest)["passed"]
    for mutate in (
        lambda item: item["classVersions"].update({"org/json/JSONObject.class": 61}),
        lambda item: item["jarEntries"].append("unreported.class"),
        lambda item: item["resources"].update({"../outside": "a" * 64}),
    ):
        changed = copy.deepcopy(after)
        mutate(changed)
        with pytest.raises(ValueError):
            build_receipt(output(changed), manifest)
    for raw in ("", "REPOSHIFT_JAVA_RESULT:{}", output(after)["output"] + "\n" + output(after)["output"]):
        with pytest.raises(ValueError):
            build_receipt({"output": raw}, manifest)


def test_real_java_delivery_and_early_exit_controls(isolated_store, monkeypatch, tmp_path):
    manifest = recipe("json-java-release")
    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "0")
    store = isolated_store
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
    result = execute(store, store.claim("java-package-integration", submitted["id"]))
    checkpoint = result["checkpoint"]
    assert result["state"] == "COMPLETE", result["error"]
    assert checkpoint["requests"] == checkpoint["tokens"] == checkpoint["repairs"] == 0
    assert checkpoint["verification"]["passed"] and checkpoint["verification"]["packaging"]
    checkout = ROOT / ".runs" / str(result["id"]) / "attempt-1/checkout"
    assert (
        git(checkout, "diff", "--name-status", manifest["source"]["commit"], checkpoint["commit"])
        == "M\tpom.xml"
    )
    artifacts = {item["name"]: item["value"] for item in store.artifacts(result["id"])}
    assert artifacts["packaging-0"]["passed"]
    for stage in ("baseline-visible", "visible-0"):
        lines = [
            json.loads(line.split(":", 1)[1])
            for line in artifacts[stage]["output"].splitlines()
            if line.startswith("REPOSHIFT_JAVA_TESTS:")
        ]
        assert lines == [
            {"jdk": java, "tests": 623, "failures": 0, "errors": 0, "skipped": 2} for java in ("8", "17")
        ]
    assert set(artifacts["hidden"]) == {"code", "durationMs"}
    control = tmp_path / "exit-source"
    git(checkout, "worktree", "add", "--detach", str(control), manifest["source"]["commit"])
    try:
        # Separate adversarial copy: terminate a real upstream test JVM before suite completion.
        test_file = control / "src/test/java/org/json/junit/JSONObjectTest.java"
        original = test_file.read_text()
        declaration = "public class JSONObjectTest {"
        assert original.count(declaration) == 1
        test_file.write_text(
            original.replace(
                declaration,
                declaration + '\n    static { if (Boolean.parseBoolean("true")) System.exit(0); }\n',
            )
        )
        negative = core.check(control, manifest["id"], "visible", checkpoint["image"])
        assert negative["code"] != 0
        assert "terminated without properly saying goodbye" in negative["output"]
    finally:
        git(checkout, "worktree", "remove", "--force", str(control))
    fake = tmp_path / "fake-check"
    fake.mkdir()
    shutil.copyfile(ROOT / "profiles/json-java-release/manifest.json", fake / "manifest.json")
    (fake / "hidden.py").write_text("import os; os._exit(0)\n")
    monkeypatch.setattr(core, "recipe_root", lambda _recipe: fake)
    negative = core.check(checkout, manifest["id"], "hidden", checkpoint["image"])
    assert negative["code"] != 0 and "Independent Java verification did not complete" in negative["output"]
