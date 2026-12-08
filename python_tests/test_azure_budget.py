"""Offline monetary, concurrency, provider and scope controls. No Azure calls."""

import copy
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from test_scoped_edits import Accounting, inputs, proposal

from reposhift.azure_budget import (
    CONTEXT_TOKENS,
    MAX_OUTPUT,
    METER_SKUS,
    charge,
    request_reservation,
    tool_schema,
)
from reposhift.provider import ProviderFailure, propose
from reposhift.scoped_edits import MODE, ScopedProposal
from reposhift.spending import create_experiment, create_grant


def experiment_for(store):
    grant = create_grant(store, str(uuid.uuid4()), uuid.uuid4().hex * 2)
    return create_experiment(store, grant["id"], str(uuid.uuid4()), "Offline accounting control", {})


def policy():
    return {
        "endpoint": "https://test-budget.openai.azure.com",
        "deployment": "bounded-code",
        "account": "test-budget",
        "resourceGroup": "test-rg",
        "model": "gpt-4.1-mini",
        "version": "2025-04-14",
        "sku": "GlobalStandard",
        "region": "swedencentral",
        "verifiedAt": datetime.now(timezone.utc).isoformat(),
        "maxOutputTokens": MAX_OUTPUT,
        "contextTokens": CONTEXT_TOKENS,
        "meters": {
            k: {
                "meterId": str(uuid.uuid4()),
                "skuName": name,
                "retailPrice": price,
                "currencyCode": "USD",
                "armRegionName": "swedencentral",
                "unitOfMeasure": "1K",
                "tierMinimumUnits": 0,
                "type": "Consumption",
                "effectiveStartDate": "2025-04-01T00:00:00Z",
            }
            for (k, name), price in zip(METER_SKUS.items(), [0.0004, 0.0001, 0.0016], strict=True)
        },
    }


def body(p):
    return {
        "model": p["deployment"],
        "messages": [{"role": "user", "content": "repair 🧭"}],
        "tools": [],
        "tool_choice": {"type": "function", "function": {"name": "propose_patch"}},
        "parallel_tool_calls": False,
        "max_completion_tokens": MAX_OUTPUT,
    }


def usage(**changes):
    return {
        "input": 100,
        "output": 100,
        "cached": 10,
        "reasoning": 30,
        "model": "gpt-4.1-mini-2025-04-14",
        "requestId": "offline",
        **changes,
    }


def prepared(store, experiment=None):
    p = policy()
    experiment = experiment or experiment_for(store)
    budget = store.create_azure_budget(str(uuid.uuid4()), p, experiment["id"])
    row = store.submit({"recipe": "fdir-fs-promises", "provider": "azure"}, str(uuid.uuid4()))
    run = store.claim("budget-test", row["id"])
    store.bind_azure_budget(budget["id"], run["id"])
    run["checkpoint"]["modelConfig"] = {"azureBudgetId": str(budget["id"]), "azurePolicy": p}
    store.save(run, "EXECUTE")
    store.enqueue(run, "scope", {})
    task = store.claim_task(run["id"], "worker")
    request = body(p)
    bound = request_reservation(p, request)
    return p, budget, run, task, request, bound


def test_full_context_financial_bound_and_complete_request_token_bound():
    p = policy()
    request = body(p)
    bound = request_reservation(p, request)
    assert bound["reservedMicrousd"] == 431831
    assert bound["inputChargeBound"] == CONTEXT_TOKENS
    assert bound["outputChargeBound"] == MAX_OUTPUT
    request["tools"] = [{"largeSchema": "tool" * 500}]
    assert request_reservation(p, request)["tokenBound"] > bound["tokenBound"]
    assert charge(p, 100, 100, 10) == 197
    assert charge(p, 1, 0) == 1  # Round up, never float-round below actual cost.
    with pytest.raises(ValueError):
        charge(p, 1, 1, 2)
    with pytest.raises(ValueError):
        charge(p, True, 1)


