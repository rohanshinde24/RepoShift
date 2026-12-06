import shutil
import threading
import time
import uuid
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import psycopg
import pytest

from reposhift.core import ROOT, digest
from reposhift.store import Store
from reposhift.workflow import _task_heartbeat, execute, implementation_identity, patch_changes_files


def test_repair_change_check_rejects_unchanged_file_content():
    files = {"src/reader.ts": "before", "src/caller.ts": "caller"}
    assert not patch_changes_files(files, {"edits": []})
    assert not patch_changes_files(files, {"edits": [{"path": "src/reader.ts", "content": "before"}]})
    assert patch_changes_files(files, {"edits": [{"path": "src/reader.ts", "content": "after"}]})


def test_transient_task_reads_recover_without_duplicate_integration(monkeypatch, isolated_store):
    store = isolated_store
    original = store.one
    failures = []

    def interrupted(sql, params=()):
        if sql.startswith("SELECT * FROM tasks") and len(failures) < 2:
            failures.append(True)
            if len(failures) == 1:
                raise psycopg.errors.QueryCanceled("statement timeout")
            raise psycopg.errors.ConnectionTimeout("connection timeout")
        return original(sql, params)

    monkeypatch.setattr(store, "one", interrupted)
    submitted = store.submit({"recipe": "sdk-options", "provider": "reference"}, str(uuid.uuid4()))
    result = execute(store, store.claim("read-outage-test", submitted["id"]))
    assert result["state"] == "COMPLETE", result["error"]
    assert len(failures) == 2
    tasks = [item["task"] for item in result["checkpoint"]["patches"]]
    assert tasks and len(tasks) == len(set(tasks))
    assert result["checkpoint"]["verification"]["passed"] is True
    assert result["checkpoint"]["requests"] == 0


def test_failure_handler_recovers_a_transient_run_read(monkeypatch, isolated_store):
    store = isolated_store
    original = store.one
    failure_started = []
    retried = []

    def unavailable_image(*args):
        failure_started.append(True)
        raise ValueError("Original preparation failure")

    def interrupted(sql, params=()):
        if failure_started and sql.startswith("SELECT * FROM runs") and not retried:
            retried.append(True)
            raise psycopg.errors.ConnectionTimeout("failure-handler read unavailable")
        return original(sql, params)

    monkeypatch.setattr(store, "one", interrupted)
    monkeypatch.setattr("reposhift.workflow.resolve_image", unavailable_image)
    submitted = store.submit({"recipe": "sdk-options", "provider": "reference"}, str(uuid.uuid4()))
    result = execute(store, store.claim("failure-read-test", submitted["id"]))
    assert result["state"] == "FAILED"
    assert result["error"] == "Original preparation failure"
    assert len(retried) == 1


