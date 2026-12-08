"""Reject malformed distribution bookkeeping and protect similarly named payload files."""

import csv
import hashlib
import importlib.util
import io
import json
import zipfile
from base64 import urlsafe_b64encode
from pathlib import Path

import pytest

from reposhift.core import RETRY_FAMILY
from reposhift.migration import compare_profile_builds, python_source_build_receipt

RUNNER = Path(__file__).resolve().parents[1] / "profiles" / "python-retry-shared" / "runner.py"
DIST = "example-1.0.dist-info"
METADATA = f"{DIST}/METADATA"
RECORD = f"{DIST}/RECORD"
SOURCE = "pkg/retry.py"
ORIGINAL = b"methods = {'POST'}\n"
UPDATED = b"allowed_methods = {'POST'}\n"
METADATA_BYTES = b"Metadata-Version: 2.1\nName: example\nVersion: 1.0\nRequires-Dist: requests>=2\n"
PAYLOAD = {
    "pkg/RECORD": b"ordinary application data",
    "pkg/decoy-1.0.dist-info/RECORD": b"nested record data",
    "pkg/decoy-1.0.dist-info/METADATA": b"nested metadata data",
    "decoy-1.0.dist-info/RECORD": b"unrelated root record data",
    SOURCE: ORIGINAL,
    METADATA: METADATA_BYTES + b"\nProtected description\n",
    f"{DIST}/WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
}


