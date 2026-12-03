"""Capability dispatch: native TypeScript analysis or a trusted configuration migration."""

import json
import re
import tomllib
from pathlib import Path

from .analysis import compiler, plan
from .assessment import assess
from .core import digest, tree
from .transformations import build_system


def configuration_migration(manifest):
    return manifest.get("family") in {"setuptools-build", "maven-release"}


def analyze_repository(root: Path, manifest: dict) -> dict:
    if not configuration_migration(manifest):
        return compiler("analyze", root=str(root))
    files = tree(root)
    return {
        "kind": "configuration",
        "files": sorted(files),
        "edges": [],
        "symbols": [],
        "unresolved": [],
        "scope": "Static build-configuration evidence only; no target-language semantic graph is claimed.",
        "projects": assess(root)["projects"],
        "evidence": [{"path": name, "sha256": digest(files[name])} for name in manifest["seedFiles"]],
    }


def plan_migration(graph: dict, manifest: dict) -> list[dict]:
    if not configuration_migration(manifest):
        return plan(graph, manifest)
    if not all(name in graph["files"] for name in manifest["seedFiles"]):
        raise ValueError("Configuration planning preconditions failed")
    return [
        {
            "id": "task-0",
            "files": manifest["allowedFiles"],
            "dependsOn": [],
            "kind": "deterministic",
            "transformation": manifest["transformer"],
            "risk": "low",
            "evidence": graph["evidence"],
            "creates": manifest["allowedNewFiles"],
            "preconditions": (
                ["Exact pinned source", "Reviewed single Maven compiler configuration"]
                if manifest["family"] == "maven-release"
                else ["Exact pinned source", "Reviewed setuptools shim", "Target manifest absent"]
            ),
            "completion": (
                "Original JDK 8/17 tests, JAR API/resources, independent API-boundary controls"
                if manifest["family"] == "maven-release"
                else "Unchanged tests and distribution payload; independent installed-wheel checks"
            ),
        }
    ]


def migration_assertions(files: dict, manifest: dict) -> bool:
    if not configuration_migration(manifest):
        return compiler("assert", files=files, recipe=manifest)
    if manifest["family"] == "maven-release":
        return digest(files.get("pom.xml", "")) == manifest["resultPomSha256"]
    try:
        return tomllib.loads(files["pyproject.toml"]) == build_system(manifest)
    except (KeyError, ValueError):
        return False


def build_receipt(result: dict, manifest: dict | None = None) -> dict:
    if manifest and manifest["family"] == "maven-release":
        return java_build_receipt(result)
    marker = "REPOSHIFT_PACKAGE_RESULT:"
    lines = [line[len(marker) :] for line in result["output"].splitlines() if line.startswith(marker)]
    if len(lines) != 1:
        raise ValueError("Build did not produce exactly one completed packaging receipt")
    receipt = json.loads(lines[0])
    if (
        not isinstance(receipt, dict)
        or set(receipt) != {"kind", "wheelFiles", "sdistFiles", "sdistSources"}
        or receipt.get("kind") != "package-build-v1"
        or not isinstance(receipt.get("sdistSources"), list)
    ):
        raise ValueError("Invalid packaging receipt")
    for field in ("wheelFiles", "sdistFiles"):
        entries = receipt.get(field)
        if not isinstance(entries, dict) or not 1 <= len(entries) <= 2000:
            raise ValueError("Invalid packaging receipt file map")
        for name, checksum in entries.items():
            if (
                not isinstance(name, str)
                or not name
                or name == "."
                or "\0" in name
                or "\\" in name
                or Path(name).as_posix() != name
                or Path(name).is_absolute()
                or ".." in Path(name).parts
                or not isinstance(checksum, str)
                or not re.fullmatch(r"[0-9a-f]{64}", checksum)
            ):
                raise ValueError("Invalid packaging receipt file identity")
    sources = receipt["sdistSources"]
    if (
        not 1 <= len(sources) <= 2000
        or not all(isinstance(name, str) for name in sources)
        or sources != sorted(set(sources))
        or any(
            not name
            or "\0" in name
            or "\\" in name
            or Path(name).is_absolute()
            or ".." in Path(name).parts
            or Path(name).as_posix() != name
            for name in sources
        )
    ):
        raise ValueError("Invalid source-distribution manifest receipt")
    return receipt


