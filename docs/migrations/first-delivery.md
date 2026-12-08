# First real repository delivery: fdir

M1c model-generated delivery is complete via the explicitly authorized Azure
provider: [draft PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2).
Run `5603c221-7641-4cf5-9ded-4889c1004e51` reached `COMPLETE` after passing all
103 unchanged upstream tests, independent filesystem and six visitor-exception
controls, protected-byte checks, manual review, and exact-tree publication.
It used two model calls, no repairs and $0.003204 calculated inference cost.
See [model delivery evidence](../evidence/2026-12-06-m1c-azure-retry-delivery.json).

The earlier [reference PR #1](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/1)
proved the delivery mechanism. All eleven previous model-attempt records remain
unchanged in the [attempt ledger](../evidence/fdir-model-attempts.json). The
original local-only model variant remains unproven; the user explicitly
authorized Azure for this M1c attempt. No behavior, verification or protected-file
criterion was relaxed. RepoShift release/source pushes and benchmarks remain held.

## Frozen source

- Repository: https://github.com/thecodrr/fdir
- Release: v6.4.6
- Commit: `4a8b167170a049b516fe3aed18dfe1f8ef4a1bdf`
- Git tree: `47e91e9b2d1a91e671ed4362a1c191aa461b85af`
- License: MIT. Retain the full repository and license, including binary assets.
- Dependency source: the unmodified upstream `package-lock.json`; `npm ci --ignore-scripts` prepares a dedicated image. Repository install scripts never execute on the host.
- Validation runtime: Node 18 on Debian Bookworm, pinned by container digest in the profile Dockerfile. The generated library must retain upstream Node >=12 compatibility; use `fs.promises` rather than introducing a newer runtime requirement. This first delivery validates execution on the recorded Node 18 runtime only.
- Baseline: actual `npm run build` (`tsc`) and `npm test -- --threads=false`: 103 passed, zero skipped, zero failed. Full local report: `reports/local/real-repo/fdir-stable-baseline.json`.

The container uses a working directory two levels below `/` because upstream relative-symlink tests assume that depth. `/etc` is searchable but not listable by the non-root test user because upstream permission tests expect a restricted directory there. These are explicit environment prerequisites, not edits to tests or migration inputs.

## Migration contract

Replace callback filesystem operations with native promise operations in exactly these files:

- `src/api/functions/walk-directory.ts`: asynchronous `readdir`.
- `src/api/functions/resolve-symlink.ts`: asynchronous `realpath` followed by `stat`.

Keep synchronous operations, exported signatures, CLI/package configuration, callback and promise crawl APIs, output paths, counts, depth limits, error suppression, symlink cycle handling, and abort behavior intact. Preserve original error identity. Dequeue once for each enqueued operation; visit directory entries before dequeuing. Tests, lockfile, compiler settings, metadata, CI, all other source files, and binary assets are protected.

This is a two-module migration across the real traversal and symlink paths. Unlike the earlier proposed helper-and-two-callers example, it does not require a public async signature change. Do not manufacture extra edits to reach a file count. This delivery proves full-repository validation and PR identity; it does not establish general call-graph propagation or concurrency speedup.

## Exit criteria

| Milestone | Required evidence |
| --- | --- |
| 1. Source freeze | Exact commit/tree and license recorded; complete untouched build and test pass retained. Complete. |
| 2. Trusted runner | Complete. Actual commands run offline, non-root, from read-only input. Reference run `6cb60db1-209c-4053-b8a8-468f3bbf618c` passed build, upstream tests, migration/protected-file checks, and independent verification. Unit checks reject incomplete migrations and forbidden edits. |
| 3. Model migration | **Complete through the explicitly authorized Azure path:** run `5603c221` passed all 103 upstream tests, migration assertions, protected-file checks, independent error/order checks and manual review without human patch edits. All previous attempts retained. The original local-model-only variant remains unproven. |
| 4. Recovery | Regression checks exercise active check cancellation within 10 seconds; deadline enforcement; coordinator and worker interruption recover without duplicate accepted integration; stale results are rejected. |
| 5. Delivery | **Complete for reference and Azure providers:** [PR #1](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/1), [PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2). Draft PR in the selected user-owned fork; exact pinned base and verified Git tree; automatic reconciliation after response loss; inspect remote PR identity. No upstream PR. |
| 6. Release | **Partial; RepoShift source release remains held.** Fresh instructions reproduce delivery. PR/report identify base/head/tree, runner, checks, repairs, and one actual recovery trace. Final required checks pass. |

Publication must never substitute a current default-branch tree for the verified base. A pending publication remains recoverable after network errors. Cancellation may race with an in-flight remote creation; record and reconcile any resulting PR rather than claiming cancellation undid it.

## Candidate decisions

- TypeStrong/tsconfig: one implementation file; insufficient multi-module exercise.
- tsconfig-paths: callbacks are part of its public filesystem injection contract; avoid unnecessary API redesign for this first delivery.
- ts-node-dev: rejected after three unchanged transformer tests failed on two compatible runtimes. No source/test fixes were made to force acceptance.
- fdir development head: rejected because of existing test failures. Selected the stable v6.4.6 release, whose baseline passes with documented environment prerequisites.

## Measurement policy

No new benchmark suites before verified delivery. Ordinary run evidence includes source/module scope, native operations migrated, upstream test count, model requests/tokens, repairs, and verification/delivery duration. None is a general success-rate estimate.

Useful before/after measurements may include cancellation latency and automatic recovery from a fixed publication-response-loss scenario. Retain conditions and raw outcomes. Directory-crawl throughput is domain-relevant, but promises are not assumed faster: measure only with representative fixed trees and equivalent verified outputs when delivery works, and retain regressions. Do not add helpers, parallel tasks, or selective trials to manufacture a speedup. Resume claims require recorded evidence and explicit scope.

The authorized destination is https://github.com/rohanshinde24/reposhift-fdir-demo, a user-owned fork. The runner preserves dependency executable links in a disposable copy; approved npm tools execute inside that bounded scratch mount. Hidden-check details are excluded from ordinary run artifacts.

The final evaluator requires a structured upstream report with exactly 103 passing tests and a separate completion receipt from independent checks. A zero exit code without completed assertions is rejected. Reference-source attribution is retained in `profiles/fdir-fs-promises/LICENSE.upstream`.

The first Ollama delivery uses one model worker while retaining DAG planning and bounded repair. This avoids overlapping requests and extra model memory on the local machine. The report records the worker limit; this run cannot support a concurrency speedup claim.

The 7B-model attempt (`a5c57cfc-f84a-4f92-b02c-cd9908f1bc79`) failed during database pressure before a completed model response. The 4B attempt (`84deff66-5068-4b7b-ada2-5b4b68299d43`) returned an unverified proposal, then timed out; its resolver skipped queue completion on symlink cycles. A visible-test replay exposed five recursive-symlink timeouts. The 2B attempt (`567518b6-b0c3-49b7-bdaa-7472f8b79dd1`) returned incomplete files and failed during repair when its response omitted token counts. All attempts are retained; no failed attempt was published. These runs used evolving development settings and cannot support before/after performance claims.

The authorized Azure retry completed the model-generated delivery gate. The
[earlier paid failure](../evidence/2026-12-06-m1c-azure-usd1.json) and
[completion-handling regression tests](../../python_tests/test_azure_completion.py)
remain preserved. The retry's separate $1/four-call authorization is consumed;
no further inference attempt is authorized. Benchmarks and RepoShift source
pushes remain held. This single delivery does not establish general model
reliability or performance.

The final runner separately verifies the upstream JSON report (103 passed, zero failed/skipped) and an independent evaluator completion receipt. Both positive controls passed; both successful-exit-without-completion negative controls were rejected. See `docs/evidence/fdir-reference-completion.json` and `docs/evidence/fdir-negative-controls.json`.

## Recovery scope and reproducibility

`python_tests/test_delivery.py` exercises real PostgreSQL and Docker with isolated database schemas. It cancels an active container within ten seconds, kills a coordinator after an accepted checkpoint and resumes its accepted prefix without duplicate task integration, and reclaims persisted publication after a simulated lost GitHub response. `python_tests/test_github.py` checks exact-tree publication and lost-response reconciliation against an HTTP protocol double. These are regression checks; no live GitHub response-loss fault or throughput benchmark is claimed.

Follow the real-repository section near the top of README to prepare the pinned runner and reproduce reference delivery. Credentials come from the configured environment, not repository files. RepoShift implementation changes are committed locally but have not been pushed or released. The reference PR contains only the two migrated fdir files.

The installed `qwen2.5-coder:7b` retry on December 3, 2026 also failed to deliver. After a bounded read-only database recovery fix, run `fd115784-3a1c-4d28-8e60-ec26dbc8fbb3` recovered transient reads without a coordinator restart, but both builds rejected its generated code. The unchanged 900-second deadline stopped the next repair. No branch or PR was created. This is a retained development failure, not a benchmark or a verified model migration; see [attempt evidence](../evidence/fdir-coder-bounded-read-retry.json). At that historical checkpoint M1c was incomplete. The subsequent authorized Azure delivery above completes the model-delivery gate; further inference and benchmark campaigns remain on hold.
