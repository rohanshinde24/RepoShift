"""Pure checks for the two pinned Azure billing policies. No Azure transport."""

from copy import deepcopy

import httpx
import pytest
from test_azure_budget import body, policy

from reposhift import azure_budget

GPT4O_METERS = {
    "input": ("gpt 4o 1120 Inp regnl", "0c339091-b284-5258-86cf-d4a2d7b52202", 0.003025),
    "cached": ("gpt 4o 1120 cached Inp regnl", "b36522a5-1c6d-5fea-8fee-8b1bc6c0ed50", 0.001513),
    "output": ("gpt 4o 1120 Outp regnl", "9e8b331f-dbf4-5b41-84ac-4e1d352e1791", 0.0121),
}


def comparison_policy():
    value = policy()
    value.update(
        deployment="reposhift-comparison",
        model="gpt-4o",
        version="2024-11-20",
        sku="Standard",
        contextTokens=128_000,
    )
    for kind, (sku, meter_id, price) in GPT4O_METERS.items():
        value["meters"][kind].update(
            skuName=sku,
            meterId=meter_id,
            retailPrice=price,
            effectiveStartDate="2024-12-01T00:00:00Z",
        )
    return value


@pytest.mark.parametrize(
    "authorization,input_bound,microusd,usage_price",
    [(policy, 1_047_576, 431_831, 197), (comparison_policy, 128_000, 484_000, 1498)],
)
def test_each_model_has_a_distinct_full_context_monetary_reservation(
    authorization, input_bound, microusd, usage_price
):
    p = authorization()
    request = body(p)
    bound = azure_budget.request_reservation(p, request)
    assert bound["reservedMicrousd"] == microusd
    assert bound["inputChargeBound"] == input_bound
    assert bound["outputChargeBound"] == 8000
    assert azure_budget.charge(p, input_bound, 8000) == microusd
    assert azure_budget.charge(p, 100, 100, 10) == usage_price
    request["messages"][0]["content"] *= 10
    longer = azure_budget.request_reservation(p, request)
    assert longer["tokenBound"] > bound["tokenBound"]
    assert longer["reservedMicrousd"] == microusd
    request["reasoning_effort"] = "medium"
    with pytest.raises(ValueError, match="Unsupported billable request"):
        azure_budget.request_reservation(p, request)


@pytest.mark.parametrize(
    "change",
    [
        {"model": "gpt-5.1"},
        {"version": "2024-08-06"},
        {"sku": "GlobalStandard"},
        {"sku": "ProvisionedManaged"},
        {"region": "eastus"},
        {"contextTokens": 127_999},
        {"maxOutputTokens": 8_001},
    ],
)
def test_gpt4o_refuses_an_unpinned_model_envelope(change):
    p = {**comparison_policy(), **change}
    with pytest.raises(ValueError, match="Unsupported Azure billing/model policy"):
        azure_budget.request_reservation(p, body(p))


@pytest.mark.parametrize(
    "change",
    [
        {"unitOfMeasure": "1M"},
        {"skuName": "gpt 4o 1120 Inp glbl"},
        {"meterId": "a103f0fa-a153-4791-aa0e-b54efeb537f7"},
        {"retailPrice": 0.0001},
    ],
)
def test_gpt4o_refuses_a_different_or_misunitized_regional_meter(change):
    p = comparison_policy()
    p["meters"]["input"].update(change)
    with pytest.raises(ValueError, match="meter"):
        azure_budget.request_reservation(p, body(p))


def test_gpt4o_rechecks_deployment_region_and_native_pricing_before_dispatch(monkeypatch):
    p = comparison_policy()
    deployment = {
        "sku": {"name": "Standard"},
        "properties": {
            "model": {"name": "gpt-4o", "version": "2024-11-20", "format": "OpenAI"},
            "provisioningState": "Succeeded",
            "versionUpgradeOption": "NoAutoUpgrade",
        },
    }
    account = {"location": "swedencentral"}
    prices = deepcopy(list(p["meters"].values()))
    calls = []

    def control_plane(*args):
        calls.append(args)
        assert p["account"] in args and p["resourceGroup"] in args
        return deployment if "deployment" in args else account

    def catalog(url, *, params, timeout):
        calls.append((url, params["$filter"]))
        assert "swedencentral" in params["$filter"]
        assert all(item["meterId"] in params["$filter"] for item in prices)
        assert params["currencyCode"] == "USD" and timeout == 30
        return httpx.Response(200, json={"Items": prices}, request=httpx.Request("GET", url))

    monkeypatch.setattr(azure_budget, "az_json", control_plane)
    monkeypatch.setattr(azure_budget.httpx, "get", catalog)
    azure_budget.verify_live_policy(p)
    assert calls[0][2:4] == ("deployment", "show") and calls[1][2] == "show"

    account["location"] = "eastus"
    with pytest.raises(ValueError, match="region differs"):
        azure_budget.verify_live_policy(p)
    account["location"] = "swedencentral"
    prices[0]["unitOfMeasure"] = "1M"
    with pytest.raises(ValueError, match="prices changed"):
        azure_budget.verify_live_policy(p)
