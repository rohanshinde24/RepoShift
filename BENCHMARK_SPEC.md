# Evaluation specification

Status: design updated December 2, 2026. **No new benchmark expansion or model trials are authorized by this document.** The current gate is a real verified migration and reviewable delivery. Existing regression checks may run to preserve correctness. The fdir reference PR proves orchestration/delivery, not model synthesis, general success rate, adoption, or speedup.

## Existing evidence

v1–v4 are small synthetic/controlled catalogs; v5 contains adapted upstream excerpts, not full upstream projects. Preserve their freezes, raw results, unsuccessful runs and documented contamination/correlation limits. v3 held-out was evaluated; do not tune against those cases under the same version. The seeded 1,000-case state-store simulation is scoped to simulated accepted results/patch applications; it is not production availability or end-to-end model/GitHub reliability. No new run of that simulation was needed for this audit.

Three fdir local-model development attempts failed. Their settings evolved during debugging. Keep the entire [attempt ledger](docs/evidence/fdir-model-attempts.json); do not compute a before/after performance improvement from those attempts. The actual unchanged fdir suite has 103 tests; test count is validation scope, not an independent sample of migrations.

## Prerequisite and unit of evaluation

Expand only after real-repository delivery is reproducible and the relevant language execution/verification adapters exist. Start with a small public development set selected for real migration needs. Reserve independent repositories for held-out evaluation; disjoint files or variants from the same repository are not independent repository-level splits. Approximately 200 tasks / 150 held-out / 30–50 repositories is aspirational; reduce scope if quality, licensing, isolation, or maintenance cannot be supported.

Each versioned task must record:

- Repository URL, exact commit/tree, license and permitted redistribution, contribution/AI-use constraints where applicable.
- Language, migration family, module scope/complexity, structured objective and protected paths.
- Exact runtime image/configuration, dependency locks/artifacts and preparation policy; original build/test results and known failures.
- Public acceptance tests, independently maintained validation identity, differential/contract cases where useful, and security checks configured for this task.
- Time, worker, token, request, cost and disk limits; permitted tools/network; authorized delivery destination or local-only export.
- Success/failure criteria, original failure handling, timeout/retry policy, and immutable implementation/prompt/model/deployment identities before execution.

Patch generation must not receive hidden sources or outcomes. Same-container verification is not sufficient protection against deliberately adversarial code; resolve [the verifier boundary](SECURITY.md) before treating it as a secure hidden evaluator for arbitrary repositories.

## Comparisons — planned, not measured

Compare an applicable deterministic tool, single-pass model, iterative agent with matched tool access, and RepoShift. Ablate dependency planning, targeted context and compiler-guided repair separately. Fix source, model/version, validation, trials, maximum resources and tool capabilities; retain the limitations when a baseline lacks a relevant capability. Count deterministic unsupported cases explicitly instead of manufacturing a weak baseline. Alternate/randomize paired execution order, record seeds, isolate timed workloads, and repeat stochastic trials when variation affects conclusions.

Freeze held-out tasks before evaluation, with hidden artifacts unavailable to generation. Development debugging and adaptation change the implementation version. Report infrastructure failures separately while retaining all attempts in the declared primary denominator. Never silently remove unsuccessful trials or compare only successful latency.

## Metric definitions

| Metric | Required denominator / scope |
| --- | --- |
| Verified migration success | All scheduled attempts; terminal COMPLETE and every required check passed; delivery required when the task requests it |
| Delivery success | Requested deliveries with remote base/head/tree read back and matched, reported separately for reference/deterministic/model patches |
| Median/p95 latency | All attempts including failure/timeout; queue and execution time separately; fixed documented timing boundaries |
| Repair recovery | Initially validation-failing eligible attempts that later independently pass / all eligible attempts; separate code from infrastructure failures |
| Tokens/context | Provider-recorded input/output/cache usage and retrieval context for matched requests; unknown usage is unknown, not zero; tokenizer/version required for estimates |
| Cost per success | Total paid cost of all scheduled attempts / verified successes; dated deployment pricing, currency, cache/reasoning billing and unknown charges included; undefined with no successes |
| Unintended changes | Attempts with prohibited changes / all attempts; also report rejected proposals and scope, not only integrated violations |
| Retrieval quality | Predefined relevant evidence sets on development tasks; recall and unnecessary context with labeling limitations |
| Reliability | Named failure schedules, seeds, test count, accepted-state and external-effect invariants, observed duplicates and cleanup outcomes; distinguish protocol doubles from live effects |
| Throughput/resources | Document hardware, concurrency, workload mix, peak RSS/disk/CPU and queue policy; no inference from per-run worker count |

Publish per-language/family results, repository counts, raw attempts and analysis scripts. Small samples and shared scaffolds limit generalization; provide uncertainty where justified. Latency and token targets in the product request remain hypotheses.

## Permitted measurement before expansion

Record ordinary validation/assessment telemetry and deterministic failure-recovery outcomes. Profile a demonstrated bottleneck before changing it; retain identical workload/input/output and hardware conditions for any before/after claim. A résumé bullet may state a specific implemented/verified capability with test scope. It must not turn development repairs, a reference PR, or a tiny excerpt pilot into a broad productivity or reliability figure. No current evidence supports the aspirational success, speed, token-reduction, or user-impact claims.

The deterministic ItsDangerous delivery is one historical-release packaging case,
reported separately from fdir reference and model attempts. Its 297 upstream tests
are assertions within one repository, not 297 migration samples. No elapsed-time,
productivity, adoption, success-rate or résumé improvement claim follows from this
validation. No additional benchmark was run for M1b/M1d.

The Java Maven delivery case uses before/after API-boundary controls: the pinned
original JDK 17 build accepts String.isBlank(), the migrated build rejects it,
and both JDKs accept String.join(). These are named functional controls, not a
benchmark, performance improvement or population success-rate estimate. Each
original suite contains 623 cases (621 passing, two pre-existing skips); count
one repository migration regardless of repeated environments, validations or recovery.
