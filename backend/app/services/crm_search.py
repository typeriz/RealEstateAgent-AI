import json
import logging
import re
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


def _parse_numeric_amount(raw: str) -> int:
    cleaned = raw.replace(",", "").replace("$", "").strip().lower()
    multiplier = 1
    if cleaned.endswith("k"):
        multiplier = 1_000
        cleaned = cleaned[:-1]
    elif cleaned.endswith("m"):
        multiplier = 1_000_000
        cleaned = cleaned[:-1]
    return int(float(cleaned) * multiplier)


def _keyword_snippet(text: str | None, keyword: str, *, limit: int = 180) -> str | None:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return None
    normalized = cleaned.lower()
    keyword_normalized = keyword.lower().strip()
    match_index = normalized.find(keyword_normalized) if keyword_normalized else -1
    if match_index < 0:
        return cleaned[:limit].rstrip()

    context_before = 35
    context_after = max(90, limit - context_before)
    start = max(0, match_index - context_before)
    end = min(len(cleaned), match_index + len(keyword) + context_after)
    if start > 0:
        sentence_start = max(cleaned.rfind(". ", start, match_index), cleaned.rfind("; ", start, match_index))
        if sentence_start >= start:
            start = sentence_start + 2
        else:
            next_space = cleaned.find(" ", start, match_index)
            if next_space > start:
                start = next_space + 1
    snippet = cleaned[start:end].strip()
    if start > 0:
        snippet = "... " + snippet
    if end < len(cleaned):
        snippet += " ..."
    return snippet


def _heuristic_search_intent(query: str) -> Optional[CRMSearchIntent]:
    normalized = query.lower()
    note_keywords: list[str] = []
    constraints: list[CRMSearchConstraint] = []

    def add_keyword(value: str) -> None:
        cleaned = re.sub(r"\s+", " ", value.strip().lower()).strip(" .?!,;:\"'")
        if cleaned and cleaned not in note_keywords:
            note_keywords.append(cleaned)

    keyword_aliases = {
        "dog": {"dog", "dogs", "puppy", "puppies", "golden retriever"},
        "pet": {"pet", "pets"},
        "bald": {"bald", "bald head"},
        "fremont": {"fremont"},
        "schools": {"school", "schools"},
        "pool": {"pool", "spa"},
        "garden": {"garden", "yard", "backyard"},
    }
    for canonical, terms in keyword_aliases.items():
        if any(term in normalized for term in terms):
            add_keyword(canonical)

    memory_match = re.search(
        r"\b(?:who|which\s+(?:lead|contact))\s+(?:had|has|was|is|mentioned|wanted|wants)\s+(?:a\s+|an\s+|the\s+)?(?P<phrase>.+?)[?.!]*$",
        normalized,
    )
    if memory_match:
        phrase = re.sub(r"\b(?:lead|contact|person|client)\b", "", memory_match.group("phrase"))
        phrase = re.sub(r"\s+", " ", phrase).strip(" .?!,;:\"'")
        if phrase:
            add_keyword(phrase)
            stopwords = {"a", "an", "the", "had", "has", "was", "is", "who", "which", "lead", "contact", "client", "person"}
            for token in re.findall(r"[a-z0-9][a-z0-9'-]*", phrase):
                if len(token) > 2 and token not in stopwords:
                    add_keyword(token)

    budget_match = re.search(
        r"(?:budget\s+)?(?:over|above|greater than|more than|at least)\s+\$?([\d,.]+(?:k|m)?)",
        normalized,
    )
    if budget_match and "budget" in normalized:
        constraints.append(
            CRMSearchConstraint(
                field="budget",
                operator="gt",
                value=_parse_numeric_amount(budget_match.group(1)),
                reason="Budget threshold specified in query",
            )
        )

    max_budget_match = re.search(
        r"(?:budget\s+)?(?:under|below|less than|at most)\s+\$?([\d,.]+(?:k|m)?)",
        normalized,
    )
    if max_budget_match and "budget" in normalized:
        constraints.append(
            CRMSearchConstraint(
                field="budget",
                operator="lt",
                value=_parse_numeric_amount(max_budget_match.group(1)),
                reason="Maximum budget specified in query",
            )
        )

    if "no reply" in normalized or "not replied" in normalized:
        note_keywords.append("reply")

    if not note_keywords and not constraints:
        return None

    return CRMSearchIntent(query=query, note_keywords=note_keywords, constraints=constraints, limit=5)


def _simple_name_search_intent(query: str) -> Optional[CRMSearchIntent]:
    normalized = re.sub(r"\s+", " ", (query or "").strip())
    if not normalized or len(normalized) > 60:
        return None
    if not re.fullmatch(r"[A-Za-z][A-Za-z'’.\-]*(?:\s+[A-Za-z][A-Za-z'’.\-]*){0,2}", normalized):
        return None
    tokens = [token for token in normalized.split(" ") if token]
    if not tokens:
        return None
    blocked_terms = {"help", "hello", "hi", "hey", "thanks", "thank you", "yes", "no", "okay", "ok"}
    if normalized.lower() in blocked_terms:
        return None
    return CRMSearchIntent(query=query, entities=["lead"], note_keywords=tokens, constraints=[], limit=5)

def parse_search_intent(query: str) -> Optional[CRMSearchIntent]:
    """
    Uses LLM to parse natural language query into a structured search intent.
    """
    name_intent = _simple_name_search_intent(query)
    if name_intent is not None:
        return name_intent
    heuristic_intent = _heuristic_search_intent(query)
    if heuristic_intent is not None:
        return heuristic_intent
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
        return heuristic_intent

def search_crm_intelligence(db: Session, query: str, team_id: int | None) -> List[CRMSearchResult]:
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
    scored_results: List[tuple[float, datetime, CRMSearchResult]] = []
    for lead in candidates:
        score, reasons = score_lead(db, lead, intent)
        if score > 0:
            result = CRMSearchResult(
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
            )
            created_at = lead.created_at or datetime.min.replace(tzinfo=timezone.utc)
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            scored_results.append((score, created_at, result))
            
    # 3. Final Ranking
    scored_results.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored_results[:intent.limit]]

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
        if lead.lead_name and kw.lower() in lead.lead_name.lower():
            exactish = lead.lead_name.lower() == kw.lower() or kw.lower() in lead.lead_name.lower().split()
            score_boost = 18.0 if exactish else 14.0
            reasons.append(
                CRMMatchReason(
                    signal="lead_name",
                    reason=f"Lead name matches '{kw}'",
                    snippet=lead.lead_name,
                    score_contribution=score_boost,
                )
            )
            score += score_boost
        if lead.notes and kw.lower() in lead.notes.lower():
            reason = f"Note mentioned '{kw}'"
            score += 10.0
            reasons.append(CRMMatchReason(signal="note_memory", reason=reason, snippet=_keyword_snippet(lead.notes, kw), score_contribution=10.0))
            
        # Check specific LeadNotes
        specific_notes = db.query(LeadNote).filter(LeadNote.lead_id == lead.id, LeadNote.content.ilike(f"%{kw}%")).all()
        for note in specific_notes:
            score += 8.0
            reasons.append(CRMMatchReason(signal="note_memory", reason=f"CRM note mentioned '{kw}'", snippet=_keyword_snippet(note.content, kw), score_contribution=8.0))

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
