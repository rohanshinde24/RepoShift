"""Cumulative inference limits in the canonical Store's model-call ledger."""

import re
import uuid

from psycopg.types.json import Jsonb

from .core import digest

GRANT_LIMIT_MICROUSD = 10_000_000
EXPERIMENT_LIMIT_MICROUSD = 1_000_000
EXPERIMENT_CALL_LIMIT = 4
EXPERIMENT_DEADLINE_SECONDS = 900

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS inference_grants (
 id uuid PRIMARY KEY, authorization_key text UNIQUE NOT NULL, directive_sha256 text UNIQUE NOT NULL,
 limit_microusd bigint NOT NULL DEFAULT {GRANT_LIMIT_MICROUSD}
  CHECK (limit_microusd BETWEEN 0 AND {GRANT_LIMIT_MICROUSD}),
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS inference_experiments (
 id uuid PRIMARY KEY, grant_id uuid NOT NULL REFERENCES inference_grants(id), key text UNIQUE NOT NULL,
 hypothesis text NOT NULL, input_identity jsonb NOT NULL CHECK (jsonb_typeof(input_identity) = 'object'),
 limit_microusd bigint NOT NULL CHECK (limit_microusd BETWEEN 0 AND {EXPERIMENT_LIMIT_MICROUSD}),
 call_limit integer NOT NULL CHECK (call_limit BETWEEN 1 AND {EXPERIMENT_CALL_LIMIT}),
 deadline_seconds integer NOT NULL CHECK (deadline_seconds BETWEEN 1 AND {EXPERIMENT_DEADLINE_SECONDS}),
 started_at timestamptz, created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS inference_experiments_grant_id_idx ON inference_experiments (grant_id);
CREATE TABLE IF NOT EXISTS inference_experiment_runs (
 run_id uuid PRIMARY KEY REFERENCES runs(id),
 experiment_id uuid NOT NULL REFERENCES inference_experiments(id));
"""


def _key(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ValueError("A nonempty inference authorization or experiment key is required")


def _bounded_integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be an integer between {minimum} and {maximum}")


def create_grant(store, key, directive_sha256, limit_microusd=GRANT_LIMIT_MICROUSD):
    """Create a grant once for this directive, or return the identical grant."""
    _key(key)
    if not isinstance(directive_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", directive_sha256):
        raise ValueError("The inference directive requires a lowercase SHA-256 digest")
    _bounded_integer(limit_microusd, 0, GRANT_LIMIT_MICROUSD, "Inference grant limit")
    with store.connect() as conn:
        row = conn.execute(
            "INSERT INTO inference_grants(id,authorization_key,directive_sha256,limit_microusd) "
            "VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *",
            (uuid.uuid4(), key, directive_sha256, limit_microusd),
        ).fetchone()
        if row:
            return row
        row = conn.execute(
            "SELECT * FROM inference_grants WHERE authorization_key=%s AND directive_sha256=%s "
            "AND limit_microusd=%s",
            (key, directive_sha256, limit_microusd),
        ).fetchone()
        if not row:
            raise ValueError(
                "The authorization key or directive already identifies a different inference grant"
            )
        return row


def create_experiment(
    store,
    grant_id,
    key,
    hypothesis,
    input_identity,
    limit_microusd=EXPERIMENT_LIMIT_MICROUSD,
    call_limit=EXPERIMENT_CALL_LIMIT,
    deadline_seconds=EXPERIMENT_DEADLINE_SECONDS,
):
    """Persist an experiment's hypothesis, frozen inputs, and shared trial limits."""
    _key(key)
    if not isinstance(hypothesis, str) or not hypothesis.strip():
        raise ValueError("An inference experiment hypothesis is required")
    if not isinstance(input_identity, dict):
        raise ValueError("The experiment input identity must be a JSON object")
    _bounded_integer(limit_microusd, 0, EXPERIMENT_LIMIT_MICROUSD, "Experiment spend limit")
    _bounded_integer(call_limit, 1, EXPERIMENT_CALL_LIMIT, "Experiment call limit")
    _bounded_integer(deadline_seconds, 1, EXPERIMENT_DEADLINE_SECONDS, "Experiment deadline in seconds")
    params = (grant_id, key, hypothesis, Jsonb(input_identity), limit_microusd, call_limit, deadline_seconds)
    with store.connect() as conn:
        row = conn.execute(
            "INSERT INTO inference_experiments "
            "(id,grant_id,key,hypothesis,input_identity,limit_microusd,call_limit,deadline_seconds) "
            "VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(key) DO NOTHING RETURNING *",
            (uuid.uuid4(), *params),
        ).fetchone()
        if row:
            return row
        row = conn.execute(
            "SELECT * FROM inference_experiments WHERE grant_id=%s AND key=%s AND hypothesis=%s "
            "AND input_identity=%s AND limit_microusd=%s AND call_limit=%s AND deadline_seconds=%s",
            params,
        ).fetchone()
        if not row:
            raise ValueError("The inference experiment key already identifies a different experiment")
        return row


def lock_experiment(conn, experiment_id):
    """Lock and return (grant, experiment), after any required run-row lock."""
    if conn.autocommit:
        raise RuntimeError("Inference ledger locks require a transaction")
    grant = conn.execute(
        "SELECT g.* FROM inference_grants g JOIN inference_experiments e ON e.grant_id=g.id "
        "WHERE e.id=%s FOR UPDATE OF g",
        (experiment_id,),
    ).fetchone()
    if not grant:
        raise ValueError("Unknown inference experiment")
    experiment = conn.execute(
        "SELECT * FROM inference_experiments WHERE id=%s AND grant_id=%s FOR UPDATE",
        (experiment_id, grant["id"]),
    ).fetchone()
    if not experiment:
        raise ValueError("Unknown inference experiment")
    return grant, experiment


def typed_repair_identity(run_input):
    return {
        "mode": "typed-repair",
        **{
            key: run_input.get(key)
            for key in (
                "provider",
                "repairProvider",
                "planningRunId",
                "executionSourceHash",
                "executionImplementationHash",
                "planHash",
                "contractHash",
                "repairLimit",
            )
        },
    }


def _check_planning_identity(run_input, experiment_identity):
    typed_repair = run_input.get("mode") == "planned-execution" and run_input.get("repairProvider") == "azure"
    if typed_repair or experiment_identity.get("mode") == "typed-repair":
        if (
            not typed_repair
            or run_input.get("provider") != "azure"
            or run_input.get("publish") is not False
            or typed_repair_identity(run_input) != experiment_identity
        ):
            raise ValueError("Experiment does not authorize this exact typed repair")
        return
    planning_run = run_input.get("mode") == "planning"
    planning_experiment = experiment_identity.get("mode") == "read-only-planning"
    if not planning_run and not planning_experiment:
        return
    if not (
        planning_run
        and planning_experiment
        and run_input.get("provider") == "azure"
        and run_input.get("publish", False) is False
    ):
        raise ValueError("Planning inference authorization requires a read-only planning run and experiment")
    from .planning_decisions import POLICIES

    policy = run_input.get("dependencyPolicy", "unspecified")
    if policy not in POLICIES or experiment_identity.get("dependencyPolicy", "unspecified") != policy:
        raise ValueError("Experiment does not authorize this dependency policy")
    source = run_input.get("sourceSnapshot")
    goal = run_input.get("goal")
    if (
        not isinstance(source, str)
        or not re.fullmatch(r"[0-9a-f]{64}", source)
        or not isinstance(goal, str)
        or not 1 <= len(goal) <= 2000
        or experiment_identity.get("sourceSnapshot") != source
        or experiment_identity.get("objectiveSha256") != digest(goal)
    ):
        raise ValueError("Reasoning experiment does not authorize this exact source and objective")


def bind_run(conn, experiment_id, run_id):
    """Permanently place an unspent run in an experiment after locking the run."""
    _, experiment = lock_experiment(conn, experiment_id)
    run = conn.execute(
        "SELECT r.input,b.experiment_id FROM runs r "
        "LEFT JOIN inference_experiment_runs b ON b.run_id=r.id WHERE r.id=%s",
        (run_id,),
    ).fetchone()
    if not run:
        raise ValueError("Unknown inference run")
    _check_planning_identity(run["input"], experiment["input_identity"])
    if run["experiment_id"] is not None:
        if run["experiment_id"] != experiment["id"]:
            raise ValueError("Run already belongs to a different inference experiment")
        return experiment
    if conn.execute("SELECT 1 FROM model_calls WHERE run_id=%s LIMIT 1", (run_id,)).fetchone():
        raise ValueError("A run with prior model calls cannot join an inference experiment")
    conn.execute(
        "INSERT INTO inference_experiment_runs(run_id,experiment_id) VALUES(%s,%s)",
        (run_id, experiment["id"]),
    )
    experiment = conn.execute(
        "UPDATE inference_experiments e SET started_at=LEAST(e.started_at,r.created_at) FROM runs r "
        "WHERE e.id=%s AND r.id=%s RETURNING e.*",
        (experiment["id"], run_id),
    ).fetchone()
    return experiment


def check_reservation(conn, experiment_id, run_id, reserved_microusd):
    """Permit a call only if it fits both limits, retaining locks for the caller's insert."""
    if type(reserved_microusd) is not int or reserved_microusd < 0:
        raise ValueError("Inference reservation must be a nonnegative integer in micro-USD")
    if conn.execute("SHOW transaction_isolation").fetchone()["transaction_isolation"] != "read committed":
        raise RuntimeError("Inference reservations require PostgreSQL read committed transactions")
    grant, experiment = lock_experiment(conn, experiment_id)
    run = conn.execute(
        "SELECT r.input FROM inference_experiment_runs b JOIN runs r ON r.id=b.run_id "
        "WHERE b.run_id=%s AND b.experiment_id=%s",
        (run_id, experiment["id"]),
    ).fetchone()
    if not run:
        raise ValueError("Run does not belong to this inference experiment")
    _check_planning_identity(run["input"], experiment["input_identity"])
    totals = conn.execute(
        "SELECT count(*) FILTER (WHERE e.id=%s) AS experiment_calls, "
        "COALESCE(sum(COALESCE(m.charged_microusd,m.reserved_microusd,0)) "
        "FILTER (WHERE e.id=%s),0) AS experiment_committed, "
        "COALESCE(sum(COALESCE(m.charged_microusd,m.reserved_microusd,0)),0) AS grant_committed "
        "FROM inference_experiments e JOIN model_calls m ON m.experiment_id=e.id WHERE e.grant_id=%s",
        (experiment["id"], experiment["id"], grant["id"]),
    ).fetchone()
    if (
        experiment["started_at"] is None
        or conn.execute(
            "SELECT clock_timestamp() >= %s::timestamptz + %s::int * interval '1 second' AS expired",
            (experiment["started_at"], experiment["deadline_seconds"]),
        ).fetchone()["expired"]
    ):
        raise RuntimeError("Inference experiment deadline expired")
    if totals["experiment_calls"] >= experiment["call_limit"]:
        raise RuntimeError("Inference experiment call limit would be exceeded")
    if totals["experiment_committed"] + reserved_microusd > experiment["limit_microusd"]:
        raise RuntimeError("Inference experiment spending limit would be exceeded")
    if totals["grant_committed"] + reserved_microusd > grant["limit_microusd"]:
        raise RuntimeError("Cumulative inference spending limit would be exceeded")
    return experiment


def spending(store, grant_id):
    """Report usage and pending monetary reservations for a cumulative grant."""
    row = store.one(
        "SELECT g.limit_microusd, count(m.id) AS calls, "
        "COALESCE(sum(COALESCE(m.charged_microusd,m.reserved_microusd,0)),0)::bigint AS committed_microusd, "
        "COALESCE(sum(m.reserved_microusd) FILTER (WHERE m.charged_microusd IS NULL),0)::bigint "
        "AS unknown_microusd FROM inference_grants g LEFT JOIN inference_experiments e ON e.grant_id=g.id "
        "LEFT JOIN model_calls m ON m.experiment_id=e.id WHERE g.id=%s GROUP BY g.id",
        (grant_id,),
    )
    if not row:
        raise ValueError("Unknown inference grant")
    return {**row, "remaining_microusd": row["limit_microusd"] - row["committed_microusd"]}
