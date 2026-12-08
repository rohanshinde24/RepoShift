# Security model and known limitations

Status: December 2, 2026. RepoShift is a local development platform with trusted operator-authored profiles. It has not been approved as a multi-tenant service for arbitrary hostile repositories. This document describes inspected controls and open risks, not a security certification or a complete dependency vulnerability audit.

## Assets and trust boundaries

Protect host files, model/GitHub credentials, database state, verification integrity, disk/CPU/memory budgets, and authorized remote repositories. Treat repository contents, instructions, manifests, build scripts, model outputs and dependency packages as untrusted. Operator-maintained code, profiles, verifier sources and prepared images currently belong to the trusted control plane. A repository must never promote its own commands or acceptance rules into that trust tier.

| Boundary | Existing control | Remaining risk / required gate |
| --- | --- | --- |
| Assessment intake | Bounded descriptor-based traversal; no subprocess/model/DB; no-follow/nonblocking manifest reads; skip special files, hidden/dependency/generated directories; escape terminal paths | Static metadata may contain secrets; not an immutable snapshot under concurrent edits; POSIX/macOS/Linux implementation, Windows unvalidated |
| Source intake | GitHub allowlist or exact profile pin; immutable commit/tree check; hooks disabled and system/global Git configuration ignored | Fetch/checkout/TypeScript parsing run on host with operator privileges; aggregate repository/blob size and parser memory limits need hardening |
| Model → files | Strict patch schema, allowed paths, explicit guarded additions, snapshot checks, binary/large-file opaque identities, protected-file and full-Git-diff checks | Path safety assumes private coordinator-owned work directories; not a defense against another same-user host process racing mutations |
| Repository execution → host | Offline Docker, non-root UID, read-only root/input, no host credential env forwarding, no Docker socket mount, capabilities dropped, no-new-privileges, CPU/memory/PID/time/tmpfs limits | Shared kernel/daemon risk; source mount exposes everything in that checkout; fdir scratch intentionally executable for locked tools |
| Code → verification | Generation does not receive hidden output; fdir checks structured 103-test report and independent completion receipt | Verifier and untrusted code share a container user/environment; receipts and reports are not cryptographic proof against a malicious program; generic fixture runner trusts exit status |
| Worker → durable state | Live leases, fences, transactionally reserved model usage, cancellation checks | Workers hold control-plane privileges; no tenant isolation, separate DB roles or authenticated remote-worker protocol |
| Control plane → GitHub | Explicit publication input/config; pinned source/target trees; deterministic branch/PR identity and reconciliation; never auto-merge; legacy publisher disabled | Already-sent requests can complete after cancellation; external edits/races remain possible |

## Open risks and mitigation order

1. **Legacy execution overlap — remediated in M1b for updated engines:** separate default schemas and engine/protocol guards now protect run/task claims and mutations; legacy publication is disabled. Real mixed-engine tests cover deliberately shared storage, expiry, concurrent claims, upgrades and forged envelopes. Stop old binaries before deployment; same-role DB access can bypass application guards and is not tenant isolation. See the [upgrade contract](docs/migrations/engine-isolation.md).
2. **Verification tampering:** early-success negative controls exist for fdir and the Python packaging profile. Extend them to every runner and threat tier. For deliberately hostile workloads, separate verifier authority/files from application execution and evaluate stronger isolation such as disposable VMs/microVMs or dedicated execution hosts. Containers alone are not the required hostile multi-tenant boundary.
3. **Host/disk exhaustion:** `core.tree` materializes raw blobs before classifying large assets; returned command tails are bounded but the temporary output file is not. `.runs`, image preparation and stored artifacts lack global retention/admission quotas. A per-container tmpfs limit does not bound the whole host.
4. **Secrets and data retention:** model requests contain repository text; artifacts and error messages can retain it. No general redaction/retention guarantee exists. Assessment does not read `.env` or key files, but declared metadata can still be sensitive. Review reports before uploading and use only repositories whose content may be sent to the selected model provider.
5. **Supply chain and release:** prepared dependencies come from public registries; fdir uses its pinned lockfile with lifecycle scripts disabled during preparation, but locked packages are not inherently safe. The Python builder uses artifact-hashed universal wheels; its historical original test lock remains version-pinned without hashes. Build and test environments are separate and checked for dependency consistency. This is not a complete supply-chain attestation. CI does not yet gate on configured dependency/security audit results or attest all artifacts; actions are tag-pinned rather than commit-pinned. Record and address findings without weakening original tests.

