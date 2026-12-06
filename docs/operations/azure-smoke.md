# Azure smoke-test preparation

Historical preparation note. The current enforced setup and consumed single-attempt
authorization are documented in [bounded Azure M1c delivery](azure-m1c-readiness.md).
Do not use this note to make a separate paid probe or bypass the durable budget.

Status: December 2, 2026. **Authorized cloud spend: $0. No live call is authorized.**
Local Ollama delivery remains the immediate path. This document describes the
existing adapter and an explicit gate for a later controlled Azure check; it does
not declare that gate complete.

## Configure locally

The adapter reads these environment variables in the worker process:

- `AZURE_OPENAI_ENDPOINT`: HTTPS resource root, without `/openai`, an API path,
  query, fragment or embedded credentials. The adapter appends
  `/openai/v1/chat/completions`.
- `AZURE_OPENAI_DEPLOYMENT`: the deployment name, not an assumed model name.
- `AZURE_OPENAI_API_KEY`: configure privately in the local process environment.
- `REPOSHIFT_ALLOW_PAID=0`: retain the hold throughout preparation.

The project does not automatically load `.env`. Do not paste keys into chat,
commit them, or include them in smoke-test evidence. No GitHub credential is
needed to test a provider response.

From the intended worker environment, this offline check prints only booleans:

```sh
python - <<'PY'
import json
import os
from urllib.parse import urlsplit

endpoint = urlsplit(os.getenv("AZURE_OPENAI_ENDPOINT", ""))
deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "")
checks = {
    "httpsResourceRoot": bool(
        endpoint.scheme == "https" and endpoint.hostname
        and not endpoint.username and not endpoint.password
        and endpoint.path in ("", "/") and not endpoint.query and not endpoint.fragment
        and "YOUR-" not in endpoint.netloc
    ),
    "deploymentPresent": bool(deployment and "YOUR-" not in deployment),
    "keyPresent": bool(os.getenv("AZURE_OPENAI_API_KEY")),
    "paidCallsDisabled": os.getenv("REPOSHIFT_ALLOW_PAID", "0") == "0",
}
print(json.dumps({"configuration": checks, "liveTestAuthorized": False}, indent=2))
raise SystemExit(0 if all(checks.values()) else 1)
PY
```

Passing this check establishes only local configuration shape. It cannot validate
credentials, deployment availability, model identity, strict tool support, returned
usage or actual pricing. Existing Azure tests check paid opt-in and rate-limit
accounting using HTTP doubles; those are not live results.

## Proposed controlled test and spending limit

Proposal for approval later: **one request, no automatic retries, maximum total
spend $1.00 USD**, using a named deployment with frozen model/version and approved
input/output prices. This is a proposal, not authorization or an enforced cap.
Use a small fixed synthetic patch request to check the provider protocol; a passed
smoke test would not establish fdir delivery or constitute a benchmark campaign.

Before requesting approval, implement and test the application-side dollar
reservation for all billable tokens, including ambiguous requests, and prove the
request cannot exceed the approved ceiling. Freeze prices, request/output limits
and configuration in the authorization record. Exhausted or unknown reservations
must prevent another request. The current adapter has up to four attempts and
request/token limits, **not a dollar ceiling**; do not enable it as this smoke test.

After explicit approval and that implementation, retain the sanitized request
configuration, model identity, request ID, usage, reserved/actual cost and every
failure. Leave paid inference disabled afterward. No credentials, paid requests,
remote availability or billing claims have been verified during this preparation.
