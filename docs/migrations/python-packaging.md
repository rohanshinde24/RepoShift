# M1d Python delivery: explicit PEP 517 bootstrap

Status December 2, 2026: implemented, locally verified, and delivered as a
[draft PR in the approved fork](https://github.com/rohanshinde24/reposhift-itsdangerous-demo/pull/1).
This is one historical-release packaging demonstration. Current upstream has later
packaging changes; this does not claim current maintainer demand or acceptance,
general Python source migration, or model synthesis. Java M1d remains open.

## Frozen input and reviewed scope

- Repository: `pallets/itsdangerous`, release `2.1.2`, BSD-3-Clause (`LICENSE.rst`).
- Commit: `49d263f60b6f78df8924be51262eeb5216ab1468`.
- Original tree: `58c031b558069fafb41f8f85abaa311f4c6fe735`.
- Verified and remote tree: `f880e05dd85977d05a094de538a2e2309409a6b8`.
- Delivered head: `44fe53d90b18e87bb447908dbc5d588dbe56b9b2`.
- Allowed edit: add only root `pyproject.toml` (mode 100644).

The original release uses setup.cfg and a small setup.py shim with implicit backend
discovery. The deterministic rule validates that exact supported configuration shape
without importing setup.py, then adds:

```toml
[build-system]
requires = ["setuptools>=40.8.0", "wheel"]
build-backend = "setuptools.build_meta"
```

Original source, metadata, version, license, tests, warning policy, dependency lock
and CI are protected. Declared Python >=3.7 support is unchanged; runtime validation
covers Python 3.11 only. The already-applied timestamp cleanup proposal was rejected.
The [selection receipt](../evidence/2026-12-02-m1d-selection.json) records other candidates
and why they were not forced into unsuitable changes.

## Environment and execution

The original `requirements/tests.txt` and `filterwarnings=error` remain unchanged.
The baseline and migrated tree each compile and pass **297 tests with zero
failures, errors or skips**. Separate test/build images avoid upgrading the old test
lock to accommodate modern packaging tools. Preparation removes an unused ambient
wheel package from the test image; `pip check` passes in both environments.

The builder uses artifact-hashed setuptools 84.2.1, wheel 0.48.0, build 1.6.1,
pyproject-hooks 1.3.3 and packaging 26.3. Base image and phase-specific resolved
image digests are recorded in the profile and delivery receipt. These current tools
were validated on Python 3.11, not every interpreter in the original support range.
The historical test lock lacks artifact hashes; there is no complete vulnerability
or supply-chain certification.

Preparation needs network access for pinned source, image and dependency inputs.
Execution checks run offline and non-root on disposable scratch copies of read-only
input, with resource limits and no mounted host credentials. The trusted profile
uses the canonical Python coordinator, not a second execution loop. Its configuration
planner records static evidence and absent-target preconditions, not a Python symbol
graph. Explicit new-file permissions pass through shared containment, ownership,
absence, no-follow/exclusive creation, snapshot and checkpoint-replay checks.

## Exit criteria and observed results

| Criterion | Result |
| --- | --- |
| Untouched source baseline | Compilation, all 297 original tests, wheel and sdist builds passed |
| Constrained native transformation | One deterministic accepted patch; zero model requests/tokens or repairs |
| Protected files | Full diff is exactly one added pyproject.toml; original files unchanged |
| Distribution parity | All 13 wheel fingerprints excluding RECORD match, including metadata; sdist permits only new manifest and generated SOURCES bookkeeping |
| Independent installed artifact | Built wheel installed offline; module/license/type-marker bytes, metadata, RECORD membership/digests, signing, wrong-key and expiry behavior checked |
| False-success controls | Visible process exit zero without completed test report rejected; independent exit zero without completion receipt rejected |
| Recovery | Real coordinator termination and replacement restores accepted added file without duplicate accepted task IDs |
| Reviewed delivery | Open draft in authorized fork; remote base/head/parent/full tree and one-file diff independently read back and matched |

The installed-artifact verifier shares container user/kernel boundaries with code;
these checks are not a hostile-code isolation guarantee. Remote CI and upstream
acceptance are not claimed.

## Reproduction and retained attempts

```sh
PYTHONPATH=. python scripts/prepare_repository.py itsdangerous-pep517
docker compose up -d --wait
python -m reposhift.cli demo itsdangerous-pep517 deterministic
```

For explicitly authorized delivery, configure `GITHUB_TOKEN` and
`REPOSHIFT_GITHUB_REPOSITORY` outside the checkout input and add `--publish`.
Source is pinned by the profile. Custom free-form goals are rejected for this
fixed deterministic rule.

First preparation failed dependency consistency because an ambient wheel package
conflicted with the historical test lock. Separate environments fixed that without
changing the lock. First migration run `9ac48864-f90e-4c8e-8700-e682dd47d1c7`
failed an evaluator string comparison: `>=3.7` and `>= 3.7` were equivalent but
spelled differently. Tests and package parity had passed. The checker now uses the
domain parser, with regression cases rejecting changed support policies; profile
version was bumped from 1 to 2 before rerun. No generated patch or upstream test
changed. This is a recorded evaluator correction, not a retroactive successful run.

Local run `f26b772b-44d5-4194-9c66-1629e098b959` and publication run
`ab11122d-8326-42fa-9968-3553c89ea253` completed under profile 2. All three generated
patch checkpoints are identical. Raw attempts remain under `reports/local/`.
Portable evidence: [attempt and regression ledger](../evidence/2026-12-02-m1d.json),
[delivery identities](../evidence/itsdangerous-delivery.json),
[reviewed diff](../evidence/itsdangerous-pep517.patch),
[original test baseline](../evidence/m1d-itsdangerous-baseline.json), and
[distribution baseline](../evidence/m1d-itsdangerous-distribution-baseline.json).

Final RepoShift regression: 105 Python tests (one existing dependency warning),
18 Node unit and 20 integration tests, plus build/lint/format checks passed.
This is validation scope within one repository, not a benchmark or performance result.
