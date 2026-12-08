# Cumulative inference authorization

Paid inference requires an explicit operator authorization and a durable cumulative
ledger. The current bounded workflow supports a $10 parent ceiling and at most
$1, four model calls, and 900 seconds per experiment. Those limits do not authorize
spending by themselves. Reuse the authorized parent across milestones and process
restarts; never create a new allowance to bypass an exhausted one.

## Canonical enforcement

`reposhift.spending` extends the existing PostgreSQL model-call ledger, not a
separate queue or execution engine. A parent is unique by authorization key and
directive SHA-256. Repeating identical creation returns the same identifier;
changing the cap or reusing the directive under a new key is rejected. Trusted
host code owns authorization creation. Agents have no grant-creation tool or
unrestricted database credentials. A database administrator could change data;
this is application enforcement, not a tamper-proof billing boundary.

Each named experiment records its hypothesis, pinned input metadata and at most
$1, four calls and 900 seconds. Multiple trials share those limits. Do not split
or rename failed work to replenish limits. Create a new experiment only after
reviewing its predecessor and recording an evidence-backed change. Input metadata
is an evidence record; explicit run binding is the dispatch authorization.

Host setup uses `create_grant(store, key, directive_sha256)`, then
`create_experiment(store, grant_id, key, hypothesis, input_identity)`. Use the
persisted parent identifier from the authorization receipt, never a new parent
for a milestone or process restart. Submit the intended run before dispatch:

- Azure: call `Store.create_azure_budget(key, verified_policy, experiment_id)`,
  then `Store.bind_azure_budget(budget_id, run_id)`. Set
  `REPOSHIFT_AZURE_BUDGET_ID` and explicitly enable `REPOSHIFT_ALLOW_PAID=1` only
  for that authorized dispatch. The frozen policy is still deployment-specific;
  a budget identifier is not permission to choose any model.
- Local Ollama: call `Store.bind_inference_experiment(experiment_id, run_id)` and
  set `REPOSHIFT_INFERENCE_EXPERIMENT_ID` before initial execution. Its immutable
  checkpoint retains the identifier on resume. Free/local calls consume call
  slots, while their dollar reservation is zero.

The existing CLI can submit and operate the run; authorization setup currently
uses these trusted Python APIs. The canonical workflow rejects environment-selected
budgets that are not already bound to the intended run. Historical standalone
Azure budgets remain readable but cannot be reactivated. Old run and model-call
rows are not reassigned into this allowance. The isolated TypeScript legacy
local-model path is outside canonical experiment accounting; use the canonical Python
engine for every new experiment. Legacy Azure dispatch remains disabled.

A reservation holds the run, grant and experiment row locks, then the Azure
budget lock where applicable. READ COMMITTED transactions count settled charges
and full unresolved reservations across all children before inserting a call.
The same transaction commits the reservation and model-call row. Independent
processes therefore share one ceiling. A committed reservation without a
response survives process loss at its full reserved amount. A rolled-back reservation
cannot dispatch. Failed/ambiguous/invalid-usage Azure requests retain their
entire reservation. Verified usage releases only the unused difference; identical
reconciliation is idempotent and conflicting reconciliation is rejected.
Reservations and refunds serialize through the same grant lock.

Azure retains its existing verified full-context financial bound, uncached-input
pricing, completion/reasoning ceiling, integer micro-USD rounding, expiring price
policy and live identity/price checks. No SDK or automatic transport retries are
introduced. The 100,000-token run limit and existing stricter provider/run limits
remain. Arbitrary provider/model pricing is unsupported, rather than guessed.

## Clocks, cancellation and recovery

The experiment starts at its earliest bound run's database creation time. Binding
a later trial or restarting a process cannot move that timestamp forward;
binding an older run can only shorten the remaining allowance. Reservations use
the database clock after taking locks. The coordinator uses the lesser of the
canonical run deadline and shared experiment deadline. Outbound dispatch rechecks
run/task fences, cancellation, active reservation, leases and remaining time.
HTTP inactivity timeouts are clamped to that remaining allowance; coordinator
worker termination enforces the overall deadline, with bounded process cleanup.
There is an unavoidable small race between the last ownership check and network
send: an already sent call can finish remotely after cancellation or local worker
termination. Its full reservation remains until valid usage is reconciled.

## Evidence and limits

`python_tests/test_spending.py` covers parent/child multiprocess contention,
pending reservations after restart, unknown usage, immutable reconciliation,
capacity released once, four-call counting including free/rejected calls,
immutable bindings, expired shared clocks and historical-budget preservation.
`test_budget_dispatch.py` covers dispatch ownership and prevention of accidental
queue adoption. Existing Azure provider tests cover malformed/ambiguous usage,
failed requests and no automatic model retry. Test transports are offline oracles;
these tests establish accounting behavior, not a new live model result.

Keep authorization records, credentials, and run reports in local ignored storage.
Accounting tests establish enforcement behavior, not migration success or performance.
