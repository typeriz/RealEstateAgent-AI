# PostgreSQL Audit

Date: 2026-03-29

## Verdict

The project is `PostgreSQL-capable`, but it is **not fully PostgreSQL-ready as a production deployment target today**.

The good news:

- the backend already uses SQLAlchemy
- `DATABASE_URL` is configurable
- `psycopg2-binary` and `alembic` are already in [backend/requirements.txt](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\requirements.txt)
- most core models use portable SQLAlchemy column types such as `String`, `Text`, `Integer`, `DateTime(timezone=True)`, and `JSON`

The main blockers are operational rather than conceptual:

- the app still boots schema with `Base.metadata.create_all(...)`
- the live schema has outgrown the Alembic history
- several stateful subsystems still write to JSON files instead of the database
- local/dev assumptions still center SQLite

## Overall Readiness

- `Local development on SQLite`: good
- `Basic Postgres migration`: feasible
- `Production-grade Postgres rollout`: needs a cleanup pass first

Estimated effort for a clean migration foundation:

- `1-2 days`: get the core app booting cleanly on Postgres in development
- `2-4 days`: make migrations authoritative, remove drift, and centralize remaining file-backed state
- `longer if desired`: tighten constraints, indexes, and production ops

## What Already Works Well

### 1. SQLAlchemy model layer is mostly portable

Representative examples:

- [backend/app/models/lead.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\models\lead.py)
- [backend/app/models/listing.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\models\listing.py)
- [backend/app/db/models.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\db\models.py)

These models use standard SQLAlchemy types that map well to Postgres.

### 2. Database URL is already configurable

See:

- [backend/app/core/config.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\core\config.py)
- [backend/app/core/database.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\core\database.py)

This means the app does not need a sweeping refactor just to point at Postgres.

### 3. Query style is mostly ORM-friendly

Common patterns like `.filter(...)`, `.ilike(...)`, and standard SQLAlchemy expressions should work fine on Postgres.

## Main Gaps

### High: schema management is split and drifted

Current sources of truth are inconsistent:

- runtime schema boot in [backend/app/main.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\main.py)
- SQLite-only patch-up migrations in [backend/app/core/schema_migrations.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\core\schema_migrations.py)
- partial Alembic history in [backend/migrations](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\migrations)

Why this matters:

- Postgres needs a reliable schema history
- `create_all()` is fine for local bootstrap, but not for production evolution
- the Alembic history is stale: [backend/migrations/versions/1_initial_schema.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\migrations\versions\1_initial_schema.py) only defines `listings`, `leads`, and `investments`
- the real app now has many more tables: assistant sessions/actions, documents, downloads, tasks, approvals, billing, integrations, notes, etc.

Impact:

- a fresh Postgres database created only from Alembic would be incomplete
- a fresh Postgres database created only from `create_all()` would work differently from a migrated one

Recommendation:

1. Make Alembic the single authoritative schema path for non-test environments.
2. Generate a new baseline migration that matches the current full model set.
3. Stop relying on `ensure_sqlite_legacy_columns()` outside SQLite dev compatibility.

### High: several stateful features still bypass the database entirely

These modules store operational state in JSON files:

- [backend/app/db/automation_log.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\db\automation_log.py)
- [backend/app/db/automation_preferences.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\db\automation_preferences.py)
- [backend/app/db/automation_runtime.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\db\automation_runtime.py)
- [backend/app/db/mls_watch_state.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\db\mls_watch_state.py)
- [backend/app/db/notification_state.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\db\notification_state.py)
- [backend/app/db/recommendation_state.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\db\recommendation_state.py)
- [backend/app/db/saved_views.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\db\saved_views.py)

Why this matters:

- moving to Postgres would not centralize all app state
- multi-instance behavior would still be inconsistent
- backups/restores would still be split across DB + filesystem state

Impact:

- not a blocker for “can the main app use Postgres?”
- but a blocker for “is the platform truly Postgres-backed and production-consistent?”

Recommendation:

Move these file-backed stores into relational tables or, at minimum, formally classify them as temporary local-only caches.

### High: test and runtime expectations still assume easy local SQLite boot

