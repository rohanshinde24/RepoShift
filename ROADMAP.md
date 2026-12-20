# Roadmap and acceptance gates

Updated December 19, 2026. RepoShift is progressing from verified migration
profiles toward repository-aware planning and, later, bounded agent-directed
execution. Assessment, planning, verified execution, and publication are separate
capabilities. A finished planning session is not a verified migration.

| Milestone | Exit criteria | Current status |
| --- | --- | --- |
| R0 / M0: reproducible baseline | Reproduce supported workflows, retain failure evidence, document prerequisites and canonical ownership | Published baseline [CI passed](docs/evidence/2026-12-06-baseline-ci.json); historical incident attribution remains qualified |
| M1a: safe assessment | Bounded metadata discovery across Python, Java, JS and TS without executing target code; adversarial path/manifest checks | Implemented; discovery is not migration support |
| M1b: execution isolation | Engines cannot claim each other's jobs; durable ownership and full-tree publication binding | Implemented; legacy publication disabled. [Upgrade contract](docs/migrations/engine-isolation.md) |
| M1c: real TypeScript delivery | Model-generated fdir migration passes all 103 unchanged tests, independent/protected checks, review and exact-tree draft delivery | Complete through [verified model PR](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2); failures preserved. Local-model delivery remains unproven |
| M1d: Python/Java profile delivery | Real pinned repositories, passing original baselines, meaningful artifact checks, recovery and exact-tree delivery | Complete for narrow [Python packaging](docs/migrations/python-packaging.md) and [Java Maven API targeting](docs/migrations/java-release.md) profiles |
| M2a: reusable Python source migration | One frozen capability, independent behavior/negative controls, protected tests, recovery, and verified delivery on two independent repositories | Complete for [urllib3 Retry modernization](docs/migrations/python-retry-api.md). [Delivery evidence](docs/evidence/2026-12-06-m2a-delivery.json) |
| M2b: substantive Java source migration | Evaluate OpenRewrite first; reusable source transformation, behavioral verification and reviewed delivery | Open. Untouched offline baseline is blocked by missing Maven Surefire 3.2.5; no original tests or OpenRewrite transformation ran. Network-enabled Maven remains outside the accepted execution boundary |
| M2c-A: repository-aware read-only planning | Unfamiliar immutable repository and goal, no migration profile/path hints; runtime exploration, grounded capability/scope decisions, host-valid plan or justified negative decision, live recovery and budget evidence | Scoped read-only exit demonstrated for registered Retry adapters: a live v2 plan, policy clarification, checked incomplete-analysis abstention, and scoped no-match on an unfamiliar checkout. Five failed development experiments are preserved alongside passing controls. Broader objective suitability still needs independent review; arbitrary migration support is not claimed. [Grounding evidence](docs/evidence/2026-12-07-grounded-abstention.json) |
| M2c-B: planning-to-execution bridge | Bind runtime contracts to trusted preparation, original dependency closure, protected full tree, application behavior verification and canonical execution | Scoped canonical execution demonstrated from a saved live Retry plan: runtime-derived requirements/tests/factories, frozen wheel closure, passing original/candidate checks, independent policy/negative controls and external exact-tree review. No repository profile supplied. Opt-in bounded typed Retry repair, revalidated coordinator replay and separately reviewed draft publication are implemented with protocol tests; [Live reviewed draft delivery](https://github.com/rohanshinde24/reposhift-ci-release-demo/pull/1) is verified on a reused known-repository plan. Four separate local repair development requests failed full verification; successful live self-repair remains unproven. [Execution guide](docs/operations/planned-execution.md), [validation evidence](docs/evidence/2026-12-08-planned-execution.json) |
| M3: diagnosis and repair | Typed diagnostics, bounded evidence-based repair, rollback, no-progress/oscillation detection and interruption tests | Narrow TypeScript loop exists. Python Retry repair now uses combined semantic diagnostics and source-bound registered actions; [real two-round, budget and SIGKILL recovery controls](docs/evidence/2026-12-19-typed-repair/README.md) passed with zero model calls. Model selection and broader repair remain unproven |
| M4: execution hardening | Global admission/backpressure, retention, credential separation, cancellable operations and a verified recovery matrix | Leases, fences and cancellation exist; broader operational requirements remain open |
| M5: evaluation | Correct capabilities first; predeclared workloads, complete attempt denominators, repeated trials where needed and reproducible cost/latency evidence | No new benchmark campaign; single-run observations do not establish general success rates or speedups |
| M6: developer pilots | Fresh-install assessment → reviewed plan → verified execution/repair → authorized PR, with actual developer feedback | Profile-based fork deliveries exist; fresh-install pilot/adoption exits remain open |
| M7: demand-led language growth | Demonstrated source migration with build, tests, independent checks and reproducible delivery | .NET and additional migration families deferred |

## Development principles

- Transfer repository investigation and migration decisions into RepoShift's own
  runtime. Engineering-assistant tool use is not a product autonomy claim.
- Prefer established language tooling and reusable capabilities over per-repository
  transformations. Record supported and unsupported cases explicitly.
- Keep host authority over permissions, budgets, patch acceptance, verification,
  rollback and publication. Stabilize those contracts before general agent-directed edits.
- Preserve failed attempts. Neither structural plan acceptance nor model confidence
  establishes compatibility, behavioral correctness or publication success.
- Require explicit inference authorization and durable cumulative accounting;
  see [spending enforcement](docs/operations/cumulative-inference.md).
