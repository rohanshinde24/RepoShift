"""Bounded, read-only project discovery. Repository text is never executable policy."""

import configparser
import json
import os
import resource
import stat
import sys
import time
import tomllib
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol
from xml.etree import ElementTree

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "target",
    "__pycache__",
    ".runs",
    ".pytest_cache",
    ".ruff_cache",
    ".gradle",
    ".idea",
    ".next",
    "bin",
    "obj",
}
EXTENSIONS = {
    ".java": "java",
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".cs": "csharp",
}
MANIFESTS = {"package.json", "pyproject.toml", "setup.cfg", "pom.xml", "build.gradle", "build.gradle.kts"}
LOCKFILES = {
    "package-lock.json",
    "npm-shrinkwrap.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "uv.lock",
    "poetry.lock",
}


@dataclass(frozen=True)
class ScanLimits:
    entries: int = 20000
    manifest_bytes: int = 256000
    total_manifest_bytes: int = 4000000
    seconds: float = 10


@dataclass
class Project:
    id: str
    language: str
    root: str
    manifests: list[str]
    build_systems: list[str]
    declared_dependencies: list[dict] = field(default_factory=list)
    runtime_requirements: dict = field(default_factory=dict)
    framework_hints: list[str] = field(default_factory=list)
    proposed_checks: list[list[str]] = field(default_factory=list)
    build_health: str = "not-run"
    dependency_resolution: str = "not-run"
    migration_support: str = "not-established-for-this-repository"


class AssessmentAdapter(Protocol):
    """Static discovery only; execution requires a separate trusted migration profile."""

    language: str

    def discover(self, manifests: dict[str, str]) -> list[Project]: ...


def _project(language, path, systems):
    parent = Path(path).parent.as_posix()
    return Project(f"{language}:{parent}", language, parent, [path], systems)


class JavaScriptAdapter:
    language = "javascript-typescript"

    def discover(self, manifests):
        projects = []
        for path, content in manifests.items():
            if Path(path).name != "package.json":
                continue
            data = json.loads(content)
            project = _project(self.language, path, ["npm-compatible"])
            for group in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                for name, version in data.get(group, {}).items():
                    project.declared_dependencies.append(
                        {"name": name, "constraint": version, "scope": group, "manifest": path}
                    )
                    if name in {"react", "next", "vue", "angular", "@angular/core", "express", "fastify"}:
                        project.framework_hints.append(name)
            project.runtime_requirements = data.get("engines", {})
            # Commands are fixed suggestions, never manifest script bodies.
            for script in ("build", "test"):
                if script in data.get("scripts", {}):
                    project.proposed_checks.append(["npm", "run", script])
            projects.append(project)
        return projects


class PythonAdapter:
    language = "python"

    def discover(self, manifests):
        projects = []
        for path, content in manifests.items():
            if Path(path).name == "setup.cfg":
                configuration = configparser.ConfigParser(interpolation=None)
                configuration.read_string(content)
                if not configuration.has_section("metadata") or not configuration.has_section("options"):
                    continue
                project = _project(self.language, path, ["setuptools-config"])
                options = configuration["options"]
                if "python_requires" in options:
                    project.runtime_requirements["python"] = options["python_requires"]
                for declaration in options.get("install_requires", "").splitlines():
                    if declaration.strip() and not declaration.lstrip().startswith("#"):
                        project.declared_dependencies.append(
                            {"declaration": declaration.strip(), "scope": "runtime", "manifest": path}
                        )
                if configuration.has_section("tool:pytest"):
                    project.proposed_checks.append(["python", "-m", "pytest"])
                projects.append(project)
                continue
            if Path(path).name != "pyproject.toml":
                continue
            data = tomllib.loads(content)
            project = _project(self.language, path, ["pyproject"])
            metadata = data.get("project", {})
            if "requires-python" in metadata:
                project.runtime_requirements["python"] = metadata["requires-python"]
            for declaration in metadata.get("dependencies", []):
                project.declared_dependencies.append(
                    {"declaration": declaration, "scope": "runtime", "manifest": path}
                )
            for group, dependencies in metadata.get("optional-dependencies", {}).items():
                for declaration in dependencies:
                    project.declared_dependencies.append(
                        {"declaration": declaration, "scope": f"optional:{group}", "manifest": path}
                    )
            if "pytest" in data.get("tool", {}):
                project.proposed_checks.append(["python", "-m", "pytest"])
            projects.append(project)
        return projects


