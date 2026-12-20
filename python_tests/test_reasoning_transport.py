"""Real canonical accounting with an offline HTTP stub; never paid inference."""

import json

import httpx
import pytest
from test_azure_budget import prepared

from reposhift import azure_budget, reasoning
from reposhift.provider import ProviderFailure


@pytest.mark.parametrize("source_capabilities", [None, []])
@pytest.mark.parametrize("outcome", ["valid", "unknown_usage", "ambiguous", "transport"])
@pytest.mark.parametrize("decision_only", [False, True])
def test_reasoning_uses_canonical_reservation_and_conservative_failures(
    isolated_store, monkeypatch, outcome, decision_only, source_capabilities
):
    store = isolated_store
    policy, budget, run, task, _, _ = prepared(store)
    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
    monkeypatch.setattr(azure_budget, "verify_live_policy", lambda _policy: None)
    monkeypatch.setattr(azure_budget, "authentication_headers", lambda _policy: {})
    messages = [{"role": "system", "content": "offline accounting only"}]
    result = {"actions": [{"name": "list_capabilities", "arguments": {}}], "proposal": None}
    task["payload"]["decisionOnly"] = decision_only
    task["payload"]["sourceCapabilities"] = source_capabilities
    if decision_only:
        result = {
            "actions": [],
            "proposal": {
                "status": "unsupported",
                "source_snapshot": "a" * 64,
                "grounds": [
                    {
                        "reason": "capability-unavailable",
                        "capability_evidence_id": "ev1",
                    }
                ],
            },
        }
    wire_result = {"proposal": result["proposal"]} if decision_only else result
    calls = []

    def post(url, **kwargs):
        calls.append(kwargs["json"])
        schema = kwargs["json"]["tools"][0]["function"]["parameters"]
        assert ("SourceProposal" in schema["$defs"]) is (source_capabilities is None)
        fields = set(schema["properties"])
        assert fields == ({"proposal"} if decision_only else {"actions", "proposal"})
        assert store.azure_spending(budget["id"])["calls"] == 1
        assert store.azure_spending(budget["id"])["unknown_microusd"] == 431831
        if outcome == "transport":
            raise httpx.ReadTimeout("offline simulated interruption")
        payload = {
            "model": policy["model"] + "-" + policy["version"],
            "usage": {"prompt_tokens": 100, "completion_tokens": 100},
            "choices": [
                {
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": "competing instructions" if outcome == "ambiguous" else None,
                        "tool_calls": [
                            {
                                "type": "function",
                                "function": {"name": "reasoning_step", "arguments": json.dumps(wire_result)},
                            }
                        ],
                    },
                }
            ],
        }
        if outcome == "unknown_usage":
            payload.pop("usage")
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(azure_budget.httpx, "post", post)
    if outcome == "valid":
        assert reasoning.azure_reasoning_step(store, run, task, messages, lambda: None) == result
    else:
        with pytest.raises((ProviderFailure, ValueError)):
            reasoning.azure_reasoning_step(store, run, task, messages, lambda: None)
    totals = store.azure_spending(budget["id"])
    assert len(calls) == totals["calls"] == 1
    assert totals["unknown_microusd"] == (431831 if outcome in {"unknown_usage", "transport"} else 0)
    if outcome in {"valid", "ambiguous"}:
        assert totals["committed_microusd"] == 200
    artifacts = store.artifacts(run["id"])
    assert any(item["name"].startswith("reasoning-request-scope-") for item in artifacts)
    assert calls[0]["parallel_tool_calls"] is False
    assert calls[0]["max_completion_tokens"] == policy["maxOutputTokens"]