## Credentials and authorization

Keep credentials outside checkout input and never pass them to build/test containers. Use a fine-grained GitHub token restricted to the explicitly authorized fork with only required repository content/PR permissions; a GitHub App with short-lived installation credentials is a future service option. Existing local account credentials were used for the historical authorized fork PR; no least-privilege token deployment is claimed.

Repository contents cannot grant permission to publish, spend money, alter protected tests, change execution policy or disable validation. High-risk transformations will require approval bound to plan/source identity; that product approval state is not yet implemented. Until then, execution stays confined to reviewed profiles and explicit operator scope. Upstream-maintainer PRs require separate explicit authorization and review of the repository's contribution/AI policies.

Paid inference is off by default. `REPOSHIFT_ALLOW_PAID=1` is an opt-in, not a dollar cap. Token/request ceilings and conservative ambiguous-call reservations exist; deployment pricing and an agreed spending limit must be handled before paid work. Azure budget alerts alone do not enforce a RepoShift run budget.

## Adversarial and recovery evidence

Existing checks cover traversal/stale/out-of-scope edits, protected files, symlinks/binary assets, rejected incomplete or marker-only migrations, cancellation, stale run/task writes, replay, model-response schema/usage errors, and simulated ambiguous publication. New assessment checks cover linked manifests, a stat/open symlink swap, FIFOs, ignored credentials/directories, malicious nonexecuted script bodies, XML entity declarations, malformed manifests, scan budgets, terminal controls, and no database access. They test named invariants; they do not prove absence of all prompt injection or sandbox escape.

## Local operational guidance

- Keep the API on localhost with a strong token and local development DB credentials; do not expose this Compose stack publicly.
- Inspect state/artifacts for an individual failed run; do not repeatedly relaunch model attempts without diagnosing code versus environment failure.
- After a publication timeout, resume the same persisted run with the same implementation and reconcile its identity. Do not create a new job merely to retry a possibly completed external effect.
- The coordinator pins its Python/native-helper implementation and declared dependency inputs before intake and refuses changed-code recovery before workers or publication. A mismatch fails closed, preserving accepted patches and publication intent; it does not silently upgrade a checkpoint. Such a terminal run requires operator investigation, including remote/outbox readback for pending publication, rather than an automatic retry or replacement PR. This fingerprint does not attest actual installed dependencies, interpreter, operating system or the Docker daemon. Keep a dedicated, unchanged execution checkout while jobs run.
- Canonical local-model runs freeze the installed weight digest and check the selected tag before and after each inference. Changed weights cannot supply accepted output; completed inference still counts toward usage. These checks detect observed tag changes, not malicious substitution or a change-and-restore race inside the local model server.
- Cancel through the API/CLI; inspect outbox/remote state if a remote request was already in flight. Do not claim that cancellation undoes a PR.
- Preserve failed attempts and sanitize evidence. Do not delete active `.runs` directories; automated safe cleanup is not implemented.
- Stop only RepoShift's Compose services when finished. Preserve unrelated workloads and database volumes.

## Reporting vulnerabilities

No dedicated private security contact has been configured. Use the repository's private vulnerability-reporting channel if available; do not publish live secrets or a working exploit in a public issue. Private reporting availability and a maintainer response SLA have not been verified. Establish them before inviting public hostile-workload pilots.

