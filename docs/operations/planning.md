# Experimental read-only planning

RepoShift can inspect a local checkout and ask a bounded model loop to select a
registered modernization capability and propose source/dependency scope. It does
not execute general proposals or publish their PRs.

## Submit and authorize

```sh
python -m reposhift.cli assess /absolute/path/to/project --json
python -m reposhift.cli plan --repo /absolute/path/to/project \
  --goal "Modernize deprecated HTTP retry APIs; disclose dependency changes and unverified compatibility" \
  --dependency-policy allow-range-change
```

The dependency policy is a user constraint, not a migration profile:

- `unspecified` (default) and `preserve` conservatively block dependency metadata edits.
- `allow-range-change` permits those edits subject to the remaining host checks.
  It does not establish transitive dependency or application compatibility.

Submission queues a read-only run. A trusted operator must bind that exact run to
an authorized cumulative grant, experiment, and verified Azure budget before
starting the canonical worker. Follow the [accounting APIs](cumulative-inference.md).
The experiment identity must include `sourceSnapshot`, `objectiveSha256`,
`mode=read-only-planning`, and the same `dependencyPolicy` as the run. An omitted
policy means `unspecified`. An environment variable alone cannot authorize a run.
Never store model credentials in the target repository.

## Runtime responsibilities and boundaries

The runtime supplies bounded inventory, manifest discovery, and capability
metadata. The model chooses investigation tools, capability, affected scope, and
whether to propose, abstain, or request clarification. No repository-specific
profile or expected file list is required for the supported source planner.

The host independently validates source identity, evidence references, capability
support, complete supported edit scope, dependency authorities, and explicit
metadata-change permission. Ordinary argument, missing-file, and proposal errors
can receive corrective feedback within the remaining budget. Unsafe tools/paths,
source drift, ownership loss, and global limits remain fatal.

A source proposal requires complete supported semantic analysis. Partial analysis
reports unknown totals and observed lower bounds; reading source can explain a
limitation but cannot extend the registered compiler. Only the final call requires
a typed decision, leaving earlier calls available for corrective investigation.

Unsupported and clarification decisions contain no edit authority or free-form
factual claims. The model selects reason-specific grounds and evidence references:

- Semantic grounds cite a capability and its matching analysis receipt. Complete
  zero-match results apply only within that analyzer's declared scope; partial
  analysis cannot prove absence. A verified semantic prerequisite can cover sibling
  adapters only when their registered analysis contracts are identical.
- Dependency grounds also cite the frozen manifest authorities. The host checks the
  actual adapter effect or rejection, every distinct sibling, and user policy.
  Missing a direct dependency is not itself an unsupported case when the adapter
  can add it. Clarification does not re-request explicit permission or a known range.
- Capability-unavailable grounds cite registry evidence. A planning-only execution
  status does not make a source compiler unavailable for planning.

Grounding protocol version 3 separates abstention from clarification. An abstention model payload
has no questions field; the public result renders an empty questions list. Reference choices are typed by their actual receipt tool;
clarification questions are restricted by the existing user policy. The model
selects from those choices, and the host still verifies the selected facts.

The host reports checked facts and fixed explanations, not unchecked model prose.
The wire's source alternatives reflect known semantic and observed-metadata/policy prerequisites: once frozen
analysis rules out a compiler, reading more source cannot authorize its plan type.
The model still chooses tools, evidence, grounds and the final decision. A blocked
wire alternative is host policy enforcement, not evidence of an agent-discovered
solution. Source proposal narratives remain untrusted, and broader objective
suitability still requires independent review.

The current planner supports narrow direct-import urllib3 Retry migrations;
other capabilities may require reviewed profiles or remain investigation-only.
[Current grounding evidence](../evidence/2026-12-07-grounded-abstention.json) records
the live controls and preserved failures. [Earlier evidence](../evidence/2026-12-07-runtime-decisions.json)
retains the original citation and rationale defects. These constraints do
not establish universal natural-language entailment or arbitrary migration support.
The checked reason families are deliberately finite; other unsupported conditions
can still fail closed rather than produce a verified abstention.

## Inspect a completed proposal

```sh
python -m reposhift.cli status RUN_ID
python -m reposhift.cli prepare-plan RUN_ID
```

Preparation revalidates saved evidence and the unchanged source, then derives an
exact preview and pending environment/behavior obligations. It makes no model
call and executes no target code. A planning run reaching `COMPLETE` does not mean
that an application migration passed verification. General execution and
publication stay unauthorized until their independent gates are satisfied.

For the supported zero-argument Retry factory subset, a separate explicit
[offline execution command](planned-execution.md) can now consume the saved plan,
derive preparation and verification inputs, and run canonical checks. Planning
itself remains read-only; execution completion still requires external exact-tree
review before a reviewed verification result is recorded.
