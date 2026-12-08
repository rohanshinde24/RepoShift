"""Bounded, read-only investigation of a frozen repository snapshot."""

import configparser
import hashlib
import json
import math
import os
import re
import stat
import time
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, fields
from itertools import accumulate
from pathlib import Path, PurePosixPath
from threading import Lock
from types import MappingProxyType
from typing import TypedDict
from xml.etree import ElementTree

import libcst as cst
from libcst.metadata import MetadataWrapper
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from . import assessment, python_retry
from .core import RETRY_ANALYSIS_CONTRACT, digest

TOOLS = (
    "inspect_repository",
    "read_manifest",
    "find_dependency_usages",
    "read_source",
    "discover_tests",
    "inspect_build_configuration",
)

_SKIP_DIRS = assessment.SKIP_DIRS | {
    "bower_components",
    "coverage",
    "deps",
    "env",
    "htmlcov",
    "site-packages",
    "third_party",
    "vendor",
}
_SECRET_SUFFIXES = {".gpg", ".jks", ".kdbx", ".key", ".keystore", ".p12", ".pem", ".pfx"}
_SECRET_STEMS = {
    "access-token",
    "api-key",
    "apikey",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
    "oauth-token",
    "password",
    "private-key",
    "secret",
    "token",
}
_SECRET_TOKENS = {"credential", "credentials", "keyring", "passwords", "secrets"}
_SECRET_FILES = {"auth.json", "gcloud.json", "terraform.tfstate"}
_JS_LOCKFILES = {"bun.lock", "npm-shrinkwrap.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock"}
_PYTHON_LOCKFILES = {"Pipfile.lock", "pdm.lock", "poetry.lock", "pylock.toml", "uv.lock"}
_LOCKFILES = _JS_LOCKFILES | _PYTHON_LOCKFILES | {"go.sum", "gradle.lockfile"}
_PYTHON_MANIFESTS = {"Pipfile", "pyproject.toml", "setup.cfg", "setup.py"}
_JAVA_MANIFESTS = {"build.gradle", "build.gradle.kts", "gradle.lockfile", "pom.xml"}
_LANGUAGES = assessment.EXTENSIONS | {
    ".pyi": "python",
    ".pyw": "python",
    ".mts": "typescript",
    ".cts": "typescript",
}
_BUILD_FILES = (
    assessment.MANIFESTS
    | _LOCKFILES
    | {
        "Cargo.toml",
        "Dockerfile",
        "Gemfile",
        "Makefile",
        "Pipfile",
        "go.mod",
        "setup.py",
        ".python-version",
    }
)
_TEST_CONFIGS = {
    "pytest.ini",
    "tox.ini",
    "jest.config.js",
    "jest.config.ts",
    "vitest.config.js",
    "vitest.config.ts",
}
_TEXT_SUFFIXES = set(_LANGUAGES) | {
    ".cfg",
    ".go",
    ".ini",
    ".json",
    ".kt",
    ".kts",
    ".map",
    ".md",
    ".rb",
    ".rs",
    ".rst",
    ".sh",
    ".toml",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
_TEST_PARTS = {"test", "tests", "testing", "__tests__", "python_tests"}
_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
_INVENTORY_KINDS = {"manifest": 0, "lockfile": 1, "semantic-source": 2, "other-text": 3}
_INVENTORY_PAGE_MAX_BYTES = 2800
_ASSESSMENT_LIST_BUDGETS = {
    "projects": 1400,
    "declaredDependencies": 2000,
    "diagnostics": 700,
    "manifests": 700,
    "lockfiles": 700,
}


class InvestigationError(ValueError):
    """The investigation request cannot be safely completed."""


class InvestigationBudgetError(InvestigationError):
    """A fixed repository or session budget was exceeded."""


class EvidenceUnavailableError(InvestigationError):
    """A permitted read requested unavailable evidence; no access was granted."""


class SourceDriftError(InvestigationError):
    """The live repository no longer matches the session snapshot."""


@dataclass(frozen=True)
class InvestigationLimits:
    entries: int = 15000
    files: int = 2500
    file_bytes: int = 512000
    total_bytes: int = 10000000
    output_bytes: int = 256000
    calls: int = 24
    lines: int = 120
    seconds: float = 10
    depth: int = 40

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name == "seconds":
                valid = type(value) in {int, float} and math.isfinite(value) and value > 0
            else:
                valid = type(value) is int and value > 0
            if not valid:
                raise InvestigationError(
                    "Investigation limits must be positive finite numbers of the right type"
                )


SessionLimits = InvestigationLimits


class EvidenceReceipt(TypedDict):
    tool: str
    sourceSnapshot: str
    evidenceId: str
    data: dict
    untrusted: bool


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _bounded_prefix(values, byte_limit):
    result = []
    for value in values:
        size = len(_canonical(value)) + 1
        if size > byte_limit:
            break
        result.append(value)
        byte_limit -= size
    return result


def _requirements_file(name):
    return re.fullmatch(r"(?:requirements|constraints)(?:[-_.][\w.-]+)?\.(?:txt|in)", name) is not None


def is_python_dependency_authority(path: str | PurePosixPath) -> bool:
    name = PurePosixPath(path).name
    return name in _PYTHON_MANIFESTS | _PYTHON_LOCKFILES or _requirements_file(name)


def _is_manifest(name):
    return name in _BUILD_FILES or name in _TEST_CONFIGS or _requirements_file(name)


def _file_kind(path):
    if path.name in _LOCKFILES:
        return "lockfile"
    if _is_manifest(path.name):
        return "manifest"
    return "semantic-source" if path.suffix in _LANGUAGES else "other-text"


def _coverage_ecosystem(path, kind):
    if kind == "semantic-source":
        language = _LANGUAGES[path.suffix]
        return "javascript-typescript" if language in {"javascript", "typescript"} else language
    name = path.name
    if is_python_dependency_authority(path):
        return "python"
    if name in _JAVA_MANIFESTS:
        return "java"
    if name in _JS_LOCKFILES or name == "package.json":
        return "javascript-typescript"
    return None


def _metadata_only_reason(path, kind):
    if path.name in _JS_LOCKFILES:
        return "lockfile-exceeds-text-budget"
    if kind == "semantic-source" and path.name.endswith((".min.js", ".min.cjs", ".min.mjs")):
        return "minified-bundle-filename-exceeds-text-budget"
    if kind == "other-text" and (
        path.suffix in {".map", ".md", ".rst"}
        or (path.suffix in {".json", ".yaml", ".yml"} and set(path.parts[:-1]) & {"fixtures", "cassettes"})
    ):
        return "supporting-artifact-exceeds-text-budget"
    return None


def _protected_name(name):
    lowered = name.lower()
    base = PurePosixPath(lowered)
    stem = base.stem.replace("_key", "-key")
    tokens = set(re.split(r"[^a-z0-9]+", lowered))
    return (
        (name.startswith(".") and name != ".python-version")
        or lowered in _SKIP_DIRS
        or lowered in _SECRET_FILES
        or lowered.endswith(".egg-info")
        or base.suffix in _SECRET_SUFFIXES
        or stem in _SECRET_STEMS
        or bool(tokens & _SECRET_TOKENS)
        or lowered.startswith(("service-account", "service_account"))
    )


def _normalized_path(value):
    if type(value) is not str or not value or len(value) > 1024:
        raise InvestigationError("Expected a normalized repository-relative path")
    path = PurePosixPath(value)
    if (
        not path.parts
        or path.is_absolute()
        or path.as_posix() != value
        or "\\" in value
        or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in value)
        or any(part == ".." or _protected_name(part) for part in path.parts)
    ):
        raise InvestigationError("Path is outside the investigation scope")
    return value


