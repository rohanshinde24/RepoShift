"""Fail-closed, single-authorization Azure text inference accounting.

Money uses integer micro-USD, rounded UP per request. Financial reservations use
this pinned model's entire context capacity, avoiding reliance on guessed server
message/tool framing. No caching discount is assumed before returned usage.
"""

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from urllib.parse import urlparse

import httpx

from .scoped_edits import canonical_hash

LIMIT_USD_MICROS = 1_000_000
CALL_LIMIT = 4
MODEL = "gpt-4.1-mini"
VERSION = "2025-04-14"
CONTEXT_TOKENS = 1_047_576
MAX_OUTPUT = 8000
METER_SKUS = {
    "input": "gpt 4.1 mini Inp glbl",
    "cached": "gpt 4.1 mini cached Inp glbl",
    "output": "gpt 4.1 mini Outp glbl",
}
GPT4O_MODEL = "gpt-4o"
GPT4O_VERSION = "2024-11-20"
GPT4O_CONTEXT_TOKENS = 128_000
GPT4O_METER_SKUS = {
    "input": "gpt 4o 1120 Inp regnl",
    "cached": "gpt 4o 1120 cached Inp regnl",
    "output": "gpt 4o 1120 Outp regnl",
}
_GPT4O_METER_PINS = {
    "input": ("0c339091-b284-5258-86cf-d4a2d7b52202", Decimal("0.003025")),
    "cached": ("b36522a5-1c6d-5fea-8fee-8b1bc6c0ed50", Decimal("0.001513")),
    "output": ("9e8b331f-dbf4-5b41-84ac-4e1d352e1791", Decimal("0.0121")),
}
_PINNED_MODELS = {
    MODEL: (VERSION, "GlobalStandard", CONTEXT_TOKENS, METER_SKUS),
    GPT4O_MODEL: (GPT4O_VERSION, "Standard", GPT4O_CONTEXT_TOKENS, GPT4O_METER_SKUS),
}


def tool_schema(schema):
    """Project wire-only Azure restrictions; host scope validation stays intact."""
    if isinstance(schema, list):
        return [tool_schema(item) for item in schema]
    if isinstance(schema, dict):
        return {k: tool_schema(v) for k, v in schema.items() if k not in {"maxLength", "maxItems"}}
    return schema


