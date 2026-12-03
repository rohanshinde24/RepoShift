import json

import httpx
import pytest

from reposhift.core import ROOT, snapshot, tree
from reposhift.provider import (
    ProviderFailure,
    local_model_identity,
    local_model_request,
    local_patch_response,
    propose,
)


class Accounting:
    def __init__(self):
        self.reservations = []
        self.usage = []

    def reserve_model(self, _run, _task, tokens):
        self.reservations.append(tokens)
        return "reservation"

    def complete_model(self, reservation, usage):
        assert reservation == "reservation"
        self.usage.append(usage)


def task_input(provider):
    files = tree(ROOT / "fixtures/sdk-options/base")
    return (
        {"input": {"provider": provider}},
        {"payload": {"recipe": "sdk-options", "files": files, "allowed": ["src/retail.ts"]}},
    )


@pytest.mark.parametrize("models", [[], [{"name": "selected", "digest": "invalid"}]])
def test_local_identity_refuses_absent_or_unidentified_weights(monkeypatch, models):
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, **kwargs: httpx.Response(200, request=httpx.Request("GET", url), json={"models": models}),
    )
    with pytest.raises(ValueError, match="unique installed digest"):
        local_model_identity("selected")


@pytest.mark.parametrize("changes_during_request", [False, True])
def test_local_digest_change_cannot_produce_an_accepted_patch(monkeypatch, changes_during_request):
    run, task = task_input("ollama")
    run["checkpoint"] = {"modelConfig": {"model": "selected", "modelDigest": "a" * 64}}
    accounting = Accounting()
    digests = iter(["a" * 64, "b" * 64] if changes_during_request else ["b" * 64])
    monkeypatch.setattr("reposhift.provider.local_model_identity", lambda _: next(digests))

    def response(url, **kwargs):
        assert changes_during_request, "Changed weights reached inference"
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "prompt_eval_count": 10,
                "eval_count": 5,
                "message": {
                    "content": json.dumps({"base_hash": snapshot(task["payload"]["files"]), "edits": []})
                },
            },
        )

    monkeypatch.setattr(httpx, "post", response)
    with pytest.raises(ValueError, match="digest changed"):
        propose(accounting, run, task)
    assert len(accounting.reservations) == int(changes_during_request)
    assert len(accounting.usage) == int(changes_during_request)


@pytest.mark.parametrize(
    "data,category,recorded",
    [
        ([], "response_shape", False),
        ({"error": "PRIVATE RESPONSE"}, "missing_usage", False),
        ({"prompt_eval_count": True, "eval_count": 1}, "missing_usage", False),
        ({"prompt_eval_count": 1, "eval_count": -1}, "missing_usage", False),
        ({"prompt_eval_count": 1, "eval_count": 2, "done_reason": "length"}, "truncated_output", True),
        ({"prompt_eval_count": 1, "eval_count": 2}, "message_shape", True),
        (
            {"prompt_eval_count": 1, "eval_count": 2, "message": {"content": "PRIVATE RESPONSE"}},
            "patch_json",
            True,
        ),
        (
            {"prompt_eval_count": 1, "eval_count": 2, "message": {"content": '{"edits":[]}'}},
            "patch_validation",
            True,
        ),
    ],
)
def test_local_response_diagnostics_preserve_unknown_usage_and_hide_content(data, category, recorded):
    accounting = Accounting()
    response = httpx.Response(200, json=data)
    with pytest.raises(ProviderFailure) as caught:
        local_patch_response(response, accounting, "reservation", {"model": "selected"}, "base", [])
    diagnostic = json.loads(str(caught.value))
    assert diagnostic["category"] == category
    assert diagnostic["usageRecorded"] is recorded
    assert "PRIVATE RESPONSE" not in str(caught.value)
    assert len(str(caught.value)) < 512
    assert len(accounting.usage) == int(recorded)


@pytest.mark.parametrize(
    "error,category",
    [(httpx.ReadTimeout, "transport_timeout"), (httpx.ConnectError, "transport_error")],
)
def test_local_transport_diagnostic_hides_underlying_request_text(monkeypatch, error, category):
    def failed(*args, **kwargs):
        raise error("PRIVATE REQUEST")

    monkeypatch.setattr(httpx, "post", failed)
    with pytest.raises(ProviderFailure) as caught:
        local_model_request(timeout=1, json={})
    assert caught.value.diagnostic["category"] == category
    assert caught.value.diagnostic["usageRecorded"] is False
    assert "PRIVATE" not in str(caught.value)