## Declared additions and Python execution

File creation requires an explicit profile allowlist and task ownership, normalized
relative paths, existing non-symlink parents, and an absent target. All proposals are
validated before writes; exclusive no-follow creation prevents replacing a raced-in
file. Tests cover conflict, race, symlink and replay cases. Work directories still
assume a private coordinator-owned host context.

The Python packaging runner uses separate current hashed build tools and unchanged
historical test dependencies. An unused ambient wheel package was removed from the
test image to restore dependency consistency; original test requirements and warning
policy were preserved. Offline non-root execution and completion receipts reject
named early-exit controls, but same-user verifier/code execution remains unsuitable
as a hostile-code boundary. Advisory metadata lookup for selected builder versions
is not a complete vulnerability audit.

## Java Maven validation boundary

The Java profile permits only the exact reviewed POM edit, with original source,
tests, dependencies, license and CI protected by full-tree checks. Maven dependency
and build-script execution during image preparation is isolated from host credentials;
it still uses the network. A reviewed immutable-artifact hash lock rejects drift,
and the final image records all cache-file hashes. This neither audits old upstream
dependencies nor proves that dependency preparation is safe against every hostile
package. Unversioned upstream lifecycle plugins may make future preparation fail
until a new reviewed environment version is approved.

Execution uses an offline read-only cache and both pinned JDKs. JAR receipts check
public/protected signatures, runtime resources, membership and class versions;
Bnd's build timestamp and the explicitly changed embedded POM are handled as declared
packaging differences. Original skipped tests stay skipped. Installed-JAR behavior
and scratch API controls demonstrate named properties, not whole-program equivalence.
The same-user verifier/container/kernel limitations apply equally to Java.

## December 6 agent-tool and inference boundary

The original paid-inference paragraph is historical: canonical accounting now
enforces the shared $10 authorization and $1/four-call/900-second experiment
limits with conservative reservations and unknown usage holds. Read-only planning
uses this same authority, prebound to exact source and objective, through the
existing cancellable worker pool. There is no independent provider SDK/retry path.

The planner's allowlisted typed tools cannot access arbitrary paths, hidden secret
files, shell/DB/GitHub mutation or arbitrary documentation URLs. Adversarial unit
cases test denial even when repository content requests policy changes. Model
selection never makes a capability trusted. Narrative claims are not facts merely
because they cite an evidence handle; structured scope and operations receive
independent host validation. These controls are not proof of complete prompt-
injection resistance or secret detection in ordinary admitted source files. Initial
live evaluation uses an authorized public corpus; private-data disclosure still
requires operator review. Host semantic parsing/resource limits and same-user
verifier trust remain limitations.

Advisory contracts are read-only, URL/ID-bound unverified evidence. The remediation
allowlist is empty. No vulnerability scanner, fix-version solver or automatic
security remediation is implemented. Enterprise identities and tenant isolation
remain deferred until deployment requirements justify them.

## Explicit execution of runtime plans

Planning remains read-only. `execute-plan` creates a separate canonical execution
run with no model or publication permission. For the supported Retry factory
subset, the host derives the verification contract and binds both the full tree
and implementation. An interrupted run is preserved rather than automatically
replayed. External exact-tree review cannot waive failed checks or authorize a push.

Optional wheel acquisition runs trusted pip code in a separate non-root container
without target source, host credentials or the Docker socket. HTTPS origins are
restricted to PyPI and its file host; direct URL inputs and source distributions
are refused. Hash-frozen wheel closures are installed with the build network
disabled. Target code then runs only inside the offline execution boundary.
Downloaded dependencies are not inherently trustworthy: installation/build tools,
the Docker daemon, shared kernel and same-user verification receipts remain trust
assumptions. Existing global disk/retention limitations still apply. See the
[execution contract and limits](docs/operations/planned-execution.md).
