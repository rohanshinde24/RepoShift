# Current state

## December 5 fixed-verifier M1c retry

The one authorized retry at `aab14e9`, run
`1a3f3459-0579-4b1b-bf18-6046f5285b60`, ended `FAILED` with
`Repair produced no effective change after retry`. It used four local model
requests and 16,314 recorded tokens, with no unknown reserved usage, over about
371 seconds including baseline and checks. These are observations of one
development attempt, not a benchmark or speedup claim.

The initial outputs exactly match the previously rejected scoped candidate. The
unchanged build and 103 original tests passed, while the fixed public migration
assertion rejected both downstream visitor-catching handlers. The model received
the explicit diagnostics but returned exact unchanged file contents in both the
repair and its allowed no-change retry. The workflow stopped before final hidden
verification or publication. M1c remains open; the verifier correctly prevented
the previous false pass.

The engine, profile, scope policy, image, limits and acceptance criteria stayed
frozen. All nine earlier attempt rows compare equal before and after this run;
the ledger appends the tenth attempt without altering earlier entries. Private
capture retains all requests/responses. Runner CPU/RSS/I/O samples cover every
request; eight observer database connections timed out. Those interruptions did
not cause the terminal no-change failure and do not establish a resource-related
root cause. See the [retry evidence](docs/evidence/2026-12-05-m1c-fixed-verifier-retry.json).

No second attempt, paid inference, benchmark, publication or source push followed.
The test database was stopped with all attempt data preserved. Review the
unchanged repair outputs before choosing a new hypothesis; do not repeat the
same request sequence automatically.

## December 5 visitor-exception verification fix

Verification now rejects the saved scoped candidate's downstream promise catches
and later `.then` rejection handlers that can consume visitor exceptions. The
source diagnostic follows local promise/handler aliases; independent compiled
checks exercise six throwing-visitor cases with error suppression on and off.
Those checks require a completed child-process receipt, so early exit cannot
silently pass. See the [verification contract](docs/contracts/fdir-visitor-exceptions.md).

The manifest, original 103 tests, source pin, reference and runner image are
unchanged. Updating trusted checker coverage changes the profile hash for new
runs; it does not change the migration's acceptance requirements. The preserved
automated `COMPLETE` and manual rejection remain intact. No further inference,
benchmark or source push is part of this slice; M1c remains open.

Validation is recorded in
[visitor-verification evidence](docs/evidence/2026-12-05-visitor-exception-verification.json).
All 203 Python tests, 66 Node unit tests, 20 integration tests and 20 fixture
controls passed, alongside build/lint/format checks. A fresh canonical reference
run passed the unchanged 103 tests and strengthened independent checks with zero
model requests and the same `decac5e42a856b3613d6360419f4085aa23f1cba` result tree.
All nine historical attempt rows compare equal before and after validation.

## December 5 bounded scoped M1c retry

Run `ff17c12e-1868-4bb4-9b73-736907041196` reached automated `COMPLETE` in
141.821 seconds with two local coding-model requests, 5,550 recorded tokens and
no repairs. The build, unchanged 103 original tests and existing independent
checks passed. The scoped adapter preserved imports, types and synchronous
siblings. **Manual review rejected the migration; M1c remains open.**

Both proposed helpers attach `.catch(...)` after visitor success handlers. A
throwing visitor is treated as a filesystem failure; the walker invokes it twice.
A post-run diagnostic in the pinned Node 18/TypeScript 5.3.2 image reproduced both
defects and confirmed that the reference helpers avoid them. Existing static
diagnostics check try/catch but miss this promise-chain shape, and independent
checks do not inject visitor exceptions. This is an automated verification false
positive against the existing contract. No acceptance file or generated source
was changed to turn the result into a pass.

The original `COMPLETE` row, two expressions, private client request/response
records and manual rejection are preserved separately. The eight earlier failure
rows are unchanged. Three observer DB connections timed out; execution still
finished. Resource evidence is partial because the primary filter missed the
`llama-server` name until a supplementary monitor began near the end of request 2;
it cannot establish the cause of database stalls. See the
[retry receipt](docs/evidence/2026-12-05-m1c-scoped-retry.json).

No second attempt, paid inference, benchmark, PR or source push occurred. Fix the
verification gap for this already-required behavior before another model retry.

## December 5 scoped-edit continuation

