# Codex Execution Checklist — RealEstateAgent-AI

Use this as the implementation tracker for the QA/product/orchestration audit.

---

## Priority Order

1. Document Intelligence Recovery
2. Runtime / Approval Failure Visibility
3. Calendar / Task / Timeline Operator Loop
4. CRM Consistency and Speed-Layer Safety
5. Deal Intelligence Exposure
6. Automation / Auto Mode Trust Layer
7. Finance / Downloads Discoverability
8. Shell Script / WSL Reliability

---

## 1) Document Intelligence Recovery

### Goals
- [ ] PDF upload succeeds from Command Center
- [ ] Attachment no longer lands in generic `Failed to fetch` error state
- [ ] Document type detection works after upload
- [ ] Key dates extraction works after upload
- [ ] Task extraction from documents works after upload
- [ ] CA knowledge comparison works after upload

### Backend tasks
- [ ] Find the attachment persistence path for uploaded assistant files
- [ ] Identify where long extracted/derived text is being written into a short field
- [ ] Fix `assistant_attachments.caption` misuse or widen/replace the field appropriately
- [ ] Add defensive truncation for display-only metadata fields
- [ ] Store long extracted text in a proper long-text field or extraction record
- [ ] Return structured backend errors for upload failures

### Frontend tasks
- [ ] Replace generic `Failed to fetch` upload error with actionable message
- [ ] Preserve clear attachment error state in the UI
- [ ] Show meaningful reason when upload fails
- [ ] Ensure successful upload transitions to usable assistant context

### Acceptance criteria
- [ ] Uploading a PDF no longer causes a backend 500
- [ ] The UI shows a healthy uploaded attachment state
- [ ] The assistant can answer “what kind of document is this?”
- [ ] The assistant can answer “what deadlines matter?”
- [ ] The assistant can create tasks from document content or explicitly say none were found

---

## 2) Runtime / Approval Failure Visibility

### Goals
- [ ] No silent command-center runtime failures
- [ ] Approval failures are visible in-thread
- [ ] Stream failures leave a durable failed-run artifact
- [ ] Intelligence rail failures are visible and retryable

### Likely targets
- [ ] `frontend/hooks/useCommandCenter.ts`
- [ ] assistant transcript/runtime card components
- [ ] approval card components
- [ ] learning/recommendation side-rail components

### Tasks
- [ ] Wrap approval confirm path in explicit try/catch
- [ ] Wrap run decision path in explicit try/catch
- [ ] Insert durable transcript/runtime failure artifact on confirm/decision failure
- [ ] Preserve or clearly reset stale pending cards after failure
- [ ] Replace disappearing stream placeholders with explicit failure state
- [ ] Add visible error states to intelligence rail requests
- [ ] Add retry affordances where practical

### Acceptance criteria
- [ ] Failed confirm action produces visible in-thread explanation
- [ ] Failed run decision produces visible in-thread explanation
- [ ] Stream failure does not silently vanish from transcript
- [ ] User can tell what executed, what failed, and what remains pending

---

## 3) Calendar / Task / Timeline Operator Loop

### Goals
- [ ] Scheduling works correctly
- [ ] Rescheduling/editing exists where expected
- [ ] Recovery tasks preserve exact context
- [ ] Offline providers do not expose misleading creation flows

### Likely targets
- [ ] `frontend/app/calendar/page.tsx`
- [ ] `frontend/app/leads/[id]/page.tsx`
- [ ] `frontend/app/tasks/page.tsx`
- [ ] `frontend/app/pipeline/page.tsx`

### Tasks
- [ ] Fix lead calendar prefill so `end = start + default duration`
- [ ] Add edit/reschedule path for existing events/tasks/follow-ups where appropriate
- [ ] Make calendar item type distinctions clearer (event vs task vs follow-up)
- [ ] Preserve exact pipeline/deal context when creating recovery tasks
- [ ] Make `Open Record` return to exact originating record when possible
- [ ] Disable or clearly gate `New Event` when provider is offline
- [ ] Ensure surfaces refresh after schedule/task mutations

### Acceptance criteria
- [ ] Calendar prefill never produces nonsense end times
- [ ] Existing relevant schedule items can be edited/rescheduled
- [ ] Provider offline state does not mislead users into dead-end create flows
- [ ] Recovery tasks reopen the specific source deal/card

---

## 4) CRM Consistency and Speed-Layer Safety

### Goals
- [ ] Lead stages are consistent across all CRM surfaces
- [ ] Quick actions are predictable
- [ ] Fast-action modals include human context
- [ ] Notes/intelligence controls are usable

