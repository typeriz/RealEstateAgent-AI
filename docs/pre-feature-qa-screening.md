# Pre-Feature QA Screening

## Stabilization Addendum - 2026-05-01 PT

The runtime / intent-routing blockers identified in this screening have been addressed in the follow-up stabilization pass documented in [runtime-intent-routing-fixes.md](/home/raziz/Projects/realestateagent-ai/docs/runtime-intent-routing-fixes.md).

Updated readiness for the specific blockers in this report: safe to move forward from the runtime / intent-routing cleanup.

Resolved after the original screening:

- TC prompts now route to `getTransactionCoordinatorSnapshot` for TC status, missing documents, deadlines/obligations, risks, next TC actions, transaction-side handling, and closing prep.
- Finance mortgage prompts now route to `calculateMortgageScenario` and produce structured fixed/ARM scenario payloads for UI cards.
- CRM memory recall now handles the tested dog, black dog, bald, and Fremont schools queries, including multiple-match and no-match states.
- Downloads/latest-file and attach-to-email flows now respect requested file type and fail clearly instead of attaching the wrong file.
- `/settings` now loads as a minimal settings route and assistant navigation can route to it.
- Fallback responses for missing TC context, missing finance inputs, no CRM results, and missing downloads now state what was attempted and what is missing.
- Calendar creation now rejects zero-duration events and reuses exact duplicate events instead of creating duplicate calendar rows.

Fresh verification after the stabilization pass:

- Backend full suite: `343 passed, 20 warnings` with `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests`.
- Calendar guard slice: `122 passed, 6 warnings` with `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests/test_calendar_event_guards.py backend/tests/test_integrations.py backend/tests/test_assistant_communication_tools.py backend/tests/test_assistant.py`.
- Frontend Jest: `48 passed` suites, `252 passed` tests with `npm test -- --runInBand`.
- Frontend build: `npm run build` succeeded and includes `/settings` in the route map.
- Playwright E2E: `16 passed` with `npm run qa:e2e`.

Remaining notes:

- The original report below is preserved as the historical QA finding record. The "not ready" recommendation applied before the stabilization pass.
- Settings is intentionally minimal; it resolves the broken route but does not add new editable settings.
- Calendar duplicate/zero-duration guard coverage from the original report is now covered by `backend/tests/test_calendar_event_guards.py`.

Screening window: 2026-05-01 PT / 2026-05-02 UTC
App: realestateagent-ai, FastAPI backend + Next.js frontend
Primary disposable record: `QA Operator Screening 20260502025839 Joe Perez` (`lead_id=17`)

## 1. Executive Summary

Historical readiness at time of screening: Not ready to move to the next feature.

The app starts cleanly, the database connection works, core pages load, and the automated backend/frontend regression suites are green after this pass. The Transaction Coordinator data model and dashboard are usable in the app context, and document upload, document parsing, deadline extraction, downloads, task creation, calendar event persistence, and lead timeline rendering all worked in live QA.

The blockers are not basic page-load failures. They are operator trust gaps in the assistant runtime: several normal daily prompts route to generic fallback text or the wrong tool, so the product can look alive while failing to complete the intended workflow. TC status, missing-document, deadline, finance, document-unclear, and semantic CRM recall prompts need routing/planner fixes before the next feature build.

Historical safe-to-move-on recommendation before stabilization: No.

Biggest blockers:

- Command Center does not reliably route TC, deadline, missing-item, finance, and CRM-memory prompts to the correct tools.
- CRM semantic recall is inconsistent: broad "dog" recall works, but "black dog," "bald," and "Fremont schools" fail or route to the California KB.
- Downloads assistant flow can ignore file type requested by the user: "latest spreadsheet" attached the latest PDF.
- Document and TC coverage had a disclosure over-crediting bug; this was fixed in this pass and has regression coverage.
- "Cancel that" did not previously cancel an awaiting approval run; this was fixed in this pass and verified live.

Validation summary:

- Backend: `329 passed, 20 warnings` with `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests`.
- Frontend Jest: `48 passed` suites, `251 passed` tests with `npm test -- --runInBand`.
- Frontend build: `npm run build` succeeded and generated 26 app routes.
- Playwright E2E: `15 passed` with `npm run qa:e2e`.
- Health: `GET /api/health` returned `{"status":"ok"}`.
- Provider runtime: selected provider `nvidia`, selected model `stepfun-ai/step-3.5-flash`; configured providers reported healthy.

Fixes applied during screening:

