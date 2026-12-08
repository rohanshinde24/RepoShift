"""Trusted read-only preparation for an evidence-backed Python Retry proposal."""

import configparser
import json
import re
import tomllib
import uuid
from pathlib import Path
from typing import Annotated, Literal

import libcst as cst
from libcst.metadata import MetadataWrapper
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from pydantic import BaseModel, ConfigDict, Field

from . import core, retry_upgrade
from .planning import validate_plan
from .python_retry import _SetupRequirements, _utf8_module
from .transformations import RETRY_ADAPTERS, requires_requests_alias_probe

Sha256 = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
ImageId = Annotated[str, Field(pattern="^sha256:[0-9a-f]{64}$")]
TEMPLATE = "python311-requests231-urllib3-matrix-v1"
PYTHON = "3.11.18"
REQUESTS = "2.31.0"
MATRIX = (("baseline", "/opt/baseline/bin/python", "1.26.18"), ("target", "/opt/target/bin/python", "2.2.3"))
# This profile is a reviewed local image cache, never the application target or its test adapter.
IMAGE_CACHE = "databricks-urllib3-retry"
_PROBE_FILE = Path(__file__).with_name("retry_library_probe.py")
_PROBE_PREFIX = "REPOSHIFT_RETRY_LIBRARY:"


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class PreparationBinding(FrozenModel):
    planHash: Sha256
    sourceSnapshot: Sha256
    capabilityId: Literal["urllib3-retry-api-v1", "urllib3-retry-upgrade-v2"]
    capabilityHash: Sha256


class RetryEnvironment(FrozenModel):
    templateId: Literal["python311-requests231-urllib3-matrix-v1"] = TEMPLATE
    python: Literal["3.11.18"] = PYTHON
    requests: Literal["2.31.0"] = REQUESTS
    baselineUrllib3: Literal["1.26.18"] = MATRIX[0][2]
    targetUrllib3: Literal["2.2.3"] = MATRIX[1][2]


class PreparationObligations(FrozenModel):
    source: str = "Pin the full tree and preserve every protected file, including tests and opaque assets."
    baseline: str = "Freeze original dependencies and record the build, wheel, test identities and outcomes."
    candidateTests: str = (
        "Run original unmodified tests on both environments with identical test identities and outcomes."
    )
    wheel: str = (
        "Compare installed-wheel payload paths and hashes against baseline with reviewed source mapping, "
        "the exact urllib3 metadata change, and only the unique distribution RECORD exempted."
    )
    behavior: str = (
        "Trace original and candidate application-mounted Retry policy from installed wheels. "
        "Check import origin, allowed and denied methods, status, exhaustion and backoff. "
        "Keep false-success controls."
    )


class RetryPreparation(FrozenModel):
    schemaVersion: Literal[1] = 1
    binding: PreparationBinding
    environment: RetryEnvironment
    libraryProbeSha256: Sha256
    editablePaths: tuple[str, ...]
    protectedTextHash: Sha256
    requestsAliasRequired: bool
    obligations: PreparationObligations = PreparationObligations()
    executionAuthorized: Literal[False] = False


class LibraryEnvironmentReceipt(FrozenModel):
    binding: PreparationBinding
    environment: RetryEnvironment
    imageId: ImageId
    libraryProbeSha256: Sha256
    libraryChecks: tuple[str, ...] = (
        "installed-versions-and-origin",
        "requests-alias-identity",
        "modern-default-methods",
        "allowed-denied-methods-and-status",
        "retry-exhaustion-and-backoff",
        "legacy-version-boundary",
    )
    applicationVerified: Literal[False] = False
    executionAuthorized: Literal[False] = False


class _SetupMetadata(_SetupRequirements):
    python_requires = None

    def visit_Call(self, node):
        previous = self.requirements
        super().visit_Call(node)
        if self.requirements is previous:
            return
        arguments = {}
        for arg in node.args:
            key = arg.keyword.value
            if key in {"extras_require", "tests_require", "setup_requires"}:
                raise ValueError(f"setup.py: Unsupported separate {key} authority")
            if key in arguments:
                raise ValueError("setup.py: Duplicate keyword in setuptools.setup")
            arguments[key] = arg.value
        if "python_requires" in arguments:
            value = arguments["python_requires"]
            if not isinstance(value, cst.SimpleString) or not isinstance(value.evaluated_value, str):
                raise ValueError("setup.py: Expected literal python_requires")
            self.python_requires = value.evaluated_value


