"""Reproduce offline negative controls for both reviewed Retry API profiles."""

import argparse
import json
import re
import shutil
import subprocess
import time
import uuid
from codecs import BOM_UTF8
from pathlib import Path
from unittest.mock import patch

import libcst as cst
from libcst.metadata import ByteSpanPositionProvider, MetadataWrapper

from reposhift import core
from reposhift.migration import build_receipt, migration_assertions
from reposhift.python_retry import CAPABILITY, analyze, capability_hash
from reposhift.transformations import deterministic_patch

_MISSING_LEGACY_API = re.compile(
    r"^(?:TypeError: Retry\.__init__\(\) got an unexpected keyword argument ['\"]method_whitelist['\"]"
    r"|AttributeError: type object ['\"]Retry['\"] has no attribute ['\"]DEFAULT_METHOD_WHITELIST['\"])$",
    re.MULTILINE,
)
_WRONG_POLICY = re.compile(r"^AssertionError: mounted retry configuration:", re.MULTILINE)
_NO_UPSTREAM_REPORT = re.compile(
    r"^(?:FileNotFoundError: .*['\"]/tmp/upstream-baseline\.xml['\"]"
    r"|ValueError: Original test identities or completion counts changed)$",
    re.MULTILINE,
)
_NO_INDEPENDENT_REPORT = re.compile(
    r"^ValueError: Independent Retry checks did not complete exactly once$", re.MULTILINE
)
_UPSTREAM_MARKER = "REPOSHIFT_PYTHON_TESTS:"


def _copy(source, root, name):
    destination = root / name
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    return destination


def _require_static(root, manifest, expected):
    if migration_assertions(core.tree(root), manifest) is not expected:
        raise ValueError(f"{root.name} did not have the expected source and dependency assertions")


def _restore_last_legacy_name(root, manifest):
    occurrences = analyze(core.tree(root), manifest["sourcePaths"])["occurrences"]
    if not occurrences:
        raise ValueError("Incomplete control has no resolved modern Retry identifier to reverse")
    last = occurrences[-1]
    legacy_name = {modern: old for old, modern in CAPABILITY["renames"].items()}.get(last["name"])
    path = root / last["path"]
    raw = path.read_bytes()
    start, end = last["start"], last["end"]
    if legacy_name is None or raw[start:end] != last["name"].encode("ascii"):
        raise ValueError("Incomplete control could not identify the exact modern Retry identifier")
    path.write_bytes(raw[:start] + legacy_name.encode("ascii") + raw[end:])


