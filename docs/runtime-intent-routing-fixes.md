# Runtime Intent Routing Fixes

## Summary

This stabilization pass fixed the remaining QA blockers in assistant intent routing and workflow completion. The goal was not to add new product scope, but to make existing operator workflows route to the right specialized services instead of falling back to generic assistant text.

The app is now routing the tested TC, finance, CRM memory, downloads, and settings flows deterministically, with targeted clarification when required context is missing.

## What Failed

| Area | Failure |
| --- | --- |
| Command Center TC | Prompts such as "What is the TC status?", "What documents appear missing?", and "What should the transaction coordinator do next?" could miss the TC snapshot service and fall into generic assistant fallback. |
| Finance | Mortgage scenario prompts could produce generic assistant text instead of structured scenario payloads/cards. |
| CRM memory | Relationship-memory queries such as "black dog", "bald", and "Fremont schools" were inconsistently parsed and ranked. |
| Downloads | Requests for the latest spreadsheet could resolve or attach an active/latest PDF. |
| Settings | `/settings` was exposed as a route expectation but could 404. |
| Fallback quality | Missing context or no-result states were too vague and did not clearly say what was attempted or what was missing. |
| Daily ops | Priority-brief phrasing such as "what's urgent coming up" could fall into generic goal-capture fallback instead of checking the daily intelligence brief. |

## Fixes Made

### Transaction Coordinator Routing

- Added deterministic TC intent detection for transaction coordinator status, missing documents, TC next actions, transaction-side handling, and closing prep.
- Added named-lead contract date lookup routing for natural prompts such as "when is the Inspection Contingency Removal date for Joe".
- TC prompts now call `getTransactionCoordinatorSnapshot` when lead/deal context is available.
- TC prompts can resolve a lead name from the prompt when no lead page is currently selected.
- No-context TC prompts now return a targeted clarification asking the user to open or name the lead/deal.
- TC responses are query-focused: missing-document prompts emphasize missing items, deadline prompts emphasize obligations, risk prompts emphasize risks, and next-action prompts emphasize TC actions.
- Contract-date responses place the matching transaction date at the top of the answer.
- Marked `getTransactionCoordinatorSnapshot` as a read-only auto-executable tool so it is not incorrectly staged as a pending mutation.

### Finance Scenario Routing

- Expanded finance intent detection for mortgage scenarios, 30-year fixed, 15-year fixed, ARM options, rate tests, and mortgage breakdown prompts.
- Multi-scenario prompts now call `calculateMortgageScenario` with structured comparison scenarios.
- Scenario payloads include fixed and ARM labels, rate, term, loan amount, down payment, principal and interest, taxes/insurance, HOA/PMI where available, total monthly payment, and ARM notes.
- Finance prompts outside the Finance workspace now ask for price, down payment, and loan terms when no property details are available.

### CRM Memory Recall

- Expanded CRM recall routing for questions like "Who had...", "Who was...", "Who mentioned...", and "Which lead wanted...".
- Improved search intent normalization to extract phrase keywords and aliases for dog, black dog, bald, Fremont, and schools.
- No-match responses now clearly state that CRM memory was searched and no matching leads were found.
- Multiple-match responses keep the result cards and tell the user to review snippets/reasons.

### Downloads File-Type Resolution

- Downloads tools now respect requested file type families:
  - spreadsheet requests match `spreadsheet` and `csv`
  - PDF requests match `pdf`
- `getLatestDownload`, `listDownloads`, `searchDownloads`, and `attachDownloadToEmail` use requested-category filtering.
- Attachment resolution rejects active downloads that do not match the requested type.
- "Attach that spreadsheet" no longer attaches an active PDF; it resolves the latest matching spreadsheet or fails clearly.
- No-match states say no matching managed spreadsheet/PDF/file was found instead of silently substituting another type.

### Settings Route

- Added a minimal `/settings` page so exposed navigation no longer lands on a 404.
- Added `/settings` to safe navigation roots.
- Assistant navigation prompts such as "Take me to settings" now route to `/settings`.

### Fallback and Policy Quality

