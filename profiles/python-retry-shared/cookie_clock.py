"""Configure bounded offline replay of pytrends' recorded responses."""

import os
from contextlib import contextmanager
from http import cookiejar
from pathlib import Path

import pytest

TARGET_NODEID = "tests/test_request.py::test_initial_data"
FROZEN_TIMESTAMP = 1679875200
FROZEN_ISO_UTC = "2023-03-27T00:00:00Z"

ADAPTATION = {
    "nodeid": TARGET_NODEID,
    "hook": "pytest_runtest_call",
    "binding": "http.cookiejar.time",
    "utc": FROZEN_ISO_UTC,
    "unix_seconds": FROZEN_TIMESTAMP,
    "description": "Replay the recorded NID cookie before its expiration during the selected test call.",
}

VCR_ADAPTATION = {
    "options": {"decode_compressed_response": True},
    "filter": "vcr.filters.decode_response",
    "inventoryEnvironment": "REPOSHIFT_CASSETTE_INVENTORY",
    "description": (
        "Decode audited gzip cassette bodies for replay in memory. "
        "The filter removes replay Content-Encoding and sets replay Content-Length to the decoded size."
    ),
}


class _ReplayFixtures:
    @pytest.fixture
    def vcr_config(self):
        return VCR_ADAPTATION["options"].copy()


@pytest.hookimpl(trylast=True)
def pytest_configure(config):
    # Register after pytest-recording so this fixture takes precedence over its default.
    config.pluginmanager.register(_ReplayFixtures(), "reposhift_cassette_replay")


def pytest_sessionstart(session):
    inventory = os.environ.get(VCR_ADAPTATION["inventoryEnvironment"])
    if inventory:
        from cassette_guard import verify

        verify(session.config.rootpath, Path(inventory))


class _CookieJarClock:
    def __init__(self, original):
        self._original = original

    def __getattr__(self, name):
        return getattr(self._original, name)

    def time(self):
        return FROZEN_TIMESTAMP


@contextmanager
def cookie_clock(nodeid):
    """Freeze the clock reference used by the cookie jar for one exact test node."""
    if nodeid != TARGET_NODEID:
        yield
        return

    original = cookiejar.time
    cookiejar.time = _CookieJarClock(original)
    try:
        yield
    finally:
        cookiejar.time = original


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    with cookie_clock(item.nodeid):
        yield
