"""Exercise publication recovery through the real coordinator and durable queue."""

import shutil
import time
import uuid

import httpx
import pytest

from reposhift.core import ROOT, atomic_json, check, command, git, resolve_image
from reposhift.workflow import RUN_DEADLINE_SECONDS, execute

RECOVERY_FAULT_SCHEDULE_VERSION = 2


def test_coordinator_reclaims_pending_delivery_without_duplicate_integration(
    monkeypatch, tmp_path, isolated_store
):
    source = tmp_path / "source"
    shutil.copytree(ROOT / "fixtures/sdk-options/base", source)
    git(source, "init", "-b", "main")
    git(source, "config", "user.name", "Test")
    git(source, "config", "user.email", "test@example.com")
    git(source, "add", ".")
    git(source, "commit", "-m", "Pinned source")
    base = git(source, "rev-parse", "HEAD")
    monkeypatch.setenv("REPOSHIFT_GITHUB_REPOSITORY", "operator/demo")

    def prepare(_data, _manifest, checkout):
        shutil.copytree(source, checkout, dirs_exist_ok=True)

    monkeypatch.setattr("reposhift.workflow.prepare_source", prepare)
    remote = {"created": False, "calls": 0, "identity": None}
    url = "https://github.com/operator/demo/pull/1"

    def publish(_run, _recipe, publication, guard=None):
        guard()
        remote["calls"] += 1
        if not remote["created"]:
            remote.update(created=True, identity=publication)
            raise httpx.ReadError("Response lost after remote creation")
        assert publication == remote["identity"]
        return {"url": url, "head": "d" * 40, "base": base, "tree": publication["targetTree"]}

    monkeypatch.setattr("reposhift.github.publish", publish)
    store = isolated_store
    submitted = store.submit(
        {
            "recipe": "sdk-options",
            "provider": "reference",
            "configuration": "C",
            "repository": "operator/demo",
            "baseRef": base,
            "publish": True,
        },
        str(uuid.uuid4()),
    )
    first = execute(store, store.claim("first-coordinator", submitted["id"]))
    assert first["state"] == "PUBLISH", first["error"]
    assert store.one("SELECT pr_url FROM publish_outbox WHERE run_id=%s", (first["id"],))["pr_url"] is None
    claims = [event for event in store.events(first["id"]) if event["state"] == "TASK_CLAIMED"]
    store.one(
        "UPDATE runs SET lease_until=now()-interval '1 second' WHERE id=%s RETURNING id", (first["id"],)
    )
    second = execute(store, store.claim("replacement-coordinator", first["id"]))
    assert second["state"] == "COMPLETE", second["error"]
    assert second["error"] is None
    assert remote["calls"] == 2
    assert len(second["checkpoint"]["patches"]) == len(first["checkpoint"]["patches"])
    assert len([event for event in store.events(first["id"]) if event["state"] == "TASK_CLAIMED"]) == len(
        claims
    )
    assert store.one("SELECT pr_url FROM publish_outbox WHERE run_id=%s", (first["id"],))["pr_url"] == url
    hidden = next(
        artifact["value"] for artifact in store.artifacts(first["id"]) if artifact["name"] == "hidden"
    )
    assert set(hidden) == {"code", "durationMs"}


def test_cancellation_removes_an_active_container_within_ten_seconds(monkeypatch):
    from reposhift import core

    containers = []
    real_command = command

    def recorded(argv, **kwargs):
        if argv[:2] == ["docker", "run"]:
            containers.append(argv[argv.index("--name") + 1])
        return real_command(argv, **kwargs)

    monkeypatch.setattr(core, "command", recorded)
    image = resolve_image()
    started = time.monotonic()

    def cancel():
        if time.monotonic() - started > 0.5:
            raise RuntimeError("Cancelled")

    with pytest.raises(RuntimeError, match="Cancelled"):
        check(ROOT / "fixtures/sdk-options/base", "sdk-options", "build", image, guard=cancel)
    assert time.monotonic() - started < 10
    assert len(containers) == 1
    assert not command(["docker", "ps", "-aq", "--filter", f"name=^{containers[0]}$"])["output"].strip()


