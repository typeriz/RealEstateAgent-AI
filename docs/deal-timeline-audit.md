# Deal Timeline Intelligence Audit

Date: 2026-03-28

## Scope Reviewed

- `backend/app/services/deal_timeline.py`
- `backend/app/api/routes/leads.py`
- `backend/app/api/routes/tasks.py`
- `backend/app/schemas/deal_timeline.py`
- `backend/app/services/assistant.py`
- `frontend/components/leads/DealTimelinePanel.tsx`
- `frontend/components/command-center/ChatMessage.tsx`
- `frontend/app/leads/[id]/page.tsx`
- timeline-related backend and frontend tests

## Confirmed Working

- Lead-level timeline aggregation across CRM, tasks, calendar, notes, interactions, pipeline, and analyzed documents
- Assistant routing for deal-status questions in lead context
- Lead-page timeline panel and chat card rendering of timeline intelligence
- Missing actions surfaced distinctly in the UI
- Intent-sensitive timeline answers for risk, next-step, and deadline prompts

## Earlier High-Value Fixes Preserved

1. Pipeline stage is now used when CRM stage lags
- Active deals still surface contract/document gaps when pipeline state is ahead of the CRM lead status.

2. Lead-page timeline refreshes after local mutations
- Lead save, note changes, and task creation refresh the timeline bundle instead of leaving stale risk or missing-action signals on screen.

3. Missing actions are visible and actionable
- The lead panel and chat card now show missing actions distinctly instead of burying them inside summary counts.

4. Risk and next-action noise was reduced
- Missing actions are no longer mirrored into risk alerts by default unless they are urgent enough to matter as true risks.

## Hardening Added In This Pass

### 1. Milestone supersession for revised deal dates

- Later addenda and newer contract documents now supersede older overlapping deadline milestones such as closing dates and contingency dates.
- The timeline now prefers the best-supported latest version instead of showing multiple competing dates when a later addendum revises the deal.

### 2. Better cache durability

- Document fingerprints now include extracted-text state, not just document ids and timestamps.
- This prevents stale cached timeline bundles when a document gets re-extracted or improved after the initial upload.
- Explicit cache invalidation was added on high-value lead/task mutation paths.

### 3. More structured missing-action detection

- Showing follow-up, inspection review, disclosure review, loan estimate follow-up, and contingency tracking now use stronger stage/document/timeline context instead of relying only on loose keyword matches.
- Deadline task matching was tightened to avoid false positives from incidental words inside lead names or generic task titles.

### 4. Sharper operator answers

- "What is missing?" now explicitly focuses on untracked items before suggesting next moves.
- Deadline questions now stay deadline-first and avoid drifting back into generic recommendation summaries.

## Regression Coverage Added

- Pipeline-stage versus CRM-stage mismatch still surfaces contract gaps
- Medium missing actions do not duplicate into risk alerts by default
- Deadline-focused assistant answers emphasize dates instead of generic recommendations
- Purchase agreement plus later addendum prefers the revised closing date
- Timeline recomputes when document extracted text changes
- Lead page refetches timeline intelligence after note/task mutations

## Remaining Known Limitations

1. Milestone handling is still heuristic, not legal document versioning
- The system now prefers newer overlapping deadlines, but it does not model a full amendment chain or enforce legal precedence rules.

2. Missing-action detection is still expectation-based
- It is stronger and more structured, but it is not a full workflow-state machine for every deal type.

3. Calendar-side invalidation is still pragmatic
- Lead and task mutations now invalidate explicitly, and document changes are covered by stronger signatures, but there is still no full event bus for every possible source of timeline change.

## Why These Gaps Stay for Later

- Full legal versioning would add too much complexity for this phase.
- A fully modeled workflow engine belongs in a later operations/pipeline phase, not in this pre-Speed-Layer stabilization pass.
- Event-bus invalidation would be broader architectural work than we need right now, given the current signature cache plus explicit mutation invalidation.
