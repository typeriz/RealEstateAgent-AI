# RealEstateAgent AI

An in-progress SaaS platform for real estate agents to generate compliant property descriptions, marketing materials, and lead responses with AI.

## Current MVP Status

This repo now contains a working first scaffold:
- FastAPI backend with health, listing-generation, and lead-reply endpoints
- Next.js frontend with a landing page and simple workspace page
- Dockerfiles for frontend and backend
- Postgres/Redis/pgAdmin local stack via Docker Compose
- Product brief for the Real Estate Agent Assistant in `docs/PRODUCT_BRIEF.md`

The AI generation layer is currently template-driven, not yet connected to a live model provider.

## Product Direction

This product is evolving into a Real Estate Agent Assistant for realtors, brokers, and investors. The focus is on:
- listing creation
- property analysis
- client communication
- lead conversion
- marketing content
- negotiation support

## Compliance Positioning

For MLS-facing content, especially in California, the product should behave conservatively:
- avoid discriminatory or steering language
- avoid invented facts
- prefer objective, verifiable property details
- remind users to verify listing facts against broker guidance, local MLS rules, disclosures, and California DRE requirements

This tool should assist with compliance-aware drafting, not replace broker/legal review.

## Features

- **Listing Description Generator**: Create compelling property descriptions
- **Marketing Kit Generator**: Generate social media posts, emails, and flyers
- **Lead Reply Generator**: Automated responses to potential buyers/sellers
- **Compliance Safety Layer**: Ensures all content meets fair housing laws
- **Saved History**: Track all generated content
- **Templates & Brand Voice**: Customizable templates and voice presets
- **Billing Plans**: Subscription-based access with feature gates

## Tech Stack

### Frontend
- Next.js 14+ with App Router
- TypeScript
- Tailwind CSS
- shadcn/ui components

### Backend
- FastAPI (Python)
- PostgreSQL
- Redis
- Stripe for billing

### Infrastructure
- Docker & Docker Compose
- Environment-based configuration

## Quick Start

### Prerequisites
- Docker & Docker Compose
- Node.js 18+ (for local development without Docker)
- Python 3.11+ (for local backend development)

### Development Setup

1. **Set up environment variables**
```bash
cp .env.example .env
# Edit .env with your configuration
```

2. **Run the backend locally**
```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

3. **Run the frontend locally**
```bash
cd frontend
npm install
npm run dev -- --hostname 0.0.0.0
```

4. **Access the application**
- Frontend workspace: http://localhost:3000/workspace
- Backend API: http://localhost:8000
- API docs: http://localhost:8000/docs

5. **Optional Docker stack**
```bash
docker-compose up -d
```

## Generation History

The application now includes lightweight persistence for generation history covering:
- MLS listings
- Lead replies  
- Investment analyses

All generated content is saved to the `history/` directory in JSON format, with each entry containing both input parameters and output results. This enables users to review past generations and maintain compliance records.

**Note:** The `history/` directory is not tracked by git as it contains runtime-generated files. It will be created automatically when the application runs and generates content.

API endpoints for accessing history:
- `GET /api/history/recent` - Get recent generation history
- `GET /api/history/listings` - Get listing generation history
- `GET /api/history/leads` - Get lead reply history
- `GET /api/history/investments` - Get investment analysis history

### What works now

The current MVP supports:
- MLS listing generation with required California-oriented input fields
- lead reply generation
- investment analysis with cap rate, cash flow, cash-on-cash return, and ROI

### Lightweight validation

Backend checks:
```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. python test_imports.py
PYTHONPATH=. python test_investment.py
```

Frontend check:
```bash
cd frontend
npm install
npm run build
```

### Production Deployment

See `DEPLOYMENT.md` for detailed deployment instructions.

## Project Structure

```
realestateagent-ai/
├── backend/                 # FastAPI backend
│   ├── app/
│   │   ├── api/            # API routes
│   │   ├── core/           # Core configuration
│   │   ├── db/             # Database models & session
│   │   ├── services/       # Business logic
│   │   ├── schemas/        # Pydantic schemas
│   │   └── utils/          # Utilities
│   ├── tests/              # Backend tests
│   └── requirements.txt
├── frontend/               # Next.js frontend
│   ├── app/               # App Router pages
│   ├── components/        # React components
│   ├── lib/               # Utilities & hooks
│   └── types/             # TypeScript types
├── docker/                 # Docker configurations
├── scripts/               # Utility scripts
└── docs/                  # Documentation
```

## API Documentation

Once running, access Swagger UI at: http://localhost:8000/docs

## License

MIT
