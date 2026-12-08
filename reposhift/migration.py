"""Dispatch native TypeScript, reviewed configuration edits, and Python Retry modernization."""

import json
import re
import tomllib
from collections import Counter
from pathlib import Path, PurePosixPath

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from .analysis import compiler, plan
from .assessment import assess
from .core import RETRY_FAMILY, digest, tree
from .transformations import build_system


def configuration_migration(manifest):
    return manifest.get("family") in {"setuptools-build", "maven-release"}


def artifact_migration(manifest):
    return configuration_migration(manifest) or manifest.get("family") == RETRY_FAMILY


def _retry_occurrences(files, manifest):
    from .python_retry import CAPABILITY, analyze

    owned = set(manifest["sourcePaths"])
    roots = {PurePosixPath(path).parts[0] for path in owned}
    result = analyze(files, owned)
    for path, content in files.items():
        if (
            path not in owned
            and path.endswith(".py")
            and PurePosixPath(path).parts[0] in roots
            and any(old in content for old in CAPABILITY["renames"])
            and analyze(files, [path])["legacyCount"]
        ):
            raise ValueError(f"Unowned legacy urllib3 Retry usage in the frozen source package: {path}")
    return result


def analyze_repository(root: Path, manifest: dict) -> dict:
    if manifest.get("family") == RETRY_FAMILY:
        from .python_retry import dependency_patch

        files = tree(root)
        result = _retry_occurrences(files, manifest)
        if (
            result["legacyCount"] != manifest["legacyOccurrences"]
            or result["modernCount"]
            or {item["path"] for item in result["occurrences"]} != set(manifest["sourcePaths"])
        ):
            raise ValueError("Retry API source differs from the frozen legacy occurrence inventory")
        dependency_edits = dependency_patch(files, manifest["dependencyFiles"])["edits"]
        if {edit["path"] for edit in dependency_edits} != set(manifest["dependencyFiles"]):
            raise ValueError("Retry API source lacks an expected dependency declaration edit")
        evidence = result["evidence"] + [
            {"path": path, "sha256": digest(files[path])} for path in manifest["dependencyFiles"]
        ]
        return {
            "kind": RETRY_FAMILY,
            "files": sorted(files),
            "edges": [],
            "symbols": result["occurrences"],
            "unresolved": [],
            "evidence": sorted(evidence, key=lambda item: item["path"]),
        }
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
    if manifest.get("family") == RETRY_FAMILY:
        from .python_retry import CAPABILITY

        if graph.get("kind") != RETRY_FAMILY or {item["path"] for item in graph["evidence"]} != set(
            manifest["allowedFiles"]
        ):
            raise ValueError("Retry API plan lacks all owned source and dependency evidence")
        return [
            {
                "id": "task-0",
                "files": sorted(manifest["allowedFiles"]),
                "dependsOn": [],
                "creates": [],
                "kind": "deterministic",
                "transformation": CAPABILITY["id"],
                "risk": CAPABILITY["risk"],
                "preconditions": CAPABILITY["preconditions"],
                "completion": "Apply source and dependency edits atomically; "
                "pass original suites, independent policy checks, and exact-tree review",
                "evidence": graph["evidence"],
            }
        ]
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
    if manifest.get("family") == RETRY_FAMILY:
        from .python_retry import dependency_assertions

        try:
            result = _retry_occurrences(files, manifest)
        except ValueError:
            return False
        return (
            not result["legacyCount"]
            and result["modernCount"] == manifest["legacyOccurrences"]
            and {item["path"] for item in result["occurrences"]} == set(manifest["sourcePaths"])
            and dependency_assertions(files, manifest["dependencyFiles"])
        )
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
    if manifest and manifest["family"] == RETRY_FAMILY:
        return python_source_build_receipt(result)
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
    if manifest["family"] == RETRY_FAMILY:
        return _compare_python_source_builds(before, after, files, manifest["sourcePaths"])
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


