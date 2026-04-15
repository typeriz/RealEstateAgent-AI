# Single-User Mode Simplification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Simplify RealEstateAgent AI into a single-user, single-team product mode without removing `team_id` or other future brokerage-safe data boundaries from the backend.

**Architecture:** Keep all existing team-aware schema and scoping logic in place, but introduce a `single_user_mode` feature flag that collapses the product surface to one default operator account and hides or disables multi-user brokerage features. The backend remains structurally multi-tenant-safe while the frontend and auth flows behave like a personal operator workspace.

**Tech Stack:** FastAPI, SQLAlchemy, Next.js App Router, React, existing product mode helpers, PostgreSQL test DB.

---

## File Map

### Backend config and mode gating
- Modify: `backend/app/core/config.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/api/routes/auth.py`
- Modify: `backend/app/api/routes/team.py`

**Responsibility**
- Introduce and consume `single_user_mode`.
- Disable registration/invite/team management entry points when the flag is on.
- Preserve login/logout and all existing record scoping.

**Acceptance criteria**
- `single_user_mode=True` is the default local/dev behavior.
- `/api/auth/login`, `/api/auth/me`, and `/api/auth/logout` still work.
- `/api/auth/register`, `/api/auth/invites`, `/api/auth/invites/{token}`, and `/api/auth/invites/{token}/accept` are disabled in single-user mode.
- Team-management endpoints return a disabled/not-available response in single-user mode instead of exposing brokerage workflows.

### Backend seed/bootstrap
- Modify: `backend/app/db/seed.py`
- Verify: `backend/tests/conftest.py`

**Responsibility**
- Seed one default team and one default user for single-user mode.
- Keep demo data attached to that default team/user.
- Stop seeding extra team leads/agents in single-user mode.

**Acceptance criteria**
- Fresh local startup yields one default operator account.
- Demo listings, leads, tasks, drafts, and assistant artifacts belong to the same seeded team/user.
- Existing team-scoped queries still resolve correctly against that single seeded team.

### Frontend mode and shell behavior
- Modify: `frontend/lib/productMode.ts`
- Modify: `frontend/components/Navigation.tsx`
- Modify: `frontend/components/auth/AuthProvider.tsx`
- Modify: `frontend/components/auth/AuthShell.tsx`

**Responsibility**
- Add a single-user-aware frontend mode helper.
- Hide brokerage navigation and remove team/admin concepts from the shell.
- Keep auth bootstrap and redirect behavior intact.

**Acceptance criteria**
- Main navigation only shows personal operator surfaces.
- Team-management destinations are hidden in single-user mode.
- Auth shell still redirects unauthenticated users to `/login` and authenticated users away from `/login`.
- No “broker / team lead / agent / team” wording appears in the primary shell when single-user mode is enabled.

### Frontend page-level cleanup
- Modify: `frontend/app/login/page.tsx`
- Modify: `frontend/app/login/page.test.tsx`
- Modify: `frontend/app/invite/[token]/page.tsx`
- Modify: `frontend/app/team/page.tsx`
- Modify: `frontend/app/team/page.test.tsx`
- Modify: `frontend/app/billing/page.tsx`
- Modify: `frontend/app/automation/page.tsx`

**Responsibility**
- Remove signup/invite affordances from the login flow.
- Replace team/invite surfaces with a single-user-mode unavailable state or redirect.
- Strip team-seat / brokerage-specific copy where it is only relevant to the disabled multi-user mode.

**Acceptance criteria**
- Login page only supports signing into the default user flow.
- Invite acceptance page is unreachable or shows a clear disabled state in single-user mode.
- Team page is hidden from nav and shows a disabled/not-available state if hit directly.
- Billing and automation pages avoid brokerage-seat language that no longer applies in single-user mode.

### Tests
- Modify: `backend/tests/test_auth_rbac.py`
- Modify: `frontend/components/auth/AuthShell.test.tsx`
- Modify: `frontend/components/Navigation.test.tsx`
- Modify: `frontend/app/login/page.test.tsx`
- Modify: `frontend/app/team/page.test.tsx`

**Responsibility**
- Update auth and UI tests to branch on single-user mode expectations.
- Keep session bootstrap, redirect, and hidden-route behavior covered.

