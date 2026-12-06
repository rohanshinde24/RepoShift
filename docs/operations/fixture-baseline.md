# Fixture baseline diagnosis and retained receipts

Status: December 5, 2026. The fixture-control harness now writes a unique version-2
receipt before assertions and after each phase. It pins the resolved runner image,
records each input snapshot, and retains actual build/visible exit codes/output.
A failed run does not replace the last successful `fixtures.json`; hidden output
remains excluded. Tests prove failure retention and unchanged rejection rules.
This is verifier validation, not a model benchmark.

## Original failures and CI evidence

The audit's first run failed `sdk-wrapper/original must build` after ten completed
controls. Its unchanged retry failed `fs-promises/original must pass visible tests`
after five. Targeted original build/test rechecks then passed. The old harness
removed temporary sources and emitted only assertion text; the actual failed
phase output cannot be recovered retroactively. All original logs/hashes remain
in the December 5 handoff. Those failures are not relabeled passed.

Read-only download of public CI run `45157055584` at commit `17fab93` shows failure
on **the first fixture**: `sdk-options/original must build`, before integration tests
ran. It has the same diagnostic-loss problem. It does not expose the underlying
container error or mount ownership. No CI workflow was rerun or source pushed.

## Reproduced Linux ownership defect

The harness used `mkdtemp`, whose root is mode 0700, and mounted it into a container
running as UID 1000. On Linux a bind mount preserves host ownership. A different
host UID makes that root unreadable. On this Mac, Docker Desktop maps the mount to
the container user, masking that portability defect.

A disposable offline Linux control ran the unchanged original SDK compiler twice,
using the same fixture bytes and runner digest, with an input root owned by UID
1001 and compiler UID 1000:

| Root mode | Compiler outcome |
| --- | --- |
| 0700 | Exit 1: `EACCES: permission denied, scandir '/input'` |
| 0755 | Exit 0, original source unchanged |

Only the controlled preparation process had capabilities needed to construct the
UID mismatch. Production check flags/capabilities, non-root execution and read-only
mounts were unchanged. The fix makes only reviewed public fixture roots mode 0755;
it does not chmod arbitrary customer repositories or shared secret directories.
A host regression asserts that mode explicitly.

This is a proven Linux portability bug and a concrete explanation consistent
with the CI position. **The historical CI error lacks enough diagnostics to prove
its exact cause, and this Mac's ownership mapping means the control does not
explain the two local intermittent failures.** They remain an open investigation.
No historical out-of-memory event or timeout is inferred from a passing retry.

## Validation and operational policy

The instrumented pre-fix run passed 20/20 expected controls. An observer around the
original control flow also passed all 20 while retaining nonzero phase output;
its incomplete-fixture compiler errors were expected negative controls, not a
reproduction of the original-input failures. Passing those runs alone did not
resolve the incident. The post-fix regression results and identities are recorded
in the December 5 next-stage receipt after completion.

- Use `npm run fixtures:verify`; inspect the named `fixture-controls-<uuid>.json`
  even when the command exits nonzero. Do not replace a failure with the next pass.
- Expected original/incomplete/behavior-bug/forbidden migration rejections are not
  harness errors. Original, reference and behavior-bug controls must still build
  and pass visible checks; only the reference may pass final migration verification.
- Capture actual phase diagnostics before changing container resources, tests or
  compiler configuration. The new receipt is not a reason to weaken acceptance.
- Preserve runner/source/implementation identity, exit information and available
  resource/container events. Docker event history is finite; absence of a retained
  event cannot rule out historical OOM.
- Keep timed recovery tests serial. No capacity, latency or resource improvement
  is claimed from these correctness checks.

Local CI status remains separate from remote CI: a new local pass cannot make the
public red run green, and publishing the existing local commits remains outside
this authorization.

## December 6 follow-up: current baseline and remaining uncertainty

The two original logs were copied byte-for-byte into the private baseline
investigation directory and their hashes compared with the earlier evidence.
The historical CI console log was downloaded read-only. Its artifact inventory
is empty, and the console explicitly says no `reports/local/` files existed to
upload. There is no hidden failed-phase artifact to recover.

New macOS power-log evidence records Sleep during both original log-capture
windows. The first log spans 22:59:33–23:05:17 UTC on December 5, includes Sleep
at 23:00:26, and finalizes 1.948 seconds after DarkWake at 23:05:16. The retry
spans 00:21:57–00:26:57 UTC on December 6, includes repeated Sleep/DarkWake
transitions, and finalizes 1.960 seconds after its last DarkWake. These are
logfile creation/write times, not independently timestamped container exits.
Host interruption is evidenced and is a plausible contributor; **the precise
Docker/compiler failure mechanism is still unproven**. Do not relabel these
runs as successful or claim a fixed source defect from this correlation.

Docker Desktop backend logs now begin after those incident windows. Reviewed
kernel logs contain no attributable incident diagnostics; completeness was not
established, so absence does not exclude historical OOM or other failures.
No memory/PID/resource setting was increased to obtain a pass.

The new Linux regression runs the unchanged SDK compiler against a UID-1001
input root after dropping to compiler UID 1000. Mode 0700 produces the actual
`EACCES` error; the public-fixture helper's mode 0755 succeeds. The extra
ownership/setup capabilities exist only in this controlled integration test.
Production runner flags, non-root execution and customer directories are unchanged.

Inspection also found a current CI prerequisite defect: fdir-dependent Python
tests require `reposhift-fdir:dev`, but the workflow prepared only Python/Java
profile images. The workflow now prepares fdir before Python tests. This is a
current clean-runner defect, **not the cause of the older CI failure**, whose
code predates those tests. CI additionally creates the report directory and
captures Docker `die`/`oom` events before fixture/integration checks, with a start
timestamp and cleanup trap. A mocked failure control preserved exit 17 and the
lifecycle file, stopped the collector and skipped integration; no remote CI ran.

A suspected Python pytest-root permission issue was rejected experimentally:
`shutil.copytree` already copies the source's 0755 root mode over the initial
0700 destination. The proposed change was removed. Those Python tests are unchanged.

The serial current fixture replay retained all 20 expected controls and lifecycle
events for 46 containers, including all six expected negative-control exit-1
results. No OOM event was recorded during this replay. Sparse resource samples
are diagnostic observations, not true resource peaks or a capacity benchmark.
All generic fixture bytes, runner code/image and execution limits match the
failing audit baseline. Later passing checks do not resolve historical causes.

Current local test/reproduction results and immutable log identities are in
[the baseline receipt](../evidence/2026-12-06-baseline-closure.json). The current
status page separates local reproducibility, historical forensic attribution and
remote CI. Remote run `45157055584` remains failed; the unpublished changes have
no GitHub Actions result. Full incident/remote-CI closure is not claimed.

For local macOS validation, keep the lid open and use `caffeinate -i -s` around
long-running checks. This does not override a closed lid and is not a guarantee
against host interruption. Do not intentionally suspend the host to validate this
baseline. Run Docker/recovery suites serially and retain each named receipt.

## December 6 — published baseline CI confirmation

Following explicit authorization, source commit `6770145` was pushed to GitHub.
[Run 47632639388](https://github.com/rohanshinde24/RepoShift/actions/runs/47632639388)
completed successfully, including dependency setup, all three profile-image
preparations, Python tests, Node checks, fixture/integration validation and artifact
upload. Current remote-baseline validation is complete. Historical failed runs,
lost diagnostics and uncertain causes remain preserved; this success does not
retroactively resolve them. Inference and benchmark campaigns remain held.
See [the immutable CI confirmation](../evidence/2026-12-06-baseline-ci.json).
