# Offline execution of runtime-generated Retry plans

This experimental path connects a saved host-valid runtime plan to the canonical
coordinator. It accepts a planning run ID, not a repository-specific profile,
source-file list, expected policy, dependency lock or test adapter.

## Run and inspect

```sh
python -m reposhift.cli prepare-plan PLANNING_RUN_ID
python -m reposhift.cli execute-plan PLANNING_RUN_ID --acquire-wheels
python -m reposhift.cli worker --once
python -m reposhift.cli status EXECUTION_RUN_ID
```

`execute-plan` submits a separate `planned-execution` run to the existing Python
coordinator. A normal worker claims queued runs in order; `--once` is not a selector
for the newly submitted run. The original planning trajectory remains unchanged.
Execution makes no inference calls and grants no publication authority. Existing
planning inference authorizations and cumulative spending are not reset or reused
to authorize more model requests.

The host revalidates the parent's source, receipts, capability and exact patch.
It derives requirements from supported literal metadata, discovers test files and
finds zero-argument, return-only factories containing every owned Retry API usage.
It copies the full bounded input, including binary assets and safe hidden metadata,
to original/candidate directories. VCS internals are excluded; symlinks, hardlinks,
credential-sensitive paths and inputs exceeding resource limits are rejected.

## Environment preparation

An existing reviewed image may satisfy the environment. `--acquire-wheels` also
permits data-only dependency acquisition when that cache is absent or incomplete.
Without that flag an unavailable dependency environment fails explicitly.

Acquisition uses a separate non-root, constrained container with no target source,
host credentials or Docker socket. A trusted pip shim permits only HTTPS requests
to `pypi.org` and `files.pythonhosted.org`, bounds requests and streamed bytes,
disables retries, and requires binary wheels. URLs, extras and markers in direct
input declarations are unsupported; transitive direct URLs are rejected. No source
distribution builds or dependency imports occur during acquisition.

Wheel names, versions and SHA-256 hashes are frozen before a separate
network-disabled, hash-enforced image build. Both environments use Python 3.11.18
and Requests 2.31.0, with urllib3 1.26.18 and 2.2.3 respectively. Verification tools
have fixed versions; other dependencies resolve from the original/candidate
declarations. Non-urllib3 acquired distributions must be identical across the
matrix. This is a reproducible resolved baseline, not a claim to have reconstructed
the repository's historical developer environment.

## Verification and external review

Target code runs only in non-root, network-disabled containers with a read-only
root filesystem, bounded writable temporary storage, resource limits and no
capabilities. The coordinator retains its deadline, lease, cancellation and engine
ownership checks. Interrupted execution is preserved and requires inspection;
automatic replay and model repair are disabled for this path.

Required checks include:

- Passing untouched baseline build and original tests, without skips.
- Identical original test identities passing on the candidate in both environments.
- Built wheel membership, protected payload and metadata integrity; installed owned
  sources must equal the canonical patch.
- Installed application factories returning Retry objects with equivalent observed
  policy fields, method/status decisions, retry counts, exhaustion and backoff.
- Original-source/new-library negative control: original tests must still pass,
  then independent policy construction must fail on a removed Retry API.
- Wrong-method checker control: original tests pass, but perturbing the returned
  policy object must produce a detectable independent policy difference. This is
  a checker control, not an application-source mutation experiment.
- Full original and protected candidate trees remain unchanged during checks.

An execution run reaching `COMPLETE` means automated checks passed. Its verification
receipt remains unapproved until external review of the exact candidate tree:

```sh
python -m reposhift.cli review-execution EXECUTION_RUN_ID \
  --candidate-tree HASH_FROM_EXECUTION_VERIFICATION \
  --reviewer 'actual reviewer attribution'
```

Only record this after reviewing the actual diff and evidence. The command checks
the original/candidate trees and required gates again, records the external
intervention separately, and cannot waive a failed check. It does not publish a PR.

## Supported scope

This path supports the existing registered direct-import Retry adapters when all
owned API occurrences are inside discoverable zero-argument return-only factories
and the project can build a wheel with the fixed tool environment. Retry totals
must be bounded integers from 0 through 20. Original tests must run through ordinary
pytest discovery without undeclared test dependencies or special preparation.

Class constructors, factories requiring arguments, module-level policy objects,
namespace packages, custom test adapters, arbitrary build environments, private
indexes and network-dependent tests are unsupported. Failure does not authorize
an assistant to supply a repository-specific workaround. Observed Retry behavior
is not universal application or dependency compatibility. General agent-directed
repair and publication of runtime-planned migrations remain open.
