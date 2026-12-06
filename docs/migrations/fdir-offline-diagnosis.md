# fdir M1c offline diagnosis and next experiment

## Latest authorized retry with the fixed verifier

Run `1a3f3459` used the frozen scoped adapter and fixed verifier at `aab14e9`.
Its initial outputs exactly match the saved rejected candidate. The build and
original 103 tests passed, but the fixed migration assertion rejected the visitor
handlers and supplied both diagnostic messages to the first repair. That repair
and its permitted no-change retry returned exact unchanged contents for both
owned files. The run terminated `FAILED` with
`Repair produced no effective change after retry` before final independent
verification or delivery.

The single attempt made four calls, recorded 16,314 tokens with no unknown usage,
and took about 371 seconds including baseline and checks. It did not exhaust the
900-second deadline. Eight observer DB connections timed out; no causal resource
explanation follows from the samples, and the terminal failure is the observed
no-change repair. The corrected process filter sampled llama-server during all
four requests. Exact client JSON arguments and response bodies remain private;
the [portable receipt](../evidence/2026-12-05-m1c-fixed-verifier-retry.json) records
digests, identities, diagnostics and operational observations.

All nine earlier attempt rows and their outcomes remain unchanged. The tenth is
appended to the ledger. No execution/profile/acceptance file changed, no reference
body replaced model output, and no second attempt, paid inference, benchmark or
source push followed. The verifier now prevents the known false pass; the local
model did not perform the required repair. Review those unchanged outputs before
selecting another hypothesis rather than repeating the same request sequence.

## Earlier verification fix and investigation

The subsequently authorized [verification fix](../contracts/fdir-visitor-exceptions.md)
now rejects the preserved retry using source diagnostics and independent compiled
visitor controls. The manifest and original 103 tests are unchanged. The original
attempt and its manual rejection remain intact; no further model retry is part
of that fix. The proposal and findings below retain their historical context.

## Subsequent bounded retry: rejected at manual review

The authorized scoped retry ran once at `018aa57`, using the same installed coder
digest, original limits and unchanged fdir profile. Run `ff17c12e` reached automated
`COMPLETE` in 141.821 seconds: two calls, 5,550 recorded tokens, no repairs, build
and 103 original tests passed, existing independent checks passed. This is one
development observation, not a benchmark or speedup claim.

The adapter prevented the earlier import/synchronous-sibling damage. The model
still returned `.then(success).catch(error)` around visitors in both helpers.
Manual review rejected this against the existing exception-isolation requirement.
The [portable post-run control](../evidence/controls/fdir-visitor-error.cjs), run
inside the same pinned image, proves that the walker calls a throwing visitor
twice and both helpers dequeue its exception as a filesystem error. Reference
helpers pass the corresponding diagnostic. No model output was repaired or
replaced by reference contents.

This exposes a verification gap: `repositoryMigrationDiagnostics` inspects
try/catch around callbacks but misses a promise `.catch` downstream from a
callback. Existing hidden checks do not inject visitor exceptions. Preserve the
automated `COMPLETE` and rejected manual outcome separately; M1c remains open.
The next implementation task is enforcing this existing contract with regression
coverage before another model attempt. The original acceptance files remain
unchanged in this retry slice.

Private exact HTTP-client JSON arguments and returned response bodies were
captured, with digest-only portable metadata. Three observer DB connection
timeouts recurred. Runner resource monitoring missed the early inference period
because its process name was `llama-server`; supplementary sampling started near
the end of request 2. Do not claim complete resource attribution or a resolved DB
incident. See the [retry receipt](../evidence/2026-12-05-m1c-scoped-retry.json).
No second attempt, paid inference, benchmark, publication or source push followed.

## Earlier investigation and experiment proposal

Status: December 5, 2026. The subsequently authorized scoped adapter and offline
controls are implemented; see the [contract](../contracts/function-scope-v1.md).
The investigation below follows the user's next-stage directive at source
baseline `32d7fcc`. No live model call, paid inference, benchmark campaign or new
PR was made for this investigation. M1c remains incomplete. Historical failed
runs and the December 5 handoff remain intact.

## Findings from the eight actual attempts

The original rows were read from their original namespaces: the first three are
in `public`, the later five in `reposhift_python_v1`. No old row was adopted,
retagged, resumed, or modified. This matters because querying only today's default
schema misses the first three experiments. The full local read-only snapshot is
in the temporary diagnosis artifacts; portable metadata is in the companion
December 5 offline-analysis receipt.

