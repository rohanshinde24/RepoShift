"""Actual Python and compiled Node clients, including intentionally shared namespaces."""

import json
import os
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pytest
from test_workflow import isolated_url

from reposhift.core import ROOT
from reposhift.store import Store
from reposhift.workflow import execute

INPUT = {"recipe": "sdk-options", "provider": "reference"}
PAYLOAD = {"recipe": "sdk-options", "files": {}, "allowed": []}
PATCH = {"base_hash": "test", "edits": []}
USAGE = {"input": 1, "output": 1, "cached": 0, "model": "test-only", "requestId": None}


def node(url, action, **data):
    result = subprocess.run(
        ["node", str(ROOT / "dist/tests/helpers/engine-client.js")],
        input=json.dumps({"action": action, **data}, default=str),
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "DATABASE_URL": url},
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def legacy(url, action, **data):
    response = node(url, action, **data)
    assert response["ok"], response.get("error")
    return response["result"]


@pytest.fixture
def mixed():
    admin = Store()
    schema = "mixed_engine_" + uuid.uuid4().hex
    with admin.connect() as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
    url = isolated_url(admin.url, schema)
    store = Store(url)
    store.init()
    legacy(url, "init")
    try:
        yield store, url
    finally:
        with admin.connect() as conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


def submit_legacy(url, key=None):
    return legacy(url, "submit", input=INPUT, key=key or str(uuid.uuid4()))


def test_engines_skip_foreign_jobs_by_id_and_when_polling_oldest_first(mixed):
    store, url = mixed
    old = submit_legacy(url)
    new = store.submit(INPUT, str(uuid.uuid4()))
    assert store.claim("python", old["id"]) is None
    assert legacy(url, "claim", id=str(new["id"])) is None
    assert str(store.claim("python")["id"]) == str(new["id"])
    assert legacy(url, "claim")["id"] == old["id"]
    assert store.claim("python") is None
    assert legacy(url, "claim") is None
    assert store.get(old["id"])["fence"] == store.get(new["id"])["fence"] == 1


def test_expired_leases_do_not_allow_another_engine_to_take_over(mixed):
    store, url = mixed
    a = store.submit(INPUT, str(uuid.uuid4()))
    b = submit_legacy(url)
    store.claim("python", a["id"])
    legacy(url, "claim", id=b["id"])
    store.all("UPDATE runs SET lease_until=now()-interval '1 second' RETURNING id")
    assert store.claim("wrong", b["id"]) is None
    assert legacy(url, "claim", id=str(a["id"])) is None
    assert store.claim("replacement", a["id"])["fence"] == 2
    assert legacy(url, "claim", id=b["id"])["fence"] == 2


def test_untagged_and_future_protocol_jobs_are_retained_but_never_resumed(mixed):
    store, url = mixed
    for engine, version in ((None, None), ("python", 2), ("typescript-legacy", 2), ("future-engine", 1)):
        run = store.submit(INPUT, str(uuid.uuid4()))
        store.one(
            "UPDATE runs SET engine=%s,protocol_version=%s WHERE id=%s RETURNING id",
            (engine, version, run["id"]),
        )
        actual = store.get(run["id"])
        assert store.claim("python", run["id"]) is None
        assert legacy(url, "claim", id=str(run["id"])) is None
        with pytest.raises(ValueError, match="engine/protocol mismatch"):
            execute(store, actual)
        response = node(url, "execute", run=actual)
        assert not response["ok"] and "engine/protocol mismatch" in response["error"]
        assert not (ROOT / ".runs" / str(run["id"])).exists()
        assert store.get(run["id"])["checkpoint"] == run["checkpoint"]
        assert store.get(run["id"])["fence"] == 0


def test_identical_idempotency_key_cannot_adopt_other_engine_or_protocol(mixed):
    store, url = mixed
    key = str(uuid.uuid4())
    a = submit_legacy(url, key=key)
    assert submit_legacy(url, key=key)["id"] == a["id"]
    with pytest.raises(ValueError, match="engine/protocol mismatch"):
        store.submit(INPUT, key)
    key = str(uuid.uuid4())
    store.submit(INPUT, key)
    assert not node(url, "submit", input=INPUT, key=key)["ok"]


