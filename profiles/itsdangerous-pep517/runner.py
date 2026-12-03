"""Trusted profile commands; generation never selects arbitrary commands or environments."""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree

WORK = Path("/tmp/repository")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def run(arguments, *, capture=False, env=None):
    return subprocess.run(
        arguments, cwd=WORK, env=env, timeout=100, check=False, capture_output=capture, text=capture
    )


def package_receipt():
    wheels = list((WORK / "dist").glob("*.whl"))
    sdists = list((WORK / "dist").glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise ValueError("Exactly one completed wheel and sdist are required")
    with zipfile.ZipFile(wheels[0]) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate wheel members")
        wheel_files = {name: sha(archive.read(name)) for name in names if not name.endswith("/RECORD")}
    with tarfile.open(sdists[0]) as archive:
        sdist_files = {}
        sources = None
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile() or "/" not in member.name:
                raise ValueError("Unsafe source-distribution member")
            relative = member.name.split("/", 1)[1]
            if relative in sdist_files or relative.startswith("/") or ".." in Path(relative).parts:
                raise ValueError("Invalid source-distribution path")
            content = archive.extractfile(member).read()
            sdist_files[relative] = sha(content)
            if relative == "src/itsdangerous.egg-info/SOURCES.txt":
                sources = sorted(content.decode().splitlines())
        if sources is None:
            raise ValueError("Source-distribution file manifest is missing")
    return {
        "kind": "package-build-v1",
        "wheelFiles": wheel_files,
        "sdistFiles": sdist_files,
        "sdistSources": sources,
    }


def main():
    phase = sys.argv[1]
    if phase not in {"build", "visible", "hidden"}:
        raise ValueError("Unknown profile phase")
    shutil.copytree("/input", WORK, ignore=shutil.ignore_patterns(".git"))
    if phase == "visible":
        env = {**os.environ, "PYTHONPATH": str(WORK / "src")}
        compilation = run([sys.executable, "-m", "compileall", "-q", "src"], env=env)
        if compilation.returncode:
            raise SystemExit(compilation.returncode)
        result = run([sys.executable, "-m", "pytest", "-q", "--junitxml=/tmp/upstream.xml"], env=env)
        report = ElementTree.parse("/tmp/upstream.xml")
        counts = {
            name: sum(int(suite.get(name, 0)) for suite in report.iter("testsuite"))
            for name in ("tests", "failures", "errors", "skipped")
        }
        if result.returncode or counts != {"tests": 297, "failures": 0, "errors": 0, "skipped": 0}:
            raise RuntimeError(f"Original upstream tests failed or did not complete: {counts}")
        print(json.dumps({"kind": "upstream-tests-v1", **counts}))
        return
    result = run([sys.executable, "-m", "build", "--no-isolation"])
    if result.returncode:
        raise SystemExit(result.returncode)
    receipt = package_receipt()
    if phase == "build":
        print("REPOSHIFT_PACKAGE_RESULT:" + json.dumps(receipt))
        return
    nonce = secrets.token_hex(32)
    result = run(
        [sys.executable, "/checks/check.py", str(WORK)],
        capture=True,
        env={**os.environ, "REPOSHIFT_CHECK_NONCE": nonce},
    )
    if result.returncode:
        raise RuntimeError("Independent installed-wheel checks failed")
    lines = result.stdout.splitlines()
    if len(lines) != 1 or json.loads(lines[0]) != {"kind": "package-check-complete", "nonce": nonce}:
        raise RuntimeError("Independent verification did not complete")


if __name__ == "__main__":
    main()
