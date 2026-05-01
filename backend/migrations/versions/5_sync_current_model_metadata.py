"""Sync current ORM metadata into Alembic-managed schema.

Revision ID: 5
Revises: 4
Create Date: 2026-05-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

import app.db.models  # noqa: F401
import app.models  # noqa: F401
from app.models.base import Base


# revision identifiers, used by Alembic.
revision: str = "5"
down_revision: Union[str, None] = "4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_has_rows(bind, table_name: str) -> bool:
    result = bind.execute(sa.text(f'SELECT 1 FROM "{table_name}" LIMIT 1'))
    return result.first() is not None


def _schema_snapshot(bind) -> dict[str, set[str]]:
    inspector = sa.inspect(bind)
    return {
        table_name: {column["name"] for column in inspector.get_columns(table_name)}
        for table_name in inspector.get_table_names()
    }


def _clone_column_for_add(column: sa.Column) -> sa.Column:
    foreign_keys = [
        sa.ForeignKey(
            foreign_key.target_fullname,
            name=foreign_key.constraint.name if foreign_key.constraint is not None else None,
            ondelete=foreign_key.ondelete,
            onupdate=foreign_key.onupdate,
            deferrable=foreign_key.deferrable,
            initially=foreign_key.initially,
            use_alter=foreign_key.use_alter,
        )
        for foreign_key in column.foreign_keys
    ]
    return sa.Column(
        column.name,
        column.type.copy(),
        *foreign_keys,
        nullable=column.nullable,
        server_default=column.server_default,
        comment=column.comment,
    )


def _add_missing_columns(bind) -> list[tuple[str, sa.Column]]:
    schema = _schema_snapshot(bind)
    deferred_not_null: list[tuple[str, sa.Column]] = []

    for table in Base.metadata.sorted_tables:
        existing_columns = schema.get(table.name)
        if existing_columns is None:
            continue

        table_has_rows = _table_has_rows(bind, table.name)
        for column in table.columns:
            if column.name in existing_columns:
                continue

            copied = _clone_column_for_add(column)
            if table_has_rows and not copied.nullable and not copied.primary_key:
                copied.nullable = True
                deferred_not_null.append((table.name, column))
            op.add_column(table.name, copied)

    return deferred_not_null


def _create_missing_tables(bind) -> None:
    existing_tables = set(sa.inspect(bind).get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            table.create(bind=bind, checkfirst=True)


def _create_missing_indexes(bind) -> None:
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        existing_indexes = {index["name"] for index in inspector.get_indexes(table.name)}
        for index in table.indexes:
            if index.name and index.name not in existing_indexes:
                index.create(bind=bind, checkfirst=True)


def _run_if_columns(bind, schema: dict[str, set[str]], table_name: str, column_names: set[str], sql: str) -> None:
    if column_names.issubset(schema.get(table_name, set())):
        bind.execute(sa.text(sql))


def _backfill_known_defaults(bind) -> None:
    schema = _schema_snapshot(bind)
    _run_if_columns(
        bind,
        schema,
        "listings",
        {"status", "image_url", "monthly_views", "lead_count", "estimated_revenue", "generated_assets"},
        """
        UPDATE listings
        SET
            status = COALESCE(status, 'available'),
            image_url = COALESCE(image_url, ''),
            monthly_views = COALESCE(monthly_views, 0),
            lead_count = COALESCE(lead_count, 0),
            estimated_revenue = COALESCE(estimated_revenue, 0),
            generated_assets = COALESCE(generated_assets, '[]'::json)
        """,
    )
    _run_if_columns(
        bind,
        schema,
        "listings",
        {"team_id"},
        """
        UPDATE listings
        SET team_id = COALESCE(
            (SELECT team_id FROM users WHERE role = 'broker' AND team_id IS NOT NULL ORDER BY id ASC LIMIT 1),
            (SELECT id FROM teams ORDER BY id ASC LIMIT 1)
        )
        WHERE team_id IS NULL
        """,
    )
    _run_if_columns(
        bind,
        schema,
        "leads",
        {
            "status",
            "source",
            "heat_score",
            "unread_count",
            "tags",
            "qualification_summary",
            "score_details",
            "next_best_actions",
            "follow_up_sequence",
            "appointment_intent",
            "followup_drafts",
            "studio_events",
        },
        """
        UPDATE leads
        SET
            status = COALESCE(status, 'new'),
            source = COALESCE(source, 'website'),
            heat_score = COALESCE(heat_score, 'cold'),
            unread_count = COALESCE(unread_count, 0),
            tags = COALESCE(tags, '[]'::json),
            qualification_summary = COALESCE(qualification_summary, '{}'::json),
            score_details = COALESCE(score_details, '{}'::json),
            next_best_actions = COALESCE(next_best_actions, '[]'::json),
            follow_up_sequence = COALESCE(follow_up_sequence, '{}'::json),
            appointment_intent = COALESCE(appointment_intent, '{}'::json),
            followup_drafts = COALESCE(followup_drafts, '[]'::json),
            studio_events = COALESCE(studio_events, '[]'::json)
        """,
    )
    _run_if_columns(
        bind,
        schema,
        "assistant_preferences",
        {"learning_enabled"},
        "UPDATE assistant_preferences SET learning_enabled = COALESCE(learning_enabled, TRUE)",
    )
    _run_if_columns(
        bind,
        schema,
        "managed_downloads",
        {"tc_ingest_status"},
        """
        UPDATE managed_downloads
        SET tc_ingest_status = 'not_requested'
        WHERE tc_ingest_status IS NULL OR btrim(tc_ingest_status) = ''
        """,
    )


def _restore_not_null_constraints(bind, deferred_not_null: list[tuple[str, sa.Column]]) -> None:
    schema = _schema_snapshot(bind)
    for table_name, column in deferred_not_null:
        if column.name not in schema.get(table_name, set()):
            continue
        has_null = bind.execute(
            sa.text(f'SELECT 1 FROM "{table_name}" WHERE "{column.name}" IS NULL LIMIT 1')
        ).first()
        if has_null is None:
            op.alter_column(table_name, column.name, existing_type=column.type, nullable=False)


def upgrade() -> None:
    bind = op.get_bind()
    _create_missing_tables(bind)
    deferred_not_null = _add_missing_columns(bind)
    _create_missing_indexes(bind)
    _backfill_known_defaults(bind)
    _restore_not_null_constraints(bind, deferred_not_null)


def downgrade() -> None:
    # This baseline-adoption migration is intentionally not reversible because it
    # may create any currently missing table or column from ORM metadata.
    pass
