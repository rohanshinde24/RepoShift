"""Versioned execution plans derived from trusted adapters, not model authority."""

import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from .core import OPAQUE_PREFIX, SKIP, digest, snapshot


@dataclass(frozen=True)
class FileEvidence:
    path: str
    sha256: str


@dataclass(frozen=True)
class TaskContract:
    id: str
    files: tuple[str, ...]
    dependencies: tuple[str, ...]
    creates: tuple[str, ...]

    def payload(self) -> dict:
        return {
            "id": self.id,
            "files": list(self.files),
            "dependsOn": list(self.dependencies),
            "creates": list(self.creates),
        }


@dataclass(frozen=True)
class DependencyEvidence:
    task: str
    dependency: str
    source: str
    target: str


@dataclass(frozen=True)
class MigrationPlan:
    source_hash: str
    manifest_hash: str
    tasks: tuple[TaskContract, ...]
    inputs: tuple[FileEvidence, ...]
    dependencies: tuple[DependencyEvidence, ...]

    def as_dict(self) -> dict:
        identities = {item.path: item.sha256 for item in self.inputs}
        return {
            "schemaVersion": 1,
            "revision": 1,
            "sourceHash": self.source_hash,
            "manifestHash": self.manifest_hash,
            "tasks": [
                {
                    **task.payload(),
                    "operations": [
                        {
                            "path": name,
                            "kind": "create" if name in task.creates else "replace",
                            "expectedHash": identities.get(name),
                        }
                        for name in task.files
                    ],
                }
                for task in self.tasks
            ],
            "inputEvidence": [{"path": item.path, "sha256": item.sha256} for item in self.inputs],
            "dependencyEvidence": [
                {"task": item.task, "dependsOn": item.dependency, "from": item.source, "to": item.target}
                for item in self.dependencies
            ],
        }

    def identity(self) -> str:
        return digest(json.dumps(self.as_dict(), sort_keys=True, separators=(",", ":")))


def _paths(value) -> tuple[str, ...]:
    if not isinstance(value, list) or any(
        not isinstance(name, str)
        or not name
        or name == "."
        or "\0" in name
        or "\\" in name
        or PurePosixPath(name).is_absolute()
        or PurePosixPath(name).as_posix() != name
        or any(part == ".." or part in SKIP for part in PurePosixPath(name).parts)
        for name in value
    ):
        raise ValueError("Invalid plan paths")
    if len(value) != len(set(value)):
        raise ValueError("Duplicate plan path")
    return tuple(sorted(value))


def validate_plan(
    proposals: list[dict], source: dict[str, str], manifest: dict, graph: dict
) -> MigrationPlan:
    """Check ownership, supported operations and graph-backed ordering before workers."""
    if not isinstance(proposals, list) or not 1 <= len(proposals) <= 10:
        raise ValueError("Plan must contain between one and ten tasks")
    scope = set(_paths(manifest["allowedFiles"]))
    new_scope = set(_paths(manifest.get("allowedNewFiles", [])))
    if not new_scope <= scope:
        raise ValueError("New-file scope exceeds editable scope")
    tasks = {}
    owners = {}
    input_paths = set(_paths(manifest["seedFiles"]))
    for proposal in proposals:
        if not isinstance(proposal, dict):
            raise ValueError("Invalid plan task")
        if set(proposal) - {
            "id",
            "files",
            "dependsOn",
            "creates",
            "evidence",
            "kind",
            "transformation",
            "risk",
            "preconditions",
            "completion",
        }:
            raise ValueError("Unsupported plan task fields or operations")
        if ("transformation" in proposal and proposal["transformation"] != manifest.get("transformer")) or (
            "kind" in proposal
            and (
                proposal["kind"] != "deterministic"
                or not manifest.get("transformer")
                or proposal.get("transformation") != manifest["transformer"]
            )
        ):
            raise ValueError("Task transformation does not match trusted manifest")
        task_id = proposal.get("id")
        if (
            not isinstance(task_id, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", task_id)
            or task_id == "checkout"
            or task_id.startswith("repair-")
            or task_id in tasks
        ):
            raise ValueError("Invalid, reserved or duplicate task identity")
        files = _paths(proposal.get("files"))
        dependencies = proposal.get("dependsOn")
        if (
            not files
            or len(files) > 20
            or not isinstance(dependencies, list)
            or any(not isinstance(item, str) for item in dependencies)
            or len(dependencies) != len(set(dependencies))
        ):
            raise ValueError("Invalid task scope or dependencies")
        creates = tuple(name for name in files if name not in source)
        if not set(files) <= scope or not set(creates) <= new_scope:
            raise ValueError("Task exceeds editable or new-file scope")
        if "creates" in proposal and _paths(proposal["creates"]) != creates:
            raise ValueError("Task creation preconditions disagree with source")
        for name in files:
            if name in owners:
                raise ValueError("Conflicting task file ownership")
            if name in source and source[name].startswith(OPAQUE_PREFIX):
                raise ValueError("Plan cannot edit opaque files")
            owners[name] = task_id
        input_paths.update(set(files) - set(creates))
        evidence = proposal.get("evidence", [])
        if not isinstance(evidence, list) or len(evidence) > 200:
            raise ValueError("Invalid plan evidence")
        for item in evidence:
            if (
                not isinstance(item, dict)
                or set(item) != {"path", "sha256"}
                or not isinstance(item["path"], str)
                or not isinstance(item["sha256"], str)
                or item["path"] not in source
                or item["sha256"] != digest(source[item["path"]])
            ):
                raise ValueError("Plan evidence does not match source")
            input_paths.add(item["path"])
        tasks[task_id] = TaskContract(task_id, files, tuple(sorted(dependencies)), creates)
    if any(name not in source for name in input_paths):
        raise ValueError("Plan input is missing from source")
    if any(source[name].startswith(OPAQUE_PREFIX) for name in input_paths):
        raise ValueError("Plan input evidence requires readable text")
    for task in tasks.values():
        if any(dependency not in tasks or dependency == task.id for dependency in task.dependencies):
            raise ValueError("Unknown or self-dependent plan task")
    remaining = set(tasks)
    completed = set()
    while remaining:
        ready = {name for name in remaining if set(tasks[name].dependencies) <= completed}
        if not ready:
            raise ValueError("Plan dependency cycle")
        remaining -= ready
        completed |= ready
    witnesses = set()
    for edge in graph["edges"]:
        dependent, dependency = owners.get(edge["from"]), owners.get(edge["to"])
        if dependent and dependency and dependent != dependency:
            if dependency not in tasks[dependent].dependencies:
                raise ValueError("Plan omits a source dependency")
            witnesses.add((dependent, dependency, edge["from"], edge["to"]))
    for task in tasks.values():
        for dependency in task.dependencies:
            if not any(item[:2] == (task.id, dependency) for item in witnesses):
                raise ValueError("Plan dependency has no source evidence")
    return MigrationPlan(
        snapshot(source),
        digest(json.dumps(manifest, sort_keys=True, separators=(",", ":"))),
        tuple(tasks[name] for name in sorted(tasks)),
        tuple(FileEvidence(name, digest(source[name])) for name in sorted(input_paths)),
        tuple(DependencyEvidence(*item) for item in sorted(witnesses)),
    )