- Updated the automation E2E smoke test to match the current single-user unavailable state.
- Tightened Playwright request failure handling to ignore only benign first-party Next `_rsc` aborts while preserving real network failures.
- Fixed document KB comparison and TC coverage so explicit disclosure references are credited correctly and negated references such as "Natural Hazard Disclosure not found" stay missing.
- Added TC/document regression tests for disclosure package, TDS, SPQ, and negated NHD handling.
- Fixed assistant runtime follow-up classification so "Cancel that" cancels the active approval run, closes it as `canceled`, clears pending decision data, and leaves no active run.
- Added assistant runtime regression coverage for the cancel flow and frontend/backend status typing for `canceled`.

Evidence captured under `.codex-run/pre-feature-qa/`, including route status JSON, workflow results JSON, screenshots, live cancel verification, TC coverage before/after checks, and document/download/CRM follow-up logs.

## 2. Page-by-Page Status

| Route | Status | Notes |
| --- | --- | --- |
| `/` | Works | Loads with 200. |
| `/login` | Works | Login form loads; invalid credential handling covered by E2E. |
| `/command-center` | Works with workflow blockers | Page loads; input, Enter send, Shift+Enter newline, and duplicate prompt prevention work. Runtime routing issues remain. |
| `/command` | Broken/absent | No route discovered in the Next build. Use `/command-center`. |
| `/dashboard` | Works | Daily triage loads. |
| `/leads` | Works | Lead inbox loads; E2E layout smoke passes. |
| `/leads/17` | Works | Lead detail loads with TC panel, document coverage, timeline, and lead context. |
| `/address-book` | Works | Address Book loads. |
| `/calendar` | Works | Calendar workspace loads; created QA event renders with correct 1-hour range. |
| `/tasks` | Works | Task queue loads; QA task create/edit/complete state persisted. |
| `/transactions` | Works | TC dashboard loads with active deal health, missing-doc counts, obligations, and quick actions. |
| `/downloads` | Works with assistant trust issue | UI loads and preview works; assistant file-type filtering issue found. |
| `/finance` | Works as page, assistant flow broken | Page loads; assistant finance scenario prompt falls back instead of rendering scenarios. |
| `/automation` | Partially works | Direct route shows "Automation workspace unavailable" in single-user mode with clear links. E2E adjusted to this product state. |
| `/mail` | Works | Mail route loads; download attach-to-draft created a managed draft route. |
| `/pipeline` | Works | Pipeline route loads. |
| `/workspace` | Works | Workspace route loads. |
| `/notifications` | Works | Notifications route loads. |
| `/billing` | Partially works | Route loads; detected as partial because it presents control/plan state rather than a fully actionable workflow. |
| `/mls` | Works | MLS route loads. |
| `/listings` | Works | Route loads. |
| `/settings` | Broken/absent | Returns 404; not present in production route list. |

## 3. Workflow Results

### Command Center

Works:

- Text input is visible.
- Enter sends.
- Send button works.
- Shift+Enter inserts a newline.
- Loading/active-run state appears for agent runs.
- Rapid duplicate prompt prevention was observed: one visible prompt occurrence after rapid send.
- Durable action cards appear for tool calls.
- Live "Handle this lead" created an approval run.
- After the fix, live "Cancel that" closed the active run as `canceled`, cleared `pending_decision`, and `/runs/active` returned null.

Partially works / broken:

- "What should I do next?" correctly used `getDealTimeline` and returned specific lead/deal next steps.
- "What is the TC status of this deal?" returned generic fallback text.
- "What documents appear missing?" asked for an attached PDF instead of using the lead's TC snapshot.
- "What deadlines are coming up?" returned generic fallback text.
- "Who mentioned Fremont schools?" routed to the California real estate KB/fair-housing answer instead of CRM memory.
- "Who had a black dog?" and "Who is bald?" returned generic fallback text.

### TC Engine

Works:

- Lead detail TC snapshot loaded.
- TC dashboard loaded active deal data.
- Deal health displayed as yellow/needs attention.
- Missing items, obligations, risks, next actions, document coverage, communication draft needs, quick actions, and timeline rendered in the TC snapshot.
- Document deadlines were extracted: Inspection Deadline `2026-05-06`, Loan Contingency `2026-05-10`, Close of Escrow `2026-05-20`.
- Missing actions rendered separately from risks.
- Quick route actions pointed back to `/leads/17`.
- After the disclosure coverage fix, TC correctly reported Disclosure package, TDS, and SPQ as found, while NHD stayed `not_found` with `should_verify=true`.

Partially works / broken:

- Assistant prompts that ask directly for TC status, missing docs, or deadlines do not consistently use the TC snapshot.
- TC answer quality is good when the deal timeline tool is selected, but tool selection is unreliable.

