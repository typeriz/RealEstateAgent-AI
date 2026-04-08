# RealEstateAgent AI

RealEstateAgent AI is a premium real estate agent productivity app built on Next.js and FastAPI. It helps agents manage listings, leads, tasks, pipeline activity, calendar work, email drafts, managed files, document intelligence, deal timelines, and an advanced AI assistant/copilot from one operating-system-style dashboard.

## Current Product Surface

Active routes:
- `/` Dashboard entry
- `/command-center` AI Command Center (Unified Intelligence Layer)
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
- `/api/recommendations`
- `/api/proactive`
- `/api/automation`
- `/api/team`

## Stack

Frontend:
- Next.js 14 App Router
- React 18
- TypeScript
- Custom CSS modules (premium design system)

Backend:
- FastAPI
- SQLAlchemy (PostgreSQL + pgvector local dev)
- Pydantic v2
- ReAct orchestration framework
- PyMuPDF for PDF text extraction

## Core Features

- **AI Command Center**: A stateful operating layer with ReAct-style orchestration for multi-step workflows, approvals, and tool-driven follow-through.
- **Speed Layer**: Quick actions, sticky lead/thread controls, keyboard-first command launching, bulk actions, and faster operator workflows layered on top of the AI command center.
- **Low-Risk Auto Mode**: Manual, Assist, and Auto modes with centralized action-risk classification so low-risk internal actions can auto-execute while risky external actions still route through approvals.
- **PDF Intelligence Pipeline**: Uploaded PDFs are ingested with PyMuPDF, stored as managed documents, and made available to the assistant for summaries, Q&A, and downstream actions.
- **Type-Aware Document Intelligence**: The assistant can detect likely document types such as loan estimates, purchase agreements, disclosure packages, inspection reports, addenda, title/escrow documents, and general property packets, then run specialized extraction logic.
- **Knowledge-Aware Document Comparison**: Uploaded documents can be compared against the California real estate knowledge base with grounded findings like `found`, `likely_found`, `unclear`, and `not_found`.
- **California Real Estate Knowledge Base**: A 500-entry California real estate starter knowledge base powers grounded exam-style and practical agent answers, with web fallback when KB coverage is weak.
- **Managed Downloads Shelf**: Generated spreadsheets, PDFs, CSV exports, and workflow artifacts are stored in a first-class downloads system with metadata, search, open/download actions, and assistant access.
- **Finance Scenario Comparisons**: Mortgage tooling supports multi-scenario comparisons, including fixed-rate and ARM variants, with structured result cards in the Command Center.
- **Deal Timeline Intelligence**: Lead pages and assistant responses can unify documents, deadlines, notes, tasks, calendar events, and risks into a single timeline with milestones, missing actions, and next-best-action guidance.
- **Lead CRM**: Full lifecycle lead management with interaction history, follow-up drafting, stage tracking, and assistant-aware context.
- **Automation Control Center**: `/automation` is a real lead-automation operations surface backed by review queue state, performance reporting, analytics, persisted outbound interactions, and sequence scheduling.
- **AI Listing Studio**: Draft high-converting property descriptions for MLS, Zillow, or Redfin from uploaded photos.
- **Premium UI**: Glassmorphic, high-contrast UI built with reusable tokens and focused on fast operational workflows.

## Assistant Intelligence Layers

- **Grounded KB Answers**: California real estate knowledge questions route into the internal KB first, then can fall back to web-backed synthesis when the KB does not fully cover the question.
- **Document + KB Reasoning**: Disclosure packets, contracts, and financing documents can be analyzed against domain concepts from the California real estate KB.
- **Approval-Aware Actions**: The assistant can propose or execute actions based on risk classification, with approvals preserved for higher-risk changes and all external communication.
- **Reliable Document Follow-Through**: Document-origin turns can now preserve both informational actions (read/analyze/compare) and downstream operational actions (such as task creation) in the same assistant response instead of collapsing to task-only traces.
- **Lead-Aware Guidance**: Active lead context, deal timeline status, missing actions, and risk alerts can shape assistant replies in `/command-center` and lead detail pages.
- **Downloads-Aware Workflows**: The assistant can find generated files, reference them in chat, and attach eligible files into draft email flows.

## Recent Hardening Highlights

Recent backend and workflow hardening improved the parts of the app that previously felt most brittle under repeated real use.

### Automation + Auth Validation Updates

Recent fixes specifically hardened the `/automation` workflow and local backend test reliability:

- **Automation review queue progression**:
  - reviewed drafts now clear stale review-required state correctly
  - `approve_send` advances the sequence to the next template step
  - next scheduled run now follows the template delay instead of reporting misleading immediate progression
  - `mark_manual` is preserved as manual handling instead of collapsing into pause/reject semantics
- **Automation reporting truthfulness**:
  - automation performance/reporting now exposes additional states such as Awaiting review, Manual, Blocked, Replied, Paused, Completed, and Failed more consistently
  - last outcome summaries and timing fields are surfaced so `/automation` reflects what the backend actually did
