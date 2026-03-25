# AI Assistant Implementation Plan

## Architecture Summary
- Frontend: Next.js 14 App Router, React 18, TypeScript, CSS modules, shared shell/navigation/theme system.
- Backend: FastAPI, SQLAlchemy, Pydantic v2, SQLite-first local development.
- Runtime shape: command-center style multi-surface app for dashboard, workspace, leads, listings, pipeline, tasks, MLS, mail, and calendar.
- Current auth reality: backend JWT endpoints exist, but the main frontend flows do not run through a real login/session layer yet. Assistant rollout is demo-first with `user_id`-ready persistence.

## What Already Existed
- Existing assistant UI lived only inside workspace and was limited to listing-copy style prompt/response chat.
- Existing assistant backend supported only a plain `/api/assistant/chat` response with direct provider-specific logic and deterministic fallback copy.
- Existing product surfaces already supported tasks, leads, listings, notifications, pipeline, local calendar/mail pages, and provider mail/calendar integrations.

## Broken / Placeholder / Missing Areas Found
- No provider abstraction for OpenAI vs Moonshot vs Ollama.
- No session/message persistence for assistant history.
- No action/tool registry or confirmation flow.
- No global assistant shell or route-aware navigation actions.
- README and `.env.example` were stale relative to current runtime and assistant/provider setup.
- Frontend auth is not yet wired into normal usage, so user-bound assistant state had to remain nullable and future-friendly.
- Legacy/dead UI remains, especially `frontend/components/QuickActions.tsx`, which does not match the active design system.

## Implemented Phase Notes
### Phase 1
- Added this architecture summary and implementation note file.

### Phase 2
- Added provider-agnostic assistant runtime scaffolding for OpenAI, Moonshot/Kimi, Ollama, and deterministic fallback.
- Added assistant persistence models for sessions, messages, actions, preferences, local calendar events, and email drafts.

### Phase 3
- Added session/message/action assistant endpoints.
- Added tool execution flow for tasks, reminders, calendar events, email drafts, navigation, lead summaries, lead follow-up drafts, note attachment, contact search, and property search.
- Added compatibility support for the older `/api/assistant/chat` route by routing it through the new orchestrator.

### Phase 4
- Added first-class Ollama backend support with health-aware provider status and model selection.

### Phase 5
- Added a persistent global assistant shell in the frontend with route-aware context, action cards, confirmation buttons, provider settings, and suggested prompts.

### Phase 6
- Added assistant preferences and persistent session/message history.
- Added assistant action audit rows for assistant-triggered operations.

### Phase 7
- High-risk actions now go through explicit confirmation before execution.
- All assistant tool payloads are schema-validated on the backend.

### Phase 8
- Global assistant shell follows the existing premium command-center styling and works with current theme tokens.

## Latest Implementation Note
- Completed the first working vertical slice on 2026-03-24.
- The assistant is now globally available, session-backed, provider-agnostic, tool-aware, and compatible with the legacy `/api/assistant/chat` entrypoint.
- Workspace no longer depends on a separate assistant-only panel for listing operations; it now launches the shared global assistant with listing-aware context.
- Added assistant response streaming over SSE, provider-backed mail send and calendar creation endpoints, merged local/provider calendar visibility, and workflow-aware mail/calendar screens that can open assistant-created drafts and events directly.
