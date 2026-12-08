"""Exercise planning authorization against the ledger without model transport."""

import uuid

import pytest
from test_azure_budget import policy
from test_spending import grant

from reposhift import spending
from reposhift.core import digest

GOAL = "Inspect the compatibility boundary without modifying files."
SOURCE = "a" * 64
PLAN = {"mode": "planning", "sourceSnapshot": SOURCE, "goal": GOAL, "provider": "azure", "publish": False}
IDENTITY = {"mode": "read-only-planning", "sourceSnapshot": SOURCE, "objectiveSha256": digest(GOAL)}
SCOPE_MISMATCHES = [
    pytest.param(
        {"dependencyPolicy": "allow-range-change"}, {}, "dependency policy", id="ungranted-range-change"
    ),
    pytest.param(
        {"dependencyPolicy": "bad-policy"},
        {"dependencyPolicy": "bad-policy"},
        "dependency policy",
        id="unknown-policy",
    ),
    pytest.param({"mode": "migration"}, {}, "read-only planning run and experiment", id="mutation-run"),
    pytest.param({}, {"mode": "migration"}, "read-only planning run and experiment", id="legacy-experiment"),
    pytest.param({"provider": "ollama"}, {}, "read-only planning run and experiment", id="wrong-provider"),
    pytest.param({"publish": True}, {}, "read-only planning run and experiment", id="publication"),
    pytest.param({"sourceSnapshot": "b" * 64}, {}, "exact source and objective", id="different-source"),
    pytest.param({"goal": "Different objective"}, {}, "exact source and objective", id="different-goal"),
    pytest.param({}, {"objectiveSha256": None}, "exact source and objective", id="missing-goal-digest"),
]


def inputs(store, run_changes, identity_changes):
    parent = grant(store)
    child = spending.create_experiment(
        store,
        parent["id"],
        str(uuid.uuid4()),
        "Verify the exact read-only planning authorization",
        {**IDENTITY, **identity_changes},
    )
    run = store.submit({**PLAN, **run_changes}, str(uuid.uuid4()))
    return parent, child, run


@pytest.mark.parametrize("run_changes,identity_changes,diagnostic", SCOPE_MISMATCHES)
def test_planning_scope_cannot_bind_a_mismatched_trial(
    isolated_store, run_changes, identity_changes, diagnostic
):
    store = isolated_store
    parent, child, run = inputs(store, run_changes, identity_changes)
    budget = store.create_azure_budget(str(uuid.uuid4()), policy(), child["id"])

    with pytest.raises(ValueError, match=diagnostic):
        store.bind_inference_experiment(child["id"], run["id"])
    with pytest.raises(ValueError, match=diagnostic):
        store.bind_azure_budget(budget["id"], run["id"])

    assert store.one("SELECT run_id FROM azure_budgets WHERE id=%s", (budget["id"],))["run_id"] is None
    assert not store.one("SELECT 1 FROM inference_experiment_runs WHERE run_id=%s", (run["id"],))
    assert spending.spending(store, parent["id"])["calls"] == 0


@pytest.mark.parametrize("run_changes,identity_changes,diagnostic", SCOPE_MISMATCHES)
def test_preexisting_invalid_binding_cannot_reserve(
    isolated_store, run_changes, identity_changes, diagnostic
):
    store = isolated_store
    parent, child, run = inputs(store, run_changes, identity_changes)
    # Reproduce historical rows created before binding validated planning scope.
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO inference_experiment_runs(run_id,experiment_id) VALUES (%s,%s)",
            (run["id"], child["id"]),
        )
        conn.execute("UPDATE inference_experiments SET started_at=now() WHERE id=%s", (child["id"],))

    with store.connect() as conn:
        conn.execute("SELECT id FROM runs WHERE id=%s FOR UPDATE", (run["id"],))
        with pytest.raises(ValueError, match=diagnostic):
            spending.check_reservation(conn, child["id"], run["id"], 1)
    assert spending.spending(store, parent["id"])["calls"] == 0


def test_exact_planning_scope_can_bind_and_pass_reservation_check(isolated_store):
    store = isolated_store
    parent, child, run = inputs(store, {}, {})
    budget = store.create_azure_budget(str(uuid.uuid4()), policy(), child["id"])
    assert store.bind_azure_budget(budget["id"], run["id"]) == budget["policy"]
    with store.connect() as conn:
        conn.execute("SELECT id FROM runs WHERE id=%s FOR UPDATE", (run["id"],))
        assert spending.check_reservation(conn, child["id"], run["id"], 1)["id"] == child["id"]
    assert spending.spending(store, parent["id"])["calls"] == 0