@pytest.mark.parametrize("mode", ["conflict", "changed", "version", "boolean-version", "durable"])
def test_plan_is_validated_and_pinned_before_workers(monkeypatch, isolated_store, mode):
    import json

    store = isolated_store
    submitted = store.submit({"recipe": "sdk-options", "provider": "reference"}, str(uuid.uuid4()))
    run = store.claim("coordinator", submitted["id"])
    if mode in {"changed", "version", "boolean-version"}:
        run["checkpoint"]["planHash"] = "original-plan"
        if mode == "version":
            run["checkpoint"]["planSchemaVersion"] = 99
        elif mode == "boolean-version":
            run["checkpoint"]["planSchemaVersion"] = True
        store.save(run, run["state"])
        store.artifact(run, "plan-v1", {"original": True})

    def prepare(_data, _manifest, checkout):
        shutil.copytree(ROOT / "fixtures/sdk-options/base", checkout, dirs_exist_ok=True)

    monkeypatch.setattr("reposhift.workflow.prepare_source", prepare)
    monkeypatch.setattr("reposhift.workflow.resolve_image", lambda *_: "unused-image")
    monkeypatch.setattr(
        "reposhift.workflow.check", lambda *_args, **_kwargs: {"code": 0, "output": "", "durationMs": 0}
    )
    monkeypatch.setattr("reposhift.workflow.probe_path", lambda *_: None)
    if mode == "conflict":
        monkeypatch.setattr(
            "reposhift.workflow.plan_migration",
            lambda *_: [
                {"id": "one", "files": ["src/retail.ts"], "dependsOn": []},
                {"id": "two", "files": ["src/retail.ts"], "dependsOn": []},
            ],
        )

    def workers(*args, **kwargs):
        assert mode == "durable", "Invalid plan reached worker construction"
        saved = store.get(run["id"])
        receipt = next(a["value"] for a in store.artifacts(run["id"]) if a["name"] == "plan-v1")
        assert saved["checkpoint"]["planHash"] == digest(
            json.dumps(receipt, sort_keys=True, separators=(",", ":"))
        )
        assert saved["checkpoint"]["planSchemaVersion"] == receipt["schemaVersion"] == 1
        raise RuntimeError("Stopped at worker boundary")

    monkeypatch.setattr("reposhift.workflow.WorkerPool", workers)
    result = execute(store, run)
    assert result["state"] == "FAILED"
    expected = {
        "conflict": "Conflicting task file ownership",
        "changed": "Migration plan changed since the checkpoint",
        "version": "Unsupported checkpoint plan schema",
        "boolean-version": "Unsupported checkpoint plan schema",
        "durable": "Stopped at worker boundary",
    }
    assert result["error"] == expected[mode]
    assert not store.all("SELECT * FROM tasks WHERE run_id=%s", (run["id"],))
    assert not store.all("SELECT * FROM model_calls WHERE run_id=%s", (run["id"],))
    if mode in {"changed", "version", "boolean-version"}:
        assert next(a["value"] for a in store.artifacts(run["id"]) if a["name"] == "plan-v1") == {
            "original": True
        }


@pytest.mark.parametrize(
    "changed_file", ["package-lock.json", "reposhift/engine.py", "dist/python-helper.js"]
)
def test_implementation_identity_covers_dependency_inputs_source_and_built_helper(
    monkeypatch, tmp_path, changed_file
):
    for name in (
        "package.json",
        "package-lock.json",
        "pyproject.toml",
        "requirements-dev.lock",
        "reposhift/engine.py",
        "src/python-helper.ts",
        "dist/python-helper.js",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("original")
    monkeypatch.setattr("reposhift.workflow.ROOT", tmp_path)
    initial = implementation_identity()
    assert implementation_identity() == initial
    (tmp_path / changed_file).write_text("changed")
    assert implementation_identity() != initial


@pytest.mark.parametrize("state", ["EXECUTE", "PUBLISH"])
def test_changed_implementation_refuses_resume_before_external_effects(monkeypatch, isolated_store, state):
    store = isolated_store
    submitted = store.submit({"recipe": "sdk-options", "provider": "reference"}, str(uuid.uuid4()))
    run = store.claim("coordinator", submitted["id"])
    run["checkpoint"].update(
        implementationHash="original-implementation",
        verification={"passed": True},
        publication={"targetTree": "verified-tree"},
    )
    store.save(run, state)
    monkeypatch.setattr("reposhift.workflow.implementation_identity", lambda: "changed-implementation")

    def forbidden(*args, **kwargs):
        pytest.fail("Incompatible resume reached an external effect")

    monkeypatch.setattr("reposhift.workflow.resolve_image", forbidden)
    monkeypatch.setattr("reposhift.workflow.prepare_source", forbidden)
    monkeypatch.setattr("reposhift.workflow.WorkerPool", forbidden)
    monkeypatch.setattr("reposhift.github.publish", forbidden)
    result = execute(store, run)
    assert result["state"] == "FAILED"
    assert "Implementation changed" in result["error"]
    assert result["checkpoint"]["implementationHash"] == "original-implementation"
    assert result["checkpoint"]["publication"] == {"targetTree": "verified-tree"}
    evidence = next(
        item["value"]
        for item in store.artifacts(run["id"])
        if item["name"] == f"implementation-attempt-{run['fence']}"
    )
    assert evidence == {
        "expected": "original-implementation",
        "actual": "changed-implementation",
        "compatible": False,
    }
    assert not store.all("SELECT * FROM tasks WHERE run_id=%s", (run["id"],))


def test_first_implementation_pin_is_durable_before_source_intake(monkeypatch, isolated_store):
    store = isolated_store
    submitted = store.submit({"recipe": "sdk-options", "provider": "reference"}, str(uuid.uuid4()))
    run = store.claim("coordinator", submitted["id"])
    monkeypatch.setattr("reposhift.workflow.implementation_identity", lambda: "pinned-implementation")

    def interrupted(*args):
        assert store.get(run["id"])["checkpoint"]["implementationHash"] == "pinned-implementation"
        raise RuntimeError("Intake interrupted")

    monkeypatch.setattr("reposhift.workflow.resolve_image", interrupted)
    result = execute(store, run)
    assert result["state"] == "FAILED"
    assert result["error"] == "Intake interrupted"
    assert result["checkpoint"]["implementationHash"] == "pinned-implementation"


def isolated_url(base: str, schema: str) -> str:
    parts = urlsplit(base)
    query = dict(parse_qsl(parts.query))
    query["options"] = f"-c search_path={schema}"
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment)
    )


