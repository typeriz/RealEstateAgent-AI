# RealEstateAgent AI

RealEstateAgent AI is a premium real estate agent productivity app built on Next.js and FastAPI. It helps agents manage listings, leads, tasks, pipeline activity, calendar work, email drafts, managed files, and an advanced AI assistant/copilot from one operating-system-style dashboard.

## Current Product Surface

Active routes:
- `/` AI Command Center (Unified Intelligence Layer)
- `/dashboard` Daily operating dashboard
- `/workspace` Listings workspace + AI listing studio
- `/address-book` CRM & Contacts management
- `/calendar` System calendar surface
- `/downloads` Managed file shelf for generated artifacts
- `/mail` Inbox + provider-connect surface
- `/listings/[id]` Property detail
- `/leads` CRM surface
- `/pipeline` Deal pipeline board
- `/tasks` Follow-up and reminders
- `/automation` AI Operator & Autopilot Control Center

Active backend API groups:
- `/api/health`
- `/api/dashboard`
- `/api/listings`
- `/api/leads`
- `/api/tasks`
- `/api/pipeline`
- `/api/history`
- `/api/auth`
- `/api/assistant` (ReAct orchestration)
- `/api/downloads`
- `/api/integrations`
- `/api/investments`

## Stack

Frontend:
- Next.js 14 App Router
- React 18
- TypeScript
- Custom CSS modules (premium design system)

Backend:
- FastAPI
- SQLAlchemy (SQLite-first)
- Pydantic v2
- ReAct orchestration framework
- PyMuPDF for PDF text extraction

## Core Features

- **AI Command Center**: A stateful operating layer with ReAct-style orchestration for multi-step workflows, approvals, and tool-driven follow-through.
- **PDF Intelligence Pipeline**: Uploaded PDFs are ingested with PyMuPDF, stored as managed documents, and made available to the assistant for summaries, Q&A, and downstream actions.
- **Managed Downloads Shelf**: Generated spreadsheets, PDFs, CSV exports, and workflow artifacts are stored in a first-class downloads system with metadata, search, open/download actions, and assistant access.
- **Finance Scenario Comparisons**: Mortgage tooling supports multi-scenario comparisons, including fixed-rate and ARM variants, with structured result cards in the Command Center.
- **Lead CRM**: Full lifecycle lead management with interaction history, follow-up drafting, stage tracking, and assistant-aware context.
- **AI Listing Studio**: Draft high-converting property descriptions for MLS, Zillow, or Redfin from uploaded photos.
- **Premium UI**: Glassmorphic, high-contrast UI built with reusable tokens and focused on fast operational workflows.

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

```powershell
cd frontend
npm install
npm run dev
```

### App URLs

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Swagger docs: `http://localhost:8000/docs`

## AI Assistant (ReAct Orchestration)

The assistant uses a ReAct (Reasoning and Acting) workflow that allows it to:
1. **Analyze** the user's intent.
2. **Select** the right tools (lead lookup, calendar updates, downloads, email workflows, and more).
3. **Observe** tool outputs and decide whether more steps are needed.
4. **Execute** follow-up actions until the task is complete.

### Advanced Features

- **Document-Aware Reasoning**: Retrieves uploaded document content before responding so the assistant can summarize, answer questions, and create follow-up work from attached PDFs.
- **Managed File Access**: The assistant can list recent downloads, find generated artifacts, reference the latest file, and attach managed files into email workflows.
- **Finance Workflow Support**: Structured finance actions can return scenario arrays so users can compare multiple mortgage options in one response.
- **Operational Context**: The assistant stays grounded in active app entities such as leads, tasks, files, and conversations to support multi-step work.

### Capabilities

- **Multi-step Reasoning**: Handles complex requests like "Find my top leads from yesterday and draft follow-up emails for each."
- **Contextual Awareness**: Maintains state across interactions and uses tool outputs to plan the next best step.
- **Safety Rails**: Implements validation and approval checks for higher-risk tool executions.
- **Direct Navigation**: Can trigger UI navigation and open specific modules based on conversation.

### Supported Providers

- **OpenAI** (OpenAI-compatible models)
- **Moonshot / Kimi** (OpenAI-compatible)
- **Ollama** (local execution)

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
  app/ (includes address-book/ and downloads/)
  components/
    command-center/ (advanced AI chat components)
    downloads/ (managed file shelf components)
    system/ (UserProfile, Navigation, etc.)
  lib/
  types/
```