def test_local_provider_rejects_invalid_path_and_records_usage(monkeypatch):
    run, task = task_input("ollama")
    accounting = Accounting()
    hash_value = snapshot(task["payload"]["files"])

    def response(_url, **kwargs):
        assert kwargs["json"]["format"]["properties"]["edits"]["items"]["properties"]["path"]["enum"] == [
            "src/retail.ts"
        ]
        prompt = json.loads(kwargs["json"]["messages"][1]["content"])
        assert "do not use undefined shorthand properties" in prompt["migrationConstraints"][0]
        return httpx.Response(
            200,
            request=httpx.Request("POST", _url),
            json={
                "model": "local-test",
                "prompt_eval_count": 10,
                "eval_count": 5,
                "message": {
                    "content": json.dumps(
                        {"base_hash": hash_value, "edits": [{"path": "src/retail.ts", "content": "updated"}]}
                    )
                },
            },
        )

    monkeypatch.setattr(httpx, "post", response)
    patch = propose(accounting, run, task)
    assert patch["edits"][0]["content"] == "updated"
    assert accounting.usage[0]["input"] == 10
    assert len(accounting.reservations) == 1


def test_azure_requires_paid_opt_in_before_network(monkeypatch):
    monkeypatch.delenv("REPOSHIFT_ALLOW_PAID", raising=False)
    run, task = task_input("azure")
    with pytest.raises(RuntimeError, match="disabled"):
        propose(Accounting(), run, task)


def test_caller_without_old_sdk_is_left_unchanged_without_model_call(monkeypatch):
    run, task = task_input("ollama")
    task["payload"]["allowed"] = ["src/service.ts"]
    accounting = Accounting()

    def unexpected(*_args, **_kwargs):
        raise AssertionError("Model should not be called for an unaffected caller")

    monkeypatch.setattr(httpx, "post", unexpected)
    patch = propose(accounting, run, task)
    assert patch["edits"] == []
    assert accounting.reservations == []


def test_fs_prompt_preserves_shared_reader_contract(monkeypatch):
    files = tree(ROOT / "fixtures/fs-promises/base")
    allowed = ["src/reader.ts"]
    run = {"input": {"provider": "ollama"}}
    task = {
        "payload": {
            "recipe": "fs-promises",
            "files": files,
            "allowed": allowed,
            "original": {"src/reader.ts": files["src/reader.ts"]},
        }
    }

    def response(url, **kwargs):
        prompt = json.loads(kwargs["json"]["messages"][1]["content"])
        assert "Keep callers on the shared readText API" in prompt["migrationConstraints"][0]
        assert "Promise<string>" in prompt["migrationConstraints"][0]
        assert prompt["originalFiles"] == task["payload"]["original"]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "model": "local-test",
                "prompt_eval_count": 10,
                "eval_count": 5,
                "message": {"content": json.dumps({"base_hash": snapshot(files), "edits": []})},
            },
        )

    monkeypatch.setattr(httpx, "post", response)
    propose(Accounting(), run, task)


def test_rate_limit_releases_only_rejected_reservation(monkeypatch):
    run, task = task_input("azure")
    monkeypatch.setenv("REPOSHIFT_ALLOW_PAID", "1")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "test-deployment")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("reposhift.provider.time.sleep", lambda _: None)

    class Rejections(Accounting):
        def __init__(self):
            super().__init__()
            self.rejected = []

        def reject_model(self, reservation, status_code):
            self.rejected.append((reservation, status_code))

    accounting = Rejections()
    responses = iter([429, 500, 429, 429])

    def response(url, **_kwargs):
        return httpx.Response(next(responses), request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", response)
    with pytest.raises(RuntimeError, match="transient failure"):
        propose(accounting, run, task)
    assert len(accounting.reservations) == 4
    assert accounting.rejected == [("reservation", 429)] * 3
    assert accounting.usage == []


def test_provider_rejects_unstorable_or_opaque_replacements_before_persistence():
    from reposhift.core import OPAQUE_PREFIX
    from reposhift.provider import _validate

    for content in ("bad\0source", OPAQUE_PREFIX + "a" * 64):
        with pytest.raises(ValueError, match="Forbidden edit"):
            _validate(
                {"base_hash": "base", "edits": [{"path": "source.ts", "content": content}]},
                "base",
                ["source.ts"],
            )


def test_local_model_configuration_is_frozen_across_environment_changes(monkeypatch):
    run, task = task_input("ollama")
    run["checkpoint"] = {
        "modelConfig": {
            "model": "frozen-local",
            "think": False,
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 4096},
        }
    }
    monkeypatch.setenv("REPOSHIFT_OLLAMA_MODEL", "different-local")

    def response(url, **kwargs):
        assert kwargs["json"]["model"] == "frozen-local"
        assert kwargs["json"]["think"] is False
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "prompt_eval_count": 10,
                "eval_count": 5,
                "message": {
                    "content": json.dumps({"base_hash": snapshot(task["payload"]["files"]), "edits": []})
                },
            },
        )

    monkeypatch.setattr(httpx, "post", response)
    propose(Accounting(), run, task)
