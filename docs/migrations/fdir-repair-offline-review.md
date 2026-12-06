# Offline review of the unchanged scoped repairs

Reviewed December 5, 2026, for run `1a3f3459-0579-4b1b-bf18-6046f5285b60`.
No inference, database startup, benchmark or push was needed. Exact captured
client JSON arguments and response bodies were checked against the existing
receipt hashes. The attempt, ledger, verifier, acceptance profile and runtime
code are unchanged. See the [machine-readable review](../evidence/2026-12-05-repair-offline-review.json).

## Finding

The direct cause is a model response that copies the current rejected code.
Both raw repair responses are byte-identical to each other. Each of their two
`content` strings also equals the corresponding current expression byte-for-byte,
before trimming, materialization or integration. This includes the offending
`.then(success).catch(onError)` chains and the walker's redundant
`suppressErrors ? null : null` success value.

The repair loop delivered the right inputs and rejected the result correctly.
Its request and retry design remain weak. The evidence establishes failure to
follow the repair instruction under this strategy; it does not isolate an
intrinsic model capability limit from prompt design, copying/anchoring, or local
structured-generation behavior. No model reasoning trace is available.

## What the saved records prove

- Both requests contain the two visitor-exception diagnostics, original sources,
  current modules, shared types and queue code, and the correct current scope and
  source hashes. The system message explicitly requests changed code and
  `then(successHandler, errorHandler)`.
- Two separate requests and timestamped HTTP responses exist. Both responses end
  with `done_reason=stop`, each at 683 output tokens against a 4,096 output ceiling.
  Reported input counts are 4,689 and 4,709. There is no observed output truncation
  or evidence of an exhausted 8,192-token context. These counters are not an
  independent attestation of the server's internal prompt processing.
- Replaying each captured response through the current scope adapter and ordinary
  patch validator reproduces its stored worker result exactly. The change check
  returns false. No changed model code was discarded or replaced by the host.
- The response schema fixes identity hashes and owned targets; `content` is an
  ordinary bounded string, not an enum containing the old expression. As a
  separate oracle-only positive control, reviewed reference expressions pass the
  same scope/shape checks, canonical patch validator and migration assertion.
  This proves an interface path for a valid changed answer, not model success.
- Completed usage was recorded. Observer DB connection timeouts occurred, but the
  exact complete responses contain the no-ops and the terminal error is the
  no-change guard. The records do not support attributing this outcome to lost
  edits, a transport failure or an expired run deadline. They also do not resolve
  the separate database reliability concern.

## Repair-loop weaknesses

The retry changes only `diagnostics`: it appends a 118-character warning (20 more
reported input tokens). The system message, source, schema, model options, scope
and two-function ownership are identical. The model receives almost the same
migration-shaped task at temperature zero after its first no-op. This is a bounded
safety retry, but offers little new assistance. Temperature zero alone does not
prove why the output repeated.

The failure is embedded in a single diagnostic string after successful build/test
output, a deprecation warning and ANSI formatting. The second file's diagnostic
is joined directly to `Repository migration assertion failed` without a newline.
The actual failure remains present and intelligible; this formatting defect is
not evidence that the model never received it.

Both rejected expressions appear twice: in the complete current modules and in
the scope descriptors. Original callback modules are also supplied. This gives
useful context, but mixes several source representations with no dedicated repair
operation or structured failed obligation. Copying/anchoring is a plausible
explanation, not a demonstrated internal cause.

The semantic diagnostics name files and the required pattern, but provide no
specific offending call site or explicit instruction to move the existing error
handler into the second argument of the filesystem promise's `then`. Repair also
combines two independent functions, including nested symlink handling, instead
of focusing first on the simpler directory helper.

## Concrete next step: build a focused repair request offline

Implement an opt-in, versioned `repair-request-v2` builder with fixture/mocked
tests before authorizing any inference. Keep the existing scoped response format,
verifier, ownership, hashes, usage limits and deadline. This is a request/feedback
change, not a new execution engine or deterministic reference fallback.

Start with the diagnosed `walkAsync` scope alone. Make the top-level operation
explicitly a repair of `VISITOR_EXCEPTION_CAUGHT`, with its file/symbol, failed
obligation, offending promise chain and required behavior. Present passing checks
as separate statuses. Use the existing handler bodies and the generic distinction
between `.then(success).catch(onFsError)` and `.then(success, onFsError)`; do not
insert reference implementation contents into production requests.

Present the authoritative current expression once, retaining relevant module,
type and queue context without duplicating the rejected expression. Keep original
sources and raw logs in provenance and supply them to the model only when needed
for the specific repair. After a no-op, include the previous response hash and the
still-failed obligation instead of appending only a generic warning. Keep the
existing bounded rejection/termination safeguards.

Exit criteria for this offline work:

1. A replay of the saved task produces one host-owned repair target with its
   concrete failed obligation; unrelated successful logs do not obscure it.
2. Saved no-op replies remain no-ops and fail progress checks; a mocked valid
   changed expression materializes under the same protections. Any reference
   expression is labeled test oracle and excluded from runtime requests.
3. Missing, stale, cross-scope or malformed repair feedback fails before model
   reservation. Mock provider tests demonstrate changed retry feedback while
   preserving usage accounting, fences and acceptance checks.
4. No live inference or model-quality claim is part of this implementation.

This addresses a demonstrated engineering weakness before spending another run
on the same model. Whether the local model can solve the focused task remains
unproven. A later live test would require lifting the current inference hold;
changing models or buying inference is not the immediate recommendation.
