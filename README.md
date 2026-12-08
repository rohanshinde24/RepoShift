# RepoShift

RepoShift runs reviewed migration profiles through a Python coordinator, constrained edits, Docker checks, and verified draft PR delivery. Supported demonstrations are a TypeScript filesystem migration, reusable Python Retry API modernization on two independent repositories, Python packaging modernization, and a narrow Java Maven compatibility migration. TypeScript uses compiler-based planning; Python Retry uses source-bound LibCST metadata. Local reference and deterministic validation require no paid model.

See the [architecture](ARCHITECTURE.md), [security model](SECURITY.md), and
[roadmap](ROADMAP.md) for supported capabilities, limitations, and acceptance gates.

## Assess a local repository

After installing RepoShift, inspect a local checkout without running its code or
connecting to a database/model:

```sh
python -m reposhift.cli assess /absolute/path/to/repository
python -m reposhift.cli assess /absolute/path/to/repository --json
```

Static adapters discover Java Maven/Gradle, Python pyproject/setup.cfg, and JavaScript/TypeScript
package projects. They report declared metadata, lockfiles, test locations, and
suggested checks for review. Build/tests/security remain explicitly unexecuted.
Discovery alone does not establish migration support. Gradle scripts, dynamic
Python metadata, and transitive dependencies are not evaluated. Scan limits fail
explicitly; hidden and generated/dependency directories are excluded. Assessment
uses POSIX file-descriptor controls and is tested on macOS; Windows is unvalidated.

## Experimental read-only planning

```sh
python -m reposhift.cli plan --repo /absolute/path/to/project --goal "Assess urllib3 Retry compatibility"
```

This submits a repository/goal assessment without a repository-specific migration
profile. `--dependency-policy allow-range-change` explicitly permits dependency
metadata changes; the default and `preserve` conservatively block those edits.
The model cannot grant itself that permission. Permission is not compatibility
proof. Before dispatch, a trusted operator must bind the submitted run to the
existing cumulative inference grant, an exact-source/objective experiment and a
verified Azure budget, using the documented [authorization APIs](docs/operations/cumulative-inference.md).
Then run the canonical worker and inspect the run's artifacts. Setting a budget
environment variable alone does not authorize an unbound run. No model credentials
are needed in repository files or chat.

The planner uses bounded read-only tools and registered capabilities. Its host
checks source/evidence/scope and explicit dependency-change permission before accepting
a proposed plan. It does **not** execute generalized proposals or publish PRs.
Live checks demonstrate a host-valid source/dependency plan, checked abstentions,
and compatibility clarification within the registered urllib3 Retry planning scope.
Negative decisions use typed evidence grounds; they do not present unchecked model
prose as verified facts. Broader goal suitability and application compatibility
still require independent review. See [current grounding evidence](docs/evidence/2026-12-07-grounded-abstention.json),
[earlier preserved failures](docs/evidence/2026-12-07-runtime-decisions.json), and
[the planning guide](docs/operations/planning.md).

To derive a read-only preview and pending execution gates from a completed
host-valid planning run:

```sh
python -m reposhift.cli prepare-plan RUN_ID
```

This uses the saved canonical result and genuine receipts, rechecks the unchanged
source, and grants no execution or publication authority. It makes no model call.
The current prepared library matrix is narrow; incompatible Requests/Python pins
produce a blocked preparation report. Application verification is still required.

The supported zero-argument Retry factory subset also has an explicit
[offline planning-to-execution path](docs/operations/planned-execution.md):

```sh
python -m reposhift.cli execute-plan RUN_ID --acquire-wheels
```

The canonical worker derives requirements, discovers original tests and policy
factories, freezes dependency wheels, and runs original/candidate verification.
No repository-specific profile is supplied. Exact-tree manual review remains a
separate gate; this path makes no inference calls and cannot publish a PR.

## Execution isolation and upgrades