@pytest.mark.parametrize("recipe_id", ["sdk-options", "fs-promises", "fs-profile-01"])
def test_python_workflow_completes_verified_reference_run(monkeypatch, recipe_id):
    admin = Store()
    schema = "py_test_" + uuid.uuid4().hex
    with admin.connect() as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
    try:
        url = isolated_url(admin.url, schema)
        monkeypatch.setenv("DATABASE_URL", url)
        store = Store(url)
        store.init()
        submitted = store.submit(
            {"recipe": recipe_id, "provider": "reference", "configuration": "C"},
            str(uuid.uuid4()),
        )
        run = store.claim(str(uuid.uuid4()), submitted["id"])
        result = execute(store, run)
        assert result["state"] == "COMPLETE", result["error"]
        assert result["checkpoint"]["verification"]["passed"] is True
        assert result["checkpoint"]["verification"]["regression"] is (
            True if recipe_id == "fs-profile-01" else None
        )
        assert result["checkpoint"]["requests"] == 0
        assert (
            next(
                artifact["value"]["passed"]
                for artifact in store.artifacts(run["id"])
                if artifact["name"] == "migration-0"
            )
            is True
        )
        if recipe_id == "fs-profile-01":
            assert (
                next(
                    artifact["value"]["passed"]
                    for artifact in store.artifacts(run["id"])
                    if artifact["name"] == "regression-0"
                )
                is True
            )
        states = [event["state"] for event in store.events(run["id"])]
        assert {"ANALYZE", "PLAN", "EXECUTE", "BUILD", "TEST", "VERIFY", "COMPLETE"} <= set(states)
    finally:
        with admin.connect() as conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


def test_expired_task_owner_cannot_write_after_replacement(monkeypatch):
    admin = Store()
    schema = "py_test_" + uuid.uuid4().hex
    with admin.connect() as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
    try:
        url = isolated_url(admin.url, schema)
        monkeypatch.setenv("DATABASE_URL", url)
        store = Store(url)
        store.init()
        submitted = store.submit({"recipe": "sdk-options", "provider": "reference"}, str(uuid.uuid4()))
        run = store.claim("coordinator", submitted["id"])
        store.save(run, "EXECUTE")
        store.enqueue(run, "migration", {"recipe": "sdk-options", "files": {}, "allowed": []})
        first = store.claim_task(run["id"], "worker-one", lease_ms=1000)
        assert first["fence"] == 1
        time.sleep(1.1)
        second = store.claim_task(run["id"], "worker-two", lease_ms=1000)
        assert second["fence"] == 2
        patch = {"base_hash": "x", "edits": []}
        store.finish_task(second, patch)
        with pytest.raises(RuntimeError, match="Task lease lost"):
            store.finish_task(first, patch)
        assert store.task(run["id"], "migration")["result"] == patch
    finally:
        with admin.connect() as conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


