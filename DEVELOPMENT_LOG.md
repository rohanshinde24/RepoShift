# Development log

## December 2, 2026 — M0 audit and M1a assessment

**Request:** audit before modifying; preserve working Python/TypeScript architecture; develop real multi-language modernization in gated milestones. Do not add technologies or performance claims merely for presentation.

**Audit scope:** six reachable Git commits, current tracked/untracked source/configuration/docs, both execution paths and compiler helper, tests, trusted runners/profiles, benchmark manifests/results, CI and local deployment. Initial HEAD `17fab93`; pre-existing uncommitted delivery/v5 changes preserved. History and working tree show no Java migration support or Python target-language migration adapter. The new request's assumption was recorded rather than treated as an implemented feature.

**Baseline reproduction:** 57 Python tests, 18 Node unit tests, 20 integration tests, and four recipes' five positive/negative fixture variants passed as expected. Build, lint and format checks passed. A real pinned fdir reference run completed with all required checks. Raw outputs remain under ignored `reports/local/audit-*`; portable identities/outcomes are in `docs/evidence/2026-12-02-audit.json`. One dependency deprecation warning was retained. Overlapping checks make durations unsuitable for performance claims. No new benchmark/model experiment or external mutation occurred.

**Highest-impact gaps:** generic repository/multi-language workflow; divergent engines sharing state; verifier/host-resource threat boundaries; global quotas/cleanup/failure classification; missing real model and representative multi-language evidence/costs. Detailed risks and acceptance criteria are in CURRENT_STATE, SECURITY and ROADMAP.

**Implemented M1a:** database-independent `assess PATH [--json]`, typed static discovery adapters for Java Maven/Gradle, Python pyproject, JS/TS package manifests. Reports explicit unexecuted validation, declared metadata, fixed suggested checks, lockfile/test locations and scan telemetry. Bounded POSIX traversal reads only recognized manifests without following links or executing build metadata. No new runtime dependency or execution infrastructure. Human output escapes untrusted control characters. Other commands preserve their existing behavior.

**Validation:** the assessment/CLI focused suite checks mixed modules, malformed/hostile manifests, symlink/FIFO handling, a stat/open link race, directory/credential exclusions, resource budgets, terminal control escaping, no subprocess/DB access and unchanged input. The full Python suite passed 69 tests with one dependency warning after adding assessment. The focused assessment/CLI suite passed 15 tests again after final scanner refinements. CLI smokes on RepoShift and the pinned fdir checkout completed. Identities and scoped telemetry are retained in audit evidence. The full existing baseline was preserved; no test assertions were weakened and no hidden source was supplied to generation.

**Decisions:** retain the native TS compiler and PostgreSQL rather than introduce Tree-sitter everywhere or a workflow service. Static discovery is a separate capability from execution, so an adapter can report useful facts without pretending it can migrate a language. Keep fdir's original acceptance criteria and separate reference/deterministic/model evidence.

**Remaining:** M1 is not complete. No Java/Python migration execution, general request planner, approval state, repair-only mode, incremental semantic index, remote workers, stronger verifier boundary, production deployment, OpenTelemetry, dollar budget, or new performance/adoption result was delivered in this slice. The historical fork reference PR is not model synthesis or upstream adoption. Paid Azure work remains unapproved/unconfigured by this task.

**Next:** M1b engine separation/legacy entry-point safety; then the existing fdir model-delivery gate when an approved model is available, and reviewed deterministic real Python/Java contracts in parallel with no benchmark expansion. Source remains unstaged/uncommitted for review.

## December 2, 2026 — M1b complete; M1d source assessment and Python baseline

**Implemented:** distinct default schemas for Python (`reposhift_python_v1`) and legacy TS (`reposhift_legacy_ts_v1`); database-owned engine/protocol columns; exact ownership predicates on run/task claims and execution mutations; persisted-identity validation before execution effects. Explicit operator namespaces remain supported. Unknown/untagged/future execution records are retained, never automatically adopted. Idempotency cannot turn a foreign record into a compatible job. Status/history within an explicitly shared namespace remains operator-readable.

**Publication:** retired the weaker TS publisher. Legacy submissions cannot request PRs; a stored legacy publication attempt fails before source preparation/outbox, and direct publisher calls reject before network access. The former legacy reconciliation unit test was replaced with the retirement invariant because that implementation no longer exists. The canonical Python publisher and its exact-tree/response-loss/reclamation tests were retained and passed.

**Verification:** final full Python suite **85 passed**, with one existing dependency deprecation warning; Node unit **18 passed**, integration **20 passed**; build, linters, formatting and diff whitespace passed. Thirteen new real PostgreSQL tests invoke both Python and a separate compiled Node client, including deliberate same-schema placement, explicit foreign IDs, expiry, task writes, accounting, idempotency, forged envelopes, unknown versions, upgrades in either order, cancellation and publication refusal. Six clients per engine competing for four jobs each produced no duplicate or foreign accepted claim in that one schedule; this is not a throughput, capacity, availability or exactly-once claim. fdir reference run `d8f3949c-18d3-494d-af57-91a6b3cbe383` completed with engine/protocol identity and all original/independent checks. No inference or PR creation occurred. See `docs/evidence/2026-12-02-m1b.json` and the upgrade contract.

**Decisions/limits:** physical default separation protects ordinary deployment; row predicates protect intentional shared test/operator namespaces. No speculative historical engine backfill, conversion command, new service, or data deletion was introduced. Old executables must be stopped and kept away from new schemas. This is compatibility isolation, not database-role/tenant authorization or zero-downtime cross-version migration. Pending historical external effects require explicit reconciliation before replacement jobs.

**Continued M1d:** pinned and assessed ItsDangerous, jsoup and json-patch sources; recorded rejected proposals instead of forcing changes already implemented or incompatible with declared runtime support. Added safe static setup.cfg discovery when the real Python candidate exposed that metadata gap; disabled interpolation/dynamic imports and report conflicting runtime declarations explicitly. The assessment/CLI focused suite passed 18 tests. ItsDangerous 2.1.2 at `49d263f60b6f78df8924be51262eeb5216ab1468` passed source compilation and all **297 unchanged original tests** on pinned Python 3.11 with its unmodified dependency lock and warning policy, offline/non-root. No wheel/sdist baseline or Python migration adapter is claimed. The next Python packaging contract is in `docs/migrations/python-packaging.md`; selection and baseline evidence are retained. Java migration selection remains open.

**Next:** M1c still needs Azure configuration and explicit paid-use/deployment budget approval; neither is present and no paid call was made. Independently, M1d's next gate is the untouched Python distribution build and a constrained deterministic transformation through the canonical engine, including deliberately validated file additions. No benchmark expansion, upstream submission, adoption or model-success claim. Source remains unstaged/uncommitted and existing v5 work is preserved.

