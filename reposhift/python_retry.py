"""Source-bound migration of urllib3 Retry's method-selection names."""

import json
import re
from codecs import BOM_UTF8
from pathlib import PurePosixPath

import libcst as cst
from libcst.helpers import get_full_name_for_node
from libcst.metadata import (
    ByteSpanPositionProvider,
    ExpressionContext,
    ExpressionContextProvider,
    MetadataWrapper,
    ParentNodeProvider,
    PositionProvider,
    QualifiedNameProvider,
    QualifiedNameSource,
    ScopeProvider,
)
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from .core import OPAQUE_PREFIX, SKIP, digest, snapshot

_OLD_KEYWORD = "method_whitelist"
_NEW_KEYWORD = "allowed_methods"
_OLD_CONSTANT = "DEFAULT_METHOD_WHITELIST"
_NEW_CONSTANT = "DEFAULT_ALLOWED_METHODS"
_RENAMES = {_OLD_KEYWORD: _NEW_KEYWORD, _OLD_CONSTANT: _NEW_CONSTANT}
_RETRY_IMPORTS = frozenset(
    {
        "urllib3.util.Retry",
        "urllib3.util.retry.Retry",
        "requests.packages.urllib3.util.Retry",
        "requests.packages.urllib3.util.retry.Retry",
    }
)
_DYNAMIC_ATTRIBUTES = {"getattr", "setattr", "delattr", "hasattr", "vars"}
_DYNAMIC_BUILTINS = {f"builtins.{name}" for name in _DYNAMIC_ATTRIBUTES}
_MUTATING_METHODS = {"add", "clear", "discard", "pop", "remove", "update"}
DEPENDENCY_FLOOR = "urllib3>=1.26.7,<3"
_FLOOR_SPECIFIER = Requirement(DEPENDENCY_FLOOR).specifier
_DEPENDENCY_FILES = {"requirements.txt", "setup.py"}
_LINE_END = re.compile(r"\r\n|\r|\n")

CAPABILITY = {
    "id": "urllib3-retry-api-v1",
    "schemaVersion": 1,
    "version": 1,
    "intent": "Modernize the urllib3 Retry method-selection API without changing retry behavior",
    "tool": {"name": "LibCST", "version": "1.8.6"},
    "operations": ["retry-keyword", "retry-default-methods", "declare-urllib3-dependency"],
    "renames": dict(_RENAMES),
    "bindings": sorted(_RETRY_IMPORTS),
    "compatibility": {
        "dependency": DEPENDENCY_FLOOR,
        "intentionalChange": "Require urllib3 1.26.7 or later, below 3, for the modern Retry names",
        "metadataFormats": ["flat requirements.txt", "literal setuptools.setup install_requires list"],
    },
    "preconditions": [
        "Pinned repository commit and tree, passing untouched baseline, and explicit editable Python files",
        "An unconditional module-level import or a proven equivalent module-level ImportError fallback",
        "The pinned Requests environment proves requests.packages.urllib3 is the installed urllib3 "
        "when the alias is used (Requests >= 2.17.3)",
    ],
    "postconditions": [
        "Only identified Retry identifier bytes and the owned dependency declaration change",
        "Each owned metadata declaration specifies the same direct urllib3 compatibility range",
        "No files are added or removed",
        "Supported legacy usages are replaced by the same number of resolved modern usages",
        "Protected files, original test assertions, and configured retry behavior are preserved",
    ],
    "verification": [
        "Original build and tests in the frozen environments",
        "Independent runtime Retry policy checks, including incomplete and wrong-method negative controls",
        "Recovery rejects stale or duplicate results; publication binds the manually reviewed exact tree",
    ],
    "risk": "low",
    "manualReview": True,
    "modelCalls": 0,
    "repairRounds": 0,
}


def capability_hash() -> str:
    return digest(json.dumps(CAPABILITY, sort_keys=True, separators=(",", ":")))


def _binding_assignments(visitor, node):
    while isinstance(node, cst.Attribute):
        node = node.value
    scope = visitor.get_metadata(ScopeProvider, node, None)
    return scope[node.value] if scope is not None and isinstance(node, cst.Name) else ()


def _parent(visitor, node):
    return visitor.get_metadata(ParentNodeProvider, node, None)


def _module_statement(visitor, node):
    statement = _parent(visitor, node)
    return isinstance(statement, cst.SimpleStatementLine) and isinstance(
        _parent(visitor, statement), cst.Module
    )