| Attempt | Observed cause | What cannot be concluded |
| --- | --- | --- |
| `a5c57cfc` general qwen 7B | DB statement timeout before a completed response; initial context has 13 source files | No usable output to judge code quality; broad context alone is not proof of a context failure |
| `84deff66` qwen 4B | One response, next request timeout; saved resolver omits queue completion on a cycle | Six-file context and timeout do not isolate model speed, truncation, or infrastructure causality |
| `567518b6` gemma 2B | Incomplete directory source replacement; later response omitted required usage | Provider protocol and patch content are separate failures; missing usage is not zero consumption |
| `7a1332ca` general qwen 7B | Invalid shared import/synchronous code; both repair proposals unchanged | A no-op retry is not a fresh independent quality trial |
| `cde6f3fb` coding qwen 7B | Lid-closed host suspension; zero inference requests | Not a coding-model quality result |
| `ea744d2d` coding qwen 7B | DB connection timeout; no accepted proposal, unknown call usage | No evidence that code generation succeeded or that the model caused the DB stall |
| `2173841b` coding qwen 7B | Invalid code, no-op then ineffective repair; task-read and failure-handler failures crashed coordinator | Cold load or memory pressure is a hypothesis; not an established cause |
| `fd115784` coding qwen 7B | Same invalid outputs and repair pattern, read interruptions recovered; original run deadline fired | Recovery improved one path; no verified migration or resource-isolation guarantee follows |

The latest two runs returned byte-for-byte identical stored results for all four
completed tasks: initial resolver, initial directory walker, first repair, and
no-op retry. Their fifth responses are unavailable. The settings were temperature
zero with the same installed digest. Another identical request sequence would not
test a new hypothesis.

### Environment and infrastructure

Host suspension, statement timeouts, connection timeouts and the coordinator's
failed failure-handler read are directly observed. The bounded read retry in
`b30c7a4` recovered real transient reads in the last run. The cause of the database
stalls is still unproven: no contemporaneous per-process CPU, RSS, disk or DB wait
trace was retained for those model requests. We cannot recreate that trace after
the fact or subtract overlapping database stalls from generation time.

A current read-only observation recorded 16 GiB physical RAM and Docker's
approximately 8.2 GB / 8-CPU allocation. macOS reported 31% free by its
`memory_pressure -Q` calculation, with substantial cumulative compression/swap
activity. These are post-event, machine-wide observations, not evidence of OOM
in any historical request. No model was loaded merely to manufacture a workload.

### Protocol, context and planning

The provider correctly rejected the missing-usage response, and conservative
reservations retain ambiguity. It did not reject the syntactically structured but
semantically invalid full-file contents until the compiler stage.

Stored latest initial contexts contain the complete owned module, `src/types.ts`
and `src/api/queue.ts`. They show the existing `fs` import, `fs.Stats` / `fs.Dirent`
references, synchronous sibling functions and public `build` selection. Repair
contexts contain both modules, the two shared context files, both original modules,
and all six compiler errors. The explicit profile also says preserve synchronous
operations, use the existing import and do not introduce async helpers.

Historical provider source plus the unchanged profile and exact saved payloads
reconstructed five latest request bodies **without inference or DB reservations**.
The system message is 874 characters; user messages are 7,022 / 6,122 characters
initially and about 14,040–14,159 in repair. Recorded input tokens were 2,035 / 1,792
initially, about 4,009–4,029 in repair; completed outputs were 580–1,313 tokens.
The latter completed requests fit inside the configured 8,192-token context and
4,096-output limit. There is no evidence of context-window exhaustion in those
completed requests. A tokenizer/server-wide exact truncation attestation is not
available; character count is not token count.

The initial two-file DAG, ownership, and supplied scope match the migration's
needs. No observed planner conflict or missing file dependency explains changing
the shared import or adding `await` in the protected synchronous sibling. The
schema authorizes entire files, however; descriptive constraints are not an
intra-file edit boundary. This is a transformation-authority weakness even when
all relevant context is present.

Exact original wire bodies were not archived. The latest five are reconstructed,
not packet captures. Earlier uncommitted provider/profile versions are not all
recoverable with sufficient provenance to claim exact prompt reconstruction.
Their stored payloads, outputs and diagnostic hashes are retained instead of
inventing historical prompt text. Future experiment provenance must address this
gap without indiscriminately publishing repository contents or secrets.

### Model reasoning and patch generation

