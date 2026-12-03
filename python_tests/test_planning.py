from copy import deepcopy
from dataclasses import FrozenInstanceError

import pytest

from reposhift.core import OPAQUE_PREFIX, digest
from reposhift.planning import validate_plan


def inputs():
    source = {"a.ts": "caller", "b.ts": "callee", "library.ts": "unchanged input"}
    manifest = {"allowedFiles": ["a.ts", "b.ts"], "seedFiles": ["b.ts"]}
    graph = {"edges": [{"from": "a.ts", "to": "b.ts"}, {"from": "b.ts", "to": "library.ts"}]}
    tasks = [
        {"id": "a", "files": ["a.ts"], "dependsOn": ["b"]},
        {"id": "b", "files": ["b.ts"], "dependsOn": []},
    ]
    return tasks, source, manifest, graph


def test_plan_binds_file_operations_and_dependency_witnesses_without_claiming_external_tasks():
    contract = validate_plan(*inputs())
    receipt = contract.as_dict()
    assert receipt["schemaVersion"] == receipt["revision"] == 1
    assert receipt["dependencyEvidence"] == [{"task": "a", "dependsOn": "b", "from": "a.ts", "to": "b.ts"}]
    assert receipt["tasks"][0]["operations"] == [
        {"path": "a.ts", "kind": "replace", "expectedHash": digest("caller")}
    ]
    with pytest.raises(FrozenInstanceError):
        contract.tasks[0].id = "mutated"
    receipt["tasks"][0]["files"].append("outside.ts")
    assert contract.tasks[0].files == ("a.ts",)


def test_plan_identity_is_order_independent_and_binds_read_only_source_and_manifest():
    tasks, source, manifest, graph = inputs()
    original = validate_plan(tasks, source, manifest, graph).identity()
    assert validate_plan(list(reversed(tasks)), source, manifest, graph).identity() == original
    assert validate_plan(tasks, {**source, "library.ts": "changed"}, manifest, graph).identity() != original
    assert validate_plan(tasks, source, {**manifest, "goal": "changed"}, graph).identity() != original


@pytest.mark.parametrize(
    "change,message",
    [
        (lambda tasks: tasks.append(deepcopy(tasks[0])), "duplicate task identity"),
        (lambda tasks: tasks[0].update(id="../escape"), "task identity"),
        (lambda tasks: tasks[0].update(id="repair-1"), "task identity"),
        (lambda tasks: tasks[0].update(id="checkout"), "task identity"),
        (lambda tasks: tasks[1].update(files=["a.ts"]), "ownership"),
        (lambda tasks: tasks[0].update(dependsOn=["missing"]), "Unknown"),
        (lambda tasks: tasks[1].update(dependsOn=["a"]), "cycle"),
        (lambda tasks: tasks[0].update(dependsOn=[]), "omits a source dependency"),
        (lambda tasks: tasks[0].update(operations=[{"kind": "delete"}]), "Unsupported"),
        (lambda tasks: tasks[0].update(creates=["a.ts"]), "creation preconditions"),
        (lambda tasks: tasks[0].update(transformation="untrusted-command"), "trusted manifest"),
    ],
)
def test_invalid_plans_are_rejected_before_execution(change, message):
    tasks, source, manifest, graph = inputs()
    change(tasks)
    with pytest.raises(ValueError, match=message):
        validate_plan(tasks, source, manifest, graph)


def test_declared_dependency_requires_a_real_graph_witness():
    tasks, source, manifest, graph = inputs()
    graph["edges"] = []
    with pytest.raises(ValueError, match="no source evidence"):
        validate_plan(tasks, source, manifest, graph)


@pytest.mark.parametrize("path", ["../a.ts", "/a.ts", "./a.ts", "src//a.ts", "src\\a.ts", ".git/config"])
def test_plan_paths_cannot_escape_or_target_execution_metadata(path):
    tasks, source, manifest, graph = inputs()
    tasks[0]["files"] = [path]
    with pytest.raises(ValueError, match="Invalid plan paths"):
        validate_plan(tasks, source, manifest, graph)


def test_opaque_files_cannot_be_owned_even_when_listed_in_manifest_scope():
    tasks, source, manifest, graph = inputs()
    source["a.ts"] = OPAQUE_PREFIX + "a" * 64
    with pytest.raises(ValueError, match="opaque"):
        validate_plan(tasks, source, manifest, graph)


def test_new_file_operation_is_explicit_and_evidence_must_match_read_only_inputs():
    source = {"setup.py": "reviewed setup"}
    manifest = {
        "allowedFiles": ["pyproject.toml"],
        "allowedNewFiles": ["pyproject.toml"],
        "seedFiles": ["setup.py"],
        "transformer": "reviewed-transform",
    }
    task = {
        "id": "task-0",
        "files": ["pyproject.toml"],
        "dependsOn": [],
        "creates": ["pyproject.toml"],
        "kind": "deterministic",
        "transformation": "reviewed-transform",
        "evidence": [{"path": "setup.py", "sha256": digest(source["setup.py"])}],
    }
    receipt = validate_plan([task], source, manifest, {"edges": []}).as_dict()
    assert receipt["tasks"][0]["operations"] == [
        {"path": "pyproject.toml", "kind": "create", "expectedHash": None}
    ]
    task["evidence"][0]["sha256"] = "wrong"
    with pytest.raises(ValueError, match="evidence does not match"):
        validate_plan([task], source, manifest, {"edges": []})


@pytest.mark.parametrize("count", [0, 11])
def test_task_budget_is_checked_before_traversal(count):
    tasks, source, manifest, graph = inputs()
    with pytest.raises(ValueError, match="one and ten"):
        validate_plan(tasks[:1] * count, source, manifest, graph)


def test_single_task_cannot_exceed_the_patch_edit_limit():
    source = {f"{index}.ts": "source" for index in range(21)}
    manifest = {"allowedFiles": list(source), "seedFiles": ["0.ts"]}
    tasks = [{"id": "one", "files": list(source), "dependsOn": []}]
    with pytest.raises(ValueError, match="task scope"):
        validate_plan(tasks, source, manifest, {"edges": []})
