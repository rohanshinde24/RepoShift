"""Source-bound typed Retry repairs using the registered semantic transformation."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import core, python_retry


class RetryRepairAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    tool: Literal["modernize_retry_api"]
    path: str
    sourceHash: str = Field(pattern=r"^[0-9a-f]{64}$")
    capabilityHash: str = Field(pattern=r"^[0-9a-f]{64}$")


def compatibility_diagnostics(files, allowed, environments):
    analysis = python_retry.analyze(files, allowed)
    renames = python_retry.CAPABILITY["renames"]
    issues = []
    for occurrence in analysis["occurrences"]:
        replacement = renames.get(occurrence["name"])
        if replacement is None:
            continue
        field = "constructorParameters" if occurrence["kind"] == "retry-keyword" else "classAttributes"
        supported = all(replacement in env["retryApi"][field] for env in environments.values())
        issues.append(
            {
                **occurrence,
                "replacement": replacement,
                "unsupportedEnvironments": [
                    label
                    for label, env in environments.items()
                    if occurrence["name"] not in env["retryApi"][field]
                ],
                "replacementSupportedInAllEnvironments": supported,
            }
        )

    eligible = {item["path"] for item in issues}
    eligible = {
        path
        for path in eligible
        if all(item["replacementSupportedInAllEnvironments"] for item in issues if item["path"] == path)
    }
    actions = [
        RetryRepairAction(
            tool="modernize_retry_api",
            path=path,
            sourceHash=core.digest(files[path]),
            capabilityHash=python_retry.capability_hash(),
        ).model_dump()
        for path in sorted(eligible)
    ]
    return {"issues": issues, "availableActions": actions}


def apply_action(expected, proposal, allowed):
    if not isinstance(proposal, dict) or set(proposal) != {"actions"}:
        raise ValueError("Typed repair requires exactly an actions list; source replacements are forbidden")
    actions = proposal["actions"]
    if not isinstance(actions, list) or len(actions) != 1:
        raise ValueError("One source-bound repair action is allowed per round")
    action = RetryRepairAction.model_validate(actions[0])
    if action.path not in allowed or action.path not in expected:
        raise ValueError("Repair action is outside owned sources")
    raw, mode = expected[action.path]
    if action.sourceHash != core.digest(raw) or action.capabilityHash != python_retry.capability_hash():
        raise ValueError("Repair action source or capability changed")
    patch = python_retry.transform({action.path: raw.decode("utf-8")}, [action.path])
    if not patch["edits"]:
        raise ValueError("Typed repair made no progress")
    updated = dict(expected)
    updated[action.path] = (patch["edits"][0]["content"].encode("utf-8"), mode)
    return updated
