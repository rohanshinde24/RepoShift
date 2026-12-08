"""Exercise planning recovery and admission against offline canonical-workflow doubles."""

import json
import threading
import uuid
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from reposhift import reasoning, workflow
from reposhift.core import digest
from reposhift.engine import ENGINE, PROTOCOL_VERSION
from reposhift.investigation import RepositorySession

IMPLEMENTATION = "offline-frozen-implementation"


@pytest.fixture(autouse=True)
def forbid_model_and_mutation_dispatch(monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("This offline workflow test must not invoke a provider or mutation code")

    monkeypatch.setattr(reasoning, "azure_reasoning_step", forbidden)
    monkeypatch.setattr(workflow, "propose", forbidden)


@pytest.fixture
def planning_run(tmp_path):
    (tmp_path / "client.py").write_text("# Offline synthetic repository\n")
    goal = "Investigate the compatibility boundary without modifying files."
    return {
        "id": uuid.uuid4(),
        "engine": ENGINE,
        "protocol_version": PROTOCOL_VERSION,
        "state": "QUEUED",
        "cancel_requested": False,
        "fence": 1,
        "checkpoint": {},
        "input": {
            "mode": "planning",
            "goal": goal,
            "path": str(tmp_path),
            "sourceSnapshot": RepositorySession(tmp_path).source_snapshot,
            "provider": "azure",
            "publish": False,
        },
    }


class PlanningStore:
    def __init__(self, run, monkeypatch):
        self.budget_id = str(uuid.uuid4())
        monkeypatch.setenv("REPOSHIFT_AZURE_BUDGET_ID", self.budget_id)
        self.assigned = run["id"]
        self.identity = {
            "sourceSnapshot": run["input"]["sourceSnapshot"],
            "objectiveSha256": digest(run["input"]["goal"]),
            "mode": "read-only-planning",
        }
        self.bindings = []
        self.task_reads = []
        self.tasks = {}
        self.enqueued = []
        self.transitions = []
        self.artifacts = {}
        self.saved_run = None
        self.interrupt_result_artifact = False

    def one(self, query, parameters):
        if "azure_budgets" in query:
            assert parameters == (self.budget_id,)
            return {"run_id": self.assigned}
        if "inference_experiments" in query:
            return {"input_identity": deepcopy(self.identity)}
        pytest.fail(f"Unexpected offline store lookup: {query}")

    def bind_azure_budget(self, budget, run_id):
        self.bindings.append((budget, run_id))
        return {"policy": "offline fixture only"}

    def inference_deadline_seconds(self, _run):
        return 100

    def task(self, _run, task_id, guard=None):
        if guard is not None:
            guard()
        self.task_reads.append(task_id)
        return self.tasks.get(task_id)

    def enqueue(self, run, task_id, payload):
        assert task_id not in self.tasks
        assert payload["kind"] == "read-only-reasoning"
        assert (
            payload["sourceCapabilities"]
            == json.loads(payload["messages"][-1]["content"])["sourceCapabilities"]
        )
        assert payload["decisionOnly"] == json.loads(payload["messages"][-1]["content"])["decisionRequired"]
        self.enqueued.append(task_id)
        self.tasks[task_id] = {
            "run_fence": run["fence"],
            "state": "QUEUED",
            "result": None,
            "payload": deepcopy(payload),
        }

    def artifact(self, _run, name, value):
        if name == "planning-result" and self.interrupt_result_artifact:
            raise InterruptedError("Simulated crash before the planning result artifact write")
        self.artifacts[name] = deepcopy(value)

    def save(self, run, state):
        run["state"] = state
        self.saved_run = deepcopy(run)


def execute(store, run, pool=None):
    def transition(state):
        store.transitions.append(state)
        store.save(run, state)

    def no_dispatch():
        pytest.fail("Unexpected worker dispatch while handling a recovered or unauthorized plan")

    reasoning.execute_planning(
        store,
        run,
        lambda: None,
        transition,
        IMPLEMENTATION,
        pool or SimpleNamespace(check=no_dispatch),
    )


def test_recovers_durable_final_checkpoint_and_artifact_without_resending(planning_run, monkeypatch):
    store = PlanningStore(planning_run, monkeypatch)
    store.interrupt_result_artifact = True
    dispatched = []

    def scripted_worker():
        task_id = store.enqueued[-1]
        task = store.tasks[task_id]
        assert task["state"] == "QUEUED"
        dispatched.append(task_id)
        request = json.loads(task["payload"]["messages"][-1]["content"])
        if task_id == "planning-0":
            step = {
                "actions": [
                    {
                        "name": "inspect_capability",
                        "arguments": {"capability_id": "java-guava-standard-charsets"},
                    }
                ],
                "proposal": None,
            }
        else:
            evidence = next(
                item["toolResult"]
                for item in request["trajectory"]
                if "toolResult" in item
                and item["toolResult"]["tool"] == "inspect_capability"
                and item["toolResult"]["data"]["id"] == "java-guava-standard-charsets"
            )
            step = {
                "actions": [],
                "proposal": {
                    "status": "unsupported",
                    "source_snapshot": request["sourceSnapshot"],
                    "grounds": [
                        {
                            "reason": "capability-unavailable",
                            "capability_evidence_id": evidence["evidenceId"],
                        }
                    ],
                },
            }
        task.update(state="SUCCEEDED", result=step)

    with pytest.raises(InterruptedError, match="before the planning result artifact"):
        execute(store, planning_run, SimpleNamespace(check=scripted_worker))
    checkpoint = deepcopy(store.saved_run["checkpoint"])
    assert checkpoint["planningResult"]["status"] == "abstained"
    assert len(checkpoint["reasoning"]["steps"]) == 2
    assert "planning-result" not in store.artifacts
    assert store.saved_run["state"] == "EXECUTE"
    assert dispatched == ["planning-0", "planning-1"]

    store.interrupt_result_artifact = False
    resumed = deepcopy(store.saved_run)
    resumed["fence"] += 1
    task_reads = list(store.task_reads)
    execute(store, resumed)

    assert store.saved_run["state"] == "COMPLETE" and store.transitions[-1] == "COMPLETE"
    assert resumed["checkpoint"] == checkpoint
    assert store.artifacts["planning-result"] == checkpoint["planningResult"]
    assert store.enqueued == dispatched == ["planning-0", "planning-1"]
    assert store.task_reads == task_reads


@pytest.mark.parametrize("assigned_to_other_run", [False, True])
def test_unbound_or_foreign_azure_budget_cannot_be_adopted(planning_run, monkeypatch, assigned_to_other_run):
    store = PlanningStore(planning_run, monkeypatch)
    store.assigned = uuid.uuid4() if assigned_to_other_run else None
    with pytest.raises(ValueError, match="prebound to this exact run"):
        execute(store, planning_run)
    assert store.bindings == store.task_reads == store.enqueued == store.transitions == []
    assert store.artifacts == {}


def test_changed_source_after_authorized_submission_prevents_any_new_task(planning_run, monkeypatch):
    store = PlanningStore(planning_run, monkeypatch)
    (Path(planning_run["input"]["path"]) / "client.py").write_text("# Changed after authorization\n")
    with pytest.raises(ValueError, match="source changed since authorized submission"):
        execute(store, planning_run)
    assert store.task_reads == store.enqueued == store.transitions == []


@pytest.mark.parametrize(
    "field,value",
    [("sourceSnapshot", "b" * 64), ("objectiveSha256", "c" * 64), ("mode", "different-experiment")],
)
def test_experiment_must_authorize_source_objective_and_mode(planning_run, monkeypatch, field, value):
    store = PlanningStore(planning_run, monkeypatch)
    store.identity[field] = value
    with pytest.raises(ValueError, match="authorize this exact source and objective"):
        execute(store, planning_run)
    assert store.task_reads == store.enqueued == store.transitions == []


@pytest.mark.parametrize("state", ["QUEUED", "RUNNING", "FAILED"])
def test_existing_interrupted_task_prevents_repeat_dispatch(planning_run, monkeypatch, state):
    store = PlanningStore(planning_run, monkeypatch)
    planning_run["fence"] += 1
    old = {"state": state, "run_fence": planning_run["fence"] - 1, "result": None}
    store.tasks["planning-0"] = deepcopy(old)
    with pytest.raises(RuntimeError, match="Interrupted reasoning call.*no automatic repeat"):
        execute(store, planning_run)
    assert store.tasks == {"planning-0": old}
    assert store.task_reads == ["planning-0"] and store.enqueued == []


@pytest.mark.parametrize(
    "kind,attempts,diagnostic",
    [
        ("read-only-reasoning", 2, "never blindly retried"),
        ("migration", 1, "cannot dispatch mutation tasks"),
    ],
)
def test_canonical_worker_refuses_repeated_reasoning_or_mutation_task(
    planning_run, monkeypatch, kind, attempts, diagnostic
):
    run = {**planning_run, "state": "EXECUTE"}
    task = {"id": "planning-0", "attempts": attempts, "payload": {"kind": kind, "messages": []}}
    stop = threading.Event()
    rejected = []

    def finish(claimed, patch, error=None):
        rejected.append((claimed, patch, error))
        stop.set()

    store = SimpleNamespace(
        get=lambda _run_id: run,
        claim_task=lambda _id, _owner: task,
        finish_task=finish,
    )
    monkeypatch.setattr(workflow, "Store", lambda: store)
    monkeypatch.setattr(workflow, "_task_heartbeat", lambda *_args: None)
    workflow.task_worker(run["id"], stop)
    assert len(rejected) == 1
    claimed, patch, error = rejected[0]
    assert claimed == task and patch is None and diagnostic in error


def test_denied_tool_attempts_remain_spent_after_coordinator_recovery(planning_run, monkeypatch):
    store = PlanningStore(planning_run, monkeypatch)
    session = reasoning.ReasoningSession(planning_run["input"]["path"], planning_run["input"]["goal"])
    session.bootstrap()
    initial_tool_calls = session.tool_calls
    session.request()

    def missing_batch(start):
        return {
            "actions": [
                {"name": "read_manifest", "arguments": {"path": f"missing-{n}.txt"}}
                for n in range(start, start + 8)
            ],
            "proposal": None,
        }

    step = missing_batch(0)
    session.accept(step)
    assert session.tool_calls == initial_tool_calls + 8
    planning_run["checkpoint"]["reasoning"] = {
        "sourceSnapshot": session.repository.source_snapshot,
        "steps": [step],
        "trace": deepcopy(session.trace),
        "toolCalls": session.tool_calls,
    }
    original = RepositorySession.execute
    new_reads = []

    def counted(repository, name, arguments=None):
        new_reads.append(name)
        return original(repository, name, arguments)

    monkeypatch.setattr(RepositorySession, "execute", counted)

    def worker():
        store.tasks[store.enqueued[-1]].update(state="SUCCEEDED", result=missing_batch(8))

    with pytest.raises(ValueError, match="tool-call budget"):
        execute(store, planning_run, SimpleNamespace(check=worker))
    assert len(new_reads) == 16 - (initial_tool_calls + 8)


def test_host_valid_plan_has_bound_preview_and_blocked_preparation_on_completion_and_recovery(
    planning_run, monkeypatch
):
    root = Path(planning_run["input"]["path"])
    (root / "client.py").write_text(
        "from urllib3.util.retry import Retry\npolicy = Retry(method_whitelist={'GET'})\n"
    )
    (root / "requirements.txt").write_text("requests==2.26.0\nurllib3\n")
    planning_run["input"]["sourceSnapshot"] = RepositorySession(root).source_snapshot
    planning_run["input"]["dependencyPolicy"] = "allow-range-change"
    store = PlanningStore(planning_run, monkeypatch)
    store.identity["dependencyPolicy"] = "allow-range-change"

    def scripted_worker():
        task = store.tasks[store.enqueued[-1]]
        payload = json.loads(task["payload"]["messages"][-1]["content"])
        observations = [entry["toolResult"] for entry in payload["trajectory"] if "toolResult" in entry]
        if len(store.enqueued) == 1:
            step = {
                "actions": [
                    {
                        "name": "find_dependency_usages",
                        "arguments": {"dependency": "urllib3", "symbol": "Retry"},
                    }
                ],
                "proposal": None,
            }
        else:
            evidence = [
                entry["evidenceId"]
                for entry in observations
                if entry["tool"] in {"find_dependency_usages", "read_manifest"}
                or (
                    entry["tool"] == "inspect_capability"
                    and entry["data"]["id"] == "urllib3-retry-upgrade-v2"
                )
            ]
            step = {
                "actions": [],
                "proposal": {
                    "status": "proposed",
                    "source_snapshot": payload["sourceSnapshot"],
                    "capability_id": "urllib3-retry-upgrade-v2",
                    "source_paths": ["client.py"],
                    "dependency_paths": ["requirements.txt"],
                    "evidence_ids": evidence,
                    "claims": [],
                    "uncertainties": ["Application behavior remains unverified."],
                },
            }
        task.update(state="SUCCEEDED", result=step)

    execute(store, planning_run, SimpleNamespace(check=scripted_worker))
    assert planning_run["state"] == "COMPLETE"
    original = deepcopy(store.artifacts)
    prepared = original["execution-preparation"]
    assert prepared["binding"]["planHash"] == original["planning-result"]["planHash"]
    assert prepared["environment"]["status"] == "blocked"
    assert "Requests constraint excludes pinned Requests" in prepared["environment"]["reason"]
    assert prepared["verificationContract"]["completedChecks"] == []
    assert prepared["applicationVerified"] is prepared["executionAuthorized"] is False
    assert sorted(edit["path"] for edit in prepared["preview"]["edits"]) == ["client.py", "requirements.txt"]
    assert "method_whitelist" in (root / "client.py").read_text()
    execute(store, planning_run)
    assert store.artifacts == original and len(store.enqueued) == 2
