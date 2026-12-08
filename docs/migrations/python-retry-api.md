# M2a: source-bound urllib3 Retry modernization

Verification contract revision 2, frozen after the recorded revision-1 preflight
failed on historical compressed replay and before any accepted canonical migration.
The LibCST source capability remains version 1, unchanged. Execution and delivery
results will be appended without erasing failures.

## Objective and scope

Use one frozen `urllib3-retry-api-v1` LibCST capability to modernize the real
retry-enabled source paths in two independent historical Apache-2.0 repositories:

- `databricks/databricks-cli`, commit `5c3879188322c0dfe94701db1ec8299bad7ccd5f`,
  tree `d8661758b0d417fe1f402da9bbf63c28bd136d8c`: change two Retry API references
  in `databricks_cli/sdk/api_client.py`, plus coordinated dependency declarations
  in `requirements.txt` and `setup.py`.
- `GeneralMills/pytrends`, commit `a9984ffdc9b31d853dde2ab614a77ecbf2bf33a1`,
  tree `68a36f7586d07000d02c87f825033728cbdf91ba`: change the Retry keyword in
  `pytrends/request.py` and its dependency declaration in `requirements.txt`.

Each source has one affected runtime constructor. This is a bounded source/API
compatibility migration with real retry behavior, not broad source-modernization
coverage or current upstream maintainer demand. No upstream service is contacted.
All original tests, cassettes, licenses, CI, and files outside those scopes stay
protected. There are no new target files, model requests or repairs.

The shared capability renames resolved `method_whitelist` to `allowed_methods`
and resolved `Retry.DEFAULT_METHOD_WHITELIST` reads to `DEFAULT_ALLOWED_METHODS`.
It adds `urllib3>=1.26.7,<3` atomically with the source changes. This intentionally
raises the dependency minimum; it does not change the project's declared Python
range. Execution evidence covers only Python 3.11.18, Requests 2.31.0 and urllib3
1.26.18/2.2.3. It does not establish every intervening version, every original Python
interpreter, TLS/redirect behavior beyond the frozen contract, or vulnerability
certification of these historical environments.

## Baseline and declared harness

The original Databricks source builds and passes all 394 tests, zero skips, in the
hashed baseline environment. Its API compatibility test compares against a second
pinned original source copy; it is not a comparison against today's upstream main.

The first untouched pytrends run built successfully but had 25 passes and one
failure: `test_initial_data` expected a recorded NID cookie whose recorded expiry
was September 25, 2023. The response was recorded March 26, 2023. Raw failing output
and original test/cassette bytes are preserved.

A separately reviewed external pytest plugin changes only `http.cookiejar.time`
to a delegating proxy during that exact test call, using March 27, 2023 UTC. It
restores the module binding even on exception, and leaves global wall/monotonic
clocks, setup/teardown, neighboring tests, source and cassette untouched. Seven
synthetic/stdlib harness tests verify those boundaries. The adapted full baseline
passes all 26 original assertions, zero skips. This is an **adapted baseline**;
the earlier 25/1 result is not relabeled. The same frozen plugin is used for both
candidate dependency environments. It is verification scaffolding, not a change
in either migration PR.

## Revision 2: compressed-recording replay

Revision 1's preflight preserved a second harness failure: under urllib3 2.2.3,
22 pytrends original tests received compressed bytes instead of JSON. Its baseline
1.26 run had passed. No canonical migration or delivery was accepted from that
preflight, and the entire revision-1 material set and failing output remain stored.