The opt-in local `function-scope-v1` adapter now restricts fdir proposals to the
two reviewed async-helper expressions. TypeScript selects and hashes the targets;
the host validates expression syntax/signatures and preserves surrounding bytes.
Workers retain the canonical full-file patch and atomically store separate
provenance under run/task fences. The checkpoint pins the mode and scope policy.
See the [contract](docs/contracts/function-scope-v1.md).

Offline reference-expression controls passed the unchanged pinned fdir build,
103 original tests, migration assertion, protected files and independent checks.
These controls use an explicit reference oracle and make zero model requests.
M1c remains open; all eight model failures remain intact. Paid inference,
benchmarks and source pushes remain held. Verification details are recorded in
[scoped-edit evidence](docs/evidence/2026-12-05-scoped-edits.json).

Validation passed 47 Node unit tests, 20 integration tests and 20 fixture controls.
The first Python run had 199 passes and one Java recovery refusal caused by an
operator rebuild during the paused test. The frozen-files rerun passed that Java
test plus all 16 adapter tests, including an added Unicode/CRLF bridge control:
201 unique Python tests passed across the runs. The original refusal and report
are retained; no recovery guard or acceptance check was relaxed.

## December 5 next-stage continuation

Starting commit: `32d7fcc`; the prior comprehensive handoff is the historical audit
snapshot, not a claim that the baseline was green. The audit found two different
fixture-control failures. New receipts preserve actual build/visible output before
assertions and keep every attempt under a unique identity. A Linux UID/mode
control reproduced a concrete private-root permissions defect; reviewed public
fixture roots now permit non-root container access independently of host UID.
The historical Mac failure cause is still unresolved, and the old CI log cannot
prove its underlying container error. See [baseline diagnosis](docs/operations/fixture-baseline.md).

All eight fdir model attempts were inspected in their original schemas without
adopting or changing them. Saved initial/repair patches reproduce the same six
errors in the original pinned compiler; latest prompt bodies were reconstructed
offline where provenance permits. Structured plain-tsc diagnostics and a repeated
compiler-error guard now stop an ineffective changed repair before another repair
task. This is not a general diagnosis/rollback layer or model migration success.
The [offline analysis and one scoped-edit experiment](docs/migrations/fdir-offline-diagnosis.md)
record evidence gaps, edit-interface alternatives, required scope-adapter gates,
and mock-only future work. No new inference, PR, benchmark, Azure setup or source
push occurred. Paid inference and benchmark campaigns remain held.

Current continuation verification: **185 Python tests passed**, one existing dependency warning; **21 Node unit tests**, **20 integration tests** and **20 fixture controls** passed. Build/lint/format and whitespace checks passed. A fresh fdir reference run passed its unchanged 103 original tests and independent/protected checks with zero model requests and the same `decac5e42a856b3613d6360419f4085aa23f1cba` result tree. See [next-stage evidence](docs/evidence/2026-12-05-next-stage.json). These passes do not resolve the historical Mac incident or make remote CI green; no live model migration or PR was produced.

The plan-v1, isolation and three reference/deterministic deliveries below are
retained. M1c remains open. Substantive Python/Java source migration, general
rollback and advanced agents remain unimplemented; the scoped adapter added above
has only offline validation.

Audited December 2, 2026 at `17fab93` (then six reachable commits), with substantial
uncommitted delivery and v5 evaluation work. That read-only audit changed no source.
The authorized continuation has now committed frozen assets/evidence as `6047ffa`
and the canonical runtime/profiles/tests as `e22b6cb`. No implementation source has
been pushed. This remains a development baseline, not a released package.

Continuation safeguards pin execution/dependency inputs before intake, reject
changed-code recovery and local weight-digest drift, and retain bounded provider
failure classifications without response/prompt text. Python development dependency
versions are constrained; compatible Node dependency updates remove the advisories
reported by the fresh install's lockfile audit. The changed implementation passed
135 Python tests in an independent source installation. A fresh local Git clone of
`e0cf6b6` passed 18 Node unit tests, 20 integration tests, 20 fixture controls, three
frozen reference validations and all three real-repository CLI workflows. Its
execution/dependency identity matches the main checkout. Existing runner images
were reused; this is not a clean-image-build or fresh-machine claim. One fdir
reproduction failed after host suspension; the unchanged-deadline retry passed.
See [continuation evidence](docs/evidence/2026-12-02-continuation.json). Model delivery,
Java/Python source modernization and operational quotas remain open; paid inference
and benchmark campaigns remain held.

## December 3 plan-contract milestone

