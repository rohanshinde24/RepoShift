# Current state

Updated December 6, 2026. This page describes the local implementation and
retained evidence. The baseline was published with explicit authorization;
inference and benchmark campaigns remain held.
The preceding status document is preserved byte-for-byte in the
[historical snapshot](docs/history/CURRENT_STATE.before-2026-12-06-baseline.md).
Archive links retain their original project-root context. Dated historical
failures are not superseded by later passing checks.

## Baseline investigation

| Question | Evidence-backed status |
| --- | --- |
| Current local checks | 273 Python tests, 66 Node unit tests, 21 integration tests and 20 fixture controls passed; build/lint/format checks passed. Independent committed-checkout reproduction is recorded in the baseline receipt |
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
| Azure accounting | One-run durable authorization, atomic pre-request worst-case reservations, four-call/$1 ceilings, unknown-usage retention, actual-usage reconciliation and no HTTP retries for the pinned deployment | Narrow verified model/price policy, not general billing or global multi-user quotas; both paid attempt authorizations consumed |
| Reliability/security | Leases/fences, cancellation, real recovery schedules, offline non-root checks and source pins | Host intake/resource/retention limits, worker credential separation, verifier trust and global admission remain open |
| Evaluation | Retained catalogs, development attempts, failures and delivery evidence | No new benchmark campaign, broad success rate, fair agent comparison, capacity or adoption claim |

## Next work and constraints

Preserve the canonical engine and the unchanged fdir contract. Reconcile any new
baseline incident using the retained phase/lifecycle diagnostics before changing
resources or acceptance. The authorized publication and successful CI run close current remote-baseline
validation. Additional implementation work remains scoped by user instructions.

The next product workstream remains M2: reusable, source-bound capability
contracts alongside substantive Python and Java source modernization. Candidate
screening is not a passing baseline. Existing codemod tooling must be evaluated
before custom transforms; reuse must cross repository boundaries. Do not start
that architecture expansion under this baseline-only task.

M3 rollback/diagnostics and M4 execution hardening remain incremental follow-ups.
Agentic/security work is limited to the previously defined read-only/mock
boundary; no competing orchestration engine is authorized. Inference,
benchmarks and additional migration PRs remain held. Source publication follows
explicit user instructions.