@pytest.fixture(params=["frozen-profile", "runtime-plan"])
def wheel_receipt(monkeypatch, request):
    if request.param == "runtime-plan":
        from reposhift.wheel_integrity import wheel_receipt

        return wheel_receipt

    # Import only the pure reader. The real verification runner loads immutable image files at startup.
    def read_text(path, *args, **kwargs):
        if path.parent == Path("/opt/reposhift"):
            return "{}"
        return original(path, *args, **kwargs)

    original = Path.read_text
    monkeypatch.setattr(Path, "read_text", read_text)
    spec = importlib.util.spec_from_file_location("retry_wheel_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.wheel_receipt


def record_file(payload):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    for path, content in payload.items():
        fingerprint = urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode("ascii")
        writer.writerow((path, "sha256=" + fingerprint, len(content)))
    writer.writerow((RECORD, "", ""))
    return output.getvalue().encode("utf-8")


def write_wheel(path, payload, *, record=True):
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in payload.items():
            archive.writestr(name, content)
        if record:
            archive.writestr(RECORD, record_file(payload) if record is True else record)
    return path


def build_output(receipt):
    return {"code": 0, "output": "REPOSHIFT_PYTHON_SOURCE_RESULT:" + json.dumps(receipt)}


def test_inventory_omits_only_the_record_of_the_real_distribution(tmp_path, wheel_receipt):
    wheel = write_wheel(tmp_path / "example.whl", PAYLOAD)
    receipt = wheel_receipt(wheel)
    assert receipt["wheelFiles"] == {
        name: hashlib.sha256(content).hexdigest() for name, content in PAYLOAD.items()
    }
    assert python_source_build_receipt(build_output(receipt)) == receipt


def test_protected_nested_entries_survive_the_host_comparison(tmp_path, wheel_receipt):
    before = wheel_receipt(write_wheel(tmp_path / "baseline.whl", PAYLOAD))
    candidate = {
        **PAYLOAD,
        SOURCE: UPDATED,
        METADATA: METADATA_BYTES + b"Requires-Dist: urllib3>=1.26.7,<3\n\nProtected description\n",
    }
    files = {SOURCE: UPDATED.decode()}
    manifest = {"family": RETRY_FAMILY, "sourcePaths": [SOURCE]}
    receipt = wheel_receipt(write_wheel(tmp_path / "candidate.whl", candidate))
    assert compare_profile_builds(before, build_output(receipt), files, manifest)["passed"]
    for name in PAYLOAD.keys() - {SOURCE, METADATA, f"{DIST}/WHEEL"}:
        tampered = {**candidate, name: b"changed protected payload"}
        receipt = wheel_receipt(write_wheel(tmp_path / "tampered.whl", tampered))
        assert compare_profile_builds(before, build_output(receipt), files, manifest) == {
            "passed": False,
            "diagnostic": "Protected Python wheel content changed",
        }


@pytest.mark.parametrize("member", [METADATA, RECORD])
def test_duplicate_distribution_entries_fail_closed(tmp_path, wheel_receipt, member):
    wheel = write_wheel(tmp_path / "duplicate.whl", PAYLOAD)
    with zipfile.ZipFile(wheel, "a") as archive, pytest.warns(UserWarning, match="Duplicate name"):
        archive.writestr(member, b"duplicate")
    with pytest.raises(ValueError, match="Duplicate wheel entries"):
        wheel_receipt(wheel)


@pytest.mark.parametrize(
    "difference,diagnostic",
    [
        ("missing-record", "Missing distribution wheel RECORD"),
        ("nested-only-metadata", "Missing unique wheel metadata"),
        ("duplicate-top-level-metadata", "Missing unique wheel metadata"),
        ("duplicate-name-header", "duplicate wheel distribution metadata"),
        ("record-as-symlink", "Malformed distribution wheel METADATA or RECORD"),
        ("metadata-as-directory", "Malformed distribution wheel METADATA or RECORD"),
        ("malformed-record-csv", "Malformed wheel RECORD"),
        ("duplicate-record-row", "duplicate wheel RECORD row"),
        ("missing-record-self-entry", "Malformed wheel RECORD self entry"),
        ("missing-payload-row", "archive membership"),
        ("wrong-record-hash", "does not match archive content"),
    ],
)
def test_malformed_metadata_and_record_fail_closed(tmp_path, wheel_receipt, difference, diagnostic):
    payload = PAYLOAD.copy()
    record = True
    if difference == "missing-record":
        record = False
    elif difference == "nested-only-metadata":
        del payload[METADATA]
    elif difference == "duplicate-top-level-metadata":
        payload["decoy-1.0.dist-info/METADATA"] = METADATA_BYTES
    elif difference == "duplicate-name-header":
        payload[METADATA] = METADATA_BYTES + b"Name: duplicate\n"
    elif difference == "record-as-symlink":
        record = False
    elif difference == "malformed-record-csv":
        record = b'"unterminated'
    elif difference == "duplicate-record-row":
        record = record_file(payload) + f"{RECORD},,\n".encode()
    elif difference == "missing-record-self-entry":
        record = record_file(payload).rsplit(f"{RECORD},,".encode(), 1)[0]
    elif difference == "missing-payload-row":
        record = record_file({name: data for name, data in payload.items() if name != SOURCE})
    elif difference == "wrong-record-hash":
        record = record_file({**payload, SOURCE: b"different bytes"})
    wheel = write_wheel(tmp_path / "malformed.whl", payload, record=record)
    if difference == "record-as-symlink":
        with zipfile.ZipFile(wheel, "a") as archive:
            entry = zipfile.ZipInfo(RECORD)
            entry.create_system = 3
            entry.external_attr = 0o120777 << 16
            archive.writestr(entry, b"decoy target")
    elif difference == "metadata-as-directory":
        with zipfile.ZipFile(wheel, "a") as archive:
            archive.writestr(METADATA + "/", b"")
    with pytest.raises(ValueError, match=diagnostic):
        wheel_receipt(wheel)


def test_host_rejects_a_receipt_including_the_real_records_path(tmp_path, wheel_receipt):
    receipt = wheel_receipt(write_wheel(tmp_path / "example.whl", PAYLOAD))
    receipt["wheelFiles"][RECORD] = "e" * 64
    with pytest.raises(ValueError, match="METADATA or RECORD inventory"):
        python_source_build_receipt(build_output(receipt))


def test_host_rejects_duplicate_encoded_metadata_fields(tmp_path, wheel_receipt):
    receipt = wheel_receipt(write_wheel(tmp_path / "example.whl", PAYLOAD))
    result = build_output(receipt)
    result["output"] = result["output"].removesuffix("}") + ',"metadata":{}}'
    with pytest.raises(ValueError, match="Duplicate Python source wheel receipt field"):
        python_source_build_receipt(result)