### Tasks / Calendar

Works:

- QA task was created, edited from `2026-05-02T10:00:00-07:00` to `2026-05-02T14:00:00-07:00`, and marked completed.
- Created calendar event `326ad24263794c83b35cd0c09de17a4f` persisted with provider `gmail`, start `2026-05-08T15:00:00-07:00`, and end `2026-05-08T16:00:00-07:00`.
- Calendar page rendered the created event.
- Lead timeline/TC timeline included task, note, document, deadline, and pipeline entries.

Issues:

- Historical local data includes duplicate old calendar events and at least one zero-duration event. The current direct create path did not reproduce this, but old stale/duplicate calendar state reduces trust.
- Chat task/calendar approval flows work in tests, but live assistant routing still needs stronger coverage for edit-before-confirm and reschedule prompts.

### Documents

Works:

- QA PDF upload succeeded; no DB truncation error.
- Uploaded document was parsed and ingested by TC with status `ready`.
- Document type detection identified a purchase agreement with high confidence.
- Summary, document type, key dates, and California KB comparison prompts worked when the assistant stayed in document context.
- Evidence snippets were grounded in extracted text.
- Document-to-task prompt created action items/tasks in Assist mode.
- Follow-up document context persisted across multiple questions.

Issues:

- "What appears missing or unclear?" returned generic fallback text in the document session.
- Before the fix, document KB comparison and TC coverage could over-credit related forms. The generated QA PDF said the disclosure package includes TDS and SPQ, while NHD was "not found"; TC originally treated too many disclosure concepts as present or absent incorrectly. Fixed and covered by tests.

### Deal Timeline

Works:

- Milestones rendered for lead creation, notes, pipeline move, document upload, tasks, and document deadlines.
- Missing-action item "Track Inspection Deadline" rendered distinctly from risk alerts.
- High-priority coverage verification items were visible.
- Timeline refreshed after adding note, task, pipeline status, and document ingest.

Issues:

- One open overdue task from the lead creation flow remains in risk/missing-action output, even after a separate QA task was completed. This is technically accurate but can confuse users because the completed task has a similar title. The UI should make ownership and source clearer.

### CRM / Memory

Works:

- Disposable QA lead and distinctive notes were stored under the correct record.
- "Which lead had a dog?" invoked `searchCRMIntelligence` and returned Joe Perez with snippets including "He has a black dog and a bald head" and the later Fremont schools note.

Issues:

- "Who had a black dog?" returned generic fallback text.
- "Who is bald?" returned generic fallback text.
- "Who mentioned Fremont schools?" routed to California fair-housing KB because "schools" dominated the intent.
- CRM recall has evidence quality when invoked, but intent routing is too brittle for daily use.

### Downloads

Works:

- Downloads page loads.
- Generated QA PDF is listed with managed metadata.
- Preview route `/downloads?download=a40b3a0dba2745a5bef237cc117c4632&preview=1` loads.
- Download file URLs use managed `/api/downloads/{id}/file` routes, not raw filesystem paths.
- Assistant "Show me the latest download" and "What files did I generate today?" invoked `getLatestDownload` and routed to the managed download.
- "Attach the latest spreadsheet to an email draft" created a mail draft route and attached a managed file.

Issues:

- "What files did I generate today?" returned the latest file rather than a list of today's files.
- "Attach the latest spreadsheet to an email draft" attached the latest PDF because no spreadsheet filter was enforced. Expected behavior is to find a spreadsheet, say no spreadsheet exists, or ask for clarification.

### Finance

Works:

- Finance page loads.

Broken:

- Prompt "Run mortgage scenarios for this property with a 30-year fixed, 15-year fixed, and a couple of ARM options." returned generic fallback text and no finance cards.
- Multi-scenario labels and payment breakdown were not exercised because the assistant did not invoke the finance scenario tool.

### Autopilot / Auto Mode

Observed mode: Assist.

Works:

- Low-risk internal actions can auto-execute with execution metadata. Example: managed download attached to an email draft with label "Auto-executed in Assist Mode (low risk)."
- Agent runtime staged a low-risk task for review when learning confidence was low.
- External SMS/email send was not triggered.

Issues:

- Auto-executed draft attachment should be more careful about file-type constraints.
- The document-to-task response text said tasks were staged for review, but actions showed tasks were created. That wording creates trust friction.

## 4. Bugs Found

### BUG-001 - Assistant misses TC status intent