Recent work already added test DB isolation, which helps a lot, but the broader app boot path still assumes:

- immediate schema creation at startup
- a local writable DB file
- local writable downloads/uploads directories

These assumptions are convenient for dev, but they keep the app in “embedded local app” mode.

Recommendation:

- keep SQLite as a local default if you want
- add an environment-driven startup mode:
  - `dev bootstrap`: can run `create_all()` locally
  - `production/staging`: requires migrations already applied

### Medium: migration history exists, but it is not authoritative

Alembic is present:

- [backend/migrations/env.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\migrations\env.py)
- [backend/migrations/alembic.ini](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\migrations\alembic.ini)

That is a strong starting point.

But today it behaves more like “migration scaffolding” than a real deployment contract.

Recommendation:

- either re-baseline migrations now
- or explicitly declare Alembic unused and rebuild the migration path cleanly before Postgres rollout

### Medium: constraints and integrity could be stronger

Some foreign keys exist, especially in assistant/document areas, for example:

- [backend/app/models/assistant_action.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\models\assistant_action.py)
- [backend/app/models/assistant_attachment.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\models\assistant_attachment.py)
- [backend/app/models/document.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\models\document.py)
- [backend/app/models/lead_note.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\models\lead_note.py)

But many cross-entity references are still soft integers without explicit relational constraints.

This is not a Postgres blocker, but Postgres is the right moment to tighten integrity where it matters.

Recommendation:

- add foreign keys where relationships are stable
- add indexes for frequent filters like `team_id`, `lead_id`, `session_id`, `created_at`, and open-task queries

### Medium: local defaults still bias heavily toward SQLite

In [backend/app/core/database.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\core\database.py), the default DB is:

- `sqlite:///.../realestate_ai_app.db`

This is fine for dev, but it means Postgres is not the “first-class” path yet.

Recommendation:

- keep SQLite default for local if helpful
- but add a documented Postgres dev path and staging path

## Low-Risk / Easy Wins

### 1. Postgres driver dependency is already present

- [backend/requirements.txt](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\requirements.txt) includes `psycopg2-binary`

### 2. JSON columns should map cleanly

Many models already use SQLAlchemy `JSON`. On Postgres, those can map cleanly and, if desired later, evolve into `JSONB`.

### 3. SQLite-specific behavior is nicely isolated

SQLite-specific pragmas and patch-up logic are concentrated in:

- [backend/app/core/database.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\core\database.py)
- [backend/app/core/schema_migrations.py](C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\backend\app\core\schema_migrations.py)

That makes cleanup easier.

## Recommended Migration Plan

### Phase 1: make Postgres bootable in development

1. Provision a local Postgres DB.
2. Point `DATABASE_URL` to Postgres.
3. Generate a full schema baseline migration from the current models.
4. Apply that migration to an empty Postgres database.
5. Disable `create_all()` for non-dev boot paths.

### Phase 2: make migrations authoritative

1. Remove reliance on SQLite patch-up columns for current schema.
2. Ensure all app tables are represented in Alembic history.
3. Add a migration test that spins up a clean DB and verifies schema completeness.

### Phase 3: centralize file-backed state

Migrate these into relational tables:

- automation preferences/runtime/log
- notifications read/dismiss state
- recommendation state
- saved views
- MLS watch state/event state

### Phase 4: production hardening

1. Add stronger foreign keys and indexes.
2. Add environment-specific startup behavior.
3. Add backup/restore docs for Postgres.
4. Add staging smoke tests on Postgres before production rollout.

## Priority Order

### P1

- Make Alembic authoritative
- Remove `create_all()` as the production schema strategy
- Build a clean full-schema Postgres baseline

### P2

- Move file-backed state into DB tables
- Add missing indexes and stronger constraints

### P3

- Improve deployment docs
- Add Postgres staging smoke tests and migration CI

## Bottom Line

If you asked, “Can we move this project to Postgres?” the answer is:

- `Yes`

If you asked, “Can we safely treat Postgres as the production database today with no prep?” the answer is:

- `Not yet`

The migration is very doable, but the app needs one intentional database-foundation pass first so schema management and operational state are truly database-backed instead of SQLite-first with partial migration scaffolding.
