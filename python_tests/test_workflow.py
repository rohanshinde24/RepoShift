import threading
import time
import uuid
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import pytest

from reposhift.store import Store
from reposhift.workflow import _task_heartbeat, execute, implementation_identity, patch_changes_files


def test_repair_change_check_rejects_unchanged_file_content():
    files = {"src/reader.ts": "before", "src/caller.ts": "caller"}
    assert not patch_changes_files(files, {"edits": []})
    assert not patch_changes_files(files, {"edits": [{"path": "src/reader.ts", "content": "before"}]})
    assert patch_changes_files(files, {"edits": [{"path": "src/reader.ts", "content": "after"}]})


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
