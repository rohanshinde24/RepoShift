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

Unsupported and clarification decisions contain no capability or edit authority.
Their references are validated, but free-form explanations remain untrusted.
Host acceptance does not prove arbitrary natural-language goal satisfaction.
The current planner supports narrow direct-import urllib3 Retry migrations;
other capabilities may require reviewed profiles or remain investigation-only.
Live results and known rationale defects are recorded in the
[planning evidence](../evidence/2026-12-07-runtime-decisions.json).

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
