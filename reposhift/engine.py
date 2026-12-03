"""Durable execution identity, independent of patch/model implementation hashes."""

import re

ENGINE = "python"
PROTOCOL_VERSION = 1
DEFAULT_SCHEMA = "reposhift_python_v1"
OWN_RUN = f"engine='{ENGINE}' AND protocol_version={PROTOCOL_VERSION}"


def has_search_path(options: str) -> bool:
    return bool(re.search(r"(?:^|\s)(?:-c\s*|--)?search_path(?:=|\s)", options))


def assert_compatible(run: dict | None) -> None:
    if not run or run.get("engine") != ENGINE or run.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(
            "Job engine/protocol mismatch; automatic adoption or cross-version resume is forbidden"
        )
