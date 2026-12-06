"""Offline cumulative accounting tests; no model transport is invoked."""

import multiprocessing
import uuid

import pytest
from psycopg.types.json import Jsonb
from test_azure_budget import policy, prepared, usage

from reposhift import spending
from reposhift.store import Store


def grant(store, **limits):
    return spending.create_grant(store, str(uuid.uuid4()), uuid.uuid4().hex * 2, **limits)


def experiment(store, parent, **limits):
    return spending.create_experiment(
        store,
        parent["id"],
        str(uuid.uuid4()),
        "Offline accounting correctness, not migration quality",
        {"fixture": "synthetic-accounting-only"},
        **limits,
    )


def local_trial(store, child, bind=True):
    submitted = store.submit({"recipe": "fdir-fs-promises", "provider": "ollama"}, str(uuid.uuid4()))
    run = store.claim("ledger-test", submitted["id"])
    if bind:
        store.bind_inference_experiment(child["id"], run["id"])
    run["checkpoint"]["modelConfig"] = {"inferenceExperimentId": str(child["id"])}
    store.save(run, "EXECUTE")
    store.enqueue(run, "scope", {})
    return run, store.claim_task(run["id"], "ledger-worker")


def _reserve_process(url, jobs, start, ready, results):
    """A fresh interpreter/connection simulates independent coordinator processes."""
    store = Store(url)
    ready.put(True)
    if not start.wait(20):
        results.put(("unexpected", "start barrier timed out"))
        return
    for run, task, request, bound in jobs:
        try:
            reservation = store.reserve_model(run, task, bound["tokenBound"], request)
            results.put(("reserved", str(reservation)))
        except RuntimeError as error:
            results.put(("refused", str(error)))
        except Exception as error:
            results.put(("unexpected", repr(error)))


def process_reservations(store, jobs, workers=4):
    context = multiprocessing.get_context("spawn")
    start, ready, results = context.Event(), context.Queue(), context.Queue()
    processes = [
        context.Process(
            target=_reserve_process,
            args=(store.url, jobs[index::workers], start, ready, results),
        )
        for index in range(workers)
    ]
    try:
        for process in processes:
            process.start()
        for _ in processes:
            assert ready.get(timeout=20) is True
        start.set()
        outcomes = [results.get(timeout=30) for _ in jobs]
        for process in processes:
            process.join(timeout=10)
            assert process.exitcode == 0
        assert not [entry for entry in outcomes if entry[0] == "unexpected"], outcomes
        return outcomes
    finally:
        start.set()
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
        for channel in (ready, results):
            channel.close()
            channel.join_thread()


def test_authorization_and_experiment_creation_cannot_reset_allowances(isolated_store):
    store = isolated_store
    key, directive = str(uuid.uuid4()), uuid.uuid4().hex * 2
    parent = spending.create_grant(store, key, directive)
    assert spending.create_grant(store, key, directive)["id"] == parent["id"]
    for other_key, other_directive, ceiling in (
        (key, directive, 9_000_000),
        (str(uuid.uuid4()), directive, 10_000_000),
        (key, uuid.uuid4().hex * 2, 10_000_000),
    ):
        with pytest.raises(ValueError, match="different inference grant"):
            spending.create_grant(store, other_key, other_directive, ceiling)
    child = experiment(store, parent)
    arguments = (
        store,
        parent["id"],
        child["key"],
        child["hypothesis"],
        child["input_identity"],
    )
    assert spending.create_experiment(*arguments)["id"] == child["id"]
    with pytest.raises(ValueError, match="different experiment"):
        spending.create_experiment(*arguments, call_limit=3)
    with pytest.raises(ValueError, match="different experiment"):
        spending.create_experiment(*arguments, deadline_seconds=899)
    with pytest.raises(ValueError, match="different experiment"):
        spending.create_experiment(*arguments, limit_microusd=999_999)


@pytest.mark.parametrize(
    "kind,limits",
    [
        ("grant", {"limit_microusd": 10_000_001}),
        ("grant", {"limit_microusd": True}),
        ("experiment", {"limit_microusd": 1_000_001}),
        ("experiment", {"call_limit": 5}),
        ("experiment", {"call_limit": True}),
        ("experiment", {"deadline_seconds": 901}),
    ],
)
def test_limit_configuration_cannot_expand_authorization(isolated_store, kind, limits):
    parent = grant(isolated_store)
    with pytest.raises(ValueError):
        if kind == "grant":
            grant(isolated_store, **limits)
        else:
            experiment(isolated_store, parent, **limits)


