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
    if (
        policy["model"] != MODEL
        or policy["version"] != VERSION
        or policy["sku"] != "GlobalStandard"
        or policy["region"] != "swedencentral"
        or policy["maxOutputTokens"] != MAX_OUTPUT
        or type(policy["maxOutputTokens"]) is not int
        or policy["contextTokens"] != CONTEXT_TOKENS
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
    if not isinstance(policy["meters"], dict) or set(policy["meters"]) != set(METER_SKUS):
        raise ValueError("Missing Azure price meters")
    for kind, sku in METER_SKUS.items():
        meter = policy["meters"][kind]
        if (
            meter.get("skuName") != sku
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
    # A deliberately loose token reservation for the pre-existing 100K run-token
    # guard; all JSON/schema/escape bytes are included, with framing headroom.
    token_bound = 4 * len(encoded) + 16384 + policy["maxOutputTokens"]
    if token_bound > 100000:
        raise ValueError("Complete request exceeds conservative run-token reservation")
    # Financial bound is stronger: reserve ALL model-context input tokens and
    # all configured output, even though this request is much smaller.
    rates = policy["meters"]
    worst_input = max(Decimal(str(rates[k]["retailPrice"])) for k in ("input", "cached"))
    ceiling = int(
        (
            (CONTEXT_TOKENS * worst_input + MAX_OUTPUT * Decimal(str(rates["output"]["retailPrice"]))) * 1000
        ).to_integral_value(rounding=ROUND_CEILING)
    )
    if ceiling > LIMIT_USD_MICROS:
        raise ValueError("One request cannot be safely reserved within $1")
    return {
        "requestHash": canonical_hash(body),
        "requestBytes": len(encoded),
        "tokenBound": token_bound,
        "inputChargeBound": CONTEXT_TOKENS,
        "outputChargeBound": MAX_OUTPUT,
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
