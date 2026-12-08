"""Shared offline verification protocol for source-bound Retry API migrations."""

import csv
import hashlib
import io
import json
import os
import secrets
import shutil
import stat
import subprocess
import sys
import zipfile
from base64 import urlsafe_b64encode
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

HERE = Path("/opt/reposhift")
WORK = Path("/tmp/repository")
MANIFEST = json.loads((HERE / "manifest.json").read_text())
EXPECTED = json.loads((HERE / "expected-tests.json").read_text())
BEHAVIOR = json.loads((HERE / "baseline-behavior.json").read_text())
PYTHONS = {"baseline": "/opt/baseline/bin/python", "target": "/opt/target/bin/python"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def env(root=WORK):
    result = {
        **os.environ,
        "PYTHONPATH": str(HERE) + ":" + str(root),
        "DATABRICKS_CLI_MAIN_CHECKOUT": "/opt/reference",
    }
    if MANIFEST.get("cookieClock"):
        result["REPOSHIFT_CASSETTE_INVENTORY"] = str(HERE / "cassette-inventory.json")
    return result


def run(python, args, *, root=WORK, capture=False):
    return subprocess.run(
        [python, *args], cwd=WORK, env=env(root), timeout=100, capture_output=capture, text=capture
    )


def require(result, diagnostic):
    if result.returncode:
        if result.stdout:
            print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        raise RuntimeError(diagnostic)


def _record_rows(raw, record_name):
    rows = {}
    try:
        for row in csv.reader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True):
            if len(row) != 3 or not row[0] or row[0] in rows:
                raise ValueError("Malformed or duplicate wheel RECORD row")
            rows[row[0]] = row[1:]
    except (csv.Error, UnicodeError) as exc:
        raise ValueError("Malformed wheel RECORD") from exc
    if rows.pop(record_name, None) != ["", ""]:
        raise ValueError("Malformed wheel RECORD self entry")
    return rows


def _require_record_hash(name, raw, row):
    encoded, size = row
    algorithm, separator, checksum = encoded.partition("=")
    try:
        fingerprint = hashlib.new(algorithm, raw)
    except ValueError as exc:
        raise ValueError(f"Malformed wheel RECORD hash for {name}") from exc
    if (
        not separator
        or fingerprint.digest_size < 32
        or checksum != urlsafe_b64encode(fingerprint.digest()).rstrip(b"=").decode("ascii")
        or (size and size != str(len(raw)))
    ):
        raise ValueError(f"Wheel RECORD does not match archive content for {name}")


def wheel_receipt(wheel):
    """Hash every payload entry, omitting only the distribution's validated RECORD."""
    with zipfile.ZipFile(wheel) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        if len(members) != len(names):
            raise ValueError("Duplicate wheel entries")
        for member in members:
            name = member.filename.removesuffix("/")
            path = PurePosixPath(name)
            if (
                member.filename != member.orig_filename
                or not name
                or name == "."
                or "\\" in name
                or path.is_absolute()
                or path.as_posix() != name
                or ".." in path.parts
            ):
                raise ValueError("Malformed wheel entry path")
        metadata_names = [
            name for name in names if name.count("/") == 1 and name.endswith(".dist-info/METADATA")
        ]
        if len(metadata_names) != 1:
            raise ValueError("Missing unique wheel metadata")
        metadata_name = metadata_names[0]
        record_name = metadata_name.removesuffix("METADATA") + "RECORD"
        if record_name not in names:
            raise ValueError("Missing distribution wheel RECORD")
        for name in (metadata_name, record_name):
            member = archive.getinfo(name)
            mode = stat.S_IFMT(member.external_attr >> 16) if member.create_system == 3 else 0
            if mode not in {0, stat.S_IFREG} or any(path.startswith(name + "/") for path in names):
                raise ValueError("Malformed distribution wheel METADATA or RECORD entry")
        rows = _record_rows(archive.read(record_name), record_name)
        payload = [member for member in members if not member.is_dir() and member.filename != record_name]
        signatures = {record_name + ".jws", record_name + ".p7s"}
        if rows.keys() != {member.filename for member in payload} - signatures:
            raise ValueError("Wheel RECORD does not match archive membership")
        files = {}
        raw = archive.read(metadata_name)
        for member in payload:
            content = raw if member.filename == metadata_name else archive.read(member)
            if member.filename in rows:
                _require_record_hash(member.filename, content, rows[member.filename])
            files[member.filename] = sha(content)
    metadata = BytesParser().parsebytes(raw)
    if (
        metadata.defects
        or any(
            len(values := metadata.get_all(field, [])) != 1 or not values[0].strip()
            for field in ("Metadata-Version", "Name", "Version")
        )
        or len(metadata.get_all("Requires-Python", [])) > 1
    ):
        raise ValueError("Malformed or duplicate wheel distribution metadata")
    protected, skipping, headers = [], False, True
    for line in raw.splitlines(keepends=True):
        if headers and line.strip() == b"":
            headers, skipping = False, False
        if headers and line.lower().startswith(b"requires-dist:"):
            skipping = True
            continue
        if headers and skipping and line.startswith((b" ", b"\t")):
            continue
        skipping = False
        protected.append(line)
    return {
        "kind": "python-source-build-v1",
        "wheelFiles": files,
        "metadata": {
            "name": metadata["Name"],
            "version": metadata["Version"],
            "requiresPython": metadata["Requires-Python"],
            "requiresDist": sorted(metadata.get_all("Requires-Dist", [])),
            "protectedMetadataSha256": sha(b"".join(protected)),
        },
    }