def test_azure_wire_schema_keeps_host_constraints_unchanged():
    original = {"type": "array", "maxItems": 1, "items": {"type": "string", "maxLength": 64000}}
    assert tool_schema(original) == {"type": "array", "items": {"type": "string"}}
    assert original["maxItems"] == 1
    assert original["items"]["maxLength"] == 64000


@pytest.mark.parametrize(
    "change",
    [
        "expired",
        "future",
        "provisioned",
        "missing-meter",
        "free-price",
        "currency",
        "endpoint",
        "model",
        "output",
        "multimodal",
        "too-large",
    ],
)
def test_unreliable_billing_or_unbounded_requests_fail_closed(change):
    p = policy()
    request = body(p)
    if change == "expired":
        p["verifiedAt"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    if change == "future":
        p["verifiedAt"] = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    if change == "provisioned":
        p["sku"] = "ProvisionedManaged"
    if change == "missing-meter":
        del p["meters"]["cached"]
    if change == "free-price":
        p["meters"]["input"]["retailPrice"] = 0
    if change == "currency":
        p["meters"]["input"]["currencyCode"] = "EUR"
    if change == "endpoint":
        p["endpoint"] = "https://untrusted.example"
    if change == "model":
        p["model"] = "unknown"
    if change == "output":
        request["max_completion_tokens"] = 8001
    if change == "multimodal":
        request["messages"][0]["content"] = [{"type": "image_url"}]
    if change == "too-large":
        request["messages"][0]["content"] = "x" * 60000
    with pytest.raises(ValueError):
        request_reservation(p, request)


def test_authorization_cannot_reset_or_move_to_a_second_run(isolated_store):
    store = isolated_store
    p, budget, run, task, *_ = prepared(store)
    assert store.create_azure_budget(budget["authorization_key"], p)["id"] == budget["id"]
    other = store.submit({"recipe": "sdk-options", "provider": "azure"}, str(uuid.uuid4()))
    with pytest.raises(ValueError, match="already bound"):
        store.bind_azure_budget(budget["id"], other["id"])
    changed = copy.deepcopy(p)
    changed["maxOutputTokens"] = 7999
    with pytest.raises(ValueError):
        store.create_azure_budget(budget["authorization_key"], changed)
    with pytest.raises(RuntimeError, match="spend authorization"):
        store.reserve_model(run, task, 100)


def test_four_call_ceiling_reconciliation_and_immutable_usage(isolated_store):
    store = isolated_store
    p, budget, run, task, request, bound = prepared(store)
    for _ in range(4):
        rid = store.reserve_model(run, task, bound["tokenBound"], paid_request=request)
        store.complete_model(rid, usage())
        store.complete_model(rid, usage())
        with pytest.raises(ValueError, match="already recorded"):
            store.complete_model(rid, usage(output=101))
    spent = store.azure_spending(budget["id"])
    assert spent == {"calls": 4, "committed_microusd": 788, "unknown_microusd": 0}
    with pytest.raises(RuntimeError, match="four-call"):
        store.reserve_model(run, task, bound["tokenBound"], paid_request=request)


def test_unknown_and_429_requests_keep_full_reservation_under_concurrency(isolated_store):
    store = isolated_store
    _, budget, run, task, request, bound = prepared(store)

    def reserve(_):
        try:
            return store.reserve_model(run, task, bound["tokenBound"], paid_request=request)
        except RuntimeError:
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(reserve, range(3)))
    accepted = [r for r in results if r]
    assert len(accepted) == 2
    assert store.azure_spending(budget["id"]) == {
        "calls": 2,
        "committed_microusd": 863662,
        "unknown_microusd": 863662,
    }
    with pytest.raises(ValueError, match="retain"):
        store.reject_model(accepted[0], 429)
    assert store.azure_spending(budget["id"])["committed_microusd"] <= 1000000


@pytest.mark.parametrize("changes", [{"input": True}, {"cached": 101}, {"output": 8001}, {"model": "wrong"}])
def test_bad_usage_cannot_refund_an_unknown_reservation(isolated_store, changes):
    store = isolated_store
    _, budget, run, task, request, bound = prepared(store)
    rid = store.reserve_model(run, task, bound["tokenBound"], paid_request=request)
    with pytest.raises(ValueError):
        store.complete_model(rid, usage(**changes))
    assert store.azure_spending(budget["id"])["unknown_microusd"] == 431831