**Acceptance criteria**
- Backend auth tests assert disabled registration/invite flows in single-user mode.
- Frontend tests assert hidden team navigation and login-only auth UX.
- No test relies on multiple seeded local users when single-user mode is enabled.

---

## Implementation Checklist

### Task 1: Add the single-user mode flag

**Files**
- Modify: `backend/app/core/config.py`
- Modify: `frontend/lib/productMode.ts`

- [ ] Add `single_user_mode: bool = True` to backend settings.
- [ ] Decide whether the frontend reads single-user mode from build-time config or a small API-backed mode payload.
- [ ] Update `frontend/lib/productMode.ts` so product mode can represent the single-user UX rules instead of only `agent` vs `broker`.
- [ ] Keep this change configuration-only; do not disable routes yet.

**Acceptance**
- The app has one authoritative “single-user mode” switch.
- No user-visible behavior changes yet beyond mode plumbing.

### Task 2: Disable multi-user auth flows

**Files**
- Modify: `backend/app/api/routes/auth.py`
- Modify: `frontend/app/login/page.tsx`
- Modify: `frontend/app/invite/[token]/page.tsx`

- [ ] Gate `/register` behind `single_user_mode == False`.
- [ ] Gate invite creation/fetch/accept behind `single_user_mode == False`.
- [ ] Remove registration or team-onboarding affordances from the login page.
- [ ] Replace invite acceptance UI with a disabled-state screen or redirect in single-user mode.

**Acceptance**
- Login remains available.
- Registration and invite flows are disabled end-to-end.

### Task 3: Hide brokerage/team UI

**Files**
- Modify: `frontend/components/Navigation.tsx`
- Modify: `frontend/app/team/page.tsx`
- Modify: `frontend/app/billing/page.tsx`
- Modify: `frontend/app/automation/page.tsx`

- [ ] Remove `team` from visible navigation in single-user mode.
- [ ] Review `billing` and `automation` copy for broker/team-seat language and simplify it.
- [ ] Make direct visits to `/team` render a disabled-state view or redirect.

**Acceptance**
- The visible app feels like a personal operator workspace.
- Team control is not discoverable through normal navigation.

### Task 4: Collapse seed data to one operator

**Files**
- Modify: `backend/app/db/seed.py`
- Verify: `backend/app/main.py`

- [ ] Seed one default team and one default user in single-user mode.
- [ ] Stop creating extra lead/agent/admin users in single-user mode.
- [ ] Keep all demo data attached to the default team and default user where applicable.

**Acceptance**
- Fresh local startup creates one operator account and one coherent dataset.
- Team-aware code still functions because the default team remains present.

### Task 5: Update tests for the new baseline

**Files**
- Modify: `backend/tests/test_auth_rbac.py`
- Modify: `frontend/components/Navigation.test.tsx`
- Modify: `frontend/components/auth/AuthShell.test.tsx`
- Modify: `frontend/app/login/page.test.tsx`
- Modify: `frontend/app/team/page.test.tsx`

- [ ] Rewrite auth expectations around disabled registration/invite behavior.
- [ ] Assert hidden team navigation in single-user mode.
- [ ] Assert login remains the only public auth path.
- [ ] Assert direct `/team` access does not expose brokerage controls.

**Acceptance**
- Tests describe the simplified product surface instead of the legacy multi-user broker flow.

---

## Verification Checklist

- Backend auth smoke:
  - `pytest backend/tests/test_auth_rbac.py -q`
- Frontend auth/navigation smoke:
  - `npm test -- --runInBand components/auth/AuthShell.test.tsx components/Navigation.test.tsx app/login/page.test.tsx app/team/page.test.tsx`
- Manual smoke:
  - Login works.
  - No registration/signup path is visible.
  - No invite/team workflow is reachable in normal UI.
  - The app still loads dashboard, command center, leads, tasks, calendar, mail, downloads, finance, workspace.

---

## Non-Goals

- Do not remove `team_id` from models, queries, or migrations.
- Do not delete brokerage codepaths permanently.
- Do not re-architect RBAC; only hide/disable unused surfaces under the single-user flag.
- Do not broaden this change into assistant or data-layer refactors unrelated to mode simplification.
