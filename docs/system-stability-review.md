# System Stability Review

Date: 2026-03-27

## Goal

This pass focused on validating and hardening the existing `realestateagent-ai` system before adding new scope.

The objectives were:

- verify major frontend and backend features end to end
- catch silent failures and stale schema assumptions
- tighten assistant orchestration and approval flows
- confirm key UI renderers match backend payloads
- improve runtime trustworthiness, test stability, and build health

## Architecture Snapshot

### Frontend

- Next.js app-router application in `frontend/app`
- major surfaces:
  - `/command-center`
  - `/leads`
  - `/finance`
  - `/downloads`
  - `/mail`
  - `/calendar`
  - `/tasks`
  - `/dashboard`
  - `/address-book`
- key validated components:
  - assistant shell
  - command-center message/result cards
  - downloads panel
  - daily intelligence panel
  - finance multi-scenario renderer

### Backend

- FastAPI backend in `backend/app`
- major route groups:
  - `assistant`
  - `leads`
  - `tasks`
  - `downloads`
  - `integrations`
  - `dashboard`
  - `automation`
  - `proactive`
- key service layers:
  - assistant orchestration and deterministic planner
  - assistant tool execution
  - CRM update and recall services
  - finance workspace and mortgage calculators
  - downloads/artifact registry
  - PDF/document ingestion
  - email/calendar integrations
  - proactive recommendations
  - automation governance and recurring task generation

### Integration Points Audited

- frontend card rendering against assistant/tool payloads
- assistant approval cards and confirmation execution
- document upload -> extraction -> assistant tool retrieval
- downloads metadata -> UI listing -> email attachment flow
- finance tool payload -> comparison card renderer
- CRM natural-language recall -> search service -> result payloads
- dashboard/proactive recommendations -> linked task/recommendation state
- automation preferences -> quiet hours -> SLA/recurring task generation

## Confirmed Working

- [x] frontend production build completes successfully
- [x] frontend Jest suite passes
- [x] backend test suite passes when run in two validated partitions
- [x] backend health endpoint responds successfully
- [x] assistant session/message flow works
- [x] assistant confirmation flow works for tasks, mail, and calendar actions
- [x] deterministic routing covers common operational intents without relying on the live LLM
- [x] lead creation from chat works and duplicate handling remains safe
- [x] CRM natural-language recall routes into `searchCRMIntelligence`
- [x] finance multi-scenario mortgage results remain test-covered
- [x] PDF/document tool path is available without crashing backend import
- [x] downloads listing/search/attachment flows remain covered
- [x] proactive recommendation generation, snooze state, and linked task resolution work
- [x] recurring task successor generation works
- [x] SLA task generation respects team scoping
- [x] quiet-hours suppression now affects post-create automation and SLA generation consistently

## Fixes Made

### Frontend Trust and Build Fixes

- fixed the `AppointmentCard` type/render bug that previously broke `next build`
- added the missing `@types/react-dom` dependency required by portal usage
- upgraded `DailyIntelligencePanel` from silent failure to visible error and empty states with retry
- updated frontend tests to reflect the current assistant approval and panel behavior

### Assistant Orchestration and Approval Hardening

- fixed assistant confirm routes to accept empty confirmation bodies
- preserved selected assistant provider/model preferences instead of overwriting them
- ensured confirmed assistant actions execute with full session auth scope:
  - `team_id`
  - `user_id`
  - `user_email`
  - `user_role`
- added rollback protection after failed confirmed-tool execution

### Deterministic Planner and Tool Routing

- fixed showing scheduling so explicit date/time requests create `createCalendarEvent` actions instead of generic route-navigation actions
- added lead-reference extraction for scheduling/rescheduling requests so confirmed calendar actions link back to the correct lead timeline
- added deterministic CRM recall intent routing for prompts like:
  - `Which lead has a dog?`
  - `Show me leads with budget over 900k`

### PDF / Document Ingestion Hardening