def select_retry_environment(files, *, uses_requests_alias: bool) -> RetryEnvironment:
    """Check visible declarations only. Resolve the application build closure separately."""
    declarations = []
    python_constraints = []
    for path, content in files.items():
        if Path(path).name == ".python-version":
            if path != ".python-version" or content.strip() != PYTHON:
                raise ValueError(f"{path}: Interpreter pin does not match pinned Python {PYTHON}")
    if "requirements.txt" in files:
        for line in files["requirements.txt"].removeprefix("\ufeff").splitlines():
            line = re.split(r"\s+#", line.lstrip(), maxsplit=1)[0].strip()
            if line and not line.startswith("#"):
                declarations.append(("requirements.txt", Requirement(line)))
    if "setup.py" in files:
        _, module, _ = _utf8_module("setup.py", files["setup.py"])
        setup = _SetupMetadata("setup.py")
        MetadataWrapper(module).visit(setup)
        if setup.requirements is None:
            raise ValueError("setup.py: Expected literal setuptools install_requires")
        declarations.extend(
            ("setup.py", Requirement(item.value.evaluated_value)) for item in setup.requirements.elements
        )
        if setup.python_requires is not None:
            python_constraints.append(("setup.py", setup.python_requires))
    if "pyproject.toml" in files:
        project = tomllib.loads(files["pyproject.toml"]).get("project", {})
        if not isinstance(project, dict) or not isinstance(project.get("dynamic", []), list):
            raise ValueError("pyproject.toml: Unrecognized project metadata")
        if "requires-python" in project.get("dynamic", []):
            raise ValueError("pyproject.toml: Dynamic Python support constraint is unsupported")
        if "requires-python" in project:
            python_constraints.append(("pyproject.toml", project["requires-python"]))
    if "setup.cfg" in files:
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(files["setup.cfg"])
        except configparser.Error as exc:
            raise ValueError("setup.cfg: Unrecognized Python support metadata") from exc
        if parser.has_option("options", "python_requires"):
            python_constraints.append(("setup.cfg", parser.get("options", "python_requires")))
    for path, constraint in python_constraints:
        if not isinstance(constraint, str) or not SpecifierSet(constraint).contains(
            PYTHON, prereleases=False
        ):
            raise ValueError(f"{path}: Declared Python support excludes the pinned Python {PYTHON}")
    requests_declarations = [
        (path, req) for path, req in declarations if canonicalize_name(req.name) == "requests"
    ]
    if uses_requests_alias and not requests_declarations:
        raise ValueError("Requests alias requires an unconditional Requests dependency declaration")
    for path, req in requests_declarations:
        if req.marker is not None or req.url is not None or req.extras:
            raise ValueError(f"{path}: Requests constraints must be unconditional and use an index release")
        if not req.specifier.contains(REQUESTS, prereleases=False):
            raise ValueError(f"{path}: Requests constraint excludes pinned Requests {REQUESTS}")
    return RetryEnvironment()


