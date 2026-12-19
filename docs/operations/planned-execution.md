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
Execution defaults to zero repair calls and grants no publication authority.
`--repair-limit 1` or `--repair-limit 2` explicitly permits that many local Ollama
repair requests. Paid planning authorizations never authorize these calls. Existing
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
ownership checks. Interrupted execution revalidates the plan, full source, contract and implementation,
then reconstructs disposable trees and repeats all checks. There are at most three
coordinator claims within the existing run deadline. The saved immutable image
must still be available; recovery cannot substitute a changed cache tag.
Accepted source repairs are checkpointed before application and replayed without
a second inference request. Interrupted requests consume their reserved repair slot.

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
is not universal application or dependency compatibility. Broader agent-directed repair remains open. The narrow local repair and reviewed
draft publication paths below are implemented, with live validation still pending.


## Optional bounded repair

```sh
python -m reposhift.cli execute-plan PLANNING_RUN_ID --repair-limit 2
```

Ollama must be running locally with `REPOSHIFT_OLLAMA_MODEL` installed (default
`qwen2.5:7b`). The model name is frozen at submission; the local server controls
which weights that name resolves to. Live model repair effectiveness and model
weight reproducibility have not been established for this path.

Only a failed candidate sandbox or installed Retry policy comparison can request
repair. A failed original baseline, environment, wheel-integrity or negative-control
check stops execution. A repair may replace existing owned Python sources only;
dependencies, tests, assets and modes stay protected. Each accepted repair reruns
both candidate environments. Repeated candidate hashes stop the loop. All original
verification and negative-control gates still apply.

`checkpoint.plannedRecovery.calls` records each reserved local repair request and
its reported input/output token counts. A missing response leaves usage unknown.
These separate repair records must be included when interpreting the legacy
coordinator's model counters, which do not include planned repair requests.
Requests have bounded input/output bytes, generation length and time. Local calls
incur no Azure API charges.

## Reviewed draft publication

After automated verification, inspect the exact candidate and record its review:

```sh
python -m reposhift.cli review-execution EXECUTION_RUN_ID \
  --candidate-tree CANDIDATE_TREE_HASH --reviewer YOUR_NAME
python -m reposhift.cli publish-execution EXECUTION_RUN_ID \
  --repository OWNER/FORK --upstream UPSTREAM/REPOSITORY --base-commit FULL_SHA
python -m reposhift.cli worker --once
```

Set `GITHUB_TOKEN` and `REPOSHIFT_GITHUB_REPOSITORY=OWNER/FORK` before processing
publication. Publication is a separate idempotent run; it revalidates the completed
execution, review implementation and full original/candidate trees. GitHub must
confirm the target's fork parent and pinned base tree. Only the exact verified
Git tree is published as a draft against a pinned base branch. A lost response is
reconciled against the existing branch and PR on reclamation, with at most three
claims. A moved base, changed head or closed/non-draft PR is rejected.

The implementation is covered by PostgreSQL workflow tests and GitHub/model
protocol doubles. This path has not yet demonstrated live model repair or live
planned-execution PR publication. Previously demonstrated profile deliveries are
separate evidence. Runs from an older implementation require fresh planning and
execution; implementation binding cannot be waived to reuse their review.