class _ArgumentRanges(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (ByteSpanPositionProvider,)

    def __init__(self, keyword_offsets, bom_size):
        self.keyword_offsets = keyword_offsets
        self.bom_size = bom_size
        self.ranges = {}

    def visit_Arg(self, arg):
        if arg.keyword is None or arg.keyword.value != CAPABILITY["renames"]["method_whitelist"]:
            return
        offset = self.get_metadata(ByteSpanPositionProvider, arg.keyword).start + self.bom_size
        if offset in self.keyword_offsets:
            value = self.get_metadata(ByteSpanPositionProvider, arg.value)
            start = value.start + self.bom_size
            self.ranges[offset] = (start, start + value.length)


def _remove_post(root, manifest):
    occurrences = analyze(core.tree(root), manifest["sourcePaths"])["occurrences"]
    modern_keyword = CAPABILITY["renames"]["method_whitelist"]
    selected = {}
    for item in occurrences:
        if item["kind"] == "retry-keyword" and item["name"] == modern_keyword:
            selected.setdefault(item["path"], set()).add(item["start"])
    if not selected:
        raise ValueError("Wrong-policy control has no resolved modern Retry method argument")
    for name, offsets in selected.items():
        path = root / name
        raw = path.read_bytes()
        bom_size = len(BOM_UTF8) if raw.startswith(BOM_UTF8) else 0
        visitor = _ArgumentRanges(offsets, bom_size)
        MetadataWrapper(cst.parse_module(raw[bom_size:])).visit(visitor)
        if visitor.ranges.keys() != offsets:
            raise ValueError("Wrong-policy control could not identify each owned Retry argument")
        for start, end in sorted(visitor.ranges.values(), reverse=True):
            raw = raw[:start] + b"(" + raw[start:end] + b") - {'POST'}" + raw[end:]
        path.write_bytes(raw)


def _full_check(root, profile, phase, image, record, checker=None):
    """Retain full output while reusing the coordinator's actual sandbox arguments."""
    canonical_command = core.command

    def capture(argv, **kwargs):
        if argv[:2] != ["docker", "run"]:
            return canonical_command(argv, **kwargs)
        if checker is not None:
            mount = f"type=bind,source={checker.resolve()},target=/opt/reposhift/behavior.py,readonly"
            argv = [*argv[:-2], "--mount", mount, *argv[-2:]]
        result = subprocess.run(
            argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, check=False
        )
        measured = {"code": result.returncode, "output": result.stdout.decode("utf-8", errors="replace")}
        record.update(measured)
        return measured

    # Only this standalone script swaps the callback, and every phase runs serially.
    with patch.object(core, "command", capture):
        return core.check(root, profile, phase, image)


def _require_visible_completion(output, manifest):
    expected = json.loads((core.recipe_root(manifest["id"]) / "expected-tests.json").read_text())["counts"]
    reports = [
        json.loads(line[len(_UPSTREAM_MARKER) :])
        for line in output.splitlines()
        if line.startswith(_UPSTREAM_MARKER)
    ]
    if len(reports) != 2 or any(
        {"environment": label, **expected} not in reports for label in ("baseline", "target")
    ):
        raise ValueError("Wrong-policy control did not complete both full original test suites")


class _Controls:
    def __init__(self, manifest, identity, report, report_path):
        self.manifest = manifest
        self.identity = identity
        self.report = report
        self.report_path = report_path

    def phase(self, root, control, phase, *, rejected_by=None, checker=None):
        started = time.monotonic_ns()
        expected = "reject" if rejected_by is not None else "pass"
        record = {
            **self.identity,
            "control": control,
            "phase": phase,
            "inputSnapshot": core.snapshot(core.tree(root)),
            "expected": expected,
        }
        if checker is not None:
            record["checkerSha256"] = core.digest(checker.read_bytes())
        try:
            result = _full_check(
                root, self.manifest["id"], phase, self.identity["runnerImage"], record, checker
            )
            record.update(result)
            if rejected_by is not None:
                if result["code"] == 0 or not rejected_by.search(result["output"]):
                    raise ValueError("Expected rejection diagnostic was not observed")
                record["outcome"] = "expected-rejection"
            else:
                if result["code"]:
                    raise ValueError("Expected successful phase reported a failure")
                if phase == "build":
                    build_receipt(result, self.manifest)
                if phase == "visible":
                    _require_visible_completion(result["output"], self.manifest)
                record["outcome"] = "passed"
        except (Exception, KeyboardInterrupt) as exc:
            record.update(outcome="unexpected-result", error=str(exc) or type(exc).__name__)
            if isinstance(exc, subprocess.TimeoutExpired) and isinstance(exc.output, bytes):
                record["output"] = exc.output.decode("utf-8", errors="replace")
            raise
        finally:
            record.setdefault("durationMs", (time.monotonic_ns() - started) // 1_000_000)
            self.report["phases"].append(record)
            core.atomic_json(self.report_path, self.report)
            print(f"{self.manifest['id']} {control} {phase} {record['outcome']}", flush=True)


def _verify(profile, output, report, report_path):
    manifest = core.recipe(profile)
    profile_output = output / profile
    original = profile_output / "original"
    original.mkdir(parents=True)
    core.prepare_source(
        {
            "recipe": profile,
            "provider": "deterministic",
            "configuration": "C",
            "repository": manifest["source"]["repository"],
            "baseRef": manifest["source"]["commit"],
        },
        manifest,
        original,
    )
    image = core.resolve_image(profile)
    identity = {
        "profile": profile,
        "sourceCommit": manifest["source"]["commit"],
        "sourceTree": manifest["source"]["tree"],
        "profileHash": core.snapshot(core.profile_materials(profile)),
        "capabilityHash": capability_hash(),
        "runnerImage": image,
    }
    controls = _Controls(manifest, identity, report, report_path)
    _require_static(original, manifest, False)
    controls.phase(original, "original-on-new-urllib3", "hidden", rejected_by=_MISSING_LEGACY_API)

    correct = _copy(original, profile_output, "correct")
    patch_data = deterministic_patch(core.tree(correct), manifest)
    core.apply_patch(correct, patch_data, manifest["allowedFiles"], manifest["allowedNewFiles"])
    _require_static(correct, manifest, True)

    incomplete = _copy(correct, profile_output, "incomplete-renames")
    _restore_last_legacy_name(incomplete, manifest)
    _require_static(incomplete, manifest, False)
    controls.phase(incomplete, "incomplete-renames", "hidden", rejected_by=_MISSING_LEGACY_API)

    wrong = _copy(correct, profile_output, "lost-post")
    _remove_post(wrong, manifest)
    _require_static(wrong, manifest, True)
    controls.phase(wrong, "lost-post", "build")
    controls.phase(wrong, "lost-post", "visible")
    controls.phase(wrong, "lost-post", "hidden", rejected_by=_WRONG_POLICY)

    early_upstream = _copy(correct, profile_output, "upstream-zero-exit")
    with (early_upstream / "tests" / "conftest.py").open("ab") as conftest:
        conftest.write(b"\n\ndef pytest_collection_finish(session):\n    import os\n\n    os._exit(0)\n")
    controls.phase(early_upstream, "upstream-zero-exit", "visible", rejected_by=_NO_UPSTREAM_REPORT)

    checker = profile_output / "independent-checker-zero-exit.py"
    checker.write_bytes(b"import os\n\nos._exit(0)\n")
    controls.phase(
        correct,
        "independent-checker-zero-exit",
        "hidden",
        rejected_by=_NO_INDEPENDENT_REPORT,
        checker=checker,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, help="New directory for retained checkouts and the JSON report"
    )
    parser.add_argument(
        "--profiles",
        nargs="+",
        choices=sorted(core.RETRY_PROFILE_IDS),
        default=sorted(core.RETRY_PROFILE_IDS),
    )
    args = parser.parse_args()
    if len(args.profiles) != len(set(args.profiles)):
        parser.error("Choose each profile at most once")
    output = args.output or core.ROOT / "reports" / "local" / f"retry-controls-{uuid.uuid4()}"
    try:
        output.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error("The output directory already exists")
    output = output.resolve()
    report_path = output / "results.json"
    report = {"schemaVersion": 1, "status": "running", "requestedProfiles": args.profiles, "phases": []}
    core.atomic_json(report_path, report)
    profile = None
    try:
        for profile in args.profiles:
            _verify(profile, output, report, report_path)
    except (Exception, KeyboardInterrupt) as exc:
        report.update(status="failed", error=str(exc) or type(exc).__name__, interruptedProfile=profile)
        print(f"Retry controls stopped. Results retained at {report_path}")
        return 1
    else:
        report["status"] = "passed"
        print(f"Retry controls completed. Results retained at {report_path}")
        return 0
    finally:
        core.atomic_json(report_path, report)


if __name__ == "__main__":
    raise SystemExit(main())
