import json
import logging
import os
import time
import uuid

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import spending
from .core import digest
from .engine import DEFAULT_SCHEMA, ENGINE, OWN_RUN, PROTOCOL_VERSION, assert_compatible, has_search_path

TASK_LEASE_MS = 30000
logger = logging.getLogger(__name__)


def _read_with_retry(read, guard=None):
    """Retry only known read-only lookups; never replay a mutation or transaction."""
    for attempt in range(4):
        if guard:
            guard()
        try:
            result = read()
        except psycopg.OperationalError as exc:
            state = exc.sqlstate
            transient = (
                state is None or state.startswith("08") or state in {"57014", "57P01", "57P02", "57P03"}
            )
            if not transient or attempt == 3:
                raise
            if guard:
                guard()
            logger.warning(
                "Database read temporarily unavailable (%s); retry %s/3", type(exc).__name__, attempt + 1
            )
            time.sleep(0.1 * (attempt + 1))
        else:
            if guard:
                guard()
            return result


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
 id uuid PRIMARY KEY, key text UNIQUE NOT NULL, request_hash text NOT NULL,
 input jsonb NOT NULL, state text NOT NULL DEFAULT 'QUEUED', checkpoint jsonb NOT NULL,
 fence integer NOT NULL DEFAULT 0, cancel_requested boolean NOT NULL DEFAULT false,
 lease_owner text, lease_until timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(), error text);