class _RetryUses(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (
        ByteSpanPositionProvider,
        ExpressionContextProvider,
        ParentNodeProvider,
        PositionProvider,
        QualifiedNameProvider,
        ScopeProvider,
    )

    def __init__(self, path: str, bom_size: int):
        self.path = path
        self.bom_size = bom_size
        self.occurrences = []

    def _unsupported(self, node, reason):
        line = self.get_metadata(PositionProvider, node).start.line
        raise ValueError(f"{self.path}:{line}: {reason}")

    def _names(self, node):
        return self.get_metadata(QualifiedNameProvider, node, set())

    def _equivalent_import_fallback(self, node, assignments):
        full_name = get_full_name_for_node(node)
        branches = {}
        for assignment in assignments:
            imported = getattr(assignment, "node", None)
            if not isinstance(imported, (cst.Import, cst.ImportFrom)):
                return False
            statement = _parent(self, imported)
            block = _parent(self, statement) if isinstance(statement, cst.SimpleStatementLine) else None
            if not isinstance(block, cst.IndentedBlock):
                return False
            branch = _parent(self, block)
            names = assignment.get_qualified_names_for(full_name)
            if len(names) != 1:
                return False
            resolved = next(iter(names))
            if resolved.source != QualifiedNameSource.IMPORT or resolved.name not in _RETRY_IMPORTS:
                return False
            if isinstance(branch, cst.Try) and resolved.name.startswith("requests.packages."):
                branches["primary"] = branch
            elif isinstance(branch, cst.ExceptHandler) and resolved.name.startswith("urllib3."):
                branches["fallback"] = branch
            else:
                return False
        primary, fallback = branches.get("primary"), branches.get("fallback")
        if primary is None or fallback is None:
            return False
        exception_names = self._names(fallback.type) if fallback.type is not None else ()
        return (
            isinstance(_parent(self, primary), cst.Module)
            and len(primary.handlers) == 1
            and primary.handlers[0] is fallback
            and primary.orelse is None
            and primary.finalbody is None
            and fallback.name is None
            and len(exception_names) == 1
            and all(
                name.name == "builtins.ImportError" and name.source == QualifiedNameSource.BUILTIN
                for name in exception_names
            )
        )

    def _is_retry(self, node, *, required=False):
        names = self._names(node) if isinstance(node, (cst.Name, cst.Attribute)) else ()
        if not any(name.name in _RETRY_IMPORTS for name in names):
            if required:
                self._unsupported(node, "Unresolved urllib3 Retry reference")
            return False
        if any(
            name.source != QualifiedNameSource.IMPORT or name.name not in _RETRY_IMPORTS for name in names
        ):
            self._unsupported(node, "Ambiguous urllib3 Retry binding")
        assignments = _binding_assignments(self, node)
        if len(assignments) == 2 and self._equivalent_import_fallback(node, assignments):
            return True
        if len(assignments) != 1:
            self._unsupported(node, "Ambiguous or reassigned urllib3 Retry binding")
        imported = getattr(next(iter(assignments)), "node", None)
        if not isinstance(imported, (cst.Import, cst.ImportFrom)):
            self._unsupported(node, "Unsupported urllib3 Retry binding")
        if not _module_statement(self, imported):
            self._unsupported(node, "urllib3 Retry requires an unconditional module-level import")
        return True

    def _record(self, node: cst.Name, kind: str):
        position = self.get_metadata(PositionProvider, node).start
        span = self.get_metadata(ByteSpanPositionProvider, node)
        start = span.start + self.bom_size
        self.occurrences.append(
            {
                "path": self.path,
                "kind": kind,
                "name": node.value,
                "line": position.line,
                "column": position.column,
                "start": start,
                "end": start + span.length,
            }
        )

    def _check_dynamic_access(self, node: cst.Call):
        if not node.args:
            return
        direct = isinstance(node.func, cst.Name) and node.func.value in _DYNAMIC_ATTRIBUTES
        builtin = direct or any(name.name in _DYNAMIC_BUILTINS for name in self._names(node.func))
        named_method = any(
            isinstance(arg.value, cst.SimpleString)
            and arg.value.evaluated_value in {_OLD_CONSTANT, _NEW_CONSTANT, _OLD_KEYWORD}
            for arg in node.args[1:]
        )
        if (builtin and named_method) or ((builtin or named_method) and self._is_retry(node.args[0].value)):
            self._unsupported(node, "Dynamic urllib3 Retry attribute access is unsupported")

    def visit_Call(self, node: cst.Call):
        self._check_dynamic_access(node)
        method_keywords = [
            arg.keyword
            for arg in node.args
            if arg.keyword is not None and arg.keyword.value in {_OLD_KEYWORD, _NEW_KEYWORD}
        ]
        legacy = any(keyword.value == _OLD_KEYWORD for keyword in method_keywords)
        if not self._is_retry(node.func, required=legacy):
            return
        if any(arg.star for arg in node.args):
            self._unsupported(node, "Expanded arguments to urllib3 Retry are unsupported")
        if sum(arg.keyword is None for arg in node.args) > 6:
            self._unsupported(node, "Positional urllib3 Retry method selection is unsupported")
        if len(method_keywords) > 1:
            self._unsupported(node, "Duplicate urllib3 Retry method-selection keywords")
        if method_keywords:
            self._record(method_keywords[0], "retry-keyword")

    def visit_Attribute(self, node: cst.Attribute):
        name = node.attr.value
        if name == _OLD_KEYWORD:
            self._unsupported(node, "Legacy Retry instance attributes are unsupported")
        if name == "__dict__" and self._is_retry(node.value):
            self._unsupported(node, "Dynamic urllib3 Retry attribute access is unsupported")
        if name not in {_OLD_CONSTANT, _NEW_CONSTANT}:
            if (
                name == "Retry"
                and self.get_metadata(ExpressionContextProvider, node, None) != ExpressionContext.LOAD
                and self._is_retry(node)
            ):
                self._unsupported(node, "Writing a urllib3 Retry binding is unsupported")
            return
        if not self._is_retry(node.value, required=name == _OLD_CONSTANT):
            return
        target = node
        parent = self.get_metadata(ParentNodeProvider, target, None)
        while isinstance(parent, (cst.Attribute, cst.Subscript)) and parent.value is target:
            if isinstance(parent, cst.Attribute) and (
                parent.attr.value in _MUTATING_METHODS or parent.attr.value.endswith("_update")
            ):
                self._unsupported(node, "Only reads of the urllib3 Retry default methods are supported")
            target = parent
            parent = self.get_metadata(ParentNodeProvider, target, None)
        if self.get_metadata(ExpressionContextProvider, target, None) != ExpressionContext.LOAD:
            self._unsupported(node, "Only reads of the urllib3 Retry default methods are supported")
        self._record(node.attr, "retry-default-methods")

    def visit_ClassDef(self, node: cst.ClassDef):
        if any(self._is_retry(base.value) for base in node.bases):
            self._unsupported(node, "Custom urllib3 Retry subclasses are unsupported")

    def visit_Assign(self, node: cst.Assign):
        if self._is_retry(node.value):
            self._unsupported(node, "Assigning an alias of the urllib3 Retry class is unsupported")

    def visit_AnnAssign(self, node: cst.AnnAssign):
        if node.value is not None and self._is_retry(node.value):
            self._unsupported(node, "Assigning an alias of the urllib3 Retry class is unsupported")


def _owned_paths(files, paths, dependency=False):
    if isinstance(paths, (str, bytes)):
        raise ValueError("An explicit set of owned Python files is required")
    try:
        owned = tuple(paths)
    except TypeError as exc:
        raise ValueError("An explicit set of owned Python files is required") from exc
    for name in owned:
        path = PurePosixPath(name) if isinstance(name, str) else PurePosixPath()
        supported = path.name in _DEPENDENCY_FILES if dependency else path.suffix == ".py"
        if (
            not isinstance(name, str)
            or "\\" in name
            or "\0" in name
            or path.is_absolute()
            or path.as_posix() != name
            or not supported
            or any(part == ".." or part in SKIP for part in path.parts)
            or name not in files
            or not isinstance(files[name], str)
            or files[name].startswith(OPAQUE_PREFIX)
        ):
            raise ValueError(f"Invalid or unreadable owned Python file: {name}")
    if not owned or len(owned) != len(set(owned)):
        raise ValueError("Owned Python files must be nonempty and unique")
    return sorted(owned)


def _utf8_module(name, text):
    raw = text.encode("utf-8")
    bom_size = len(BOM_UTF8) if raw.startswith(BOM_UTF8) else 0
    content = raw[bom_size:]
    try:
        module = cst.parse_module(content)
    except (cst.ParserSyntaxError, UnicodeError, LookupError) as exc:
        raise ValueError(f"Cannot parse owned Python file: {name}") from exc
    if module.encoding != "utf-8" or module.bytes != content:
        raise ValueError(f"Owned Python file does not round trip as UTF-8: {name}")
    return raw, module, bom_size


def analyze(files: dict[str, str], paths) -> dict:
    """Return source hashes and exact UTF-8 identifier ranges for owned files."""
    owned = _owned_paths(files, paths)
    evidence = []
    occurrences = []
    for name in owned:
        raw, module, bom_size = _utf8_module(name, files[name])
        visitor = _RetryUses(name, bom_size)
        MetadataWrapper(module).visit(visitor)
        end = 0
        for occurrence in sorted(visitor.occurrences, key=lambda item: item["start"]):
            start = occurrence["start"]
            if start < end or raw[start : occurrence["end"]] != occurrence["name"].encode("ascii"):
                raise ValueError(f"Retry identifier span differs from source bytes: {name}")
            end = occurrence["end"]
            occurrences.append(occurrence)
        evidence.append({"path": name, "sha256": digest(raw)})
    legacy = sum(occurrence["name"] in _RENAMES for occurrence in occurrences)
    return {
        "evidence": evidence,
        "occurrences": occurrences,
        "legacyCount": legacy,
        "modernCount": len(occurrences) - legacy,
    }


def transform(files: dict[str, str], paths) -> dict:
    """Replace the verified identifiers, preserving every byte outside their ranges."""
    owned = _owned_paths(files, paths)
    analysis = analyze(files, owned)
    if not analysis["occurrences"]:
        raise ValueError("No supported urllib3 Retry method-selection usage in the owned files")
    changed = {}
    for occurrence in reversed(analysis["occurrences"]):
        replacement = _RENAMES.get(occurrence["name"])
        if replacement is None:
            continue
        name = occurrence["path"]
        raw = changed.get(name, files[name].encode("utf-8"))
        start, end = occurrence["start"], occurrence["end"]
        changed[name] = raw[:start] + replacement.encode("ascii") + raw[end:]
    edits = [{"path": name, "content": changed[name].decode("utf-8")} for name in sorted(changed)]
    if edits:
        result = analyze({**files, **{edit["path"]: edit["content"] for edit in edits}}, owned)
        if result["legacyCount"] or result["modernCount"] != len(analysis["occurrences"]):
            raise ValueError("Retry migration postconditions failed")
    return {"base_hash": snapshot(files), "edits": edits}


def assertions(files: dict[str, str], paths) -> bool:
    """Require actual modern Retry use and no supported or unresolved legacy use."""
    try:
        result = analyze(files, paths)
    except ValueError:
        return False
    return result["modernCount"] > 0 and result["legacyCount"] == 0


def _has_dependency_floor(requirements, path):
    found = False
    for text in requirements:
        try:
            requirement = Requirement(text)
        except InvalidRequirement as exc:
            raise ValueError(f"{path}: Expected flat PEP 508 requirements") from exc
        if canonicalize_name(requirement.name) != "urllib3":
            continue
        if found:
            raise ValueError(f"{path}: Duplicate urllib3 declarations")
        if (
            requirement.extras
            or requirement.marker is not None
            or requirement.url is not None
            or requirement.specifier != _FLOOR_SPECIFIER
        ):
            raise ValueError(f"{path}: Existing urllib3 declaration conflicts with {DEPENDENCY_FLOOR}")
        found = True
    return found


def _requirements_floor(path, source):
    content = source.removeprefix("\ufeff")
    lines = [re.split(r"\s+#", line.lstrip(), maxsplit=1)[0].strip() for line in _LINE_END.split(content)]
    if _has_dependency_floor((line for line in lines if line and not line.startswith("#")), path):
        return source
    endings = _LINE_END.findall(content)
    newline = endings[-1] if endings else "\n"
    if not content or content.endswith(("\r", "\n")):
        return source + DEPENDENCY_FLOOR + newline
    return source + newline + DEPENDENCY_FLOOR


class _SetupRequirements(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (
        ExpressionContextProvider,
        ParentNodeProvider,
        QualifiedNameProvider,
        ScopeProvider,
    )

    def __init__(self, path):
        self.path = path
        self.requirements = None

    def visit_Attribute(self, node):
        if (
            node.attr.value == "setup"
            and self.get_metadata(ExpressionContextProvider, node, None) != ExpressionContext.LOAD
            and any(
                name.name == "setuptools.setup" for name in self.get_metadata(QualifiedNameProvider, node, ())
            )
        ):
            raise ValueError(f"{self.path}: Reassigned setuptools.setup is unsupported")

    def visit_Call(self, node):
        names = self.get_metadata(QualifiedNameProvider, node.func, set())
        arguments = [
            arg.value
            for arg in node.args
            if arg.keyword is not None and arg.keyword.value == "install_requires"
        ]
        if not arguments and not any(name.name == "setuptools.setup" for name in names):
            return
        assignments = _binding_assignments(self, node.func)
        imported = getattr(next(iter(assignments)), "node", None) if len(assignments) == 1 else None
        statement = _parent(self, node)
        if (
            not names
            or any(
                name.source != QualifiedNameSource.IMPORT or name.name != "setuptools.setup" for name in names
            )
            or not isinstance(imported, (cst.Import, cst.ImportFrom))
            or not _module_statement(self, imported)
            or not isinstance(statement, cst.Expr)
            or not _module_statement(self, statement)
            or self.requirements is not None
        ):
            raise ValueError(f"{self.path}: Expected one unambiguous module-level setuptools.setup call")
        if (
            len(arguments) != 1
            or any(arg.keyword is None or arg.star for arg in node.args)
            or not isinstance(arguments[0], cst.List)
            or any(
                not isinstance(element, cst.Element)
                or not isinstance(element.value, cst.SimpleString)
                or not isinstance(element.value.evaluated_value, str)
                for element in arguments[0].elements
            )
        ):
            raise ValueError(f"{self.path}: Expected a literal install_requires list of PEP 508 strings")
        self.requirements = arguments[0]


def _line_start(raw, offset):
    return max(raw.rfind(b"\r", 0, offset), raw.rfind(b"\n", 0, offset)) + 1


def _append_setup_requirement(path, raw, wrapper, requirements, bom_size):
    spans = wrapper.resolve(ByteSpanPositionProvider)

    def end(node):
        span = spans[node]
        return span.start + span.length + bom_size

    closing = end(requirements.rbracket) - 1
    if raw[closing : closing + 1] != b"]":
        raise ValueError(f"{path}: Cannot locate the end of install_requires")
    element = requirements.elements[-1] if requirements.elements else None
    quote = element.value.quote[0] if element else "'"
    requirement = f"{quote}{DEPENDENCY_FLOOR}{quote}".encode("ascii")
    trailing_comma = element is not None and isinstance(element.comma, cst.Comma)
    closing_line = _line_start(raw, closing)
    closing_indent = raw[closing_line:closing]
    if closing_indent.strip():
        if element is None:
            return raw[:closing] + requirement + raw[closing:]
        if trailing_comma:
            offset = end(element.comma)
            return raw[:offset] + b" " + requirement + b"," + raw[offset:]
        offset = end(element.value)
        return raw[:offset] + b", " + requirement + raw[offset:]
    indent = closing_indent + wrapper.module.default_indent.encode("ascii")
    if element is not None:
        start = spans[element.value].start + bom_size
        previous_indent = raw[_line_start(raw, start) : start]
        if not previous_indent.strip():
            indent = previous_indent
    comma = b"," if trailing_comma or element is None else b""
    newline = wrapper.module.default_newline.encode("ascii")
    result = raw[:closing_line] + indent + requirement + comma + newline + raw[closing_line:]
    if element is not None and not trailing_comma:
        offset = end(element.value)
        result = result[:offset] + b"," + result[offset:]
    return result


def _setup_floor(path, source):
    raw, module, bom_size = _utf8_module(path, source)
    wrapper = MetadataWrapper(module)
    visitor = _SetupRequirements(path)
    wrapper.visit(visitor)
    requirements = visitor.requirements
    if requirements is None:
        raise ValueError(f"{path}: No unambiguous setuptools.setup install_requires list")
    if _has_dependency_floor((element.value.evaluated_value for element in requirements.elements), path):
        return source
    return _append_setup_requirement(path, raw, wrapper, requirements, bom_size).decode("utf-8")


def _dependency_content(path, source):
    if PurePosixPath(path).name == "requirements.txt":
        return _requirements_floor(path, source)
    return _setup_floor(path, source)


def dependency_patch(files: dict[str, str], paths) -> dict:
    """Declare the same direct compatibility range in each owned dependency file."""
    edits = []
    for path in _owned_paths(files, paths, dependency=True):
        content = _dependency_content(path, files[path])
        if content != files[path]:
            if _dependency_content(path, content) != content:
                raise ValueError(f"{path}: urllib3 dependency postcondition failed")
            edits.append({"path": path, "content": content})
    return {"base_hash": snapshot(files), "edits": edits}


def dependency_assertions(files: dict[str, str], paths) -> bool:
    """Require one compatible direct urllib3 declaration per owned dependency file."""
    try:
        return all(
            _dependency_content(path, files[path]) == files[path]
            for path in _owned_paths(files, paths, dependency=True)
        )
    except ValueError:
        return False