- Severity: High
- Area: Command Center / TC runtime
- Reproduction: Open lead context `/leads/17`; ask "What is the TC status of this deal?"
- Expected: Assistant uses TC snapshot or deal timeline and summarizes health, risks, missing items, deadlines, and next actions.
- Actual: "Give me the goal. I will turn it into the next action, draft, task, or review."
- Suspected cause: Planner/intent classifier does not map direct TC status phrasing to TC/deal timeline tools.
- Fix recommendation: Add explicit TC intent detection and regression tests for status, missing-doc, deadline, and next-action prompts in lead context.

### BUG-002 - Assistant misses missing-doc/deadline TC prompts

- Severity: High
- Area: Command Center / TC runtime
- Reproduction: In lead context, ask "What documents appear missing?" and "What deadlines are coming up?"
- Expected: Missing-doc answer uses TC coverage; deadline answer uses extracted obligations/deal timeline.
- Actual: Missing-doc prompt asks for a PDF; deadline prompt falls back generically.
- Suspected cause: Document-session intent and TC-lead intent are not separated well enough.
- Fix recommendation: Route missing/deadline questions by active entity context first, then document attachment context.

### BUG-003 - "Cancel that" did not cancel active approval run

- Severity: High
- Area: Assistant runtime approval flow
- Reproduction: Start "Handle this lead" until awaiting approval; send "Cancel that."
- Expected: Same run closes as canceled, pending approval card clears, active run becomes null.
- Actual before fix: Assistant returned generic fallback and the run stayed awaiting approval.
- Suspected cause: Follow-up patterns did not include "cancel that"; canceled status was normalized as failure.
- Fix recommendation: Fixed in this pass. Regression added in `backend/tests/test_assistant_agent_runtime.py`; live verification saved to `.codex-run/pre-feature-qa/logs/cancel-that-after-fix.json`.

### BUG-004 - Document/TC disclosure coverage over-credited related concepts

- Severity: High
- Area: Document validation / TC coverage
- Reproduction: Upload QA PDF containing "Disclosure package includes Transfer Disclosure Statement and Seller Property Questionnaire. Natural Hazard Disclosure not found in this excerpt."
- Expected: Disclosure package, TDS, and SPQ found; NHD not found/verify.
- Actual before fix: Related KB aliases and broad negation handling caused incorrect coverage conclusions.
- Suspected cause: Concept aliases included broad related topics/tags and negation scanning crossed concept boundaries.
- Fix recommendation: Fixed in this pass. Regression added in `backend/tests/test_document_intelligence.py` and `backend/tests/test_transaction_coordinator.py`.

### BUG-005 - Finance scenario prompt does not invoke finance tool

- Severity: High
- Area: Finance assistant flow
- Reproduction: Ask "Run mortgage scenarios for this property with a 30-year fixed, 15-year fixed, and a couple of ARM options."
- Expected: Multiple scenario cards labeled 30-Year Fixed, 15-Year Fixed, and ARM options with monthly payment breakdowns.
- Actual: Generic fallback, no actions.
- Suspected cause: Finance planner intent does not recognize multi-scenario mortgage phrasing.
- Fix recommendation: Add finance scenario intent mapping and E2E/unit tests for multi-scenario rendering.

### BUG-006 - CRM semantic recall is brittle

- Severity: High
- Area: CRM / memory / semantic recall
- Reproduction: Store note snippets with "black dog," "bald head," and "Fremont schools"; ask "Who had a black dog?", "Who is bald?", and "Who mentioned Fremont schools?"
- Expected: CRM intelligence search returns the matching Joe Perez lead with reason/snippet.
- Actual: "black dog" and "bald" fall back generically; "Fremont schools" routes to California fair-housing KB.
- Suspected cause: Intent classifier overweights KB triggers like "schools" and fails some attribute-memory phrasings.
- Fix recommendation: Prioritize CRM memory recall for "who/which lead/contact mentioned/had/is" patterns before KB routing; add regression coverage.

### BUG-007 - Downloads assistant ignores requested file type

- Severity: Medium
- Area: Downloads / artifacts / mail draft
- Reproduction: With latest managed file as a PDF, ask "Attach the latest spreadsheet to an email draft."
- Expected: Attach latest spreadsheet, report none found, or ask clarification.
- Actual: Attached latest PDF to an email draft.
- Suspected cause: `attachDownloadToEmail`/download retrieval path uses latest file without enforcing requested category.
- Fix recommendation: Parse requested artifact type and filter by category/MIME before creating a draft.

### BUG-008 - Document missing/unclear prompt falls out of document context

