"""Freeze the pinned upstream excerpt tasks and their behavior probes."""

import argparse
import json
import re

from reposhift.core import ROOT, digest

SUITE = ROOT / "benchmarks/v5"


def main(force: bool = False) -> None:
    catalog_path = SUITE / "manifest.json"
    probe_path = SUITE / "probes/manifest.json"
    if not force and (catalog_path.exists() or probe_path.exists()):
        raise ValueError("v5 is already frozen; use --force only before held-out model evaluation")
    tasks = {}
    probes = {}
    repositories = set()
    for root in sorted((SUITE / "tasks").iterdir()):
        if not root.is_dir():
            continue
        manifest = json.loads((root / "manifest.json").read_text())
        source = manifest["source"]
        if manifest["id"] != root.name or manifest["family"] != "fs-native-promises":
            raise ValueError(f"Invalid task manifest: {root.name}")
        if source["repository"] in repositories:
            raise ValueError("Each v5 task needs a distinct upstream repository")
        if not re.fullmatch(r"[0-9a-f]{40}", source["commit"]) or not re.fullmatch(
            r"[0-9a-f]{40}", source["blob"]
        ):
            raise ValueError(f"Upstream source is not pinned: {root.name}")
        if source["license"] != "MIT" or not (root / "LICENSE.upstream").is_file():
            raise ValueError(f"Upstream license is missing: {root.name}")
        repositories.add(source["repository"])
        files = {
            path.relative_to(root).as_posix(): digest(path.read_bytes())
            for path in sorted(root.rglob("*"))
            if path.is_file()
        }
        tasks[root.name] = {
            "split": manifest["split"],
            "archetype": manifest["archetype"],
            "sourceRepository": source["repository"],
            "files": files,
        }
        probe = SUITE / "probes" / f"{manifest['archetype']}.cjs"
        if not probe.is_file():
            raise ValueError(f"Probe is missing: {root.name}")
        probes[manifest["archetype"]] = digest(probe.read_bytes())
    if len(tasks) != 3 or sorted(entry["split"] for entry in tasks.values()) != [
        "development",
        "held-out",
        "held-out",
    ]:
        raise ValueError("Expected one development and two held-out source excerpts")
    catalog_path.write_text(
        json.dumps(
            {"version": "v5", "kind": "adapted-upstream-excerpts", "tasks": tasks},
            indent=2,
        )
        + "\n"
    )
    probe_path.write_text(json.dumps({"version": "v5", "probes": probes}, indent=2) + "\n")
    print("Froze 3 v5 tasks from 3 upstream repositories")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    main(args.force)