CREATE TABLE IF NOT EXISTS events (
 id bigserial PRIMARY KEY, run_id uuid REFERENCES runs(id), state text NOT NULL,
 detail jsonb NOT NULL DEFAULT '{}', at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS artifacts (
 run_id uuid REFERENCES runs(id), name text, value jsonb, PRIMARY KEY(run_id,name));
CREATE TABLE IF NOT EXISTS tasks (
 run_id uuid REFERENCES runs(id), id text, state text, plan jsonb,
 run_fence integer NOT NULL DEFAULT 0, fence integer NOT NULL DEFAULT 0,
 attempts integer NOT NULL DEFAULT 0, lease_owner text, lease_until timestamptz,
 payload jsonb, result jsonb, error text, PRIMARY KEY(run_id,id));
CREATE TABLE IF NOT EXISTS publish_outbox (
 run_id uuid PRIMARY KEY REFERENCES runs(id), branch text NOT NULL, pr_url text);
CREATE TABLE IF NOT EXISTS model_calls (
 id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES runs(id), run_fence integer NOT NULL,
 task_id text, task_fence integer, reserved integer NOT NULL, usage jsonb,
 created_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE model_calls ADD COLUMN IF NOT EXISTS rejected boolean NOT NULL DEFAULT false;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS engine text;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS protocol_version integer;
CREATE TABLE IF NOT EXISTS azure_budgets (
 id uuid PRIMARY KEY, authorization_key text UNIQUE NOT NULL, policy jsonb NOT NULL,
 run_id uuid UNIQUE REFERENCES runs(id), created_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE model_calls ADD COLUMN IF NOT EXISTS azure_budget_id uuid REFERENCES azure_budgets(id);
ALTER TABLE model_calls ADD COLUMN IF NOT EXISTS reserved_microusd bigint;
ALTER TABLE model_calls ADD COLUMN IF NOT EXISTS charged_microusd bigint;
ALTER TABLE model_calls ADD COLUMN IF NOT EXISTS request_bound jsonb;
"""

SCHEMA += (
    spending.SCHEMA
    + """
ALTER TABLE azure_budgets ADD COLUMN IF NOT EXISTS experiment_id uuid REFERENCES inference_experiments(id);
ALTER TABLE model_calls ADD COLUMN IF NOT EXISTS experiment_id uuid REFERENCES inference_experiments(id);
CREATE INDEX IF NOT EXISTS model_calls_experiment_idx ON model_calls(experiment_id);
"""
)


class Store:
    def __init__(self, url=None):
        self.url = url or os.getenv(
            "DATABASE_URL", "postgres://reposhift:reposhift@127.0.0.1:55432/reposhift"
        )
        self.options = conninfo_to_dict(self.url).get("options", "")
        self.default_schema = not has_search_path(self.options)
        if self.default_schema:
            self.options += f" -c search_path={DEFAULT_SCHEMA}"

    def connect(self):
        return psycopg.connect(
            self.url,
            row_factory=dict_row,
            connect_timeout=5,
            options=self.options + " -c statement_timeout=5000 -c lock_timeout=5000",
        )

    def init(self):
        with self.connect() as conn:
            if self.default_schema:
                conn.execute(f"CREATE SCHEMA IF NOT EXISTS {DEFAULT_SCHEMA}")
            conn.execute(SCHEMA)

    def one(self, sql, params=()):
        with self.connect() as conn:
            return conn.execute(sql, params).fetchone()

    def all(self, sql, params=()):
        with self.connect() as conn:
            return conn.execute(sql, params).fetchall()

    def submit(self, data: dict, key: str):
        if not key or len(key) > 200:
            raise ValueError("Idempotency key required")
        request_hash = digest(json.dumps(data, sort_keys=True, separators=(",", ":")))
        checkpoint = {"patches": [], "repairs": 0, "requests": 0, "tokens": 0, "usage": []}
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO runs(id,key,request_hash,input,checkpoint,engine,protocol_version) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT(key) DO NOTHING",
                (uuid.uuid4(), key, request_hash, Jsonb(data), Jsonb(checkpoint), ENGINE, PROTOCOL_VERSION),
            )
            row = conn.execute("SELECT * FROM runs WHERE key=%s", (key,)).fetchone()
            assert_compatible(row)
            if row["request_hash"] != request_hash:
                raise ValueError("Idempotency key conflicts with prior request")
            return row

    def get(self, run_id, guard=None):
        return _read_with_retry(lambda: self.one("SELECT * FROM runs WHERE id=%s", (run_id,)), guard)

    def claim(self, owner: str, run_id=None):
        return self.one(
            "UPDATE runs SET lease_owner=%s, lease_until=now()+interval '60 seconds', "
            "fence=fence+1 WHERE id=(SELECT id FROM runs WHERE "
            f"{OWN_RUN} AND "
            "state NOT IN ('COMPLETE','FAILED','CANCELLED') AND (%s::uuid IS NULL OR id=%s) "
            "AND (lease_until IS NULL OR lease_until<now()) "
            "ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *",
            (owner, run_id, run_id),
        )

    def heartbeat(self, run):
        row = self.one(
            "UPDATE runs SET lease_until=now()+interval '60 seconds' "
            f"WHERE {OWN_RUN} AND id=%s AND fence=%s AND lease_owner=%s AND lease_until>now() "
            "RETURNING cancel_requested",
            (run["id"], run["fence"], run["lease_owner"]),
        )
        if not row:
            raise RuntimeError("Run lease lost")
        return row["cancel_requested"]

    def accounting(self, conn, run_id):
        return conn.execute(
            "SELECT count(*)::int AS requests, "
            "COALESCE(sum(reserved) FILTER (WHERE usage IS NULL AND NOT rejected),0)::int AS pending, "
            "COALESCE(sum((usage->>'input')::int+(usage->>'output')::int) "
            "FILTER (WHERE usage IS NOT NULL),0)::int AS spent, "
            "COALESCE(jsonb_agg(usage ORDER BY created_at,id) "
            "FILTER (WHERE usage IS NOT NULL),'[]'::jsonb) AS usage "
            "FROM model_calls WHERE run_id=%s",
            (run_id,),
        ).fetchone()

    def save(self, run, state: str, detail=None):
        with self.connect() as conn:
            locked = conn.execute(
                f"SELECT id FROM runs WHERE {OWN_RUN} AND id=%s AND fence=%s AND lease_owner=%s "
                "AND lease_until>now() AND state NOT IN ('COMPLETE','FAILED','CANCELLED') FOR UPDATE",
                (run["id"], run["fence"], run["lease_owner"]),
            ).fetchone()
            if not locked:
                raise RuntimeError("Run lease lost")
            usage = self.accounting(conn, run["id"])
            run["checkpoint"].update(
                requests=usage["requests"],
                tokens=usage["spent"],
                reservedTokens=usage["pending"],
                usage=usage["usage"],
            )
            if run["input"]["provider"] == "azure":
                spending = conn.execute(
                    "SELECT COALESCE(sum(COALESCE(charged_microusd,reserved_microusd)),0)::bigint "
                    "AS committed_microusd, COALESCE(sum(reserved_microusd) FILTER "
                    "(WHERE charged_microusd IS NULL),0)::bigint AS unknown_microusd "
                    "FROM model_calls WHERE run_id=%s",
                    (run["id"],),
                ).fetchone()
                run["checkpoint"]["azureSpending"] = spending
            row = conn.execute(
                "UPDATE runs SET state=%s, checkpoint=%s, updated_at=now(), error=%s, "
                "lease_until=CASE WHEN %s IN ('COMPLETE','FAILED','CANCELLED') "
                f"THEN NULL ELSE lease_until END WHERE {OWN_RUN} AND id=%s AND fence=%s "
                "AND lease_owner=%s AND lease_until>now() "
                "AND (NOT cancel_requested OR %s='CANCELLED') RETURNING id",
                (
                    state,
                    Jsonb(run["checkpoint"]),
                    run.get("error"),
                    state,
                    run["id"],
                    run["fence"],
                    run["lease_owner"],
                    state,
                ),
            ).fetchone()
            if not row:
                raise RuntimeError("Run lease lost or cancelled")
            conn.execute(
                "INSERT INTO events(run_id,state,detail) VALUES(%s,%s,%s)",
                (run["id"], state, Jsonb(detail or {})),
            )
            run["state"] = state

    def cancel(self, run_id):
        assert_compatible(self.get(run_id))
        self.one(
            f"UPDATE runs SET cancel_requested=true WHERE {OWN_RUN} AND id=%s "
            "AND state NOT IN ('COMPLETE','FAILED','CANCELLED') RETURNING id",
            (run_id,),
        )

    def defer_run(self, run):
        row = self.one(
            "UPDATE runs SET lease_owner=NULL,lease_until=now()+interval '5 seconds' "
            f"WHERE {OWN_RUN} AND id=%s AND fence=%s AND lease_owner=%s AND lease_until>now() "
            "AND state NOT IN ('COMPLETE','FAILED','CANCELLED') AND NOT cancel_requested RETURNING id",
            (run["id"], run["fence"], run["lease_owner"]),
        )
        if not row:
            raise RuntimeError("Run lease lost or cancelled")

    def artifact(self, run, name, value):
        row = self.one(
            "INSERT INTO artifacts(run_id,name,value) SELECT id,%s,%s FROM runs "
            f"WHERE {OWN_RUN} AND id=%s AND fence=%s AND lease_owner=%s AND lease_until>now() "
            "AND NOT cancel_requested ON CONFLICT(run_id,name) "
            "DO UPDATE SET value=EXCLUDED.value RETURNING name",
            (name, Jsonb(value), run["id"], run["fence"], run["lease_owner"]),
        )
        if not row:
            raise RuntimeError("Run lease lost or cancelled")

    def artifacts(self, run_id):
        return self.all("SELECT name,value FROM artifacts WHERE run_id=%s ORDER BY name", (run_id,))

    def events(self, run_id):
        return self.all("SELECT state,detail,at FROM events WHERE run_id=%s ORDER BY id", (run_id,))

    def create_azure_budget(self, key, policy, experiment_id=None):
        from .azure_budget import validate_policy

        validate_policy(policy)
        if experiment_id is not None:
            experiment_id = uuid.UUID(str(experiment_id))
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM azure_budgets WHERE authorization_key=%s", (key,)
            ).fetchone()
            if existing:
                if existing["policy"] != policy or (
                    experiment_id is not None and existing["experiment_id"] != experiment_id
                ):
                    raise ValueError(
                        "Spend authorization already exists with a different policy or experiment"
                    )
                if existing["experiment_id"] is None:
                    raise ValueError("Historical standalone Azure authorizations cannot be reactivated")
                return existing
            if experiment_id is None:
                raise ValueError("A cumulative inference experiment is required")
            spending.lock_experiment(conn, experiment_id)
            conn.execute(
                "INSERT INTO azure_budgets(id,authorization_key,policy,experiment_id) VALUES(%s,%s,%s,%s) "
                "ON CONFLICT(authorization_key) DO NOTHING",
                (uuid.uuid4(), key, Jsonb(policy), experiment_id),
            )
            row = conn.execute("SELECT * FROM azure_budgets WHERE authorization_key=%s", (key,)).fetchone()
            if row["policy"] != policy or row["experiment_id"] != experiment_id:
                raise ValueError("Spend authorization already exists with a different policy")
            return row

    def bind_azure_budget(self, budget_id, run_id):
        with self.connect() as conn:
            run = conn.execute("SELECT * FROM runs WHERE id=%s FOR UPDATE", (run_id,)).fetchone()
            assert_compatible(run)
            initial = conn.execute("SELECT * FROM azure_budgets WHERE id=%s", (budget_id,)).fetchone()
            if not initial or initial["experiment_id"] is None:
                raise ValueError(
                    "A cumulative inference experiment is required; historical budgets are read-only"
                )
            spending.bind_run(conn, initial["experiment_id"], run_id)
            row = conn.execute("SELECT * FROM azure_budgets WHERE id=%s FOR UPDATE", (budget_id,)).fetchone()
            if not row or row["run_id"] not in (None, run_id):
                raise ValueError("Azure spend authorization is absent or already bound to another run")
            if row["experiment_id"] != initial["experiment_id"]:
                raise ValueError("Azure experiment binding changed")
            conn.execute("UPDATE azure_budgets SET run_id=%s WHERE id=%s", (run_id, budget_id))
            return row["policy"]

    def bind_inference_experiment(self, experiment_id, run_id):
        with self.connect() as conn:
            run = conn.execute("SELECT * FROM runs WHERE id=%s FOR UPDATE", (run_id,)).fetchone()
            assert_compatible(run)
            return spending.bind_run(conn, experiment_id, run_id)

    def inference_deadline_seconds(self, run_id):
        row = self.one(
            "SELECT LEAST(900-EXTRACT(EPOCH FROM clock_timestamp()-r.created_at),"
            "e.deadline_seconds-EXTRACT(EPOCH FROM clock_timestamp()-e.started_at)) AS remaining "
            "FROM runs r JOIN inference_experiment_runs b ON b.run_id=r.id "
            "JOIN inference_experiments e ON e.id=b.experiment_id WHERE r.id=%s",
            (run_id,),
        )
        if not row or row["remaining"] is None or row["remaining"] <= 0:
            raise RuntimeError("Inference experiment deadline expired or unbound")
        return float(row["remaining"])

    def inference_dispatch_seconds(self, run, task, reservation):
        """Recheck ownership immediately before a reserved request leaves this process."""
        ownership = OWN_RUN.replace("engine", "r.engine").replace("protocol_version", "r.protocol_version")
        row = self.one(
            "SELECT m.id FROM model_calls m JOIN runs r ON r.id=m.run_id "
            "JOIN tasks t ON t.run_id=m.run_id AND t.id=m.task_id "
            f"WHERE {ownership} "
            "AND r.id=%s AND r.fence=%s AND r.lease_until>clock_timestamp() "
            "AND NOT r.cancel_requested AND r.state IN ('EXECUTE','REPAIR') "
            "AND t.id=%s AND t.fence=%s AND t.run_fence=r.fence "
            "AND t.state='RUNNING' AND t.lease_until>clock_timestamp() "
            "AND m.id=%s AND m.run_fence=r.fence AND m.task_fence=t.fence "
            "AND m.usage IS NULL AND NOT m.rejected",
            (run["id"], run["fence"], task["id"], task["fence"], reservation),
        )
        if not row:
            raise RuntimeError("Model dispatch ownership lost or reservation inactive")
        return self.inference_deadline_seconds(run["id"])

    def azure_spending(self, budget_id):
        return self.one(
            "SELECT count(*)::int AS calls, COALESCE(sum(COALESCE(charged_microusd,"
            "reserved_microusd)),0)::bigint AS committed_microusd, "
            "COALESCE(sum(reserved_microusd) FILTER (WHERE charged_microusd IS NULL),0)::bigint "
            "AS unknown_microusd FROM model_calls WHERE azure_budget_id=%s",
            (budget_id,),
        )

    def reserve_model(self, run, task, tokens: int, paid_request=None):
        if not isinstance(tokens, int) or tokens < 1 or tokens > 100000:
            raise ValueError("Invalid token reservation")
        with self.connect() as conn:
            parent = conn.execute(
                f"SELECT id,input FROM runs WHERE {OWN_RUN} AND id=%s AND fence=%s AND lease_until>now() "
                "AND NOT cancel_requested AND state IN ('EXECUTE','REPAIR') "
                "AND created_at > clock_timestamp()-interval '900 seconds' FOR UPDATE",
                (run["id"], run["fence"]),
            ).fetchone()
            if not parent:
                raise RuntimeError("Run lease lost or cancelled")
            owned = conn.execute(
                "SELECT 1 FROM tasks WHERE run_id=%s AND id=%s AND run_fence=%s "
                "AND fence=%s AND lease_owner=%s AND state='RUNNING' AND lease_until>now()",
                (run["id"], task["id"], run["fence"], task["fence"], task["lease_owner"]),
            ).fetchone()
            if not owned:
                raise RuntimeError("Task lease lost")
            paid = None
            budget_id = None
            experiment_id = None
            if parent["input"]["provider"] == "azure":
                from .azure_budget import CALL_LIMIT, LIMIT_USD_MICROS, request_reservation

                budget_id = run["checkpoint"].get("modelConfig", {}).get("azureBudgetId")
                if not budget_id or paid_request is None:
                    raise RuntimeError("Azure inference requires an enforced spend authorization")
                initial = conn.execute(
                    "SELECT * FROM azure_budgets WHERE id=%s",
                    (budget_id,),
                ).fetchone()
                if not initial or initial["experiment_id"] is None:
                    raise RuntimeError("Azure inference requires a cumulative spend authorization")
                experiment_id = initial["experiment_id"]
                spending.lock_experiment(conn, experiment_id)
                budget = conn.execute(
                    "SELECT * FROM azure_budgets WHERE id=%s FOR UPDATE", (budget_id,)
                ).fetchone()
                if not budget or budget["run_id"] != run["id"]:
                    raise ValueError("Azure spend authorization does not own this run")
                if budget["policy"] != run["checkpoint"]["modelConfig"].get("azurePolicy"):
                    raise ValueError("Azure spend policy changed")
                if budget["experiment_id"] != experiment_id:
                    raise ValueError("Azure experiment binding changed")
                paid = request_reservation(budget["policy"], paid_request)
                if tokens != paid["tokenBound"]:
                    raise ValueError("Azure complete-request reservation mismatch")
                spent = conn.execute(
                    "SELECT count(*) AS calls, COALESCE(sum(COALESCE(charged_microusd,"
                    "reserved_microusd)),0) AS committed FROM model_calls WHERE azure_budget_id=%s",
                    (budget_id,),
                ).fetchone()
                if (
                    spent["calls"] >= CALL_LIMIT
                    or spent["committed"] + paid["reservedMicrousd"] > LIMIT_USD_MICROS
                ):
                    raise RuntimeError("Azure $1 or four-call ceiling would be exceeded")
            elif paid_request is not None:
                raise ValueError("Paid requests require the Azure provider")
            elif parent["input"]["provider"] == "ollama":
                experiment_id = run["checkpoint"].get("modelConfig", {}).get("inferenceExperimentId")
                if not experiment_id:
                    raise RuntimeError("Local inference requires a bounded inference experiment")
            if experiment_id is not None:
                spending.check_reservation(
                    conn, experiment_id, run["id"], paid["reservedMicrousd"] if paid else 0
                )
            usage = self.accounting(conn, run["id"])
            if usage["requests"] >= 30 or usage["spent"] + usage["pending"] + tokens > 100000:
                raise RuntimeError("Model budget exhausted")
            model_id = uuid.uuid4()
            conn.execute(
                "INSERT INTO model_calls(id,run_id,run_fence,task_id,task_fence,reserved,"
                "azure_budget_id,reserved_microusd,request_bound,experiment_id) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    model_id,
                    run["id"],
                    run["fence"],
                    task["id"],
                    task["fence"],
                    tokens,
                    budget_id,
                    paid["reservedMicrousd"] if paid else 0 if experiment_id else None,
                    Jsonb(paid) if paid else None,
                    experiment_id,
                ),
            )
            conn.execute(
                "INSERT INTO events(run_id,state,detail) VALUES(%s,'MODEL_RESERVED',%s)",
                (
                    run["id"],
                    Jsonb(
                        {
                            "request": str(model_id),
                            "task": task["id"],
                            "tokens": tokens,
                            **({"azureBudgetId": str(budget_id), **paid} if paid else {}),
                        }
                    ),
                ),
            )
            return model_id

    def complete_model(self, model_id, usage):
        if any(type(usage.get(key)) is not int or usage[key] < 0 for key in ("input", "output")):
            raise ValueError("Invalid model usage")
        with self.connect() as conn:
            prior = conn.execute("SELECT * FROM model_calls WHERE id=%s", (model_id,)).fetchone()
            if not prior:
                raise ValueError("Unknown model reservation")
            parent = conn.execute("SELECT * FROM runs WHERE id=%s FOR UPDATE", (prior["run_id"],)).fetchone()
            assert_compatible(parent)
            prior = conn.execute("SELECT * FROM model_calls WHERE id=%s FOR UPDATE", (model_id,)).fetchone()
            if prior["usage"] is not None:
                if prior["usage"] != usage:
                    raise ValueError("Model usage already recorded differently")
                return
            charged = None
            if prior["experiment_id"] is not None:
                spending.lock_experiment(conn, prior["experiment_id"])
                charged = 0
            if prior["azure_budget_id"]:
                from .azure_budget import charge

                policy = conn.execute(
                    "SELECT policy FROM azure_budgets WHERE id=%s FOR UPDATE", (prior["azure_budget_id"],)
                ).fetchone()["policy"]
                bound = prior["request_bound"]
                if (
                    usage.get("model") != policy["model"] + "-" + policy["version"]
                    or type(usage.get("reasoning", 0)) is not int
                    or not 0 <= usage.get("reasoning", 0) <= usage["output"]
                    or usage["input"] > bound["inputChargeBound"]
                    or usage["output"] > bound["outputChargeBound"]
                    or usage["input"] + usage["output"] > prior["reserved"]
                ):
                    raise ValueError("Azure usage or model identity exceeds the verified reservation")
                charged = charge(policy, usage["input"], usage["output"], usage.get("cached", 0))
                if charged > prior["reserved_microusd"]:
                    raise ValueError("Azure charge exceeds reservation; further inference forbidden")
            conn.execute(
                "UPDATE model_calls SET usage=%s,charged_microusd=%s WHERE id=%s",
                (Jsonb(usage), charged, model_id),
            )
            conn.execute(
                "INSERT INTO events(run_id,state,detail) VALUES(%s,'MODEL_USAGE',%s)",
                (
                    prior["run_id"],
                    Jsonb(
                        {
                            "request": str(model_id),
                            **usage,
                            **({"chargedMicrousd": charged} if charged is not None else {}),
                        }
                    ),
                ),
            )

    def reject_model(self, model_id, status_code):
        if status_code != 429:
            raise ValueError("Only definitive rate-limit rejections release reservations")
        with self.connect() as conn:
            prior = conn.execute("SELECT run_id FROM model_calls WHERE id=%s", (model_id,)).fetchone()
            if not prior:
                raise ValueError("Unknown model reservation")
            if conn.execute("SELECT azure_budget_id FROM model_calls WHERE id=%s", (model_id,)).fetchone()[
                "azure_budget_id"
            ]:
                raise ValueError("Azure unknown or rejected calls retain their full monetary reservation")
            parent = conn.execute("SELECT * FROM runs WHERE id=%s FOR UPDATE", (prior["run_id"],)).fetchone()
            assert_compatible(parent)
            row = conn.execute(
                "UPDATE model_calls SET rejected=true WHERE id=%s AND usage IS NULL RETURNING id",
                (model_id,),
            ).fetchone()
            if not row:
                raise ValueError("Completed model call cannot be rejected")
            conn.execute(
                "INSERT INTO events(run_id,state,detail) VALUES(%s,'MODEL_REJECTED',%s)",
                (prior["run_id"], Jsonb({"request": str(model_id), "statusCode": status_code})),
            )

    def enqueue(self, run, task_id, payload):
        row = self.one(
            "INSERT INTO tasks(run_id,id,state,run_fence,payload,attempts,fence) "
            f"SELECT id,%s,'QUEUED',fence,%s,0,0 FROM runs WHERE {OWN_RUN} AND id=%s AND fence=%s "
            "AND state IN ('EXECUTE','REPAIR') AND lease_until>now() AND NOT cancel_requested "
            "ON CONFLICT(run_id,id) DO UPDATE SET state='QUEUED',run_fence=EXCLUDED.run_fence, "
            "payload=EXCLUDED.payload,attempts=0,result=NULL,error=NULL,lease_until=NULL "
            "WHERE tasks.run_fence<>EXCLUDED.run_fence RETURNING id",
            (task_id, Jsonb(payload), run["id"], run["fence"]),
        )
        if not row:
            assert_compatible(self.get(run["id"]))
            current = self.task(run["id"], task_id)
            if not current or current["run_fence"] != run["fence"]:
                raise RuntimeError("Coordinator lease lost")

    def task(self, run_id, task_id, guard=None):
        return _read_with_retry(
            lambda: self.one("SELECT * FROM tasks WHERE run_id=%s AND id=%s", (run_id, task_id)), guard
        )

    def claim_task(self, run_id, owner, lease_ms=TASK_LEASE_MS):
        with self.connect() as conn:
            parent = conn.execute(
                f"SELECT * FROM runs WHERE {OWN_RUN} AND id=%s AND state IN ('EXECUTE','REPAIR') "
                "AND NOT cancel_requested AND lease_until>now() FOR UPDATE SKIP LOCKED",
                (run_id,),
            ).fetchone()
            if not parent:
                return None
            conn.execute(
                "UPDATE tasks SET state='FAILED',error='Task attempt budget exhausted' "
                "WHERE run_id=%s AND run_fence=%s AND state='RUNNING' "
                "AND lease_until<=now() AND attempts>=3",
                (run_id, parent["fence"]),
            )
            active = conn.execute(
                "SELECT count(*) AS count FROM tasks WHERE run_id=%s AND run_fence=%s "
                "AND state='RUNNING' AND lease_until>now()",
                (run_id, parent["fence"]),
            ).fetchone()["count"]
            if active >= (1 if parent["input"].get("configuration") == "A" else 2):
                return None
            task = conn.execute(
                "UPDATE tasks SET state='RUNNING',lease_owner=%s, "
                "lease_until=now()+(%s * interval '1 millisecond'), "
                "fence=fence+1,attempts=attempts+1 WHERE (run_id,id)=(SELECT run_id,id "
                "FROM tasks WHERE run_id=%s AND run_fence=%s AND attempts<3 "
                "AND (state='QUEUED' OR (state='RUNNING' AND lease_until<=now())) "
                "ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *",
                (owner, lease_ms, run_id, parent["fence"]),
            ).fetchone()
            if task:
                conn.execute(
                    "INSERT INTO events(run_id,state,detail) VALUES(%s,'TASK_CLAIMED',%s)",
                    (
                        run_id,
                        Jsonb(
                            {
                                "task": task["id"],
                                "worker": owner,
                                "fence": task["fence"],
                                "attempt": task["attempts"],
                            }
                        ),
                    ),
                )
            return task

    def heartbeat_task(self, task, lease_ms=TASK_LEASE_MS):
        row = self.one(
            "UPDATE tasks SET lease_until=now()+(%s * interval '1 millisecond') "
            "WHERE run_id=%s AND id=%s AND fence=%s AND lease_owner=%s "
            "AND state='RUNNING' AND lease_until>now() AND EXISTS(SELECT 1 FROM runs "
            f"WHERE {OWN_RUN} AND id=%s AND fence=%s AND state IN ('EXECUTE','REPAIR') "
            "AND lease_until>now() AND NOT cancel_requested) RETURNING id",
            (
                lease_ms,
                task["run_id"],
                task["id"],
                task["fence"],
                task["lease_owner"],
                task["run_id"],
                task["run_fence"],
            ),
        )
        if not row:
            raise RuntimeError("Task lease lost or cancelled")

    def finish_task(self, task, patch=None, error=None, provenance=None):
        if provenance is not None:
            from .scoped_edits import MODE, canonical_hash

            if (
                error is not None
                or not isinstance(provenance, dict)
                or provenance.get("mode") != MODE
                or not isinstance(patch, dict)
                or provenance.get("sourceHash") != patch.get("base_hash")
                or provenance.get("materializedPatchHash") != canonical_hash(patch)
            ):
                raise ValueError("Scoped provenance does not match the accepted proposal")
        with self.connect() as conn:
            parent = conn.execute(
                f"SELECT id FROM runs WHERE {OWN_RUN} AND id=%s AND fence=%s "
                "AND state IN ('EXECUTE','REPAIR') "
                "AND lease_until>now() AND NOT cancel_requested FOR UPDATE",
                (task["run_id"], task["run_fence"]),
            ).fetchone()
            if not parent:
                raise RuntimeError("Coordinator lease lost or cancelled")
            row = conn.execute(
                "UPDATE tasks SET state=%s,result=%s,error=%s,lease_until=NULL "
                "WHERE run_id=%s AND id=%s AND fence=%s AND lease_owner=%s "
                "AND run_fence=%s AND state='RUNNING' AND lease_until>now() RETURNING id",
                (
                    "FAILED" if error else "SUCCEEDED",
                    Jsonb(patch),
                    error,
                    task["run_id"],
                    task["id"],
                    task["fence"],
                    task["lease_owner"],
                    task["run_fence"],
                ),
            ).fetchone()
            if not row:
                raise RuntimeError("Task lease lost")
            if provenance is not None:
                conn.execute(
                    "INSERT INTO artifacts(run_id,name,value) VALUES(%s,%s,%s)",
                    (
                        task["run_id"],
                        f"expression-scope-{task['id']}-run-{task['run_fence']}-task-{task['fence']}",
                        Jsonb(provenance),
                    ),
                )
            conn.execute(
                "INSERT INTO events(run_id,state,detail) VALUES(%s,%s,%s)",
                (
                    task["run_id"],
                    "TASK_FAILED" if error else "TASK_SUCCEEDED",
                    Jsonb({"task": task["id"], "worker": task["lease_owner"], "fence": task["fence"]}),
                ),
            )
