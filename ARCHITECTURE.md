# Architecture

Status: December 2, 2026. Labels below distinguish working code from intended interfaces. RepoShift currently has a Python control plane and TypeScript compiler tools. It is not yet a general multi-language modernization service.

## Implemented path

```mermaid
flowchart LR
    CLI[Python CLI / FastAPI] --> DB[(PostgreSQL)]
    DB --> C[Python coordinator]
    C --> A[TS compiler or reviewed configuration analysis]
    C --> W[Bounded patch workers]
    W --> DB
    C --> G[Git worktrees and constrained patch integration]
    G --> D[Offline Docker build/test/probes]
    D --> V[Migration and independent checks]
    V --> P[Python exact-tree publisher]
    P --> F[Authorized draft PR in fork]
```

`reposhift/api.py` validates authenticated submissions and idempotency keys. `store.py` owns transactional run/task leases, fences, events, artifacts, usage reservations, and publication intent. `workflow.py` coordinates subprocess workers, accepted patch checkpoints, builds, tests, bounded repairs, verification, and optional delivery. `provider.py` returns constrained full-file edits; it has no arbitrary shell tool. `analysis.py` calls the built `src/python-helper.ts` through JSON. TypeScript's compiler performs source analysis and targeted repair. This division is retained.

Run states currently include QUEUED, ANALYZE, PLAN, EXECUTE, BUILD, TEST, REPAIR, VERIFY, PUBLISH, COMPLETE, FAILED, CANCELLED. ASSESS, APPROVE, and DIAGNOSE are product concepts, not all durable states. The new assessment command runs locally and independently of this state machine.

Source and editable paths come from trusted recipes/profiles. The fdir profile pins repository commit/tree, image preparation, commands, two editable files, and validation. Reference patches are test oracles and delivery controls. They are never evidence of model synthesis. General goals supplement a recipe; they do not define a verified migration contract on their own.

The legacy TypeScript control plane remains in `src/api.ts`, `src/workflow.ts`, `src/store.ts`, and associated scripts/tests for local development compatibility. M1b separates its default schema (`reposhift_legacy_ts_v1`) from Python (`reposhift_python_v1`) and requires durable engine/protocol identity on execution mutations, even in an explicitly shared namespace. Legacy PR publication is disabled; the Python full-tree publisher is the supported delivery path. Historical untagged jobs are retained without automatic adoption. Stop old binaries before upgrading; application guards do not constrain an old executable with direct DB privileges. Compiler tools remain. See [the upgrade contract](docs/migrations/engine-isolation.md).

## Assessment slice — implemented

`reposhift/assessment.py` defines `AssessmentAdapter`, `Project`, and `ScanLimits`. Java, Python, and JS/TS adapters discover project metadata without evaluating build files. A descriptor-based scanner prunes dependency/generated/hidden directories, rejects over-budget scans, skips special files, and opens manifests without following symlinks. All proposed commands are fixed adapter suggestions; manifest script bodies never become host commands. JSON and human reports label build/tests/security as not run. Human output escapes untrusted terminal control characters.

This is static discovery, not semantic indexing. Reports may contain sensitive declared dependency/runtime metadata; inspect them before sharing. No cache, model retrieval metric, or per-language execution support is implied by discovery.

## Narrow Python packaging adapter — implemented

`migration.py` dispatches the trusted Python configuration profile through the same
coordinator, leases, checkpoints, validation and publisher. Its plan carries static
manifest evidence and absent-target preconditions; it does not invent a Python
semantic dependency graph. `transformations.py` validates the reviewed setup shim
with Python AST without importing it, then generates the exact build-system manifest.
The deterministic provider makes no model call and rejects custom goals.

Patch application remains replacement-only by default. A profile may explicitly
permit an owned new file: normalized containment, absent target, existing non-link
parents, validation before writes, exclusive no-follow creation and checkpoint replay
are enforced. No arbitrary directory creation is allowed. The Python profile resolves
separate digest-pinned build/hidden and original-test images. The coordinator compares
original and migrated wheel payload/metadata and tightly scoped sdist changes; an
independent check installs the built wheel. The compiler-based TS path is preserved.

## Narrow Java Maven adapter

