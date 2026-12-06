"""Offline authorization and stale-dispatch controls; no model transport is used."""

import uuid

import pytest
from test_azure_budget import experiment_for, policy, prepared, usage

from reposhift.provider import inference_timeout
from reposhift.workflow import execute


@pytest.mark.parametrize("change", ["cancel", "fence", "task-expired", "settled", "deadline"])
def test_dispatch_rechecks_reserved_request_before_sending(isolated_store, change):
    store = isolated_store
    _, budget, run, task, request, bound = prepared(store)
    reservation = store.reserve_model(run, task, bound["tokenBound"], paid_request=request)
    if change == "cancel":
        store.cancel(run["id"])
    elif change == "fence":
        store.one("UPDATE runs SET fence=fence+1 WHERE id=%s RETURNING id", (run["id"],))
    elif change == "task-expired":
        store.one(
            "UPDATE tasks SET lease_until=now()-interval '1 second' WHERE run_id=%s RETURNING id",
            (run["id"],),
        )
    elif change == "settled":
        store.complete_model(reservation, usage())
    else:
        store.one(
            "UPDATE inference_experiments SET started_at=now()-interval '901 seconds' "
            "WHERE id=%s RETURNING id",
            (budget["experiment_id"],),
        )
    with pytest.raises(RuntimeError, match="ownership|deadline"):
        inference_timeout(store, run, task, reservation, 60)
    if change != "settled":
        assert store.azure_spending(budget["id"])["unknown_microusd"] == bound["reservedMicrousd"]


def test_outbound_timeout_is_clamped_to_durable_experiment_deadline(isolated_store):
    store = isolated_store
    _, budget, run, task, request, bound = prepared(store)
    reservation = store.reserve_model(run, task, bound["tokenBound"], paid_request=request)
    assert inference_timeout(store, run, task, reservation, 60) == 60
    store.one(
        "UPDATE inference_experiments SET started_at=now()-interval '890 seconds' WHERE id=%s RETURNING id",
        (budget["experiment_id"],),
    )
    assert 0 < inference_timeout(store, run, task, reservation, 60) <= 10


def test_environment_budget_cannot_adopt_an_unrelated_queued_run(monkeypatch, isolated_store):
    store = isolated_store
    experiment = experiment_for(store)
    budget = store.create_azure_budget(str(uuid.uuid4()), policy(), experiment["id"])
    submitted = store.submit({"recipe": "fdir-fs-promises", "provider": "azure"}, str(uuid.uuid4()))
    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
    monkeypatch.setenv("REPOSHIFT_AZURE_BUDGET_ID", str(budget["id"]))
    result = execute(store, store.claim("unrelated", submitted["id"]))
    assert result["state"] == "FAILED"
    assert "prebound to the intended run" in result["error"]
    assert not store.one("SELECT run_id FROM inference_experiment_runs WHERE run_id=%s", (submitted["id"],))
    assert store.azure_spending(budget["id"])["calls"] == 0


def test_local_inference_requires_explicit_host_binding_before_setup(monkeypatch, isolated_store):
    store = isolated_store
    experiment = experiment_for(store)
    submitted = store.submit({"recipe": "fdir-fs-promises", "provider": "ollama"}, str(uuid.uuid4()))
    monkeypatch.setenv("REPOSHIFT_INFERENCE_EXPERIMENT_ID", str(experiment["id"]))
    result = execute(store, store.claim("unrelated", submitted["id"]))
    assert result["state"] == "FAILED"
    assert "prebound to the intended run" in result["error"]
    assert not store.all("SELECT * FROM model_calls")
