from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Lead, AssistantAttachment, AssistantMessage
from app.services.assistant_llm import generate_json_response, configured_provider_name, model_for_provider
from app.services.document_task_persistence import (
    DocumentTaskOrigin,
    DocumentTaskPersistenceError,
    persist_document_task,
)

logger = logging.getLogger(__name__)

INTELLIGENCE_PROMPT = """
You are a Lead Intelligence Extractor. 
Analyze the provided conversation between an Agent/Assistant and a Real Estate Lead.
Your goal is to extract structured qualification data and scheduling intent.

EXTRACT THE FOLLOWING FIELDS (if found):
- budget: Integer (total price)
- timeline: String (e.g., "1-3 months", "Immediate", "Just looking")
- motivation: String (Reason for moving/buying)
- property_type: String (e.g., "Single Family", "Condo", "Investment")
- financing_status: String (e.g., "Pre-approved", "Cash", "Needs help")
- areas_of_interest: List of strings (Cities or neighborhoods)
- scheduling_intent: String (One of: "showing", "consultation", "call", "listing_appointment", "none")
- preferred_times: List of objects {{ "description": string, "normalized_window": ISO window if possible }}

If a field is not mentioned, do NOT invent it. Return null.
Return a valid JSON object only.

CONVERSATION:
{conversation_text}

JSON RESULT:
"""

DOCUMENT_INTELLIGENCE_PROMPT = """
You are a Document Intelligence Specialist.
Analyze the following text extracted from a real estate document (Contract, Disclosure, Addendum, etc.).
Your goal is to extract specific DEADLINES and ACTION ITEMS.

EXTRACT THE FOLLOWING FIELDS:
- deadlines: List of objects {{ "title": string, "date": ISO date, "description": string }}
- action_items: List of objects {{ "title": string, "description": string, "priority": "high"|"medium"|"low" }}
- key_parties: List of strings (Buyer, Seller, Escrow Officer, etc.)
- property_address: String

If a field is not found, return an empty list or null.
Return valid JSON only.

DOCUMENT TEXT:
{document_text}

JSON RESULT:
"""


def extract_lead_intelligence(db: Session, *, lead: Lead, messages: list[AssistantMessage]) -> dict[str, Any]:
    """
    Analyzes the conversation to extract structured intelligence about the lead.
    """
    if not messages:
        return {}

    conversation_text = ""
    for msg in messages:
        role = "Lead" if msg.role == "user" else "Assistant"
        content = msg.content or ""
        conversation_text += f"{role}: {content}\n"

    try:
        provider = configured_provider_name()
        model = model_for_provider(provider)
        llm_result = generate_json_response(
            provider=provider,
            model=model,
            system_prompt="You are a data extraction specialist. Return pure JSON.",
            user_prompt=INTELLIGENCE_PROMPT.format(conversation_text=conversation_text),
        )
        
        if not llm_result:
            return {}
            
        data = json.loads(llm_result.content)
        return data
    except Exception as e:
        logger.error(f"Failed to extract intelligence for lead {lead.id}: {e}")
        return {}


def sync_lead_intelligence(db: Session, *, lead: Lead, messages: list[AssistantMessage]):
    """
    Runs extraction and updates the Lead record's intelligence fields.
    """
    intelligence = extract_lead_intelligence(db, lead=lead, messages=messages)
    if not intelligence:
        return

    # Merge into existing qualification_summary
    current = lead.qualification_summary or {}
    for key, value in intelligence.items():
        if value is not None:
            current[key] = value
    
    lead.qualification_summary = current
    
    # Update AI Summary if we found significant new info
    if intelligence.get("motivation"):
        lead.ai_summary = f"Motivation: {intelligence['motivation']}. " + (lead.ai_summary or "")
    
    db.commit()
    db.refresh(lead)
    logger.info(f"Updated intelligence for lead {lead.id}")


def extract_document_intelligence(db: Session, *, text: str) -> dict[str, Any]:
    """
    Analyzes document text to extract deadlines and action items.
    """
    if not text or len(text) < 20:
        return {}

    try:
        provider = configured_provider_name()
        model = model_for_provider(provider)
        llm_result = generate_json_response(
            provider=provider,
            model=model,
            system_prompt="You are a document analyzer. Extract deadlines and tasks. Return JSON.",
            user_prompt=DOCUMENT_INTELLIGENCE_PROMPT.format(document_text=text[:15000]),
        )
        
        if not llm_result:
            return {}
            
        return json.loads(llm_result.content)
    except Exception as e:
        logger.error(f"Failed to extract document intelligence: {e}")
        return {}


def sync_document_intelligence(db: Session, *, lead: Lead, attachments: list[AssistantAttachment]):
    """
    Processes document attachments to:
    - Extend context extraction to handle long-form text (emails/docs)
    - Extract "Action Items" and "Deadlines" from attachments
    - Automatically create Tasks for these items
    """
    for attachment in attachments:
        if not attachment.extracted_text:
            continue
        
        # Check if we already processed this
        processed_key = f"doc_intel_{attachment.id}"
        if attachment.caption and processed_key in attachment.caption:
            continue

        intel = extract_document_intelligence(db, text=attachment.extracted_text)
        if not intel:
            continue

        try:
            with db.begin_nested():
                for deadline in intel.get("deadlines", []):
                    title = str(deadline.get("title") or "").strip()
                    if not title:
                        continue
                    due_date = None
                    raw_due_date = deadline.get("date")
                    if raw_due_date:
                        normalized = str(raw_due_date).replace("Z", "+00:00")
                        try:
                            parsed = datetime.fromisoformat(normalized)
                            due_date = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
                        except ValueError:
                            raise DocumentTaskPersistenceError(
                                f"Invalid due date extracted from {attachment.original_filename}: {raw_due_date}"
                            )
                    persist_document_task(
                        db,
                        team_id=lead.team_id,
                        owner_user_id=lead.assigned_agent_id,
                        title=f"DEADLINE: {title}",
                        due_date=due_date,
                        priority="high",
                        notes=f"Extracted from {attachment.original_filename}: {deadline.get('description')}",
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                        origin=DocumentTaskOrigin(
                            document_id=attachment.document_id or attachment.id,
                            filename=attachment.original_filename,
                            finding_type="document_sync_deadline",
                            finding_key=f"{title}:{raw_due_date or 'missing'}",
                            require_due_date=True,
                        ),
                        origin_action_path="/assistant/finalize",
                    )
                for item in intel.get("action_items", []):
                    title = str(item.get("title") or "").strip()
                    if not title:
                        continue
                    persist_document_task(
                        db,
                        team_id=lead.team_id,
                        owner_user_id=lead.assigned_agent_id,
                        title=title,
                        due_date=None,
                        priority=str(item.get("priority") or "medium"),
                        notes=f"Extracted from {attachment.original_filename}: {item.get('description')}",
                        related_entity_type="lead",
                        related_entity_id=lead.id,
                        origin=DocumentTaskOrigin(
                            document_id=attachment.document_id or attachment.id,
                            filename=attachment.original_filename,
                            finding_type="document_sync_action_item",
                            finding_key=title,
                        ),
                        origin_action_path="/assistant/finalize",
                    )
                attachment.caption = f"{attachment.caption or ''} [{processed_key}]".strip()
            db.commit()
        except DocumentTaskPersistenceError:
            db.rollback()
            raise
        except Exception:
            db.rollback()
            raise

    logger.info(f"Finished processing documents for lead {lead.id}")
