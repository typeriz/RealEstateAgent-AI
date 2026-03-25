# Lead Thread Reply Suggestions

## Purpose
Embedded reply suggestions help agents answer faster without leaving the lead conversation thread.

## Backend
- Route: `POST /api/leads/{lead_id}/reply-suggestions`
- Service: `backend/app/services/reply_suggestions.py`
- Inputs:
  - `tone`
  - `strategy`
  - `count`
- Output:
  - 2 to 4 structured reply suggestions with text, strategy, tone, confidence, and source context

## Generation approach
- Deterministic lead-thread suggestions come first
- Existing provider-aware AI refinement is used when a configured provider is available
- If the provider is unavailable, fallback suggestions still return immediately

## Thread UX
- Suggestions appear directly above the lead thread composer
- Agents can:
  - use a suggestion
  - append it
  - copy it
  - regenerate
  - hide the panel

## Current strategy modes
- Auto
- Qualify
- Book
- Finance
- Re-engage
- Follow-up
