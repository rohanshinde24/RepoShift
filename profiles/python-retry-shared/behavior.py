"""Verify the retry behavior of the mounted policies from the pinned clients."""

import argparse
import importlib
import json
import platform
import sys
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import requests
import urllib3
from urllib3.exceptions import MaxRetryError, ResponseError
from urllib3.util.retry import Retry

RECEIPT_PREFIX = "REPOSHIFT_RETRY_BEHAVIOR:"
PROBE_URL = "https://example.invalid/retry-probe"

SOURCE_MODULES = {
    "databricks-api-client": "databricks_cli.sdk.api_client",
    "pytrends-trendreq": "pytrends.request",
}

EXPECTED_POLICIES = {
    "databricks-api-client": {
        "total": 6,
        "read": None,
        "connect": None,
        "backoff_factor": 1,
        "status_forcelist": [429],
        "allowed_methods": ["DELETE", "GET", "HEAD", "OPTIONS", "POST", "PUT", "TRACE"],
        "respect_retry_after_header": True,
        "raise_on_status": False,
    },
    "pytrends-trendreq": {
        "total": 2,
        "read": 2,
        "connect": 2,
        "backoff_factor": 0.01,
        "status_forcelist": [429, 500, 502, 504],
        "allowed_methods": ["GET", "POST"],
        "respect_retry_after_header": True,
        "raise_on_status": True,
    },
}


@dataclass(frozen=True)
class Case:
    name: str
    method: str
    response_statuses: tuple[int, ...]
    backoffs: tuple[float, ...] = ()
    exception: str | None = None


STATUS_EXHAUSTED = "MaxRetryError(ResponseError)"
CASES = {
    "databricks-api-client": (
        Case("get_429_transient", "GET", (429, 429, 200), (0, 2)),
        Case("post_429_transient", "POST", (429, 429, 200), (0, 2)),
        Case("patch_429_denied", "PATCH", (429,)),
        Case("get_500_non_retryable", "GET", (500,)),
        Case("get_429_exhausted", "GET", (429,) * 7, (0, 2, 4, 8, 16, 32)),
    ),
    "pytrends-trendreq": (
        Case("get_429_transient", "GET", (429, 429, 200), (0, 0.02)),
        Case("post_429_transient", "POST", (429, 429, 200), (0, 0.02)),
        Case("get_500_transient", "GET", (500, 500, 200), (0, 0.02)),
        Case("get_502_transient", "GET", (502, 502, 200), (0, 0.02)),
        Case("get_504_transient", "GET", (504, 504, 200), (0, 0.02)),
        Case("put_429_denied", "PUT", (429,)),
        Case("get_404_non_retryable", "GET", (404,)),
        Case("get_500_exhausted", "GET", (500,) * 3, (0, 0.02), STATUS_EXHAUSTED),
    ),
}


def _expect(label, actual, expected):
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


@contextmanager
def _source_module(root, name):
    package = name.split(".")[0]
    cached = {
        key: module
        for key, module in sys.modules.copy().items()
        if key == package or key.startswith(f"{package}.")
    }
    for key in cached:
        del sys.modules[key]
    prior_path = sys.path[:]
    sys.path.insert(0, str(root))
    try:
        expected_file = root.joinpath(*name.split(".")).with_suffix(".py")
        if not expected_file.is_file() or not expected_file.resolve().is_relative_to(root):
            raise AssertionError(f"Expected source file within {root}: {expected_file}")
        module = importlib.import_module(name)
        _expect("loaded source module", Path(module.__file__).resolve(), expected_file)
        yield module
    finally:
        sys.path[:] = prior_path
        for key in list(sys.modules):
            if key == package or key.startswith(f"{package}."):
                del sys.modules[key]
        sys.modules.update(cached)


def _databricks_policy(module):
    with module.ApiClient(host="https://example.invalid").session as session:
        return session.get_adapter(PROBE_URL).max_retries


def _pytrends_policy(module):
    policies = []

    class TrackingSession(requests.Session):
        def __init__(self):
            super().__init__()
            self.trust_env = False

        def send(self, request, **kwargs):
            _expect("pytrends probe URL", request.url, PROBE_URL)
            _expect("pytrends probe method", request.method, "GET")
            policies.append(self.get_adapter(request.url).max_retries)
            response = requests.Response()
            response.request = request
            response.url = request.url
            response.status_code = 200
            response.headers["Content-Type"] = "application/json"
            response.encoding = "utf-8"
            response._content = b'{"probe": true}'
            return response

    with ExitStack() as sessions:

        def tracking_session():
            return sessions.enter_context(TrackingSession())

        with (
            patch.object(module.TrendReq, "GetGoogleCookie", return_value={}),
            patch.object(module.requests, "session", new=tracking_session),
        ):
            client = module.TrendReq(retries=2, backoff_factor=0.01)
            _expect("pytrends probe response", client._get_data(PROBE_URL), {"probe": True})

    _expect("pytrends requests sent through mounted adapter", len(policies), 1)
    return policies[0]