class JavaAdapter:
    language = "java"

    def discover(self, manifests):
        projects = {}
        for path, content in manifests.items():
            name = Path(path).name
            if name not in {"pom.xml", "build.gradle", "build.gradle.kts"}:
                continue
            project = _project(self.language, path, ["maven" if name == "pom.xml" else "gradle"])
            if name == "pom.xml":
                if "<!DOCTYPE" in content.upper() or "<!ENTITY" in content.upper():
                    raise ValueError("XML declarations are not supported")
                document = ElementTree.fromstring(content)
                for dependency in document.findall("./{*}dependencies/{*}dependency"):
                    group = dependency.findtext("{*}groupId", "")
                    artifact = dependency.findtext("{*}artifactId", "")
                    project.declared_dependencies.append(
                        {
                            "name": f"{group}:{artifact}",
                            "constraint": dependency.findtext("{*}version"),
                            "scope": dependency.findtext("{*}scope", "compile"),
                            "manifest": path,
                        }
                    )
                    if group == "org.springframework.boot":
                        project.framework_hints.append("spring-boot")
                for key in ("maven.compiler.release", "maven.compiler.source", "java.version"):
                    value = document.findtext(f"./{{*}}properties/{{*}}{key}")
                    if value:
                        project.runtime_requirements[key] = value
                project.proposed_checks = [["mvn", "verify"]]
            else:
                # Gradle is executable code. Detection does not evaluate its configuration.
                project.proposed_checks = [["gradle", "build"]]
            if project.id in projects:
                existing = projects[project.id]
                existing.manifests += project.manifests
                existing.build_systems = sorted(set(existing.build_systems + project.build_systems))
                existing.proposed_checks += project.proposed_checks
            else:
                projects[project.id] = project
        return list(projects.values())


ADAPTERS: tuple[AssessmentAdapter, ...] = (JavaScriptAdapter(), PythonAdapter(), JavaAdapter())


