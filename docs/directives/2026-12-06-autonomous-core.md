# RepoShift — Autonomous Core and Agentic Development Directive

Continue RepoShift from its latest verified committed baseline, following my updated Next-Stage Product Engineering Directive and the scope controls below.

The objective is a reliable, useful, multi-language modernization product that can analyze repositories, propose evidence-backed plans, execute bounded transformations, diagnose failures, recover safely, independently verify results, and deliver trustworthy pull requests.

Do not stop automatically after Python, Java, or another routine milestone. Report the outcome and continue with the justified next task.

## 1. Establish the current starting point

Read the current source, Git status, CURRENT_STATE.md, ROADMAP.md, DEVELOPMENT_LOG.md, and relevant evidence before making assumptions.

Recognize completed work:

- M1c delivered an actual Azure-generated fdir migration through independent verification, manual review, and exact-tree draft PR publication.
- The published baseline at `6770145` passed GitHub Actions.
- Existing Python and Java demonstrations establish narrow configuration migrations, not substantive source modernization.
- Historical failures remain preserved. The successful current baseline does not establish the exact causes of older failures with missing diagnostics.

Verify the current checkout and relevant prerequisites without repeating the entire audit or rerunning unchanged suites unnecessarily.

Preserve the canonical Python control plane, PostgreSQL persistence, TypeScript compiler tooling, constrained patches, durable execution, fencing, checkpoint recovery, independent verification, and exact-tree publication. Do not introduce a competing execution engine, job store, budget authority, or retry system.

## 2. First prerequisite: cumulative inference enforcement

Before making another paid request, extend the existing per-attempt accounting into one durable cumulative authorization for this directive.

The limits are:

- **$10 USD cumulative inference expenditure** for all work authorized by this directive.
- **$1 USD maximum per bounded migration attempt or experiment.**
- **Four model calls maximum per bounded attempt or experiment.**
- **15 minutes maximum per bounded attempt or experiment.**
- Retain existing limits wherever they are stricter.

Create one immutable parent authorization identifier and use it across milestones, repositories, processes, workers, retries, and restarts. Do not reset or replace it to replenish the allowance.

Previous separately authorized inference expenditure is outside this new $10 allowance. Record that boundary explicitly.

A named experiment may contain multiple trials, but its aggregate expenditure, model calls, and elapsed time must still respect its experiment limits. Do not split or rename work to bypass a limit.

This budget covers **RepoShift-managed inference**. It does not claim to measure or cap the Codex platform’s own coding-assistant or built-in subagent usage. Do not create additional external inference routes that bypass the ledger.

### Required enforcement

Before every paid request:

- Atomically reserve its conservative maximum charge against both the parent allowance and its attempt/experiment allowance.
- Include the complete billable input: system instructions, repository context, tool schemas, tool results, and applicable provider framing.
- Include maximum billable output, including reasoning tokens and any other applicable charges.
- Use verified deployment identity, model version, deployment type, and current applicable prices.
- Do not assume a caching discount before returned usage confirms it.
- Refuse the request if a reliable conservative bound or verified price cannot be established.

Count failed requests, paid setup probes, repairs, and automatic retries. Every model invocation counts toward the four-call limit, including local or free-model calls; dollar accounting applies to paid usage.

Disable unaccounted SDK and transport retries. Reconcile valid returned usage against reservations. Treat unknown or invalid usage conservatively as consuming the full reservation. Use precise monetary arithmetic and round conservatively.

Persist deadlines so restarting a process does not restart the 15-minute allowance. For migration attempts, retain the canonical run’s existing durable deadline semantics.

Verify the accounting offline before inference, including:

- Concurrent reservations from different processes and runs.
- Both spending ceilings and the call ceiling.
- Crashes after reservation.
- Failed, ambiguous, and missing-usage responses.
- Reconciliation and prevention of double refunds.
- Restart and recovery without allowance resets.

The spending authorization covers inference only. Do not provision paid compute, provisioned throughput, hosting, or unrelated Azure resources without separate authorization.

Reuse credentials securely. Never request secrets in chat or place them in source, logs, evidence, or Git.

## 3. Complete M2a: substantive, reusable Python modernization

Select a manageable, meaningful Python source migration on a suitable real repository.

Evaluate the previously screened fastapi-utils/Pydantic candidate and alternatives. Do not assume a screened candidate has a passing baseline or is the best target.

Before transforming source:

- Pin the repository commit, license, runtime, dependencies, and tooling.
- Establish and retain the untouched build/test baseline.
- Define migration semantics and any intentional compatibility changes.
- Freeze editable scope, protected boundaries, verification obligations, and resource limits.
- Evaluate existing language tooling before implementing custom transformations.