def az_json(*args):
    try:
        result = subprocess.run(
            ["az", *args, "--output", "json", "--only-show-errors"],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        if result.returncode:
            raise ValueError("Azure control-plane command failed; inspect account access locally")
        return json.loads(result.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        raise ValueError("Azure control-plane access unavailable") from exc


def validate_policy(policy, now=None):
    required = {
        "endpoint",
        "deployment",
        "account",
        "resourceGroup",
        "model",
        "version",
        "sku",
        "region",
        "meters",
        "verifiedAt",
        "maxOutputTokens",
        "contextTokens",
    }
    if not isinstance(policy, dict) or set(policy) != required:
        raise ValueError("Incomplete Azure spend policy")
    endpoint = urlparse(policy["endpoint"])
    if (
        endpoint.scheme != "https"
        or not re.fullmatch(r"[a-z0-9-]+\.openai\.azure\.com", endpoint.netloc)
        or endpoint.path not in ("", "/")
        or endpoint.query
        or endpoint.fragment
    ):
        raise ValueError("Untrusted Azure endpoint")
    try:
        version, sku, context_tokens, meter_skus = _PINNED_MODELS[policy["model"]]
    except (KeyError, TypeError):
        raise ValueError("Unsupported Azure billing/model policy") from None
    if (
        policy["version"] != version
        or policy["sku"] != sku
        or policy["region"] != "swedencentral"
        or policy["maxOutputTokens"] != MAX_OUTPUT
        or type(policy["maxOutputTokens"]) is not int
        or policy["contextTokens"] != context_tokens
        or type(policy["contextTokens"]) is not int
    ):
        raise ValueError("Unsupported Azure billing/model policy")
    for name in ("account", "resourceGroup", "deployment"):
        if not isinstance(policy[name], str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", policy[name]):
            raise ValueError("Invalid Azure deployment identity")
    if endpoint.netloc != policy["account"] + ".openai.azure.com":
        raise ValueError("Endpoint/account mismatch")
    current_time = now or datetime.now(timezone.utc)
    try:
        verified = datetime.fromisoformat(policy["verifiedAt"])
        if verified.tzinfo is None:
            raise ValueError("Missing timezone")
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid Azure verification timestamp") from exc
    age = (current_time - verified).total_seconds()
    if not 0 <= age <= 86400:
        raise ValueError("Azure price verification expired")
    if not isinstance(policy["meters"], dict) or set(policy["meters"]) != set(meter_skus):
        raise ValueError("Missing Azure price meters")
    for kind, meter_sku in meter_skus.items():
        meter = policy["meters"][kind]
        if (
            not isinstance(meter, dict)
            or meter.get("skuName") != meter_sku
            or meter.get("currencyCode") != "USD"
            or meter.get("armRegionName") != policy["region"]
            or meter.get("unitOfMeasure") != "1K"
            or meter.get("tierMinimumUnits") != 0
            or meter.get("type") != "Consumption"
            or not re.fullmatch(r"[0-9a-f-]{36}", meter.get("meterId", ""))
        ):
            raise ValueError("Unverified Azure meter binding")
        try:
            effective = datetime.fromisoformat(meter["effectiveStartDate"].replace("Z", "+00:00"))
            if effective.tzinfo is None or effective > current_time:
                raise ValueError("Price is not effective")
            price = Decimal(str(meter["retailPrice"]))
        except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
            raise ValueError("Invalid or not-yet-effective Azure price") from exc
        if not price.is_finite() or price <= 0:
            raise ValueError("Invalid Azure price")
        if policy["model"] == GPT4O_MODEL and (meter["meterId"], price) != _GPT4O_METER_PINS[kind]:
            raise ValueError("GPT-4o price meter differs from the pinned catalog")
    return policy


def charge(policy, input_tokens, output_tokens, cached=0):
    for number in (input_tokens, output_tokens, cached):
        if type(number) is not int or number < 0:
            raise ValueError("Invalid billable usage")
    if cached > input_tokens:
        raise ValueError("Cached tokens exceed input")
    rates = {k: Decimal(str(v["retailPrice"])) for k, v in policy["meters"].items()}
    # USD/1K * tokens * 1e6 micro/USD = tokens * USD/1K * 1000.
    return int(
        (
            (
                (input_tokens - cached) * rates["input"]
                + cached * rates["cached"]
                + output_tokens * rates["output"]
            )
            * 1000
        ).to_integral_value(rounding=ROUND_CEILING)
    )


def text_request_token_bound(body):
    """Byte-BPE text bound, with separate generous tool/framing expansion allowance.

    The pinned text models use byte BPE: ordinary text tokens cannot outnumber
    its bytes. Count twice the *ASCII-escaped JSON* message bytes, four times all
    other wire bytes (including schema rendering), 16K framing, and all output.
    Financial reservations independently still charge the ENTIRE context ceiling.
    """
    encoded = json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode()
    messages = json.dumps(body["messages"], ensure_ascii=True, separators=(",", ":")).encode()
    return 2 * len(messages) + 4 * (len(encoded) - len(messages)) + 16384 + body["max_completion_tokens"]


def request_reservation(policy, body):
    validate_policy(policy)
    if (
        not isinstance(body, dict)
        or body.get("model") != policy["deployment"]
        or type(body.get("max_completion_tokens")) is not int
        or body["max_completion_tokens"] != policy["maxOutputTokens"]
        or set(body)
        != {"model", "messages", "tools", "tool_choice", "parallel_tool_calls", "max_completion_tokens"}
        or body["parallel_tool_calls"] is not False
    ):
        raise ValueError("Unsupported billable request")
    if not isinstance(body["messages"], list) or not body["messages"]:
        raise ValueError("Missing Azure messages")
    if any(
        set(m) != {"role", "content"}
        or not isinstance(m["content"], str)
        or m["role"] not in {"system", "developer", "user"}
        for m in body["messages"]
    ):
        raise ValueError("Only bounded text messages are supported")
    encoded = json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode()
    # Include every message/schema byte while avoiding a fourfold text expansion
    # that exhausted the 100K guard long before actual model usage reached it.
    token_bound = text_request_token_bound(body)
    if token_bound > 100000:
        raise ValueError("Complete request exceeds conservative run-token reservation")
    # Financial bound is stronger: reserve ALL model-context input tokens and
    # all configured output, even though this request is much smaller.
    rates = policy["meters"]
    worst_input = max(Decimal(str(rates[k]["retailPrice"])) for k in ("input", "cached"))
    input_bound, output_bound = policy["contextTokens"], policy["maxOutputTokens"]
    worst_cost = input_bound * worst_input + output_bound * Decimal(str(rates["output"]["retailPrice"]))
    ceiling = int((worst_cost * 1000).to_integral_value(rounding=ROUND_CEILING))
    if ceiling > LIMIT_USD_MICROS:
        raise ValueError("One request cannot be safely reserved within $1")
    return {
        "requestHash": canonical_hash(body),
        "requestBytes": len(encoded),
        "tokenBound": token_bound,
        "inputChargeBound": input_bound,
        "outputChargeBound": output_bound,
        "reservedMicrousd": ceiling,
    }


def verify_live_policy(policy):
    validate_policy(policy)
    live = az_json(
        "cognitiveservices",
        "account",
        "deployment",
        "show",
        "--name",
        policy["account"],
        "--resource-group",
        policy["resourceGroup"],
        "--deployment-name",
        policy["deployment"],
    )
    model = live.get("properties", {}).get("model", {})
    if (
        model.get("name") != policy["model"]
        or model.get("version") != policy["version"]
        or model.get("format") != "OpenAI"
        or live.get("sku", {}).get("name") != policy["sku"]
        or live.get("properties", {}).get("provisioningState") != "Succeeded"
        or live["properties"].get("versionUpgradeOption") != "NoAutoUpgrade"
    ):
        raise ValueError("Azure deployment identity or billing type changed")
    if policy["model"] == GPT4O_MODEL:
        account = az_json(
            "cognitiveservices",
            "account",
            "show",
            "--name",
            policy["account"],
            "--resource-group",
            policy["resourceGroup"],
        )
        if account.get("location") != policy["region"]:
            raise ValueError("Azure account region differs from the pinned regional price")
    identifiers = [m["meterId"] for m in policy["meters"].values()]
    query = (
        "armRegionName eq 'swedencentral' and ("
        + " or ".join("meterId eq '" + i + "'" for i in identifiers)
        + ")"
    )
    response = httpx.get(
        "https://prices.azure.com/api/retail/prices",
        params={"currencyCode": "USD", "$filter": query},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    if data.get("NextPageLink"):
        raise ValueError("Ambiguous Azure pricing pagination")
    items = data.get("Items", [])
    if len(items) != len(identifiers) or {m.get("meterId") for m in items} != set(identifiers):
        raise ValueError("Ambiguous or missing Azure price meters")
    live_meters = {m["meterId"]: m for m in items}
    for meter in policy["meters"].values():
        current = live_meters.get(meter["meterId"], {})
        if any(
            current.get(k) != meter.get(k)
            for k in (
                "skuName",
                "retailPrice",
                "unitOfMeasure",
                "currencyCode",
                "tierMinimumUnits",
                "armRegionName",
                "type",
                "effectiveStartDate",
            )
        ):
            raise ValueError("Azure prices changed or could not be verified")


def authentication_headers(policy):
    key = os.getenv("AZURE_OPENAI_API_KEY")
    if key:
        return {"api-key": key}
    # Use the signed-in management identity to retrieve this resource's key in
    # memory. No list-keys CLI output, credential file, transcript or evidence.
    token = az_json("account", "get-access-token", "--resource", "https://management.azure.com/")
    if not isinstance(token.get("accessToken"), str) or not token["accessToken"]:
        raise ValueError("Azure authentication unavailable")
    account = az_json("account", "show")
    subscription = account.get("id", "")
    if not re.fullmatch(r"[0-9a-f-]{36}", subscription):
        raise ValueError("Azure subscription unavailable")
    url = (
        "https://management.azure.com/subscriptions/"
        + subscription
        + "/resourceGroups/"
        + policy["resourceGroup"]
        + "/providers/Microsoft.CognitiveServices/accounts/"
        + policy["account"]
        + "/listKeys?api-version=2023-05-01"
    )
    response = httpx.post(url, headers={"Authorization": "Bearer " + token["accessToken"]}, timeout=30)
    if response.status_code != 200:
        raise ValueError("Azure credential retrieval failed; inspect resource access locally")
    key = response.json().get("key1")
    if not isinstance(key, str) or not key:
        raise ValueError("Azure resource credentials unavailable")
    return {"api-key": key}


def dispatch_tool(store, run, task, body, guard, function_name, artifact_prefix):
    """Dispatch one forced tool call through the canonical paid ledger."""
    from .provider import ProviderFailure, azure_patch_arguments, inference_timeout

    if os.getenv("REPOSHIFT_ALLOW_PAID") != "1":
        raise RuntimeError("Paid inference is disabled")
    guard()
    policy = run["checkpoint"]["modelConfig"]["azurePolicy"]
    verify_live_policy(policy)
    bound = request_reservation(policy, body)
    reservation = store.reserve_model(run, task, bound["tokenBound"], paid_request=body)
    artifact_id = task["id"] + "-" + str(reservation)
    store.artifact(
        run,
        artifact_prefix + "-request-" + artifact_id,
        {"body": body, "reservation": str(reservation), **bound},
    )
    guard()
    try:
        response = httpx.post(
            policy["endpoint"].rstrip("/") + "/openai/v1/chat/completions",
            headers=authentication_headers(policy),
            json=body,
            timeout=inference_timeout(store, run, task, reservation, 60),
        )
    except httpx.RequestError as exc:
        raise ProviderFailure("transport_error", provider="azure", usageRecorded=False) from exc
    if response.status_code != 200:
        raise ProviderFailure(
            "http_status", provider="azure", usageRecorded=False, status=response.status_code
        )
    data = response.json()
    store.artifact(run, artifact_prefix + "-response-" + artifact_id, data)
    usage = data.get("usage", {})
    if data.get("model") != policy["model"] + "-" + policy["version"]:
        raise ProviderFailure("usage_or_identity", provider="azure", usageRecorded=False)
    counts = {
        "input": usage.get("prompt_tokens"),
        "output": usage.get("completion_tokens"),
        "cached": (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
        "reasoning": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0),
    }
    if (
        any(type(n) is not int or n < 0 for n in counts.values())
        or counts["cached"] > counts["input"]
        or counts["reasoning"] > counts["output"]
    ):
        raise ProviderFailure("usage_or_identity", provider="azure", usageRecorded=False)
    store.complete_model(reservation, {**counts, "model": data["model"]})
    return azure_patch_arguments(data, function_name=function_name)