- removed the import-time backend crash when `fitz` is unavailable
- added safe fallback extraction using `pdfplumber`
- preserved OCR/scanned-document fallback behavior
- ensured missing PDF dependencies degrade gracefully instead of taking down the whole app

### CRM Search Stability

- added heuristic intent parsing for common natural-language CRM recall cases
- added budget and note-keyword heuristics so search remains useful during LLM provider failures
- improved result tie-breaking to prefer more recent matching leads when scores are equal

### Proactive / Recommendations Reliability

- fixed proactive recommendation generation to stop referencing a non-existent `Lead.first_name`
- normalized recommendation action payloads to use the registered `sendLeadMessage` tool instead of unsupported `sendMessage`
- restored dashboard recommendation endpoints, snooze state, and linked-task flows

### Automation / Task System Consistency

- fixed recurring-successor tasks to preserve `team_id` and `owner_user_id`
- fixed SLA-generated tasks to preserve `team_id` and `owner_user_id`
- updated post-lead-create workflow to respect automation quiet hours
- normalized automation quiet-hours evaluation to the app/business timezone instead of raw UTC clock comparison
- added test-side automation preference reset where persistent preference state could leak across runs

### Reply Suggestions

- preserved useful `source_context_summary` metadata when AI refinement returns generic suggestion context
- kept suggestion provenance aligned with the actual inbound thread

## Validation Runs

### Backend

- partition A:
  - `tests/test_assistant.py`
  - `tests/test_assistant_communication_tools.py`
  - `tests/test_assistant_crm_updates.py`
  - `tests/test_assistant_daily_ops.py`
  - `tests/test_assistant_lead_creation.py`
  - `tests/test_auth_rbac.py`
  - `tests/test_automation_runtime.py`
  - `tests/test_billing_rbac.py`
  - `tests/test_crm_search.py`
  - `tests/test_dashboard.py`
  - `tests/test_downloads.py`
  - `tests/test_history_routes.py`
  - result: `62 passed`

- partition B:
  - `tests/test_integrations.py`
  - `tests/test_leads_conversion.py`
  - `tests/test_listing_studio.py`
  - `tests/test_proactive_assistant.py`
  - `tests/test_product_routes.py`
  - `tests/test_security_fixes.py`
  - result: `40 passed`

- combined backend validation:
  - `102 passed`

### Frontend

- `npm test -- --runInBand`
  - result: `7 suites passed`, `12 tests passed`

- `npm run build`
  - result: success

### Runtime Smoke

- backend health:
  - `GET /api/health` -> `{"status":"ok"}`

## Partial / Remaining Risks

- [~] The currently running frontend dev server on port `3000` is intermittently returning `500` for `/command-center` because it is serving a stale Next runtime artifact:
  - `Cannot find module './682.js'`
  - this appears to be a local dev-runtime/process-state issue, not a compile failure
  - `next build` passes successfully
  - a clean frontend process restart with a fresh `.next` state should clear it

- [~] The backend suite had to be validated in partitions because the local environment timed out on a single long-running `pytest` invocation
  - coverage is still complete across the two partitions listed above

- [~] The local Python interpreter used for some earlier runs did not have `PyMuPDF` importable
  - the backend now fails open with a fallback extractor instead of crashing
  - production deployment should still ensure `pymupdf` is installed so the primary PDF path is available

## Release Readiness Summary

- [x] core backend feature flows are stable and test-backed
- [x] frontend production build is healthy
- [x] assistant/tool/card orchestration is materially more trustworthy than at the start of this pass
- [x] major silent failure paths were removed or surfaced
- [x] automation/task/recommendation behavior is more internally consistent
- [~] the only outstanding runtime issue observed in this pass is the stale live frontend dev process on port `3000`

## Recommendation

Proceed with the next feature phase only after refreshing the live frontend runtime so browser-based manual validation is back on a clean process. The codebase itself is in a substantially more stable state than before this sweep.
