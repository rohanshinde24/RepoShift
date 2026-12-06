"""Offline adapter controls. No inference or migration-success claims."""

import json
import threading
import uuid

import httpx
import psycopg
import pytest

from reposhift.core import apply_patch, snapshot, tree
from reposhift.provider import ProviderFailure, propose
from reposhift.scoped_edits import MODE, ExpressionScope, ScopedProposal, canonical_hash, policy_hash

PATH = "src/api/functions/walk-directory.ts"
SOURCE = (
    "import * as fs from 'fs';\n"
    "const walkAsync = (path: string) => { fs.readdir(path, () => {}); };\n"
    "const sync = () => fs.readdirSync('.');\n"
)
REPLACEMENT = "(path: string) => { fs.promises.readdir(path).then(() => {}, () => {}); }"


def inputs():
    return (
        {
            "input": {"provider": "ollama"},
            "checkpoint": {
                "modelConfig": {
                    "model": "offline-test",
                    "editMode": MODE,
                    "editScopePolicyHash": policy_hash("fdir-fs-promises"),
                }
            },
        },
        {"payload": {"recipe": "fdir-fs-promises", "files": {PATH: SOURCE}, "allowed": [PATH]}},
    )


def proposal():
    scope = ExpressionScope("fdir-fs-promises", {PATH: SOURCE}, [PATH])
    return scope, {
        "base_hash": scope.base_hash,
        "scope_hash": scope.scope_hash,
        "edits": [
            {
                "path": PATH,
                "symbol": "walkAsync",
                "expected_hash": scope.scope["targets"][0]["expressionHash"],
                "content": REPLACEMENT,
            }
        ],
    }


def test_python_bridge_preserves_unicode_crlf_and_outside_bytes(tmp_path):
    source = "// 🧭\r\n" + SOURCE.replace("\n", "\r\n")
    scope = ExpressionScope("fdir-fs-promises", {PATH: source}, [PATH])
    target = scope.scope["targets"][0]
    body = {
        "base_hash": scope.base_hash,
        "scope_hash": scope.scope_hash,
        "edits": [
            {
                "path": PATH,
                "symbol": target["symbol"],
                "expected_hash": target["expressionHash"],
                "content": REPLACEMENT,
            }
        ],
    }
    result = scope.materialize(body)
    assert (
        result.patch["edits"][0]["content"].encode()
        == source.replace(target["expression"], REPLACEMENT).encode()
    )
    module = tmp_path / PATH
    module.parent.mkdir(parents=True)
    module.write_bytes(source.encode())
    assert tree(tmp_path) == {PATH: source}
    apply_patch(tmp_path, result.patch, [PATH])
    assert module.read_bytes() == source.replace(target["expression"], REPLACEMENT).encode()


class Accounting:
    def __init__(self):
        self.reservations = []
        self.usage = []

    def reserve_model(self, *_args):
        self.reservations.append(True)
        return "offline"

    def complete_model(self, reservation, usage):
        assert reservation == "offline"
        self.usage.append(usage)