def test_slow_task_keeps_lease_after_transient_heartbeat_error(monkeypatch, caplog):
    admin = Store()
    schema = "py_test_" + uuid.uuid4().hex
    with admin.connect() as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
    stop = threading.Event()
    heartbeat = None
    try:
        url = isolated_url(admin.url, schema)
        monkeypatch.setenv("DATABASE_URL", url)
        store = Store(url)
        store.init()
        submitted = store.submit({"recipe": "sdk-options", "provider": "ollama"}, str(uuid.uuid4()))
        run = store.claim("coordinator", submitted["id"])
        store.save(run, "EXECUTE")
        store.enqueue(run, "slow-model", {"recipe": "sdk-options", "files": {}, "allowed": []})
        task = store.claim_task(run["id"], "worker-one", lease_ms=600)

        class FlakyHeartbeat:
            calls = 0

            def heartbeat_task(self, claimed, lease_ms):
                self.calls += 1
                if self.calls == 1:
                    raise OSError("temporary database error")
                store.heartbeat_task(claimed, lease_ms=lease_ms)

        flaky = FlakyHeartbeat()
        errors = []
        heartbeat = threading.Thread(
            target=_task_heartbeat,
            args=(stop, flaky, task, errors),
            kwargs={"lease_ms": 600, "interval": 0.1, "retry_interval": 0.05},
        )
        heartbeat.start()
        time.sleep(1.4)
        assert flaky.calls > 2
        assert not errors
        assert not stop.is_set()
        assert store.claim_task(run["id"], "worker-two", lease_ms=600) is None
        patch = {"base_hash": "x", "edits": []}
        store.finish_task(task, patch)
        assert store.task(run["id"], "slow-model")["attempts"] == 1
        assert "temporary database error" in caplog.text
    finally:
        stop.set()
        if heartbeat:
            heartbeat.join(timeout=2)
        with admin.connect() as conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


def test_run_heartbeat_recovers_transient_failure_and_stops_on_cancellation():
    from reposhift.workflow import _heartbeat

    stop = threading.Event()
    errors = []
    calls = []

    def action():
        calls.append(1)
        if len(calls) == 1:
            raise OSError("temporary connection failure")
        if len(calls) == 3:
            raise RuntimeError("Cancelled")

    thread = threading.Thread(target=_heartbeat, args=(stop, 0.01, action, errors))
    thread.start()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert len(calls) == 3
    assert len(errors) == 1 and str(errors[0]) == "Cancelled"


def test_changed_repair_with_identical_compiler_errors_stops_before_another_task(monkeypatch, isolated_store):
    """Inject a persistent compiler error and a changed, ineffective repair."""
    from reposhift.core import check as actual_check
    from reposhift.core import snapshot

    store = isolated_store
    actual_task = store.task

    def checks(root, recipe_id, phase, image, **kwargs):
        if phase == "build" and "sdk-v2" in (root / "src/retail.ts").read_text():
            return {
                "code": 2,
                "output": "src/retail.ts(1,1): error TS2339: Persistent compiler failure.\n",
                "durationMs": 0,
            }
        return actual_check(root, recipe_id, phase, image, **kwargs)

    def changed_repair(run_id, task_id, **kwargs):
        task = actual_task(run_id, task_id, **kwargs)
        if task_id == "repair-1" and task and task["state"] == "SUCCEEDED":
            files = task["payload"]["files"]
            task["result"] = {
                "base_hash": snapshot(files),
                "edits": [
                    {"path": "src/retail.ts", "content": files["src/retail.ts"] + "\n// ineffective repair\n"}
                ],
            }
        return task

    monkeypatch.setattr("reposhift.workflow.check", checks)
    monkeypatch.setattr(store, "task", changed_repair)
    submitted = store.submit({"recipe": "sdk-options", "provider": "reference"}, str(uuid.uuid4()))
    result = execute(store, store.claim("diagnostic-no-progress", submitted["id"]))
    assert result["state"] == "FAILED"
    assert "no compiler diagnostic progress" in result["error"]
    assert result["checkpoint"]["repairs"] == 1
    assert store.task(result["id"], "repair-2") is None
    artifacts = {a["name"]: a["value"] for a in store.artifacts(result["id"])}
    assert artifacts["build-diagnostics-0"]["fingerprint"] == artifacts["build-diagnostics-1"]["fingerprint"]