def test_cancelled_or_expired_task_cannot_reserve_money(isolated_store):
    store = isolated_store
    _, budget, run, task, request, bound = prepared(store)
    store.cancel(run["id"])
    with pytest.raises(RuntimeError):
        store.reserve_model(run, task, bound["tokenBound"], paid_request=request)
    assert store.azure_spending(budget["id"])["calls"] == 0


@pytest.mark.parametrize("failure", [None, 429, 500, "timeout", "missing-usage", "bad-patch"])
def test_azure_provider_is_scoped_and_never_retries_without_accounting(monkeypatch, failure):
    run, task = inputs()
    run["input"]["provider"] = "azure"
    p = policy()
    run["checkpoint"]["modelConfig"].update(azureBudgetId=str(uuid.uuid4()), azurePolicy=p)
    scope, answer = proposal()
    posted = []

    class PaidAccounting(Accounting):
        def reserve_model(self, _run, _task, tokens, paid_request=None):
            assert tokens == request_reservation(p, paid_request)["tokenBound"]
            self.reservations.append(paid_request)
            return "reservation"

        def complete_model(self, _reservation, result):
            self.usage.append(result)

    accounting = PaidAccounting()
    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
    monkeypatch.setattr("reposhift.azure_budget.verify_live_policy", lambda _: None)
    monkeypatch.setattr(
        "reposhift.azure_budget.authentication_headers", lambda _: {"Authorization": "SECRET"}
    )

    def response(_url, **kwargs):
        posted.append(kwargs["json"])
        assert kwargs["json"]["tools"][0]["function"]["parameters"] == tool_schema(scope.schema())
        assert kwargs["timeout"] == 60  # Retain the previous Azure per-request timeout.
        if failure == "timeout":
            raise httpx.ReadTimeout("SECRET")
        if isinstance(failure, int):
            return httpx.Response(failure, json={"private": "SECRET"})
        data = {
            "model": "gpt-4.1-mini-2025-04-14",
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 20,
                "completion_tokens_details": {"reasoning_tokens": 5},
            },
            "choices": [
                {
                    "finish_reason": "tool_calls",
                    "message": {
                        "tool_calls": [
                            {
                                "type": "function",
                                "function": {
                                    "name": "propose_patch",
                                    "arguments": json.dumps({} if failure == "bad-patch" else answer),
                                },
                            }
                        ]
                    },
                }
            ],
        }
        if failure == "missing-usage":
            del data["usage"]
        return httpx.Response(200, json=data)

    monkeypatch.setattr(httpx, "post", response)
    if failure:
        with pytest.raises(ProviderFailure) as caught:
            propose(accounting, run, task)
        assert "SECRET" not in str(caught.value)
    else:
        result = propose(accounting, run, task)
        assert isinstance(result, ScopedProposal) and result.provenance["mode"] == MODE
        assert result.provenance["provider"] == "azure"
    assert len(posted) == len(accounting.reservations) == 1
    assert len(accounting.usage) == int(failure in (None, "bad-patch"))


def test_live_identity_and_prices_are_checked_without_inference(monkeypatch):
    from reposhift.azure_budget import verify_live_policy

    p = policy()
    live = {
        "sku": {"name": "GlobalStandard"},
        "properties": {
            "model": {"name": p["model"], "version": p["version"], "format": "OpenAI"},
            "provisioningState": "Succeeded",
            "versionUpgradeOption": "NoAutoUpgrade",
        },
    }
    monkeypatch.setattr("reposhift.azure_budget.az_json", lambda *_: live)
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *_a, **_k: httpx.Response(
            200,
            json={
                "Items": list(p["meters"].values()),
                "NextPageLink": None,
            },
            request=httpx.Request("GET", "https://prices.azure.com/api/retail/prices"),
        ),
    )
    verify_live_policy(p)
    live["properties"]["versionUpgradeOption"] = "OnceNewDefaultVersionAvailable"
    with pytest.raises(ValueError, match="identity"):
        verify_live_policy(p)
    live["properties"]["versionUpgradeOption"] = "NoAutoUpgrade"
    changed = copy.deepcopy(list(p["meters"].values()))
    changed[0]["retailPrice"] *= 2
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *_a, **_k: httpx.Response(
            200,
            json={"Items": changed},
            request=httpx.Request("GET", "https://prices.azure.com/api/retail/prices"),
        ),
    )
    with pytest.raises(ValueError, match="prices changed"):
        verify_live_policy(p)


