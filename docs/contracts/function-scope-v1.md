# Function-scoped model edits, version 1

The canonical Ollama and budgeted Azure providers can accept replacements for
two trusted fdir function expressions. The host selects the expressions and preserves every surrounding
byte. The model still owns the migration logic inside those expressions; syntax
and scope validation do not establish behavioral correctness.

The mode is opt-in: `REPOSHIFT_MODEL_EDIT_MODE=function-scope-v1` when creating a
new local-model run. The default remains `full-file-v1`. This document does not
authorize a live experiment. Only the `fdir-fs-promises` recipe supports scoped edits. Azure requires a
frozen policy and a durable spend authorization; the previous single-attempt
authorization is consumed. Other combinations fail before a model request.

| Module | Trusted const initializer |
| --- | --- |
| `src/api/functions/resolve-symlink.ts` | `resolveSymlinksAsync` |
| `src/api/functions/walk-directory.ts` | `walkAsync` |

The checkpoint freezes the mode and trusted target-policy hash. A resumed task
uses that saved selection despite environment changes. A changed policy or
implementation identity refuses recovery. Existing checkpoints without a mode
retain full-file behavior.

Freeze the entire compiled tree during recovery validation, including compiled
tests. Rebuilding after a checkpoint can change the execution identity even when
only a test title changed; the implementation guard must continue to refuse that
resume. The first local regression attempt demonstrated this refusal and is
retained alongside the successful frozen-files rerun.

## Model response and host application

The request retains the selected complete modules and shared types/queue context
as read-only data. It adds the host-selected symbol, original expression, module
hash, expression hash and scope digest. The request copy of the migration
constraints specifies expression-only output and omits the option to add a
promises import, because existing imports are
read-only. All other migration constraints, the profile and acceptance checks
remain unchanged. A shared response contract in the system and user messages
requires the initializer expression, without its const binding, binding type
annotation, equals sign or enclosing statement semicolon. Full-file mode keeps
its original output instructions.

The response has exactly `base_hash`, `scope_hash` and `edits`. Each edit has
exactly `path`, `symbol`, `expected_hash` and `content`. Content is one complete
function expression, bounded to 64,000 characters; it cannot select offsets,
imports, other declarations or verification policy. Omitted edits remain subject
to the existing no-change and repair policies.

TypeScript resolves a unique, unshadowed, top-level const initializer. It rejects
missing/ambiguous targets, stale identities, duplicate or unowned paths, extra
syntax, malformed source and changed function kind, body kind, parameters, type
parameters or return annotation. Async functions, generators and await/yield are
rejected for this callback-preserving recipe, including nested helpers.

The host trims outer response whitespace, replaces the selected expression, and
reparses the assembled module. Prefix and suffix come directly from the original
source. JavaScript's UTF-16 AST offsets stay inside the TypeScript helper; Python
receives complete file contents. Tests cover non-BMP Unicode, CRLF, NUL and lone
surrogates. Scope preservation is a byte guarantee for valid UTF-8 source, not a
sandbox for executing arbitrary generated code.

The resulting patch uses the existing exact `{base_hash, edits}` full-file format.
Existing source snapshots, task ownership, replay, compiler checks, protected
files and exact-tree publication continue to apply. There is no reference-body
fallback or host-authored semantic repair in the adapter.

## Provenance and persistence

`ScopedProposal` carries the ordinary patch and a separate receipt: selected
scope, raw parsed response, response digest, trimmed applied-expression digest,
protected-byte digest, resulting-file digest and materialized-patch digest.
Runtime proposals identify the origin as `model` and the application as
`deterministic-typescript-expression-replacement-v1`. The receipt states that the
host did not perform the semantic transformation.

The worker unwraps the proposal before integration. PostgreSQL writes the patch
result and receipt in the same transaction after checking coordinator and task
leases/fences. An expired worker leaves neither result nor receipt; receipt-insert
failure rolls back the task result. Receipt names include run and task fences.
The artifact records an accepted proposal, **not** a verified migration. Verified
publication evidence adds the edit mode and receipt hashes without copying source
contents into the PR evidence. Existing publication verification remains required.

Completed responses record their usage before validation, including responses
rejected for scope or syntax. Public task errors retain bounded classifications;
they do not expose rejected source text.

## Offline controls and remaining gate

`tests/scoped-edits.test.ts` exercises source boundaries and malformed responses.
`python_tests/test_scoped_edits.py` exercises mocked local requests, accounting,
checkpoint selection, worker unwrapping, fencing and atomic receipt persistence.
These tests do not contact an inference service.

`python -m scripts.verify_scoped_fdir CHECKOUT --image IMAGE --output RECEIPT`
reads the pinned source from an existing Git checkout without modifying it. It
extracts reference expressions as an explicitly labeled test oracle, applies them
through the adapter and canonical patch validator, then runs the unchanged build,
103 original tests and independent checks. Its negative control requires the
original source to fail the migration assertion. It makes no model request or PR.

The December 5 control passed. It demonstrates that the permitted expressions
can express the reviewed migration while preserving surrounding source. It does
not establish that a model will generate correct replacements. M1c remains open;
the eight historical failures remain intact. Live inference, paid inference,
benchmarks and source pushes were not performed for this implementation slice.

## Azure completion compatibility

The retained Azure response used `finish_reason: stop` with one completed
`propose_patch` function call. Both `stop` and `tool_calls` can reach patch
validation, provided there is exactly one choice and one named function call,
its arguments decode to an object, and there is no refusal, filtered content,
truncation, competing text or legacy function call. Malformed envelopes remain
rejected as `completion_validation`; invalid edits remain `patch_validation`.
Known usage is recorded before either rejection, with no automatic retry.

The saved response passes envelope parsing but its full const declaration still
fails expression validation. The adapter does not strip that declaration or
substitute another body. These are offline compatibility controls, not a passed
model migration. See [completion-handling regression tests](../../python_tests/test_azure_completion.py).

Subsequent delivery: the independently authorized Azure retry passed this gate
and delivered [draft PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2).
See [the delivery receipt](../evidence/2026-12-06-m1c-azure-retry-delivery.json).
The historical findings above remain preserved; no additional inference is authorized.