def test_foreign_task_claims_and_mutations_are_fenced_even_with_known_ids(mixed):
    store, url = mixed
    a = store.claim("python", store.submit(INPUT, str(uuid.uuid4()))["id"])
    b = legacy(url, "claim", id=submit_legacy(url)["id"])
    store.save(a, "EXECUTE")
    legacy(url, "save", run=b, state="EXECUTE")
    store.enqueue(a, "migration", PAYLOAD)
    legacy(url, "enqueue", run=b, payload=PAYLOAD)
    assert store.claim_task(b["id"], "wrong") is None
    assert legacy(url, "claim-task", id=str(a["id"])) is None
    ta = store.claim_task(a["id"], "python-task")
    tb = legacy(url, "claim-task", id=b["id"])

    def heartbeat_owners():
        # Exercise ownership rejection while both legitimate owners stay live.
        # The legacy task's unchanged ten-second lease can expire across the
        # separate Node processes used here, unlike a real heartbeating worker.
        store.heartbeat(a)
        legacy(url, "heartbeat", run=b)
        store.heartbeat_task(ta)
        legacy(url, "heartbeat-task", task=tb)

    for action in (
        lambda: store.heartbeat(b),
        lambda: store.save(b, "COMPLETE"),
        lambda: store.artifact(b, "bad", True),
        lambda: store.cancel(b["id"]),
        lambda: store.enqueue(b, "migration", PAYLOAD),
        lambda: store.heartbeat_task(tb),
        lambda: store.finish_task(tb, PATCH),
        lambda: store.reserve_model(b, tb, 100),
    ):
        heartbeat_owners()
        with pytest.raises((ValueError, RuntimeError)):
            action()
    for action, data in (
        ("heartbeat", {"run": a}),
        ("save", {"run": a, "state": "COMPLETE"}),
        ("artifact", {"run": a}),
        ("cancel", {"id": str(a["id"])}),
        ("enqueue", {"run": a, "payload": PAYLOAD}),
        ("heartbeat-task", {"task": ta}),
        ("finish-task", {"task": ta, "patch": PATCH}),
        ("reserve", {"run": a, "task": ta}),
    ):
        heartbeat_owners()
        assert not node(url, action, **data)["ok"], action
    heartbeat_owners()
    ca = store.reserve_model(a, ta, 100)
    cb = legacy(url, "reserve", run=b, task=tb)
    assert not node(url, "complete", id=str(ca), usage=USAGE)["ok"]
    with pytest.raises(ValueError, match="engine/protocol mismatch"):
        store.complete_model(cb, USAGE)
    with pytest.raises(ValueError, match="engine/protocol mismatch"):
        store.reject_model(cb, 429)
    store.complete_model(ca, USAGE)
    legacy(url, "complete", id=cb, usage=USAGE)
    heartbeat_owners()
    store.finish_task(ta, PATCH)
    legacy(url, "finish-task", task=tb, patch=PATCH)
    assert (
        store.task(a["id"], "migration")["state"] == store.task(b["id"], "migration")["state"] == "SUCCEEDED"
    )
    assert store.artifacts(a["id"]) == store.artifacts(b["id"]) == []


def test_forged_run_envelope_cannot_start_foreign_execution(mixed):
    store, url = mixed
    a = store.claim("python", store.submit(INPUT, str(uuid.uuid4()))["id"])
    b = legacy(url, "claim", id=submit_legacy(url)["id"])
    with pytest.raises(ValueError, match="engine/protocol mismatch"):
        execute(store, {**b, "engine": "python", "protocol_version": 1})
    response = node(url, "execute", run={**a, "engine": "typescript-legacy", "protocol_version": 1})
    assert not response["ok"] and "engine/protocol mismatch" in response["error"]
    assert not (ROOT / ".runs" / str(a["id"])).exists()
    assert not (ROOT / ".runs" / str(b["id"])).exists()


