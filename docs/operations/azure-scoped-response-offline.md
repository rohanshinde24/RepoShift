# Azure completion and scoped-response fix

Completed offline on December 6, 2026. M1c remains open. Inference, benchmarks
and pushes remain on hold; no new migration attempt was launched.

## Captured response and handling

The response from run `a0206cde-82cf-468e-9f92-d0b3633b7cdb` is retained verbatim
in `python_tests/data/azure-m1c-2026-12-06-response.json`. Its SHA-256 is
`14dcf8d5b4f6704b05dc334b8436714dccd97670af56e226f0464f687fedb810`, identical to
the privately saved response body. It contains no authentication headers.

A dedicated envelope parser accepts `stop` or `tool_calls` only with one choice,
one `propose_patch` function call, and complete object-valued JSON arguments.
Refusal, filtering, truncation, competing text, legacy calls, multiple choices
or calls, wrong tools and malformed arguments remain rejected. Envelope errors
are classified as `completion_validation`; scope errors remain
`patch_validation`. Known usage is recorded before either stage. No retry,
reservation release, budget change or response-body transformation was added.

The captured declaration still fails the unchanged expression parser. Tests use
the exact original response for envelope replay and retain its edit content for
scope rejection. For the minimal source fixture, only the full-repository hash
is rebound; the captured expression hash, symbol, scope hash and edit text are
unchanged. A separate synthetic expression tests successful admission. It is
explicitly not a repaired real migration or evidence of M1c completion.

## Corrected prompt diagnosis

The earlier failure receipt said the outgoing prompt still requested complete
files. Exact replay shows that was incorrect: the existing adapter had already
replaced that sentence. The original receipt remains unchanged; this note
corrects its `offlineDiagnosis.promptConflict` claim.

One actual ambiguity remained: a migration constraint offered a new promises
import even though surrounding imports are read-only in scoped mode. The request
copy now removes that alternative. Shared system/user instructions for both
Azure and Ollama explicitly require only the initializer expression, excluding
its const binding, binding type annotation, binding equals sign and enclosing
statement semicolon. Every other migration constraint is retained verbatim.
Full-file mode retains its original output instructions. Profile files, AST
scope validation, protected bytes, visitor checks and acceptance criteria are
unchanged.

## Verification and preservation

All 108 focused tests passed: 36 completion regressions plus provider, monetary,
scoped-adapter and independent visitor controls. A mocked Azure response with
`finish_reason: stop` reaches actual fdir verification and the exact-tree manual
review hold. That control uses an explicitly labeled test oracle, not inference.
Git network protocols were disabled; the pinned source was read from the saved
local checkout. Ruff, formatting and whitespace checks passed.

All eleven historical run rows, the attempt ledger, original failure receipt and
profile hash were compared unchanged before and after testing. The original
spending record remains one call at 1,598 micro-USD, with no unknown usage. There
were zero new paid calls, migration attempts, benchmarks or pushes.

See the [validation receipt](../evidence/2026-12-06-azure-completion-offline.json).
The initial-proposal failure policy still terminates on invalid scope content;
this change does not add a format-repair loop or authorize another paid run.

Subsequent delivery: the independently authorized Azure retry passed this gate
and delivered [draft PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2).
See [the delivery receipt](../evidence/2026-12-06-m1c-azure-retry-delivery.json).
The historical findings above remain preserved; no additional inference is authorized.