The [VCR issue](https://github.com/kevin1024/vcrpy/issues/719) and
[versioned configuration](https://github.com/kevin1024/vcrpy/blob/v6.0.1/vcr/config.py)
identify the official `decode_compressed_response=True` replay option. VCR.py stays
at 6.0.1. A separately reviewed external fixture supplies that configuration;
no test, cassette, application assertion or dependency-version target is changed.
This materially normalizes replay headers in memory: Content-Encoding is removed
and Content-Length becomes the decoded byte length. It is **not** evidence of
unchanged raw wire headers or live-service transport behavior.

Before replay, a bounded independent guard validates all 67 recorded gzip responses:
complete decompression/CRC, frozen compressed/decoded byte hashes, decoded lengths,
original header hashes and the exact official filter result. It rejects missing,
extra, corrupt or changed inventory entries and verifies every other replay header
is unchanged. The frozen inventory contains hashes, not cookie values. Tests cover
corruption, bounds, fixture precedence and clock restoration. The canonical runner
always supplies the protected inventory; manually invoking an unbound plugin is
outside this verification contract. Both original baseline and candidate matrices
must pass under these same revision-2 materials before delivery.

## Tools, ownership and execution authority

[LibCST metadata](https://libcst.readthedocs.io/en/latest/metadata.html) provides
qualified-name, scope, expression-context and byte-span evidence. Version 1.8.6
and its conditional YAML dependency are pinned. Existing Ruff/pyupgrade catalogs
were screened; no applicable urllib3 migration rule was identified. The capability
is a reusable token-level tool, not a whole-file replacement per repository.

One canonical plan-v1 task owns source plus dependency metadata as an atomic unit.
The host binds source, manifest, capability, test identities, shared checker and
wheel-lock hashes; it rejects conflicting ownership, unsupported inputs, arbitrary
extra edits, and stale/duplicate checkpoint effects. The same capability source,
version and configuration must be reused on the second repository. Repository
adapters select original test commands and the real downstream policy boundary;
they do not contain repository-specific transformation branches.

Imports must resolve to the known urllib3 Retry class. The supported conditional
case is an exact module-level ImportError fallback between Requests' unvendored
alias and urllib3, with runtime class-identity checks in the pinned Requests env.
Ambiguous or reassigned bindings, dynamic access, subclassing, mutation, conflicting
keyword forms, expanded arguments, unsupported dependency formats, duplicates and
conflicting urllib3 constraints are rejected. Comments, strings, CRLF and Unicode
are covered by pure tests. Unsupported input fails instead of broadening scope.

## Frozen verification obligations and exit criteria

- Source is pinned by full Git commit/tree; original source/tests/licenses remain
  unchanged except the declared API and dependency edits. Host acceptance compares
  the worker patch with the exact deterministic token/declaration operations.
- The original build and complete original test identity set/counts pass. Candidate
  suites run under both urllib3 1.26.18 and 2.2.3 with the same assertions/harness.
- Wheel membership and protected payload bytes remain unchanged. Only the declared
  source bytes and the new Requires-Dist entry may differ; all other raw METADATA
  bytes are hashed and compared. Installed-wheel source bytes match the candidate.
- Independent loopback checks capture the policy actually mounted by each client,
  then verify allowed/denied methods, configured retry statuses, exact request counts,
  exhaustion behavior and computed backoff sequence. Backoff waits are suppressed
  while calculated values are asserted; no real services or model endpoints run.
  Databricks has five cases per environment; pytrends has eight. Results must match
  the frozen original 1.26 policy/cases, not merely a marker or unused import.
- Original source on urllib3 2, incomplete renames, removal of POST, and early exit
  from upstream or independent checks must fail. A zero exit without completed
  structured test/verification receipts is insufficient.
- Real coordinator interruption/replacement preserves its one accepted atomic
  patch, refuses stale/duplicate effects and completes verification. Source,
  runtime/compiled outputs, profile and capability stay fixed through recovery.
- Resources stay at one worker, zero model/repair calls, 900-second canonical run
  deadline, offline non-root containers, one CPU, 1 GiB memory and 128 PIDs; phase
  subprocess limits are 100 seconds with the existing outer 120-second guard.
- Manual review binds source, plan, capability, profile, runtime and exact verified
  target tree. Deliver verified draft PRs only to `rohanshinde24` forks; confirm
  remote base/head/parent/tree and complete diff. Do not merge or contact upstream.
- M2a closes only after both independently pinned repositories pass this same
  capability and receive reviewed exact-tree delivery. Preserve every failed run
  and qualify the resulting two-repository reuse claim.

Target selection, tool/adapter implementation, fixture diagnosis and review are
engineering-assistant work. RepoShift performs typed planning, constrained patch
execution, durable recovery, verification and publication. No live model or
agent-directed reasoning is claimed. Inference and benchmarks remain unused.

## Delivered results — December 6

Both canonical runs reached `COMPLETE` through the unchanged revision-2 contract:
[Databricks CLI draft PR](https://github.com/rohanshinde24/reposhift-databricks-retry-demo/pull/1)
and [pytrends draft PR](https://github.com/rohanshinde24/reposhift-pytrends-retry-demo/pull/1).
Each candidate passed its entire original suite in both pinned urllib3 environments:
394 and 26 original test identities respectively, zero skips. These are 420 unique
original tests, not a benchmark or a migration success-rate denominator.

Both runs lost their actual coordinator after the accepted atomic patch, waited
for natural lease expiry, resumed with a replacement fence and retained that exact
patch. Stale coordinator writes and duplicate task completion were rejected.
Manual review approved the full diff and receipt-bound tree before publication;
independent GitHub readback confirmed the complete remote tree/base/head/file set.
No source was hand-corrected during either run. Fourteen negative-control phases
passed their expected outcomes. In particular, removing POST still passed both
original suites but failed independent behavior checks on both repositories.

The [delivery receipt](../evidence/2026-12-06-m2a-delivery.json) records all identities,
review bindings, recovery observations, remote trees and hashes of private raw
evidence. Inference, repairs and benchmark runs were zero. Same-capability reuse
is established for these two inspected inputs; Java source reuse and general
agentic modernization remain open.

## Post-delivery verifier correction

The final review found that the wheel inventory excluded any payload path ending
in `/RECORD`. The corrected parser excludes only the unique distribution's root
`.dist-info/RECORD`, verifies its member hashes, and preserves ordinary/nested
RECORD files as protected payload. Synthetic regression wheels cover corruption,
missing/duplicate entries and misleading metadata directories. The completed
delivery trees contain no affected ordinary RECORD path. Their original receipts
remain tied to their original checker; the corrected runner has a new material
hash and requires image preparation before replay. PR deliveries were not repeated.
The target-environment built wheel is compared against the baseline wheel; the
compatibility-environment installed wheel additionally checks owned source and
behavior, not byte-for-byte equivalence of every rebuilt wheel entry.
