# Contributing

Thanks for helping improve RealEstateAgent AI.

## Development Setup

1. Fork and clone the repository.
2. Copy `.env.example` to `.env` and `backend/.env.example` to `backend/.env`.
3. Configure PostgreSQL and your preferred LLM provider.
4. Start the backend with `./backend/run-dev.sh`.
5. Start the frontend from `frontend/` with `./run-dev.sh`.

## Pull Requests

- Keep changes focused and explain the user-visible impact.
- Add or update tests for behavior changes.
- Do not commit `.env` files, local databases, logs, generated screenshots, or user data.
- Prefer generic sample data and `example.com` addresses in tests and docs.
- Run focused backend/frontend tests before opening a PR.

## Code Style

- Backend code uses FastAPI, SQLAlchemy, and Pydantic v2 patterns already present in the repo.
- Frontend code uses Next.js App Router, TypeScript, React Testing Library, and CSS Modules.
- Keep user-facing copy clear and concise.

## Data Safety

This project is intended for self-hosting. Contributors should avoid adding real customer data, personal credentials, private brokerage data, or provider tokens to fixtures, examples, commits, screenshots, or docs.
