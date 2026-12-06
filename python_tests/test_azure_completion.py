"""Replay a retained Azure response offline. No cloud access or migration claims."""

import copy
import hashlib
import json
from pathlib import Path

import httpx
import pytest
from test_azure_budget import policy
from test_scoped_edits import Accounting, inputs, proposal

from reposhift.core import recipe
from reposhift.provider import (
    SCOPED_RESPONSE_INSTRUCTIONS,
    ProviderFailure,
    azure_patch_arguments,
    propose,
)
from reposhift.scoped_edits import FULL_FILE, ExpressionScope

DATA = Path(__file__).parent / "data"
SAVED_RESPONSE = DATA / "azure-m1c-2026-12-06-response.json"


def saved_response():
    return json.loads(SAVED_RESPONSE.read_bytes())


def test_exact_saved_azure_envelope_is_complete_but_declaration_is_not_an_expression():
    assert hashlib.sha256(SAVED_RESPONSE.read_bytes()).hexdigest() == (
        "14dcf8d5b4f6704b05dc334b8436714dccd97670af56e226f0464f687fedb810"
    )
    response = saved_response()
    answer = azure_patch_arguments(response)
    assert response["choices"][0]["finish_reason"] == "stop"
    assert answer == json.loads(response["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])
    source = json.loads((DATA / "azure-m1c-2026-12-06-source.json").read_text())
    scope = ExpressionScope("fdir-fs-promises", {source["path"]: source["content"]}, [source["path"]])
    assert scope.scope_hash == answer["scope_hash"]
    # Only rebind the whole-repository hash to this minimal source fixture.
    # The actual returned declaration, symbol and expression hash stay untouched.
    bound = {**answer, "base_hash": scope.base_hash}
    original_content = answer["edits"][0]["content"]
    assert original_content.startswith("const resolveSymlinksAsync:")
    with pytest.raises(RuntimeError, match="Invalid TypeScript syntax in scoped source"):
        scope.materialize(bound)
    assert bound["edits"][0]["content"] == original_content


@pytest.mark.parametrize("reason", ["stop", "tool_calls"])
def test_only_complete_named_tool_envelopes_are_accepted(reason):
    data = saved_response()
    data["choices"][0]["finish_reason"] = reason
    assert azure_patch_arguments(data)["edits"]


@pytest.mark.parametrize(
    "invalid",
    [
        "length",
        "content_filter",
        "null-reason",
        "unknown-reason",
        "malformed-reason",
        "empty-choices",
        "multiple-choices",
        "no-message",
        "wrong-role",
        "refusal",
        "filtered-flag",
        "mixed-text",
        "legacy-call",
        "no-call",
        "multiple-calls",
        "wrong-tool",
        "wrong-type",
        "missing-type",
        "missing-function",
        "bad-json",
        "non-object-json",
        "non-string-arguments",
        "non-object-response",
    ],
)
def test_incomplete_ambiguous_refused_or_malformed_completions_are_rejected(invalid):
    data = saved_response()
    choice = data["choices"][0]
    message = choice["message"]
    call = message["tool_calls"][0]
    if invalid in {"length", "content_filter", "unknown-reason"}:
        choice["finish_reason"] = invalid
    elif invalid == "null-reason":
        choice["finish_reason"] = None
    elif invalid == "malformed-reason":
        choice["finish_reason"] = []
    elif invalid == "empty-choices":
        data["choices"] = []
    elif invalid == "multiple-choices":
        data["choices"].append(copy.deepcopy(choice))
    elif invalid == "no-message":
        choice["message"] = None
    elif invalid == "wrong-role":
        message["role"] = "user"
    elif invalid == "refusal":
        message["refusal"] = "refused"
    elif invalid == "filtered-flag":
        choice["content_filter_results"]["violence"]["filtered"] = True
    elif invalid == "mixed-text":
        message["content"] = "Another proposed patch"
    elif invalid == "legacy-call":
        message["function_call"] = call["function"]
    elif invalid == "no-call":
        message["tool_calls"] = []
    elif invalid == "multiple-calls":
        message["tool_calls"].append(copy.deepcopy(call))
    elif invalid == "wrong-tool":
        call["function"]["name"] = "publish"
    elif invalid == "wrong-type":
        call["type"] = "custom"
    elif invalid == "missing-type":
        del call["type"]
    elif invalid == "missing-function":
        call["function"] = None
    elif invalid == "bad-json":
        call["function"]["arguments"] = "{"
    elif invalid == "non-object-json":
        call["function"]["arguments"] = "[]"
    elif invalid == "non-string-arguments":
        call["function"]["arguments"] = {}
    elif invalid == "non-object-response":
        data = []
    with pytest.raises(ValueError):
        azure_patch_arguments(data)


@pytest.mark.parametrize("kind", ["valid-expression", "saved-declaration", "truncated", "refused"])
def test_provider_replays_saved_envelope_with_accounting_and_no_retries(monkeypatch, kind):
    run, task = inputs()
    scope, valid = proposal()
    if kind == "saved-declaration":
        source = json.loads((DATA / "azure-m1c-2026-12-06-source.json").read_text())
        task["payload"].update(files={source["path"]: source["content"]}, allowed=[source["path"]])
        scope = ExpressionScope("fdir-fs-promises", task["payload"]["files"], task["payload"]["allowed"])
    run["input"]["provider"] = "azure"
    run["checkpoint"]["modelConfig"].update(azureBudgetId="offline-only", azurePolicy=policy())
    response = saved_response()
    if kind != "saved-declaration":
        # Synthetic admission control, not a repaired model migration.
        response["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps(valid)
    else:
        bound = azure_patch_arguments(response)
        bound["base_hash"] = scope.base_hash
        response["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps(bound)
    if kind == "truncated":
        response["choices"][0]["finish_reason"] = "length"
    if kind == "refused":
        response["choices"][0]["message"]["refusal"] = "refused"

    class OfflineAccounting(Accounting):
        def reserve_model(self, _run, _task, _tokens, paid_request=None):
            self.reservations.append(paid_request)
            return "offline"

    calls = []
    accounting = OfflineAccounting()
    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
    monkeypatch.setattr("reposhift.azure_budget.verify_live_policy", lambda _: None)
    monkeypatch.setattr("reposhift.azure_budget.authentication_headers", lambda _: {})

    def transport(*args, **kwargs):
        calls.append(kwargs["json"])
        return httpx.Response(200, json=response)

    monkeypatch.setattr(httpx, "post", transport)
    if kind == "valid-expression":
        result = propose(accounting, run, task)
        assert result.provenance["modelResponse"] == valid
    else:
        with pytest.raises(ProviderFailure) as caught:
            propose(accounting, run, task)
        expected = "patch_validation" if kind == "saved-declaration" else "completion_validation"
        assert caught.value.diagnostic["category"] == expected
        assert caught.value.diagnostic["usageRecorded"] is True
    assert len(calls) == len(accounting.reservations) == len(accounting.usage) == 1
    assert accounting.usage[0]["input"] == 2550
    assert accounting.usage[0]["output"] == 361


@pytest.mark.parametrize("provider", ["ollama", "azure"])
@pytest.mark.parametrize("repair", [False, True])
def test_scoped_request_contract_is_consistent_across_providers_and_repairs(monkeypatch, provider, repair):
    run, task = inputs()
    _, valid = proposal()
    manifest = recipe("fdir-fs-promises")
    original = copy.deepcopy(manifest)
    run["input"]["provider"] = provider
    if repair:
        task["payload"].update(
            diagnostics="Fix visitor exception handling", original=task["payload"]["files"]
        )
    if provider == "azure":
        run["checkpoint"]["modelConfig"].update(azureBudgetId="offline-only", azurePolicy=policy())
        monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
        monkeypatch.setattr("reposhift.azure_budget.verify_live_policy", lambda _: None)
        monkeypatch.setattr("reposhift.azure_budget.authentication_headers", lambda _: {})

    class OfflineAccounting(Accounting):
        def reserve_model(self, *_args, **_kwargs):
            self.reservations.append(True)
            return "offline"

    def transport(_url, **kwargs):
        body = kwargs["json"]
        prompt = json.loads(body["messages"][1]["content"])
        assert prompt["responseContract"] == SCOPED_RESPONSE_INSTRUCTIONS
        assert SCOPED_RESPONSE_INSTRUCTIONS in body["messages"][0]["content"]
        constraints = prompt["migrationConstraints"]
        assert "complete replacement contents" not in " ".join(constraints)
        assert "or import { promises }" not in " ".join(constraints)
        expected = [
            c.replace(
                "Return complete replacement contents for changed allowed files only.",
                SCOPED_RESPONSE_INSTRUCTIONS,
            ).replace("or import { promises } from 'fs', preserving", "preserving")
            for c in original["constraints"]
        ]
        assert constraints == expected  # Retain every other constraint verbatim.
        assert "must be only" in prompt["responseContract"]
        assert "const declaration" in prompt["responseContract"]
        assert "read-only" in prompt["contextPolicy"]
        if provider == "azure":
            data = saved_response()
            data["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps(valid)
            return httpx.Response(200, json=data)
        return httpx.Response(
            200, json={"prompt_eval_count": 1, "eval_count": 1, "message": {"content": json.dumps(valid)}}
        )

    monkeypatch.setattr(httpx, "post", transport)
    propose(OfflineAccounting(), run, task)
    assert recipe("fdir-fs-promises") == original


@pytest.mark.parametrize("provider", ["ollama", "azure"])
def test_full_file_mode_retains_its_original_response_instructions(monkeypatch, provider):
    run, task = inputs()
    scope, valid = proposal()
    full_patch = scope.materialize(valid).patch
    run["input"]["provider"] = provider
    run["checkpoint"]["modelConfig"]["editMode"] = FULL_FILE
    if provider == "azure":
        run["checkpoint"]["modelConfig"].update(azureBudgetId="offline-only", azurePolicy=policy())
        monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
        monkeypatch.setattr("reposhift.azure_budget.verify_live_policy", lambda _: None)
        monkeypatch.setattr("reposhift.azure_budget.authentication_headers", lambda _: {})

    class OfflineAccounting(Accounting):
        def reserve_model(self, *_args, **_kwargs):
            return "offline"

    def transport(_url, **kwargs):
        body = kwargs["json"]
        prompt = json.loads(body["messages"][1]["content"])
        assert prompt["migrationConstraints"] == recipe("fdir-fs-promises")["constraints"]
        assert "responseContract" not in prompt and "editScope" not in prompt
        assert SCOPED_RESPONSE_INSTRUCTIONS not in body["messages"][0]["content"]
        if provider == "azure":
            data = saved_response()
            data["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps(full_patch)
            return httpx.Response(200, json=data)
        return httpx.Response(
            200,
            json={"prompt_eval_count": 1, "eval_count": 1, "message": {"content": json.dumps(full_patch)}},
        )

    monkeypatch.setattr(httpx, "post", transport)
    assert propose(OfflineAccounting(), run, task) == full_patch
