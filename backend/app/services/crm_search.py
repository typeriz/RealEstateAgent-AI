import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional, Tuple

from sqlalchemy import or_, and_, text
from sqlalchemy.orm import Session

from app.models import Lead, LeadNote, lead
from app.schemas.crm_search import (
    CRMSearchIntent,
    CRMSearchResult,
    CRMMatchReason,
    CRMSearchConstraint,
    IntelligenceQueryPlan,
)
from app.services.assistant_llm import generate_json_response, configured_provider_name, model_for_provider

logger = logging.getLogger(__name__)

INTENT_PARSER_PROMPT = """
You are a CRM Search Intent Parser.
Your goal is to transform a natural language query into a structured CRMSearchIntent.

Entities supported: lead, contact.
Field constraints supported: budget (integer), stage (string), source (string), heat (string), timeline (string), property_address (string).
Operators supported: eq, gt, lt, contains, recent.

Rules:
1. Identify any dog/pet mentions as note_keywords.
2. Identify location preferences as property_address contains or note_keywords.
3. Identify budget constraints (e.g., "over 900k" -> operator: gt, value: 900000).
4. Identify timeline constraints (e.g., "next 3 months" -> operator: lt, value: 3).
5. Identify inactivity signals (e.g., "no reply in 2 days" -> operator: recent, value: 2).

Return valid JSON only with keys: query, entities, note_keywords, constraints, limit.
The 'query' field should be the original user query.

QUERY:
{query}

JSON RESULT:
"""

def parse_search_intent(query: str) -> Optional[CRMSearchIntent]:
    """
    Uses LLM to parse natural language query into a structured search intent.
    """
    try:
        provider = configured_provider_name()
        model = model_for_provider(provider)
        llm_result = generate_json_response(
            provider=provider,
            model=model,
            system_prompt="You are a CRM query parser. Return JSON.",
            user_prompt=INTENT_PARSER_PROMPT.format(query=query),
        )
        if not llm_result:
            return None
            
        data = json.loads(llm_result.content)
        # Clean up None values for fields with defaults
        if "query" not in data or data["query"] is None:
            data["query"] = query
        if "limit" in data and data["limit"] is None:
            data["limit"] = 5
        if "constraints" in data and isinstance(data["constraints"], list):
            for c in data["constraints"]:
                if "reason" in c and c["reason"] is None:
                    c["reason"] = "Specified in query"
                    
        return CRMSearchIntent(**data)
    except Exception as e:
        logger.error(f"Failed to parse search intent: {e}")
        return None

def search_crm_intelligence(db: Session, query: str, team_id: int) -> List[CRMSearchResult]:
    """
    Main entry point for intelligent CRM search.
    """
    intent = parse_search_intent(query)
    if not intent:
        # Fallback to simple keyword search if LLM fails
        intent = CRMSearchIntent(query=query, note_keywords=[query])
        
    logger.info(f"Searching CRM with intent: {intent.model_dump()}")
    
    # 1. Candidate Retrieval (SQL)
    candidates = retrieve_candidates(db, intent, team_id)
    
    # 2. Multi-Signal Scoring and Reasoning
    results: List[CRMSearchResult] = []
    for lead in candidates:
        score, reasons = score_lead(db, lead, intent)
        if score > 0:
            results.append(CRMSearchResult(
                lead_id=lead.id,
                lead_name=lead.lead_name,
                email=lead.email,
                phone=lead.phone,
                status=lead.status,
                heat_score=lead.heat_score,
                match_reasons=reasons,
                total_score=score,
                explanation="; ".join([r.reason for r in reasons]),
                route=f"/leads/{lead.id}"
            ))
            
    # 3. Final Ranking
    results.sort(key=lambda x: x.total_score, reverse=True)
    return results[:intent.limit]

def retrieve_candidates(db: Session, intent: CRMSearchIntent, team_id: int) -> List[Lead]:
    """
    Finds a broad set of candidate leads using basic SQL filters.
    """
    query = db.query(Lead).filter(Lead.team_id == team_id)
    
    # Basic field filters from intent constraints
    for constraint in intent.constraints:
        if constraint.field == "budget":
            if constraint.operator == "gt":
                query = query.filter(Lead.budget > constraint.value)
            elif constraint.operator == "lt":
                query = query.filter(Lead.budget < constraint.value)
        elif constraint.field == "stage":
            query = query.filter(Lead.status == constraint.value)
        elif constraint.field == "source":
            query = query.filter(Lead.source == constraint.value)

    # Note keyword overlap (broad candidate set)
    if intent.note_keywords:
        note_filters = [Lead.notes.ilike(f"%{kw}%") for kw in intent.note_keywords]
        note_filters.extend([Lead.lead_name.ilike(f"%{kw}%") for kw in intent.note_keywords])
        
        # Also join with LeadNote for broader search
        note_leads = db.query(LeadNote.lead_id).filter(
            LeadNote.team_id == team_id,
            or_(*[LeadNote.content.ilike(f"%{kw}%") for kw in intent.note_keywords])
        ).distinct().all()
        
        lead_ids = [r[0] for r in note_leads]
        query = query.filter(or_(Lead.id.in_(lead_ids), *note_filters))
        
    return query.limit(50).all()

def score_lead(db: Session, lead: Lead, intent: CRMSearchIntent) -> Tuple[float, List[CRMMatchReason]]:
    """
    Calculates search score and generates explainable reasons.
    """
    score = 0.0
    reasons: List[CRMMatchReason] = []
    
    # 1. Note / Memory Matches (High Signal)
    for kw in intent.note_keywords:
        if lead.notes and kw.lower() in lead.notes.lower():
            reason = f"Note mentioned '{kw}'"
            score += 10.0
            reasons.append(CRMMatchReason(signal="note_memory", reason=reason, snippet=lead.notes[:100], score_contribution=10.0))
            
        # Check specific LeadNotes
        specific_notes = db.query(LeadNote).filter(LeadNote.lead_id == lead.id, LeadNote.content.ilike(f"%{kw}%")).all()
        for note in specific_notes:
            score += 8.0
            reasons.append(CRMMatchReason(signal="note_memory", reason=f"CRM note mentioned '{kw}'", snippet=note.content[:100], score_contribution=8.0))

    # 2. Intelligence / Qualification Signals
    qual = lead.qualification_summary or {}
    for kw in intent.note_keywords:
        motivation = qual.get("motivation", "") or ""
        if kw.lower() in motivation.lower():
            score += 12.0
            reasons.append(CRMMatchReason(signal="intelligence", reason=f"Extracted motivation includes '{kw}'", score_contribution=12.0))
            
    # 3. Structured Field Bonus
    for constraint in intent.constraints:
        if constraint.field == "budget" and lead.budget:
            if constraint.operator == "gt" and lead.budget > constraint.value:
                score += 5.0
                reasons.append(CRMMatchReason(signal="structured_field", reason=f"Budget ${lead.budget:,.0f} is over target", score_contribution=5.0))
    
    # 4. Activity Signals (Inactivity/Stale)
    if "no reply" in intent.query.lower() or "not replied" in intent.query.lower():
        now = datetime.now(timezone.utc)
        last_inbound = lead.last_inbound_at.replace(tzinfo=timezone.utc) if lead.last_inbound_at else None
        last_contacted = lead.last_contacted_at.replace(tzinfo=timezone.utc) if lead.last_contacted_at else None
        
        if last_inbound and (now - last_inbound).days >= 2:
            score += 15.0
            reasons.append(CRMMatchReason(signal="timeline", reason=f"No inbound reply in {(now - last_inbound).days} days", score_contribution=15.0))

    return score, reasons
