"""Repository-independent inputs for the first planned Retry execution boundary.

Only a deliberately narrow, statically discoverable behavior entry point is
supported. No target module, setup script or test is imported on the host.
"""

import ast
import re
from pathlib import PurePosixPath

from libcst.metadata import MetadataWrapper
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from . import python_retry
from .execution_preparation import MATRIX, _SetupMetadata


def declared_requirements(files):
    declarations = []
    if "setup.py" in files:
        _, module, _ = python_retry._utf8_module("setup.py", files["setup.py"])
        metadata = _SetupMetadata("setup.py")
        MetadataWrapper(module).visit(metadata)
        if metadata.requirements is None:
            raise ValueError("Cannot freeze a dynamic install_requires declaration")
        declarations.extend(item.value.evaluated_value for item in metadata.requirements.elements)
    if "requirements.txt" in files:
        declarations.extend(
            re.split(r"\s+#", line, maxsplit=1)[0].strip()
            for line in files["requirements.txt"].splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
    result = []
    for declaration in declarations:
        requirement = Requirement(declaration)
        if requirement.url or requirement.marker or requirement.extras:
            raise ValueError("Execution requires unconditional index requirements without extras")
        result.append(str(requirement))
    return sorted(set(result))


def behavior_factories(files, source_paths):
    """Discover zero-argument Retry factories covering every owned API occurrence.

    The semantic analyzer owns import resolution. AST inspection only establishes
    an executable shape around its already resolved identifier ranges.
    """
    analysis = python_retry.analyze(files, source_paths)
    factories = []
    for path in source_paths:
        syntax = ast.parse(files[path])
        occurrences = [item for item in analysis["occurrences"] if item["path"] == path]
        raw = files[path].encode("utf-8")
        lines = [raw[: item["start"]].count(b"\n") + 1 for item in occurrences]
        covered = set()
        for node in syntax.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            args = node.args
            if (
                node.decorator_list
                or args.posonlyargs
                or args.args
                or args.kwonlyargs
                or args.vararg
                or args.kwarg
                or len(node.body) != 1
                or not isinstance(node.body[0], ast.Return)
                or not isinstance(node.body[0].value, ast.Call)
            ):
                continue
            selected = {index for index, line in enumerate(lines) if node.lineno <= line <= node.end_lineno}
            if not selected:
                continue
            # Each discovered function must enclose a resolved Retry keyword,
            # not merely a default-method constant used in another constructor.
            if not any(
                occurrences[index]["name"] in {"method_whitelist", "allowed_methods"} for index in selected
            ):
                continue
            module_parts = list(PurePosixPath(path).with_suffix("").parts)
            if module_parts[-1] == "__init__":
                module_parts.pop()
            if not module_parts or not all(part.isidentifier() for part in module_parts):
                raise ValueError("Behavior verification requires importable package paths")
            if any(
                "/".join(module_parts[:depth]) + "/__init__.py" not in files
                for depth in range(1, len(module_parts))
            ):
                raise ValueError("Behavior verification does not support namespace packages yet")
            factories.append({"path": path, "module": ".".join(module_parts), "function": node.name})
            covered.update(selected)
        if covered != set(range(len(occurrences))):
            raise ValueError("Every owned Retry usage must belong to a zero-argument return-only factory")
    if not factories:
        raise ValueError("No independently callable Retry policy was discovered")
    return factories


def derive_execution_contract(result, files):
    manifest = result["capabilityContract"]
    sources = manifest["sourcePaths"]
    baseline = declared_requirements(files)
    from .transformations import deterministic_patch

    patch = deterministic_patch(files, manifest)
    candidate = {**files, **{edit["path"]: edit["content"] for edit in patch["edits"]}}
    target = declared_requirements(candidate)
    for label, _, version in MATRIX:
        declarations = baseline if label == "baseline" else target
        if any(
            canonicalize_name(req.name) == "urllib3" and not req.specifier.contains(version)
            for req in map(Requirement, declarations)
        ):
            raise ValueError(f"Original/candidate constraints exclude the {label} library environment")
    tests = sorted(
        name
        for name in files
        if name.endswith(".py")
        and (PurePosixPath(name).name.startswith("test_") or PurePosixPath(name).name.endswith("_test.py"))
    )
    if not tests:
        raise ValueError("No original pytest test files discovered; no verification waiver is permitted")
    factories = behavior_factories(files, sources)
    if behavior_factories(candidate, sources) != factories:
        raise ValueError("Transformation changed the behavior entry-point inventory")
    return {
        "schemaVersion": 1,
        "kind": "retry-factory-pytest-v1",
        "planHash": result["planHash"],
        "sourceSnapshot": result["proposal"]["source_snapshot"],
        "sourcePaths": sources,
        "testFiles": tests,
        "testCommand": ["-m", "pytest", "-q", "--junitxml=/tmp/results.xml"],
        "factories": factories,
        "requirements": {"baseline": baseline, "target": target},
        "environmentPolicy": "reviewed-immutable-offline-image; validate complete installed closure",
        "testDependencyPolicy": "No undeclared dependencies are guessed; baseline must pass unchanged",
        "publicationAuthorized": False,
    }