def build(python):
    shutil.rmtree(WORK / "dist", ignore_errors=True)
    require(run(python, ["-m", "compileall", "-q", MANIFEST["packageDirectory"]]), "Compilation failed")
    require(run(python, ["-m", "build", "--no-isolation"]), "Original package build failed")
    wheels = list((WORK / "dist").glob("*.whl"))
    if len(wheels) != 1:
        raise ValueError("Expected exactly one built wheel")
    return wheel_receipt(wheels[0]), wheels[0]


def upstream(python, label):
    report = Path("/tmp") / ("upstream-" + label + ".xml")
    args = ["-m", "pytest", "tests", "-q", "--junitxml=" + str(report)]
    if MANIFEST.get("cookieClock"):
        args += ["-p", "cookie_clock", "--block-network", "--record-mode=none", "--cov-report", "term"]
    else:
        args += ["--cov=./"]
    require(run(python, ["-m", "pip", "check"]), "Dependency inconsistency")
    require(run(python, args), "Original upstream tests failed")
    root = ElementTree.parse(report).getroot()
    counts = {
        key: sum(int(suite.get(key, 0)) for suite in root.iter("testsuite"))
        for key in ("tests", "failures", "errors", "skipped")
    }
    cases = [
        {
            "class": case.get("classname"),
            "name": case.get("name"),
            "skipped": case.find("skipped") is not None,
        }
        for case in root.iter("testcase")
    ]

    def key(c):
        return (c["class"] or "", c["name"] or "", c["skipped"])

    if counts != EXPECTED["counts"] or sorted(cases, key=key) != sorted(EXPECTED["cases"], key=key):
        raise ValueError("Original test identities or completion counts changed")
    print("REPOSHIFT_PYTHON_TESTS:" + json.dumps({"environment": label, **counts}), flush=True)


def behavior(python, root=WORK):
    result = run(
        python, [str(HERE / "behavior.py"), str(root), MANIFEST["probeAdapter"]], root=root, capture=True
    )
    require(result, "Independent Retry behavior failed")
    prefix = "REPOSHIFT_RETRY_BEHAVIOR:"
    lines = [line[len(prefix) :] for line in result.stdout.splitlines() if line.startswith(prefix)]
    if len(lines) != 1:
        raise ValueError("Independent Retry checks did not complete exactly once")
    data = json.loads(lines[0])
    if data.get("completed") is not True or data.get("schema") != 1:
        raise ValueError("Incomplete independent Retry receipt")
    comparable = {key: data[key] for key in ("adapter", "policy", "cases")}
    if comparable != {key: BEHAVIOR[key] for key in comparable}:
        raise ValueError("Configured retry behavior differs from frozen original baseline")
    return data


def installed(python, label):
    _, wheel = build(python)
    destination = Path("/tmp") / ("installed-" + label)
    destination.mkdir()
    require(
        run(
            python,
            ["-m", "pip", "install", "--no-index", "--no-deps", "--target", str(destination), str(wheel)],
        ),
        "Offline candidate installation failed",
    )
    for name in MANIFEST["sourcePaths"]:
        if sha((destination / name).read_bytes()) != sha((WORK / name).read_bytes()):
            raise ValueError("Installed candidate differs from verified source")
    require(run(python, ["-m", "pip", "check"], root=destination), "Installed dependency inconsistency")
    return behavior(python, destination)


def main():
    phase = sys.argv[1]
    if phase not in {"baseline-build", "baseline-visible", "build", "visible", "hidden"}:
        raise ValueError("Unknown source profile phase")
    Path("/tmp/home").mkdir()
    shutil.copytree("/input", WORK, ignore=shutil.ignore_patterns(".git"))
    if phase in {"build", "baseline-build"}:
        receipt, _ = build(PYTHONS["baseline" if phase.startswith("baseline-") else "target"])
        print("REPOSHIFT_PYTHON_SOURCE_RESULT:" + json.dumps(receipt), flush=True)
    elif phase == "baseline-visible":
        upstream(PYTHONS["baseline"], "baseline")
        result = behavior(PYTHONS["baseline"])
        print("REPOSHIFT_RETRY_BASELINE:" + json.dumps(result), flush=True)
    elif phase == "visible":
        for label, python in PYTHONS.items():
            upstream(python, label)
    else:
        nonce = secrets.token_hex(32)
        receipts = {label: installed(python, label) for label, python in PYTHONS.items()}
        if len(receipts) != 2:
            raise ValueError("Missing independent environment verification")
        result = {
            "kind": "retry-independent-complete",
            "nonce": nonce,
            "environments": {label: data["environment"] for label, data in receipts.items()},
            "casesPerEnvironment": len(BEHAVIOR["cases"]),
        }
        print("REPOSHIFT_RETRY_COMPLETE:" + json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