- **API contract hardening**:
  - lead sequence responses now include automation sequence fields needed by the UI and tests, including sequence metrics
  - when validating outbound activity, the canonical supported contract is the lead detail payload (`/api/leads/{id}` with `interactions`) rather than assuming a dedicated GET interactions endpoint
- **Backend test bootstrap repair**:
  - isolated backend tests now bootstrap schema + seed state early enough for auth-dependent tests to log in reliably
  - local auth validation and focused automation workflow tests are green again in the project backend venv

- **Runtime trust hardening**:
  - stronger new-request vs continuation handling in the assistant runtime
  - fewer stale/overlapping active-run issues
  - clearer failure visibility and more durable run-state behavior
  - better action/approval lifecycle integrity in Command Center flows
- **Document workflow hardening**:
  - document-origin actions now preserve a clearer action trace in assistant responses
  - document-derived tasks use more reliable persistence and duplicate prevention
  - repeated “create tasks from this document” flows now surface duplicate-prevented outcomes instead of silently redoing work
  - uploaded-document comparison flows now preserve upstream read/analysis provenance in the response
- **Comparison and extraction trust improvements**:
  - stronger California KB comparison heuristics around negation and generic alias over-crediting
  - safer multi-document handling so the backend is less likely to silently pick the wrong PDF when multiple files are in context
  - better surfacing of structured recommended next actions from document analysis/comparison
- **Regression coverage**:
  - targeted backend tests now cover document task staging, repeated document-task dedupe, KB comparison flows, and assistant runtime lifecycle edge cases

## Document Intelligence

- **Supported document classes**:
  - `loan_estimate`
  - `purchase_agreement`
  - `inspection_report`
  - `disclosure_package`
  - `addendum`
  - `listing_packet`
  - `escrow_title_document`
  - `unknown`
- **Specialized extraction outputs**:
  - key dates and deadlines
  - rates, APR, cash-to-close, and payment breakdowns
  - contingencies, closing dates, and obligations
  - inspection issues and suggested follow-up items
  - disclosure concepts present or unclear
  - revised dates and terms from addenda
- **Safety position**:
  - informational only
  - not legal advice
  - comparison and extraction logic stays grounded in retrieved text and KB entries
- **Workflow completion behavior**:
  - document analysis can stage downstream tasks from extracted deadlines, action items, and comparison gaps
  - repeated document-task requests now attempt to dedupe by stable document/finding identity instead of blindly recreating work
  - assistant responses preserve document read / analysis / comparison provenance more explicitly when those steps occurred in the turn

## Deal Intelligence

- **Unified deal timeline** for leads using:
  - extracted document deadlines
  - tasks and reminders
  - calendar events
  - CRM stage and activity signals
  - notes/memory
  - document uploads and analysis output
- **Risk engine** for:
  - overdue tasks
  - missing follow-ups
  - contingency gaps
  - contract/document gaps
  - stale activity on active deals
- **Next-best-action engine** for:
  - follow-up tasks
  - review reminders
  - schedule prompts
  - draft-message prompts
- **Regression hardening**:
  - stage mismatch handling
  - smarter addendum supersession for revised dates
  - stronger cache invalidation on lead/task/document changes

## Speed Layer

- **Quick actions** on lead and contact surfaces:
  - call
  - text
  - email
  - note
  - task
  - schedule
  - open lead
- **Sticky lead/thread action bars** for faster structured actions.
- **Command palette + slash actions** for keyboard-first workflows.
- **Bulk action flows** for operational follow-up work.
- **Inline AI shortcuts** to summarize, generate replies, create tasks, and open workflows faster.

## Auto Mode

- **Manual Mode**: nothing auto-executes.
- **Assist Mode**: low-risk internal actions can auto-execute; risky actions still require approval.
- **Auto Mode**: more aggressive internal automation, still without auto-sending email/SMS.
- **Low-risk actions**:
  - create task
  - create reminder
  - add note
  - append intelligence/memory
  - tag or prioritize leads
- **High-risk actions**:
  - send SMS
  - send email
  - bulk external communication
  - ownership changes
  - destructive updates

## Local Development

### Prerequisites

- Node.js 18+
- Python 3.10+
- PostgreSQL 16 + pgvector
- WSL Ubuntu (for the local Postgres service on this workstation)

### Local Database

Local development is now configured to use PostgreSQL with pgvector instead of SQLite so dev behavior stays closer to UAT/production.

SQLite fallback is no longer supported for app runtime or backend tests in this repo.

- The backend now defaults to the local PostgreSQL database even when `backend/.env` is missing.
- Local backend `DATABASE_URL`:
  - `postgresql+psycopg2://realestate:realestate@127.0.0.1:5432/realestate_ai`
- The Postgres server runs in WSL Ubuntu on this workstation.
- The `vector` extension is enabled in the app database and inherited by temporary Postgres test databases.

If you reboot the machine or the WSL service stops, start Postgres before launching the backend:

```powershell
wsl -d Ubuntu -u root service postgresql start
```

### Backend

```bash
./backend/run-dev.sh
```

