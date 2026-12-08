"""Check cassette auditing and pytest integration using synthetic replay fixtures."""

import gzip
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

PROFILE = Path(__file__).resolve().parents[1] / "profiles" / "python-retry-shared"
CASSETTE = "tests/cassettes/test_request/example.yaml"
BODY = b'{"sample": "response"}'
GZIP = gzip.compress(BODY, mtime=0)


def load_profile(name):
    spec = importlib.util.spec_from_file_location(name, PROFILE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_profile("cassette_guard")
harness = load_profile("cookie_clock")


def decode_replay(response):
    headers = {name.lower(): values for name, values in response["headers"].items()}
    if "content-encoding" in headers:
        del headers["content-encoding"]
        decoded = gzip.decompress(response["body"]["string"])
        response["body"]["string"] = decoded
        headers["content-length"] = [str(len(decoded))]
        response["headers"] = headers
    return response


@pytest.fixture
def cassette(tmp_path):
    path = tmp_path / CASSETTE
    path.parent.mkdir(parents=True)
    path.write_bytes(b"synthetic cassette fixture")
    response = {
        "body": {"string": GZIP},
        "headers": {
            "Content-Encoding": ["gzip"],
            "Content-Length": [str(len(GZIP))],
            "Set-Cookie": ["fixture=opaque-test-cookie", "fixture2=other"],
            "Content-Type": ["application/json"],
        },
    }
    entries = {"interactions": [{"response": {"headers": {}}}, {"response": response}]}

    def load_yaml(data):
        assert data == b"synthetic cassette fixture"
        return entries

    return SimpleNamespace(root=tmp_path, path=path, response=response, load_yaml=load_yaml)


def capture(cassette, decoder=decode_replay):
    return guard.capture(cassette.root, load_yaml=cassette.load_yaml, decode_response=decoder)


def test_capture_hashes_original_wire_body_decoded_bytes_and_headers(cassette):
    original = deepcopy(cassette.response)
    headers = json.dumps(original["headers"], sort_keys=True, separators=(",", ":")).encode()
    assert capture(cassette) == {
        "schema": 1,
        "responses": [
            {
                "path": CASSETTE,
                "interactionIndex": 1,
                "rawBodySha256": hashlib.sha256(GZIP).hexdigest(),
                "decodedSha256": hashlib.sha256(BODY).hexdigest(),
                "decodedBytes": len(BODY),
                "originalHeadersSha256": hashlib.sha256(headers).hexdigest(),
            }
        ],
    }
    assert cassette.response == original
    assert cassette.path.read_bytes() == b"synthetic cassette fixture"


@pytest.mark.parametrize("difference", ["missing", "extra", "altered", "schema"])
def test_verify_rejects_any_inventory_difference(cassette, difference):
    expected = capture(cassette)
    inventory = cassette.root / "inventory.json"
    if difference == "missing":
        expected["responses"].clear()
    elif difference == "extra":
        expected["responses"].append({**expected["responses"][0], "interactionIndex": 2})
    elif difference == "altered":
        cassette.response["headers"]["Set-Cookie"][0] = "fixture=changed"
    else:
        expected["schema"] = 1.0
    inventory.write_text(json.dumps(expected), encoding="utf-8")

    with pytest.raises(ValueError, match="differ from the frozen inventory"):
        guard.verify(cassette.root, inventory, load_yaml=cassette.load_yaml, decode_response=decode_replay)


def test_cli_creates_only_the_requested_inventory_and_verifies_it(cassette, monkeypatch, capsys):
    original = cassette.path.read_bytes()
    inventory = cassette.root / "inventory.json"
    real_capture = guard.capture

    def capture_fixture(root, **kwargs):
        return real_capture(root, load_yaml=cassette.load_yaml, decode_response=decode_replay)

    monkeypatch.setattr(guard, "capture", capture_fixture)
    argv = ["cassette_guard.py", str(cassette.root), str(inventory)]
    monkeypatch.setattr(sys, "argv", [*argv, "--create-inventory"])
    guard.main()
    raw_inventory = inventory.read_bytes()
    assert b"opaque-test-cookie" not in raw_inventory
    assert json.loads(raw_inventory) == capture_fixture(cassette.root)
    assert capsys.readouterr().out == "Audited 1 gzip cassette responses\n"

    monkeypatch.setattr(sys, "argv", argv)
    guard.main()
    assert inventory.read_bytes() == raw_inventory
    assert cassette.path.read_bytes() == original


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (GZIP[:-8] + bytes([GZIP[-8] ^ 1]) + GZIP[-7:], "invalid or incomplete gzip body"),
        (GZIP[:-1], "invalid or incomplete gzip body"),
        (BODY, "gzip header does not match the encoded body"),
    ],
)
def test_invalid_gzip_never_reaches_replay_filter(cassette, body, message):
    cassette.response["body"]["string"] = body
    with pytest.raises(ValueError, match=message):
        capture(cassette, lambda _: pytest.fail("invalid input reached decoder"))


