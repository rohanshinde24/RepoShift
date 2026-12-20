"""Separate, explicitly authorized draft delivery of reviewed planned executions."""

import json
import re
import subprocess
import tempfile
from pathlib import Path

from . import core
from .engine import assert_compatible
from .planned_execution import capture_tree, tree_identity


def git_tree(files):
    """Compute binary-safe Git identities without staging in the user's checkout."""
    with tempfile.TemporaryDirectory(prefix="reposhift-tree-") as directory:
        root = Path(directory)

        def git(*args, raw=None):
            result = subprocess.run(
                ["git", "-c", "core.hooksPath=/dev/null", *args],
                cwd=root,
                input=raw,
                capture_output=True,
                check=True,
            )
            return result.stdout.decode().strip()

        git("init", "--quiet")
        for path, (raw, mode) in sorted(files.items()):
            blob = git("hash-object", "-w", "--stdin", raw=raw)
            git("update-index", "--add", "--cacheinfo", "100755" if mode & 0o111 else "100644", blob, path)
        return git("write-tree")


def reviewed_publication(store, execution_id, repository, upstream, base_commit, implementation_hash):
    for name in (repository, upstream):
        if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", name):
            raise ValueError("Publication requires repository and upstream names")
    if repository.casefold() == upstream.casefold() or not re.fullmatch("[0-9a-f]{40}", base_commit):
        raise ValueError("Use a fork and an immutable upstream base commit")
    parent = store.get(execution_id)
    assert_compatible(parent)
    if (
        parent["state"] != "COMPLETE"
        or parent.get("error")
        or parent.get("cancel_requested")
        or parent["input"].get("mode") != "planned-execution"
        or parent["input"].get("executionImplementationHash") != implementation_hash
    ):
        raise ValueError("Publication requires an unchanged completed planned execution")
    artifacts = {item["name"]: item["value"] for item in store.artifacts(execution_id)}
    verification = artifacts.get("execution-verification", {})
    review = artifacts.get("execution-reviewed-result", {})
    candidate_hash = parent["checkpoint"].get("executionVerification", {}).get("candidateTreeHash")
    gates = (
        "originalTestsPassed",
        "installedPolicyComparisonPassed",
        "wheelIntegrityPassed",
        "fullTreePassed",
        "negativeControlsPassed",
    )
    if (
        any(verification.get(key) is not True for key in gates)
        or review.get("passed") is not True
        or review.get("decision") != "approved"
        or review.get("reviewImplementationHash") != implementation_hash
        or review.get("candidateTreeHash") != candidate_hash
        or verification.get("candidateTreeHash") != candidate_hash
        or parent["checkpoint"]["executionVerification"].get("manualReview") != "approved"
    ):
        raise ValueError("Exact-tree review and every verification gate are required")
    base = core.ROOT / ".runs" / str(execution_id) / f"attempt-{parent['fence']}"
    original, candidate = capture_tree(base / "original"), capture_tree(base / "candidate")
    if (
        tree_identity(original) != parent["input"]["executionSourceHash"]
        or tree_identity(candidate) != candidate_hash
        or original.keys() != candidate.keys()
    ):
        raise ValueError("Reviewed execution trees changed")
    edits = []
    for path in sorted(original):
        if original[path] == candidate[path]:
            continue
        raw, mode = candidate[path]
        edits.append(
            {
                "path": path,
                "mode": "100755" if mode & 0o111 else "100644",
                "type": "blob",
                "content": raw.decode("utf-8"),
            }
        )
    if not edits:
        raise ValueError("No migration to publish")
    return {
        "repository": repository,
        "parentRepository": upstream,
        "baseCommit": base_commit,
        "baseTree": git_tree(original),
        "targetTree": git_tree(candidate),
        "edits": edits,
        "repairs": len(parent["checkpoint"].get("plannedRecovery", {}).get("repairs", [])),
        "evidence": {
            "patchProvider": "deterministic-with-optional-typed-repair",
            "executionRunId": str(execution_id),
            "planHash": parent["input"]["planHash"],
            "candidateTreeHash": candidate_hash,
            "verification": verification,
            "environmentPreparation": artifacts["execution-environment-provenance"],
            "verificationStage": "historical automated result before manual review",
            "manualReview": review,
            "deliveryAuthorization": "explicit publish-execution submission; separate from review",
            "verificationScope": "planned-retry-installed-wheel-matrix",
            "repairProvider": parent["input"].get("repairProvider", "ollama"),
            "repairRounds": parent["checkpoint"].get("plannedRecovery", {}).get("rounds", 0),
            "azureRepairRequests": parent["checkpoint"].get("requests", 0),
            "repairCalls": parent["checkpoint"].get("plannedRecovery", {}).get("calls", []),
        },
    }


def submit_delivery(store, execution_id, repository, upstream, base_commit, implementation_hash):
    publication = reviewed_publication(
        store,
        execution_id,
        repository,
        upstream,
        base_commit,
        implementation_hash,
    )
    return store.submit(
        {
            "mode": "planned-delivery",
            "provider": "deterministic",
            "publish": True,
            "executionRunId": str(execution_id),
            "publication": publication,
            "executionImplementationHash": implementation_hash,
        },
        "planned-delivery:" + core.digest(json.dumps(publication, sort_keys=True)),
    )


def execute_delivery(store, run, guard, transition, implementation_hash):
    from .github import publish

    if (
        run["input"].get("executionImplementationHash") != implementation_hash
        or run["input"].get("publish") is not True
        or run["fence"] > 3
    ):
        raise ValueError("Publication implementation/authority changed or recovery limit exceeded")
    bound = run["input"]["publication"]
    publication = reviewed_publication(
        store,
        run["input"]["executionRunId"],
        bound["repository"],
        bound["parentRepository"],
        bound["baseCommit"],
        implementation_hash,
    )
    if publication != bound:
        raise ValueError("Publication changed after authorization")
    guard()
    transition("PUBLISH")
    receipt = publish(str(run["id"]), "planned-retry", publication, guard=guard)
    store.artifact(run, "publication_receipt", receipt)
    run["checkpoint"]["pr"] = receipt["url"]
    transition("COMPLETE", {"pr": receipt["url"]})
