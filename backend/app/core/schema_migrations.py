from __future__ import annotations

from sqlalchemy import inspect, text


def ensure_sqlite_legacy_columns(engine) -> None:
    if engine.dialect.name != "sqlite":
        return

    inspector = inspect(engine)
    table_columns = {table: {col["name"] for col in inspector.get_columns(table)} for table in inspector.get_table_names()}

    migrations = {
        "listings": {
            "notes": "ALTER TABLE listings ADD COLUMN notes TEXT",
            "lot_size_sqft": "ALTER TABLE listings ADD COLUMN lot_size_sqft INTEGER",
            "gallery_images": "ALTER TABLE listings ADD COLUMN gallery_images JSON",
            "generated_assets": "ALTER TABLE listings ADD COLUMN generated_assets JSON",
        },
        "leads": {
            "team_id": "ALTER TABLE leads ADD COLUMN team_id INTEGER",
            "assigned_agent_id": "ALTER TABLE leads ADD COLUMN assigned_agent_id INTEGER",
            "assigned_agent_email": "ALTER TABLE leads ADD COLUMN assigned_agent_email VARCHAR(255)",
            "phone": "ALTER TABLE leads ADD COLUMN phone VARCHAR(50)",
            "preferences": "ALTER TABLE leads ADD COLUMN preferences TEXT",
            "notes": "ALTER TABLE leads ADD COLUMN notes TEXT",
            "last_contacted_at": "ALTER TABLE leads ADD COLUMN last_contacted_at DATETIME",
            "next_follow_up_at": "ALTER TABLE leads ADD COLUMN next_follow_up_at DATETIME",
            "last_inbound_at": "ALTER TABLE leads ADD COLUMN last_inbound_at DATETIME",
            "followup_drafts": "ALTER TABLE leads ADD COLUMN followup_drafts JSON",
            "tags": "ALTER TABLE leads ADD COLUMN tags JSON",
            "qualification_summary": "ALTER TABLE leads ADD COLUMN qualification_summary JSON",
            "ai_summary": "ALTER TABLE leads ADD COLUMN ai_summary TEXT",
            "score_details": "ALTER TABLE leads ADD COLUMN score_details JSON",
            "next_best_actions": "ALTER TABLE leads ADD COLUMN next_best_actions JSON",
            "follow_up_sequence": "ALTER TABLE leads ADD COLUMN follow_up_sequence JSON",
            "appointment_intent": "ALTER TABLE leads ADD COLUMN appointment_intent JSON",
            "unread_count": "ALTER TABLE leads ADD COLUMN unread_count INTEGER DEFAULT 0",
        },
        "lead_interactions": {
            "direction": "ALTER TABLE lead_interactions ADD COLUMN direction VARCHAR(16) DEFAULT 'internal'",
            "channel": "ALTER TABLE lead_interactions ADD COLUMN channel VARCHAR(16) DEFAULT 'note'",
            "interaction_metadata": "ALTER TABLE lead_interactions ADD COLUMN interaction_metadata JSON",
        },
        "mls_opportunities": {
            "source_url": "ALTER TABLE mls_opportunities ADD COLUMN source_url VARCHAR(500)",
            "score": "ALTER TABLE mls_opportunities ADD COLUMN score INTEGER DEFAULT 0",
            "score_label": "ALTER TABLE mls_opportunities ADD COLUMN score_label VARCHAR(32) DEFAULT 'watch'",
            "priority": "ALTER TABLE mls_opportunities ADD COLUMN priority VARCHAR(16) DEFAULT 'medium'",
            "summary": "ALTER TABLE mls_opportunities ADD COLUMN summary TEXT",
            "source_payload": "ALTER TABLE mls_opportunities ADD COLUMN source_payload JSON",
            "attached_lead_ids": "ALTER TABLE mls_opportunities ADD COLUMN attached_lead_ids JSON",
        },
        "tasks": {
            "team_id": "ALTER TABLE tasks ADD COLUMN team_id INTEGER",
            "owner_user_id": "ALTER TABLE tasks ADD COLUMN owner_user_id INTEGER",
            "review_state": "ALTER TABLE tasks ADD COLUMN review_state VARCHAR(24) DEFAULT 'new'",
            "recurring_rule": "ALTER TABLE tasks ADD COLUMN recurring_rule VARCHAR(24) DEFAULT 'none'",
            "origin_type": "ALTER TABLE tasks ADD COLUMN origin_type VARCHAR(32)",
            "origin_id": "ALTER TABLE tasks ADD COLUMN origin_id VARCHAR(64)",
            "origin_title": "ALTER TABLE tasks ADD COLUMN origin_title VARCHAR(255)",
            "origin_action_path": "ALTER TABLE tasks ADD COLUMN origin_action_path VARCHAR(255)",
        },
        "assistant_calendar_events": {
            "team_id": "ALTER TABLE assistant_calendar_events ADD COLUMN team_id INTEGER",
            "related_entity_type": "ALTER TABLE assistant_calendar_events ADD COLUMN related_entity_type VARCHAR(64)",
            "related_entity_id": "ALTER TABLE assistant_calendar_events ADD COLUMN related_entity_id INTEGER",
            "external_event_id": "ALTER TABLE assistant_calendar_events ADD COLUMN external_event_id VARCHAR(255)",
        },
        "integration_connections": {
            "provider_account_id": "ALTER TABLE integration_connections ADD COLUMN provider_account_id VARCHAR(255)",
            "account_email": "ALTER TABLE integration_connections ADD COLUMN account_email VARCHAR(255)",
            "refresh_token": "ALTER TABLE integration_connections ADD COLUMN refresh_token TEXT",
            "token_type": "ALTER TABLE integration_connections ADD COLUMN token_type VARCHAR(64)",
            "scopes": "ALTER TABLE integration_connections ADD COLUMN scopes TEXT",
            "expires_at": "ALTER TABLE integration_connections ADD COLUMN expires_at DATETIME",
            "is_active": "ALTER TABLE integration_connections ADD COLUMN is_active BOOLEAN DEFAULT 1",
            "created_at": "ALTER TABLE integration_connections ADD COLUMN created_at DATETIME",
            "updated_at": "ALTER TABLE integration_connections ADD COLUMN updated_at DATETIME",
        },
        "users": {
            "full_name": "ALTER TABLE users ADD COLUMN full_name VARCHAR",
            "team_id": "ALTER TABLE users ADD COLUMN team_id INTEGER",
            "role": "ALTER TABLE users ADD COLUMN role VARCHAR DEFAULT 'agent'",
            "invited_by_user_id": "ALTER TABLE users ADD COLUMN invited_by_user_id INTEGER",
            "created_at": "ALTER TABLE users ADD COLUMN created_at DATETIME",
            "updated_at": "ALTER TABLE users ADD COLUMN updated_at DATETIME",
        },
        "assistant_sessions": {
            "team_id": "ALTER TABLE assistant_sessions ADD COLUMN team_id INTEGER",
        },
        "assistant_preferences": {
            "team_id": "ALTER TABLE assistant_preferences ADD COLUMN team_id INTEGER",
            "assistant_auto_mode": "ALTER TABLE assistant_preferences ADD COLUMN assistant_auto_mode VARCHAR(16) DEFAULT 'assist'",
            "learning_enabled": "ALTER TABLE assistant_preferences ADD COLUMN learning_enabled BOOLEAN DEFAULT 1",
        },
        "assistant_email_drafts": {
            "team_id": "ALTER TABLE assistant_email_drafts ADD COLUMN team_id INTEGER",
        },
        "assistant_attachments": {
            "document_id": "ALTER TABLE assistant_attachments ADD COLUMN document_id VARCHAR(64)",
        },
    }

    with engine.begin() as connection:
        for table_name, statements in migrations.items():
            existing = table_columns.get(table_name, set())
            for column_name, statement in statements.items():
                if column_name not in existing:
                    connection.execute(text(statement))