@pytest.mark.parametrize("invalid", [None, "stale", "module", "extra", "signature"])
def test_local_scoped_protocol_and_rejected_usage(monkeypatch, invalid):
    run, task = inputs()
    accounting = Accounting()
    # The persisted selection wins over environment changes on resumed tasks.
    monkeypatch.setenv("REPOSHIFT_MODEL_EDIT_MODE", "full-file-v1")

    def response(_url, **kwargs):
        request = kwargs["json"]
        prompt = json.loads(request["messages"][1]["content"])
        target = prompt["editScope"]["targets"][0]
        assert prompt["files"][PATH] == SOURCE
        assert target["symbol"] == "walkAsync"
        assert "complete replacement contents" not in " ".join(prompt["migrationConstraints"])
        assert request["format"]["additionalProperties"] is False
        assert request["format"]["required"] == ["base_hash", "scope_hash", "edits"]
        body = {
            "base_hash": prompt["base_hash"],
            "scope_hash": prompt["editScope"]["scope_hash"],
            "edits": [
                {
                    "path": PATH,
                    "symbol": target["symbol"],
                    "expected_hash": target["expressionHash"],
                    "content": REPLACEMENT,
                }
            ],
        }
        if invalid == "stale":
            body["scope_hash"] = "stale"
        elif invalid == "module":
            body["edits"][0]["content"] = SOURCE
        elif invalid == "extra":
            body["edits"][0]["start"] = 0
        elif invalid == "signature":
            body["edits"][0]["content"] = REPLACEMENT.replace("path: string", "other: string")
        return httpx.Response(
            200, json={"prompt_eval_count": 10, "eval_count": 5, "message": {"content": json.dumps(body)}}
        )

    monkeypatch.setattr(httpx, "post", response)
    if invalid:
        with pytest.raises(ProviderFailure) as caught:
            propose(accounting, run, task)
        assert caught.value.diagnostic["category"] == "patch_validation"
        assert caught.value.diagnostic["usageRecorded"] is True
    else:
        result = propose(accounting, run, task)
        assert isinstance(result, ScopedProposal)
        assert set(result.patch) == {"base_hash", "edits"}
        assert result.patch["base_hash"] == snapshot({PATH: SOURCE})
        assert result.patch["edits"][0]["content"] == SOURCE.replace(
            "(path: string) => { fs.readdir(path, () => {}); }", REPLACEMENT
        )
        assert result.provenance["proposalOrigin"] == "model"
        assert result.provenance["semanticTransformationByHost"] is False
        assert result.provenance["materializedPatchHash"] == canonical_hash(result.patch)
    assert len(accounting.reservations) == len(accounting.usage) == 1


@pytest.mark.parametrize("invalid", ["mode", "policy", "recipe", "provider", "ownership"])
def test_invalid_scope_fails_before_reservation_or_network(monkeypatch, invalid):
    run, task = inputs()
    if invalid == "mode":
        run["checkpoint"]["modelConfig"]["editMode"] = "unknown"
    elif invalid == "policy":
        run["checkpoint"]["modelConfig"]["editScopePolicyHash"] = "changed"
    elif invalid == "recipe":
        task["payload"]["recipe"] = "sdk-options"
    elif invalid == "provider":
        run["input"]["provider"] = "deterministic"
    else:
        task["payload"]["allowed"] = ["src/types.ts"]
    accounting = Accounting()

    def unexpected(*_args, **_kwargs):
        pytest.fail("Invalid scope reached the network")

    monkeypatch.setattr(httpx, "post", unexpected)
    with pytest.raises(ValueError):
        propose(accounting, run, task)
    assert accounting.reservations == accounting.usage == []


def queued(store):
    submitted = store.submit({"recipe": "sdk-options", "provider": "reference"}, str(uuid.uuid4()))
    run = store.claim("scope-coordinator", submitted["id"])
    store.save(run, "EXECUTE")
    store.enqueue(
        run, "scoped-task", {"recipe": "fdir-fs-promises", "files": {PATH: SOURCE}, "allowed": [PATH]}
    )
    return run


def test_scoped_result_and_receipt_share_task_fence_and_transaction(isolated_store):
    store = isolated_store
    run = queued(store)
    first = store.claim_task(run["id"], "expired")
    store.one(
        "UPDATE tasks SET lease_until=now()-interval '1 second' WHERE run_id=%s RETURNING id", (run["id"],)
    )
    second = store.claim_task(run["id"], "replacement")
    scope, body = proposal()
    result = scope.materialize(body)
    with pytest.raises(RuntimeError, match="Task lease lost"):
        store.finish_task(first, result.patch, provenance=result.provenance)
    assert store.artifacts(run["id"]) == []
    bad = {**result.provenance, "materializedPatchHash": "wrong"}
    with pytest.raises(ValueError, match="does not match"):
        store.finish_task(second, result.patch, provenance=bad)
    assert store.task(run["id"], "scoped-task")["state"] == "RUNNING"
    assert store.artifacts(run["id"]) == []
    store.finish_task(second, result.patch, provenance=result.provenance)
    assert store.task(run["id"], "scoped-task")["result"] == result.patch
    receipt = store.artifacts(run["id"])[0]
    assert receipt["value"] == result.provenance
    assert receipt["name"].endswith(f"-run-{second['run_fence']}-task-{second['fence']}")


