# Bounded Azure M1c delivery

Status: December 6, 2026 (UTC). The newly authorized Azure M1c retry completed
and delivered [verified draft PR #2](https://github.com/rohanshinde24/reposhift-fdir-demo/pull/2).
It used two model calls, zero repairs, $0.003204 calculated cost and zero unknown
usage. Automated verification reached manual review in 33.042 seconds; the run
reached COMPLETE in 109.434 seconds including manual review and publication.
These are observations from one delivery, not benchmark results.

The first paid attempt failed after one call at $0.001598 and is preserved in
[its original receipt](../evidence/2026-12-06-m1c-azure-usd1.json). The latest
attempt used a separate authorization; all eleven earlier attempt rows are
unchanged. See [successful delivery evidence](../evidence/2026-12-06-m1c-azure-retry-delivery.json).

Each consumed authorization covered exactly one migration attempt, at most four
calls, 900 seconds and $1 USD, retaining the 100,000-token ceiling and 60-second
Azure request timeout. Both are consumed. The [new cumulative directive](../directives/2026-12-06-autonomous-core.md)
authorizes future work separately; old costs are excluded from its $10 allowance.
See [current enforcement](cumulative-inference.md). Historical deployment/pricing
below is evidence from that delivery, not a substitute for live price validation.

## Deployment and verified prices

- Resource group: `rg-reposhift-m1c`; OpenAI account: `reposhift-m1c-rs24`.
- Region: Sweden Central (allowed by the student subscription's region policy).
- Deployment: `reposhift-coder`; model: `gpt-4.1-mini`, version `2025-04-14`.
- Type: `GlobalStandard`, capacity 50 (TPM quota units, not provisioned throughput).
- Automatic version upgrades disabled. No VM, hosted database or PTU created.
- USD per million tokens: input **$0.40**, cached input **$0.10**, output **$1.60**.
  The actual Azure Retail API units are **1K**, at $0.0004/$0.0001/$0.0016.
  Meters became effective April 1, 2025 and were verified December 6, 2026 (UTC).
- Input meter: `6ee3bd5d-85f1-543b-b478-ec44c7825072`.
- Cached meter: `08e3ffd8-ddc6-5e6e-995a-ffd248d32fa1`.
- Output meter: `b988c77d-78c1-5d70-8dfa-4e841f490ff8`.

Model selection follows the subscription's quotas: GPT-5 families had zero
quota; o4-mini was retired. GPT-4.1-mini was available with a pinned version.
This is a delivery attempt, not evidence of comparative model quality.

Prices are checked against [Azure Retail Prices](https://learn.microsoft.com/rest/api/cost-management/retail-prices/azure-retail-prices)
and the deployment identity is rechecked before every request. Global Standard
is [pay per token](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/deployment-types).
Azure student credit is not a substitute for the application spending limit.

## Application enforcement

`azure_budget.py` validates a frozen, expiring price/deployment policy. The
store binds one durable authorization to one run, and locks that authorization
while reserving each call. Reserving cannot exceed four calls or 1,000,000
micro-USD, including unresolved calls. No SDK or HTTP automatic retry is used.
Legacy-engine Azure inference is disabled to prevent an unaccounted route.

Each call reserves **431,831 micro-USD ($0.431831)**: the model's entire
1,047,576-token context charged at the greater input rate, plus all 8,000
configured completion tokens at output rate. This intentionally overstates
input, including complete prompts/tool schemas and server framing; financial
safety does not rely on estimating that framing. Output includes any billable
reasoning. Actual valid usage reconciles the reservation using integer amounts
rounded up per call; unknown or invalid usage retains the full reservation.
Two unknown calls consume $0.863662 and block a third. Four known small calls
can fit because each completed reservation reconciles to its actual cost.

Separately, serialized complete-request bytes plus framing headroom provide a
conservative reservation for the existing 100K run-token guard. Model identity,
usage types, cache counts and output ceilings are validated before refunding
unused reservations. A failed proposal still costs a call and its known usage.

Azure's [strict schema subset](https://learn.microsoft.com/azure/foundry/openai/how-to/structured-outputs)
does not support maxLength/maxItems. Only the provider's transmitted schema
omits those keywords; the host adapter and acceptance checks remain unchanged.

## Credentials and delivery

Azure CLI authentication supplies a management token and retrieves the resource
key in memory. No key, bearer token or GitHub token belongs in stored policy,
logs, captured headers, source or evidence. Request capture records only the
model request body and response, never authentication headers or management
credential responses. Local evidence uses private ignored directories.

Keep RepoShift, PostgreSQL and Docker verification local. Preserve all ten prior
attempt records. Freeze implementation and profile hashes before execution.
The fixed fdir profile, scoped functions, protected files, 103 upstream tests,
independent filesystem and throwing-visitor controls remain required.

A passing Azure migration stops at PUBLISH for manual code review. Only an
approval bound to run ID, exact target Git tree, implementation hash and profile
hash permits publication. The publisher must independently confirm the remote
tree and draft PR in `rohanshinde24/reposhift-fdir-demo`. No RepoShift source
push is authorized. Failure or a limit ends this authorization's only attempt;
retain its proposals, repairs, usage, reservations, cost and verification.

## Validation

The targeted offline suite passed 34 tests, including a mocked Azure transport
through actual fdir verification to the manual-review hold. That control uses
an explicitly labeled test oracle and is not an autonomous model result.
The Python suite passed 237 tests; Node unit tests passed 66 and integration
checks passed 20. Legacy Azure integration expectations were changed to assert
zero requests across worker replacement and the full legacy workflow. The
canonical mocked Azure control supplies positive delivery coverage. All 20 fixture controls passed. After retaining the stricter 60-second Azure
timeout, the 71 affected Azure/provider/scoped tests passed on the final frozen
configuration, including fdir verification to manual review. The full Python
suite preceded this final timeout-only restriction and legacy test expectation
updates; application runtime behavior otherwise remained the same. The actual
attempt outcome is recorded separately.

## Preserved first-attempt blocker and offline fix

Azure returned a complete named tool call with `finish_reason: stop`; the
provider at that attempt required `tool_calls` and rejected it before inspecting the edit.
Independently replaying the raw proposed edit through the scoped adapter also
failed: it contained a complete `const` declaration, where the contract requires
only a function expression. Newlines were encoded correctly. No patch was
integrated and no candidate verification ran. The original baseline passed all
103 tests. This does not establish that the proposed migration behavior was
correct or incorrect, or that model capacity alone caused the failure.

A subsequent exact-request review corrected the initial prompt diagnosis: the
outgoing request had already replaced the full-file output sentence with
function-expression instructions. The historical receipt's `promptConflict`
field is inaccurate on that point and remains preserved with the original
attempt. The remaining prompt ambiguity was an import-changing option despite
imports being read-only in scoped mode, plus an insufficiently explicit
expression/declaration distinction.

The initial provider failure also bypassed the compiler-driven repair loop.
The [offline completion fix](azure-scoped-response-offline.md) now handles the
saved completed envelope, keeps raw declarations rejected, and aligns scoped
instructions across providers. No inference retry was launched and remaining
dollars do not authorize another attempt. All eleven attempt records remain
unchanged by the offline fix.
