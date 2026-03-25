# Auto-Send + Smart Follow-Up Guardrails

## Summary
- Extends the existing lead sequence worker instead of adding a second automation system.
- Uses persisted automation preferences to control send mode:
  - `manual_only`
  - `review_before_send`
  - `safe_auto_send`
- Evaluates each due follow-up step through a deterministic guardrail layer before it can send.

## Guardrail decisions
- `auto_send`: low-risk touchpoint can send automatically.
- `review_required`: message is queued for human approval.
- `paused`: automation should back off for this lead.
- `blocked`: stop automation because context is not safe.
- `manual_only`: automation may draft, but the agent remains fully manual.

## First-pass guardrails
- opt-out language
- negative sentiment
- financing-sensitive questions
- contract/compliance-adjacent questions
- too many unanswered outbound messages
- missing provider / missing phone for SMS
- lead-level manual takeover
- unsupported automation strategy

## UI surfaces
- Leads thread:
  - sequence mode, pause/block/review state
  - approve/send for queued automation drafts
  - pause/resume/manual takeover controls
- Automation page:
  - automation mode controls
  - safe auto-send toggles
  - max unanswered outbound limit
  - review queue
  - worker summary includes queued / blocked counts

## Persistence approach
- Lead sequence runtime remains in `lead.follow_up_sequence` JSON.
- Queued draft review metadata is stored on each `followup_draft`.
- Automation preference changes remain in `automation_preferences.json`.
- Human-readable audit entries are appended to `automation_log.json`.