def assess(root: Path, limits: ScanLimits | None = None) -> dict:
    limits = limits or ScanLimits()
    if min(limits.entries, limits.manifest_bytes, limits.total_manifest_bytes, limits.seconds) <= 0:
        raise ValueError("Assessment budget exceeded: limits must be positive")
    started = time.monotonic()
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Assessment requires a directory")
    paths, manifests, diagnostics = set(), {}, []
    languages = Counter()
    entries = total_bytes = 0

    def scan(descriptor, prefix="", depth=0):
        nonlocal entries, total_bytes
        if depth > 64:
            raise ValueError("Assessment directory depth budget exceeded")
        # Stream directory entries: a wide directory cannot allocate an unbounded listing first.
        with os.scandir(descriptor) as iterator:
            for entry in iterator:
                entries += 1
                if entries > limits.entries or time.monotonic() - started > limits.seconds:
                    raise ValueError("Assessment scan budget exceeded; use a smaller checkout")
                name = entry.name
                if name.startswith(".") or name.endswith((".pem", ".key")):
                    continue
                relative = f"{prefix}/{name}" if prefix else name
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    if name in SKIP_DIRS:
                        continue
                    child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
                    try:
                        scan(child, relative, depth + 1)
                    finally:
                        os.close(child)
                    continue
                if not stat.S_ISREG(info.st_mode):
                    diagnostics.append({"path": relative, "kind": "skipped-nonregular-file"})
                    continue
                paths.add(relative)
                if language := EXTENSIONS.get(Path(name).suffix):
                    languages[language] += 1
                if name not in MANIFESTS:
                    continue
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
                with os.fdopen(fd, "rb") as handle:
                    if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                        raise ValueError("Manifest changed during assessment")
                    raw = handle.read(limits.manifest_bytes + 1)
                total_bytes += len(raw)
                if len(raw) > limits.manifest_bytes or total_bytes > limits.total_manifest_bytes:
                    raise ValueError("Assessment manifest budget exceeded")
                try:
                    manifests[relative] = raw.decode("utf-8")
                except UnicodeError:
                    diagnostics.append({"path": relative, "kind": "invalid-manifest-encoding"})

    # Directory descriptors anchor reads even if a directory is renamed while scanning.
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        scan(descriptor)
    finally:
        os.close(descriptor)
    projects = {}
    # Parse each manifest independently so one bad module cannot hide healthy modules.
    for adapter in ADAPTERS:
        for path, content in sorted(manifests.items()):
            try:
                for project in adapter.discover({path: content}):
                    if existing := projects.get(project.id):
                        existing.manifests += project.manifests
                        existing.build_systems = sorted(set(existing.build_systems + project.build_systems))
                        existing.proposed_checks += project.proposed_checks
                        existing.declared_dependencies += project.declared_dependencies
                        for key, value in project.runtime_requirements.items():
                            if (
                                key in existing.runtime_requirements
                                and existing.runtime_requirements[key] != value
                            ):
                                diagnostics.append(
                                    {
                                        "path": path,
                                        "kind": "conflicting-runtime-declarations",
                                        "adapter": adapter.language,
                                    }
                                )
                            else:
                                existing.runtime_requirements[key] = value
                        existing.framework_hints += project.framework_hints
                    else:
                        projects[project.id] = project
            except (
                ValueError,
                TypeError,
                AttributeError,
                RecursionError,
                ElementTree.ParseError,
                configparser.Error,
            ):
                diagnostics.append(
                    {"path": path, "kind": "invalid-project-manifest", "adapter": adapter.language}
                )
    # Do not emit parser errors: they can contain secret repository values.
    return {
        "schemaVersion": 1,
        "mode": "assessment-only",
        "status": "partial" if diagnostics else "complete",
        "languages": dict(sorted(languages.items())),
        "projects": [
            asdict(project) for project in sorted(projects.values(), key=lambda project: project.id)
        ],
        "lockfiles": sorted(path for path in paths if Path(path).name in LOCKFILES),
        "testLocations": sorted(
            path
            for path in paths
            if Path(path).suffix in EXTENSIONS
            and (
                set(Path(path).parts) & {"test", "tests", "__tests__", "python_tests"}
                or Path(path).name.startswith("test_")
                or any(marker in Path(path).name for marker in (".test.", ".spec."))
            )
        ),
        "diagnostics": sorted(diagnostics, key=lambda item: (item["path"], item["kind"])),
        "validation": {"build": "not-run", "tests": "not-run", "security": "not-run"},
        "policy": {
            "repositoryCommandsExecuted": False,
            "modelCalls": 0,
            "repositoryModified": False,
            "proposedChecksRequireReview": True,
        },
        "limitations": [
            "Manifest and filename discovery only; no semantic graph or resolved transitive dependencies.",
            "Hidden and generated/dependency directories are excluded; only recognized manifests are read.",
            "Gradle scripts, Python dynamic metadata, and legacy setup files are not evaluated.",
            "C# file detection does not establish a .NET adapter or migration support.",
            "Declared metadata is untrusted and may be sensitive; review before sharing this report.",
        ],
        "telemetry": {
            "indexingMs": round((time.monotonic() - started) * 1000, 3),
            "entriesExamined": entries,
            "manifestBytesRead": total_bytes,
            "processPeakRssBytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            * (1 if sys.platform == "darwin" else 1024),
            "memoryScope": "CLI process lifetime high-water mark, not incremental assessment allocation",
            "contextTokens": 0,
            "contextTokenScope": "No model context was created.",
        },
    }


def human_report(report: dict) -> str:
    rows = [f"Repository assessment: {report['status']}", "Languages: " + ", ".join(report["languages"])]
    for project in report["projects"]:
        rows.append(
            f"- {json.dumps(project['id'])} ({', '.join(project['build_systems'])}); build/tests not run"
        )
    rows.append("No repository commands, model calls, or edits. Proposed checks require review.")
    rows.extend(f"Limitation: {value}" for value in report["limitations"])
    rows.extend(
        f"Diagnostic: {json.dumps(value['path'])}: {value['kind']}" for value in report["diagnostics"]
    )
    return "\n".join(rows)
