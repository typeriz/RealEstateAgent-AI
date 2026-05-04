from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.db.models import User
from app.db.seed import seed_core_data, seed_demo_data
from app.models.agent_user import AgentUser
from app.models.investment import Investment
from app.models.lead import Lead
from app.models.listing import Listing
from app.models.subscription import Subscription
from app.models.task import Task
from app.models.team import Team


SEED_RESET_TABLES = [
    "approval_queue_items",
    "audit_log_entries",
    "team_sequences",
    "automation_policies",
    "agent_users",
    "invite_tokens",
    "auth_sessions",
    "usage_records",
    "subscriptions",
    "billing_customers",
    "pipeline_items",
    "tasks",
    "investments",
    "leads",
    "listings",
    "users",
    "teams",
]


def _reset_seed_state() -> None:
    joined_tables = ", ".join(SEED_RESET_TABLES)
    engine.dispose()
    with SessionLocal() as db:
        db.execute(
            text(
                "SELECT pg_terminate_backend(pid) "
                "FROM pg_stat_activity "
                "WHERE datname = current_database() AND pid <> pg_backend_pid()"
            )
        )
        db.execute(text(f"TRUNCATE TABLE {joined_tables} RESTART IDENTITY CASCADE"))
        db.commit()
    engine.dispose()


@pytest.fixture
def single_user_seed_mode(monkeypatch) -> Iterator[None]:
    original_mode = settings.single_user_mode
    _reset_seed_state()
    monkeypatch.setattr(settings, "single_user_mode", True)

    try:
        yield
    finally:
        monkeypatch.setattr(settings, "single_user_mode", original_mode)
        _reset_seed_state()
        with SessionLocal() as db:
            if settings.seed_demo_data:
                seed_demo_data(db)
            else:
                seed_core_data(db)


def test_seed_core_data_single_user_mode_creates_one_default_user(single_user_seed_mode):
    with SessionLocal() as db:
        seed_core_data(db)

        team = db.query(Team).one()
        users = db.query(User).order_by(User.id.asc()).all()
        agent_users = db.query(AgentUser).order_by(AgentUser.id.asc()).all()
        subscription = db.query(Subscription).filter(Subscription.team_id == team.id).one()

    assert len(users) == 1
    assert users[0].username == "riz"
    assert users[0].email == "riz@northstarrealty.ai"
    assert users[0].team_id == team.id

    assert len(agent_users) == 1
    assert agent_users[0].email == "riz@northstarrealty.ai"
    assert agent_users[0].team_id == team.id

    assert subscription.seat_count == 1
    assert subscription.plan_type == "power_agent"


def test_seed_demo_data_single_user_mode_stamps_owned_demo_records(single_user_seed_mode):
    with SessionLocal() as db:
        seed_demo_data(db)

        team = db.query(Team).one()
        user = db.query(User).one()
        agent_user = db.query(AgentUser).one()
        listings = db.query(Listing).order_by(Listing.id.asc()).all()
        leads = db.query(Lead).order_by(Lead.id.asc()).all()
        tasks = db.query(Task).order_by(Task.id.asc()).all()
        investments = db.query(Investment).order_by(Investment.id.asc()).all()

    assert listings
    assert leads
    assert tasks
    assert investments

    assert all(item.team_id == team.id for item in listings)
    assert all(item.team_id == team.id for item in leads)
    assert all(item.assigned_agent_id == agent_user.id for item in leads)
    assert all(item.assigned_agent_email == agent_user.email for item in leads)
    assert all(item.agent_name == agent_user.name for item in leads)
    assert all(item.team_id == team.id for item in tasks)
    assert all(item.owner_user_id == user.id for item in tasks)
    assert all(item.team_id == team.id for item in investments)
    assert all(item.owner_user_id == user.id for item in investments)