def test_worker_unwraps_scoped_proposal_into_canonical_result(monkeypatch, isolated_store):
    from reposhift.workflow import task_worker

    store = isolated_store
    run = queued(store)
    scope, body = proposal()
    result = scope.materialize(body)
    stop = threading.Event()
    original_finish = store.finish_task

    def finish(*args, **kwargs):
        original_finish(*args, **kwargs)
        stop.set()

    monkeypatch.setattr("reposhift.workflow.Store", lambda: store)
    monkeypatch.setattr("reposhift.workflow.assert_compatible", lambda _: None)
    monkeypatch.setattr("reposhift.workflow.propose", lambda *_: result)
    monkeypatch.setattr(store, "finish_task", finish)
    task_worker(run["id"], stop)
    assert store.task(run["id"], "scoped-task")["result"] == result.patch
    assert store.artifacts(run["id"])[0]["value"] == result.provenance


def test_receipt_insert_failure_rolls_back_task_result(isolated_store):
    store = isolated_store
    run = queued(store)
    task = store.claim_task(run["id"], "worker")
    scope, body = proposal()
    result = scope.materialize(body)
    name = f"expression-scope-{task['id']}-run-{task['run_fence']}-task-{task['fence']}"
    store.artifact(run, name, {"preserve": "existing receipt"})
    with pytest.raises(psycopg.errors.UniqueViolation):
        store.finish_task(task, result.patch, provenance=result.provenance)
    assert store.task(run["id"], "scoped-task")["state"] == "RUNNING"
    assert store.task(run["id"], "scoped-task")["result"] is None
    assert store.artifacts(run["id"])[0]["value"] == {"preserve": "existing receipt"}


@pytest.mark.parametrize("resume", [False, True])
def test_coordinator_freezes_scope_mode_before_inference(monkeypatch, isolated_store, resume):
    from test_azure_budget import experiment_for

    from reposhift.workflow import execute

    store = isolated_store
    submitted = store.submit({"recipe": "fdir-fs-promises", "provider": "ollama"}, str(uuid.uuid4()))
    run = store.claim("mode-control", submitted["id"])
    experiment = experiment_for(store)
    store.bind_inference_experiment(experiment["id"], run["id"])
    monkeypatch.setenv("REPOSHIFT_INFERENCE_EXPERIMENT_ID", str(experiment["id"]))
    if resume:
        run["checkpoint"]["modelConfig"] = {
            "editMode": MODE,
            "editScopePolicyHash": policy_hash("fdir-fs-promises"),
            "model": "frozen",
            "inferenceExperimentId": str(experiment["id"]),
        }
        store.save(run, run["state"])
    monkeypatch.setenv("REPOSHIFT_MODEL_EDIT_MODE", "unknown" if resume else MODE)

    def stop_at_identity():
        config = run["checkpoint"]["modelConfig"]
        assert config["editMode"] == MODE
        assert config["editScopePolicyHash"] == policy_hash("fdir-fs-promises")
        raise ValueError("Offline stop before model identity or inference")

    monkeypatch.setattr("reposhift.workflow.implementation_identity", stop_at_identity)
    result = execute(store, run)
    assert result["state"] == "FAILED"
    assert result["error"] == "Offline stop before model identity or inference"
    assert not store.all("SELECT * FROM model_calls WHERE run_id=%s", (run["id"],))
