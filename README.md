# RealEstateAgent AI

RealEstateAgent AI is a single-user-first real estate operations workspace built with Next.js and FastAPI. It combines CRM, listings, finance tools, managed files, transaction monitoring, and a local-first AI assistant into one application.

User-facing documentation:

- [User Manual](docs/user-manual.md)

## What The App Can Do

### AI Assistant and Workflow Orchestration

- Run an AI command center at `/command-center` for multi-step operational help.
- Use a local Ollama-backed assistant named `Ziza`.
- Read lead, listing, task, calendar, mail, and managed-download context before responding.
- Analyze uploaded documents, compare document content, summarize findings, and stage follow-up work.
- Draft follow-up actions such as tasks, notes, mail, reminders, and operational next steps.
- Open workflows directly from assistant context and drive quick actions from the app shell.
- Stop an in-flight streamed assistant response from the UI when needed.

### Daily Operations

- Show a "Today" dashboard at `/dashboard` with priorities, active queues, recommendations, and work summaries.
- Surface alerts and recommendations in `/notifications`.
- Track due and overdue work in `/tasks`.
- Review deal movement and pipeline health in `/pipeline`.
- Monitor active transaction health, missing-doc coverage, upcoming obligations, and recent deal updates in `/transactions`.

### CRM and Lead Management

- Manage leads at `/leads`.
- Open full lead records at `/leads/[id]`.
- Use `/leads/studio` for faster drafting and workflow execution.
- Track lead stage, notes, interactions, follow-up drafts, tasks, and timeline context.
- Trigger quick lead actions such as note, task, email, text, scheduling, and AI summary workflows.
- Keep a separate `/address-book` contact directory.

### Listings and Inventory

- Manage internal listings at `/workspace`.
- Create listings at `/listings/new`.
- Open listing detail pages at `/listings/[id]`.
- Use the listing workspace and studio flows to prepare property copy and listing materials.
- Browse external MLS inventory at `/mls`.
- Save MLS searches, refresh watches, track opportunities, attach leads, promote MLS records into workflow, and create tasks from external listings.

### Mail, Calendar, and Documents

- Use `/mail` for inbox, drafts, compose flows, and attachment-aware sending.
- Connect Gmail or Outlook through the integrations API.
- Manage signature settings and proposal-linked email drafts.
- Use `/calendar` for events, scheduling, and follow-up timing.
- Store generated and uploaded artifacts in `/downloads`.
- Keep managed downloads available to both the UI and the assistant.

### Finance and Proposals

- Use `/finance` for mortgage and affordability calculators.
- Compare fixed and ARM scenarios.
- Create finance proposal sheets and proposal-linked artifacts through the backend integrations and downloads workflows.

### Billing and Product Controls

- Use `/billing` to view plan state, usage, invoices, Stripe checkout, and Stripe portal access.
- Run in `single_user_mode` by default.
- Keep authentication, session management, and billing active while multi-user brokerage flows stay disabled.

## Current Frontend Surface

### Primary user-facing routes

- `/` redirects to `/command-center`
- `/command-center` AI command center
- `/dashboard` daily priorities
- `/workspace` internal listings workspace
- `/workspace/studio` workspace studio surface
- `/transactions` transaction monitor
- `/calendar` event and schedule workspace
- `/mail` inbox and draft workflow
- `/downloads` managed file shelf
- `/finance` mortgage workspace
- `/leads` CRM list
- `/leads/[id]` lead detail
- `/leads/studio` drafting and follow-through workspace
- `/address-book` contacts directory
- `/pipeline` deal pipeline board
- `/tasks` task queue
- `/notifications` alert center
- `/billing` billing and subscription
- `/mls` external inventory and watch workflows
- `/listings` listing index
- `/listings/new` listing creation
- `/listings/[id]` listing detail
- `/properties/[id]` property route alias/detail entry
- `/login` authenticated sign-in