def prepare_retry_execution(planning_result, session) -> RetryPreparation:
    """Bind preparation obligations to a trusted canonical Store planning artifact."""
    # Deferred import allows the compiler to call select_retry_environment without a module cycle.
    from .capabilities import PlanProposal

    if (
        planning_result.get("status") != "host-valid-proposal"
        or planning_result.get("executionAuthorized") is not False
    ):
        raise ValueError("Preparation requires a host-validated, read-only planning result")
    proposal = PlanProposal.model_validate(planning_result["proposal"])
    adapter = RETRY_ADAPTERS.get(proposal.capability_id)
    session.require_complete_coverage("python")
    if proposal.source_snapshot != session.source_snapshot or adapter is None:
        raise ValueError("Planning result belongs to a different source or capability")
    capability = adapter.CAPABILITY
    identity = adapter.capability_hash()
    manifest = planning_result["capabilityContract"]
    editable = tuple(sorted([*proposal.source_paths, *proposal.dependency_paths]))
    tasks = planning_result["canonicalTasks"]
    if (
        proposal.status != "proposed"
        or manifest.get("family") != "urllib3-retry-api"
        or manifest.get("transformer") != capability["id"]
        or manifest.get("version") != capability["version"]
        or manifest.get("capabilityHash") != identity
        or manifest.get("allowedFiles") != list(editable)
        or manifest.get("seedFiles") != list(editable)
        or manifest.get("sourcePaths") != sorted(proposal.source_paths)
        or manifest.get("allowedNewFiles") != []
        or manifest.get("providers") != ["deterministic"]
        or len(tasks) != 1
        or tasks[0].get("kind") != "deterministic"
        or tasks[0].get("files") != list(editable)
    ):
        raise ValueError("Planning result no longer matches the trusted Retry contract")
    files = session.snapshot_files()
    authorities = [name for name in ("requirements.txt", "setup.py") if name in files]
    if manifest.get("dependencyFiles") != authorities:
        raise ValueError("Planning result no longer matches the supported dependency authorities")
    dependency_edits = adapter.dependency_patch(files, authorities)["edits"]
    if sorted(proposal.dependency_paths) != [edit["path"] for edit in dependency_edits]:
        raise ValueError("Planning result no longer matches the selected dependency adapter")
    plan = validate_plan(tasks, files, manifest, {"edges": []})
    if plan.as_dict() != planning_result["plan"] or plan.identity() != planning_result["planHash"]:
        raise ValueError("Canonical plan does not match this source and contract")
    uses_alias = any(requires_requests_alias_probe(files[path]) for path in proposal.source_paths)
    if uses_alias and adapter is retry_upgrade:
        raise ValueError("Retry upgrade requires direct urllib3 imports")
    environment = select_retry_environment(files, uses_requests_alias=uses_alias)
    protected = {key: value for key, value in files.items() if key not in editable}
    binding = PreparationBinding(
        planHash=plan.identity(),
        sourceSnapshot=session.source_snapshot,
        capabilityId=capability["id"],
        capabilityHash=identity,
    )
    return RetryPreparation(
        binding=binding,
        environment=environment,
        libraryProbeSha256=core.digest(_PROBE_FILE.read_bytes()),
        editablePaths=editable,
        protectedTextHash=core.snapshot(protected),
        requestsAliasRequired=uses_alias,
    )


def preparation_report(planning_result, session, receipts, *, provenance):
    """Recompile the canonical source plan, preview it, and expose unfulfilled gates.

    This is a read-only bridge. Neither a patch preview nor library eligibility
    proves the user's compatibility goal or permits application execution.
    """
    from .capabilities import compile_proposal

    session.verify_snapshot()
    if planning_result.get("status") != "host-valid-proposal":
        raise ValueError("Preparation requires a host-valid source proposal")
    checked = compile_proposal(planning_result["proposal"], session, receipts)
    if checked != planning_result:
        raise ValueError("Saved planning result differs from independently recompiled contract")
    files = session.snapshot_files()
    from .transformations import deterministic_patch

    patch = deterministic_patch(files, checked["capabilityContract"])
    expected = sorted(
        operation["path"]
        for task in checked["plan"]["tasks"]
        for operation in task["operations"]
        if operation["kind"] == "replace"
    )
    actual = sorted(edit["path"] for edit in patch["edits"])
    if patch["base_hash"] != checked["plan"]["sourceHash"] or actual != expected:
        raise ValueError("Transformation preview differs from the canonical replacement scope")
    environment = {"status": "blocked", "contract": None}
    try:
        prepared = prepare_retry_execution(checked, session)
    except ValueError as exc:
        environment["reason"] = str(exc)
    else:
        environment.update(status="eligible-unprepared", contract=prepared.model_dump(mode="json"))
    from .execution_contracts import derive_execution_contract

    try:
        application = {"status": "derived", "contract": derive_execution_contract(checked, files)}
    except ValueError as exc:
        application = {"status": "unsupported", "reason": str(exc)}
    session.verify_snapshot()
    return {
        "schemaVersion": 1,
        "status": "blocked-pending-verification",
        "binding": {
            **provenance,
            "planHash": checked["planHash"],
            "sourceSnapshot": session.source_snapshot,
            "capabilityId": checked["capabilityContract"]["transformer"],
            "capabilityHash": checked["capabilityContract"]["capabilityHash"],
        },
        "preview": patch,
        "environment": environment,
        "applicationExecution": application,
        "verificationContract": {
            "id": "python-retry-behavior-v1",
            "requiredChecks": [
                "goal-and-dependency-compatibility-review",
                "complete-execution-tree-binding-including-opaque-files",
                "frozen-original-dependency-closure-and-passing-baseline",
                "unchanged-upstream-test-identities-and-results",
                "protected-source-and-installed-wheel-payload-integrity",
                "application-import-origin-and-mounted-retry-policy",
                "allowed-and-denied-methods-status-exhaustion-and-backoff",
                "false-success-negative-controls",
                "recovery-and-exact-tree-publication-review",
            ],
            "completedChecks": [],
            "modelAuthoredCheckersAllowed": False,
        },
        "applicationVerified": False,
        "executionAuthorized": False,
        "publicationAuthorized": False,
    }