def test_ten_dollar_parent_is_atomic_across_processes_runs_and_experiments(isolated_store):
    store = isolated_store
    parent = grant(store)
    jobs = []
    for _ in range(12):
        child = experiment(store, parent)
        _, _, run, task, request, bound = prepared(store, experiment=child)
        jobs.extend([(run, task, request, bound)] * 2)
    outcomes = process_reservations(store, jobs)
    # Each conservative whole-context reservation is $0.431831. Each experiment
    # permits two calls; only 23 such unknown calls fit the one $10 parent.
    assert sum(result[0] == "reserved" for result in outcomes) == 23, outcomes
    assert [message for state, message in outcomes if state == "refused"] == [
        "Cumulative inference spending limit would be exceeded"
    ]
    totals = spending.spending(Store(store.url), parent["id"])
    assert totals == {
        "limit_microusd": 10_000_000,
        "calls": 23,
        "committed_microusd": 9_932_113,
        "unknown_microusd": 9_932_113,
        "remaining_microusd": 67_887,
    }


def test_one_dollar_child_is_atomic_across_processes_and_distinct_runs(isolated_store):
    store = isolated_store
    parent = grant(store)
    child = experiment(store, parent)
    jobs = []
    for _ in range(4):
        _, _, run, task, request, bound = prepared(store, experiment=child)
        jobs.append((run, task, request, bound))
    outcomes = process_reservations(store, jobs)
    assert sum(result[0] == "reserved" for result in outcomes) == 2, outcomes
    assert all("experiment spending limit" in message for state, message in outcomes if state == "refused")
    assert spending.spending(store, parent["id"])["committed_microusd"] == 863_662


def test_crashed_or_ambiguous_paid_calls_keep_full_reservation_after_restart(isolated_store):
    store = isolated_store
    parent = grant(store)
    child = experiment(store, parent)
    _, _, run, task, request, bound = prepared(store, experiment=child)
    reservation = store.reserve_model(run, task, bound["tokenBound"], request)
    restarted = Store(store.url)
    assert spending.spending(restarted, parent["id"])["unknown_microusd"] == 431_831
    with pytest.raises(ValueError, match="retain their full"):
        restarted.reject_model(reservation, 429)
    for invalid in (usage(model="wrong-model"), usage(output=8001), {"input": 10}, usage(input=True)):
        with pytest.raises(ValueError):
            restarted.complete_model(reservation, invalid)
    assert spending.spending(restarted, parent["id"])["committed_microusd"] == 431_831
    # Usage receipt arriving after a process restart releases only the difference.
    restarted.complete_model(reservation, usage())
    expected = spending.spending(restarted, parent["id"])
    assert expected["committed_microusd"] == 197
    assert expected["unknown_microusd"] == 0
    restarted.complete_model(reservation, usage())
    assert spending.spending(Store(store.url), parent["id"]) == expected
    with pytest.raises(ValueError, match="already recorded differently"):
        restarted.complete_model(reservation, usage(output=0, reasoning=0))
    assert spending.spending(store, parent["id"]) == expected


def test_four_calls_include_free_calls_across_trials_and_rejected_calls(isolated_store):
    store = isolated_store
    parent = grant(store)
    child = experiment(store, parent)
    for index in range(4):
        run, task = local_trial(store, child)
        reservation = store.reserve_model(run, task, 100)
        if index == 0:
            store.reject_model(reservation, 429)
        elif index == 1:
            store.complete_model(reservation, {"input": 10, "output": 10})
    run, task = local_trial(Store(store.url), child)
    with pytest.raises(RuntimeError, match="call limit"):
        store.reserve_model(run, task, 100)
    totals = spending.spending(store, parent["id"])
    assert totals["calls"] == 4
    assert totals["committed_microusd"] == 0
    assert totals["remaining_microusd"] == 10_000_000