def _check_time(deadline):
    if time.monotonic() >= deadline:
        raise InvestigationBudgetError("Investigation time budget exceeded")


def _file_identity(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _read_file(descriptor, name, scanned, limit, *, hash_only, deadline):
    opened = os.open(name, _FILE_FLAGS, dir_fd=descriptor)
    with os.fdopen(opened, "rb") as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or _file_identity(before) != _file_identity(scanned):
            raise SourceDriftError("A source file changed while the repository was read")
        if before.st_size > limit:
            raise InvestigationBudgetError("Investigation source byte budget exceeded")
        if hash_only:
            hasher = hashlib.sha256()
            size = 0
            while chunk := handle.read(min(65536, limit - size + 1)):
                _check_time(deadline)
                size += len(chunk)
                if size > limit:
                    raise InvestigationBudgetError("Investigation source byte budget exceeded")
                hasher.update(chunk)
            raw, sha256 = None, hasher.hexdigest()
        else:
            raw = handle.read(limit + 1)
            size = len(raw)
            if size > limit:
                raise InvestigationBudgetError("Investigation source byte budget exceeded")
            sha256 = digest(raw)
        if size != before.st_size or _file_identity(os.fstat(handle.fileno())) != _file_identity(before):
            raise SourceDriftError("A source file changed while the repository was read")
    return raw, sha256, size


def _scan(root, limits, deadline, root_identity=None, *, keep_content=True):
    files, inventory = {}, {}
    inspected = total_bytes = source_bytes = 0

    def visit(descriptor, prefix, depth):
        nonlocal inspected, total_bytes, source_bytes
        if depth > limits.depth:
            raise InvestigationBudgetError("Investigation directory depth budget exceeded")
        directory_before = _file_identity(os.fstat(descriptor))
        with os.scandir(descriptor) as iterator:
            for entry in iterator:
                inspected += 1
                _check_time(deadline)
                if inspected > limits.entries:
                    raise InvestigationBudgetError("Investigation directory entry budget exceeded")
                name = entry.name
                if _protected_name(name):
                    continue
                relative = f"{prefix}/{name}" if prefix else name
                try:
                    _normalized_path(relative)
                except InvestigationError:
                    continue
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    if name == ".python-version":
                        raise InvestigationError("Interpreter version metadata must be a regular file")
                    child = os.open(name, _DIRECTORY_FLAGS, dir_fd=descriptor)
                    try:
                        opened = os.fstat(child)
                        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                            raise SourceDriftError("A source directory changed while the repository was read")
                        visit(child, relative, depth + 1)
                    finally:
                        os.close(child)
                    continue
                if not _is_manifest(name) and PurePosixPath(name).suffix not in _TEXT_SUFFIXES:
                    continue
                if stat.S_ISLNK(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
                    error = SourceDriftError if root_identity is not None else InvestigationError
                    raise error("A recognized source or manifest is a symbolic or hard link")
                if not stat.S_ISREG(info.st_mode):
                    continue
                if len(inventory) >= limits.files:
                    raise InvestigationBudgetError("Investigation source file budget exceeded")
                path = PurePosixPath(relative)
                kind = _file_kind(path)
                reason = _metadata_only_reason(path, kind) if info.st_size > limits.file_bytes else None
                available = limits.total_bytes - total_bytes
                allowed_bytes = available if reason else min(limits.file_bytes, available)
                raw, sha256, size = _read_file(
                    descriptor,
                    name,
                    info,
                    allowed_bytes,
                    hash_only=bool(reason) or not keep_content,
                    deadline=deadline,
                )
                total_bytes += size
                inventory[relative] = (kind, size, sha256, reason)
                if raw is not None:
                    source_bytes += size
                    files[relative] = raw
        if _file_identity(os.fstat(descriptor)) != directory_before:
            raise SourceDriftError("A source directory changed while the repository was read")

    try:
        root_descriptor = os.open(root, _DIRECTORY_FLAGS)
        try:
            info = os.fstat(root_descriptor)
            identity = (info.st_dev, info.st_ino)
            if root_identity is not None and identity != root_identity:
                raise SourceDriftError("Repository root no longer matches the investigation snapshot")
            visit(root_descriptor, "", 0)
            named_root = os.stat(root, follow_symlinks=False)
            if (named_root.st_dev, named_root.st_ino) != identity:
                raise SourceDriftError("Repository root changed while its source was read")
        finally:
            os.close(root_descriptor)
    except OSError:
        if root_identity is not None:
            raise SourceDriftError(
                "Repository no longer permits the original descriptor-anchored scan"
            ) from None
        raise InvestigationError("Cannot safely open or read the repository root") from None

    _check_time(deadline)
    fingerprint = digest(_canonical(sorted(inventory.items())))
    return identity, files, inventory, fingerprint, source_bytes


def _text(raw):
    try:
        content = raw.decode("utf-8")
    except UnicodeError:
        return None
    return None if "\0" in content else content


def _python_declaration(declaration, scope, path):
    if not isinstance(declaration, str):
        return None
    try:
        requirement = Requirement(declaration)
    except InvalidRequirement:
        return None
    return {
        "name": str(canonicalize_name(requirement.name)),
        "constraint": str(requirement.specifier),
        "extras": sorted(requirement.extras),
        "marker": str(requirement.marker) if requirement.marker else None,
        "directReference": requirement.url is not None,
        "scope": scope,
        "manifest": path,
    }


def _project_summary(projects, project_id, language, root):
    return projects.setdefault(
        project_id,
        {
            "id": project_id,
            "language": language,
            "root": root,
            "manifests": [],
            "buildSystems": [],
            "runtimeRequirements": {},
        },
    )


def _assess_manifests(files, deadline):
    projects, declarations, diagnostics = {}, [], []
    for path, raw in sorted(files.items()):
        name = PurePosixPath(path).name
        if (
            name not in assessment.MANIFESTS
            and name not in {"setup.py", ".python-version"}
            and not _requirements_file(name)
        ):
            continue
        _check_time(deadline)
        content = _text(raw)
        if content is None:
            diagnostics.append({"path": path, "kind": "invalid-manifest-encoding"})
            continue
        if name == ".python-version":
            parent = PurePosixPath(path).parent.as_posix()
            project = _project_summary(projects, f"python:{parent}", "python", parent)
            project["manifests"].append(path)
            project["runtimeRequirements"]["pythonVersionFile"] = {"path": path, "value": content.strip()}
            continue
        if name == "setup.py":
            parent = PurePosixPath(path).parent.as_posix()
            project = _project_summary(projects, f"python:{parent}", "python", parent)
            project["manifests"].append(path)
            project["buildSystems"] = sorted(set(project["buildSystems"] + ["python-setup-script"]))
            visitor = python_retry._SetupRequirements(path)
            try:
                MetadataWrapper(cst.parse_module(content)).visit(visitor)
            except (cst.ParserSyntaxError, ValueError, RecursionError):
                pass
            else:
                if visitor.requirements is not None:
                    for element in visitor.requirements.elements:
                        parsed = _python_declaration(element.value.evaluated_value, "runtime", path)
                        if parsed is None:
                            diagnostics.append({"path": path, "kind": "invalid-dependency-declaration"})
                        else:
                            declarations.append(parsed)
                    continue
            diagnostics.append({"path": path, "kind": "unresolved-setup-dependency-declarations"})
            continue
        if _requirements_file(name):
            unparsed = False
            for line in content.splitlines():
                _check_time(deadline)
                line = re.split(r"\s+#", line, maxsplit=1)[0].strip()
                if not line or line.startswith("#"):
                    continue
                normalized = _python_declaration(line, "requirements", path)
                if normalized is None:
                    unparsed = True
                else:
                    declarations.append(normalized)
            if unparsed:
                diagnostics.append({"path": path, "kind": "unsupported-requirement-directive"})
            continue
        for adapter in assessment.ADAPTERS:
            try:
                discovered = adapter.discover({path: content})
                for project in discovered:
                    grouped = _project_summary(projects, project.id, project.language, project.root)
                    grouped["manifests"] += project.manifests
                    grouped["buildSystems"] = sorted(set(grouped["buildSystems"] + project.build_systems))
                    for key, value in project.runtime_requirements.items():
                        if not isinstance(key, str) or not isinstance(value, str):
                            diagnostics.append({"path": path, "kind": "invalid-runtime-declaration"})
                        elif (
                            key in grouped["runtimeRequirements"]
                            and grouped["runtimeRequirements"][key] != value
                        ):
                            diagnostics.append({"path": path, "kind": "conflicting-runtime-declarations"})
                        else:
                            grouped["runtimeRequirements"][key] = value
                    for declaration in project.declared_dependencies:
                        if "declaration" not in declaration:
                            constraint = declaration["constraint"]
                            normalized = (
                                declaration if constraint is None or isinstance(constraint, str) else None
                            )
                        else:
                            normalized = _python_declaration(
                                declaration["declaration"], declaration["scope"], path
                            )
                        if normalized is None:
                            diagnostics.append({"path": path, "kind": "invalid-dependency-declaration"})
                        else:
                            declarations.append(normalized)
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
    _check_time(deadline)
    return {
        "projects": sorted(projects.values(), key=lambda project: project["id"]),
        "declaredDependencies": declarations,
        "diagnostics": diagnostics,
    }


def is_test_path(path: str) -> bool:
    relative = PurePosixPath(path)
    return relative.suffix in _TEXT_SUFFIXES - {".md", ".rst", ".txt", ".json", ".yaml", ".yml", ".xml"} and (
        bool(set(relative.parts[:-1]) & _TEST_PARTS)
        or relative.name.startswith("test_")
        or relative.name.endswith(("_test.go", "_test.py", "Test.java"))
        or any(marker in relative.name for marker in (".test.", ".spec."))
    )


def _inventory_summary(records, files):
    coverage = {
        "semanticSource": "complete",
        "dependencyAuthorities": "complete",
        "byEcosystem": {name: "complete" for name in ("python", "java", "javascript-typescript")},
        "restrictedFiles": 0,
    }
    entries = []
    for path, (kind, size, sha256, reason) in sorted(
        records.items(), key=lambda item: (_INVENTORY_KINDS[item[1][0]], item[0])
    ):
        ecosystem = _coverage_ecosystem(PurePosixPath(path), kind)
        if reason is None and _text(files[path]) is None:
            reason = "non-utf8-text"
        entry = {
            "path": path,
            "kind": kind,
            "sizeBytes": size,
            "sha256": sha256,
            "coverage": "metadata-only" if reason else "available",
        }
        if ecosystem:
            entry["ecosystem"] = ecosystem
        if reason:
            coverage["restrictedFiles"] += 1
            entry["reason"] = reason
            if kind == "semantic-source":
                coverage["semanticSource"] = "partial"
            elif kind in {"manifest", "lockfile"}:
                coverage["dependencyAuthorities"] = "partial"
            if ecosystem:
                coverage["byEcosystem"][ecosystem] = "partial"
        entries.append(entry)
    return entries, coverage


class RepositorySession:
    """Expose only the named evidence tools over one bounded source snapshot."""

    def __init__(self, root: Path | str, limits: InvestigationLimits | None = None):
        self._limits = limits if limits is not None else InvestigationLimits()
        if type(self._limits) is not InvestigationLimits:
            raise InvestigationError("Expected InvestigationLimits")
        self._root = Path(os.path.abspath(root))
        deadline = time.monotonic() + self._limits.seconds
        identity, files, inventory, fingerprint, size = _scan(self._root, self._limits, deadline)
        self._root_identity = identity
        self._files = MappingProxyType(files)
        self._source_snapshot = fingerprint
        self._source_size = size
        entries, self._coverage = _inventory_summary(inventory, files)
        self._inventory = {entry["path"]: entry for entry in entries}
        self._inventory_counts = dict(Counter(entry["kind"] for entry in entries))
        self._assessment = _assess_manifests(files, deadline)
        self._spent_calls = 0
        self._spent_output = 0
        self._lock = Lock()

    @property
    def source_snapshot(self) -> str:
        return self._source_snapshot

    def _verify_snapshot(self, deadline):
        _, _, _, current, _ = _scan(
            self._root, self._limits, deadline, self._root_identity, keep_content=False
        )
        if current != self._source_snapshot:
            raise SourceDriftError("Repository source no longer matches the investigation snapshot")

    def verify_snapshot(self) -> None:
        """Check source drift without constructing a second copy of file contents."""
        with self._lock:
            self._verify_snapshot(time.monotonic() + self._limits.seconds)

    def require_complete_coverage(self, ecosystem: str) -> None:
        """Gate host-side planning on complete source and authority coverage in this ecosystem."""
        if self._coverage["byEcosystem"].get(ecosystem) != "complete":
            raise InvestigationError(
                "Source or dependency authority coverage is incomplete for this ecosystem"
            )

    def snapshot_files(self) -> dict[str, str]:
        """Return a copy of frozen UTF-8 files to trusted host code after verifying source identity."""
        with self._lock:
            deadline = time.monotonic() + self._limits.seconds
            self._verify_snapshot(deadline)
            return {
                path: text for path, raw in sorted(self._files.items()) if (text := _text(raw)) is not None
            }

    def execute(self, name: str, arguments: dict | None = None) -> EvidenceReceipt:
        """Count attempted calls, recheck source identity and return untrusted JSON evidence."""
        with self._lock:
            if self._spent_calls >= self._limits.calls:
                raise InvestigationBudgetError("Investigation tool call budget exceeded")
            self._spent_calls += 1
            if type(name) is not str or name not in TOOLS:
                raise InvestigationError("Unknown investigation tool")
            args = {} if arguments is None else arguments
            if type(args) is not dict or len(args) > 3 or any(type(key) is not str for key in args):
                raise InvestigationError("Expected typed object arguments for the investigation tool")
            args = dict(args)
            deadline = time.monotonic() + self._limits.seconds
            self._verify_snapshot(deadline)
            data = self._dispatch(name, args, deadline)
            receipt = {"tool": name, "sourceSnapshot": self._source_snapshot, "data": data, "untrusted": True}
            receipt["evidenceId"] = digest(_canonical(receipt))
            encoded = _canonical(receipt)
            _check_time(deadline)
            if len(encoded) > self._limits.output_bytes - self._spent_output:
                raise InvestigationBudgetError("Investigation output byte budget exceeded")
            self._spent_output += len(encoded)
            return json.loads(encoded)

    def _dispatch(self, name, args, deadline):
        if name in {"read_source", "read_manifest"}:
            if "path" not in args or set(args) - {"path", "startLine", "endLine"}:
                raise InvestigationError("Unexpected source or manifest arguments")
            return self._read(args, manifest=name == "read_manifest")
        if name == "find_dependency_usages":
            if "dependency" not in args or set(args) - {"dependency", "symbol"}:
                raise InvestigationError("Unexpected dependency usage arguments")
            return self._find_usages(args, deadline)
        if args and (name == "discover_tests" or set(args) - {"offset", "limit"}):
            raise InvestigationError("This investigation tool does not take arguments")
        paths = sorted(self._inventory)
        if name == "inspect_repository":
            languages = Counter(
                language for path in paths if (language := _LANGUAGES.get(PurePosixPath(path).suffix))
            )
            return {
                **self._assessment_summary(),
                "languages": dict(languages),
                "fileCount": len(paths),
                "sourceBytes": self._source_size,
                "inventory": self._inventory_page(args),
                "validation": {"build": "not-run", "tests": "not-run"},
                "status": "partial"
                if self._assessment["diagnostics"] or self._coverage["restrictedFiles"]
                else "complete",
            }
        if name == "discover_tests":
            return {
                "paths": [path for path in paths if is_test_path(path)],
                "configurationPaths": [path for path in paths if PurePosixPath(path).name in _TEST_CONFIGS],
                "discovery": "file-name-and-location",
                "executed": False,
            }
        manifest_paths = {
            "manifests": [path for path in paths if _is_manifest(PurePosixPath(path).name)],
            "lockfiles": [path for path in paths if PurePosixPath(path).name in _LOCKFILES],
        }
        return {
            **self._assessment_summary(manifest_paths),
            "inventory": self._inventory_page(args),
            "executed": False,
        }

    def _assessment_summary(self, manifest_paths=None):
        values = {**self._assessment, **(manifest_paths or {})}
        result = {key: _bounded_prefix(rows, _ASSESSMENT_LIST_BUDGETS[key]) for key, rows in values.items()}
        result["summaryTotals"] = {key: len(rows) for key, rows in values.items()}
        return result

    def _inventory_page(self, args):
        offset = args.get("offset", 0)
        limit = args.get("limit", 12)
        total = len(self._inventory)
        if (
            type(offset) is not int
            or not 0 <= offset <= total
            or type(limit) is not int
            or not 1 <= limit <= 40
        ):
            raise InvestigationError("Expected a valid inventory offset and a limit from 1 through 40")
        entries = _bounded_prefix(
            list(self._inventory.values())[offset : offset + limit], _INVENTORY_PAGE_MAX_BYTES
        )
        if offset < total and not entries:
            raise InvestigationBudgetError("Investigation inventory record exceeds the page byte budget")
        end = offset + len(entries)
        return {
            "view": "manifests-first",
            "total": total,
            "offset": offset,
            "nextOffset": end if end < total else None,
            "entries": entries,
            "counts": self._inventory_counts,
            "coverage": self._coverage,
        }

    def _read(self, args, *, manifest):
        path = _normalized_path(args["path"])
        entry = self._inventory.get(path)
        if entry is None or (manifest and entry["kind"] not in {"manifest", "lockfile"}):
            raise EvidenceUnavailableError(
                "Path is not a readable file of the requested kind in the source snapshot"
            )
        if entry["coverage"] == "metadata-only":
            if manifest and set(args) == {"path"}:
                return {**entry, "textAvailable": False}
            raise EvidenceUnavailableError("Only file metadata is available within the investigation budget")
        raw = self._files[path]
        content = _text(raw)
        if content is None:
            raise EvidenceUnavailableError("Requested path has no UTF-8 text in the source snapshot")
        lines = content.splitlines(keepends=True)
        start = args.get("startLine", 1)
        requested_end = args.get("endLine")
        if type(start) is not int or not 1 <= start <= max(1, len(lines)):
            raise EvidenceUnavailableError("startLine is outside the source text")
        if "endLine" in args and (type(requested_end) is not int or requested_end < start):
            raise EvidenceUnavailableError("endLine is outside the source text or before startLine")
        if requested_end is not None and requested_end - start + 1 > self._limits.lines:
            raise EvidenceUnavailableError(
                "Requested range exceeds the per-read line budget; choose a narrower range"
            )
        end = min(len(lines), start + self._limits.lines - 1 if requested_end is None else requested_end)
        result = {
            "path": path,
            "sha256": digest(raw),
            "startLine": start,
            "endLine": end,
            "totalLines": len(lines),
            "text": "".join(lines[start - 1 : end]),
            "truncated": start > 1 or end < len(lines),
        }
        if requested_end is not None and requested_end > end:
            result["requestedEndLine"] = requested_end
        if manifest:
            result["declaredDependencies"] = [
                declaration
                for declaration in self._assessment["declaredDependencies"]
                if declaration["manifest"] == path
            ]
            result["coverage"] = "available"
        return result

    def _find_usages(self, args, deadline):
        dependency = args["dependency"]
        symbol = args.get("symbol", "Retry")
        if any(type(value) is not str or not value or len(value) > 120 for value in (dependency, symbol)):
            raise InvestigationError("Expected bounded string dependency and symbol names")
        dependency_name = canonicalize_name(dependency)
        result = {"dependency": dependency, "symbol": symbol}
        if dependency_name != "urllib3" or symbol != "Retry":
            return {
                **result,
                "status": "unsupported",
                "uncertainty": [{"reason": "semantic-analysis-unsupported"}],
                "supported": [{"dependency": "urllib3", "symbol": "Retry"}],
            }

        occurrences, uncertainty = [], []
        analyzed = legacy = modern = output_size = 0

        def collect(destination, item):
            nonlocal output_size
            output_size += len(_canonical(item)) + 1
            if output_size > self._limits.output_bytes - self._spent_output:
                raise InvestigationBudgetError("Investigation output byte budget exceeded")
            destination.append(item)

        for path, raw in sorted(self._files.items()):
            suffix = PurePosixPath(path).suffix
            if _LANGUAGES.get(suffix) != "python":
                continue
            _check_time(deadline)
            if suffix != ".py":
                collect(uncertainty, {"path": path, "reason": "unsupported-python-source-kind"})
                continue
            source = _text(raw)
            if source is None:
                collect(uncertainty, {"path": path, "reason": "non-utf8-source"})
                continue
            try:
                analysis = python_retry.analyze({path: source}, [path])
            except (ValueError, RecursionError) as exc:
                collect(
                    uncertainty,
                    {
                        "path": path,
                        "reason": "unresolved-or-unsupported-python-source",
                        "diagnostic": str(exc)[:240],
                    },
                )
                continue
            analyzed += 1
            if matches := analysis["occurrences"]:
                # Use the same line boundaries as read_source, measured in UTF-8 bytes.
                line_ends = list(
                    accumulate(len(line.encode("utf-8")) for line in source.splitlines(keepends=True))
                )
                for occurrence in matches:
                    collect(
                        occurrences,
                        {
                            **occurrence,
                            "startLine": bisect_right(line_ends, occurrence["start"]) + 1,
                            "endLine": bisect_right(line_ends, occurrence["end"] - 1) + 1,
                        },
                    )
            legacy += analysis["legacyCount"]
            modern += analysis["modernCount"]
        if self._coverage["byEcosystem"].get("python") != "complete":
            collect(uncertainty, {"reason": "incomplete-python-intake-coverage"})
        return {
            **result,
            "status": "partial" if uncertainty else "supported",
            "analyzer": "LibCST",
            "analysisContract": RETRY_ANALYSIS_CONTRACT,
            "scope": "resolved Retry method-selection keywords and default-method attributes",
            "byteOffsetUnit": "utf8-bytes",
            "lineRangeUnit": "one-based-inclusive",
            "analyzedFiles": analyzed,
            "paths": sorted({item["path"] for item in occurrences}),
            "occurrences": occurrences,
            "legacyCount": legacy if not uncertainty else None,
            "modernCount": modern if not uncertainty else None,
            "observedCounts": {"legacy": legacy, "modern": modern},
            "proposalEligibility": (
                "blocked-incomplete-semantic-analysis" if uncertainty else "eligible-for-host-validation"
            ),
            "proposalPrerequisite": (
                "Source proposals require a supported semantic analysis receipt. Source reads can "
                "explain unsupported usage but do not override analyzer limitations."
            ),
            "absenceEstablished": not uncertainty and not occurrences,
            "countInterpretation": (
                "Complete within the declared semantic scope"
                if not uncertainty
                else "Incomplete analysis: observed counts are lower bounds, not absence evidence. "
                "Inspect unresolved paths with read_source before drawing conclusions."
            ),
            "uncertainty": uncertainty,
        }
