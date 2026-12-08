"""Data-only PyPI acquisition, followed by a network-disabled environment build."""

import re
import uuid
import zipfile
from email.parser import BytesParser

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name, parse_wheel_filename

from . import core
from .execution_preparation import MATRIX, REQUESTS

BASE = "python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1"
TOOLS = ["build==1.0.3", "pytest==7.4.4", "setuptools==68.2.2", "wheel==0.41.3", "packaging==23.2"]
# This trusted shim runs pip, not target code. It prevents transitive direct URLs,
# redirects and index configuration from extending the two-host HTTPS boundary.
ACQUIRE = """
import json, sys
from urllib.parse import urlsplit
from pip._vendor.requests.sessions import Session
from pip._vendor.requests.models import Response
from pip._internal.cli.main import main
send, iterate = Session.send, Response.iter_content
requests, received = 0, 0
def restricted(self, request, **kwargs):
    global requests
    parsed = urlsplit(request.url)
    requests += 1
    if (parsed.scheme != 'https' or parsed.hostname not in {'pypi.org','files.pythonhosted.org'}
            or parsed.port not in {None,443} or parsed.username or parsed.password or requests > 160):
        raise ValueError('PyPI acquisition origin/request budget violation')
    kwargs['verify'] = True
    return send(self, request, **kwargs)
def bounded(self, *args, **kwargs):
    global received
    for chunk in iterate(self, *args, **kwargs):
        received += len(chunk)
        if received > 256_000_000:
            raise ValueError('PyPI acquisition byte budget exceeded')
        yield chunk
Session.send, Response.iter_content = restricted, bounded
requirements = json.load(open('/inputs/requirements.json'))
raise SystemExit(main(['--isolated','--disable-pip-version-check','--no-cache-dir','download',
    '--index-url','https://pypi.org/simple','--only-binary=:all:','--retries','0',
    '--timeout','15','--progress-bar','off','--dest','/wheels', *requirements]))
"""


def freeze_wheels(directory):
    records, names, total = [], set(), 0
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.is_symlink() or path.suffix != ".whl":
            raise ValueError("Acquisition returned a non-wheel artifact")
        total += path.stat().st_size
        if total > 256_000_000 or len(records) >= 120:
            raise ValueError("Wheel closure exceeds its resource budget")
        name, version, _, _ = parse_wheel_filename(path.name)
        if name in names:
            raise ValueError("Duplicate distributions in the frozen wheel closure")
        with zipfile.ZipFile(path) as archive:
            metadata = [
                n for n in archive.namelist() if n.count("/") == 1 and n.endswith(".dist-info/METADATA")
            ]
            if len(metadata) != 1 or archive.getinfo(metadata[0]).file_size > 1_000_000:
                raise ValueError("Invalid acquired wheel metadata")
            parsed = BytesParser().parsebytes(archive.read(metadata[0]))
            if canonicalize_name(parsed["Name"]) != name or parsed["Version"] != str(version):
                raise ValueError("Wheel filename and distribution metadata disagree")
            for dependency in parsed.get_all("Requires-Dist", []):
                if Requirement(dependency).url:
                    raise ValueError("Transitive direct URL dependency is outside the acquisition boundary")
        names.add(name)
        records.append(
            {
                "filename": path.name,
                "name": name,
                "version": str(version),
                "sha256": core.digest(path.read_bytes()),
            }
        )
    if not records:
        raise ValueError("Empty wheel closure")
    (directory.parent / (directory.name + ".lock")).write_text(
        "".join(
            f"{record['name']}=={record['version']} --hash=sha256:{record['sha256']}\n" for record in records
        )
    )
    return records


def prepare_environment(contract, directory, *, guard, record):
    """No source tree, host credentials, Docker socket or target commands enter acquisition."""
    directory.mkdir(exist_ok=False)
    shim = directory / "acquire.py"
    shim.write_text(ACQUIRE)
    closures = {}
    for label, _, urllib3 in MATRIX:
        requirements = sorted(
            set(
                contract["requirements"][label]
                + TOOLS
                + [
                    f"urllib3=={urllib3}",
                    f"requests=={REQUESTS}",
                ]
            )
        )
        # The input originated in static declarations; validate again at the
        # network boundary instead of accepting pip command-line syntax.
        for value in requirements:
            parsed = Requirement(value)
            if parsed.url or parsed.extras or parsed.marker or value.startswith("-"):
                raise ValueError("Unconditional index requirements are required for acquisition")
        inputs = directory / (label + "-input")
        inputs.mkdir()
        core.atomic_json(inputs / "requirements.json", requirements)
        wheels = directory / label
        wheels.mkdir(mode=0o777)
        wheels.chmod(0o777)
        name = f"reposhift-wheel-data-{uuid.uuid4()}"
        args = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--pull",
            "never",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            "64",
            "--memory",
            "512m",
            "--cpus",
            "1",
            "--user",
            "1000:1000",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=256m",
            "--mount",
            f"type=bind,source={inputs.resolve()},target=/inputs,readonly",
            "--mount",
            f"type=bind,source={shim.resolve()},target=/acquire.py,readonly",
            "--mount",
            f"type=bind,source={wheels.resolve()},target=/wheels",
            "--entrypoint",
            "python",
            BASE,
            "-I",
            "-B",
            "/acquire.py",
        ]
        try:
            result = core.command(args, timeout=150, guard=guard)
            record(f"wheel-acquisition-{label}", result)
        finally:
            core.command(["docker", "rm", "-f", name], timeout=15)
        if result["code"]:
            raise RuntimeError(f"Data-only {label} wheel resolution failed")
        closures[label] = freeze_wheels(wheels)
        record(f"wheel-closure-{label}", closures[label])

    def non_retry(rows):
        return {(r["name"], r["version"], r["sha256"]) for r in rows if r["name"] != "urllib3"}

    if non_retry(closures["baseline"]) != non_retry(closures["target"]):
        raise ValueError("Environment resolution changed dependencies beyond urllib3")
    dockerfile = f"FROM {BASE}\nCOPY baseline/ /wheels/baseline/\nCOPY target/ /wheels/target/\n"
    dockerfile += "COPY baseline.lock target.lock /locks/\n"
    for label, _, _ in MATRIX:
        dockerfile += (
            f"RUN python -m venv /opt/{label} && /opt/{label}/bin/pip install --no-index "
            f"--find-links=/wheels/{label} --require-hashes -r /locks/{label}.lock "
            f"&& /opt/{label}/bin/pip check\n"
        )
    (directory / "Dockerfile").write_text(dockerfile)
    image_file = directory / "image.id"
    result = core.command(
        [
            "docker",
            "build",
            "--network",
            "none",
            "--pull=false",
            "--iidfile",
            str(image_file),
            str(directory),
        ],
        timeout=180,
        guard=guard,
    )
    record("offline-environment-build", result)
    image = image_file.read_text().strip() if image_file.exists() else ""
    if result["code"] or not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise RuntimeError("Offline environment build did not return an immutable image")
    record(
        "prepared-environment",
        {"id": image, "closures": closures, "acquisitionShimSha256": core.digest(ACQUIRE)},
    )
    return image