### Likely targets
- [ ] `frontend/app/leads/[id]/page.tsx`
- [ ] `frontend/app/leads/page.tsx`
- [ ] `frontend/components/address-book/AddressBookPage.tsx`
- [ ] `frontend/components/leads/LeadQuickActions.tsx`

### Tasks
- [ ] Define one canonical lead stage list and reuse it everywhere
- [ ] Replace truncated lead-detail stage selector with canonical stage options
- [ ] Improve quick-flow modal header/body with name, phone, email, and context
- [ ] Normalize completion behavior for row/header/sticky quick actions
- [ ] Improve intelligence note delete affordance (size, label, spacing)
- [ ] Verify activity + intelligence surfaces remain synchronized after note operations

### Acceptance criteria
- [ ] Lead detail uses the same valid stages as other CRM surfaces
- [ ] Similar actions behave consistently regardless of entry point
- [ ] Quick-flow modal makes it obvious who the action targets

---

## 5) Deal Intelligence Exposure

### Goals
- [ ] Rich timeline/risk intelligence is visible on lead detail
- [ ] Missing actions are actionable, not just descriptive
- [ ] Timeline updates after related mutations

### Likely targets
- [ ] `frontend/components/leads/DealTimelinePanel.tsx`
- [ ] `frontend/app/leads/[id]/page.tsx`

### Tasks
- [ ] Integrate `DealTimelinePanel` into lead detail page
- [ ] Expose milestones, missing actions, risks, and next-best actions more prominently
- [ ] Add direct remediation links/actions from risks and missing actions
- [ ] Validate recompute after tasks/docs/stage/calendar mutations

### Acceptance criteria
- [ ] Lead detail shows rich timeline panel instead of summary-only intelligence
- [ ] Missing actions and risks support follow-through actions
- [ ] Timeline state updates after relevant changes

---

## 6) Automation / Auto Mode Trust Layer

### Goals
- [ ] Automation review supports full intervention set
- [ ] Manual / Assist / Auto behavior is clearly explained
- [ ] Auto-executed actions are visible and auditable

### Likely targets
- [ ] `frontend/app/automation/page.tsx`
- [ ] automation review item components
- [ ] mode indicator / audit trail surfaces

### Tasks
- [ ] Expose `pause_automation` and `mark_manual` in the UI if backend already supports them
- [ ] Improve review-item rationale and blocked-state explanation
- [ ] Clarify what each mode auto-executes vs requires approval
- [ ] Surface auto-executed actions in the UI/audit trail
- [ ] Improve pause/resume/manual handoff UX

### Acceptance criteria
- [ ] Review queue supports approve/discard/pause/manual control
- [ ] Users can tell why an automation item is pending or blocked
- [ ] Users can see what the system auto-executed

---

## 7) Finance / Downloads Discoverability

### Goals
- [ ] Finance comparison tools are easier to discover
- [ ] Downloads/artifacts stay clearly reusable

### Tasks
- [ ] Surface comparison-heavy finance tools more prominently
- [ ] Reduce dependence on collapsed sections for important comparison features
- [ ] Verify file browsing/opening/downloading remains smooth
- [ ] Verify generated files are easy to identify and reuse in downstream flows

### Acceptance criteria
- [ ] Scenario comparison UX is easy to discover
- [ ] Artifact shelf remains usable and operationally clear

---

## 8) Shell Script / WSL Reliability

### Goals
- [ ] Backend and frontend dev launchers work in Linux/WSL
- [ ] No CRLF shell breakage

### Likely targets
- [ ] `backend/run-dev.sh`
- [ ] frontend shell scripts
- [ ] repo `.gitattributes`

### Tasks
- [ ] Convert shell scripts to LF
- [ ] Add `.gitattributes` to enforce LF for shell scripts
- [ ] Re-test local startup in WSL/Linux

### Acceptance criteria
- [ ] No `/usr/bin/env: bash\r` failures
- [ ] Dev launch scripts work in Linux/WSL

---

## Definition of Done

Before closing the QA remediation pass:
- [ ] Critical document workflow is repaired
- [ ] Runtime/approval failures are visible and understandable
- [ ] Scheduling/rescheduling flow is trustworthy
- [ ] CRM state is consistent across surfaces
- [ ] Rich deal intelligence is exposed where operators need it
- [ ] Automation controls feel like a real operator console
- [ ] Dev scripts work in WSL/Linux

---

## Suggested Codex Working Order

- [ ] Batch 1: Documents
- [ ] Batch 2: Runtime / approvals
- [ ] Batch 3: Calendar / tasks / timeline loop
- [ ] Batch 4: CRM consistency
- [ ] Batch 5: Deal intelligence exposure
- [ ] Batch 6: Automation trust layer
- [ ] Batch 7: Finance / downloads polish
- [ ] Batch 8: WSL/dev script cleanup
