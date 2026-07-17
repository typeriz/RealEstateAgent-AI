# RealEstateAgent AI

RealEstateAgent AI is a self-hostable real estate operations workspace built with Next.js and FastAPI. It combines CRM, listings, tasks, mail/calendar integrations, managed files, finance tools, transaction monitoring, and a local-first AI assistant.

The app is single-user-first by default. A fresh database does not include demo users or default credentials; the first person to open `/login` creates the owner account.

## Features

- AI Command Center with streamed assistant replies, action cards, and approval-aware workflow execution.
- Lead CRM, address book, tasks, pipeline, notifications, and transaction monitoring.
- Listing workspace, listing studio, external MLS opportunity workflows, and finance calculators.
- Managed Downloads shelf for generated or uploaded artifacts.
- Optional Gmail, Outlook, SMS, Stripe, and MLS integrations.
- LLM support for Ollama, generic OpenAI-compatible servers, Anthropic, and deterministic fallback mode.

User documentation lives in [docs/user-manual.md](docs/user-manual.md).
Provider setup instructions live in [docs/llm-provider-connections.md](docs/llm-provider-connections.md).

## Screenshots

These screenshots use temporary demo records captured from an isolated local database. Fresh installs still start with no users, no default credentials, and `SEED_DEMO_DATA=false`.

### Workspace Examples

| Command Center | Daily Triage |
| --- | --- |
| <img src="docs/assets/screenshots/workspace-command-center.png" alt="Command Center in Black Chrome theme" width="100%"> | <img src="docs/assets/screenshots/workspace-dashboard.png" alt="Daily triage dashboard in Black Chrome theme" width="100%"> |
| Listings Workspace | Leads |
| <img src="docs/assets/screenshots/workspace-listings.png" alt="Listings workspace in Black Chrome theme" width="100%"> | <img src="docs/assets/screenshots/workspace-leads.png" alt="Lead CRM in Black Chrome theme" width="100%"> |
| Transactions | Finance |
| <img src="docs/assets/screenshots/workspace-transactions.png" alt="Transactions workspace in Black Chrome theme" width="100%"> | <img src="docs/assets/screenshots/workspace-finance.png" alt="Finance calculators in Black Chrome theme" width="100%"> |

### Theme Options

| Dark | Graphite |
| --- | --- |
| <img src="docs/assets/screenshots/theme-dark-command-center.png" alt="Command Center using the Dark theme" width="100%"> | <img src="docs/assets/screenshots/theme-graphite-command-center.png" alt="Command Center using the Graphite theme" width="100%"> |
| Slate | Black Chrome |
| <img src="docs/assets/screenshots/theme-slate-command-center.png" alt="Command Center using the Slate theme" width="100%"> | <img src="docs/assets/screenshots/theme-chrome-command-center.png" alt="Command Center using the Black Chrome theme" width="100%"> |
| Wine | Light |
| <img src="docs/assets/screenshots/theme-wine-command-center.png" alt="Command Center using the Wine theme" width="100%"> | <img src="docs/assets/screenshots/theme-light-command-center.png" alt="Command Center using the Light theme" width="100%"> |
| Black |  |
| <img src="docs/assets/screenshots/theme-black-command-center.png" alt="Command Center using the Black theme" width="100%"> |  |

### LLM Connection Setup

| Brain & connection |
| --- |
| <img src="docs/assets/screenshots/llm-provider-connections.png" alt="Assistant Settings showing the Brain & connection setup flow" width="100%"> |

## Tech Stack

- Frontend: Next.js 14, React 18, TypeScript, CSS Modules, Jest, Playwright
- Backend: FastAPI, SQLAlchemy, Pydantic v2, PostgreSQL, pgvector, Alembic
- LLM runtime: Ollama, OpenAI-compatible HTTP APIs, Anthropic Messages API, deterministic fallback

## Quick Start

### 1. Prerequisites

- Node.js 18+
- Python 3.10+
- PostgreSQL 16 with pgvector
- Ollama or another LLM provider if you want live assistant responses

### 2. Configure Environment

Copy the example environment files:

```bash
cp .env.example .env
cp backend/.env.example backend/.env
```

Set at least:

```bash
DATABASE_URL=postgresql+psycopg2://realestate:realestate@127.0.0.1:5432/realestate_ai
SECRET_KEY=<a-long-random-value>
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.1:8b
SEED_DEMO_DATA=false
SINGLE_USER_MODE=true
```

### 3. Start the Backend

```bash
./backend/run-dev.sh
```

The API runs at `http://localhost:8000` and docs are available at `http://localhost:8000/docs`.

### 4. Start the Frontend

```bash
cd frontend
npm install
./run-dev.sh
```

The app runs at `http://localhost:3000`.

### 5. Create the First Owner

Open `http://localhost:3000/login`. If the database has no users, the login screen changes into a one-time owner setup form. After that account exists, registration and invite flows remain disabled in the default single-user mode.

## LLM Providers

Choose a provider with `AI_PROVIDER`.

### Ollama

```bash
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.1:8b
LLM_DEFAULT_MODEL=llama3.1:8b
LLM_HEAVY_MODEL=llama3.1:8b
```

### OpenAI-Compatible

Use this for LM Studio, vLLM, LiteLLM, OpenRouter, NVIDIA NIM, or another `/v1/chat/completions` compatible server.

```bash
AI_PROVIDER=openai_compatible
OPENAI_COMPATIBLE_BASE_URL=http://127.0.0.1:1234/v1
OPENAI_COMPATIBLE_API_KEY=
OPENAI_COMPATIBLE_MODEL=local-model
OPENAI_COMPATIBLE_LABEL=Local Gateway
```

### Anthropic

```bash
AI_PROVIDER=anthropic
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-3-5-sonnet-latest
```

### Fallback

```bash
AI_PROVIDER=fallback
```

Fallback mode keeps deterministic assistant behavior available when no model provider is configured.

## Optional Integrations

Leave optional credentials blank unless you are actively configuring the provider:

- Gmail and Outlook OAuth for mail/calendar workflows
- Twilio for SMS
- Stripe for billing/portal flows
- SimplyRETS or compatible MLS data source
- Lead webhook secrets for inbound lead sources

## Development

Backend focused tests:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_auth_rbac.py backend/tests/test_assistant_llm.py -q
```

Frontend focused tests:

```bash
cd frontend
npm test -- --runInBand
```

GitHub Actions runs a focused backend/frontend CI workflow in `.github/workflows/ci.yml`.

## Data and Privacy Defaults

- No `.env` files are tracked.
- `SEED_DEMO_DATA=false` by default.
- Fresh installs create no default user credentials.
- Runtime uploads, downloads, logs, screenshots, local JSON state, and database files are ignored.
- The California real estate knowledge base remains tracked as generic application knowledge.

Before making a fork public, rotate any secrets that may have been used during private development and run a tracked-file secret scan.

## License

MIT. See [LICENSE](LICENSE).
