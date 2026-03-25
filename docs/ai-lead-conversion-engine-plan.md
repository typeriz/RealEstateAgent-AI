# AI Lead Conversion Engine

## Architecture Audit

### Existing insertion points
- Frontend already had a `Leads` list page, a rich `/leads/[id]` detail route, `Mail`, `Tasks`, `Calendar`, and the `Agent Command Center`.
- Backend already had `Lead`, `LeadInteraction`, `Task`, assistant sessions/messages, mail drafts, and provider-aware assistant services for OpenAI, Moonshot/Kimi, Ollama, and deterministic fallback.
- Existing gaps:
  - lead scoring was shallow and stage-only
  - qualification data was not modeled explicitly
  - follow-up logic was limited to a generic draft helper
  - lead list UI was CRM-style preview, not a conversion inbox
  - there was no unified conversion state for tags, readiness, sequence, or next-best-action cards

## What Was Added

### Backend
- Extended `Lead` persistence with:
  - `tags`
  - `qualification_summary`
  - `ai_summary`
  - `score_details`
  - `next_best_actions`
  - `follow_up_sequence`
  - `appointment_intent`
  - `unread_count`
  - `last_inbound_at`
- Extended `LeadInteraction` with:
  - `direction`
  - `channel`
  - `interaction_metadata`
- Added `app/services/lead_conversion.py` to centralize:
  - qualification extraction
  - Hot/Warm/Cold scoring
  - score reason generation
  - AI summary generation
  - follow-up sequence state
  - appointment readiness
  - next-best-action generation
  - context-aware draft generation for email and text
- Enriched `/api/leads` and `/api/leads/{id}` so lead records now return:
  - unread/reply-needed state
  - latest message preview
  - AI summary
  - tags
  - score details
  - qualification snapshot
  - follow-up sequence
  - appointment intent
  - conversation messages
  - next-best-action list
- Added `POST /api/leads/{id}/smart-drafts/generate` for AI-first email/text draft generation.

### Frontend
- Rebuilt `/leads` into an AI-first conversion cockpit with:
  - inbox-style lead list
  - reply-needed and unread indicators
  - SMS-style conversation thread
  - qualification/readiness snapshot
  - smart follow-up sequence panel
  - AI email/text draft generator
  - next-best-action cards with task/schedule/draft actions
  - lead intake form for new inbound leads
- Kept `/leads/[id]` as the deeper CRM workspace for full record management.

## Assumptions
- This rollout remains demo-first and uses deterministic lead intelligence by default, with existing provider-backed assistant infrastructure available for future LLM enhancement.
- No silent sending was added; generated drafts remain reviewable.
- Existing lead detail, mail, task, and assistant flows were preserved instead of replaced.

## Next Recommended Batch
- Add true inbound source adapters for Zillow/Facebook/manual website ingestion.
- Add explicit follow-up sequence templates editable in the UI.
- Add real send hooks for SMS providers.
- Feed lead conversion summaries directly into the Agent Command Center thread memory.

## Follow-On Batch Completed

### Backend additions
- Added source-aware inbound lead intake via `POST /api/leads/intake` with normalized adapters for:
  - Zillow
  - Facebook Lead Ads
  - website leads
  - manual intake
- Added sequence template management:
  - `GET /api/leads/sequence-templates`
  - `PUT /api/leads/sequence-templates/{id}`
- Added provider-ready SMS hooks:
  - `GET /api/integrations/sms`
  - `POST /api/integrations/sms/send`
- Added Twilio-ready env config with local preview fallback.

### Frontend additions
- Lead intake on `/leads` now routes through the inbound adapter pipeline instead of bypassing it.
- Sequence templates are editable directly in the leads conversion workspace.
- Text drafts can now hand off through the SMS integration hook from the lead draft generator.
- Command Center now consumes pending lead context and renders lead-memory context cards when launched from a lead.

### Assumptions
- SMS uses local preview by default and only sends live when Twilio credentials are configured.
- Sequence templates are editable and persistent, but the current automation remains review-first rather than silent auto-send.

## Automation Execution Batch Completed

### Backend additions
- Added source webhook ingestion at `POST /api/leads/webhooks/{source}` so provider payloads can land directly in the conversion pipeline.
- Added real sequence execution at `POST /api/leads/automation/run`, including touchpoint advancement, due-draft creation, and optional SMS auto-send when explicitly enabled.
- Added SMS timeline sync routes:
  - `POST /api/integrations/sms/send`
  - `POST /api/integrations/sms/inbound`
- Sequence state now persists template id, current step index, execution status, and last executed timestamp instead of collapsing back to generic stage-only cadence data.

### Frontend additions
- Added a `Run Sequence Automation` control to `/leads` so the conversion desk can execute due follow-ups immediately.
- The sequence panel now shows execution status and last touchpoint activity.
- SMS send from lead drafts now syncs directly into the lead timeline without duplicate logging.

### Assumptions
- Auto-send remains off by default and is controlled by backend configuration.
- Webhook secret validation is optional until `LEAD_WEBHOOK_SECRET` is configured.

## Scheduler + Delivery Batch Completed

### Backend additions
- Added persistent automation worker runtime state in `automation_runtime.json`, including last run timestamps, last error, and the last sequence summary.
- Added SMS delivery-state updates that now attach back to the original outbound interaction when the external provider returns a matching message id.
- Added provider-specific webhook validation helpers for shared-secret, Facebook, and Twilio flows.

### Frontend additions
- Lead conversation threads now render SMS delivery state directly on message bubbles so agents can see queued, review required, delivered, or failed statuses in-line.

### Docs
- Added provider-specific webhook examples in `docs/lead-webhook-examples.md` for Zillow, Facebook, website, and Twilio payloads.

## Operator Console Batch Completed

### Backend additions
- Added persisted worker runtime controls for global enable/disable and interval updates.
- Added `/api/automation/performance` for per-lead automation reporting.
- Expanded provider onboarding metadata with full webhook URLs, env readiness, and checklist data.

### Frontend additions
- Automation page now includes:
  - runtime controls for worker enable/disable and interval
  - per-lead automation reporting cards
  - onboarding cards with copy-to-clipboard webhook URLs and env checklists
