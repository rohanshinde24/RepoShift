"""Upgrade a supported urllib3 declaration for the Retry API v2 capability."""

import json
import re
from copy import deepcopy

from libcst.metadata import ByteSpanPositionProvider, MetadataWrapper
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name

from .core import digest, snapshot
from .python_retry import (
    CAPABILITY as RETRY_API,
)
from .python_retry import (
    DEPENDENCY_FLOOR,
    _owned_paths,
    _SetupRequirements,
    _utf8_module,
)
from .python_retry import (
    dependency_patch as declare_dependency,
)

_MATRIX = ("1.26.18", "2.2.3")
_FLOOR = DEPENDENCY_FLOOR.removeprefix("urllib3")
_ROOT_METADATA = {"requirements.txt", "setup.py"}
_LINES = re.compile(r"(\r\n|\r|\n)")
_INLINE_COMMENT = re.compile(r"\s+#")
_SPECIFIER = re.compile(r"(<=|>=|<|>|==|!=)\s*([0-9]+(?:\.[0-9]+)*)(\.\*)?")

CAPABILITY = deepcopy(RETRY_API)
CAPABILITY.update(
    id="urllib3-retry-upgrade-v2",
    version=2,
    intent="Modernize urllib3 Retry method selection and explicitly upgrade its declared compatibility range",
    operations=["retry-keyword", "retry-default-methods", "upgrade-urllib3-dependency"],
)
CAPABILITY["compatibility"].update(
    intentionalChange=(
        "Replace supported existing constraints with urllib3>=1.26.7,<3, preserving explicit exclusions"
    ),
    existingConstraints=["unversioned", "one lower and/or upper stable bound", "one exact stable pin"],
    exclusions="Keep explicit != numeric release or release-family exclusions",
    candidateUrllib3=list(_MATRIX),
    metadataFormats=["root flat requirements.txt", "root literal setuptools.setup install_requires list"],
)
CAPABILITY["postconditions"][1] = (
    "Each owned dependency declaration uses the compatibility range and preserves its explicit exclusions"
)
CAPABILITY["verification"] = [
    *CAPABILITY["verification"],
    "Every preserved exclusion must allow the fixed candidate matrix",
    "Untouched baseline verifies its original declared dependencies before candidate verification",
]


def capability_hash() -> str:
    return digest(json.dumps(CAPABILITY, sort_keys=True, separators=(",", ":")))


def _urllib3_declaration(declarations, path):
    found = None
    for index, text in declarations:
        try:
            requirement = Requirement(text.strip())
        except InvalidRequirement as exc:
            raise ValueError(f"{path}: Expected flat PEP 508 requirements") from exc
        if canonicalize_name(requirement.name) != "urllib3":
            continue
        if found is not None:
            raise ValueError(f"{path}: Duplicate urllib3 declarations")
        found = (index, text, requirement)
    return found


def _upgrade(text, requirement, path):
    if requirement.extras or requirement.marker is not None or requirement.url is not None:
        raise ValueError(f"{path}: urllib3 extras, markers and direct references are unsupported")
    name_end = len(text) - len(text.lstrip()) + len(requirement.name)
    tail = text[name_end:]
    raw_spec = tail.strip()
    if raw_spec.startswith("(") and raw_spec.endswith(")"):
        raw_spec = raw_spec[1:-1].strip()
    bounds, exclusions = {}, []
    for token in raw_spec.removesuffix(",").split(",") if raw_spec else ():
        match = _SPECIFIER.fullmatch(token.strip())
        if match is None:
            raise ValueError(f"{path}: Unsupported urllib3 constraint; require ordinary stable bounds or pin")
        operator, version, wildcard = match.groups()
        if operator == "!=":
            exclusions.append(token.strip())
            continue
        kind = "exact" if operator == "==" else "lower" if operator.startswith(">") else "upper"
        if wildcard or kind in bounds:
            raise ValueError(f"{path}: Unsupported urllib3 constraint; require one pin or one bound per side")
        bounds[kind] = version
    if "exact" in bounds and (
        len(bounds) != 1 or not requirement.specifier.contains(bounds["exact"], prereleases=False)
    ):
        raise ValueError(f"{path}: Unsupported compound or contradictory exact urllib3 pin")
    replacement = ",".join([_FLOOR, *exclusions])
    widened = SpecifierSet(replacement)
    if any(not widened.contains(version, prereleases=False) for version in _MATRIX):
        raise ValueError(f"{path}: Preserved urllib3 exclusion blocks the frozen compatibility matrix")
    if requirement.specifier == widened:
        return text
    gap = tail[: len(tail) - len(tail.lstrip())] if tail.strip() else ""
    trailing = tail[len(tail.rstrip()) :]
    return text[:name_end] + gap + replacement + trailing


def _requirements_content(path, source):
    bom = "\ufeff" if source.startswith("\ufeff") else ""
    parts = _LINES.split(source.removeprefix(bom))
    declarations = []
    for index in range(0, len(parts), 2):
        line = parts[index].lstrip()
        if line and not line.startswith("#"):
            declarations.append((index, _INLINE_COMMENT.split(line, maxsplit=1)[0].rstrip()))
    found = _urllib3_declaration(declarations, path)
    if found is None:
        return None
    index, text, requirement = found
    line = parts[index]
    start = len(line) - len(line.lstrip())
    parts[index] = line[:start] + _upgrade(text, requirement, path) + line[start + len(text) :]
    return bom + "".join(parts)


def _setup_content(path, source):
    raw, module, bom_size = _utf8_module(path, source)
    wrapper = MetadataWrapper(module)
    visitor = _SetupRequirements(path)
    wrapper.visit(visitor)
    if visitor.requirements is None:
        raise ValueError(f"{path}: No unambiguous setuptools.setup install_requires list")
    found = _urllib3_declaration(
        ((item.value, item.value.evaluated_value) for item in visitor.requirements.elements), path
    )
    if found is None:
        return None
    node, text, requirement = found
    replacement = _upgrade(text, requirement, path)
    if replacement == text:
        return source
    if node.raw_value != text or "\n" in text or "\r" in text:
        raise ValueError(f"{path}: Escaped or multiline urllib3 literals are unsupported")
    span = wrapper.resolve(ByteSpanPositionProvider)[node]
    start = span.start + bom_size
    end = start + span.length
    if raw[start:end] != node.value.encode("utf-8"):
        raise ValueError(f"{path}: urllib3 literal span differs from source bytes")
    content_start = len(node.prefix) + len(node.quote)
    updated = node.value[:content_start] + replacement + node.quote
    return (raw[:start] + updated.encode("utf-8") + raw[end:]).decode("utf-8")


def dependency_patch(files: dict[str, str], paths) -> dict:
    """Compose root metadata edits with the same source-bound patch shape as v1."""
    edits = []
    for path in _owned_paths(files, paths, dependency=True):
        if path not in _ROOT_METADATA:
            raise ValueError(f"{path}: The Retry upgrade requires root dependency metadata")
        update = _requirements_content if path == "requirements.txt" else _setup_content
        content = update(path, files[path])
        if content is None:
            edits.extend(declare_dependency(files, [path])["edits"])
        elif content != files[path]:
            if update(path, content) != content:
                raise ValueError(f"{path}: urllib3 upgrade postcondition failed")
            edits.append({"path": path, "content": content})
    return {"base_hash": snapshot(files), "edits": edits}