def test_concurrent_clients_claim_only_their_jobs_once(mixed):
    store, url = mixed
    python_ids = {str(store.submit(INPUT, str(uuid.uuid4()))["id"]) for _ in range(4)}
    legacy_ids = {submit_legacy(url)["id"] for _ in range(4)}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [("python", pool.submit(store.claim, f"python-{i}")) for i in range(6)]
        futures += [("legacy", pool.submit(legacy, url, "claim", owner=f"legacy-{i}")) for i in range(6)]
        claimed = [(engine, future.result()) for engine, future in futures]
    python_claims = [str(run["id"]) for engine, run in claimed if engine == "python" and run]
    legacy_claims = [run["id"] for engine, run in claimed if engine == "legacy" and run]
    assert len(python_claims) == len(legacy_claims) == 4
    assert set(python_claims) == python_ids
    assert set(legacy_claims) == legacy_ids
    assert all(run["fence"] == 1 for _, run in claimed if run)


def test_default_namespaces_are_physically_separate():
    parts = urlsplit(Store().url)
    query = dict(parse_qsl(parts.query))
    query.pop("options", None)
    url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    store = Store(url)
    store.init()
    assert store.one("SELECT current_schema() AS schema")["schema"] == "reposhift_python_v1"
    assert legacy(url, "init")["schema"] == "reposhift_legacy_ts_v1"
    a = store.submit(INPUT, str(uuid.uuid4()))
    b = submit_legacy(url)
    try:
        assert store.get(b["id"]) is None
        assert legacy(url, "get", id=str(a["id"])) is None
    finally:
        store.one("DELETE FROM runs WHERE id=%s RETURNING id", (a["id"],))
        with store.connect() as conn:
            conn.execute("DELETE FROM reposhift_legacy_ts_v1.runs WHERE id=%s", (b["id"],))


@pytest.mark.parametrize("first", ["python", "legacy"])
def test_schema_upgrade_does_not_relabel_historical_jobs(mixed, first):
    store, url = mixed
    original = store.submit(INPUT, str(uuid.uuid4()))
    with store.connect() as conn:
        conn.execute("ALTER TABLE runs DROP COLUMN engine, DROP COLUMN protocol_version")
    if first == "python":
        store.init()
        legacy(url, "init")
    else:
        legacy(url, "init")
        store.init()
    retained = store.get(original["id"])
    assert retained["engine"] is retained["protocol_version"] is None
    assert retained["checkpoint"] == original["checkpoint"]
    assert retained["input"] == original["input"]
    assert store.claim("python", original["id"]) is None
    assert legacy(url, "claim", id=str(original["id"])) is None


def test_legacy_submission_cannot_schedule_publication(mixed):
    store, url = mixed
    response = node(url, "submit", input={**INPUT, "publish": True}, key=str(uuid.uuid4()))
    assert not response["ok"] and "Python workflow" in response["error"]
    assert store.one("SELECT count(*) AS count FROM runs")["count"] == 0


def test_python_api_rejects_foreign_job_cancellation(mixed):
    from fastapi.testclient import TestClient

    from reposhift.api import create_app

    store, url = mixed
    run = submit_legacy(url)
    token = "mixed-engine-token-long-enough"
    client = TestClient(create_app(store, token))
    response = client.post(f"/runs/{run['id']}/cancel", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 409
    assert not store.get(run["id"])["cancel_requested"]


def test_resumed_legacy_publication_fails_before_preparation_or_outbox(mixed):
    store, url = mixed
    run = submit_legacy(url)
    store.one(
        "UPDATE runs SET input=jsonb_set(input,'{publish}','true'),state='PUBLISH' WHERE id=%s RETURNING id",
        (run["id"],),
    )
    claimed = legacy(url, "claim", id=run["id"])
    result = legacy(url, "execute", run=claimed)
    assert result["state"] == "FAILED"
    assert "Python workflow" in result["error"]
    assert not any(event["state"] in {"ANALYZE", "EXECUTE", "BUILD"} for event in store.events(run["id"]))
    assert store.one("SELECT count(*) AS count FROM publish_outbox")["count"] == 0
    assert store.one("SELECT count(*) AS count FROM model_calls")["count"] == 0