The `maven-release` family uses the same configuration capability dispatch and
canonical engine as the Python profile. The reviewed POM's full digest and structural
compiler-plugin preconditions bind a minimal deterministic text edit. Unsupported
POMs and competing configuration fail closed. No Java symbol/type graph or arbitrary
source-level codemod is claimed.

A trusted image contains both JDK 8 and JDK 17 and a read-only Maven cache. Preparation
checks an artifact hash lock; each run freezes image/profile identities. Completed
original test cases/outcomes and JAR API/resources are compared per JDK. The coordinator
also freezes and compares original/migrated JAR receipts. An independent check uses
the actual JAR on both runtimes, rejects a Java 11 API through the migrated Maven
build and accepts a Java 8 API. Controls use disposable scratch copies only.

## Durable invariants — implemented and limited

The [plan v1 contract](docs/contracts/migration-plan-v1.md) binds original source and
manifest identities, file/operation ownership and source-backed dependencies. The
canonical coordinator pins its receipt before workers and rejects plan drift on
recovery. Legacy plan-list consumers are preserved. No automatic plan revisions or
new execution engine are introduced.

- Submission reuses an idempotency key only with the same canonical request body.
- Run/task writes require current fences, live leases, and applicable cancellation checks. This protects accepted state; it cannot revoke a request already sent to an external service.
- Worker proposals use explicit editable paths and a source snapshot. The coordinator integrates serially, detects changed source conflicts, and replays accepted checkpoints after replacement.
- Before intake, the coordinator persists the implementation/dependency-input fingerprint and records actual/expected identities per attempt fence. Changed-code recovery fails closed before workers and publication; it is not a checkpoint-upgrade mechanism. Actual installed dependency contents and host runtime are not attested by this fingerprint.
- Canonical Ollama runs pin installed model weights in `checkpoint.modelConfig.modelDigest`; the provider checks the tag before and after inference. Version 1 provider failure diagnostics distinguish transport, HTTP, response shape/usage, truncation and patch failures in durable task error JSON. They exclude response and prompt text. This is a local-provider diagnostic contract, not yet a common compiler/test failure schema.
- Requested publication begins only after verification. Its frozen source tree, result tree, parent, branch, and draft identity must match. Persisted PUBLISH intent allows reconciliation after ambiguous responses.
- `COMPLETE` requires requested delivery to finish. A verified-but-failed job is not successful delivery.

GitHub and PostgreSQL cannot share a transaction. Response loss can leave a remote branch/PR before a local receipt. Deterministic identities and reconciliation reduce duplicate risk under tested schedules; they do not establish exactly-once effects for arbitrary concurrent external edits. Model calls can also be charged after an ambiguous timeout; conservative reservations preserve that uncertainty.

## Extension design — planned

Evolve the assessment adapter into separate capabilities, without giving every adapter unrestricted execution:

1. **Discovery:** manifest evidence, runtime/build requirements, modules and unsupported cases.
2. **Indexing:** immutable file identities, symbols/edges with provenance and confidence. TS compiler, Python AST/CST, and Java-native tooling supply semantic facts. Add Tree-sitter only where it supplies missing structure; it does not replace type resolution.
3. **Planning:** versioned tasks with dependencies, owned files, transformation kind, pre/postconditions, validation profile IDs, risk, budgets, and evidence references. A risk approval binds the exact plan/source identity.
4. **Transformation:** deterministic recipe/codemod first, AST/CST transformations next, constrained model edits where needed. Rejected repairs restore a chosen checkpoint; history remains auditable.
5. **Validation:** trusted language-specific images and commands, original build health, normalized failure categories, protected files, independent contracts, dependency resolution and configured security checks. Assessment suggestions are never automatically trusted profiles.

Each capability advertises its demonstrated status. An unknown language or build system must yield an unsupported result rather than a model-only migration claim. .NET uses the same contracts once implemented and demonstrated; Roslyn/MSBuild integration is future work.

## Decisions and alternatives

