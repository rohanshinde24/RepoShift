# RepoShift

[![CI](https://github.com/rohanshinde24/RepoShift/actions/workflows/ci.yml/badge.svg)](https://github.com/rohanshinde24/RepoShift/actions/workflows/ci.yml)

Repository modernization with scoped edits, isolated verification, and reviewed pull requests.

RepoShift combines repository analysis, language tooling, and optional model assistance to migrate existing code. It checks changes against the original project’s build, tests, and independent behavior checks before preparing a draft PR.

**Status:** Early development. Verified execution currently supports a small set of reviewed migration profiles. Repository-aware planning is experimental and focuses on Python’s `urllib3.Retry` API; it produces plans for review rather than running arbitrary migrations.

## Capabilities

- **Repository assessment:** discover project structure, manifests, dependencies, and test locations across Python, Java, JavaScript, and TypeScript.
- **Migration planning:** investigate source with bounded tools and propose changes supported by registered migration capabilities.
- **Controlled execution:** restrict editable files, protect original tests, and run builds and checks in offline Docker containers.
- **Verification and delivery:** compare behavior and artifacts, retain diagnostics and checkpoints, and publish reviewed changes as draft pull requests for supported profiles.

## Getting started

You’ll need Python 3.12 or newer and Git. The development environment is tested with Python 3.13. Migration execution also requires Node.js 22 or newer and Docker with Compose.

```sh
git clone https://github.com/rohanshinde24/RepoShift.git
cd RepoShift

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -c requirements-dev.lock -e '.[dev]'
```

Inspect a local repository:

```sh
python -m reposhift.cli assess /path/to/repository
```

Assessment reads project metadata without executing repository code. It requires no database, model credentials, or Docker service.

### Run a local demo

Install the compiler helper, start PostgreSQL, and build the verification runner:

```sh
npm ci
npm run build
docker compose up -d --wait
docker build -t reposhift-runner:dev -f runner/Dockerfile .

python -m reposhift.cli demo sdk-options reference
```

This uses a bundled fixture and a reference patch to demonstrate the execution workflow without a model call. Reports are saved under `.runs/<run-id>/`.

### Try model-assisted planning

```sh
python -m reposhift.cli plan \
  --repo /path/to/repository \
  --goal "Modernize deprecated urllib3 Retry APIs" \
  --dependency-policy allow-range-change
```

This queues a read-only planning run. Azure configuration and a bound spending authorization are required before a worker can process it. Follow the [planning guide](docs/operations/planning.md) for setup, permissions, and supported cases.

A supported saved Retry plan can be executed with optional bounded local repair,
recovered after interruption, and submitted for exact-tree review before draft
publication. Follow the [planned execution guide](docs/operations/planned-execution.md)
for commands, verification requirements, and current validation limits.
The [live validation record](docs/evidence/2026-12-19-live-planned-validation/README.md)
retains the historical model repair outcomes and their limits.
The [typed repair controls](docs/evidence/2026-12-19-typed-repair/README.md) verify
two deterministic repair rounds, budget exhaustion, and coordinator recovery.

## Supported migrations

| Migration | Language | Examples and details |
| --- | --- | --- |
| Callback filesystem operations to promises | TypeScript | [fdir](docs/migrations/first-delivery.md) |
| Deprecated `urllib3.Retry` API modernization | Python | [Databricks CLI and pytrends](docs/migrations/python-retry-api.md) |
| Explicit PEP 517 build configuration | Python | [ItsDangerous](docs/migrations/python-packaging.md) |
| Maven compiler `release` configuration | Java | [JSON-java](docs/migrations/java-release.md) |

These migrations have specific applicability and verification contracts. Java source transformation and broader agent-directed execution are still in development; see the [roadmap](ROADMAP.md).

## Development

With the local services and runner available:

```sh
ruff check reposhift python_tests scripts profiles
ruff format --check reposhift python_tests scripts profiles
npm run lint
npm test
pytest -q python_tests
```

The Python suite includes Docker and PostgreSQL integration checks. Full delivery tests also require the profile images described in the migration guides.

## Documentation

- [Architecture](ARCHITECTURE.md): coordinator, workers, migration tools, and verification flow
- [Security](SECURITY.md): execution boundaries, permissions, and known limitations
- [Planning guide](docs/operations/planning.md): repository investigation and model setup
- [Inference accounting](docs/operations/cumulative-inference.md): request limits and spending controls
- [Roadmap](ROADMAP.md): development priorities and acceptance criteria

## Contributing

Issues and focused pull requests are welcome. For a migration request, include the repository, current and target APIs or versions, and the build or tests that should continue to pass. For bugs, include reproduction steps and relevant diagnostics with credentials removed.
