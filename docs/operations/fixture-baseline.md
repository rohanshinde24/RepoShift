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