### Present in the app but intentionally limited in single-user mode

- `/automation` exists, but the page presents an unavailable state in single-user mode and the underlying brokerage automation controls are hidden from normal navigation.
- `/team` exists, but the page presents an unavailable state in single-user mode and `/api/team/*` is disabled.
- `/invite/[token]` exists, but invite acceptance is disabled in single-user mode.

## Current Backend API Surface

Mounted API groups in `backend/app/main.py`:

- `/api/health`
- `/api/assistant`
- `/api/auth`
- `/api/automation`
- `/api/billing`
- `/api/dashboard`
- `/api/downloads`
- `/api/history`
- `/api/integrations`
- `/api/investments`
- `/api/leads`
- `/api/listings`
- `/api/mls`
- `/api/notifications`
- `/api/pipeline`
- `/api/proactive`
- `/api/recommendations`
- `/api/workspace/views`
- `/api/tasks`
- `/api/team`
- `/api/transactions`

Not every API group has a dedicated top-level page today. Some support the assistant, dashboards, saved searches, or future product surfaces.

## Single-User Mode

The repo currently defaults to a single-user build:

- `SINGLE_USER_MODE=true` in backend/frontend configuration
- login remains enabled
- registration is disabled
- invite creation and acceptance are disabled
- direct team-management routes are disabled
- brokerage UI is hidden from the primary shell

This keeps the data model scoped for future multi-user/brokerage work without exposing those workflows in the current product.

## Assistant and Integration Defaults

- assistant name: `Ziza`
- default AI provider: `ollama`
- default local model: `gemma4-26b-unsloth:latest`
- local Ollama base URL: `http://172.19.208.1:11434`
- mail provider support: Gmail and Outlook OAuth
- finance proposal and managed-download workflows are integrated into mail/download flows

## Tech Stack

### Frontend

- Next.js 14 App Router
- React 18
- TypeScript
- CSS Modules
- Jest + Testing Library
- Playwright scripts for smoke and E2E checks

### Backend

- FastAPI
- SQLAlchemy
- Pydantic v2
- PostgreSQL
- pgvector
- local-first Ollama integration

## Local Development

### Prerequisites

- Node.js 18+
- Python 3.10+
- PostgreSQL 16 with pgvector
- WSL Ubuntu if you are using the local workstation setup described below

### Backend

Start the API:

```bash
./backend/run-dev.sh
```

Run focused backend tests with the project venv:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest <test-path>
```

### Frontend

Install frontend dependencies and start the app:

```bash
cd frontend
npm install
./run-dev.sh
```

### Default local URLs

- frontend: `http://localhost:3000`
- backend API: `http://localhost:8000`
- Swagger docs: `http://localhost:8000/docs`

### Database notes

- the app uses PostgreSQL locally by default
- SQLite runtime fallback is not supported
- default local database URL:
  - `postgresql+psycopg2://realestate:realestate@127.0.0.1:5432/realestate_ai`

If PostgreSQL is running inside WSL Ubuntu on the local workstation, start it with:

```powershell
wsl -d Ubuntu -u root service postgresql start
```

### Important config defaults

See:

- `backend/.env.example`
- `backend/app/core/config.py`
- `frontend/lib/productMode.ts`

Notable defaults:

- `SEED_DEMO_DATA=true`
- `SINGLE_USER_MODE=true`
- `LLM_MODEL=gemma4-26b-unsloth:latest`

## Project Structure

```text
backend/
  app/
    api/routes/
    core/
    db/
    middleware/
    models/
    schemas/
    services/
  migrations/
  tests/
frontend/
  app/
  components/
  hooks/
  lib/
  types/
docs/
```

## Notes

- The README describes the current checked-in product surface, not every future/brokerage workflow the codebase may eventually support.
- Some older backend domains such as team, automation, investments, proactive, and recommendations also support internal assistant or dashboard behavior even when they are not all exposed as first-class top-level UI destinations.
