# RealEstateAgent AI Harness Notes

## Software shape

RealEstateAgent AI is a Next.js + FastAPI application with the primary business
logic implemented behind authenticated REST endpoints.

For an agent-native CLI, the right integration layer is the backend API, not the
frontend components.

## Backend API groups used by this harness

- `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/auth/logout`
- `GET /api/health`
- `GET/POST /api/assistant/sessions`
- `GET /api/assistant/sessions/{session_id}`
- `POST /api/assistant/sessions/{session_id}/messages`
- `GET /api/assistant/sessions/{session_id}/runs/active`
- `GET /api/assistant/sessions/{session_id}/runs/{run_id}`
- `POST /api/assistant/sessions/{session_id}/runs/{run_id}/decision`
- `GET /api/leads`
- `GET /api/leads/{lead_id}`
- `GET /api/listings`
- `GET /api/listings/{listing_id}`
- `GET /api/tasks`
- `GET /api/tasks/{task_id}`
- `POST /api/tasks`
- `PUT /api/tasks/{task_id}`
- `GET /api/downloads`
- `GET /api/downloads/{download_id}`
- `GET /api/downloads/{download_id}/file`
- `POST /api/downloads/{download_id}/attach`
- `GET /api/integrations/mail`
- `GET /api/integrations/mail/messages`
- `GET /api/integrations/mail/drafts`
- `GET /api/integrations/mail/drafts/{draft_id}`
- `POST /api/integrations/mail/drafts`
- `POST /api/integrations/mail/drafts/{draft_id}/send`
- `DELETE /api/integrations/mail/drafts/{draft_id}`

## CLI design choices

- Default interaction model is a REPL with persisted auth and assistant session state.
- Subcommands remain available for scripting and pipelines.
- `--json` is first-class so coding agents can parse outputs reliably.
- Assistant commands support raw context injection through `--context-json` or
  `--context-file` so the CLI can drive page-aware and goal-pack flows without
  needing the browser UI.

## State model

Persisted session state includes:

- current auth token
- current user summary
- last active assistant session id
- last active assistant run id
- last used base URL

This is saved with locked JSON writes to support concurrent agent usage.
