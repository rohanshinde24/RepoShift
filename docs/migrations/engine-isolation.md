# M1b: execution engine isolation

Completed locally December 2, 2026. This is a durable compatibility boundary between the updated Python and legacy TypeScript engines, not database authorization against an administrator or an arbitrary old binary.

## Storage and ownership contract

| Engine | Default PostgreSQL schema | Durable identity |
| --- | --- | --- |
| Supported Python workflow | `reposhift_python_v1` | `engine=python`, `protocol_version=1` |
| Legacy TypeScript workflow | `reposhift_legacy_ts_v1` | `engine=typescript-legacy`, `protocol_version=1` |

Each store supplies its own schema when the connection does not explicitly set PostgreSQL `search_path`. Explicit connection scopes remain supported for isolated tests/deployments. Tests intentionally put both engines in the same schema to prove the row ownership guard independently of default physical separation.

New submissions stamp identity in database-owned columns, outside the repository/request payload and checkpoint. Run and task claims match both values in the database, including explicit-ID and expired-lease claims. Heartbeats, state/checkpoint/artifact writes, enqueue/completion, cancellation and model accounting mutations enforce compatible ownership. A foreign request cannot adopt an identical idempotency key. Read-only status/history access within an explicitly shared namespace remains available to the operator; this is not a multi-tenant access-control boundary.

Execution checks both the supplied job and its persisted identity before making a work directory, spawning workers, fetching source, or publishing. Untagged records, other engines, and future protocol versions are not automatically adopted. Live compatibility predicates are enforced even when an in-memory execution envelope is forged. Protocol versions describe durable execution/checkpoint compatibility; they are separate from per-run implementation/profile hashes.

## Legacy publication retirement

The legacy engine can still run its local development workflows in its own namespace. It cannot schedule PR delivery: submission rejects `publish=true`, resumed publication attempts fail, and the legacy publisher rejects before network access. Its former subset/default-branch publisher was removed. The supported Python publisher continues to enforce immutable base/full-tree identities and reconcile ambiguous responses; its existing publication/recovery tests remain intact.

## Upgrade and historical data

1. Stop old APIs, coordinators and task workers before upgrading. Do not point an old executable at either new schema. A process with direct database privileges can bypass application predicates, so namespaces and row guards do not replace this deployment requirement or separate database roles.
2. Preserve the database/volumes and failed-run artifacts. Start the updated Python service/worker; initialization creates its default schema and adds nullable identity columns in the selected namespace. Start the updated legacy tools separately only if needed.
3. Historical records in `public` remain there. Default CLI status commands now inspect the selected engine namespace, so an old ID may not appear. Inspect historical runs/artifacts/events/outbox through an explicitly scoped read-only database session rather than restarting an old worker against new storage.
4. Schema upgrades never backfill an unknown engine/version. In a selected old namespace the new columns remain NULL; old checkpoints, inputs, fences and intent are retained. Both engines refuse to claim those records. Tests cover initializing either engine first.
5. Resume only with a known compatible identity and engine. There is no automatic adoption/convert command. Any future conversion must explicitly validate the original execution format, source/profile, accepted patches and outstanding external effects. Never relabel a row just to make it claimable.
6. If historical publication may already have reached GitHub, reconcile its branch/PR/outbox before creating a replacement request. A fresh job is not a safe retry of an ambiguous external effect.

## Verification

`python_tests/test_engine_isolation.py` uses the actual Python store and a separate compiled Node client (`tests/helpers/engine-client.ts`) against real PostgreSQL. Thirteen tests cover:

- Shared-schema polling and explicit foreign IDs, lease expiry and compatible replacement.
- Untagged/unknown/future identities and unchanged retained history.
- Same-key idempotency conflicts without foreign adoption.
- Foreign task claims, heartbeats, writes, completion, cancellation and usage accounting.
- Forged in-memory envelopes rejected against persisted identity before execution effects.
- Concurrent claimants: six clients per engine competing for four jobs per engine, with no duplicate or foreign accepted claim in that schedule.
- Distinct physical default namespaces, upgrade order, legacy publication submission/resume rejection and API cancellation refusal.

Node unit verification asserts the retired publisher makes zero remote requests. Full Python, Node unit/integration, build/lint/format checks and the canonical fdir reference run passed. See [M1b evidence](../evidence/2026-12-02-m1b.json). These are regression/recovery checks, not a throughput benchmark or a claim of production exactly-once execution.
