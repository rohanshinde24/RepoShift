"""Publish only the exact Git tree that passed verification."""

import json
import os
import re
import subprocess
from urllib.parse import quote

import httpx

from .core import RETRY_PROFILE_IDS, ROOT, recipe


class ManualReviewRequired(RuntimeError):
    """Keep a verified publication pending until its exact tree is reviewed."""


def _commit_identity() -> dict | None:
    values = []
    for key in ("user.name", "user.email"):
        result = subprocess.run(["git", "config", key], cwd=ROOT, capture_output=True, text=True, check=False)
        if result.returncode or not result.stdout.strip():
            return None
        values.append(result.stdout.strip())
    return {"name": values[0], "email": values[1]}


def transient_publication_error(error):
    return isinstance(error, (httpx.RequestError, ManualReviewRequired)) or (
        isinstance(error, httpx.HTTPStatusError)
        and (error.response.status_code == 429 or error.response.status_code >= 500)
    )


def _retry_fork_policy(recipe_id, repository, base, base_tree):
    if recipe_id not in RETRY_PROFILE_IDS:
        return None
    manifest = recipe(recipe_id)
    source = manifest["source"]
    if (
        repository.split("/", 1)[0] != manifest["publicationOwner"]
        or repository.casefold() == source["repository"].casefold()
        or base != source["commit"]
        or base_tree != source["tree"]
    ):
        raise ValueError("Retry API publication must use the frozen source and authorized fork owner")
    return source["repository"]


def _require_retry_fork(fork, repository, parent_repository):
    parent = fork.get("parent") if isinstance(fork, dict) else None
    if (
        not isinstance(parent, dict)
        or fork.get("fork") is not True
        or not isinstance(fork.get("full_name"), str)
        or fork["full_name"].casefold() != repository.casefold()
        or not isinstance(parent.get("full_name"), str)
        or parent["full_name"].casefold() != parent_repository.casefold()
    ):
        raise ValueError("Retry API publication target is not a fork of the frozen upstream repository")


def publish(run_id: str, recipe_id: str, publication: dict, guard=None) -> dict:
    repository = publication["repository"]
    token = os.getenv("GITHUB_TOKEN", "")
    if (
        not re.fullmatch(r"[-\w.]+/[-\w.]+", repository)
        or repository != os.getenv("REPOSHIFT_GITHUB_REPOSITORY", "")
        or not token
    ):
        raise ValueError("Configure the authorized publication repository and token")
    base, base_tree, target_tree = (publication[key] for key in ("baseCommit", "baseTree", "targetTree"))
    if any(not re.fullmatch(r"[0-9a-f]{40}", value) for value in (base, base_tree, target_tree)):
        raise ValueError("Publication requires immutable verified Git identities")
    parent_repository = _retry_fork_policy(recipe_id, repository, base, base_tree)
    if recipe_id == "planned-retry":
        parent_repository = publication.get("parentRepository")
        if (
            not isinstance(parent_repository, str)
            or not re.fullmatch(r"[-\w.]+/[-\w.]+", parent_repository)
            or parent_repository.casefold() == repository.casefold()
        ):
            raise ValueError("Planned delivery requires an upstream fork relationship")
    branch = f"reposhift/{run_id}"
    base_branch = f"reposhift/base-{base}"
    head = quote(repository.split("/")[0] + ":" + branch, safe="")
    with httpx.Client(
        base_url=f"https://api.github.com/repos/{repository}",
        timeout=30,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    ) as client:

        def api(route, method="GET", payload=None, missing=False):
            if guard:
                guard()
            response = client.request(method, route, json=payload)
            if missing and response.status_code == 404:
                return None
            response.raise_for_status()
            return response.json()

        if parent_repository:
            fork = api(f"https://api.github.com/repos/{repository}")
            _require_retry_fork(fork, repository, parent_repository)
        if api(f"/git/commits/{base}")["tree"]["sha"] != base_tree:
            raise ValueError("Remote source tree differs from verified base")
        pinned_ref = api(f"/git/ref/heads/{quote(base_branch, safe='')}", missing=True)
        if pinned_ref:
            if pinned_ref["object"]["sha"] != base:
                raise ValueError("Publication base branch moved")
        else:
            api("/git/refs", "POST", {"ref": f"refs/heads/{base_branch}", "sha": base})
        actual_tree = api("/git/trees", "POST", {"base_tree": base_tree, "tree": publication["edits"]})["sha"]
        if actual_tree != target_tree:
            raise ValueError("Published tree would differ from verified result")
        ref = api(f"/git/ref/heads/{quote(branch, safe='')}", missing=True)
        if ref:
            commit_sha = ref["object"]["sha"]
            commit = api(f"/git/commits/{commit_sha}")
            if commit["tree"]["sha"] != target_tree or [p["sha"] for p in commit["parents"]] != [base]:
                raise ValueError("Existing publication branch differs from verified commit")
        else:
            payload = {"message": f"Apply {recipe_id} migration", "tree": target_tree, "parents": [base]}
            identity = _commit_identity()
            if identity:
                payload.update(author=identity, committer=identity)
            commit_sha = api("/git/commits", "POST", payload)["sha"]
            api("/git/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": commit_sha})
        prior = api(f"/pulls?state=all&head={head}")
        if prior:
            pr = prior[0]
        else:
            marker = f"<!-- reposhift:{run_id} -->"
            provider = publication.get("evidence", {}).get("patchProvider", "unrecorded")
            pr = api(
                "/pulls",
                "POST",
                {
                    "title": f"RepoShift: {recipe_id}",
                    "head": branch,
                    "base": base_branch,
                    "draft": True,
                    "body": f"Verified migration for run `{run_id}`.\n\n"
                    f"Patch provider: `{provider}`.\n\n"
                    + (
                        "This uses a prewritten reference patch and does not establish "
                        "autonomous model migration.\n\n"
                        if provider == "reference"
                        else ""
                    )
                    + f"Base commit: `{base}`\nPR head commit: `{commit_sha}`\n"
                    f"Verified tree: `{target_tree}`\n\n"
                    + (
                        "Original tests, installed Retry policy, wheel integrity, protected-tree checks, "
                        "negative controls and exact-tree review passed.\n\n"
                        if recipe_id == "planned-retry"
                        else "Build, visible tests, migration assertions, protected-file checks, and "
                        "hidden verification passed.\n\n"
                    )
                    + f"Changed files: {', '.join(edit['path'] for edit in publication['edits'])}\n"
                    f"Repair rounds: {publication.get('repairs', 0)}\n\n"
                    "<details><summary>Verification report</summary>\n\n```json\n"
                    + json.dumps(publication.get("evidence", {}), indent=2)
                    + "\n```\n</details>\n\n"
                    "This is a development delivery demonstration, not a benchmark result.\n\n"
                    f"{marker}",
                },
            )
        if (
            pr["head"]["sha"] != commit_sha
            or pr["base"]["ref"] != base_branch
            or pr["base"]["sha"] != base
            or pr["state"] != "open"
            or not pr["draft"]
            or f"<!-- reposhift:{run_id} -->" not in (pr.get("body") or "")
        ):
            raise ValueError("Existing PR differs from the expected verified draft")
        return {"url": pr["html_url"], "head": commit_sha, "base": base, "tree": target_tree}