def test_credentials_remain_in_memory_and_outside_policy(monkeypatch):
    from reposhift.azure_budget import authentication_headers

    p = policy()
    original = copy.deepcopy(p)
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        "reposhift.azure_budget.az_json",
        lambda *args: (
            {"accessToken": "PRIVATE_BEARER"} if args[1] == "get-access-token" else {"id": str(uuid.uuid4())}
        ),
    )

    def key_response(url, **kwargs):
        assert url.startswith("https://management.azure.com/") and "/listKeys?" in url
        assert kwargs["headers"] == {"Authorization": "Bearer PRIVATE_BEARER"}
        return httpx.Response(200, json={"key1": "PRIVATE_KEY"})

    monkeypatch.setattr(httpx, "post", key_response)
    assert authentication_headers(p) == {"api-key": "PRIVATE_KEY"}
    assert p == original and "PRIVATE" not in json.dumps(p)


def test_expired_task_and_concurrent_different_usage_cannot_corrupt_ledger(isolated_store):
    store = isolated_store
    _, budget, run, task, request, bound = prepared(store)
    rid = store.reserve_model(run, task, bound["tokenBound"], paid_request=request)

    def reconcile(amount):
        try:
            store.complete_model(rid, usage(output=amount))
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        accepted = list(pool.map(reconcile, [100, 200]))
    assert sum(accepted) == 1
    assert store.azure_spending(budget["id"])["committed_microusd"] in (197, 357)
    store.one(
        "UPDATE tasks SET lease_until=now()-interval '1 second' WHERE run_id=%s RETURNING id", (run["id"],)
    )
    with pytest.raises(RuntimeError, match="Task lease"):
        store.reserve_model(run, task, bound["tokenBound"], paid_request=request)
    assert store.azure_spending(budget["id"])["calls"] == 1


@pytest.mark.parametrize("review", ["missing", "wrong-tree", "approved"])
def test_azure_publication_requires_review_of_exact_verified_tree(monkeypatch, isolated_store, review):
    from reposhift.core import ROOT, snapshot, tree
    from reposhift.scoped_edits import policy_hash
    from reposhift.workflow import execute, implementation_identity

    store = isolated_store
    p, _budget, run, _task, _request, _bound = prepared(store)
    config = run["checkpoint"]["modelConfig"]
    config.update(model=p["deployment"], editMode=MODE, editScopePolicyHash=policy_hash("fdir-fs-promises"))
    run["checkpoint"].update(
        verification={"passed": True},
        publication={"targetTree": "b" * 40},
        implementationHash=implementation_identity(),
        profileHash=snapshot(tree(ROOT / "profiles/fdir-fs-promises")),
    )
    if review != "missing":
        run["checkpoint"]["publicationReview"] = {
            "runId": str(run["id"]),
            "targetTree": ("b" if review == "approved" else "c") * 40,
            "implementationHash": run["checkpoint"]["implementationHash"],
            "profileHash": run["checkpoint"]["profileHash"],
            "decision": "approved",
        }
    store.save(run, "PUBLISH")
    called = []

    def publish(*_args, **_kwargs):
        called.append(True)
        return {"url": "https://github.com/operator/demo/pull/1", "head": "d" * 40}

    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
    monkeypatch.setattr("reposhift.github.publish", publish)
    result = execute(store, run)
    assert result["state"] == ("COMPLETE" if review == "approved" else "PUBLISH"), result["error"]
    assert len(called) == int(review == "approved")
    assert result["checkpoint"]["requests"] == 0