The saved initial resolver replaces `import fs from "fs"` with `"fs/promises"`,
while leaving type references `fs.Stats` and synchronous selection in the same
module. It converts the synchronous sibling's `realpathSync`/`statSync` calls to
`await fs.realpath`/`await fs.stat` without an async function. The walker similarly
breaks `fs.Dirent` and `readdirSync`. It also uses promise `.catch` chains around
callbacks/visitors, conflicting with the contract that visitor exceptions must
not become filesystem errors.

The unchanged original `tsc` rejects six errors: TS2724, TS1308 (two), TS2694 (two)
and TS2339. Offline extraction of the exact pinned original Git tree matched the
saved task source snapshot. Applying the saved initial proposals reproduced all
six errors in the original pinned runner. Applying the saved changed repair again
reproduced those six errors. No reference implementation replaced model output.

The most plausible output-level explanation is overgeneralizing “callbacks to
promises” to the entire shared module. That describes observed edits, not access
to the model's private reasoning. Model capability, prompt organization and output
representation have not been causally separated by a fair live comparison.

### Diagnostics and ineffective repair

The first repair is byte-for-byte unchanged. Its one permitted retry leaves the
walker unchanged and changes only the resolver; fatal imports and synchronous
`await` remain. The repair has all six errors and original files available, so
“the compiler error was absent” is not a supported explanation. Returning the same
code despite those diagnostics is directly observed ineffective repair.

Previously, any textual source change could consume another repair round even
when the compiler failure was unchanged. Line shifts then made raw logs look
different. The new narrow diagnostic slice parses plain `tsc` errors into versioned
records with file/location/error identity/message, explicit tool/language/stage,
retry/repair flags and empty unknown symbol/cause fields. A sorted **multiset** of
file, error identity and message fingerprints progress; a location-only shift
cannot establish progress, but removing one of two identical errors does.

If a changed repair leaves the same recognized compiler errors, the coordinator
persists both build receipts and diagnostics, and stops before requesting another
repair. Same-round recovery is allowed; successful builds clear the previous
fingerprint; unknown/network/process failures are not guessed to be compiler
errors. This does not implement universal diagnosis, causal ranking, oscillation
handling, rollback, or semantic retrieval. It may stop a repair requiring an
intermediate step with unchanged errors; that is an explicit boundedness trade-off.
It does not change any original or independent acceptance assertion.

Offline replay of the saved changed repair has an identical normalized six-error
fingerprint and triggers the new guard. A separate real-DB coordinator test injects
a changed ineffective repair and proves terminal failure before `repair-2` exists.
This is a tested policy outcome, **not** measured model token/time savings or a
successful migration.

## Transformation-interface decision

| Option | Benefit | Limitation / decision |
| --- | --- | --- |
| Full-file replacement | Existing proven snapshot/path/checkpoint/publication format; supports contextual edits | Too much edit authority for two small async helpers; model rewrote imports, types and sync functions. Retain as the internal integration format, not necessarily the model-facing request |
| Arbitrary text ranges | Smaller outputs | Model-chosen offsets and JavaScript UTF-16 versus Python offsets create stale/Unicode risks; do not trust model-selected ranges |
| Host-selected symbol initializer | Native TS compiler resolves unique declarations; preserves outside bytes by construction | Implemented as opt-in `function-scope-v1`, with source/hash binding, syntax/shape validation and separate provenance; live model result remains untested |
| General AST codemod | Deterministic known mechanics; reuses existing compiler | Callback/error/queue behavior still needs a reviewed rule. Do not invent a general callback-to-promises transform from this example |
| Deterministic projection plus model body | Host owns source boundaries; model reasons about filesystem/queue/error semantics | Provenance must say model body plus deterministic application. Projecting the old bad body alone is not a valid repair |

An offline TS AST inspection found unique `resolveSymlinksAsync` and `walkAsync`
initializers in the saved original inputs: 577 and 533 characters respectively,
inside 2,336- and 1,468-character modules. Those are character counts, not tokenizer,
retrieval-quality or latency measurements. Both initial model proposals changed
bytes outside these intended expressions. The first no-op changed nothing; the
retry changed only the already damaged resolver body, leaving protected errors.

### One proposed controlled next experiment: `m1c-function-scope-v1`

**Hypothesis:** authorizing only the host-selected async expression, while supplying
read-only imports/types/synchronous context, prevents the repeated unrelated edits
and lets the same installed coding model address the actual asynchronous behavior.
This tests edit representation, not whether a hosted model is better. Do not mix a
model change and a representation change in the same first diagnostic experiment.

- Source remains fdir v6.4.6 at `4a8b167170a049b516fe3aed18dfe1f8ef4a1bdf`;
  retain the current 103 original tests, original runner and independent checks.
