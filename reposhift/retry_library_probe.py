"""Fixed installed-library checks. Run in a pinned venv without application source."""

import json
import platform
import sys
import warnings
from pathlib import Path

import requests
import urllib3
from requests.packages.urllib3.util import Retry as AliasUtilityRetry
from requests.packages.urllib3.util.retry import Retry as AliasRetry
from urllib3.exceptions import MaxRetryError, ResponseError
from urllib3.util import Retry as UtilityRetry
from urllib3.util.retry import Retry

PREFIX = "REPOSHIFT_RETRY_LIBRARY:"


def expect(label, got, expected):
    if got != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {got!r}")


class Throttled:
    status = 429

    def get_redirect_location(self):
        return None


def observe(retry):
    methods = {
        "get429": retry.is_retry("GET", 429),
        "post429": retry.is_retry("POST", 429),
        "patch429": retry.is_retry("PATCH", 429),
        "get500": retry.is_retry("GET", 500),
    }
    first = retry.increment(method="POST", url="/probe", response=Throttled())
    second = first.increment(method="POST", url="/probe", response=Throttled())
    exhausted = False
    try:
        second.increment(method="POST", url="/probe", response=Throttled())
    except MaxRetryError as exc:
        exhausted = isinstance(exc.reason, ResponseError)
    return {
        "retry": methods,
        "remaining": [first.total, second.total],
        "backoff": [first.get_backoff_time(), second.get_backoff_time()],
        "exhausted": exhausted,
    }


def main(expected_urllib3):
    versions = {
        "python": platform.python_version(),
        "requests": requests.__version__,
        "urllib3": urllib3.__version__,
    }
    expect(
        "matrix versions", versions, {"python": "3.11.18", "requests": "2.31.0", "urllib3": expected_urllib3}
    )
    installed = Path(sys.prefix) / "lib/python3.11/site-packages"
    for module in (requests, urllib3):
        expect(
            module.__name__ + " installed origin",
            Path(module.__file__).resolve().is_relative_to(installed),
            True,
        )
    alias = requests.packages.urllib3 is urllib3 and AliasRetry is AliasUtilityRetry is UtilityRetry is Retry
    expect("Requests alias identity", alias, True)
    defaults = sorted(Retry.DEFAULT_ALLOWED_METHODS)
    expect("Modern default methods", defaults, ["DELETE", "GET", "HEAD", "OPTIONS", "PUT", "TRACE"])
    options = {"total": 2, "backoff_factor": 1, "status_forcelist": (429,)}
    methods = frozenset({"GET", "POST"})
    modern = observe(Retry(allowed_methods=methods, **options))
    expect(
        "Modern behavior",
        modern,
        {
            "retry": {"get429": True, "post429": True, "patch429": False, "get500": False},
            "remaining": [1, 0],
            "backoff": [0, 2],
            "exhausted": True,
        },
    )
    if expected_urllib3 == "1.26.18":
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            expect("Baseline legacy defaults", sorted(Retry.DEFAULT_METHOD_WHITELIST), defaults)
            expect("Baseline legacy policy", observe(Retry(method_whitelist=methods, **options)), modern)
        legacy_control = "equivalent-in-baseline"
    elif expected_urllib3 == "2.2.3":
        try:
            Retry(method_whitelist=methods, **options)
        except TypeError:
            pass
        else:
            raise ValueError("Target unexpectedly accepted the removed keyword")
        expect("Target legacy default removed", hasattr(Retry, "DEFAULT_METHOD_WHITELIST"), False)
        legacy_control = "removed-in-target"
    else:
        raise ValueError("Unsupported probe environment")
    print(
        PREFIX
        + json.dumps(
            {
                "versions": versions,
                "aliasIdentity": alias,
                "defaultAllowedMethods": defaults,
                "policy": modern,
                "legacyControl": legacy_control,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