- Updated the operator policy prompt so configured LLM mode and deterministic fallback share the same routing expectations for TC, finance, CRM memory, and downloads file types.
- Daily priority phrasing such as "what's urgent", "what's urgent coming up", "anything urgent", and "what needs attention" now routes to `getDailyIntelligenceBrief`.
- Specialized intents are now prioritized ahead of generic fallback:
  1. pending approval / confirmation / edit / cancel
  2. active runtime continuation
  3. TC / deal status intent
  4. document intent
  5. finance intent
  6. CRM memory/search intent
  7. downloads/artifact intent
  8. task/calendar intent
  9. knowledge/page review/navigation
  10. generic fallback

### Calendar Completion Guards

- Calendar creation now rejects zero-duration or negative-duration events before local persistence or provider calls.
- Exact duplicate local event requests now reuse the existing event and report `duplicate_prevented` instead of creating another calendar row.
- Assistant calendar tool execution returns a failed card for invalid event duration and a completed duplicate-prevented result for repeated exact requests.

## Tests Added or Updated

- `backend/tests/test_runtime_intent_routing.py`
  - TC status prompt routes to `getTransactionCoordinatorSnapshot`
  - missing documents and TC next-action prompts route to TC snapshot
  - no-context TC prompt asks for lead/deal clarification
  - named-lead inspection contingency date prompt routes to TC snapshot and returns the extracted date
  - finance multi-scenario prompt generates structured scenario payloads
  - missing finance property details prompts for required inputs
  - CRM memory recall covers black dog, dog, bald, Fremont schools, multiple matches, and no match
  - latest spreadsheet resolves spreadsheet instead of PDF
  - spreadsheet attachment rejects active PDF mismatch
  - no spreadsheet available returns a no-matching-file failure
  - settings navigation routes to `/settings`
  - urgent coming-up prompt routes to `getDailyIntelligenceBrief`
- `frontend/components/command-center/ChatMessage.test.tsx`
  - renders fixed and ARM mortgage scenario cards from structured payloads
- `frontend/e2e/protected-routes.smoke.spec.ts`
  - verifies `/settings` loads and keeps shared command chrome accessible
- `backend/tests/test_calendar_event_guards.py`
  - rejects zero-duration calendar events through the REST route
  - returns assistant failed-card metadata for zero-duration event creation
  - reuses exact duplicate calendar events
  - reports duplicate prevention through the assistant calendar tool

## Verification

Passed:

- `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests/test_runtime_intent_routing.py`
  - 12 passed
- `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests/test_runtime_intent_routing.py backend/tests/test_assistant.py::test_assistant_agenda_prompt_short_circuits_to_combined_daily_ops backend/tests/test_assistant.py::test_assistant_stream_agenda_prompt_short_circuits_to_combined_daily_ops`
  - 14 passed
- `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests/test_runtime_intent_routing.py backend/tests/test_transaction_coordinator.py`
  - 17 passed
- `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests/test_assistant.py backend/tests/test_assistant_auto_mode.py backend/tests/test_crm_search.py backend/tests/test_transaction_coordinator.py backend/tests/test_downloads.py`
  - 95 passed
- `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests`
  - 343 passed, 20 warnings
- `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests/test_calendar_event_guards.py backend/tests/test_integrations.py backend/tests/test_assistant_communication_tools.py backend/tests/test_assistant.py`
  - 122 passed, 6 warnings
- `npm test -- --runInBand`
  - 48 suites passed, 252 tests passed
- `npm run build`
  - passed; `/settings` appears in the route map
- `npm run qa:e2e`
  - 16 passed

Known non-blocking warnings:

- Backend tests still show existing Python deprecation warnings for `imghdr` and SWIG-generated types.
- Next.js build still recommends optional `sharp` for production image optimization.

## Remaining Limitations

- Finance scenario routing still needs user-provided price/down payment/terms when not already in Finance or a property/listing context.
- CRM recall depends on notes/memory being written and committed before search; the routing fix does not create new memory storage behavior.
- Settings is intentionally minimal. It removes the broken 404 and provides runtime/preference entry points, but it does not introduce new editable settings.
- External sends remain protected by existing approval policy; this pass did not change SMS/email send policy.

## Final Recommendation

The listed runtime / intent-routing blockers are fixed and regression-covered. It is reasonable to move forward from this blocker cleanup once the team accepts the intentionally minimal `/settings` page and the remaining non-blocking environment warnings.