The initial migration plan is now a frozen, versioned contract with source/manifest
identity, file-operation ownership and graph-backed task dependencies. The
coordinator pins it before workers and refuses changed/unsupported plan recovery.
The complete revised suite passed **165 Python tests**, including actual SIGKILL
recovery for all three demonstration languages. A full fdir reference run completed
with its unchanged 103 original tests and the same reviewed result tree. Eighteen
Node unit tests and build/lint/format checks also passed.

The earlier run had 162 passes and a Java fault-test preparation timeout; it is
retained. Fault schedule v2 separates the existing 900-second preparation/run budget
from the unchanged 90-second worker-checkpoint window. Product deadlines and
upstream/final verification checks are unchanged. See the [contract](docs/contracts/migration-plan-v1.md)
and [evidence](docs/evidence/2026-12-03-plan-contract.json). Sequential repair remains
separately checkpointed; automatic revisions, rollback and substantive Java/Python
source modernization are still open.

## Reproduced baseline

Before implementation, the existing suites and real reference workflow were started against local PostgreSQL and Docker. No model inference, benchmark trial, cloud deployment, or PR creation was performed. Runs overlapped; their elapsed times are not performance comparisons.

| Check | Result |
| --- | --- |
| Python tests | 57 passed; one Starlette/httpx deprecation warning |
| Node unit tests | 18 passed |
| Node integration tests | 20 passed, including protocol doubles and process interruption |
| Fixture controls | Four recipes × original/reference/incomplete/behavior-bug/forbidden produced expected outcomes |
| Build, ESLint, Prettier, Ruff checks | Passed |
| fdir full-repository reference migration | `COMPLETE`; unchanged upstream suite, migration assertions, protected-file checks, independent checks passed |

Raw output: `reports/local/audit-*-baseline.*`. Portable summary: [audit evidence](docs/evidence/2026-12-02-audit.json). fdir run: `d113619d-a58e-4388-bc26-1d7d9a584e4f`. Tests use local doubles for Azure and ambiguous GitHub responses; they do not establish production availability or live Azure inference.

Historical December 3 plan-contract regression: **165 Python tests**, **18 Node unit tests**, **20 Node integration tests**, build/lint/format and whitespace checks passed. Later December 3 read-recovery evidence records 176 Python tests; see the December 5 section above for current continuation results and the unresolved fixture incident. Thirteen tests use actual Python/Node clients against PostgreSQL to prove engine isolation. The canonical fdir reference regression still completes. [M1b evidence](docs/evidence/2026-12-02-m1b.json) preserves its earlier 85-test checkpoint. The new deterministic Python profile passes all 297 unchanged ItsDangerous tests, distribution parity and installed-wheel checks, including separate early-exit negative controls and accepted-file recovery after coordinator termination. See [Python exit evidence](docs/migrations/python-packaging.md). Java delivery is independently verified in the approved fork. Its Maven profile passes its original suites on JDK 8/17 (621 passes, two original skips each), API/resource parity, API-boundary controls, real coordinator recovery and false-success controls; see its [contract](docs/migrations/java-release.md). Real-model fdir delivery remains open. These counts are validation scope, not performance measurements.

## Capability inventory

