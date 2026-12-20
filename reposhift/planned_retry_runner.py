"""Trusted offline sandbox harness; no repository-specific adapters or expected policy.

This file uses only the reviewed verification image's Python dependencies and is
mounted read-only. The host compares observations across original/candidate trees.
"""

import importlib
import importlib.metadata
import json
import os
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

from packaging.requirements import Requirement

wheel_receipt = runpy.run_path("/checks/wheel_integrity.py")["wheel_receipt"]

PREFIX = "REPOSHIFT_PLANNED_EXECUTION:"
WORK = Path("/tmp/repository")


def run(args):
    result = subprocess.run(
        [sys.executable, *args],
        cwd=WORK,
        capture_output=True,
        text=True,
        timeout=90,
        env={
            **os.environ,
            "PIP_NO_INDEX": "1",
            "PIP_CONFIG_FILE": "/dev/null",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONPATH": str(WORK),
        },
    )
    if result.returncode:
        raise RuntimeError(
            f"{args[:3]} failed ({result.returncode}): {result.stdout[-6000:]}{result.stderr[-6000:]}"
        )
    return result


def environment(requirements):
    import inspect
    import platform
    import warnings

    import urllib3
    from urllib3.util.retry import Retry

    for declaration in requirements:
        requirement = Requirement(declaration)
        version = importlib.metadata.version(requirement.name)
        if not requirement.specifier.contains(version, prereleases=False):
            raise ValueError(f"Installed {requirement.name}=={version} does not satisfy {declaration}")
    run(["-m", "pip", "check"])
    # Deprecated library aliases may resolve through a metaclass without appearing in dir().
    attributes = set(name for name in dir(Retry) if name.startswith("DEFAULT_"))
    for name in ("DEFAULT_METHOD_WHITELIST", "DEFAULT_ALLOWED_METHODS"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            try:
                getattr(Retry, name)
            except AttributeError:
                continue
        attributes.add(name)
    return {
        "python": platform.python_version(),
        "urllib3": urllib3.__version__,
        "retryApi": {
            "constructorParameters": sorted(inspect.signature(Retry).parameters),
            "classAttributes": sorted(attributes),
        },
        "distributions": sorted(
            (dist.metadata["Name"], dist.version) for dist in importlib.metadata.distributions()
        ),
    }


def policy_observations(factories, installed, *, wrong_methods=False):
    import urllib3
    from urllib3.exceptions import MaxRetryError
    from urllib3.util.retry import Retry

    sys.path.insert(0, str(installed))
    # Do not allow the original checkout to mask an omitted installed module.
    sys.path[:] = [path for path in sys.path if path not in {str(WORK), "/input", ""}]
    observations = []
    for factory in factories:
        module = importlib.import_module(factory["module"])
        expected = installed / factory["path"]
        if Path(module.__file__).resolve() != expected.resolve():
            raise ValueError("Retry factory was not imported from the installed wheel")
        policy = getattr(module, factory["function"])()
        if type(policy) is not Retry:
            raise ValueError("Factory did not return the supported urllib3 Retry type")
        if wrong_methods:
            policy = policy.new(allowed_methods={"REPOSHIFT_CONTROL_DENIED"})
        methods = getattr(policy, "allowed_methods", getattr(policy, "method_whitelist", None))
        attributes = {
            name: getattr(policy, name)
            for name in (
                "total",
                "connect",
                "read",
                "redirect",
                "status",
                "other",
                "backoff_factor",
                "respect_retry_after_header",
                "raise_on_status",
                "raise_on_redirect",
            )
        }
        attributes.update(
            allowed_methods=None if methods is None else sorted(methods),
            status_forcelist=sorted(policy.status_forcelist),
        )
        if type(policy.total) is not int or not 0 <= policy.total <= 20:
            raise ValueError("Behavior contract requires a bounded Retry.total between 0 and 20")
        statuses = sorted(set(policy.status_forcelist) | {200, 403, 404, 429, 500, 502, 503, 504})
        if len(statuses) > 30 or any(type(status) is not int for status in statuses):
            raise ValueError("Unsupported status policy")
        cases = []
        for method in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"):
            for status in statuses:
                for retry_after in (False, True):
                    cases.append([method, status, retry_after, policy.is_retry(method, status, retry_after)])
        exhaustion = []
        current = policy
        for _ in range(policy.total + 1):
            try:
                current = current.increment(method="GET", url="/offline-check")
            except MaxRetryError:
                exhaustion.append("MaxRetryError")
                break
            exhaustion.append([current.total, current.get_backoff_time()])
        if not exhaustion or exhaustion[-1] != "MaxRetryError":
            raise ValueError("Retry exhaustion was not observed")
        observations.append(
            {"factory": factory, "attributes": attributes, "cases": cases, "exhaustion": exhaustion}
        )
    return {"urllib3": urllib3.__version__, "policies": observations}


def main():
    contract = json.loads(Path("/checks/contract.json").read_text())
    phase, label = sys.argv[1:]
    receipt = {"phase": phase, "environmentLabel": label, "completed": False}
    try:
        WORK.mkdir()
        receipt["environment"] = environment(contract["requirements"][label])
        if phase != "environment":
            shutil.copytree("/input", WORK, dirs_exist_ok=True)
            run(["-m", "build", "--wheel", "--no-isolation"])
            wheels = list((WORK / "dist").glob("*.whl"))
            if len(wheels) != 1:
                raise ValueError("Expected exactly one original/candidate wheel")
            receipt["wheel"] = wheel_receipt(wheels[0])
            installed = Path("/tmp/installed")
            run(
                [
                    "-m",
                    "pip",
                    "install",
                    "--no-index",
                    "--no-deps",
                    "--target",
                    str(installed),
                    str(wheels[0]),
                ]
            )
            for source in contract["sourcePaths"]:
                if (installed / source).read_bytes() != (WORK / source).read_bytes():
                    raise ValueError("Installed source differs from owned source")
            # Baseline and candidate tests run in the same declared environment;
            # the behavior oracle separately uses installed application factories.
            run(contract["testCommand"])
            report = ElementTree.parse("/tmp/results.xml").getroot()
            counts = {
                key: sum(int(suite.get(key, 0)) for suite in report.iter("testsuite"))
                for key in ("tests", "failures", "errors", "skipped")
            }
            identities = sorted(
                (case.get("classname", ""), case.get("name", "")) for case in report.iter("testcase")
            )
            if not identities or counts != {
                "tests": len(identities),
                "failures": 0,
                "errors": 0,
                "skipped": 0,
            }:
                raise ValueError("Original tests did not complete without skips, errors or failures")
            receipt["tests"] = {"counts": counts, "identities": identities}
            receipt["behaviorStageReached"] = True
            receipt["behavior"] = policy_observations(
                contract["factories"], installed, wrong_methods=phase == "wrong-method-control"
            )
        receipt["completed"] = True
    except Exception as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)[-12000:]}
    print(PREFIX + json.dumps(receipt, sort_keys=True), flush=True)
    return 0 if receipt["completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
