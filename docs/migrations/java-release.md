# Java delivery contract: enforce JSON-java's Maven Java 8 API boundary

Status December 2, 2026: all exit criteria passed; delivered as a
[verified draft PR](https://github.com/rohanshinde24/reposhift-json-java-demo/pull/1). This is a historical-release
migration in a user-owned fork, not a request from current upstream maintainers.

## Source and benefit

- Repository: `stleary/JSON-java`, release `20240303`.
- Commit: `f9b5587c87aaf02e4a5ed1991d48d6c05993624a`.
- Tree: `fb22752c719c17ec38f8571af4543ea0d718143e`.
- Source license declaration: Public Domain; retain LICENSE and original headers.
- Maven compiler plugin 3.11.0 currently sets source/target 1.8, without release.

Source/target controls syntax and class version, but on a newer JDK it can allow
calls absent from the target runtime. Replace that configuration with release 8
and compiler plugin 3.13.0, whose Java 8 fallback preserves building on JDK 8.
The intended benefit is an enforced Java 8 API boundary on newer build JDKs.
See the [Maven compiler documentation](https://maven.apache.org/plugins-archives/maven-compiler-plugin-3.13.0/examples/set-compiler-release.html).

The repository also has a separate direct-javac Java 6 workflow. This migration
changes only the default Maven build: preserve that workflow and original source;
do not claim a Java 6 runtime validation or change its source support promise.
A full Gradle migration is outside this contract.

## Allowed change

Only `pom.xml`: update the one compiler plugin version and replace its source/target
pair with release 8. Keep dependencies, all other plugin configuration, version,
source, tests, licenses and workflows unchanged. A deterministic structural XML
precondition and minimal text edit must reject unsupported POM layouts, duplicate
plugins/configuration and competing compiler properties. No free-form model edits.

## Exit criteria frozen before implementation

1. Reproduce untouched Maven package and original tests on JDK 8 and JDK 17;
   record full test totals, failures, errors and skips plus dependency/image inputs.
2. Run the same original tests and package checks on the migrated tree; preserve
   completed-test counts and reject absent/partial reports, not merely nonzero exits.
3. Compare original/migrated JAR public/protected signatures and runtime resources;
   enforce Java 8 class versions, with the original Java 9 module descriptor exception.
4. Independently exercise the built JAR on JDK 8 and JDK 17 (JSON round-trip and
   malformed-input behavior). Do not load classes from the source checkout.
5. Demonstrate in separate scratch copies that the original JDK 17 Maven build
   accepts `String.isBlank()` and the migrated build rejects it. Also prove the
   migrated build accepts a Java 8 API. Do not deliver these control sources.
6. Reject visible/independent early-success controls. Exercise checkpoint recovery
   for the Java profile through the canonical Python engine and protected-file checks.
7. Review the exact diff; canonical execution must reach COMPLETE with requested
   delivery. Publish an open draft PR in a `rohanshinde24` fork. Independently read
   back exact pinned base, head, parent, full tree and file diff and match local review.
8. Retain preparation/run failures and original warnings. No paid inference,
   benchmark expansion, maintainer acceptance, remote-CI or performance claim.

## Execution policy

Use trusted pinned Maven/JDK images, prepared dependency caches and network-free,
non-root validation containers with read-only input and no host credentials. Source
and generated patches use M1b's canonical engine identity and existing constrained
patch integration. Dependency preparation has network access; the selected resolved
image/cache hashes must be recorded. This does not constitute a full dependency
vulnerability audit or a hostile-code isolation guarantee.

## Observed development result and final environment

The unchanged package baseline succeeded on JDK 8 and JDK 17. Each reports 623
tests: 621 passed, zero failures/errors and two original ignored stack-depth tests.
Their names and the frozen complete-test-manifest hash are recorded in
[environment evidence](../evidence/java-environment.json). These are assertions
within one repository, not 623 independent migration samples.

Initial development run `dbce3d46-e45e-4038-9425-e46f265df398` completed under
profile 1: all original and migrated tests, JAR parity, installed-artifact behavior
and API-boundary controls passed. The reviewed result tree is
`c1d5b3d5f7cd315cefdefdb4558dbd7785205cd8`; the [one-file diff](../evidence/json-java-release.patch)
changes only the compiler version and its source/target pair. It neither upgrades
application dependencies nor edits tests or workflows.

Before final delivery, profile 2 adds artifact hash enforcement and compares JAR
API/resources to frozen originals separately for each JDK. It does not change the
migration patch or original tests. `maven-artifacts.lock.json` freezes 760 resolved
JAR/POM artifacts, including compiler plugins and test infrastructure. Preparation
rejects differing hashes or artifact membership; it does not silently adopt new
versions. Upstream's unversioned lifecycle plugins make this guard necessary.
Maven metadata can change: an unresolvable or changed preparation must fail and
be reviewed, not produce a purported reproduction with different tools.

Dependency downloads and package scripts execute only inside preparation containers.
The final image freezes the full cache inventory as well as immutable-artifact
hashes. Validation uses that read-only cache offline. Original preparation warnings
and the historical dependency versions are retained; no dependency security audit
or production-hardening claim follows. The separately pinned JDK images are
compatibility-test inputs, not a recommendation for production patch levels.

First preparation was interrupted while public-image access stalled; its log is
retained. Public image preparation was retried without changing user Docker settings.
Source baselines, successful preparations and local migration logs remain in
`reports/local/java-*`. Publication and final regression outcomes are recorded below
only after observing them.

The functional before/after result is specifically API enforcement: original
source/target 8 on JDK 17 accepts `String.isBlank()`; release 8 rejects it with
an unresolved-method diagnostic. The positive `String.join()` control compiles
on both JDK 8 and JDK 17. These scratch controls never enter the reviewed diff.
This is a compatibility invariant, not a benchmark or generalized migration rate.

The first full regression attempt was interrupted after the Java recovery test
exhausted its 90-second pre-interruption setup wait while other Docker suites ran
concurrently (70 other tests had passed). A direct final-profile baseline check
then passed unchanged, including both JDKs and per-JDK artifacts. The complete suite
is rerun serially with all original test/validation assertions and wait limits
unchanged. Retain `reports/local/java-python-full-tests-attempt-1.log`; this initial
attempt is not reported as a successful full suite. Native-library noexec fallback,
original plugin-selection and Javadoc warnings are retained rather than hidden.

The verified build command covers Maven's package lifecycle. Release signing,
repository deployment, remote CI and JPMS module-path execution are unexecuted;
no signing/deployment credentials enter the containers. The preserved Java 9 module
descriptor is checked as a JAR payload, with its original class-version exception.

## Final regression results

Serial full regression: **115 Python tests passed**, with one existing Starlette/httpx
deprecation warning. **18 Node unit tests**, **20 integration tests**, and **20
existing fixture controls** produced expected outcomes; build, lint, format and
whitespace checks passed. No runtime or profile change was needed after diagnosing
the competing-suite timeout. All original assertions and wait limits were retained.

The final profile's real coordinator termination/replacement run
`765be0fb-30e6-42ee-82ef-9e1e7ae6ff23` completed with fence 2 and one accepted task.
Recovered source tree and patch match the original reviewed result exactly. The
ordinary Java workflow test `32c0e243-fec9-4040-bcd5-a77355364f69` completed, then
its separate early-test-exit and empty-independent-verifier controls were both
rejected. The JDK 17 original/migrated build receipts have identical public API,
runtime resources, and all 31 class-file payload hashes (including the original
Java 9 module descriptor). This is observed artifact identity for this case, not
a whole-program equivalence or performance guarantee.

See the [attempt and regression ledger](../evidence/2026-12-02-java.json) and
[final recovered-tree review](../evidence/java-local-review.json).

## Verified draft PR delivery

Canonical publication run `f5f9ec12-5078-4a7a-9131-43fec78fb4b3` reached COMPLETE,
with zero model requests/tokens and zero repairs. It freshly ran the original and
migrated checks under final profile 2 before publication. The migration patch is
identical to the initial development run and the recovered checkpoint.

- Draft PR: [Enforce Java 8 API compatibility in Maven builds](https://github.com/rohanshinde24/reposhift-json-java-demo/pull/1).
- Fork: `rohanshinde24/reposhift-json-java-demo`, parent `stleary/JSON-java`.
- Pinned base: `f9b5587c87aaf02e4a5ed1991d48d6c05993624a`.
- Head: `23f7b123ee4d377ddbb609ff0a4dbd03d728f804`.
- Complete reviewed/verified/remote tree: `c1d5b3d5f7cd315cefdefdb4558dbd7785205cd8`.
- Diff: only mode-100644 `pom.xml`, two additions and three deletions.

Independent GitHub API readback confirmed the fork owner/parent, open draft,
base ref/commit/tree, head commit/parent, complete result tree, one-file diff,
mode and exact POM blob bytes. The PR rationale preserves deterministic provenance
and the delivery marker. It explicitly separates local validation from unclaimed
remote CI, current upstream demand, adoption and performance. See the
[portable delivery receipt](../evidence/java-delivery.json).

Java milestone exit is complete for this narrow Maven configuration profile.
General Java source transformation and broader build systems remain future work.
Benchmarks and paid inference remain on hold by user instruction.
