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

The `execution-environment-provenance` receipt records whether wheel preparation
was used anywhere in the run and whether it was used in the current attempt.
Recovery preserves that history even when it reuses an already prepared image.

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
is not universal application or dependency compatibility. Broader agent-directed
repair remains open. Narrow deterministic typed repair is implemented for the
registered Retry renames. Model-guided repair success remains unproven. Reviewed
draft publication has been verified on the known repository described below.


## Optional bounded repair

```sh
python -m reposhift.cli execute-plan PLANNING_RUN_ID --repair-limit 2
```

The default `--repair-provider deterministic` selects a registered action without
calling a model. Each round applies `modernize_retry_api` to one owned file using
the existing LibCST Retry transformation. Both supported deprecated identifiers
in that file change atomically; argument values, surrounding code, modes, tests,
dependencies and assets stay protected.

Before candidate execution, semantic diagnostics list all supported legacy
keyword and constant uses across the owned files. They include actual constructor
parameters and class attributes observed in both installed environments. Registered
deprecated aliases are probed directly because they can be absent from `dir()`.
Diagnostics run again after each accepted action. Once no known legacy uses
remain, the complete candidate matrix, original tests, installed policy, wheel
integrity, protected-tree checks and negative controls must pass. An unrelated
candidate failure with no offered repair action stops execution.

Actions bind the file path, source hash and capability hash. Stale, unowned,
extra-field, multi-action and full-source replacement proposals are rejected.
Accepted actions are checkpointed before application and replayed on recovery.
`checkpoint.plannedRecovery.rounds` counts repair attempts; `requests` counts only
model requests. A one-round limit cannot complete a two-file repair.

For optional local model selection:

```sh
python -m reposhift.cli execute-plan PLANNING_RUN_ID \
  --repair-limit 2 --repair-provider ollama
```

Ollama must be running with `REPOSHIFT_OLLAMA_MODEL` installed (default
`qwen2.5:7b`). It may select exactly one offered action. It cannot submit source
code, invented replacement identifiers, test changes or commands. The model name
is frozen at submission; the local server controls its weights. Local model selection and weight reproducibility have not been validated live. The historical
[full-source repair controls](../evidence/2026-12-19-live-planned-validation/README.md)
retain all four failed requests; those results do not measure the new typed path.

`checkpoint.plannedRecovery.calls` records reserved local model requests and their
reported token counts. Missing response usage stays unknown. These separate model
records must be included when reading the legacy coordinator counters, which do
not include planned repair inference. Streaming checks a 60-second monotonic
deadline between chunks; a blocking read can add up to 30 seconds. Completion and
valid final usage are required before accepting a model selection. Ollama runs locally.

Azure selection uses the same typed actions and is explicitly opt-in with
`--repair-provider azure`. Submit the job before starting a worker. A trusted
operator creates a bounded experiment under the existing grant using
`reposhift.spending.typed_repair_identity(run["input"])`, creates a verified
Azure budget in that experiment, and binds the budget to the execution run.
Set `REPOSHIFT_AZURE_BUDGET_ID` and `REPOSHIFT_ALLOW_PAID=1` for that worker.
The budget for a planning run does not authorize repair calls. Azure receives
only offered action paths and semantic findings. The host retains the hashes
and applies the selected action. Azure requests use the canonical
[spending ledger](cumulative-inference.md), including reservations for unknown
usage. The common repair round limit still applies. One controlled fixture run
completed two Azure selections and passed every automated verification gate.
See the [live validation receipt](../evidence/azure-typed-repair.json).

To reproduce the disclosed real coordinator controls, run these serially with
the required Docker images and PostgreSQL available:

```sh
PYTHONPATH=. python scripts/validate_planned_repair.py --case two-round
PYTHONPATH=. python scripts/validate_planned_repair.py --case budget
PYTHONPATH=. python scripts/validate_planned_repair.py --case recovery
```

The synthetic fixture has two factories and an engineered planning input. The
harness restores original owned sources in the initial transformation preview.
It does not mock sandboxes, diagnostics, actions, leases or verification. The
recovery case uses SIGKILL after the first accepted action is committed and waits
for natural lease expiry before starting its replacement. A passed budget control
means the migration correctly ends in `FAILED`; it is not a successful migration.
Reports remain under `reports/local/typed-repair-controls/`. The retained
[real control evidence](../evidence/2026-12-19-typed-repair/README.md) includes the
first failed recovery and the final passing controls.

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
protocol doubles. Live canonical draft delivery is verified on a reused known
repository plan: [reviewed PR](https://github.com/rohanshinde24/reposhift-ci-release-demo/pull/1),
[readback evidence](../evidence/2026-12-19-live-planned-validation/delivery-readback.json).
That migration used zero repair calls. All four separate local repair development
requests failed full verification. They predate typed action selection and do not
establish successful model-guided repair.

An older saved plan may be revalidated with `prepare-plan`. Execution and review
must bind the current implementation; an older execution cannot waive that
binding to publish under changed code. The PR evidence preserves the historical
automated result and includes its separate approved exact-tree review receipt and
actual environment preparation provenance. Explicit delivery submission provides
publication authority separately from review.
