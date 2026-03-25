# Proactive Assistant System

## Purpose
The proactive assistant adds a quiet recommendation layer across the app so the product surfaces useful next moves before the agent asks.

## Architecture
- Detection is deterministic and backend-driven in `backend/app/services/proactive_assistant.py`.
- Recommendation state reuse stays in the existing recommendation state store, so `snooze`, `dismiss`, and `complete` work through the current `/api/recommendations/{id}/state` endpoint.
- Shared state filtering now lives in `backend/app/services/recommendation_state_service.py`.
- Recommendations are fetched from `GET /api/proactive/recommendations`.

## First trigger batch
- Lead reply needed after inbound message
- Missing financing status for active leads
- Missing timeline for active leads
- Appointment-ready lead
- Financing/affordability question detected
- Stale nurture lead
- Overdue high-value task
- Offer stage with no next action
- Pending deal risk
- Showing follow-up gap
- Recent uploaded PDF ready for review

## Surfacing
- Dashboard: `Assistant Priorities`
- Leads: compact in-thread proactive cards
- Command Center: `Recommended now` feed above chat

## Notes
- Prioritization is rule-based first and intentionally conservative.
- Recommendations are capped per entity to avoid noisy duplicate suggestions.
- The system is designed to expand with more triggers without changing the UI contract.
