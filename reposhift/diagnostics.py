"""Structured evidence for plain tsc errors; unknown failures remain unclassified."""

import json
import re

from .core import digest

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
TSC = re.compile(r"^(.+?)\((\d+),(\d+)\): error (TS\d+): (.+)$", re.MULTILINE)


def typescript_build_diagnostics(output: str) -> dict | None:
    records = []
    for match in TSC.finditer(ANSI.sub("", output)):
        path, line, column, identity, message = match.groups()
        records.append(
            {
                "language": "typescript",
                "tool": "tsc",
                "stage": "build",
                "category": "compiler",
                "file": path,
                "line": int(line),
                "column": int(column),
                "errorIdentity": identity,
                "message": message,
                "symbols": [],
                "causes": [],
                "retryable": False,
                "repairEligible": True,
            }
        )
    if not records:
        return None
    # Keep multiplicity: fixing one of two identical errors is progress. Locations
    # alone can shift after unrelated edits and do not establish compiler progress.
    identities = sorted((r["file"], r["errorIdentity"], r["message"]) for r in records)
    return {
        "schemaVersion": 1,
        "records": records,
        "fingerprint": digest(json.dumps(identities, separators=(",", ":"))),
    }


def record_build_progress(checkpoint: dict, diagnostics: dict | None, failed: bool) -> None:
    previous = checkpoint.pop("lastCompilerFailure", None)
    if not failed or diagnostics is None:
        return
    current = {"fingerprint": diagnostics["fingerprint"], "repairRound": checkpoint["repairs"]}
    checkpoint["lastCompilerFailure"] = current
    if (
        previous
        and previous["fingerprint"] == current["fingerprint"]
        and previous["repairRound"] < current["repairRound"]
    ):
        raise RuntimeError("Repair made no compiler diagnostic progress; refusing another model repair")