The Python workflow and legacy TypeScript tools use separate default PostgreSQL
schemas and enforce durable engine/protocol ownership on job and task execution.
Legacy PR publication is disabled. Historical untagged jobs remain intact and
cannot resume automatically. Stop old workers before upgrading; see the
[storage and upgrade contract](docs/migrations/engine-isolation.md), especially
for historical jobs or pending publication.

## Real repository delivery

[Draft PR #1](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/1) delivers the verified **reference patch** in a user-owned fork. The remote base, head, and complete tree match [the delivery receipt](docs/evidence/fdir-delivery.json). The subsequently verified Azure model migration is delivered in [draft PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2). All development attempts and failure classifications are preserved in [the attempt ledger](docs/evidence/fdir-model-attempts.json). No new benchmark was run.

The first full-repository target is fdir v6.4.6, pinned to commit
`4a8b167170a049b516fe3aed18dfe1f8ef4a1bdf`. Its unchanged build and all
103 upstream tests pass. The migration replaces callback filesystem operations
in directory traversal and symlink resolution while preserving the public API.
See [the acceptance contract](docs/migrations/first-delivery.md) and
[baseline evidence](docs/evidence/fdir-baseline.json). This is a development
delivery target; it is not a new benchmark suite or a general performance claim.

Prepare the pinned dependency image, with the virtual environment active:

```sh
PYTHONPATH=. python scripts/prepare_repository.py fdir-fs-promises
docker compose up -d --wait
python -m reposhift.cli demo fdir-fs-promises reference
```

The profile supplies the exact source repository and commit. Build/test commands
and dependencies come from the trusted profile. Checks use the full repository,
its compiler settings, and its existing test suite inside offline non-root
containers. Only two specified source files are editable. Binary assets remain
unchanged. Caches and build outputs use disposable scratch space.

For an authorized draft PR, set `REPOSHIFT_GITHUB_REPOSITORY` to the selected
user-owned fork and provide `GITHUB_TOKEN` privately, then add `--publish`.
Publication creates a pinned base branch and checks that the remote result has
the exact verified Git tree. Do not use an upstream maintainer repository for
this demonstration. A transient publication failure leaves the run in
`PUBLISH`; `python -m reposhift.cli worker` reclaims it after a short delay and
reconciles the remote branch/PR. `COMPLETE` requires successful requested delivery.

M1c model delivery is complete through the explicitly authorized Azure provider: [verified draft PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2). Both generated expressions passed all 103 unchanged upstream tests, independent filesystem and visitor-exception checks, protected-byte checks, manual review, and exact-tree publication. The retry used two calls, no repairs, and $0.003204 calculated inference cost. See [delivery evidence](docs/evidence/2026-12-06-m1c-azure-retry-delivery.json). All earlier failures are preserved; local-model delivery remains unproven. The source baseline is published. Paid runs require an explicit spending authorization and a prebound cumulative ledger; see [inference accounting](docs/operations/cumulative-inference.md).

## Deterministic Python packaging delivery

[Verified draft PR](https://github.com/rohanshinde24/reposhift-itsdangerous-demo/pull/1) delivers the deterministic Python result. The `itsdangerous-pep517` profile adds only an explicit setuptools PEP 517
`pyproject.toml` to pinned ItsDangerous 2.1.2. It preserves all original source,
metadata, dependencies and tests. All 297 upstream tests pass; wheel contents
and metadata remain identical, with only declared source-distribution manifest
bookkeeping added. The independent check installs and exercises the built wheel.
This historical-release demonstration does not establish general Python source
migration, model synthesis, or a need in current upstream.

```sh
PYTHONPATH=. python scripts/prepare_repository.py itsdangerous-pep517
python -m reposhift.cli demo itsdangerous-pep517 deterministic
```

Preparation fetches pinned source and dependency/image inputs using the network;
execution checks run offline. Build and original-test environments are separate,
with their resolved image identities frozen per run. To request a draft PR, set
`GITHUB_TOKEN` and `REPOSHIFT_GITHUB_REPOSITORY` to an authorized fork, then add
`--publish`. Credentials never enter check containers. See the
[contract and exit evidence](docs/migrations/python-packaging.md).

## Reusable Python Retry API migration

One frozen LibCST capability replaces deprecated urllib3 Retry API usage and
adds the coordinated dependency floor. Verified draft PRs:
[Databricks CLI](https://github.com/rohanshinde24/reposhift-databricks-retry-demo/pull/1)
and [pytrends](https://github.com/rohanshinde24/reposhift-pytrends-retry-demo/pull/1).
Both original suites pass in the pinned old/new urllib3 environments, with
independent installed-wheel behavior and real interruption/recovery checks.
Pytrends uses declared historical recording adapters; this is bounded reuse on
two inspected historical inputs. See [scope, adaptations and reproduction](docs/migrations/python-retry-api.md)
and [exact-tree delivery evidence](docs/evidence/2026-12-06-m2a-delivery.json).
No inference is required for these deterministic profiles.

## Prerequisites

- Python 3.12 or newer. CI uses Python 3.13.
- Node.js 22 or newer and npm. Python calls a small TypeScript compiler helper for source analysis.
- Git and Docker with a running daemon. The checks execute in a local Docker image.
- Enough free disk space for the PostgreSQL and runner images. Ollama is optional.

These instructions use a macOS or Linux shell. The reference run does not need Azure credentials, a GitHub token, or Ollama.

## Java Maven compatibility migration

[Verified draft PR](https://github.com/rohanshinde24/reposhift-json-java-demo/pull/1) delivers the Java result. `json-java-release` targets the pinned JSON-java 20240303 Maven build. It replaces
source/target 1.8 with release 8 and updates the compiler plugin to retain JDK 8
build support. The benefit is concrete: the newer-JDK build rejects Java 11-only
APIs that source/target alone accepts. The source, original tests, dependencies,
public JAR API and runtime resources are protected.

```sh
PYTHONPATH=. python scripts/prepare_repository.py json-java-release
python -m reposhift.cli demo json-java-release deterministic
```

Checks cover JDK 8 and JDK 17, each with 621 passing original tests and two
pre-existing skips. Preparation verifies resolved Maven artifact hashes; execution
runs offline. This is a reviewed Maven configuration profile, not general Java
source transformation or Gradle support. The separate upstream direct-javac Java 6
workflow is preserved and unvalidated. See the [contract and delivery evidence](docs/migrations/java-release.md).

## Install from a fresh clone

The delivery profiles and continuation changes are published on `master`.
Baseline commit `6770145` passed the complete configured GitHub Actions workflow.
See [CI confirmation](docs/evidence/2026-12-06-baseline-ci.json). Dependency and
runner preparation still require the documented tools and network access.

```sh
git clone https://github.com/rohanshinde24/RepoShift.git
cd RepoShift
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -c requirements-dev.lock -e '.[dev]'
npm ci
npm run build
docker compose up -d --wait
docker build -t reposhift-runner:dev -f runner/Dockerfile .
```

`npm run build` creates the TypeScript parser helper used by the Python service. Docker Compose starts a development PostgreSQL instance on `127.0.0.1:55432`; its credentials in `compose.yaml` are for local use only. The runner image is used for build, visible-test, regression-probe, and hidden-test checks.

`requirements-dev.lock` fixes the runtime and test dependency resolution used
with Python 3.13.2. It does not pin package artifact hashes or the isolated build
backend. Python 3.12 is the declared minimum; this baseline is exercised on 3.13.

## Verify the installation

Run these from the repository root with the virtual environment active:

```sh
PYTHONPATH=. python scripts/prepare_repository.py fdir-fs-promises
PYTHONPATH=. python scripts/prepare_repository.py itsdangerous-pep517
PYTHONPATH=. python scripts/prepare_repository.py json-java-release
ruff check reposhift python_tests scripts profiles
ruff format --check reposhift python_tests scripts profiles
pytest -q python_tests
npm run lint
npm run test
npm run format:check
python -m reposhift.cli demo sdk-options reference
```

Keep the host awake during deadline-bound local workflows. On macOS, prefix a long
command with `caffeinate -i` to prevent idle sleep for that process. Closing the lid
can still suspend execution; a suspended run can expire rather than resume after
its deadline. No global power-setting change is required.

The demo should finish with `"state": "COMPLETE"`, `"verification": {"passed": true, ...}`, and zero model requests. Its complete report is saved at `.runs/<run-id>/report.json`. The Python tests include real PostgreSQL and Docker workflow checks, so they require both services started above.

## Run the API

Copy the example configuration and replace its API token with a random value of at least 24 characters. `.env` is ignored by Git and is **not** loaded automatically.

```sh
cp .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Paste the generated value into `REPOSHIFT_API_TOKEN` in `.env`. In each terminal that runs RepoShift or sends API requests, load the file:

```sh
set -a
source .env
set +a
```

Start the API in one terminal and a coordinator in another. Activate the virtual environment and load `.env` in both terminals.

```sh
python -m reposhift.cli serve
```

```sh
python -m reposhift.cli worker
```

The API listens on `127.0.0.1:3000`. Submit a fixture migration from a third terminal with the same environment loaded:

```sh
curl -sS -X POST http://127.0.0.1:3000/runs \
  -H "Authorization: Bearer $REPOSHIFT_API_TOKEN" \
  -H "Idempotency-Key: local-example-1" \
  -H "Content-Type: application/json" \
  -d '{"recipe":"sdk-options","provider":"reference","configuration":"C"}'
```

The response contains a run ID. Use `GET /runs/<id>` to read its state, artifacts, and events, or `POST /runs/<id>/cancel` to request cancellation. Include the same authorization header on every request. Reusing an idempotency key with the same body returns the same run; use a new key for a new run. The CLI also supports `submit`, `status`, `cancel`, and `demo`; run `python -m reposhift.cli --help` for arguments.

## Choose a patch provider

`reference` uses checked-in reference patches and makes no model calls. `ollama`
uses the local Ollama API and counts against an explicitly prebound experiment's
four-call ceiling. Installing a model alone does not authorize an unbounded run.

`azure` patch generation currently supports the reviewed scoped fdir profile with
a verified model/version/deployment/price policy. Read-only planning is a separate
experimental mode described above. It requires a prebound Azure budget under
a cumulative experiment and explicit `REPOSHIFT_ALLOW_PAID=1`. The host enforces
both the $10 cumulative and $1 per-experiment ceilings, including full unknown
reservations. See [authorization setup and enforcement](docs/operations/cumulative-inference.md).
Credentials stay local; a separate paid smoke probe is unnecessary.

Allowlisted public GitHub sources may be used for local fixture experiments by setting `REPOSHIFT_ALLOWED_REPOSITORIES=owner/repo` and supplying an immutable `baseRef`. Fixture checks do not validate an arbitrary repository's actual build and tests. Draft PR delivery requires a trusted full-repository profile; see the real repository delivery instructions below. Publication binds the pinned base and complete verified Git tree, and never merges the PR.

## Run the evaluation harness

Use a predeclared question, comparable workload and complete failure evidence
when measuring a capability that already works correctly. The commands below
document the existing harness; fixture/reference correctness checks do not
establish model migration success or comparative performance. Paid runs require
a separate explicit authorization.

The original recipes are `sdk-options`, `fs-promises`, `sdk-wrapper`, and `fs-settings`. The versioned v2 benchmark has 20 synthetic instances across four migration archetypes. The v3 suite has six synthetic archetypes. The v4 suite has 12 distinct program behaviors, with four development and eight held-out tasks. The v5 suite adds three adapted source excerpts from separate public repositories, with one development and two held-out tasks. The verifier recognizes these migration patterns. It does not validate arbitrary migration goals.

This command runs one task under configurations A and C using reference patches to check the evaluation harness:

```sh
python -m reposhift.cli benchmark --split development --provider reference --quick
```

Reports are written to `reports/local/python-benchmark-<batch>.json`. A uses one flat patch with up to three visible-test repair rounds. B uses graph planning and bounded workers without repair. C combines graph planning, bounded workers, and the same repair budget as A. Reference patches make no model calls; use `--provider ollama` or a deliberately enabled Azure run to evaluate model-generated patches.

To validate every v4 fixture and run paired A/C trials on its development split:

```sh
PYTHONPATH=. python scripts/verify_v2_tasks.py --suite v4
python -m reposhift.cli benchmark --suite v4 --split development --provider ollama --trials 1 --compare-only
```

To validate the v5 source excerpts without model calls:

```sh
PYTHONPATH=. python scripts/verify_v2_tasks.py --suite v5
```

The v5 task manifests pin upstream commits and file blobs from `JacquesLucke/blender_vscode`, `antfu-collective/bumpp`, and `cakedefi/merkle-proof-tool`. Each task includes the upstream MIT license. The base programs select and, where needed, adapt those sources to the standalone runner. The tests validate the excerpt behavior, not the full upstream repository.

On November 23, 2026, one paired local Ollama `qwen2.5:7b` development trial on the Blender excerpt completed under both A and C after an initial failed check. All-attempt latency was 88,949 ms for A and 130,155 ms for C. This single-file task gives both configurations essentially the same patch path, so the timing difference is model and runner variance, not evidence of an architecture speedup. See the [raw v5 development report](benchmarks/results/v5-development-qwen2.5-7b.json).

One paired held-out trial on each of the two other v5 excerpts passed the `bumpp` text I/O task and failed the Cakedefi JSON reader task under both A and C. The JSON failure was in a visible test for the existing parse rejection value; repair produced no effective change. Each configuration passed 1/2 tasks. Median all-attempt latency was 61,810.5 ms for A and 76,077 ms for C. This two-task excerpt sample does not establish a general success rate or a speed improvement. See the [raw v5 held-out report](benchmarks/results/v5-heldout-qwen2.5-7b.json).

The v2 instances are controlled variants of four archetypes, with two archetypes in each split. Treat the archetype as the independent unit when interpreting those results. The v3 suite has six synthetic archetypes. The v4 tasks exercise 12 program behaviors, but each migration family shares a common scaffold. The eight held-out v4 tasks have not been used for model evaluation. These correlated synthetic tasks do not establish a general migration success rate. A release comparison needs independent unseen repositories, a fixed model and prompt, identical trial counts and budgets, and raw reports retained for audit. The harness alternates configuration order by task and trial to reduce model warmup bias. The report records task, probe, and implementation hashes, the runner image digest, pairs A and C by task and trial, and includes failed attempts in the success and all-attempt latency figures. Each attempt also records `stateTimingsMs` and `checkTimingsMs` to separate workflow time from individual Docker checks. On a resumed run, check timings show the latest check for each stage; state timings cover the full run. A reference run validates orchestration only; it does not measure model migration quality.

### Measured v4 development pilot

On November 22, 2026, I ran one paired local Ollama `qwen2.5:7b` trial on each of the four v4 development tasks. A and C both completed 4/4 tasks. Median all-attempt latency was 80,526 ms for A and 120,007.5 ms for C. A recovered one task after a failed initial check; C required no repair. These are development tasks from two shared scaffolds, so this is a diagnostic pilot, not a held-out performance estimate. See the [raw development report](benchmarks/results/v4-development-qwen2.5-7b.json).

### Measured v3 benchmark

On November 22, 2026, I ran one paired local Ollama `qwen2.5:7b` trial on each of the three v3 held-out synthetic archetypes. A and C used the same model settings, task catalog, and probes. The v3 report did not record the runner image digest, so its exact image cannot be independently verified from the report. Success required build, visible tests, migration assertions, regression probes, forbidden-file checks, and hidden tests to pass. Latency includes failed attempts.

| Configuration | Successful tasks | Median all-attempt latency | Recorded model tokens |
| --- | ---: | ---: | ---: |
| A | 1/3 | 79,648 ms | 11,279 |
| C | 2/3 | 49,935 ms | 11,402 |

This is a three-task synthetic benchmark, not a general migration success estimate. The 62% to 84% success and 41% lower median time figures are not reproduced. See the [raw benchmark report](benchmarks/results/v3-heldout-qwen2.5-7b.json) and [pre-evaluation freeze](benchmarks/results/v3-heldout-freeze.json) for attempts, failures, hashes, and model settings.

Each v2 and v3 archetype has a versioned probe in `benchmarks/probes/`; v4 probes are in `benchmarks/v4/probes/`. RepoShift runs the same probe against the original and migrated code in separate Docker containers. A changed result becomes a visible repair diagnostic. Probes cover selected public behavior, not every possible input. Hidden-test output is still withheld from the model.

When a probe finds a behavior change, the compiler helper looks for newly introduced catch handlers that return literal fallbacks or wrap an error in a generic `Error`. If there is one unambiguous handler and the probe failure matches, a typed repair rethrows the caught error and the workflow repeats its checks. Otherwise the model receives a repair task with the original changed files and the failing probe result. A model repair that makes no effective change gets one bounded retry before the run fails. Both repair paths use the same three-round check budget.

To exercise task-result fencing and stale patch rejection under injected failures:

```sh
PYTHONPATH=. python scripts/run_fault_injection.py --count 1000
```

This simulation covers duplicate requests, worker lease expiry, coordinator lease expiry, cancellation, and patch replay. It checks accepted task results and filesystem patch applications. It does not inject failures into complete model runs or GitHub publication.

Measured simulated reliability, seed `20261121`: 1,000 scenarios, 250 per failure type, produced zero duplicate accepted task results and zero duplicate filesystem patch applications. All 1,000 stale task writes were rejected, and all 750 applicable patch replays were rejected. These figures describe the simulation above, not end-to-end migration success.

## How the system works

```text
reviewed source and recipe
  -> baseline Docker build, visible tests, and regression probe
  -> TypeScript compiler graph and task DAG
  -> PostgreSQL-leased Python workers with targeted context
  -> typed patch and isolated Git worktree validation
  -> Docker build, visible-test, migration, and regression repair loop
  -> migration, forbidden-file, and hidden-test verification
  -> optional draft GitHub PR
```

Python owns the FastAPI service, coordinator, workers, PostgreSQL state, model adapters, patch validation, Docker runner, evaluation harness, and GitHub publisher in `reposhift/`. `src/python-helper.ts` exposes compiler analysis and migration assertions. PostgreSQL stores fenced leases, task attempts, model reservations, checkpoints, events, and artifacts. Model calls have a 30-request and 100,000-token ceiling, and runs have a 15-minute deadline. Hidden-test output is not supplied to the repair model.

## Troubleshooting and cleanup

`npm run fixtures:verify` writes a unique `reports/local/fixture-controls-<uuid>.json`
with phase results, including failures. Preserve that report when diagnosing a
failed fixture check. The [scoped-edit contract](docs/contracts/function-scope-v1.md)
and [visitor-exception checks](docs/contracts/fdir-visitor-exceptions.md) describe
acceptance rules and regression coverage.

- If Docker checks cannot start, run `docker info`, start the Docker daemon, then rebuild the runner image.
- If Python says the compiler helper is missing, rerun `npm ci` and `npm run build`.
- If PostgreSQL connection fails on port 55432, run `docker compose up -d --wait` and check whether another service is using that port.
- If the API returns 401, load the same `.env` in the request terminal and the API terminal.
- If a run fails, inspect `.runs/<run-id>/report.json` for the state, visible diagnostics, and error. Hidden-test output is intentionally omitted.

Stop the local database with `docker compose down`. This keeps its volume; `docker compose down -v` also deletes the local database data.
