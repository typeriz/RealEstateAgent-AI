# RealEstateAgent AI

RealEstateAgent AI is a premium real estate agent productivity app built on Next.js and FastAPI. It helps agents manage listings, leads, tasks, pipeline activity, calendar work, email drafts, and an advanced AI assistant/copilot from one operating-system-style dashboard.

## Current Product Surface

Active routes:
- `/` AI Command Center (Unified Intelligence Layer)
- `/dashboard` Daily operating dashboard
- `/workspace` Listings workspace + AI listing studio
- `/address-book` CRM & Contacts management
- `/calendar` System calendar surface
- `/mail` Inbox + provider-connect surface
- `/listings/[id]` Property detail
- `/leads` CRM surface
- `/pipeline` Deal pipeline board
- `/tasks` Follow-up and reminders

Active backend API groups:
- `/api/health`
- `/api/dashboard`
- `/api/listings`
- `/api/leads`
- `/api/tasks`
- `/api/pipeline`
- `/api/history`
- `/api/auth`
- `/api/assistant` (ReAct Orchestration)
- `/api/integrations`
- `/api/investments`

## Stack

Frontend:
- Next.js 14 App Router
- React 18
- TypeScript
- Custom CSS modules (Premium Design System)

Backend:
- FastAPI
- SQLAlchemy (SQLite-first)
- Pydantic v2
- ReAct (Reasoning + Acting) Orchestration Framework

## Core Features

- **AI Command Center**: A stateful, proactive Operating Intelligence Layer using a ReAct-style orchestration framework. It allows the assistant to reason over tool results autonomously and manage complex multi-step workflows.
- **Address Book**: Comprehensive contact management system integrated with the AI assistant for quick lookups and outreach.
- **Premium UI**: Modern, glassmorphic design system with a unified header containing system clock, theme toggle, and user profile management.
- **Dashboard**: Real-time overview of active listings, new leads, pending deals, and daily tasks.
- **AI Listing Studio**: Draft high-converting property descriptions for MLS, Zillow, or Redfin from uploaded photos.
- **Lead CRM**: Full lifecycle management with interaction history, automated follow-up drafting, and stage tracking.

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

The assistant has been upgraded to a **ReAct** (Reasoning and Acting) framework, allowing it to:
1.  **Analyze** the user's intent.
2.  **Select** appropriate tools (searching leads, updating calendar, etc.).
3.  **Observe** tool outputs and **Reason** whether more steps are needed.
4.  **Execute** follows-up actions autonomously until the task is complete.

### Capabilities
- **Multi-step Reasoning**: Handles complex requests like "Find my top leads from yesterday and draft follow-up emails for each."
- **Contextual Awareness**: Maintains state across interactions via the `assistant_orchestrator.py` service.
- **Safety Rails**: Implements validation and safety checks for all autonomous tool executions.
- **Direct Navigation**: Can trigger UI navigation and open specific modules based on conversation.

### Supported Providers
- **OpenAI** (GPT-4o, GPT-3.5-turbo)
- **Moonshot / Kimi** (OpenAI-compatible)
- **Ollama** (Local execution via Qwen 2.5/3.5, Llama 3)

## Project Structure

```text
backend/
  app/
    api/routes/
    core/
    db/
    models/
    schemas/ (Includes assistant_intelligence.py)
    services/ (Includes assistant_orchestrator.py, intelligence_brief.py)
frontend/
  app/ (Includes address-book/)
  components/
    command-center/ (Advanced AI chat components)
    system/ (UserProfile, Navigation, etc.)
  hooks/ (useDailyBrief, useCommandCenter)
  lib/
  types/
```