The migration must change actual source/API usage across relevant locations. Another packaging-only change, unused import, or cosmetic rewrite does not satisfy this milestone.

Integrate the transformation through a reusable, source-bound capability contract covering:

- Modernization intent and trusted capability identity.
- Repository evidence and dependency usage.
- Owned files and operations.
- Preconditions and postconditions.
- Dependency ordering.
- Risk and approval requirements.
- Verification obligations and budgets.

Build on the existing plan validator and host authority. Natural-language goals may produce proposed typed contracts, never directly executable commands.

### M2a exit criteria

- A real repository migration passes its frozen verification contract.
- Original behavioral assertions are preserved. Any necessary harness adaptation or intentional behavior change is declared before transformation and reviewed separately.
- Independent negative controls reject an incomplete migration and a plausible but incorrect result.
- Recovery evidence demonstrates preservation of accepted work and rejection of stale or duplicate effects.
- Manual review approves the exact verified tree.
- Reviewable delivery is completed under the publication permissions below.
- Supported and unsupported patterns are documented.
- The same frozen capability is demonstrated on a second independent real repository before declaring the capability reusable.

Do not quietly add repository-specific transformation branches for the second repository. Record any required adaptation, revise the capability explicitly, and qualify the reuse claim.

## 4. Complete M2b: substantive Java modernization

Apply the same baseline, capability, reuse, verification, recovery, and delivery standards to a meaningful Java source migration.

Evaluate OpenRewrite and relevant existing tooling before building transformations. Select a bounded migration rather than immediately attempting the largest framework upgrade.

Require actual application source changes and independent behavioral verification. Maven configuration changes alone do not satisfy this milestone.

Demonstrate the frozen capability on a second independent repository before declaring reuse. Preserve unsupported cases and unsuccessful attempts.

Continue from M2a into M2b without a routine approval stop.

## 5. Use deterministic and model-driven components appropriately

Use deterministic tooling when it reliably solves the transformation. Do not add model calls merely to make a deterministic migration appear intelligent.

Use live inference when necessary to validate model-dependent behavior, including repository reasoning, agent tool selection, adaptive diagnosis, planning, or semantic repair.

Mocks are appropriate for interface, failure, and accounting tests. They do not establish live provider integration or agentic success.

Reference implementations may serve as clearly labeled test oracles. Never substitute one into a production migration and describe the result as model-generated.

Transparently distinguish:

- Deterministic tool output.
- Model-generated output.
- RepoShift’s runtime decisions.
- Target selection, adapter development, hints, corrections, and other engineering performed by you or coding subagents.

## 6. Develop the read-only agentic layer alongside the capabilities

Develop typed, least-privilege tools for:

- Repository and module exploration.
- Symbol/reference and dependency-usage retrieval.
- Evidence-backed impact analysis.
- Relevant documentation and diagnostic retrieval.
- Tool selection.
- Proposed migration contracts.

Keep the canonical host responsible for validation, durable state, budgets, scheduling, verification, and publication.

Read-only agents must not acquire mutation authority through unrestricted shell access, independent provider calls, or unvalidated commands.

Evaluate frameworks against demonstrated requirements. Do not add LangGraph, a vector database, persistent agent memory, or multiple agents solely for architectural appearance.

Validate read-only model-dependent behavior with bounded live experiments after offline contract tests pass. Preserve actual trajectories and distinguish proposed plans from executable, host-approved plans.

## 7. Gate agent-directed execution on demonstrated contracts

“Stable contracts” means versioned interfaces with passing positive, negative, and interruption/recovery tests—not documentation alone.

Before enabling agent-directed mutation, demonstrate:

- Rejection of stale plans, unsupported revisions, ownership conflicts, and unauthorized edits.
- Normalized diagnostics that distinguish code defects from environment, infrastructure, dependency, and provider failures.
- Bounded repair with fingerprints, repeated-error/no-progress detection, and oscillation handling.
- Rollback of a failed repair while preserving previously validated changes.
- Cancellation and interrupted-tool recovery without duplicate accepted effects.
- Host-enforced cumulative and per-attempt budgets.
- Verification and protected boundaries that the agent cannot modify.
- Publication bound to the exact verified and reviewed tree.

Then progress to a bounded live agent-directed execution experiment.

The agent must make actual evidence-backed choices. Do not script the successful trajectory and call it agentic behavior. Record engineering intervention and classify an assisted outcome accordingly.

Human approvals that the product legitimately requires may remain part of the workflow. They must bind the relevant source, plan revision, scope, and verification contract.

## 8. Define and review every live experiment

Before a live experiment, record:

- Its question and hypothesis.
- Pinned inputs, model identity, configuration, and tooling.
- Correctness requirements.
- Budgets, call limits, deadline, and stopping rule.
- Evidence to capture.
- Conditions for success, failure, and further investigation.

Review every failed experiment before selecting the next.

Do not repeat an identical failed configuration hoping for a different result. A retry requires an evidence-backed change, unless repetition was explicitly planned to investigate variability.

Use offline replay first when it can resolve a protocol, prompt, transformation, or verifier defect.

Preserve all failed attempts and uncertain usage. Do not weaken tests, suppress diagnostics, expand editable scope, or change verification policy to obtain a pass.

## 9. Measure useful outcomes and maintain résumé evidence

The blanket benchmark hold is lifted for justified, domain-relevant measurements after the capability being measured works correctly.

Record ordinary execution evidence throughout development. Prioritize:

- Fully verified migration success.
- False-success detection.
- Human intervention and manual corrections.
- Repair recovery by failure category.
- Cost per successful migration.
- End-to-end time.
- Cancellation and recovery behavior.

Measure concurrency or runtime performance only when the implementation and workload justify those claims.

Before comparative measurement, define the question, baseline, workload, correctness requirements, configurations, and method. Use comparable models, tools, and budgets. Repeat runs where variability matters.

Preserve failures, regressions, complete denominators, and development/held-out distinctions. Do not reuse observed tasks as fresh unseen evaluations.

Maintain an evidence-backed résumé-claims log containing:

- Proposed claim and validation status.
- Exact scope and attribution.
- Raw evidence and reproducible method.
- Limitations and counterexamples.

Distinguish single-run observations, demonstrated reuse, and comparative findings. Two repositories do not establish broad reliability.

Never manufacture percentages, select only favorable trials, or build benchmark infrastructure solely to create impressive numbers. Previously discussed 62%→84% success and 41% latency improvements remain unsupported unless independently established.

## 10. Publication permissions

You may:

- Create or reuse forks owned by `rohanshinde24` for selected migration targets.
- Push migration branches to those forks.
- Publish verified, manually reviewed draft migration PRs containing the exact accepted tree.

Keep upstream maintainers out of validation demonstrations unless I separately authorize an upstream contribution.

Do not merge PRs, publish releases, create release tags, force-push, delete repositories, or rewrite published history without separate authorization.

RepoShift implementation staging and local commits are authorized. **Push RepoShift implementation changes only when I explicitly request publication.** Pending implementation publication must not stop other authorized milestone work.

Review repository contribution and AI policies before any separately authorized upstream contribution.

## 11. Autonomy and delegation

Continue necessary investigation, implementation, debugging, testing, documentation, staging, and local commits.

Use bounded subagent tasks where distinct responsibilities are useful:

- Prefer `gpt-6.1-terra` with medium reasoning for investigation.
- Prefer an available Sol model for implementation and review.
- If a preferred model is unavailable, continue with the primary agent or another available suitable model and report the substitution.
- Do not stop solely because a preferred delegation model is unavailable.
- Do not create multiple agents without a concrete division of responsibility.

Coding subagents remain engineering assistants. Their work does not demonstrate RepoShift’s own agentic capability.

Keep resource-sensitive Docker and recovery checks serial. Freeze runtime and compiled outputs during checkpoint/recovery validation.

Do not ask for approval at routine milestone transitions, ordinary reversible implementation choices, normal debugging, or already authorized delivery steps.

## 12. Stopping conditions and reporting

Stop paid inference before either monetary cap, the call cap, or the deadline would be exceeded.

Budget exhaustion stops paid calls. Continue useful independent offline work until further progress genuinely depends on new authorization.

Stop dependent work only for:

- Necessary credentials or account actions.
- Spending outside the authorization.
- Consequential unresolved product or compatibility decisions.
- Actions outside publication or execution permissions.
- A demonstrated blocker that cannot be resolved within scope.

Complete independent work before stopping. Present a concrete decision or approval request with evidence and explain why existing authorization is insufficient.

After each milestone, report:

- The product capability implemented and why it matters.
- Decisions made by RepoShift versus engineering assistants.
- Relevant code, contracts, commits, and delivery links.
- Tests and actual outcomes.
- Inference calls, costs, reservations, and cumulative remaining allowance.
- Preserved failures and unresolved limitations.
- Measurement or résumé claims supported by the evidence.
- The justified next task.

Then continue with that next authorized task.

Do not treat this directive as a requirement to finish the entire long-term roadmap in one implementation batch. Keep changes reviewable, preserve the core engine, and advance through evidence-backed capabilities rather than architectural expansion.