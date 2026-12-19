import json

import httpx
import pytest

from reposhift.github import publish

BASE, BASE_TREE, TARGET, HEAD = (character * 40 for character in "abcd")


@pytest.fixture
def github(monkeypatch):
    monkeypatch.setenv("REPOSHIFT_GITHUB_REPOSITORY", "operator/demo")
    monkeypatch.setenv("GITHUB_TOKEN", "test-only")
    monkeypatch.setattr(
        "reposhift.github._commit_identity", lambda: {"name": "Owner", "email": "o@example.com"}
    )
    state = {
        "baseBranch": None,
        "branch": False,
        "pr": None,
        "creates": 0,
        "tree": TARGET,
        "loseResponse": False,
    }
    publication = {
        "repository": "operator/demo",
        "baseCommit": BASE,
        "baseTree": BASE_TREE,
        "targetTree": TARGET,
        "evidence": {"patchProvider": "reference"},
        "edits": [{"path": "source.ts", "mode": "100644", "type": "blob", "content": "after"}],
    }

    def handle(request):
        route = request.url.path.removeprefix("/repos/operator/demo")
        method = request.method
        payload = json.loads(request.content) if request.content else None
        if route == "":
            body = state["fork"]
        elif route == f"/git/commits/{BASE}":
            body = {"tree": {"sha": BASE_TREE}}
        elif route == f"/git/ref/heads/reposhift/base-{BASE}":
            if state["baseBranch"] is None:
                return httpx.Response(404)
            body = {"object": {"sha": state["baseBranch"]}}
        elif route == "/git/refs":
            if payload["ref"] == f"refs/heads/reposhift/base-{BASE}":
                state["baseBranch"] = payload["sha"]
            else:
                state["branch"] = True
            body = {}
        elif route == "/git/trees":
            assert payload == {"base_tree": BASE_TREE, "tree": publication["edits"]}
            body = {"sha": state["tree"]}
        elif route == "/git/ref/heads/reposhift/run":
            if not state["branch"]:
                return httpx.Response(404)
            body = {"object": {"sha": HEAD}}
        elif route == "/git/commits" and method == "POST":
            state["commit"] = payload
            body = {"sha": HEAD}
        elif route == f"/git/commits/{HEAD}":
            body = {"tree": {"sha": TARGET}, "parents": [{"sha": BASE}]}
        elif route == "/pulls" and method == "GET":
            body = [state["pr"]] if state["pr"] else []
        elif route == "/pulls" and method == "POST":
            state["creates"] += 1
            body = {
                "head": {"sha": HEAD},
                "base": {"ref": payload["base"], "sha": BASE},
                "body": payload["body"],
                "state": "open",
                "draft": True,
                "html_url": "https://github.com/operator/demo/pull/1",
            }
            state["pr"] = body
            if state["loseResponse"]:
                state["loseResponse"] = False
                raise httpx.ReadError("Injected response loss")
        else:
            raise AssertionError(f"Unexpected request {method} {route}")
        return httpx.Response(200, json=body)

    real_client = httpx.Client
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs))
    return state, publication


def test_publisher_reconciles_lost_response_and_preserves_exact_base(github):
    state, publication = github
    state["loseResponse"] = True
    with pytest.raises(httpx.ReadError, match="response loss"):
        publish("run", "migration", publication)
    assert publish("run", "migration", publication) == {
        "url": "https://github.com/operator/demo/pull/1",
        "head": HEAD,
        "base": BASE,
        "tree": TARGET,
    }
    assert state["creates"] == 1
    assert state["commit"]["parents"] == [BASE]
    assert state["commit"]["tree"] == TARGET
    assert state["commit"]["author"] == {"name": "Owner", "email": "o@example.com"}
    assert "prewritten reference patch" in state["pr"]["body"]


def test_publisher_rejects_a_tree_that_was_not_verified(github):
    state, publication = github
    state["tree"] = "e" * 40
    with pytest.raises(ValueError, match="differ from verified"):
        publish("run", "migration", publication)
    assert state["creates"] == 0
    assert not state["branch"]


def test_publisher_rejects_moved_base_and_changed_pr(github):
    state, publication = github
    state["baseBranch"] = "f" * 40
    with pytest.raises(ValueError, match="base branch moved"):
        publish("run", "migration", publication)
    state["baseBranch"] = BASE
    publish("run", "migration", publication)
    state["pr"]["head"]["sha"] = "f" * 40
    with pytest.raises(ValueError, match="expected verified draft"):
        publish("run", "migration", publication)


def test_publisher_checks_cancellation_before_network(github):
    state, publication = github

    def guard():
        raise RuntimeError("Cancelled")

    with pytest.raises(RuntimeError, match="Cancelled"):
        publish("run", "migration", publication, guard=guard)
    assert state["baseBranch"] is None


def test_planned_publisher_checks_fork_and_reconciles_one_draft(github):
    state, publication = github
    publication["parentRepository"] = "upstream/project"
    publication["evidence"] = {"patchProvider": "deterministic-with-optional-local-repair"}
    state["fork"] = {"fork": True, "full_name": "operator/demo", "parent": {"full_name": "upstream/project"}}
    state["loseResponse"] = True
    with pytest.raises(httpx.ReadError):
        publish("run", "planned-retry", publication)
    assert publish("run", "planned-retry", publication)["tree"] == TARGET
    assert state["creates"] == 1
    assert "exact-tree review passed" in state["pr"]["body"]
    assert "hidden verification passed" not in state["pr"]["body"]


def test_planned_publisher_rejects_wrong_fork_before_mutation(github):
    state, publication = github
    publication["parentRepository"] = "upstream/project"
    state["fork"] = {"fork": True, "full_name": "operator/demo", "parent": {"full_name": "different/project"}}
    with pytest.raises(ValueError, match="not a fork"):
        publish("run", "planned-retry", publication)
    assert state["baseBranch"] is None and state["creates"] == 0
