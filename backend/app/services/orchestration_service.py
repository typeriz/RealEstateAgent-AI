from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.services.post_lead_create_workflow import run_post_lead_create_workflow

logger = logging.getLogger(__name__)


def handle_lead_created(
    db: Session,
    *,
    lead: Lead,
    actor_context: dict[str, Any],
    ensure_sequence: bool = True,
    ensure_first_response_draft: bool = True,
) -> dict[str, Any]:
    """
    Central orchestration point for any lead created in the system.
    This ensures that regardless of intake (Chat, Webhook, Email Parsing),
    the lead gets the same premium follow-up momentum.
    """
    logger.info(f"Orchestrating post-create workflow for lead {lead.id} ({lead.lead_name})")
    
    # 1. Run the core follow-up workflow (Tasks, Drafts, Sequences)
    workflow_result = run_post_lead_create_workflow(
        db,
        lead=lead,
        actor_context=actor_context,
        ensure_sequence=ensure_sequence,
        ensure_first_response_draft=ensure_first_response_draft,
    )
    
    # 2. Future: Trigger Intelligence Extraction (Phase 3)
    # 3. Future: Send Team Notifications (Slack/Email)
    
    return workflow_result