def test_offline_azure_workflow_reaches_verified_manual_review_hold(monkeypatch, isolated_store):
    """A test-oracle transport, not an autonomous model result or paid attempt."""
    import threading

    from reposhift.core import ROOT, recipe, tree
    from reposhift.scoped_edits import ExpressionScope
    from reposhift.workflow import execute, task_worker

    class ThreadWorkers:
        def __init__(self, run_id, count):
            assert count == 1
            self.stop = threading.Event()
            self.thread = threading.Thread(target=task_worker, args=(run_id, self.stop), daemon=True)
            self.thread.start()

        def check(self):
            assert self.thread.is_alive()

        def close(self):
            self.stop.set()
            self.thread.join(timeout=5)
            assert not self.thread.is_alive()

    p = policy()
    store = isolated_store
    budget = store.create_azure_budget(str(uuid.uuid4()), p, experiment_for(store)["id"])
    manifest = recipe("fdir-fs-promises")
    oracle = ExpressionScope(
        manifest["id"], tree(ROOT / "profiles/fdir-fs-promises/reference"), manifest["allowedFiles"]
    )
    expressions = {t["path"]: t["expression"] for t in oracle.scope["targets"]}
    calls = []

    def transport(_url, **kwargs):
        request = kwargs["json"]
        prompt = json.loads(request["messages"][1]["content"])
        answer = {
            "base_hash": prompt["base_hash"],
            "scope_hash": prompt["editScope"]["scope_hash"],
            "edits": [
                {
                    "path": t["path"],
                    "symbol": t["symbol"],
                    "expected_hash": t["expressionHash"],
                    "content": expressions[t["path"]],
                }
                for t in prompt["editScope"]["targets"]
            ],
        }
        calls.append(answer)
        return httpx.Response(
            200,
            json={
                "model": "gpt-4.1-mini-2025-04-14",
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
                "choices": [
                    {
                        "finish_reason": "stop",  # Match the retained Azure completion envelope.
                        "message": {
                            "tool_calls": [
                                {
                                    "type": "function",
                                    "function": {"name": "propose_patch", "arguments": json.dumps(answer)},
                                }
                            ]
                        },
                    }
                ],
            },
        )

    def forbidden_publication(*_args, **_kwargs):
        pytest.fail("Unreviewed offline control reached publication")

    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
    monkeypatch.setenv("REPOSHIFT_AZURE_BUDGET_ID", str(budget["id"]))
    monkeypatch.setenv("REPOSHIFT_GITHUB_REPOSITORY", "operator/offline-control")
    monkeypatch.setenv("GITHUB_TOKEN", "offline-test-token-never-used")
    monkeypatch.setattr("reposhift.workflow.WorkerPool", ThreadWorkers)
    monkeypatch.setattr("reposhift.azure_budget.verify_live_policy", lambda _: None)
    monkeypatch.setattr("reposhift.azure_budget.authentication_headers", lambda _: {})
    monkeypatch.setattr(httpx, "post", transport)
    monkeypatch.setattr("reposhift.github.publish", forbidden_publication)
    submitted = store.submit(
        {
            "recipe": manifest["id"],
            "provider": "azure",
            "publish": True,
            "repository": manifest["source"]["repository"],
            "baseRef": manifest["source"]["commit"],
        },
        str(uuid.uuid4()),
    )
    store.bind_azure_budget(budget["id"], submitted["id"])
    result = execute(store, store.claim("offline-budgeted-control", submitted["id"]))
    assert result["state"] == "PUBLISH", result["error"]
    assert result["checkpoint"]["verification"]["passed"]
    assert result["checkpoint"]["requests"] == len(calls) == 2
    assert result["checkpoint"]["azureSpending"]["committed_microusd"] == 72
    assert result["checkpoint"]["azureSpending"]["unknown_microusd"] == 0
    assert "Manual review" in result["error"]