## December 2, 2026 — native Python packaging delivered after M1b

**Completed:** trusted `itsdangerous-pep517` profile version 2, static configuration
planning and AST-guarded deterministic generation through the canonical engine.
Explicit profile-owned additions now use shared validation, exclusive no-follow
creation, protected-file checks and checkpoint replay. Default patches still only
replace existing files. Separate digest-frozen build/test images preserve the old
test lock while using current hash-locked build tools. The TS compiler path remains.

**Observed migration:** ItsDangerous 2.1.2 pinned commit/tree, exactly one new
pyproject.toml, all 297 unchanged upstream tests passed before and after, wheel
payload/metadata parity and narrowly declared sdist bookkeeping, independent
installed-wheel signing/expiry/RECORD checks. Deterministic provider, zero model
requests/tokens and zero repair rounds. Native whole-workflow tests reject both
visible and independent early-success controls; a real coordinator SIGKILL test
replays the accepted added file without duplicate accepted tasks.

**Retained failures:** preparation initially found an ambient wheel/test-lock
conflict; separate images and removing the unused ambient test-image tool restored
consistency without changing original requirements. First run failed because a
checker compared equivalent Python support specifiers as raw text. Corrected to
domain-parser comparison, tested changed-policy rejection, and bumped profile
version before rerunning. All three generated patches are identical; the first run
remains FAILED. See the attempt ledger, not a success-only summary.

