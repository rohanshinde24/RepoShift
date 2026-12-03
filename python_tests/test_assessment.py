import json
import os
import sys

import pytest

from reposhift import cli
from reposhift.assessment import ScanLimits, assess, human_report


def put(root, path, content):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content)


def test_assessment_discovers_mixed_modules_without_claiming_execution(tmp_path):
    put(
        tmp_path,
        "web/package.json",
        json.dumps({"dependencies": {"react": "^19"}, "scripts": {"test": "malicious shell text"}}),
    )
    put(tmp_path, "web/package-lock.json", "not parsed or executed")
    put(tmp_path, "web/src/index.ts", "export {};")
    put(
        tmp_path,
        "worker/pyproject.toml",
        '[project]\nrequires-python=">=3.12"\ndependencies=["httpx>=0.28"]\n[tool.pytest.ini_options]\n',
    )
    put(tmp_path, "worker/tests/test_app.py", "raise RuntimeError('must not run')")
    put(
        tmp_path,
        "service/pom.xml",
        '<project xmlns="http://maven.apache.org/POM/4.0.0"><properties><maven.compiler.release>21</maven.compiler.release></properties><dependencies><dependency><groupId>org.springframework.boot</groupId><artifactId>spring-boot-starter</artifactId></dependency></dependencies></project>',
    )
    put(tmp_path, "service/build.gradle.kts", 'error("must not execute")')
    put(tmp_path, "service/src/App.java", "class App {}")
    put(tmp_path, "future/App.cs", "class App {}")
    report = assess(tmp_path)
    projects = {project["id"]: project for project in report["projects"]}
    assert len(projects) == 3
    assert projects["java:service"]["build_systems"] == ["gradle", "maven"]
    assert projects["java:service"]["runtime_requirements"]["maven.compiler.release"] == "21"
    assert projects["java:service"]["framework_hints"] == ["spring-boot"]
    assert projects["javascript-typescript:web"]["proposed_checks"] == [["npm", "run", "test"]]
    assert projects["python:worker"]["declared_dependencies"][0]["declaration"] == "httpx>=0.28"
    assert report["languages"] == {"csharp": 1, "java": 1, "python": 1, "typescript": 1}
    assert report["validation"] == {"build": "not-run", "tests": "not-run", "security": "not-run"}
    assert report["lockfiles"] == ["web/package-lock.json"]
    assert report["testLocations"] == ["worker/tests/test_app.py"]
    assert all(
        project["migration_support"] == "not-established-for-this-repository" for project in projects.values()
    )
    assert "malicious shell text" not in json.dumps(report)


def test_assessment_does_not_follow_links_read_credentials_or_run_code(tmp_path, monkeypatch):
    secret = tmp_path.parent / (tmp_path.name + "-secret")
    secret.write_text("secret-value")
    (tmp_path / "package.json").symlink_to(secret)
    (tmp_path / "linked-directory").symlink_to(tmp_path.parent, target_is_directory=True)
    put(tmp_path, ".env", "PRIVATE=secret-value")
    put(tmp_path, "node_modules/untrusted/package.json", "secret-value")
    put(tmp_path, "setup.py", 'open("pwned", "w").write("bad")')
    os.mkfifo(tmp_path / "pom.xml")

    def forbidden(*args, **kwargs):
        raise AssertionError("Assessment must not execute any subprocess")

    monkeypatch.setattr("subprocess.Popen", forbidden)
    report = assess(tmp_path)
    assert report["status"] == "partial"
    assert len(report["diagnostics"]) == 3
    assert "secret-value" not in json.dumps(report)
    assert not (tmp_path / "pwned").exists()


@pytest.mark.parametrize(
    "limits",
    [
        ScanLimits(entries=1),
        ScanLimits(manifest_bytes=1),
        ScanLimits(total_manifest_bytes=1),
        ScanLimits(seconds=-1),
    ],
)
def test_assessment_exhausted_budget_fails_instead_of_claiming_completeness(tmp_path, limits):
    put(tmp_path, "package.json", "{}")
    put(tmp_path, "app.py", "pass")
    with pytest.raises(ValueError, match="budget exceeded"):
        assess(tmp_path, limits)