@pytest.mark.parametrize(
    ("constant", "message"),
    [
        ("MAX_CASSETTE_BYTES", "file size exceeds"),
        ("MAX_COMPRESSED_BYTES", "compressed body exceeds"),
        ("MAX_DECODED_BYTES", "decoded body exceeds"),
    ],
)
def test_capture_enforces_size_limits_before_replay(cassette, monkeypatch, constant, message):
    monkeypatch.setattr(guard, constant, 10)
    with pytest.raises(ValueError, match=message):
        capture(cassette, lambda _: pytest.fail("oversized input reached decoder"))


@pytest.mark.parametrize("difference", ["body", "encoding", "length", "another header", "second decode"])
def test_replay_filter_can_only_change_the_intended_body_and_headers(cassette, difference):
    def altered_replay(response):
        repeated = "Content-Encoding" not in response["headers"]
        result = decode_replay(response)
        if difference == "body" or (difference == "second decode" and repeated):
            result["body"]["string"] = b"changed"
        elif difference == "encoding":
            result["headers"]["content-encoding"] = ["gzip"]
        elif difference == "length":
            result["headers"]["content-length"] = ["0"]
        elif difference == "another header":
            result["headers"]["set-cookie"].reverse()
        return result

    with pytest.raises(ValueError, match="VCR replay body differs|VCR changed an unexpected replay header"):
        capture(cassette, altered_replay)


def test_pytest_session_loads_audit_only_with_explicit_inventory(tmp_path, monkeypatch):
    calls = []

    def audit(root, inventory):
        calls.append((root, inventory))
        raise ValueError("mismatched synthetic inventory")

    monkeypatch.setitem(sys.modules, "cassette_guard", SimpleNamespace(verify=audit))
    key = "REPOSHIFT_CASSETTE_INVENTORY"
    monkeypatch.delenv(key, raising=False)
    session = SimpleNamespace(config=SimpleNamespace(rootpath=tmp_path))
    harness.pytest_sessionstart(session)
    assert calls == []

    inventory = tmp_path / "frozen.json"
    monkeypatch.setenv(key, str(inventory))
    with pytest.raises(ValueError, match="mismatched synthetic inventory"):
        harness.pytest_sessionstart(session)
    assert calls == [(tmp_path, inventory)]


def test_replay_fixture_takes_precedence_over_later_plugin_default(tmp_path):
    (tmp_path / "fake_recording.py").write_text(
        "import pytest\n@pytest.fixture\ndef vcr_config():\n    return {}\n", encoding="utf-8"
    )
    (tmp_path / "test_config.py").write_text(
        "def test_replay_config(vcr_config):\n"
        "    assert vcr_config == {'decode_compressed_response': True}\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-q", "-p", "cookie_clock", "-p", "fake_recording"],
        cwd=tmp_path,
        env={
            **os.environ,
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTEST_ADDOPTS": "",
            "PYTEST_PLUGINS": "",
            "PYTHONPATH": os.pathsep.join((str(PROFILE), str(tmp_path))),
            "REPOSHIFT_CASSETTE_INVENTORY": "",
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout
