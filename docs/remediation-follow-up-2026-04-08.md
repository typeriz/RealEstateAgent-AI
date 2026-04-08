# Remediation Follow-Up: 2026-04-08

This pass focused on production-safe fixes for active security and tenant-isolation issues. The items below were intentionally deferred because a safe fix requires broader storage or runtime changes than fit this remediation pass.

## Deferred

### P2. Automation state storage migration

Current risk:
- `backend/app/db/automation_preferences.py`
- `backend/app/db/automation_runtime.py`
- `backend/app/db/automation_log.py`

These modules still persist shared JSON files on local disk. That leaves environment-wide mutable state outside PostgreSQL, which is a poor fit for multi-process or multi-instance deployment.

Why deferred:
- Moving only one of the files would leave split-brain behavior between DB-backed lead state and file-backed worker/preferences/log state.
- A safe fix needs a coordinated migration plan, data model, and startup backfill.

Recommended follow-up:
- Move automation preferences, worker runtime state, and automation event log to PostgreSQL tables.
- Add explicit scoping by `team_id` where the state is tenant-owned.
- Gate rollout with a one-time migration/backfill and compatibility reads during transition.

### P2. Worker-in-process replacement

Current risk:
- `backend/app/services/automation_worker.py`

The automation worker still runs in-process inside the API application lifecycle. That is acceptable for local development, but it is not a strong production isolation boundary.

Why deferred:
- Replacing it safely means introducing a separate worker process or scheduler contract, deployment wiring, health reporting, and idempotency expectations for repeated cycles.
- A partial swap would be riskier than the current explicit behavior.

Recommended follow-up:
- Move automation execution to a dedicated worker process.
- Trigger runs through a queue or scheduled job rather than FastAPI startup.
- Keep API endpoints read/write only for state, approvals, and manual run requests.

### P2. Frontend auth storage hardening

Current risk:
- `frontend/components/auth/AuthProvider.tsx`
- `frontend/lib/api.ts`

The frontend still uses bearer tokens stored in `localStorage`. This pass fixed public-route handling and removed prefilled credentials, but it did not replace the auth transport.

Why deferred:
- A full migration to secure cookie-backed sessions requires backend session-cookie issuance, CSRF strategy review, logout/session rotation updates, and coordinated frontend request handling.

Recommended follow-up:
- Move from `localStorage` bearer tokens to `HttpOnly` secure cookies.
- Add an actual CSRF strategy only after cookie auth is introduced.
- Rotate and revoke sessions server-side with explicit cookie clearing semantics.