**Delivery:** canonical publication run `ab11122d-8326-42fa-9968-3553c89ea253`
completed. [Draft PR](https://github.com/rohanshinde24/reposhift-itsdangerous-demo/pull/1)
is in the previously approved account's fork. Independent readback confirmed pinned
base, parent, head `44fe53d90b18e87bb447908dbc5d588dbe56b9b2`, exact reviewed tree
`f880e05dd85977d05a094de538a2e2309409a6b8`, open draft and one-file diff. The PR
labels deterministic provenance, historical-release scope and local checks. No
upstream-maintainer submission, remote CI result or adoption claim.

**Final regression:** 105 Python tests with one existing Starlette/httpx warning,
18 Node unit and 20 integration tests; build, ESLint, Prettier, Ruff lint/format
including profiles and diff whitespace passed. Focused native positive/negative
and SIGKILL controls passed. Generalized preparation and original fdir reference
regression also passed (`3dd7e2db-6354-4640-ab0a-fc729f2b18bc`). Logs may overlap;
durations are not performance evidence. Portable receipts: `docs/evidence/2026-12-02-m1d.json`
and `docs/evidence/itsdangerous-delivery.json`.

**Limits and next priorities:** M1b complete; M1d Python portion complete, Java
selection/execution open. General Python code migration, general planning/contextual
transforms, production quotas and stronger hostile-code verification remain future
work. M1c model-generated fdir delivery still needs local Azure configuration and
explicit deployment/spending approval plus an enforced dollar budget. No paid call
or new benchmark ran; no defensible before/after performance claim arose. Source
remains unstaged/uncommitted; preserve existing v5 work. Proposed commit message:
`Isolate legacy execution and add verified Python packaging migration`.

## December 2, 2026 — Java Maven compatibility delivered

**Scope and decision:** user explicitly authorized a real Java migration and verified
draft PR in a rohanshinde24 fork, holding benchmarks and paid inference. Selected
JSON-java 20240303 (Public Domain declared source), frozen commit/tree in the contract.
Its Maven source/target 1.8 configuration left the newer-JDK API boundary unenforced.
The reviewed single-POM change uses compiler 3.13.0 and release 8, retaining JDK 8
builds. The separate direct-javac Java 6 and Gradle paths are preserved and unvalidated.
This is a historical-release demonstration, not a current upstream maintainer request.

**Implementation:** narrow `maven-release` dispatch through the existing canonical
engine, static configuration evidence/preconditions, full reviewed POM identities,
minimal deterministic edit, unsupported-layout refusal, no model requests. Shared
build receipt dispatch preserves the Python packaging and TS compiler paths. Trusted
Maven image includes both JDKs, completed-test manifests, original per-JDK JAR API/
resources and a 760-artifact hash lock. Networked preparation stays in containers;
validation uses offline/read-only caches, non-root execution and pinned image IDs.
No generic Java semantic graph or arbitrary source-level codemod was added.

**Observed before/after:** each JDK's original and migrated suite reports 623 cases,
621 passed, zero failures/errors, same two pre-existing stack-depth skips. JAR public/
protected API, runtime resources and class versions match; all 31 class payload
hashes match in the JDK 17 comparison. Independent clients exercise the actual built
JAR on both runtimes. Original JDK 17 source/target accepts String.isBlank(); migrated
release 8 rejects it, while valid String.join() compiles on both runtimes. Scratch
controls are excluded from the delivered source. This demonstrates a specific
compatibility guard, not a measured productivity or population-success improvement.

**Failures retained:** first public-image preparation was interrupted and retried
without changing user Docker settings. Initial profile 1 completed; profile 2 added
cache drift enforcement and per-JDK artifact parity without changing the patch.
First full regression attempt hit the Java recovery test's 90-second pre-interruption
setup wait while Docker suites competed; it was interrupted after 70 other passes.
An unchanged direct diagnostic passed. Serial complete rerun passed with no assertion,
validation or timeout change. All attempt logs are retained and the first partial
run is not counted as a successful full suite. Noexec native-library fallback,
upstream plugin/Javadoc and dependency deprecation warnings remain recorded.

**Final tests:** 115 Python tests (one existing Starlette/httpx warning), 18 Node
unit tests, 20 integration tests, 20 existing positive/negative fixture controls,
build, ESLint, Prettier, Ruff lint/format and diff whitespace passed. The actual Java
SIGKILL/replacement run completed under fence 2 with one accepted patch and the same
reviewed tree. Native positive/early-test-exit/empty-independent-verifier controls
passed. Scheduling tests serially is not a throughput or latency benchmark.

**Delivery:** canonical publication run `f5f9ec12-5078-4a7a-9131-43fec78fb4b3`
reached COMPLETE under profile 2, zero model requests/tokens and zero repairs.
[Draft PR](https://github.com/rohanshinde24/reposhift-json-java-demo/pull/1) is in the authorized fork.
Independent readback matched pinned base, head `23f7b123ee4d377ddbb609ff0a4dbd03d728f804`,
parent, full reviewed tree `c1d5b3d5f7cd315cefdefdb4558dbd7785205cd8`, only POM
file/mode and exact blob bytes. Public rationale states provenance and limits.
Portable evidence: `docs/evidence/java-delivery.json`, `docs/evidence/2026-12-02-java.json`,
`docs/evidence/java-environment.json`; contract `docs/migrations/java-release.md`.

**Remaining:** M1d is complete for narrow Python/Java configuration profiles; M1c
model-generated fdir delivery remains open and paid inference/benchmarks held.
General planning/contextual transforms, operational admission/retention and stronger
hostile-code verification remain roadmap work. No upstream submission/acceptance,
remote CI, release signing/deployment, module-path or production security result.
RepoShift implementation remains unstaged/uncommitted; existing work preserved.
Proposed commit: `Add verified Java Maven compatibility delivery`.

## December 2, 2026 — Core continuation and release baseline (in progress)

**Reconciliation:** all 599 source/evidence fingerprints initially matched the
completed audit. HEAD remained `17fab93166e88b5fefdb817eba8a736acccb5853`;
32 tracked modifications, 105 untracked files and zero staged files predated this
continuation. Classified the existing implementation, frozen v5 assets, portable
delivery evidence, documentation and ignored local/generated outputs. Pattern
scans of current text files and 390 reachable historical Git blobs found no
matching credentials, private keys or personal absolute paths. This is a bounded
pattern scan, not a security certification.

**Initial commit gate (subsequently resolved below):** the user's current request explicitly authorizes coherent
local commits. Automatic approval review nevertheless rejected direct staging
twice, citing an execution constraint prohibiting RepoShift staging. No alternate
index, Git plumbing, copied repository or other staging workaround was used.
At that point the first 55-file baseline commit was planned but no commit existed;
a permissions question was pending. No source push or history rewrite was attempted.

**Independent installation:** exported the exact source manifest into a temporary
directory without `.git`, ignored dependencies or build products. A fresh Python
3.13.2 environment installed version 0.1.0 from the exported project; `npm ci` and
the native-helper build succeeded. Full workflow checks are running serially using
the existing local database and runner images. This is an independent source-copy
rehearsal, not proof of a clean Git clone, fresh image build or release completion.
The old working environment's editable metadata says 0.2.0 while pyproject declares
0.1.0; fresh installation correctly reports 0.1.0. No artificial version bump was
used to hide that stale local metadata.

**Unblocked correctness work:** added persisted implementation identity before
intake and per-fence actual/expected evidence, with fail-closed checks before
execution and pending publication. Three focused database tests passed. Added
canonical local weight-digest pinning and before/after-request checks. Local provider
errors now distinguish transport, HTTP, response/usage, truncation and patch failures
without persisting response/prompt text. Missing usage remains reserved; completed
usage remains charged even for rejected output. Twenty-one provider tests passed,
including changed weights and malformed-response controls. Full changed-source
regression remains pending; these focused passes are not a release claim.

**Reproducibility:** added exact Python runtime/test version constraints from the
fresh resolution, referenced by installation instructions and CI. Package artifact
hashes and isolated build tooling are not locked. Clarified that the published
default branch does not yet contain the local profiles/continuation work.

**Next:** finish independent regression and full-repository reference rehearsal,
then exercise the changed implementation and make one bounded local fdir model
attempt with recorded digest/settings. Paid inference and benchmark campaigns
remain held. Java/Python source modernization and core repair/resource limits
remain open. An isolated agentic prototype is **not yet cleared to start**: first
complete the committed reproducible baseline and stabilize the execution/plan,
diagnostic and verification interfaces; experiments must not own core state.

**Baseline rehearsal completed:** independent original snapshot passed all 115
Python tests with the one existing Starlette/httpx deprecation warning. Full fdir
reference run `7a467096-b674-4e45-bba9-1d4c5a60ee4e` reached COMPLETE with passed
original/independent/protected verification and no model call or publication. Raw
logs and exact export manifest are retained under temporary rehearsal records;
this still does not satisfy the blocked committed-checkout gate.

**Dependency finding and response:** fresh npm installation reported 12 advisories
(one critical, ten moderate, one low). The critical cross-spawn advisory concerns
Windows batch-file spawning, not an observed exploit in this macOS run. Updated
Fastify 5.12.5 to 5.12.8 and refreshed compatible transitive/development resolutions
without force or package scripts. The corrected lockfile's install audit reports
zero known advisories. TypeScript remains 5.9.3; direct dependency major versions
are unchanged. Regression with the new lockfile is pending; zero advisories is not
a security certification. Sources: [cross-spawn advisory](https://github.com/advisories/GHSA-ghv9-86vm-4v8m),
[Fastify advisory](https://github.com/advisories/GHSA-389g-gv7q-r4x8),
[minimatch advisory](https://github.com/advisories/GHSA-c859-jr93-m5j4).

Implementation identity now includes declared Python/Node dependency inputs, with
three additional tests proving lockfile, source and built-helper drift change it.
Actual installed dependency contents and host runtime remain outside attestation.
The independent changed-source installation has been refreshed and its complete
135-test Python suite is running serially. No source edit is being made during that
run; subsequent documentation/evidence updates do not change execution identity.

**Azure preparation:** added `docs/operations/azure-smoke.md`. The offline check
correctly rejects absent configuration and accepts synthetic configuration while
keeping live authorization false and suppressing secrets. No network/model request
occurs in either check. Proposed later smoke limit is one request and $1.00, not
approved spend; dollar-reservation enforcement and retry suppression remain required
before approval can be requested. Current authorized cloud spend remains zero.

**Publication preflight:** the stored authorized fork account is available and
readback confirms `rohanshinde24`; no global account switch or publication occurred.
System Python's certificate-store probe failed before account readback. Retrying
with the application's HTTP client's certificate bundle succeeded with TLS
verification enabled; no trust-store setting or credential was exposed.

**Local commit permission resolved:** the user explicitly answered “Enable local
staging and commits.” A direct retry then succeeded; no workaround was necessary.
Created `6047ffa` for frozen v5 assets and historical delivery evidence (55 files),
then `e22b6cb` for the coupled canonical runtime, legacy isolation, trusted profiles,
tests, migration contracts and dependency inputs (78 files). Staged credential/path
pattern checks passed after reviewing an identifier substring false positive.
The unchanged upstream JSON-java license retains its original trailing blank line;
all other staged whitespace checks passed. No third-party license text was altered.
Documentation is the next coherent local commit, followed by actual committed-clone
reproduction. Source publication remains outside this authorization.

**R0 completed locally:** documentation commit `e0cf6b6` completes the three coherent
baseline groups. The main checkout is clean and no source was pushed. The changed
implementation passed all **135 Python tests** in its independently installed source
copy, with the existing single dependency warning. A separate `git clone
--no-hardlinks` of `e0cf6b6` installed using the version constraints, rebuilt the native
helper and passed 18 Node unit tests, 20 integration tests, 20 fixture controls,
three frozen reference validations, lint/format and dependency-consistency checks.
Its three canonical CLI demonstrations completed with independent verification and
zero model requests: fdir `9ff85052-4311-426d-9126-9724491e1eee`, Python
`88fe4f29-a312-4b5f-9c63-615c720db787`, Java
`a5222a39-61e4-4c6d-827f-ccc8a4db4ff5`. Execution and dependency-input fingerprints
match across the changed-source export, committed clone and main checkout. Existing
runner images/PostgreSQL were reused; no fresh-machine, clean-image-build or remote
CI claim is made. The working environment is synchronized and now reports 0.1.0.

**Reproduction failure retained:** initial committed-clone fdir run
`c932605a-3208-4a82-b536-45b14846b4fd` failed its deadline after a roughly 40-minute
event gap. macOS power logs confirm host suspension during that interval. It accepted
zero patches, made zero model requests and published nothing. The replacement claim
did not extend the run's age-based deadline. A fresh retry with process-scoped idle
sleep prevention passed; no timeout, assertion or acceptance criterion was changed.
Documented the host-awake prerequisite. Raw failure and retry records remain local.

**Evidence and limits:** `docs/evidence/2026-12-02-continuation.json` records commit,
source/result tree, image and implementation identities, actual outcomes, failed
attempt and log hashes. All 531 reachable historical blobs at `e0cf6b6` passed the
credential/private-key/personal-path pattern scan; this remains a limited scan, not
security certification. No paid inference or benchmark campaign occurred. M1c is
next; isolated agentic work remains gated on stable core interfaces, not R0 alone.
Read-only source screening found substantive Spring/Jakarta and Pydantic candidate
changes, but neither is selected, baselined or delivered yet.

## December 2, 2026 — M1c actual local attempt, unsuccessful

Ran the complete pinned fdir migration through the committed canonical engine with
`qwen2.5:7b`, frozen digest/configuration, a 300-second request timeout and the
unchanged overall deadline/verification contract. Run
`7a1332ca-f250-4a93-bd46-26c3db18dbc6` failed before verification/publication. The
model supplied two initial proposals, but the build reported four TypeScript
diagnostics: callback `fs.readdir` chained as a promise and invalid error typing.
The proposed code also violated stated queue/synchronous-path constraints. The first
repair copied both invalid files unchanged; its single permitted no-op retry did
the same, so execution stopped with `Repair produced no effective change after
retry`. No reference patch or manual correction was substituted.

All four requests completed with usage: 15,562 recorded tokens, zero unknown pending
reservations, two accepted **unverified** proposals, one repair round plus its no-op
retry. The first repair's prompt/output counts were 3,935/1,256; it was not a missing-
usage, truncated-response or transport failure. This is observed model-quality
failure, not evidence that every local model is incapable. Model weights were
reported resident by Ollama 0.33.3. No accepted migration, model-success percentage,
PR, paid call or benchmark result is claimed. The three earlier attempts remain
unchanged in the ledger; this is the fourth development delivery attempt.

Portable evidence: `docs/evidence/fdir-qwen2.5-continuation.json`; aggregate ledger:
`docs/evidence/fdir-model-attempts.json`. Source/implementation/image identities,
all usage records, compiler/no-op artifacts and raw-result/proposal hashes are
recorded. Full local execution data remains in PostgreSQL and the run report.

Screened a coding-specific free local fallback,
[`qwen2.5-coder:7b`](https://ollama.com/library/qwen2.5-coder:7b), whose published
package is about 4.7 GB under Apache-2.0. Only 15 GiB was available on the current
disk, so a concrete download-allocation question is pending; no model download has
started. Azure and benchmark holds remain. Continue with evidence-bound typed plan
validation while that resource decision is pending, preserving the same execution
engine and supported contracts.

## December 3, 2026 — Versioned execution plans (validation in progress)

Added an immutable plan v1 contract around the existing planner outputs. It binds
original source and trusted manifest identities, task identities, explicit create/
replace ownership, expected input hashes and source-edge dependency witnesses. It
rejects conflicting scopes, unsafe/reserved identities, unsupported operations,
unknown/cyclic/unwitnessed dependencies, omitted source edges and stale input
evidence. Limits match the existing ten-task/twenty-edit execution budgets. No new
framework or model execution authority is introduced.

The coordinator preserves the existing plan-list artifact, persists `plan-v1` and
its checkpoint identity before workers, and executes only normalized validated
tasks. Recovery refuses plan drift and preserves an old receipt when rejecting a
replacement. Automatic plan revisions and rollback remain unimplemented; the
revision is explicitly fixed at 1. Contract inputs, outputs, side effects, failure
and authorization boundaries are documented in `docs/contracts/migration-plan-v1.md`.

Twenty-five pure contract tests and three actual coordinator/PostgreSQL boundary
tests passed. The first focused run had one initial database connection timeout
and two failures because the new test harness used an intentionally nonexistent
image without doubling earlier baseline checks. Corrected that test setup to
isolate the worker boundary; production baseline/acceptance assertions were not
changed. The failed log is retained and is not counted as a pass. Full serial
regression and full fdir reference validation are running with process-scoped
idle-sleep prevention. Source code is frozen during those checks.

M1c remains open after the preserved model-quality failure. The coding-model
download allocation is still pending; no download, paid inference or benchmark
campaign has started. Java/Python substantive source migrations remain open despite
read-only candidate inspection. The advanced agentic/enterprise workstreams remain
outside this core task.

**Regression and fault-schedule review:** the first complete run produced 162
passes and one Java recovery-test failure. Its original 90-second preparation wait
expired before an accepted checkpoint; no plan-validation failure was reported.
The isolated test subsequently passed unchanged in schedule v1. Observed events
showed about 40 seconds before EXECUTE and less than a second from EXECUTE to
accepted work; original baseline build/visible checks accounted for almost all of
that preparation. These observations diagnose the harness, not migration latency.
The initial failure's precise in-progress stage was lost during schema teardown;
added best-effort stage/event/artifact capture for future setup failures, including
cleanup of any workers claimed before an accepted checkpoint.

**Explicit fault schedule v2, declared before the next run:** the parent test's
preparation allowance now uses the existing 900-second product run budget; its
90-second accepted-checkpoint window begins at EXECUTE. Previously that single
90-second window also included source fetching and baseline checks, even though
individual supported commands already allow more than 90 seconds. This separates
preparation from the fault being tested rather than treating preparation latency
as a recovery result. The test's preparation allowance has changed; the product's
900-second deadline, command/lease budgets, SIGKILL point, accepted-patch replay,
duplicate-task assertions and final independent verification have not. Original
upstream tests are unchanged. V1's failure remains a failure and its timing is not
compared against v2 as a performance result. The product budget is now a named
constant to keep the harness aligned with the actual engine.

Review also added explicit checkpoint plan-schema validation, including rejection
of Boolean values masquerading as integer version 1. A complete fresh serial run
of the revised 165-test suite is next, followed by the real fdir reference path.

**Plan-contract slice completed:** schedule-v2 full run passed **165 Python tests**
with the existing single Starlette/httpx warning. All three real coordinator SIGKILL
cases passed with unchanged replay/duplicate/final-verification assertions. The
full fdir reference run `b192cb56-3306-4fc5-b210-c4ac85990db9` completed with plan
schema 1, 103 unchanged original tests, protected-file and independent checks, zero
model requests and the same `decac5e42a856b3613d6360419f4085aa23f1cba` result tree
as the earlier delivery. Eighteen Node unit tests, build, ESLint, Prettier, Ruff and
whitespace checks passed. No paid call, benchmark campaign, source publication or
new migration PR occurred. The failed schedule-v1 run is retained, not relabeled.

`docs/evidence/2026-12-03-plan-contract.json` binds results to code hashes, execution
identity, the actual plan receipt and raw log hashes. Initial tasks are covered;
the existing sequential repair ledger is separate. M2 remains partial until
substantive Java/Python source transformations and the remaining contextual/revision
interfaces are demonstrated. Candidate screening is portable in
`docs/evidence/2026-12-03-source-candidate-screen.json`; no candidate execution or
new source-support claim follows from it.

**First safe prototype boundary:** after this tested plan-v1 commit, a separately
authorized, isolated mock-only prototype can consume assessment schema v1 and pure
plan validation v1 with source/graph fixtures. It must mock every execution/provider/
state/verification/publication effect and cannot own core state or retries. Live
agentic integration still needs the remaining stable core interfaces; no advanced
prototype or enterprise identity implementation is begun here.

**Next highest priority:** M1c with an appropriate local coding model, once the
pending download-allocation decision is resolved. Free disk was subsequently
observed at 22 GiB, up from 15 GiB at the original question; no download has started.
Paid inference and benchmark holds remain. General diagnosis/rollback, bounded
intake/logs/artifacts and global admission remain open core work.

## December 3, 2026 — Coding-model download and suspended preparation

The user authorized the approximately 4.7 GB `qwen2.5-coder:7b` download and a new
M1c attempt, retaining the original acceptance criteria and paid/benchmark holds.
Installed model digest
`dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`
was verified locally (7.6B, Q4_K_M; Ollama 0.33.3). About 22 GiB remained after
download. Engine, trusted profile and runner identities match the tested baseline;
no execution code or acceptance check changed.

First preparation run `cde6f3fb-abf6-4d93-90c1-e9850f083f9f` expired before inference.
The power log recorded Clamshell Sleep followed by a 900-second maintenance sleep.
It made zero model requests, accepted zero proposals and published nothing. This
is an environmental preparation failure, not a coding-model quality result. Its
receipt is `docs/evidence/fdir-coder-host-suspend.json`; all four prior ledger
entries remain unchanged. The run deadline was not extended or bypassed.

The user has now confirmed the laptop is open and awake. Start a fresh bounded
canonical run using the installed digest and the same 103-test/protected-file/
independent verification contract. Publish only a verified exact tree as a draft
to the authorized `rohanshinde24/reposhift-fdir-demo` fork. No paid inference or
benchmark campaign is authorized.

The awake retry `ea744d2d-4f22-45a7-8a70-697c82f22ec2` reached EXECUTE but failed on
a PostgreSQL connection timeout during its first model request. Run and task
heartbeats also reported connection timeouts. No proposal was accepted and no PR
was published. Its one reservation has unknown usage (15,022 reserved tokens),
which remains reserved rather than being reported as zero inference consumption.
Preserved it separately in `docs/evidence/fdir-coder-db-timeout.json`; all earlier
attempts remain in the ledger. A cold-load/resource contribution is a hypothesis,
not an established cause or coding-quality result.

Before another execution lease, used Ollama's documented empty-message load request
with the same 8,192-token context and generation options. It returned `done_reason:
load` with no generated content. The installed digest was resident, and five
subsequent database readiness queries succeeded. This was non-inference environment
preparation, not a benchmark, synthetic migration or unaccounted generation request.
No production connection timeout, run deadline, source/test boundary or acceptance
check was changed. Proceed with a fresh canonical run while the host is awake.

## December 3, 2026 — Preserve coordinator crash and bound safe read recovery

Readiness-prepared coding-model run `2173841b-fac6-4226-8c4f-69a8ac0a8553`
generated proposals but did not pass the original build. Both build attempts
reported six compiler errors, including replacing the shared `fs` import with
`fs/promises` and introducing `await` into synchronous code. One repair was a
no-op; its permitted retry changed source without fixing those errors. During
the next repair, task polling hit a statement timeout and the failure handler's
run lookup hit a connection timeout, allowing the coordinator to exit before
persisting a terminal state. The original traceback hash, proposals, compiler
diagnostics and usage are preserved in
`docs/evidence/fdir-coder-readiness-attempt.json` and the append-only attempt ledger.
Five requests include four completed usage records (15,834 recorded tokens) and
one unknown reservation (22,124 tokens); these are not a total usage estimate.
Three integrated proposals were unverified. No PR was published.

After the coordinator's lease and original 900-second deadline had expired,
reclaimed the same run through canonical fencing with its unchanged implementation
identity. Fence 2 persisted `FAILED: Run deadline exceeded`, without new inference
or publication. The failed run was neither extended nor relabeled successful.

Added at most four attempts for transient operational errors in only the read-only
run and task lookups, with short bounded backoff and sanitized error-class logs.
Task polling checks the original cancellation/deadline/lease guard before and after
each read and between retries. Generic queries, writes, transactions, fences,
connection/statement/lock timeouts, model options, repair limits and acceptance
criteria are unchanged. Persistent read outages still fail after the fixed bound.
Nine unit cases passed for retry bounds, cancellation/deadline interruption,
nontransient errors, log privacy and no mutation retries. Two real-database
workflow tests passed for recovery without duplicate integration and preserving
the original preparation error through a temporary failure-handler read outage.
Eighteen Node unit tests, build, ESLint, Prettier, Ruff and whitespace checks passed.

Full regression completed: 176 Python tests passed, plus a fresh real fdir
reference delivery through all 103 unchanged upstream tests, protected-file and
independent verification checks, with zero model calls and no publication. Exact
code identities and receipt/log hashes are in
`docs/evidence/2026-12-03-database-read-recovery.json`. M1c remains open pending
a model-generated, independently verified draft delivery. Paid inference and
benchmark campaigns remain on hold.

## December 3, 2026 — Coding-model retry after read recovery

Committed the verified bounded read-only recovery fix as `b30c7a4`, then reloaded
the installed coding model without inference and passed five database readiness
queries. Fresh canonical run `fd115784-3a1c-4d28-8e60-ec26dbc8fbb3` pinned that
implementation, the same model digest/options, source, profile and runner. It
recovered live connection-read failures and continued with coordinator fence 1;
no coordinator replacement was needed. This is one observed recovery trace, not
a comparative reliability or performance estimate.

The model again changed the shared `fs` import and inserted `await` into synchronous
code. Both builds failed with six compiler errors. Its first repair was a no-op;
the permitted retry changed code without clearing the compiler errors. The next
repair was still pending when the unchanged 900-second run deadline fired. The
coordinator persisted `FAILED: Run deadline exceeded` and the CLI exited 1 without
requiring manual terminal-state recovery. Three integrated proposals remain
unverified. Five model requests yielded four usage records totaling 15,834 recorded
tokens; the fifth reservation of 22,124 tokens remains unknown usage, not zero.

Preserved full diagnostics, task/result hashes, model and implementation identity,
readiness, usage and terminal-result hashes in
`docs/evidence/fdir-coder-bounded-read-retry.json`, appending attempt 8 without
altering any of the preceding seven entries. GitHub readback confirmed no branch
or PR exists for this run in the authorized fork. Stopped the selected coding
model and RepoShift compose services, preserving database volumes and all failed
run artifacts. No RepoShift source push, paid inference or benchmark campaign.

M1c remains incomplete. The installed model has repeated the same initial compiler
mistakes and ineffective repair behavior under this frozen contract. Repeating
the same configuration is not evidence of progress. The next core step is a
review of the model's instruction/repair failure using these preserved responses;
any subsequent attempt must keep the original acceptance gates. A reference
delivery is still not an autonomous-model delivery.

## December 5, 2026 — Baseline diagnostics and offline M1c continuation

User authorized the bounded next-stage sequence, retaining all failed records,
the canonical runtime and original acceptance, and withholding source pushes,
paid inference and benchmark expansion. The comprehensive handoff remains the
unchanged historical audit artifact.

Read the actual public CI log for run 45157055584: first original SDK fixture build
failed, with phase output discarded before the assertion. The two local audit
failures likewise lacked phase output; neither is retroactively explained by a
later pass. Added unique per-phase fixture receipts and frozen image identity,
preserving hidden-output privacy and the last successful summary. A Linux control
reproduced EACCES for an input root owned by UID 1001, mode 0700, with compiler
UID 1000; mode 0755 passes unchanged. Public fixture roots now enforce readable
mode. This addresses a proven portability defect, not a proven Mac root cause.
The original-flow observer and first instrumented run each passed 20 controls;
that observation alone does not resolve the historical incident.

Read all eight model runs from their original public/canonical schemas without
mutation. Replayed the latest exact initial and changed-repair patches against
the original pinned source/image; each reproduces six compiler errors. Latest
four completed task results are identical between the last two runs. Five latest
request bodies can be reconstructed from saved payloads and historical provider
source; older uncommitted wire bodies/resource traces cannot all be recovered.
No inference or actual token reservation was made by reconstruction.

Added recognized plain-tsc diagnostic records and multiset progress fingerprints.
A later changed repair with the same compiler errors now fails before another
repair task; location shifts are not progress, reduced multiplicity is. Same-round
recovery and unknown failure formats do not trigger false compiler classification.
Eight pure cases and a real durable coordinator test passed, including preservation
of both diagnostics and absence of repair-2. Three new Node cases prove retained
failed diagnostics, unchanged negative-control assertions and readable fixture roots.

Current continuation verification: **185 Python tests passed**, one existing dependency warning; **21 Node unit tests**, **20 integration tests** and **20 fixture controls** passed. Build/lint/format and whitespace checks passed. A fresh fdir reference run passed its unchanged 103 original tests and independent/protected checks with zero model requests and the same `decac5e42a856b3613d6360419f4085aa23f1cba` result tree. See [next-stage evidence](docs/evidence/2026-12-05-next-stage.json). These passes do not resolve the historical Mac incident or make remote CI green; no live model migration or PR was produced.

Prepared one function-scoped local-model experiment and explicit adapter/security
prerequisites; did not execute it. Full-file output remains the canonical provider
format today. A stronger Azure comparison remains a separate future decision with
monetary reservation enforcement and explicit deployment/spend authorization.
Substantive Python/Java and mock-only agent/security work are prepared as bounded
workstreams, not presented as completed source modernization or live agents.

Fixture receipt/readability slice committed locally as `853f92c`. The subsequent
diagnostic/progress and offline-analysis slice uses the same tested working-tree
code hashes recorded in the next-stage receipt. Neither slice is pushed. The
comprehensive audit handoff remains a separate, unchanged untracked artifact.

## December 5, 2026 — scoped-edit adapter

Implemented opt-in local `function-scope-v1` for the two reviewed fdir async-helper
initializers. The TypeScript compiler owns symbol/range selection, stale-input
and syntax/shape checks, and exact preservation of surrounding source. Python
adapts expression responses into the existing full-file patch and records model
proposal versus deterministic application provenance. Task results and receipts
share the existing PostgreSQL lease/fence transaction. The checkpoint freezes
mode and target policy; default full-file behavior remains available.

Added offline adversarial source-boundary tests, mocked provider/accounting
tests, worker/persistence controls and a reusable pinned-fdir oracle control.
The oracle uses only explicitly labeled reference expressions and passed the
unchanged build, 103 original tests, migration assertion, protected files and
independent checks. No reference fallback was added to runtime generation.

One full-suite Java recovery attempt correctly refused a changed implementation:
the operator rebuilt `dist/tests/scoped-edits.test.js` after renaming a test while
the recovery test was paused. Reversing that string in an in-memory snapshot
reproduced the original saved identity exactly. The failed run/report are retained;
no identity guard, deadline or acceptance criterion was relaxed. Final checks and
the frozen-files rerun are recorded in
`docs/evidence/2026-12-05-scoped-edits.json`.

All eight historical model failures and the original fdir profile remain intact.
M1c is still open. This slice performed no inference, benchmark campaign, PR or
source push. The comprehensive audit handoff remains untracked and unstaged.

## December 5, 2026 — bounded scoped M1c retry

Executed one local `qwen2.5-coder:7b` run with `function-scope-v1` at `018aa57`.
Source, runner, scope policy, implementation and model identities matched the
frozen experiment. No execution files changed during the run. Private capture
retains exact HTTP-client JSON arguments/responses; it delegates unchanged to the
normal transport and is separately hashed from the canonical implementation.

Run `ff17c12e` reached automated `COMPLETE` in 141.821 seconds, with two requests,
5,550 tokens, zero repairs and no unknown usage. The unchanged build, 103 original
tests and existing independent checks passed. Manual review rejected both
promise-chain catch handlers for consuming visitor exceptions. The pinned-image
diagnostic reproduced double walker visitation and incorrect error dequeueing;
reference controls avoid both. The automated pass is a verification false
positive, not M1c success. The runtime result remains intact with a separate
manual rejection in the evidence and development ledger.

The eight historical failure rows compare equal before and after this run.
Observer DB connections timed out three times; this does not prove that canonical
reads failed or establish a cause. The first process filter omitted llama-server;
late supplementary samples are retained with the early resource-evidence gap
explicit. The generated tree and all acceptance files remain unchanged. No second
model retry, paid call, benchmark, publication or source push occurred.

Next: cover and reject visitor exceptions captured by filesystem-error handlers
under the existing contract before another model attempt. See
`docs/evidence/2026-12-05-m1c-scoped-retry.json` and its portable diagnostic.

## December 5, 2026 — visitor-exception verification

Closed the concrete verification gap from the scoped attempt without changing
the migration requirements. Source diagnostics now reject downstream promise
rejection handlers after visitor callbacks, including local aliases and later
`.then` rejection handlers. Independent compiled-code controls exercise visitor
throws on directory success/failure and symlink success with suppression enabled
and disabled. All six must complete in a child process with a fresh nonce; early
successful exit fails final verification.

Preserved the exact rejected modules as hash-checked negative fixtures. The old
checker accepts them; the new checker rejects both. Runner regression controls
also bypass the source checker and separately reject each saved helper, an
early-exit variant and a suppression-only swallowing variant. The reference
remains the positive control. These are offline verification tests, not model
attempts or benchmarks.

The original manifest, source pin, reference, 103-test suite, runner image and
limits remain unchanged. The hidden checker implementation and profile hash
change for new runs. Historical run rows and their old profile identities remain
untouched. Final verification is recorded in
`docs/evidence/2026-12-05-visitor-exception-verification.json`. Further inference,
benchmarks, publication and source pushes remain held.

Final verification passed 203 Python tests (one existing dependency warning),
66 Node unit tests, 20 integration tests, 20 fixture controls and
build/lint/format/whitespace checks. Canonical reference run `43f10904` completed
with zero model requests, unchanged 103-test completion, the independent visitor
checks, and the reviewed `decac5e42a856b3613d6360419f4085aa23f1cba` tree. All nine
historical attempt rows compare equal before/after; the ledger and original retry
receipt are byte-for-byte unchanged. The test database was stopped with its data
volume preserved.

## December 5, 2026 — fixed-verifier M1c retry

Executed one local scoped attempt at `aab14e9` with the tested implementation
`1b7fc6e...`, profile `c7477ea3...`, unchanged manifest/source/image/model pins and
the original limits. A separately hashed private transport capture delegates
unchanged to httpx; the corrected monitor includes llama-server from the start.
No execution or profile files changed during the run.

Run `1a3f3459` terminated `FAILED`: `Repair produced no effective change after retry`.
The initial outputs exactly repeat the preserved rejected modules. Build and all
103 original tests passed; the fixed source assertion rejected the visitor
handlers. Both diagnostic messages reached the repair request. The repair and
its permitted no-change retry returned exact unchanged contents, so the
coordinator stopped before independent final verification or publication. Worker
proposal completion is not a successful migration.

Four completed usage records total 16,314 tokens; no usage is unknown. Observed
wall time was 370.914 seconds including baseline/checks, not a performance
comparison. Eight observer connection timeouts are retained with actual model
CPU/RSS/I/O samples; they do not establish causality or explain away unchanged
model responses. All nine earlier database rows compare equal before and after;
the ledger appends this tenth development attempt without changing the previous
nine. See `docs/evidence/2026-12-05-m1c-fixed-verifier-retry.json`.

No second attempt, paid inference, benchmark, source push or publication occurred.
The database was stopped with its volume preserved. M1c remains open; another
identical request sequence is not selected as the next step.

## December 6, 2026 — Azure delivery reconciliation

The recorded successors to the December 5 investigation implemented durable
Azure reservations, pinned prices/model identity, disabled unaccounted retries,
and preserved a one-call admission failure at $0.001598. Offline replay then
fixed completed-tool envelope handling and clarified expression-only output.
The saved request already replaced its full-file response sentence; the earlier
prompt-conflict diagnosis was corrected without rewriting the failure receipt.

A separately authorized retry at `2d48b44`, run `5603c221`, passed the unchanged
fdir build/103-test/independent visitor/protected-byte contract and manual review.
It reached COMPLETE and delivered draft PR #2 in the authorized fork with remote
tree `964bc8ee6868a85a93096c846ca3c83225381830`. Two calls, zero repairs,
$0.003204 calculated cost and 109.434 seconds including review/publication are
single-delivery observations, not a benchmark. M1c is complete through Azure;
local-model delivery and general source modernization are unproven. All twelve
model-attempt records remain preserved. See the December 6 delivery receipts.

## December 6, 2026 — baseline investigation and local reproduction

**Scope:** fixture/CI diagnostics and current-state reconciliation only. No
inference, benchmark campaign, source push, new PR or CI rerun was performed.
The master directive's existing Python coordinator and verification boundaries
were preserved. No production runner limits, customer directory permissions,
fixture assertions or fdir acceptance criteria changed.

**Forensic findings:** both original Mac failure logs were retained byte-for-byte.
Power logs record Sleep during both capture windows, with each failure log
finalized about two seconds after DarkWake. This establishes host interruption
and supports it as a contributor; logfile lifetime is not an independently
recorded container timeline. Exact Docker/compiler exits remain unproven because
the old harness discarded phase output and containers. Rotated backend logs and
unattributed kernel records cannot establish or exclude historical OOM.

Historical public CI `45157055584` failed at its first original fixture; the
integration suite never ran. It explicitly uploaded no artifacts. Its underlying
error and relationship to the Mac incidents remain unproven. The current CI
configuration separately lacked fdir image preparation required by Python tests;
that prerequisite is now added. CI also starts a timestamped die/OOM event
collector and pre-creates its artifact directory around fixture/integration
checks. A controlled mocked failure retained exit 17 and the lifecycle file,
stopped the collector and skipped integration. No remote pass is claimed.

**Code/test changes:** local commit `365238b` adds the CI preparation/diagnostic
steps and an actual Linux UID mismatch regression. The unchanged compiler fails
with EACCES at a UID-1001 root's mode 0700 and passes at the existing public-input
helper's 0755 mode after dropping to UID 1000. Additional setup capabilities
exist only in this trusted diagnostic test. A separate hypothesis about pytest
root permissions was disproved: unchanged shutil.copytree already copies mode
0755. The proposed Python test change was removed and is not part of the commit.

**Validation:** 273 Python tests passed with one existing dependency warning,
66 Node unit tests and 21 integration tests passed, and all 20 fixture controls
passed serially. Build, ESLint, Prettier, Ruff lint/format, whitespace and CI shell
syntax checks passed. The diagnostic fixture replay retained lifecycle events
for 46 containers; its six exit-1 results are expected negative controls and it
recorded zero OOM events. Sparse samples are not true resource peaks or capacity
evidence. No generic runner/source bytes or resource limits were changed.

An independent local clone of `365238b` used a fresh Node dependency tree from
the unchanged lockfile, rebuilt the helpers and passed all 20 fixture controls
plus both sandbox/ownership tests with a clean Git tree. Its implementation
fingerprint exactly matches the main checkout. Existing Docker images and the
same host were reused; this is not a cold-image build or GitHub Ubuntu CI run.
The first offline dependency install failed ENOTCACHED; that failure is preserved
and the normal locked install succeeded without dependency-version changes.
All 166 installed Node package versions match the lockfile and pip check found
no broken requirements.

**Preservation/status:** all twelve historical model-run rows compare unchanged;
the attempt ledger and all three existing paid records remain unchanged. The
old CURRENT_STATE file is archived byte-for-byte before replacement with the
current inventory. ROADMAP and README now identify verified Azure M1c delivery
and distinguish configuration-only Python/Java support from source modernization.
The baseline receipt records exact checks, artifacts, source/environment identities,
rejected hypotheses and residual limits.

**Remaining gate:** local reproducibility is verified, but full historical forensic
closure and green remote CI are not claimed. Recurrences need retained phase,
container and host evidence. Validation on GitHub awaits an authorized published
revision; source pushes remain held. This baseline task does not start M2
architecture expansion, advanced agents, enterprise features or another migration
experiment. See `docs/evidence/2026-12-06-baseline-closure.json`.

## December 6 — published baseline CI confirmation

Following explicit authorization, source commit `6770145` was pushed to GitHub.
[Run 47632639388](https://github.com/rohanshinde24/RepoShift/actions/runs/47632639388)
completed successfully, including dependency setup, all three profile-image
preparations, Python tests, Node checks, fixture/integration validation and artifact
upload. Current remote-baseline validation is complete. Historical failed runs,
lost diagnostics and uncertain causes remain preserved; this success does not
retroactively resolve them. Inference and benchmark campaigns remain held.
See [the immutable CI confirmation](docs/evidence/2026-12-06-baseline-ci.json).

## December 6 — autonomous directive and cumulative accounting

The uploaded Autonomous Core and Agentic Development Directive is retained
verbatim in `docs/directives/2026-12-06-autonomous-core.md`. The same user request
explicitly authorizes reviewed implementation publication. It supersedes the
previous baseline-only scope and blanket inference/measurement holds; historical
receipts and failures remain intact. M2a, then M2b, then demonstrated agentic
contracts remain the sequence, with read-only tools alongside source capabilities.

Extended the existing canonical model-call ledger with one immutable-by-host-API
parent authorization and named experiments. Atomic grant/experiment reservations
serialize across runs/processes. Unknown Azure usage retains its full exposure;
valid usage reconciles once. Local/free calls also consume the four-call ceiling.
Experiments share their earliest durable run clock, and neither resume nor another
trial resets it. Workers require explicit host prebinding to the intended run and
recheck fences, cancellation, leases and open reservations before model dispatch.
Existing paid provider/context/token guards and exact-tree delivery remain.

The $10 parent and zero-use receipt are recorded in
`docs/evidence/2026-12-06-inference-authorization.json`. Previous separately
authorized calculated cost of $0.004802 is excluded and its three paid calls stay
unchanged. No inference, paid setup probes, benchmarks or new migration attempt
were made in this publication batch. Grant creation only writes local state.

Terra investigation screened Python alternatives and proposed a narrow urllib3
Retry API migration on pinned Databricks CLI and pytrends inputs. Neither baseline
has run; compatibility with urllib3 2.x remains unproven. Sol implementation and
review helped build/check the ledger. These are engineering contributions, not
RepoShift runtime reasoning or agentic success. The candidate receipt preserves
unsupported patterns and the historical upstream correction's <2 constraint.

The new accounting and dispatch controls use offline transports and independent
processes. Full results, local failures and preservation checks are recorded in
`docs/evidence/2026-12-06-cumulative-ledger.json`. A heuristic Git object/history
and current-file scan checks token/private-key patterns and forbidden local paths;
it is not proof that no possible secret exists. The private untracked handoff is
excluded from staging. Runtime and compiled outputs stayed fixed during recovery
validation; resource-sensitive checks ran serially. The evidence-backed résumé
log separates the existing single delivery, new offline controls and unproven
source-reuse/comparative claims.

Next product task: establish untouched M2a baselines, then freeze the source
capability/verification contract before any transformation or new live experiment.

Publication validation preserved an interrupted earlier run (212 passed, three
failures and a teardown error) and a complete rerun (295 passed, two failures,
one setup error). The latter identified a five-second PostgreSQL connection
setup timeout, a 95-second untouched Java baseline Javadoc timeout, and an
isolation-test harness that outlasted the legacy task's ten-second lease.
The test now renews both legitimate owners through their real clients before
adversarial checks and completion; every rejection and result assertion remains,
and no lease, timeout, scope, verifier or acceptance limit changed. Runtime and
compiled fingerprints stayed unchanged. Separate rerun outcomes are retained;
these full-run failures are not relabeled as clean passes.

With user approval, the unrelated high-load background container was stopped
without deleting it or its volumes or changing its restart policy. It reported
on-failure with one allowed retry and zero recorded container restarts since
November 24. Host/Docker contention was observed; that does not establish a
single exact cause for every timeout. No Docker Desktop restart was performed.

**Final local outcomes:** all 15 affected-rerun cases passed, including all thirteen
engine-isolation cases, the database setup-error case, and full Java delivery with
its early-exit controls. Latest outcomes cover all 298 Python cases across the
complete and targeted runs; no clean single-invocation full pass is claimed.
Twenty fixture controls, 21 integration tests and three v5 verifier tasks passed
serially with retained lifecycle events. Node unit tests (66), build/lint/format,
Ruff (58 files) and whitespace checks passed. No inference calls or benchmarks
were made; the authorized grant remains unused at $10. The sanitized receipt
publishes hashes/outcomes, not raw logs or local database URLs. The user-authorized
background container remains stopped; its restart policy and volumes remain.