| Capability | Implemented evidence | Limit |
| --- | --- | --- |
| Python control plane | FastAPI, CLI, PostgreSQL, multiprocessing coordinator/workers | Local development service, shared bearer token; no tenancy or production deployment |
| TypeScript analysis | Compiler import/reference graph, SCC grouping, targeted context, two typed catch repairs | `.ts` only; hard-coded compiler options, no general tsconfig/project-reference resolution, no incremental index |
| Migration planning | TS graph/DAG planning; Python/Java configuration evidence and preconditions, explicit scoped additions | No general request-to-plan compiler, risk approval, or incremental replanning |
| Execution/repair | Fenced leases, worktrees, serial integration, bounded repair/no-op retry, Docker checks | Failed repairs remain in attempt history and become the next repair base; no general rollback selection |
| Full repository validation | Pinned fdir (103 tests), ItsDangerous packaging (297 tests), and JSON-java Maven (621 passes, two original skips per JDK) profiles | Most catalog tasks are fixtures or adapted excerpts; arbitrary repositories are not supported migrations |
| Delivery | Exact base/tree Python publisher; fdir reference, [Python packaging draft PR](https://github.com/rohanshinde24/reposhift-itsdangerous-demo/pull/1), and [Java Maven draft PR](https://github.com/rohanshinde24/reposhift-json-java-demo/pull/1) | All eight retained fdir development attempts failed (including one with no model request); no maintainer acceptance or model-success claim |
| Reliability | Real DB/Docker cancellation and coordinator replacement; seeded state-store simulation | No live GitHub response-loss experiment, multi-host availability result, or 10–20-job capacity claim |
| Evaluation | Frozen v1–v5 catalogs, paired summaries, differential probes, retained failures | Synthetic correlation/excerpt limits; no multi-language benchmark, fair agent baseline, or dollar accounting |
| Security | Allowlisted source pins, constrained patches, offline non-root checks, no credential mounts | Same-user in-container test/code trust, shared host/kernel, host parsing/fetching, no global artifact quota |
| Observability | Run/task IDs, events, check/stage durations, recorded usage | No OpenTelemetry instrumentation, complete failure taxonomy, memory profiling, or cost attribution |

## Target-language support

The checked history starts with a TypeScript migration prototype and later moves orchestration into Python (`c30b78d`). At the initial audit, no Java migration implementation or fixtures were found. Python orchestration alone was not Python target-language migration support. M1d adds narrow deterministic Python packaging and Java Maven profiles. Java support means the reviewed Maven contract, not a general Java semantic adapter. The original request's assumption of existing Java/Python migration support did not match the audited checkout; no implementation was removed.

After this audit's first implementation slice, `python -m reposhift.cli assess PATH [--json]` discovers Java Maven/Gradle, Python pyproject/setup.cfg, and JS/TS package projects through a typed static adapter interface. It reports manifests, declared dependencies where parsed, runtime declarations, test filenames, lockfile presence, proposed checks, scan counts and indexing time. It never executes those checks or contacts a model/database. Only one reviewed Java Maven configuration profile executes; general Java/Python source transformations and .NET support remain unimplemented. The reviewed Python packaging and Java Maven profiles use the canonical engine; they do not infer commands from assessment. Gradle dependency resolution, Maven inheritance, Python dynamic metadata, workspaces, and transitive dependency resolution are not inferred. C# filenames can be counted without claiming an adapter.

## Five highest-impact gaps

1. **P1 — General repository workflow and multi-language coverage remain incomplete.** `RunInput` requires a recipe; `core.PROFILE_IDS` now contains three repositories; narrow Python and Java configuration planners complement TS compiler planning, but arbitrary requests remain unsupported. **Started:** safe assessment now provides a usable intake command. **Exit:** reviewed requests and real Java/Python/TS migrations meet [M1](ROADMAP.md), including independent validation and patch export/delivery.
2. **P1 baseline finding — divergent execution engines shared durable state. Remediated in M1b.** Default schemas are now distinct and all execution mutations require engine/protocol compatibility, including intentionally shared storage. Thirteen real mixed-engine tests cover foreign IDs, expiry, concurrency, unknown versions, upgrade order and forged envelopes. The weaker legacy publisher was retired; canonical publication tests remain. Old history is retained without automatic adoption. Stop old binaries before upgrading; see the [storage contract](docs/migrations/engine-isolation.md). This is application compatibility isolation, not separate database-role authorization.
3. **P1 — Independent verification is not a hostile-code security boundary.** `runner/check.cjs` trusts child exit status; the fdir and Python-profile runners add completion receipts, but untrusted code and verifier still share a user/process environment and visible checks can inspect same-container files. Host-side `core.tree` reads files before applying size handling; `command` bounds returned output but its temporary log can grow until timeout. **Exit:** adversarial early-exit/tampering tests for every runner, bounded intake/logs, documented threat tiers, isolated verifier design before arbitrary public workloads.
4. **P1 — Per-run limits do not provide operational quotas.** Two workers per run, finite repairs, and fenced writes work, but concurrent coordinators have no global admission limit; `.runs` and artifacts have no retention policy. Failure kinds are mostly strings; source fetch and model requests do not uniformly interrupt immediately on cancellation. **Exit:** configured admission/disk limits, cleanup that protects active jobs, typed failure/retry policy, interruption tests covering all long operations.
5. **P2 — Evidence and economics do not support the target claims.** No real-model fdir success, production pilot, valid multi-repository speedup, or cost per successful migration. Azure identity/pricing is not frozen like Ollama config and no dollar ceiling exists. **Exit:** reproducible real delivery first; versioned telemetry and fair repository-level experiments afterward, without tuning held-out cases.

These are design/code findings, not claims of observed credential theft or remote exploitation. Risk and sequencing are recorded in [SECURITY.md](SECURITY.md) and [ROADMAP.md](ROADMAP.md).