- Use the existing qwen2.5-coder digest `dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`,
  existing temperature/context/output settings and one worker. No download or paid
  provider is implied. This is one development run, not another benchmark catalog.
- Before inference, implement/test a pure compiler-backed scope adapter: select one
  trusted unique initializer per owned module, bind original source and expression
  hashes, expose its context as read-only, validate replacement expression syntax
  and function shape, and reassemble the unchanged surrounding bytes on the host.
  The model cannot choose ranges/symbols, import changes or verification policy.
- Reject absent/ambiguous/shadowed targets, stale hashes, extra syntax/declarations,
  offset/Unicode errors, public-signature changes and unsupported edit requests.
  Scope preservation alone does not prove semantic correctness.
- Keep the existing full-file patch format for host integration, checkpoint replay,
  allowed paths and exact-tree publication. Record model body and deterministic
  application separately in provenance. Never inject the reference body as a model
  result or silently repair invalid model output into the reference solution.
- Freeze prompt/context metadata, implementation/scope/schema/image/model identities
  before submission; retain exact authorized request evidence privately with a
  safe digest receipt. Instrument actual inference CPU/RSS/I/O/DB readiness and
  waits within the run; do not infer these measurements from old cumulative data.
- Keep the original 900-second run budget, request/token ceilings and bounded
  repairs, plus the new explicit repeated-compiler-error termination policy. Do
  not extend the deadline to turn the existing failure into a pass.
- Success still requires the complete unchanged build/test/protected/independent
  contract, manual result review and canonical verified draft delivery to the
  already authorized `rohanshinde24/reposhift-fdir-demo` fork. No upstream PR.
- On failure, retain it and review the specific hypothesis before any second run.

**Historical readiness before the retry: adapter implemented and tested offline.**
The canonical local provider now supports the opt-in adapter, with adversarial
source-boundary, provider, worker and persistence tests. A reference-expression
control on the pinned source passed the unchanged build, 103 original tests and
independent checks. This is an explicitly labeled oracle control, not model
output or M1c completion. No live experiment was run. The historical local fixture
cause remains unresolved despite passing rechecks; run instrumentation and the
remaining experiment-readiness gates above still apply.

A later stronger Azure model experiment remains separate. Before any paid call,
freeze endpoint/deployment/model version and dated prices, implement transactional
monetary reservations including ambiguous/retried calls, enforce the maximum
output/request and dollar ceilings, validate strict responses and failure classes,
and obtain explicit deployment/expenditure authorization. The existing adapter is
not that enforced spending contract. This document requests no spend approval and
does not enable Azure.

## Prepared later workstreams and ownership

These are bounded preparation notes, not new execution frameworks or completed
capabilities. The core continues to own durable state, budgets, retries, validation
and delivery.

- **Reusable capability contract:** separate intent from a trusted capability ID,
  pinned repository evidence, owned transformation operations, pre/postconditions,
  dependency witnesses, risk/approval needs, verification obligations and resource
  ceilings. Reuse plan-v1 validation and checkpoint authority. Unknown goals may
  produce reviewable proposals, never executable commands. No automatic revisions
  until source/ownership/conflict/recovery semantics are versioned and tested.
- **Python source milestone:** revisit fastapi-utils/Pydantic candidate only after
  untouched baseline and exact runtime/dependency/behavior policy are frozen.
  Evaluate bump-pydantic/LibCST applicability before custom source rewrites; private
  API and framework compatibility need explicit unsupported cases. No candidate
  build, new target version selection or source migration occurred here.
- **Java source milestone:** use the screened Spring candidate as evidence, not a
  mandate for a full Boot 3 upgrade. Select manageable source changes after an
  untouched baseline and OpenRewrite recipe/tooling review, with original tests,
  declared runtime/namespace changes and independent application behavior. No
  OpenRewrite integration or candidate execution is claimed here.
- **Read-only/mock agent work:** assessment + pure plan validator may consume
  fixtures and propose typed operations; no provider, DB, shell, mutation, retry or
  publication authority. LangGraph is a candidate, not a selected dependency.
- **Read-only/mock security work:** a finding contract can carry advisory provenance,
  package identity/version, dependency evidence and proposed remediation intent.
  Usage evidence, compatibility and verification remain required; no claim of
  reachability/exploitability from a version match. No vulnerability scanner,
  Entra/Key Vault deployment or security-to-execution trigger was implemented.

The adapter and its offline controls are now available. The next M1c step remains
the bounded instrumented experiment above after its remaining readiness gates;
this implementation slice starts no inference or benchmark experiment.
