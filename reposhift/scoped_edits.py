"""Opt-in model expression scope; canonical patches stay complete-file replacements."""

import json
from dataclasses import dataclass

from .analysis import compiler
from .core import digest, snapshot

MODE = "function-scope-v1"
FULL_FILE = "full-file-v1"
TARGETS = {
    "fdir-fs-promises": {
        "src/api/functions/resolve-symlink.ts": "resolveSymlinksAsync",
        "src/api/functions/walk-directory.ts": "walkAsync",
    }
}


def canonical_hash(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")))


def validate_edit_mode(recipe_id, mode):
    if mode not in {FULL_FILE, MODE} or (mode == MODE and recipe_id not in TARGETS):
        raise ValueError("Unsupported model edit mode for this recipe")
    return mode


def policy_hash(recipe_id):
    return canonical_hash({"mode": MODE, "schemaVersion": 1, "targets": TARGETS[recipe_id]})


@dataclass(frozen=True)
class ScopedProposal:
    patch: dict
    provenance: dict


class ExpressionScope:
    def __init__(self, recipe_id, files, allowed):
        validate_edit_mode(recipe_id, MODE)
        policy = TARGETS[recipe_id]
        if not allowed or len(set(allowed)) != len(allowed) or not set(allowed) <= policy.keys():
            raise ValueError("Owned files do not match the reviewed expression scope")
        self.files = dict(files)
        self.targets = {path: policy[path] for path in sorted(allowed)}
        self.base_hash = snapshot(files)
        self.scope = compiler("describe-expression-scope", files=self.files, targets=self.targets)
        self.scope_hash = canonical_hash(self.scope)

    def schema(self):
        targets = self.scope["targets"]
        return {
            "type": "object",
            "additionalProperties": False,
            "required": ["base_hash", "scope_hash", "edits"],
            "properties": {
                "base_hash": {"type": "string", "enum": [self.base_hash]},
                "scope_hash": {"type": "string", "enum": [self.scope_hash]},
                "edits": {
                    "type": "array",
                    "maxItems": len(targets),
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["path", "symbol", "expected_hash", "content"],
                        "properties": {
                            "path": {"type": "string", "enum": [t["path"] for t in targets]},
                            "symbol": {"type": "string", "enum": [t["symbol"] for t in targets]},
                            "expected_hash": {
                                "type": "string",
                                "enum": [t["expressionHash"] for t in targets],
                            },
                            "content": {"type": "string", "maxLength": 64000},
                        },
                    },
                },
            },
        }

    def materialize(self, proposal):
        if (
            not isinstance(proposal, dict)
            or set(proposal) != {"base_hash", "scope_hash", "edits"}
            or proposal["base_hash"] != self.base_hash
            or proposal["scope_hash"] != self.scope_hash
            or not isinstance(proposal["edits"], list)
        ):
            raise ValueError("Invalid or stale scoped response")
        result = compiler(
            "materialize-expression-scope",
            files=self.files,
            targets=self.targets,
            scope=self.scope,
            edits=proposal["edits"],
        )
        patch = {"base_hash": self.base_hash, "edits": result["edits"]}
        provenance = {
            "schemaVersion": 1,
            "mode": MODE,
            "scopeHash": self.scope_hash,
            "scope": self.scope,
            "sourceHash": self.base_hash,
            "proposalOrigin": "caller-supplied-expression",
            "application": "deterministic-typescript-expression-replacement-v1",
            "modelResponse": proposal,
            "modelResponseHash": canonical_hash(proposal),
            "materializedPatchHash": canonical_hash(patch),
            "operations": result["operations"],
            "semanticTransformationByHost": False,
        }
        return ScopedProposal(patch, provenance)