def _sha256(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def retry_verification_receipt(result: dict, manifest: dict) -> dict:
    marker = "REPOSHIFT_RETRY_COMPLETE:"
    lines = [line[len(marker) :] for line in result["output"].splitlines() if line.startswith(marker)]
    if result["code"] or len(lines) != 1:
        raise ValueError("Retry verification did not produce exactly one completed receipt")
    receipt = json.loads(lines[0])
    if (
        not isinstance(receipt, dict)
        or set(receipt) != {"kind", "nonce", "environments", "casesPerEnvironment"}
        or receipt["kind"] != "retry-independent-complete"
        or not _sha256(receipt["nonce"])
        or type(receipt["casesPerEnvironment"]) is not int
        or receipt["casesPerEnvironment"] != manifest["behaviorCases"]
        or not isinstance(receipt["environments"], dict)
        or set(receipt["environments"]) != {"baseline", "target"}
    ):
        raise ValueError("Invalid independent Retry verification receipt")
    versions = manifest["runtimeVersions"]
    for label, environment in receipt["environments"].items():
        root = f"/tmp/installed-{label}"
        if (
            not isinstance(environment, dict)
            or set(environment)
            != {"python", "requests", "urllib3", "source_root", "source_module", "adaptations"}
            or environment["python"] != versions["python"]
            or environment["requests"] != versions["requests"]
            or environment["urllib3"] != versions[f"{label}Urllib3"]
            or environment["source_root"] != root
            or not isinstance(environment["source_module"], str)
            or environment["source_module"] not in {f"{root}/{path}" for path in manifest["sourcePaths"]}
            or not isinstance(environment["adaptations"], list)
            or len(environment["adaptations"]) > 16
            or any(
                not isinstance(value, str) or not value or len(value) > 300 or "\0" in value
                for value in environment["adaptations"]
            )
        ):
            raise ValueError(f"Invalid {label} Retry verification environment")
    return receipt


def _wheel_metadata_path(entries):
    metadata = [name for name in entries if name.count("/") == 1 and name.endswith(".dist-info/METADATA")]
    if len(metadata) != 1:
        raise ValueError("Missing unique Python distribution wheel metadata")
    return metadata[0]


def _unique_wheel_receipt_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate Python source wheel receipt field")
    return result


def python_source_build_receipt(result: dict) -> dict:
    marker = "REPOSHIFT_PYTHON_SOURCE_RESULT:"
    lines = [line[len(marker) :] for line in result["output"].splitlines() if line.startswith(marker)]
    if len(lines) != 1:
        raise ValueError("Build did not produce exactly one completed Python source wheel receipt")
    receipt = json.loads(lines[0], object_pairs_hook=_unique_wheel_receipt_fields)
    if (
        not isinstance(receipt, dict)
        or set(receipt) != {"kind", "wheelFiles", "metadata"}
        or receipt["kind"] != "python-source-build-v1"
    ):
        raise ValueError("Invalid Python source wheel receipt")
    entries = receipt["wheelFiles"]
    metadata = receipt["metadata"]
    if (
        not isinstance(entries, dict)
        or not 1 <= len(entries) <= 2000
        or any(
            not isinstance(name, str)
            or not name
            or name == "."
            or "\0" in name
            or "\\" in name
            or PurePosixPath(name).is_absolute()
            or PurePosixPath(name).as_posix() != name
            or ".." in PurePosixPath(name).parts
            or not _sha256(checksum)
            for name, checksum in entries.items()
        )
    ):
        raise ValueError("Invalid Python source wheel contents")
    metadata_path = _wheel_metadata_path(entries)
    record_path = metadata_path.removesuffix("METADATA") + "RECORD"
    if record_path in entries or any(
        name.startswith((metadata_path + "/", record_path + "/")) for name in entries
    ):
        raise ValueError("Invalid distribution METADATA or RECORD inventory")
    if (
        not isinstance(metadata, dict)
        or set(metadata) != {"name", "version", "requiresPython", "requiresDist", "protectedMetadataSha256"}
        or any(not isinstance(metadata[field], str) or not metadata[field] for field in ("name", "version"))
        or (metadata["requiresPython"] is not None and not isinstance(metadata["requiresPython"], str))
        or not _sha256(metadata["protectedMetadataSha256"])
        or not isinstance(metadata["requiresDist"], list)
        or len(metadata["requiresDist"]) > 2000
        or any(not isinstance(dep, str) for dep in metadata["requiresDist"])
        or metadata["requiresDist"] != sorted(metadata["requiresDist"])
    ):
        raise ValueError("Invalid Python source wheel distribution metadata")
    try:
        for dep in metadata["requiresDist"]:
            Requirement(dep)
    except InvalidRequirement as exc:
        raise ValueError("Invalid Python source wheel dependency declaration") from exc
    return receipt


def _compare_python_source_builds(before, after, files, source_paths):
    from .python_retry import DEPENDENCY_FLOOR

    original, migrated = before["wheelFiles"], after["wheelFiles"]
    if original.keys() != migrated.keys() or not set(source_paths) <= original.keys():
        return {
            "passed": False,
            "diagnostic": "Python wheel membership changed or an owned module is missing",
        }
    metadata_path = _wheel_metadata_path(original)
    if any(
        original[name] != migrated[name] for name in original.keys() - set(source_paths) - {metadata_path}
    ):
        return {"passed": False, "diagnostic": "Protected Python wheel content changed"}
    if any(
        name not in files or original[name] == migrated[name] or migrated[name] != digest(files[name])
        for name in source_paths
    ):
        return {"passed": False, "diagnostic": "Packaged Python sources differ from the migrated owned files"}
    old_metadata, new_metadata = before["metadata"], after["metadata"]
    old_requirements = Counter(map(Requirement, old_metadata["requiresDist"]))
    new_requirements = Counter(map(Requirement, new_metadata["requiresDist"]))
    if (
        any(old_metadata[key] != new_metadata[key] for key in old_metadata.keys() - {"requiresDist"})
        or any(canonicalize_name(dep.name) == "urllib3" for dep in old_requirements)
        or new_requirements != old_requirements + Counter([Requirement(DEPENDENCY_FLOOR)])
    ):
        return {
            "passed": False,
            "diagnostic": "Python wheel metadata changed beyond the declared urllib3 floor",
        }
    return {"passed": True, "diagnostic": ""}