For backend tests in this repo, prefer the project venv explicitly:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest <test-path>
```

`backend/run-dev.sh` now checks PostgreSQL connectivity before starting Uvicorn.
It binds to `0.0.0.0` by default so the API is reachable from both WSL and Windows browsers on the same workstation.
It also resolves `backend/.env` relative to the repo instead of the current shell directory, and runs `uvicorn` via the backend Python interpreter for more reliable WSL-native startup.
Override with `BACKEND_HOST`, `BACKEND_PORT`, or `BACKEND_PYTHON` if needed.
If you browse the frontend through a WSL IP instead of Windows localhost forwarding, set `FRONTEND_BASE_URL` and `BACKEND_BASE_URL` in `backend/.env` to that same IP so invite, OAuth, and webhook links stay reachable.

### Frontend

```bash
cd frontend
npm install
./run-dev.sh
```

`frontend/run-dev.sh` now binds to `0.0.0.0` by default and no longer blocks startup on PostgreSQL readiness.
If `NEXT_PUBLIC_API_URL` is unset, the browser targets the backend on the current hostname at port `8000`, which is more reliable when you open the app from Windows through a WSL IP.
The npm `dev` scripts are now shell-portable between WSL/Linux and Windows instead of depending on `cmd` path syntax.
Override with `FRONTEND_HOST` or `FRONTEND_PORT` if needed.

### App URLs

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Swagger docs: `http://localhost:8000/docs`
- Alternate WSL access: `http://<wsl-ip>:3000` and `http://<wsl-ip>:8000`
- When using the alternate WSL URLs, keep `FRONTEND_BASE_URL`, `BACKEND_BASE_URL`, and any OAuth callback URLs aligned to that same hostname.

### Focused Validation Commands

These commands reflect the currently validated local workflow checks:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_auth_rbac.py -k 'login'
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_leads_conversion.py -k 'automation_workflow_end_to_end_status_transitions_and_reporting or review_queue_approval_uses_template_delay_and_clears_review_state'
npm --prefix frontend run build
```

### Clean-Slate Local Startup

The local backend now supports a clean-slate mode for testing without reseeding demo CRM records on every restart.

- Local toggle: `SEED_DEMO_DATA=false` in `backend/.env`
- When disabled:
  - core team and local users still bootstrap
  - demo leads, listings, tasks, pipeline items, and sample investments do not get reseeded
- Backend tests now use isolated temporary databases, so test runs do not pollute the live local app database.
- Default examples:
  - `backend/.env.example`
  - `.env.example`

## AI Assistant (ReAct Orchestration)

The assistant uses a ReAct (Reasoning and Acting) workflow that allows it to:
1. **Analyze** the user's intent.
2. **Select** the right tools (lead lookup, calendar updates, downloads, email workflows, and more).
3. **Observe** tool outputs and decide whether more steps are needed.
4. **Execute** follow-up actions until the task is complete.

### Advanced Features

- **Document-Aware Reasoning**: Retrieves uploaded document content before responding so the assistant can summarize, answer questions, and create follow-up work from attached PDFs.
- **Type-Aware Document Extraction**: Detects likely document type and returns type-specific fields, deadlines, uncertainties, and suggested action items.
- **Knowledge Base Grounding**: Routes California real estate knowledge questions into the internal KB and returns grounded answers with lightweight citations/snippets.
- **KB + Web Fallback**: If the internal KB does not fully answer a California real estate question, the assistant can fall back to web-backed synthesis instead of stopping at vague retrieval matches.
- **Deal Timeline Responses**: Can answer `What’s at risk?`, `What’s missing?`, `What should I do next?`, and timeline/deadline questions from unified deal intelligence.
- **Managed File Access**: The assistant can list recent downloads, find generated artifacts, reference the latest file, and attach managed files into email workflows.
- **Finance Workflow Support**: Structured finance actions can return scenario arrays so users can compare multiple mortgage options in one response.
- **Operational Context**: The assistant stays grounded in active app entities such as leads, tasks, files, timelines, and conversations to support multi-step work.
- **Auto-Execution for Safe Actions**: In Assist/Auto modes, low-risk internal actions can complete automatically while approvals remain in place for risky actions.

### Capabilities

- **Multi-step Reasoning**: Handles complex requests like "Find my top leads from yesterday and draft follow-up emails for each."
- **Contextual Awareness**: Maintains state across interactions and uses tool outputs to plan the next best step.
- **Safety Rails**: Implements validation and approval checks for higher-risk tool executions.
- **Direct Navigation**: Can trigger UI navigation and open specific modules based on conversation.
- **Structured Actionability**: Can turn extracted deadlines, missing disclosures, inspection findings, and deal risks into tasks or follow-up prompts.

### Supported Providers

- **Ollama** (default local execution)

The current local-first setup defaults to:
- provider: `ollama`
- model: `qwen3.5:9b`
- assistant identity: `Ziza`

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
  app/ (includes command-center/, address-book/, downloads/, leads/, finance/, mail/)
  components/
    command-center/ (advanced AI chat components)
    leads/ (deal timeline and quick-action components)
    downloads/ (managed file shelf components)
    system/ (UserProfile, Navigation, etc.)
  lib/
  types/
```