@pytest.mark.parametrize(
    "recipe_id,provider",
    [
        ("sdk-options", "reference"),
        ("itsdangerous-pep517", "deterministic"),
        ("json-java-release", "deterministic"),
    ],
)
def test_sigkill_coordinator_restores_accepted_patches(
    monkeypatch, tmp_path, isolated_store, recipe_id, provider
):
    import os
    import signal
    import subprocess
    import sys

    store = isolated_store
    worker_pids = set()
    with (tmp_path / "coordinator.log").open("w") as output:
        process = subprocess.Popen(
            [sys.executable, "-m", "reposhift.cli", "demo", recipe_id, provider],
            cwd=ROOT,
            env=dict(os.environ),
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        run = None
        try:
            # Schedule v2: preparation uses the real run budget; the 90-second
            # accepted-checkpoint window starts when execution becomes eligible.
            # Fetch/check commands already have limits longer than 90 seconds.
            deadline = time.monotonic() + RUN_DEADLINE_SECONDS
            execution_deadline = None
            while time.monotonic() < min(deadline, execution_deadline or deadline):
                rows = store.all("SELECT * FROM runs ORDER BY created_at DESC LIMIT 1")
                if rows and rows[0]["state"] == "EXECUTE" and execution_deadline is None:
                    execution_deadline = time.monotonic() + 90
                if (
                    rows
                    and rows[0]["checkpoint"]["patches"]
                    and rows[0]["state"] not in {"COMPLETE", "FAILED", "CANCELLED"}
                ):
                    run = rows[0]
                    process.send_signal(signal.SIGKILL)
                    process.wait(timeout=5)
                    break
                assert process.poll() is None, (tmp_path / "coordinator.log").read_text()
                time.sleep(0.05)
            assert run is not None, "Coordinator did not reach an accepted checkpoint"
            persisted = store.get(run["id"])
            accepted = persisted["checkpoint"]["patches"]
            for event in store.events(run["id"]):
                if event["state"] == "TASK_CLAIMED":
                    worker_pids.add(int(event["detail"]["worker"].split(":")[0]))
            for pid in worker_pids:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            worker_pids.clear()
            store.one(
                "UPDATE runs SET lease_until=now()-interval '1 second' WHERE id=%s RETURNING id", (run["id"],)
            )
            replacement = store.claim("replacement-after-sigkill", run["id"])
            assert replacement["fence"] > persisted["fence"]
            result = execute(store, replacement)
            assert result["state"] == "COMPLETE", result["error"]
            assert result["checkpoint"]["verification"]["passed"]
            assert result["checkpoint"]["patches"][: len(accepted)] == accepted
            task_ids = [patch["task"] for patch in result["checkpoint"]["patches"]]
            assert len(task_ids) == len(set(task_ids))
        finally:
            if run is None:
                # Preserve the preparation stage before fixture teardown drops its schema.
                # This diagnostic does not relax the fault-injection wait or acceptance.
                try:
                    rows = store.all("SELECT * FROM runs ORDER BY created_at DESC LIMIT 1")
                    if rows:
                        latest = rows[0]
                        events = store.events(latest["id"])
                        atomic_json(
                            tmp_path / "setup-failure.json",
                            {
                                "faultScheduleVersion": RECOVERY_FAULT_SCHEDULE_VERSION,
                                "run": latest,
                                "events": events,
                                "artifacts": store.artifacts(latest["id"]),
                            },
                        )
                        for event in events:
                            if event["state"] == "TASK_CLAIMED":
                                worker_pids.add(int(event["detail"]["worker"].split(":")[0]))
                except Exception:
                    pass  # Preserve the original test failure if diagnostics also fail.
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            # The killed coordinator cannot reap its original children.
            for pid in worker_pids:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
