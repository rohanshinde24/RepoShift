# Migration plan contract v1

Status: December 3, 2026. Internal canonical-engine contract. No new orchestration
engine, model tool executor, plan-approval endpoint or automatic replanner is added.
This contract covers initial migration tasks. The existing sequential repair loop
remains separate: it records accepted repair patches under current snapshot and
manifest constraints without rewriting this initial plan. Repair operations are
not individually represented by the new plan receipt.

## Inputs and output

`reposhift.planning.validate_plan(proposals, source, manifest, graph)` is a pure
validation function. It makes no network, model, database or subprocess calls.

- `proposals`: task dictionaries from the existing TypeScript or configuration
  planner. They contain task identities, owned files and dependency identities.
  Configuration tasks can also carry reviewed transformer and input-evidence fields.
- `source`: the original repository's file snapshot, before accepted patches are
  replayed. The snapshot contract is the existing `core.tree`/`core.snapshot` format.
- `manifest`: the trusted migration contract, including editable paths, explicitly
  allowed creations and seed inputs. It never comes from an unvalidated model plan.
- `graph`: file-dependency facts from the trusted adapter. The current TypeScript
  compiler supplies import/reference facts. Python and Java configuration profiles
  have no semantic graph and do not claim one.

The result is a frozen `MigrationPlan` with frozen task, input and dependency
records. `as_dict()` returns a separate JSON-compatible receipt with
`schemaVersion: 1`, `revision: 1`, source/manifest hashes, input identities, tasks
and dependency witnesses. Each owned path has a `create` or `replace` operation;
replacement operations carry the original readable-file hash and creations require
absence from the original source plus explicit manifest permission. Source identity
also binds unchanged, read-only inputs outside individual task ownership.

`identity()` is SHA-256 over the canonical JSON receipt. Task/list ordering is
normalized; dependency order is specified by edges rather than incidental list
order. Returned JSON dictionaries can be changed by a caller without mutating the
frozen plan. Descriptive legacy fields do not grant execution permissions.

## Validation and ownership

Validation rejects:

- Empty plans, more than ten tasks, or more than twenty owned files per task.
- Duplicate, unsafe or reserved task identities, including the coordinator checkout
  and repair-task namespace.
- Invalid paths, overlapping ownership, edits outside the manifest scope, opaque
  editable inputs and unapproved/new-file precondition violations.
- Unsupported operation fields or a transformer selector that disagrees with the
  trusted manifest. Delete, rename and arbitrary directory creation are unsupported.
- Missing, self-referential or cyclic dependencies; omitted cross-task source edges;
  and declared dependencies without an actual source-edge witness.
- Claimed input evidence whose path/hash disagrees with the original source.

This is file-level ownership and adapter-backed ordering, not a proof of complete
program semantics. It does not replace constrained patch application, lease/fence
checks, trusted transformer preconditions, original tests or independent verification.

## Persistence and recovery

The Python coordinator validates the adapter proposal and persists the receipt as
`plan-v1`, with `checkpoint.planHash` and `checkpoint.planSchemaVersion`, before
constructing workers or enqueueing new transformation work. It executes normalized
tasks from the validated contract. The older `plan` artifact remains a task list for
existing consumers; its descriptive metadata is not execution authority. Unknown
or non-integer checkpoint schema versions are rejected rather than coerced into
version 1.

During recovery, the coordinator first restores previously accepted patches under
the existing patch constraints. It derives the plan against the original source
again and compares the contract identity before new workers start. A changed plan,
or accepted patches without a pinned plan, fails closed. A rejected replacement
does not overwrite the previous versioned receipt. The separate implementation and
profile guards still apply, so old executables/checkpoints are not silently adopted.

Pure validation raises `ValueError` without side effects. The workflow records that
failure through its normal fenced error path. The contract has no publication or
authorization authority: the canonical engine continues to own workers, provider
calls, verification and exact-tree PR delivery.

## Limits and next interfaces

Only revision 1 is supported. Changing an execution plan requires a new run;
automatic revisions, dynamic task insertion, general rollback and model-proposed
plans are not implemented. Assessment suggestions still cannot become arbitrary
host commands. Global admission/disk quotas, a common compiler/test diagnostic
schema and substantive Java/Python source-transform contracts remain separate work.

This version gives future callers a concrete validation boundary. It does not
authorize starting the deferred agentic or enterprise identity implementations.