def compare_builds(before: dict, after: dict, new_manifest: str, generated_sources: str) -> dict:
    if before["wheelFiles"] != after["wheelFiles"]:
        return {"passed": False, "diagnostic": "Wheel contents or metadata changed"}
    expected = {**before["sdistFiles"], "pyproject.toml": digest(new_manifest)}
    changed = {
        name
        for name in set(expected) | set(after["sdistFiles"])
        if expected.get(name) != after["sdistFiles"].get(name)
    }
    # SOURCES is generated bookkeeping; require its exact expected entry addition separately.
    if changed - {generated_sources}:
        return {"passed": False, "diagnostic": "Unexpected source-distribution change"}
    if after["sdistSources"] != sorted([*before["sdistSources"], "pyproject.toml"]):
        return {"passed": False, "diagnostic": "Source manifest changed beyond the declared addition"}
    return {"passed": True, "diagnostic": ""}


def java_build_receipt(result: dict) -> dict:
    marker = "REPOSHIFT_JAVA_RESULT:"
    lines = [line[len(marker) :] for line in result["output"].splitlines() if line.startswith(marker)]
    if len(lines) != 1:
        raise ValueError("Java build did not produce exactly one completed receipt")
    receipt = json.loads(lines[0])
    fields = {
        "kind",
        "apiSha256",
        "classes",
        "classVersions",
        "resources",
        "jarEntries",
        "embeddedPomSha256",
        "dependencyInventorySha256",
    }
    if not isinstance(receipt, dict) or set(receipt) != fields or receipt["kind"] != "java-build-v1":
        raise ValueError("Invalid Java build receipt")

    def checksum(value):
        return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)

    for field in ("apiSha256", "embeddedPomSha256", "dependencyInventorySha256"):
        if not checksum(receipt[field]):
            raise ValueError("Invalid Java artifact identity")
    for field in ("classes", "resources"):
        entries = receipt[field]
        if not isinstance(entries, dict) or not 1 <= len(entries) <= 2000:
            raise ValueError("Invalid Java artifact file map")
        for name, value in entries.items():
            if (
                not isinstance(name, str)
                or not name
                or "\x00" in name
                or "\\" in name
                or Path(name).is_absolute()
                or ".." in Path(name).parts
                or Path(name).as_posix() != name
                or not checksum(value)
            ):
                raise ValueError("Invalid Java artifact entry")
    members = receipt["jarEntries"]
    if (
        not isinstance(members, list)
        or not 1 <= len(members) <= 4001
        or not all(isinstance(name, str) for name in members)
        or members != sorted(set(members))
        or not isinstance(receipt["classVersions"], dict)
    ):
        raise ValueError("Invalid Java JAR membership")
    expected = sorted([*receipt["classes"], *receipt["resources"], "META-INF/maven/org.json/json/pom.xml"])
    if receipt["jarEntries"] != expected or set(receipt["classVersions"]) != set(receipt["classes"]):
        raise ValueError("Java JAR membership is incomplete")
    for name, version in receipt["classVersions"].items():
        required = 53 if name == "META-INF/versions/9/module-info.class" else 52
        if not name.endswith(".class") or type(version) is not int or version != required:
            raise ValueError("Unexpected Java target version")
    return receipt


def compare_profile_builds(before: dict, result: dict, files: dict, manifest: dict) -> dict:
    after = build_receipt(result, manifest)
    if manifest["family"] == "setuptools-build":
        return compare_builds(before, after, files["pyproject.toml"], manifest["generatedSourceManifest"])
    unchanged = ("apiSha256", "classVersions", "resources", "jarEntries", "dependencyInventorySha256")
    passed = (
        all(before[key] == after[key] for key in unchanged)
        and before["embeddedPomSha256"] == manifest["sourcePomSha256"]
        and after["embeddedPomSha256"] == manifest["resultPomSha256"]
    )
    return {
        "passed": passed,
        "diagnostic": "" if passed else "Java JAR API, resources, membership or compiler target changed",
    }
