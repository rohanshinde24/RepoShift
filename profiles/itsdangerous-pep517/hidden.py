"""Independent wheel installation/payload/behavior checks, mounted only for final verification."""

import base64
import configparser
import csv
import hashlib
import importlib
import io
import json
import os
import subprocess
import sys
import tomllib
import zipfile
from email.parser import Parser
from pathlib import Path
from unittest.mock import patch

from packaging.specifiers import SpecifierSet


def assert_runtime_requirement(actual, declared):
    expected = SpecifierSet(">=3.7")
    assert SpecifierSet(actual) == expected and SpecifierSet(declared) == expected


def main():
    root = Path(sys.argv[1])
    configuration = configparser.ConfigParser(interpolation=None)
    configuration.read(root / "setup.cfg")
    assert tomllib.loads((root / "pyproject.toml").read_text()) == {
        "build-system": {
            "requires": ["setuptools>=40.8.0", "wheel"],
            "build-backend": "setuptools.build_meta",
        }
    }
    (wheel,) = (root / "dist").glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names))
        expected = {
            path.relative_to(root / "src").as_posix(): path.read_bytes()
            for path in (root / "src/itsdangerous").rglob("*")
            if path.is_file() and (path.suffix == ".py" or path.name == "py.typed")
        }
        actual = {name: archive.read(name) for name in names if name.startswith("itsdangerous/")}
        assert expected == actual
        metadata = Parser().parsestr(archive.read("itsdangerous-2.1.2.dist-info/METADATA").decode())
        assert metadata["Name"] == configuration["metadata"]["name"] == "itsdangerous"
        assert metadata["Version"] == "2.1.2"
        assert_runtime_requirement(metadata["Requires-Python"], configuration["options"]["python_requires"])
        assert metadata.get_all("Requires-Dist", []) == []
        assert (
            archive.read("itsdangerous-2.1.2.dist-info/licenses/LICENSE.rst")
            == (root / "LICENSE.rst").read_bytes()
        )
        rows = list(csv.reader(io.StringIO(archive.read("itsdangerous-2.1.2.dist-info/RECORD").decode())))
        assert len(rows) == len(names)
        assert {row[0] for row in rows} == set(names)
        for name, checksum, size in rows:
            if name.endswith("/RECORD"):
                assert checksum == size == ""
                continue
            raw = archive.read(name)
            expected_hash = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
            assert checksum == "sha256=" + expected_hash and int(size) == len(raw)
    target = Path("/tmp/installed-wheel")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--target",
            str(target),
            str(wheel),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    sys.path.insert(0, str(target))
    package = importlib.import_module("itsdangerous")
    assert Path(package.__file__).is_relative_to(target)
    assert package.__version__ == "2.1.2"
    serializer = package.URLSafeSerializer("first-secret", salt="contract")
    payload = {"user": 17, "scope": ["read", "write"]}
    token = serializer.dumps(payload)
    assert serializer.loads(token) == payload
    try:
        package.URLSafeSerializer("other-secret", salt="contract").loads(token)
    except package.BadSignature:
        pass
    else:
        raise AssertionError("Changed signature rejection")
    with patch("itsdangerous.timed.time.time", return_value=1700000000):
        timed = package.TimestampSigner("clock-secret")
        signed = timed.sign(b"payload")
    with patch("itsdangerous.timed.time.time", return_value=1700000010):
        assert timed.unsign(signed, max_age=20) == b"payload"
        try:
            timed.unsign(signed, max_age=5)
        except package.SignatureExpired:
            pass
        else:
            raise AssertionError("Changed expiry rejection")
    print(json.dumps({"kind": "package-check-complete", "nonce": os.environ["REPOSHIFT_CHECK_NONCE"]}))


if __name__ == "__main__":
    main()
