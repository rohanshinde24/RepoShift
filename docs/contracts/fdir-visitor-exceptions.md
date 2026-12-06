# fdir visitor-exception verification

The existing fdir contract requires filesystem rejections to use
`then(success, onFsError)` and forbids handling a visitor exception as a filesystem
failure or invoking the visitor twice. This change implements missing checks for
that requirement. The migration goal, manifest, pinned source, original 103 tests,
runner image, resource/deadline limits and reference implementation are unchanged.

## Source diagnostics

`src/repository-verification.ts` rejects a rejection handler attached downstream
from a promise callback that may invoke the visitor. This covers `.catch(...)`
and a later `.then(success, onError)`, including intervening chains, parentheses,
type assertions, literal computed access, local promise aliases and named/local
visitor handlers. `then(visitor, onFsError)` on the original filesystem promise
remains valid: its second handler does not receive exceptions from its sibling
success handler.

This is a conservative diagnostic for the reviewed fdir helpers. It follows local
bindings; it is not a complete interprocedural JavaScript promise analysis.
Unknown data flow and other generated-code semantics still require behavioral
verification and review. An unrelated catch or text mentioning `.catch` is not
rejected merely because it occurs in the same function.

## Independent compiled-code checks

The trusted hidden checker now forks a separate process for throwing-visitor
controls. It loads the generated compiled helper modules using the same pinned
Node 18 toolchain as final verification. Filesystem promises have controlled
outcomes in that process, so it can distinguish filesystem failure from a visitor
exception without changing source or relying on the static checker.

Six cases exercise directory success, directory filesystem failure and symlink
success, each with error suppression both disabled and enabled. Each requires one
enqueue, exactly one visitor invocation, no filesystem dequeue after the visitor
throws, and propagation of the visitor rejection. The real-filesystem checks for
native promise calls, callback/promise APIs, symlinks, broken links, absent paths
and original filesystem-error identity remain in place.

A child must finish all six cases and send the exact case count and a fresh nonce
before exiting successfully. An early successful process exit is a verification
failure. The parent sends the existing final verification receipt only after
these controls and the existing checks finish.

The hidden checker is mounted trusted code, so the existing runner image remains
usable. Its file changed and therefore the profile hash changes. New runs pin the
new profile; historical checkpoints and receipts are not rewritten or resumed
under it.

## Regression evidence

The exact two saved candidate modules from run `ff17c12e` are retained in
`python_tests/fixtures/fdir-scoped-rejected.json`, labeled as rejected model output.
Their hashes match the original scope receipts. They are negative controls only;
runtime generation has no reference or saved-candidate fallback.

The historical checker accepts those modules; the fixed checker rejects both.
The runner tests bypass source diagnostics and separately reject each saved
defective helper, an early-exit variant and a variant that consumes visitor errors
only when suppression is enabled. The reference passes all six visitor cases and
the existing independent checks. Unique local control receipts retain actual
outputs before assertions, including failures.

The original automated `COMPLETE` record and manual rejection remain intact.
Correcting verification does not retroactively make that candidate acceptable.
No live inference, benchmark campaign or source push is part of this change.
M1c remains open until a fresh candidate satisfies the complete delivery contract.

Subsequent delivery: the independently authorized Azure retry passed this gate
and delivered [draft PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2).
See [the delivery receipt](../evidence/2026-12-06-m1c-azure-retry-delivery.json).
The historical findings above remain preserved; no additional inference is authorized.
