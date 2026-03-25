# RealEstateAgent AI

RealEstateAgent AI is a premium real estate agent productivity app built on Next.js and FastAPI. It helps agents manage listings, leads, tasks, pipeline activity, calendar work, email drafts, and an AI assistant/copilot from one operating-system-style dashboard.

## Current Product Surface

Active routes:
- `/` landing / command center
- `/dashboard` daily operating dashboard
- `/workspace` listings workspace + AI listing studio
- `/calendar` system calendar surface
- `/mail` inbox + provider-connect surface
- `/listings/[id]` property detail
- `/leads` CRM surface
- `/pipeline` deal pipeline board
- `/tasks` follow-up and reminders

Active backend API groups:
- `/api/health`
- `/api/dashboard`
- `/api/listings`
- `/api/leads`
- `/api/tasks`
- `/api/pipeline`
- `/api/history`
- `/api/auth`
- `/api/assistant`
- `/api/integrations`
- `/api/investments`

## Stack

Frontend:
- Next.js 14 App Router
- React 18
- TypeScript
- Custom CSS modules and shared UI primitives

Backend:
- FastAPI
- SQLAlchemy
- Pydantic v2
- SQLite by default for local development

Notes:
- The current working baseline is SQLite-first.
- Older docs in the repo may mention Tailwind, shadcn, Postgres, Redis, and Stripe. Those are not the active runtime requirements for the current app.

## Core Features

- Dashboard with active listings, new leads, pending deals, pipeline value, and tasks due today
- Listing inventory with search/filtering and property detail views
- Lead CRM with stages, interaction history, reminders, and AI follow-up drafting
- Deal pipeline with stage progression and deal value tracking
- Task/reminder layer tied to leads, listings, and pipeline work
- AI listing studio for MLS/Zillow/Redfin draft/export copy from uploaded photos
- OpenStreetMap-based location preview without requiring map billing/API keys

## Local Development

### Prerequisites

- Node.js 18+
- Python 3.10+

### Backend

```powershell
cd backend
$env:PYTHONPATH="C:\path\to\realestateagent-ai\backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend

If `npm` is available in your shell:

```powershell
cd frontend
npm install
npm run dev
```

If `npm` is not on `PATH`, use the Node executable directly:

```powershell
cd frontend
& "C:\Program Files\nodejs\node.exe" node_modules\next\dist\bin\next dev
```

### App URLs

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Swagger docs: `http://localhost:8000/docs`

## Validation

Backend tests:

```powershell
$env:PYTHONPATH="C:\path\to\realestateagent-ai\backend"
python -m pytest backend\tests -q
```

Frontend build:

```powershell
cd frontend
& "C:\Program Files\nodejs\node.exe" node_modules\next\dist\bin\next build
```

If Next dev shows stale chunk/module errors:

```powershell
Stop-Process -Id <frontend_pid> -Force
cmd /c rmdir /s /q frontend\.next
cd frontend
& "C:\Program Files\nodejs\node.exe" node_modules\next\dist\bin\next dev
```

## AI Assistant

The app now includes a persistent AI assistant shell available across the application. The assistant can:
- answer workflow questions in chat
- create and update tasks
- create reminders
- schedule local calendar events
- draft emails and follow-up replies
- summarize lead context
- search contacts and properties
- navigate to supported app modules

The assistant is backend-orchestrated and provider-agnostic. The frontend never talks directly to model vendors.

### Supported Providers

- `openai`
- `moonshot` / Kimi via OpenAI-compatible endpoint
- `ollama`
- deterministic backend fallback

### Assistant Endpoints

- `POST /api/assistant/sessions`
- `GET /api/assistant/sessions/{id}`
- `GET /api/assistant/sessions/{id}/messages`
- `POST /api/assistant/sessions/{id}/messages`
- `POST /api/assistant/sessions/{id}/actions/{action_id}/confirm`
- `GET /api/assistant/providers/status`
- `GET /api/assistant/preferences`
- `PUT /api/assistant/preferences`

The older `POST /api/assistant/chat` route remains as a compatibility shim.

### Provider Setup

Set provider env vars in `.env`:

```powershell
AI_PROVIDER=openai
AI_FALLBACK_PROVIDER=fallback

OPENAI_API_KEY=...
OPENAI_MODEL=gpt-4.1-mini

MOONSHOT_API_KEY=...
MOONSHOT_MODEL=kimi-k2-0711-preview
MOONSHOT_BASE_URL=https://api.moonshot.ai/v1

OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:9b
```

### Ollama

Ollama runs through the backend only. The frontend never connects to Ollama directly.

Example local setup:

```powershell
ollama serve
ollama pull qwen3.5:9b
```

Then set:

```powershell
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:9b
```

If Ollama is unavailable, provider status will show it as unhealthy and the assistant can fall back to the configured backup or deterministic mode.

## AI + Portal Scope

The app supports AI-assisted listing draft generation, AI follow-up drafting, and a general operations assistant.

Portal support is currently draft/export oriented:
- MLS-style copy
- Zillow/Redfin-style marketing copy
- email drafts and follow-up drafts

Direct third-party publication is still out of scope until official partner APIs and account-level auth are introduced.

## Persistence Notes

- The default database is SQLite in the backend directory.
- Uploaded listing images are stored under `backend/app/static/uploads`.
- Generation history is stored in the local `history/` directory as JSON.

## Project Structure

```text
backend/
  app/
    api/routes/
    core/
    db/
    models/
    schemas/
    services/
frontend/
  app/
  components/
  lib/
  types/
```