def test_reconciliation_releases_parent_capacity_without_resetting_calls(isolated_store):
    store = isolated_store
    parent = grant(store, limit_microusd=432_028)
    first = experiment(store, parent)
    second = experiment(store, parent)
    _, _, run, task, request, bound = prepared(store, experiment=first)
    reservation = store.reserve_model(run, task, bound["tokenBound"], request)
    _, _, other_run, other_task, other_request, other_bound = prepared(store, experiment=second)
    with pytest.raises(RuntimeError, match="Cumulative inference spending limit"):
        store.reserve_model(other_run, other_task, other_bound["tokenBound"], other_request)
    store.complete_model(reservation, usage())
    store.reserve_model(other_run, other_task, other_bound["tokenBound"], other_request)
    totals = spending.spending(store, parent["id"])
    assert totals["calls"] == 2
    assert totals["remaining_microusd"] == 0
    assert totals["unknown_microusd"] == 431_831
    store.complete_model(reservation, usage())
    assert spending.spending(store, parent["id"]) == totals


def test_stale_snapshot_isolation_is_refused_instead_of_under_counting(isolated_store):
    store = isolated_store
    child = experiment(store, grant(store))
    run, _ = local_trial(store, child)
    with store.connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        with pytest.raises(RuntimeError, match="read committed"):
            spending.check_reservation(conn, child["id"], run["id"], 0)


def test_trial_binding_is_immutable_and_cannot_reset_experiment_deadline(isolated_store):
    store = isolated_store
    parent = grant(store)
    child = experiment(store, parent)
    run, _ = local_trial(store, child)
    original = store.one("SELECT * FROM inference_experiments WHERE id=%s", (child["id"],))["started_at"]
    assert store.bind_inference_experiment(child["id"], run["id"])["started_at"] == original
    with pytest.raises(ValueError, match="different inference experiment"):
        store.bind_inference_experiment(experiment(store, parent)["id"], run["id"])
    with store.connect() as conn:
        conn.execute(
            "UPDATE inference_experiments SET started_at=clock_timestamp()-interval '901 seconds' "
            "WHERE id=%s",
            (child["id"],),
        )
    fresh_run, task = local_trial(Store(store.url), child)
    with pytest.raises(RuntimeError, match="deadline expired"):
        Store(store.url).reserve_model(fresh_run, task, 100)
    with pytest.raises(RuntimeError, match="deadline expired"):
        Store(store.url).inference_deadline_seconds(fresh_run["id"])
    assert spending.spending(store, parent["id"])["calls"] == 0


def test_binding_older_trial_shortens_instead_of_restarts_deadline(isolated_store):
    store = isolated_store
    child = experiment(store, grant(store))
    older, _ = local_trial(store, child, bind=False)
    with store.connect() as conn:
        conn.execute(
            "UPDATE runs SET created_at=created_at-interval '100 seconds' WHERE id=%s", (older["id"],)
        )
    newer, _ = local_trial(store, child)
    remaining = store.inference_deadline_seconds(newer["id"])
    store.bind_inference_experiment(child["id"], older["id"])
    assert store.inference_deadline_seconds(newer["id"]) < remaining - 99


def test_unbound_local_inference_fails_before_creating_model_call(isolated_store):
    store = isolated_store
    child = experiment(store, grant(store))
    run, task = local_trial(store, child, bind=False)
    with pytest.raises(ValueError, match="does not belong"):
        store.reserve_model(run, task, 100)
    assert store.all("SELECT * FROM model_calls") == []


def test_historical_standalone_azure_budget_is_preserved_and_cannot_reactivate(isolated_store):
    store = isolated_store
    key, p = str(uuid.uuid4()), policy()
    with store.connect() as conn:
        historical = conn.execute(
            "INSERT INTO azure_budgets(id,authorization_key,policy) VALUES(%s,%s,%s) RETURNING *",
            (uuid.uuid4(), key, Jsonb(p)),
        ).fetchone()
    with pytest.raises(ValueError, match="cannot be reactivated"):
        store.create_azure_budget(key, p)
    run, _ = local_trial(store, experiment(store, grant(store)))
    with pytest.raises(ValueError, match="historical budgets are read-only"):
        store.bind_azure_budget(historical["id"], run["id"])
    assert store.one("SELECT * FROM azure_budgets WHERE id=%s", (historical["id"],)) == historical
    with pytest.raises(ValueError, match="cumulative inference experiment"):
        store.create_azure_budget(str(uuid.uuid4()), p)