- Severity: Medium
- Area: Document assistant flow
- Reproduction: Upload PDF, ask document questions, then ask "What appears missing or unclear?"
- Expected: Missing/unclear answer grounded in the uploaded document and KB comparison.
- Actual: Generic fallback text.
- Suspected cause: Missing/unclear phrasing not mapped to document comparison/validation intent.
- Fix recommendation: Add document validation intent phrases and tests for follow-up continuity.

### BUG-009 - Settings route absent

- Severity: Medium
- Area: Routing
- Reproduction: Visit `/settings`.
- Expected: Settings page if this route is part of the product map; otherwise no navigation or docs should reference it.
- Actual: 404.
- Suspected cause: No Next route exists.
- Fix recommendation: Either remove `/settings` from expected route lists or add a minimal existing-pattern settings route in a separate feature/remediation task.

### BUG-010 - Root pytest command is misleading

- Severity: Low
- Area: Developer QA harness
- Reproduction: Run `PYTHONPATH=backend backend/.venv/bin/python -m pytest` from repo root.
- Expected: Collect backend tests or fail clearly.
- Actual: Collected no tests and hit a pytest capture cleanup `FileNotFoundError`.
- Suspected cause: Pytest config/root discovery mismatch.
- Fix recommendation: Add a root pytest config or document the supported command `PYTHONPATH=backend backend/.venv/bin/python -m pytest -s backend/tests`.

## 5. Usability Issues

- Generic fallback text is too calm for real failures. When intent routing fails, the user thinks the assistant understood nothing but gets no durable failure card.
- TC answers are specific only when the right tool is selected. The same user intent can produce either a high-quality deal answer or a useless fallback.
- "What files did I generate today?" should return a list; returning only the latest file is not enough for an operator.
- The document-to-task response says tasks were staged, while task actions were created. The action closure and text closure disagree.
- Similar task titles in lead creation and QA follow-up make overdue risk output feel confusing.
- Automation direct route is clear, but its presence as a route can still be mistaken for a usable workspace.
- Historical duplicate calendar data makes it harder to trust whether newly created events are unique.

## 6. Trust Issues

- Silent/generic failure: TC, finance, document-missing, and CRM recall prompts can return fallback text instead of a visible "I could not route this" artifact.
- Stale state: pre-fix cancel left approval runs pending after the user said "Cancel that."
- Misleading UI/text: document-to-task copy said staged tasks while actions were created.
- Misleading action: latest spreadsheet prompt attached a PDF.
- Overconfident classification risk: pre-fix TC coverage could treat related disclosure concepts incorrectly. Fixed.
- Context hijacking: "Fremont schools" memory recall was hijacked by fair-housing KB routing.

## 7. Fix Batches

### Critical Blockers

- Add robust intent routing for TC status, missing documents, deadlines, finance scenarios, document missing/unclear checks, and CRM memory recall.
- Make generic fallback a durable failure/clarification artifact with the route, entity context, and likely next tools.
- Add regression tests for the exact mission prompts.

### Runtime Trust

- Ensure all follow-up commands (`confirm`, `edit/change`, `cancel`, `safe only`) are classified before new-goal fallback.
- Keep canceled runs closed in UI and API; regression now covers "Cancel that."
- Reconcile assistant response text with actual action execution metadata.

### Document Flow

- Keep missing/unclear document questions in document context.
- Preserve the fixed disclosure coverage rules.
- Add tests for negated document concepts and source evidence snippets.

### TC / Timeline

- Route TC prompts directly to TC snapshot/deal timeline.
- Clarify source/ownership for overdue tasks with similar titles.
- Verify stale activity risk only appears when it is useful.

### Task / Calendar

- Add live/E2E coverage for edit-before-confirm and reschedule flows through chat.
- Add duplicate and zero-duration guards for calendar event creation.
- Make provider-offline state a first-class calendar test.

### UI Polish

- Keep `/automation` language clear in single-user mode.
- Resolve or remove `/settings` expectation.
- Downloads should show "no matching spreadsheet" rather than reusing the latest file of another type.

## 8. Final Recommendation

Original recommendation before stabilization: do not move to the next feature yet.

The app is structurally healthy: servers start, database works, builds pass, routes mostly load, TC data can render, and key backend workflows are testable. But the product is not yet trustworthy as a daily operator system because the assistant often fails at intent routing for exactly the prompts an agent would use.

Must fix first:

1. Command Center planner routing for TC, finance, document-missing, and CRM memory prompts.
2. Durable visible failure/clarification states instead of generic fallback text.
3. Downloads file-type enforcement before draft attachment.
4. Calendar duplicate/zero-duration guard coverage.

After those fixes, rerun this QA screen against the same disposable record pattern and require live evidence that the mission prompts complete through UI state, backend state, and assistant response closure.
