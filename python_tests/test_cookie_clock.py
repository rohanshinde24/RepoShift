"""Exercise the cookie clock plugin with the standard library and synthetic pytest cases."""

import importlib.util
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.message import Message
from http import cookiejar
from pathlib import Path
from textwrap import dedent
from types import SimpleNamespace
from urllib.request import Request

import pytest

PROFILE = Path(__file__).resolve().parents[1] / "profiles" / "python-retry-shared"
SPEC = importlib.util.spec_from_file_location("cookie_clock", PROFILE / "cookie_clock.py")
harness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harness)


@pytest.mark.parametrize(
    "nodeid",
    [
        "tests/test_request.py::test_initial_data[param]",
        "tests/test_request.py::test_initial_data_neighbor",
        "other/test_request.py::test_initial_data",
    ],
)
def test_cookie_clock_leaves_other_nodes_unmodified(nodeid):
    original = cookiejar.time
    with harness.cookie_clock(nodeid):
        assert cookiejar.time is original
    assert cookiejar.time is original


def test_cookie_clock_replaces_only_the_cookie_jar_binding():
    original = cookiejar.time
    wall_clock = time.time
    monotonic = time.monotonic

    with harness.cookie_clock("tests/test_request.py::test_initial_data"):
        assert cookiejar.time is not original
        assert cookiejar.time.time() == 1679875200
        assert cookiejar.time.monotonic is monotonic
        assert cookiejar.time.gmtime is time.gmtime
        assert time.time is wall_clock
        assert time.monotonic is monotonic

    assert cookiejar.time is original
    assert time.time is wall_clock
    assert time.monotonic is monotonic


def test_cookie_clock_restores_exact_binding_when_call_raises(monkeypatch):
    original = SimpleNamespace(time=lambda: 42)
    monkeypatch.setattr(cookiejar, "time", original)

    with pytest.raises(RuntimeError, match="selected call failure"):
        with harness.cookie_clock(harness.TARGET_NODEID):
            assert cookiejar.time.time() == 1679875200
            raise RuntimeError("selected call failure")

    assert cookiejar.time is original


def test_cookie_jar_accepts_recorded_expiry_only_before_deadline(monkeypatch):
    after_expiry = datetime(2023, 9, 26, tzinfo=timezone.utc).timestamp()
    monkeypatch.setattr(cookiejar, "time", SimpleNamespace(time=lambda: after_expiry))
    headers = Message()
    headers.add_header("Set-Cookie", "NID=fixture; expires=Mon, 25 Sep 2023 08:09:15 GMT; Path=/")
    response = SimpleNamespace(info=lambda: headers)
    request = Request("https://fixture.invalid/")

    old_cookies = cookiejar.CookieJar()
    old_cookies.extract_cookies(response, request)
    assert list(old_cookies) == []

    replay_cookies = cookiejar.CookieJar()
    with harness.cookie_clock(harness.TARGET_NODEID):
        replay_cookies.extract_cookies(response, request)
    assert [(cookie.name, cookie.value) for cookie in replay_cookies] == [("NID", "fixture")]


def test_pytest_plugin_freezes_only_selected_call_and_restores_before_teardown(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_request.py").write_text(
        dedent("""\
            from http import cookiejar

            import pytest

            ORIGINAL_CLOCK = cookiejar.time

            @pytest.fixture(autouse=True)
            def verify_fixture_clock():
                assert cookiejar.time is ORIGINAL_CLOCK
                yield
                assert cookiejar.time is ORIGINAL_CLOCK

            def test_initial_data():
                assert cookiejar.time.time() == 1679875200
                pytest.fail("intentional selected call failure")

            def test_initial_data_neighbor():
                assert cookiejar.time is ORIGINAL_CLOCK
            """),
        encoding="utf-8",
    )
    report = tmp_path / "report.xml"
    result = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-p", "cookie_clock", "--junitxml", str(report), "tests"],
        cwd=tmp_path,
        env={
            **os.environ,
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTEST_ADDOPTS": "",
            "PYTEST_PLUGINS": "",
            "PYTHONPATH": str(PROFILE),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    cases = {case.attrib["name"]: case for case in ET.parse(report).iter("testcase")}
    assert set(cases) == {"test_initial_data", "test_initial_data_neighbor"}
    selected = cases["test_initial_data"]
    failure = selected.find("failure")
    assert failure is not None
    assert failure.attrib["message"] == "Failed: intentional selected call failure"
    assert selected.find("error") is None
    assert list(cases["test_initial_data_neighbor"]) == []
