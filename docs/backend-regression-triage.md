## Backend Regression Triage

Date: 2026-04-13

Baseline command:

```bash
cd backend && ./.venv/bin/python -m pytest -q
```

Baseline result:

- `30 failed, 236 passed`

### Group 1: Auth / Product Route Expectation Drift

- Failure count: 22
- Affected tests/files:
  - `backend/tests/test_product_routes.py`
  - `backend/tests/test_automation_runtime.py`
  - `backend/tests/test_crm_search.py`
  - `backend/tests/test_history_routes.py`
  - `backend/tests/test_listing_studio.py`
- Common root cause:
  - Global `/api/*` auth middleware now enforces authentication consistently, while several tests still use an unauthenticated `TestClient`.
- Classification:
  - test drift / auth enforcement change
- Notes:
  - Route implementations appear coherent with current middleware behavior. The main issue is stale test setup rather than a TC regression.
  - A follow-on product-route inconsistency also surfaced later: dashboard recommendations were still built from global data rather than the authenticated team context.

### Group 2: Assistant Communication / Deterministic Routing Drift

- Failure count: 7
- Affected tests/files:
  - `backend/tests/test_assistant_communication_tools.py`
  - `backend/tests/test_assistant_daily_ops.py`
  - `backend/tests/test_assistant_learning.py`
- Common root cause:
  - Assistant daily-ops intent detection is too narrow, so deterministic planning is skipped for complete/reschedule/follow-up requests.
  - There is also a policy/expectation mismatch around `createLead` auto-execution behavior.
- Classification:
  - implementation drift plus possible test drift around approval semantics

### Group 3: FK Cleanup / Assistant Action Teardown

- Failure count: 1
- Affected tests/files:
  - `backend/tests/test_assistant_communication_tools.py::test_pending_action_cancel_route_clears_staged_action_state`
- Common root cause:
  - Deleting `assistant_actions` can violate a foreign key from `agent_action_outcomes.action_id`.
- Classification:
  - data cleanup bug / deletion-order bug

### Group 4: Financing Document Concept Assertion Drift

- Failure count: 1
- Affected tests/files:
  - `backend/tests/test_assistant.py::test_assistant_compares_financing_document_concepts`
- Common root cause:
  - Financing concept serialization now uses canonical concept names from KB subtopics rather than the older acronym-only expectation.
- Classification:
  - schema expectation mismatch / likely test drift

### Group 5: Additional Follow-On Failures

- Failure count: 2 surfaced after the first stabilization passes
- Affected tests/files:
  - `backend/tests/test_assistant.py::test_assistant_attachment_upload_and_message_linking`
  - `backend/tests/test_product_routes.py::test_task_completion_resolves_linked_recommendation`
- Notes:
  - `AssistantMessage.created_at` relied on a database-side default, which made user/assistant message ordering nondeterministic when both rows landed in the same timestamp bucket.
  - Dashboard recommendations were not consistently scoped to the authenticated team/user, so product-route tests could miss their own fixture recommendation once the suite had accumulated more global recommendation candidates.

### Fix Order

1. Auth / product-route expectation drift
2. Assistant communication / daily-ops routing
3. FK cleanup
4. Financing concept assertion drift
5. Any newly surfaced failures

### Guardrail Slice

These tests must remain green after each batch:

- `backend/tests/test_transaction_coordinator.py`
- `backend/tests/test_deal_timeline.py`
- `backend/tests/test_assistant_agent_runtime.py`
- `backend/tests/test_proactive_assistant.py`
- `backend/tests/test_recommendation_state_storage.py`

## Resolution Summary

### Group 1: Resolved

- Updated stale backend tests to authenticate explicitly and create their own scoped fixtures.
- Fixed route/service drift uncovered during that work:
  - `backend/app/api/routes/listings.py`
  - `backend/app/api/routes/dashboard.py`
  - `backend/app/middleware/auth_context.py`
  - `backend/app/api/routes/leads.py`

### Group 2: Resolved

- Expanded deterministic daily-ops intent handling for complete/reschedule/follow-up requests.
- Removed an over-broad runtime fallback that was hijacking simple daily-ops messages.
- Preserved current approval semantics for `createLead` and updated the stale test accordingly.

### Group 3: Resolved

- Added dependent-row cleanup before deleting pending assistant actions in both cancellation paths:
  - `backend/app/services/assistant.py`
  - `backend/app/services/assistant_tools.py`

### Group 4: Resolved

- Updated the financing document comparison assertion to reflect the current canonical comparison payload (`APR Basics` and related serialized KB concepts).

### Group 5: Resolved

- Stabilized assistant message ordering by assigning Python-side UTC `created_at` timestamps during message creation.
- Scoped proactive/dashboard recommendations to authenticated team/user context in:
  - `backend/app/services/proactive_assistant.py`
  - `backend/app/api/routes/dashboard.py`

## Final Verification

Verification commands:

```bash
cd backend && ./.venv/bin/python -m pytest tests/test_transaction_coordinator.py tests/test_deal_timeline.py tests/test_assistant_agent_runtime.py tests/test_proactive_assistant.py tests/test_recommendation_state_storage.py -q
cd backend && ./.venv/bin/python -m pytest -q --durations=20
```

Results:

- Guardrail slice: `35 passed`
- Full backend suite: `266 passed`
- Remaining failures: `0`