| Decision | Reason / reconsideration trigger |
| --- | --- |
| Keep PostgreSQL and current Python coordinator | Already exercises durable leases/checkpoints; no demonstrated need for Temporal, Kafka, Redis, or Kubernetes |
| Keep TypeScript semantic tooling | Native compiler facts are more useful than replacing working analysis with generic text parsing |
| Assessment first, no model dependency | Gives developers a safe useful entry point and exposes unsupported execution rather than hiding it |
| Trusted profile execution for now | Arbitrary commands from build files require stronger intake, dependency preparation, and sandbox/verifier boundaries |
| Preserve historical data, stop expansion | Real delivery is the gate; synthetic task volume cannot substitute for external repository correctness |
| Delay incremental indexing/cache design | First record correctness, file identities and invalidation needs on real migrations; do not introduce stale semantic caches prematurely |

Production separation of control plane and workers is a deployment goal. Current workers are local processes with control-plane privileges, not separately authenticated remote executors. See [SECURITY.md](SECURITY.md).

## December 5 diagnostic progress slice

`reposhift/diagnostics.py` parses recognized plain TypeScript compiler failures
into schema-v1 records and a location-independent multiset fingerprint. Unknown
formats/infrastructure failures remain unclassified. `workflow.execute` persists
build diagnostics and a checkpointed fingerprint, permits same-round recovery,
clears it after success and terminates when a later changed repair leaves the
same compiler errors. Existing tests and final verification remain authoritative.
This is not semantic root-cause inference or general rollback.

The fixture harness resolves one image per run and writes unique version-2 phase
receipts before assertions, retaining build/visible diagnostics without exposing
hidden output. Only reviewed public fixture temporary roots are made readable
across host/container UIDs. Production sandbox privileges are unchanged.

The opt-in local `function-scope-v1` adapter selects two trusted fdir function
initializers with TypeScript, validates expression-only responses and preserves
surrounding bytes. It produces the existing full-file patch plus a separate
provenance receipt; the worker stores both in one task-fenced transaction. Mode
and scope policy are checkpointed. Full-file patches, leases, checkpoint replay
and the exact-tree publisher remain canonical. See the
[scope contract](docs/contracts/function-scope-v1.md). Offline reference-expression
controls pass; no live model success is claimed.

The fdir verifier also rejects promise rejection handlers downstream from visitor
callbacks, including local aliases. A separate child of the trusted independent
checker loads compiled helpers and exercises six throwing-visitor cases. Its
nonce-bound completion receipt is required in addition to the existing final
receipt; a zero exit alone is insufficient. The migration contract and original
tests are unchanged. See [visitor exception verification](docs/contracts/fdir-visitor-exceptions.md).

## December 6 read-only planning integration

`investigation.py` supplies bounded descriptor-based repository evidence;
`capabilities.py` registers real adapters with explicit support limits and compiles
source-bound proposals using `planning.validate_plan`. `reasoning.py` implements a
single bounded model/tool loop. CLI `plan --repo --goal` submits `mode=planning`
into the existing Store; the existing coordinator and fenced worker pool execute
reasoning requests through the same reservation/usage ledger. The model has no
shell, database, credential, checker-write or publication tools.

No LangGraph dependency or second durable execution authority was added. Source,
objective, implementation, experiment and individual paid requests are bound.
An interrupted uncertain model task is preserved for inspection instead of
automatically repeated. A durably finalized proposal can complete after restart
without new calls. Planning COMPLETE denotes terminal read-only assessment, never
verified code migration. Execution readiness remains an explicit separate gate.

## Runtime plan execution bridge

An explicit `execute-plan` action can consume a saved planning result for the
supported zero-argument Retry factory subset. It submits `mode=planned-execution`
to the same Store/coordinator, with deterministic execution and no publication or
inference permission. The host revalidates the canonical parent, binds the full
input tree and implementation, and derives environment/test/behavior contracts.
No repository-specific profile is submitted for this path.

Missing dependencies can trigger separately authorized, data-only wheel acquisition
in a source-free container. Hash-frozen wheels feed a network-disabled environment
build; target builds, original tests and installed-policy checks stay offline.
Failures, dependency closures and negative controls remain canonical artifacts.
`COMPLETE` identifies finished automated checks; a separate exact-tree external
review produces the reviewed result and never grants publication permission.
See [supported execution scope and commands](docs/operations/planned-execution.md).