@pytest.mark.parametrize(
    "name,content",
    [
        ("package.json", '"private-value"'),
        ("pyproject.toml", "invalid private-value"),
        ("setup.cfg", "invalid private-value"),
        ("pom.xml", '<!DOCTYPE project [<!ENTITY x "private-value">]><project/>'),
    ],
)
def test_invalid_manifests_are_partial_without_echoing_values(tmp_path, name, content):
    put(tmp_path, name, content)
    report = assess(tmp_path)
    assert report["status"] == "partial"
    assert len(report["diagnostics"]) == 1
    assert "private-value" not in json.dumps(report)


def test_assessment_cli_needs_no_database_or_model_and_does_not_modify_input(tmp_path, monkeypatch, capsys):
    put(tmp_path, "pyproject.toml", '[project]\nname="app"\n')
    before = (tmp_path / "pyproject.toml").read_bytes()

    def no_store():
        raise AssertionError("Assessment must not connect to PostgreSQL")

    monkeypatch.setattr(cli, "Store", no_store)
    monkeypatch.setattr(sys, "argv", ["reposhift", "assess", str(tmp_path), "--json"])
    cli.main()
    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "assessment-only"
    assert report["policy"]["modelCalls"] == 0
    assert (tmp_path / "pyproject.toml").read_bytes() == before
    assert sorted(path.name for path in tmp_path.iterdir()) == ["pyproject.toml"]


def test_assessment_rejects_symlink_swapped_between_stat_and_open(tmp_path, monkeypatch):
    put(tmp_path, "package.json", "{}")
    secret = tmp_path.parent / (tmp_path.name + "-secret")
    secret.write_text('"private"')
    original = os.open

    def racing_open(path, flags, *args, **kwargs):
        if path == "package.json":
            (tmp_path / path).unlink()
            (tmp_path / path).symlink_to(secret)
        return original(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", racing_open)
    with pytest.raises(OSError):
        assess(tmp_path)


def test_human_report_escapes_untrusted_terminal_control_characters(tmp_path):
    put(tmp_path, "evil\x1b[31m/package.json", "{}")
    assert "\x1b" not in human_report(assess(tmp_path))


def test_static_setuptools_discovery_never_resolves_dynamic_attributes(tmp_path):
    put(
        tmp_path,
        "setup.cfg",
        "[metadata]\nname=legacy\nversion=attr: application.version\n"
        "[options]\npython_requires=>=3.7\ninstall_requires=\n    click>=8\n"
        "[tool:pytest]\ntestpaths=tests\n",
    )
    put(tmp_path, "application.py", 'raise RuntimeError("must not import")')
    put(tmp_path, "setup.py", 'raise RuntimeError("must not execute")')
    project = assess(tmp_path)["projects"][0]
    assert project["id"] == "python:."
    assert project["build_systems"] == ["setuptools-config"]
    assert project["runtime_requirements"] == {"python": ">=3.7"}
    assert project["declared_dependencies"][0]["declaration"] == "click>=8"
    assert project["proposed_checks"] == [["python", "-m", "pytest"]]
    assert project["build_health"] == "not-run"


def test_conflicting_packaging_runtime_metadata_is_not_silently_overwritten(tmp_path):
    put(tmp_path, "pyproject.toml", '[project]\nrequires-python=">=3.9"\n')
    put(tmp_path, "setup.cfg", "[metadata]\nname=legacy\n[options]\npython_requires=>=3.7\n")
    report = assess(tmp_path)
    assert report["status"] == "partial"
    assert report["projects"][0]["runtime_requirements"] == {"python": ">=3.9"}
    assert report["diagnostics"][0]["kind"] == "conflicting-runtime-declarations"
