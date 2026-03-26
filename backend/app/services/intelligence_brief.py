import logging
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.schemas.assistant_intelligence import DailyIntelligenceBrief, IntelligenceEntityContext
from app.services.proactive_assistant import build_proactive_recommendations
from app.services.assistant_context import get_global_assistant_context

logger = logging.getLogger(__name__)

def generate_daily_intelligence_brief(
    db: Session,
    user_id: int | None = None,
    team_id: int | None = None,
) -> DailyIntelligenceBrief:
    """
    Computes the overarching daily operations brief.
    Combines basic aggregated metrics with prioritized Next-Best-Action recommendations.
    """
    now = datetime.now(timezone.utc)
    
    # 1. Base Aggregations
    ops_context = get_global_assistant_context(db, user_id=user_id, team_id=team_id)
    
    # 2. Priority Engine / Orchestrated Next Best Actions
    # Build up to 6 top priority recommendations.
    recs = build_proactive_recommendations(
        db,
        surface="command_center",
        limit=6
    )
    
    priority_items = []
    
    # Track items to populate specific counts if we want to
    hot_leads_count = ops_context.total_leads_waiting
    overdue_tasks_count = ops_context.total_tasks_overdue
    upcoming_events_count = ops_context.events_today
    deals_at_risk_count = 0
    unread_messages_count = ops_context.total_messages_unread
    pending_documents_count = 0
    
    for rec in recs:
        # Map our RecommendationResponse into our new IntelligenceEntityContext
        if rec.recommendation_type == "deal_risk":
            deals_at_risk_count += 1
        elif rec.recommendation_type == "document_review":
            pending_documents_count += 1
            
        priority_items.append(
            IntelligenceEntityContext(
                id=rec.id,
                type=rec.related_entity_type or "task",
                label=rec.entity_label or rec.title,
                urgency=rec.priority,
                reason=rec.reason,
                action_route=rec.action_path,
                action_prompt=rec.suggested_prompt
            )
        )
        
    summary = f"Good { 'morning' if now.hour < 12 else 'afternoon' }. "
    if priority_items:
        critical = [p for p in priority_items if p.urgency in ('critical', 'high')]
        if critical:
            summary += f"You have {len(critical)} urgent items that need your attention."
        else:
            summary += "Your day feels balanced. Here are the top suggestions."
    else:
        summary += "You have no pressing items in the queue right now."

    return DailyIntelligenceBrief(
        summary=summary,
        hot_leads_count=hot_leads_count,
        overdue_tasks_count=overdue_tasks_count,
        upcoming_events_count=upcoming_events_count,
        deals_at_risk_count=deals_at_risk_count,
        unread_messages_count=unread_messages_count,
        pending_documents_count=pending_documents_count,
        priority_items=priority_items,
        generated_at=now.isoformat()
    )