def _snapshot_policy(policy):
    return {
        "total": policy.total,
        "read": policy.read,
        "connect": policy.connect,
        "backoff_factor": policy.backoff_factor,
        "status_forcelist": sorted(policy.status_forcelist),
        "allowed_methods": sorted(policy.allowed_methods),
        "respect_retry_after_header": policy.respect_retry_after_header,
        "raise_on_status": policy.raise_on_status,
    }


class LoopbackServer(HTTPServer):
    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(2)
        return connection, address


@contextmanager
def _loopback(cases):
    scripted = {f"/{case.name}": case.response_statuses for case in cases}
    observed = {path: [] for path in scripted}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in scripted:
                self.send_error(404)
                return
            statuses = scripted[self.path]
            attempts = observed[self.path]
            status = statuses[min(len(attempts), len(statuses) - 1)]
            attempts.append((self.command, status))
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_POST = do_GET
        do_PATCH = do_GET
        do_PUT = do_GET

        def log_message(self, format, *args):
            pass

    with LoopbackServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", observed
        finally:
            server.shutdown()
            thread.join()


def _capture_case(pool, base_url, observed, case):
    backoffs = []

    def record_backoff(retry, response=None):
        backoffs.append(retry.get_backoff_time())

    path = f"/{case.name}"
    exception = None
    status = None
    with patch.object(Retry, "sleep", new=record_backoff):
        try:
            response = pool.request(case.method, base_url + path)
        except MaxRetryError as error:
            _expect(f"{case.name} exhaustion reason", type(error.reason), ResponseError)
            exception = STATUS_EXHAUSTED
        else:
            status = response.status
            response.close()

    requests_received = observed[path]
    statuses = [response_status for _, response_status in requests_received]
    methods = [method for method, _ in requests_received]
    _expect(f"{case.name} methods", methods, [case.method] * len(case.response_statuses))
    _expect(f"{case.name} attempts and statuses", statuses, list(case.response_statuses))
    _expect(f"{case.name} backoffs", backoffs, list(case.backoffs))
    _expect(f"{case.name} exception", exception, case.exception)
    _expect(f"{case.name} status", status, None if case.exception else case.response_statuses[-1])
    return {
        "method": case.method,
        "attempts": len(requests_received),
        "response_statuses": statuses,
        "backoffs": backoffs,
        "status": status,
        "exception": exception,
    }


def capture(root, adapter):
    """Return a completed receipt after checking policy construction and HTTP retries."""
    root = Path(root).resolve(strict=True)
    alias = importlib.import_module("requests.packages.urllib3.util.retry")
    if requests.packages.urllib3 is not urllib3 or alias.Retry is not Retry:
        raise AssertionError("Requests and urllib3 must resolve to the same installed Retry class")

    with _source_module(root, SOURCE_MODULES[adapter]) as module:
        source_file = str(Path(module.__file__).resolve())
        if adapter == "databricks-api-client":
            policy = _databricks_policy(module)
        else:
            policy = _pytrends_policy(module)

    _expect("mounted retry type", type(policy), Retry)
    snapshot = _snapshot_policy(policy)
    _expect("mounted retry configuration", snapshot, EXPECTED_POLICIES[adapter])

    cases = CASES[adapter]
    timeout = urllib3.util.Timeout(connect=2, read=2)
    with _loopback(cases) as (base_url, observed):
        pool = urllib3.PoolManager(retries=policy, timeout=timeout)
        try:
            results = {case.name: _capture_case(pool, base_url, observed, case) for case in cases}
        finally:
            pool.clear()

    _expect("mounted retry configuration after requests", _snapshot_policy(policy), snapshot)
    return {
        "schema": 1,
        "adapter": adapter,
        "completed": True,
        "environment": {
            "python": platform.python_version(),
            "requests": requests.__version__,
            "urllib3": urllib3.__version__,
            "source_root": str(root),
            "source_module": source_file,
            "adaptations": [
                "Exercise the mounted Retry instance through urllib3 against a loopback HTTP server.",
                "Record the computed backoff in Retry.sleep without waiting.",
                "Stub only pytrends cookie retrieval and the Requests send boundary during policy capture.",
            ],
        },
        "policy": snapshot,
        "cases": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("adapter", choices=SOURCE_MODULES)
    args = parser.parse_args()
    print(RECEIPT_PREFIX + json.dumps(capture(args.root, args.adapter), sort_keys=True))


if __name__ == "__main__":
    main()
