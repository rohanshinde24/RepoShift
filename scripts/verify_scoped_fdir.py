"""Offline reference-expression control; never calls a model or publishes a PR.

Run with `python -m scripts.verify_scoped_fdir CHECKOUT --image IMAGE --output RECEIPT`.
CHECKOUT must contain the profile's pinned Git commit. It is read, never edited.
"""

import argparse
import io
import json
import subprocess
import tarfile
import tempfile
from pathlib import Path

from reposhift.core import ROOT, apply_patch, check, recipe, snapshot, tree
from reposhift.migration import migration_assertions
from reposhift.scoped_edits import ExpressionScope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = recipe("fdir-fs-promises")
    commit = manifest["source"]["commit"]
    source_tree = subprocess.check_output(
        ["git", "-C", str(args.checkout), "rev-parse", f"{commit}^{{tree}}"], text=True
    ).strip()
    if source_tree != manifest["source"]["tree"]:
        raise ValueError("Control requires the unchanged pinned source tree")
    archive = subprocess.check_output(["git", "-C", str(args.checkout), "archive", commit])
    receipt = {
        "kind": "offline-reference-expression-control",
        "sourceCommit": commit,
        "sourceTree": source_tree,
        "runnerImage": args.image,
        "modelRequests": 0,
        "publication": False,
        "checks": {},
    }
    try:
        with tempfile.TemporaryDirectory(prefix="reposhift-scoped-fdir-") as directory:
            root = Path(directory)
            root.chmod(0o755)
            with tarfile.open(fileobj=io.BytesIO(archive)) as archive_file:
                archive_file.extractall(root, filter="data")
            before = tree(root)
            allowed = manifest["allowedFiles"]
            scope = ExpressionScope(manifest["id"], before, allowed)
            reference = ExpressionScope(
                manifest["id"], tree(ROOT / "profiles/fdir-fs-promises/reference"), allowed
            )
            receipt["sourceSnapshot"] = snapshot(before)
            receipt["originalFailsMigrationAssertion"] = not migration_assertions(before, manifest)
            if not receipt["originalFailsMigrationAssertion"]:
                raise AssertionError("Original-source negative control unexpectedly passed")
            expressions = {target["path"]: target["expression"] for target in reference.scope["targets"]}
            body = {
                "base_hash": scope.base_hash,
                "scope_hash": scope.scope_hash,
                "edits": [
                    {
                        "path": target["path"],
                        "symbol": target["symbol"],
                        "expected_hash": target["expressionHash"],
                        "content": expressions[target["path"]],
                    }
                    for target in scope.scope["targets"]
                ],
            }
            proposal = scope.materialize(body)
            # Explicit oracle provenance: never present this receipt as model output.
            proposal.provenance["proposalOrigin"] = "reference-expression-test-oracle"
            apply_patch(root, proposal.patch, allowed)
            after = tree(root)
            receipt["onlyAllowedFilesChanged"] = all(
                before.get(path) == after.get(path)
                for path in set(before) | set(after)
                if path not in allowed
            )
            receipt["scopeProvenance"] = proposal.provenance
            receipt["resultSnapshot"] = snapshot(after)
            receipt["migrationAssertion"] = migration_assertions(after, manifest)
            assert receipt["onlyAllowedFilesChanged"] and receipt["migrationAssertion"]
            for phase in ("build", "visible", "hidden"):
                result = check(root, manifest["id"], phase, args.image)
                receipt["checks"][phase] = result
                if result["code"] != 0:
                    raise AssertionError(f"Scoped reference control failed {phase}")
            receipt["passed"] = True
    finally:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
