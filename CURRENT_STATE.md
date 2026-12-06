# Current state

Updated December 6, 2026. This page describes the local implementation and
retained evidence. The baseline was published with explicit authorization. The
[December 6 directive](docs/directives/2026-12-06-autonomous-core.md) now governs
continued work: one cumulative $10 inference allowance, at most $1/four calls/
15 minutes per experiment, and measurements only after correctness. This
publication batch adds offline accounting enforcement; no inference was used.
The preceding status document is preserved byte-for-byte in the
[historical snapshot](docs/history/CURRENT_STATE.before-2026-12-06-baseline.md).
Archive links retain their original project-root context. Dated historical
failures are not superseded by later passing checks.

## Baseline investigation

| Question | Evidence-backed status |
| --- | --- |
| Published baseline local checks | 273 Python tests, 66 Node unit tests, 21 integration tests and 20 fixture controls passed; build/lint/format checks passed. Independent committed-checkout reproduction is recorded in the baseline receipt |
| December 5 Mac fixture failures | **Inconclusive, not resolved.** Original phase output and containers were discarded. Both failure logs are preserved with matching hashes. macOS records Sleep transitions during their capture windows; both logs finalized about two seconds after DarkWake. Host interruption is evidenced, but exact container/compiler exits remain unproven. Backend logs have rotated and no attributable kernel failure was recovered. |
| Historical public CI | Run `45157055584`, commit `17fab93`, remains failed. Its first failure was `sdk-options/original must build`; integration did not execute. The log explicitly reports no artifacts uploaded. Underlying compiler/container error is missing, so its exact cause and relationship to the Mac failures are unproven. |
| Confirmed Linux fixture defect | A real UID-1000 compiler cannot read a mode-0700 input root owned by UID 1001; identical bytes compile at the prepared 0755 mode. Existing public-fixture permissions fix retained; actual Linux regression added. Production runner user/capabilities and customer repository permissions unchanged. |
| Current CI preparation | Added the missing fdir image preparation before Python tests; Python and Java images were already prepared. Added fixture/integration die/OOM event capture and an artifact directory created before checks. |
| Observed fixture replay | All 20 controls passed using the same generic image as the failing audit. All 46 check containers had retained lifecycle events; six exit-1 results are expected negative controls. No OOM event was recorded during this replay. This does not diagnose or clear historical failures. |
| Published baseline CI | **Passed:** [run 47632639388](https://github.com/rohanshinde24/RepoShift/actions/runs/47632639388), exact source commit `6770145`. Dependency installation, all runner preparations, Python/Node checks, fixtures, integration and artifact upload succeeded. [CI confirmation](docs/evidence/2026-12-06-baseline-ci.json). |

See [baseline investigation](docs/operations/fixture-baseline.md) and
[the current receipt](docs/evidence/2026-12-06-baseline-closure.json).
The published baseline now has both local and GitHub Actions validation.
Historical forensic attribution remains qualified: a passing current run does
not establish the exact causes of the older failures. The original baseline
receipt remains unchanged as a snapshot before publication.

## Verified delivery status

M1c is complete through the explicitly authorized Azure path:
[verified draft PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2).
Run `5603c221-7641-4cf5-9ded-4889c1004e51` reached `COMPLETE`. Both generated
function expressions passed the unchanged 103 upstream tests, migration and
protected-byte assertions, independent filesystem/six visitor-exception checks,
manual review and exact-tree remote readback. The published tree is
`964bc8ee6868a85a93096c846ca3c83225381830`.

The delivery used two model calls, no repairs and $0.003204 calculated cost.
Its 109.434 seconds include manual review and publication; this is one delivery
observation, not comparative performance evidence. All twelve attempt records
are retained, including the earlier automated false positive/manual rejection.
Local-model delivery remains unproven. See
[delivery evidence](docs/evidence/2026-12-06-m1c-azure-retry-delivery.json).

The separate Python packaging and Java Maven deliveries remain narrow,
deterministic configuration demonstrations: 297 unchanged Python tests and
621 passing Java tests plus two pre-existing skips on each recorded JDK. They
do not establish substantive Python/Java source modernization.

## Capability inventory

| Capability | Implemented | Remaining limit |
| --- | --- | --- |
| Control plane | Python CLI/FastAPI, PostgreSQL persistence, worker fencing, execution identity and checkpoint recovery; legacy storage isolated and publication disabled | Local development service; shared bearer token, no tenancy or production deployment |
| Repository intelligence | Static Java/Python/JS/TS assessment; native TypeScript compiler graph and targeted context | No general semantic Java/Python source analysis, unfamiliar-goal planner or incremental index |
| Planning | Source/manifest-bound plan v1, owned file operations, dependency witnesses, cycle/conflict rejection and frozen recovery | No adaptive revisions or reusable cross-repository source capability contract |
| Transformations | Model-generated fdir source migration; deterministic Python packaging and Java Maven rules; scoped TS expressions preserve surrounding bytes | Source scope currently fdir-specific; configuration rules do not establish general source transformation |
| Diagnosis/repair | Bounded TS repairs, tsc fingerprints and no-progress detection; Azure completion/scope failure distinction | Common diagnostic schema, format-repair policy, oscillation handling and selected-checkpoint rollback remain open |
| Verification/delivery | Pinned build/tests, independent checks and completion receipts, protected boundaries, tree-bound manual review and exact-tree draft PR publication | Test contracts bound the claim; no arbitrary-program correctness or maintainer acceptance claim |
| Inference accounting | One durable $10 parent grant with atomic pre-request reservations across runs/processes; each experiment shares at most $1/four calls/900 seconds across trials, unknown usage stays fully reserved, valid usage reconciles once; explicit run binding and dispatch ownership checks | Offline cumulative validation; narrow existing Azure deployment/price policy, not arbitrary-provider billing or multi-user quotas. Two historical one-run authorizations remain consumed and excluded from the new grant |
| Reliability/security | Leases/fences, cancellation, real recovery schedules, offline non-root checks and source pins | Host intake/resource/retention limits, worker credential separation, verifier trust and global admission remain open |
| Evaluation | Retained catalogs, development attempts, failures and delivery evidence | No new benchmark campaign, broad success rate, fair agent comparison, capacity or adoption claim |

## Cumulative-ledger publication validation

The complete Python run recorded 295 passes, two failures and one fixture setup
error. The 15-case targeted rerun passed all engine-isolation tests and all three
affected cases. Combined latest outcomes cover all 298 cases; this is not a clean
single-invocation full-suite pass. Raw failed logs and JUnit reports are retained
locally with content hashes in the [sanitized receipt](docs/evidence/2026-12-06-cumulative-ledger.json).

The isolation harness now renews its legitimate owners using real clients while
checking foreign-engine rejection; no lease duration or assertion changed.
Database setup and untouched Java baseline timeouts passed their unchanged limits
on rerun. All 20 fixture controls, 21 integration tests and three v5 verifier tasks
passed serially; Node's 66 unit tests, build, lint and formatting checks passed.
Runtime and compiled output remained fixed during recovery validation. Historical
26 runs, 24 model calls and two paid authorizations compare unchanged. The new
parent grant has zero calls and zero exposure, with all $10 remaining. No inference
or benchmark was run. M2 source modernization and agentic exits remain open.

## Next work and constraints

The [current directive](docs/directives/2026-12-06-autonomous-core.md) supersedes
the earlier baseline-only scope and holds. Preserve the canonical engine,
unchanged fdir contract and historical evidence. The cumulative prerequisite is
implemented in the existing model-call ledger; see the
[enforcement contract](docs/operations/cumulative-inference.md) and
[validation receipt](docs/evidence/2026-12-06-cumulative-ledger.json).

Next is M2a: establish untouched passing baselines, then freeze a substantive
Python source capability and independent verification before transformation.
[Candidate screening](docs/evidence/2026-12-06-python-retry-selection.json)
proposes a bounded urllib3 Retry API migration. Neither candidate baseline has
been run or accepted; compatibility with urllib3 2.x is not established. Evaluate
existing tooling and demonstrate the same frozen capability on a second
independent repository before declaring reuse. M2b follows with a substantive
Java source migration and OpenRewrite evaluation.

Read-only typed agent tools can advance alongside these capabilities. Live
model-dependent experiments require recorded hypotheses, pinned inputs and
host-enforced limits. Agent-directed mutation remains gated on versioned,
tested planning/diagnostic/rollback/budget/verification contracts. RepoShift owns
state, validation, scheduling and publication. Coding assistants' engineering
work is not evidence of RepoShift agentic decisions.

This user request authorizes reviewed implementation commits and a normal push.
Future implementation publication still follows explicit user instructions.
Verified, manually reviewed migration draft PRs may go to rohanshinde24 forks;
no upstream contribution, merge, release, force push or history rewrite is authorized.