def prepare_saved_plan(store, run_id, implementation_hash):
    """Read an existing terminal canonical result without modifying its evidence."""
    from .engine import assert_compatible
    from .investigation import RepositorySession

    run = store.get(run_id)
    assert_compatible(run)
    if run["state"] != "COMPLETE" or run["input"].get("mode") != "planning":
        raise ValueError("Preparation requires a completed canonical planning run")
    checkpoint = run["checkpoint"]
    result = checkpoint.get("planningResult", {})
    artifacts = {item["name"]: item["value"] for item in store.artifacts(run_id)}
    if artifacts.get("planning-result") != result:
        raise ValueError("Canonical result artifact differs from its checkpoint")
    trace = checkpoint.get("reasoning", {}).get("trace", [])
    if artifacts.get("reasoning-trajectory") != trace:
        raise ValueError("Canonical reasoning artifact differs from its checkpoint")
    session = RepositorySession(run["input"]["path"])
    if session.source_snapshot != run["input"]["sourceSnapshot"]:
        raise ValueError("Planning source changed before preparation")
    return preparation_report(
        result,
        session,
        [item["toolResult"] for item in trace if "toolResult" in item],
        provenance={
            "runId": str(run["id"]),
            "objectiveSha256": core.digest(run["input"]["goal"]),
            "planningImplementationHash": checkpoint["implementationHash"],
            "preparationImplementationHash": implementation_hash,
        },
    )


def _library_receipt(result, version):
    lines = [line for line in result["output"].splitlines() if line.startswith(_PROBE_PREFIX)]
    if result["code"] != 0 or len(lines) != 1:
        raise ValueError("Installed-library probe did not return one completion receipt")
    observed = json.loads(lines[0][len(_PROBE_PREFIX) :])
    expected = {
        "versions": {"python": PYTHON, "requests": REQUESTS, "urllib3": version},
        "aliasIdentity": True,
        "defaultAllowedMethods": ["DELETE", "GET", "HEAD", "OPTIONS", "PUT", "TRACE"],
        "policy": {
            "retry": {"get429": True, "post429": True, "patch429": False, "get500": False},
            "remaining": [1, 0],
            "backoff": [0, 2],
            "exhausted": True,
        },
        "legacyControl": "equivalent-in-baseline" if version == MATRIX[0][2] else "removed-in-target",
    }
    if observed != expected:
        raise ValueError("Installed-library probe behavior or identity does not match the matrix")


def probe_retry_environment(preparation: RetryPreparation, *, guard=None) -> LibraryEnvironmentReceipt:
    """Run only the trusted library probe in the canonical offline container boundary."""
    probe = _PROBE_FILE.read_bytes()
    if core.digest(probe) != preparation.libraryProbeSha256:
        raise ValueError("The trusted library probe changed after preparation")
    image_id = core.resolve_image(IMAGE_CACHE)
    if not isinstance(image_id, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
        raise ValueError("Expected one reviewed immutable environment image")
    for _, python, version in MATRIX:
        name = f"reposhift-library-probe-{uuid.uuid4()}"
        try:
            result = core.command(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--name",
                    name,
                    "--pull",
                    "never",
                    "--network",
                    "none",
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
                    "/tmp:rw,noexec,nosuid,size=128m",
                    "--workdir",
                    "/tmp",
                    "--entrypoint",
                    python,
                    image_id,
                    "-I",
                    "-B",
                    "-c",
                    probe.decode("utf-8"),
                    version,
                ],
                timeout=20,
                guard=guard,
            )
            _library_receipt(result, version)
        finally:
            core.command(["docker", "rm", "-f", name], timeout=15)
    return LibraryEnvironmentReceipt(
        binding=preparation.binding,
        environment=preparation.environment,
        imageId=image_id,
        libraryProbeSha256=preparation.libraryProbeSha256,
    )
