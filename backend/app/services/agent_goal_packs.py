from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable


def normalize_goal_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "")).strip().lower()


def _context_lead(context: dict[str, Any]) -> dict[str, Any]:
    lead = context.get("lead")
    return lead if isinstance(lead, dict) else {}


def _context_pipeline(context: dict[str, Any]) -> dict[str, Any]:
    pipeline = context.get("pipeline")
    return pipeline if isinstance(pipeline, dict) else {}


def _context_document(context: dict[str, Any]) -> dict[str, Any]:
    document = context.get("document")
    return document if isinstance(document, dict) else {}


def _lead_id(context: dict[str, Any]) -> int | None:
    lead = _context_lead(context)
    raw_id = lead.get("id")
    if isinstance(raw_id, int):
        return raw_id
    pipeline = _context_pipeline(context)
    raw_pipeline_lead_id = pipeline.get("lead_id")
    if isinstance(raw_pipeline_lead_id, int):
        return raw_pipeline_lead_id
    entity_id = context.get("entity_id")
    if context.get("entity_type") == "lead" and isinstance(entity_id, int):
        return entity_id
    return None


def _lead_name(context: dict[str, Any], fallback: str = "this lead") -> str:
    return str(_context_lead(context).get("name") or fallback)


def _lead_email(context: dict[str, Any]) -> str | None:
    value = _context_lead(context).get("email")
    return str(value) if value else None


def _lead_phone(context: dict[str, Any]) -> str | None:
    value = _context_lead(context).get("phone")
    return str(value) if value else None


def _document_name(context: dict[str, Any], fallback: str = "this document") -> str:
    document = _context_document(context)
    return str(document.get("file_name") or fallback)


def _document_id(context: dict[str, Any]) -> str | None:
    document = _context_document(context)
    raw = document.get("document_id")
    return str(raw) if raw else None


def _showing_event(context: dict[str, Any]) -> dict[str, Any]:
    events = context.get("lead_events")
    if not isinstance(events, list):
        return {}
    normalized = []
    for item in events:
        if isinstance(item, dict):
            normalized.append(item)
    for item in normalized:
        title = normalize_goal_text(str(item.get("title") or ""))
        appointment_type = normalize_goal_text(str(item.get("appointment_type") or ""))
        if "showing" in title or appointment_type == "showing":
            return item
    return normalized[0] if normalized else {}


def _priority_context(context: dict[str, Any]) -> dict[str, Any]:
    items = context.get("priority_items")
    if not isinstance(items, list) or not items:
        return {}
    top = items[0]
    return top if isinstance(top, dict) else {}


def _step_template(
    step_type: str,
    title: str,
    description: str,
    *,
    tool_name: str | None = None,
    tool_arguments: dict[str, Any] | None = None,
    requires_approval: bool = False,
    risk_level: str | None = None,
    step_group: str | None = None,
    execution_expectation: str | None = None,
) -> dict[str, Any]:
    return {
        "step_type": step_type,
        "title": title,
        "description": description,
        "tool_name": tool_name,
        "tool_arguments": dict(tool_arguments or {}),
        "requires_approval": requires_approval,
        "risk_level": risk_level,
        "step_group": step_group,
        "execution_expectation": execution_expectation,
    }


def _lead_follow_up_body(context: dict[str, Any]) -> str:
    lead = _context_lead(context)
    if not lead:
        return "I reviewed the file and prepared the next follow-up. Let me know if you want me to send it."
    name = lead.get("name") or "there"
    property_address = lead.get("property_address") or "the property"
    return f"Hi {name}, I reviewed your file and wanted to follow up on {property_address}. Let me know what questions you want to tackle next."


def _document_follow_up_body(context: dict[str, Any]) -> str:
    filename = _document_name(context)
    return f"I reviewed {filename} and flagged a few items that may need clarification. Reply here and I can walk you through each one."


def _showing_confirmation_body(context: dict[str, Any]) -> str:
    lead_name = _lead_name(context, "there")
    event = _showing_event(context)
    starts_at = event.get("starts_at")
    location = event.get("location") or "the property"
    when = f" for {starts_at}" if starts_at else ""
    return f"Hi {lead_name}, I reviewed everything for your showing{when} at {location}. I will send over any final details you need before we meet."


def _task_due(context: dict[str, Any]) -> str | None:
    event = _showing_event(context)
    starts_at = event.get("starts_at")
    return str(starts_at) if starts_at else None


def _lead_scope(context: dict[str, Any]) -> str | None:
    lead = _context_lead(context)
    return str(lead.get("name")) if lead.get("name") else "Active lead"


def _deal_scope(context: dict[str, Any]) -> str | None:
    pipeline = _context_pipeline(context)
    if pipeline.get("title"):
        return str(pipeline["title"])
    return _lead_scope(context) or "Active deal"


def _document_scope(context: dict[str, Any]) -> str | None:
    return _document_name(context, "Current document")


def _showing_scope(context: dict[str, Any]) -> str | None:
    event = _showing_event(context)
    if event.get("title"):
        return str(event["title"])
    return _lead_scope(context) or "Upcoming showing"


def _priorities_scope(_context: dict[str, Any]) -> str | None:
    return "Today"


def _handle_lead_steps(goal_text: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    lead_id = _lead_id(context)
    lead_name = _lead_name(context)
    steps = [
        _step_template("inspect", "Load lead context", f"Review the CRM profile, current stage, and core details for {lead_name}.", step_group="Completed"),
        _step_template("inspect", "Inspect recent conversation", f"Review recent interactions, open tasks, and notes for {lead_name}.", step_group="Completed"),
        _step_template("inspect", "Inspect notes and memory", f"Check saved notes, memory, and follow-up signals for {lead_name}.", step_group="Completed"),
        _step_template(
            "tool",
            "Review deal timeline",
            f"Pull timeline, risks, and missing actions for {lead_name}.",
            tool_name="getDealTimeline",
            tool_arguments={"lead_id": lead_id},
            step_group="Insights",
        ),
        _step_template("analyze", "Detect missing actions", f"Summarize what is stalled, overdue, or missing for {lead_name}.", step_group="Insights"),
        _step_template(
            "tool",
            "Create internal follow-up task",
            f"Create the next safe internal task for {lead_name}.",
            tool_name="createTask",
            tool_arguments={
                "title": f"Follow up with {lead_name}",
                "priority": "high",
                "notes": f"Created by the agent runtime while handling this lead: {goal_text}",
                "related_entity_type": "lead",
                "related_entity_id": lead_id,
            },
            step_group="Auto actions",
        ),
        _step_template(
            "tool",
            "Draft follow-up message",
            f"Prepare an internal follow-up draft for {lead_name}.",
            tool_name="createLeadFollowup",
            tool_arguments={"lead_id": lead_id, "tone": "warm"},
            step_group="Auto actions",
        ),
    ]
    if lead_id is not None and (_lead_email(context) or _lead_phone(context)):
        steps.append(
            _step_template(
                "approval",
                "Stage outbound follow-up",
                f"Pause before sending the follow-up to {lead_name}.",
                tool_name="sendLeadMessage",
                tool_arguments={
                    "lead_reference": str(lead_id),
                    "channel": "sms" if _lead_phone(context) else "email",
                    "body": _lead_follow_up_body(context),
                    "subject": f"Follow-up for {lead_name}",
                },
                requires_approval=True,
                execution_expectation="approval",
                step_group="Pending approval",
            )
        )
    steps.append(_step_template("summary", "Summarize the run", "Present what was completed, what was automated, and anything still waiting on approval.", step_group="Next steps"))
    return steps


def _handle_deal_steps(goal_text: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    lead_id = _lead_id(context)
    lead_name = _lead_name(context, "this deal")
    steps = [
        _step_template("inspect", "Load deal context", "Review the linked lead, pipeline stage, open tasks, documents, and calendar context for this deal.", step_group="Completed"),
        _step_template(
            "tool",
            "Review transaction coordinator snapshot",
            "Pull the transaction health, document coverage, deadlines, missing items, and next actions for this deal.",
            tool_name="getTransactionCoordinatorSnapshot",
            tool_arguments={"lead_id": lead_id},
            step_group="Insights",
        ),
        _step_template("analyze", "Compute risks and missing actions", "Summarize the biggest risks, missing actions, document gaps, and upcoming deadlines.", step_group="Insights"),
        _step_template(
            "tool",
            "Create next deal task",
            f"Create the next internal deal task for {lead_name}.",
            tool_name="createTask",
            tool_arguments={
                "title": f"Advance next step for {lead_name}",
                "priority": "high",
                "notes": f"Created by the agent runtime while handling this deal: {goal_text}",
                "related_entity_type": "lead",
                "related_entity_id": lead_id,
            },
            step_group="Auto actions",
        ),
        _step_template(
            "tool",
            "Draft next outreach",
            f"Draft the next deal follow-up for {lead_name}.",
            tool_name="createLeadFollowup",
            tool_arguments={"lead_id": lead_id, "tone": "professional"},
            step_group="Auto actions",
        ),
    ]
    if _lead_email(context):
        steps.append(
            _step_template(
                "approval",
                "Stage deal follow-up email",
                f"Pause before sending the deal update to {lead_name}.",
                tool_name="sendEmail",
                tool_arguments={
                    "to_email": _lead_email(context),
                    "subject": f"Next steps for {lead_name}",
                    "body": _lead_follow_up_body(context),
                },
                requires_approval=True,
                execution_expectation="approval",
                step_group="Pending approval",
            )
        )
    elif lead_id is not None and _lead_phone(context):
        steps.append(
            _step_template(
                "approval",
                "Stage deal follow-up text",
                f"Pause before sending the deal update to {lead_name}.",
                tool_name="sendLeadMessage",
                tool_arguments={
                    "lead_reference": str(lead_id),
                    "channel": "sms",
                    "body": _lead_follow_up_body(context),
                    "subject": f"Next steps for {lead_name}",
                },
                requires_approval=True,
                execution_expectation="approval",
                step_group="Pending approval",
            )
        )
    steps.append(_step_template("summary", "Summarize the run", "Present the deal status, risks, and next recommended actions.", step_group="Next steps"))
    return steps


def _handle_document_steps(goal_text: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    lead_id = _lead_id(context)
    document_id = _document_id(context)
    document_name = _document_name(context)
    steps = [
        _step_template("inspect", "Load document context", f"Review the selected file and any related lead or deal context for {document_name}.", step_group="Completed"),
        _step_template(
            "tool",
            "Load transaction coordinator snapshot",
            "Review the deal-side context before acting on the uploaded document.",
            tool_name="getTransactionCoordinatorSnapshot",
            tool_arguments={"lead_id": lead_id},
            step_group="Insights",
        ),
        _step_template(
            "tool",
            "Analyze the document",
            f"Run document intelligence on {document_name}.",
            tool_name="analyzeDocumentIntelligence",
            tool_arguments={"document_id": document_id, "query": goal_text or f"Review {document_name} and extract what matters."},
            step_group="Insights",
        ),
        _step_template(
            "tool",
            "Compare against California knowledge",
            f"Compare {document_name} to California real estate concepts.",
            tool_name="compareDocumentToKnowledgeBase",
            tool_arguments={"document_id": document_id, "query": f"Review {document_name} for missing, unclear, or important California real estate concepts."},
            step_group="Insights",
        ),
        _step_template("analyze", "Extract deadlines and action items", f"Summarize the key findings, deadlines, and follow-up items from {document_name}.", step_group="Insights"),
        _step_template(
            "tool",
            "Create document review task",
            f"Create a follow-up task for issues found in {document_name}.",
            tool_name="createTask",
            tool_arguments={
                "title": f"Review follow-up items from {document_name}",
                "priority": "high",
                "notes": f"Created while handling {document_name}.",
                "related_entity_type": "lead" if lead_id is not None else None,
                "related_entity_id": lead_id,
            },
            step_group="Auto actions",
        ),
    ]
    if lead_id is not None:
        steps.append(
            _step_template(
                "tool",
                "Record document note",
                f"Save a note with the important document findings for {_lead_name(context)}.",
                tool_name="attachNoteToContact",
                tool_arguments={"lead_id": lead_id, "note": f"Document review completed for {document_name}. Capture deadlines, unclear concepts, and follow-up items."},
                step_group="Auto actions",
            )
        )
    if _lead_email(context):
        steps.append(
            _step_template(
                "approval",
                "Stage clarification email",
                "Pause before sending an external clarification request.",
                tool_name="sendEmail",
                tool_arguments={
                    "to_email": _lead_email(context),
                    "subject": f"Clarification needed for {document_name}",
                    "body": _document_follow_up_body(context),
                },
                requires_approval=True,
                execution_expectation="approval",
                step_group="Pending approval",
            )
        )
    steps.append(_step_template("summary", "Summarize the run", "Present the findings, created follow-up work, and anything still waiting on approval.", step_group="Next steps"))
    return steps


def _review_missing_items_steps(goal_text: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    lead_id = _lead_id(context)
    lead_name = _lead_name(context, "this transaction")
    steps = [
        _step_template("inspect", "Load transaction context", "Review the lead, deal stage, documents, tasks, and recent activity for this transaction.", step_group="Completed"),
        _step_template(
            "tool",
            "Review transaction coordinator snapshot",
            "Pull missing items, document coverage gaps, and uncovered deadlines for this transaction.",
            tool_name="getTransactionCoordinatorSnapshot",
            tool_arguments={"lead_id": lead_id},
            step_group="Insights",
        ),
        _step_template("analyze", "Group the missing work", "Separate safe internal actions from risky external follow-up needs.", step_group="Insights"),
        _step_template(
            "tool",
            "Create the highest-priority internal task",
            f"Create the safest internal follow-up task for {lead_name}.",
            tool_name="createTask",
            tool_arguments={
                "title": f"Review missing transaction items for {lead_name}",
                "priority": "high",
                "notes": f"Created by the agent runtime while reviewing missing transaction items: {goal_text}",
                "related_entity_type": "lead",
                "related_entity_id": lead_id,
            },
            step_group="Auto actions",
        ),
        _step_template("summary", "Summarize the run", "Present the missing items, what was handled, and what still needs approval.", step_group="Next steps"),
    ]
    return steps


def _prepare_showing_steps(goal_text: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    lead_id = _lead_id(context)
    lead_name = _lead_name(context)
    event = _showing_event(context)
    showing_label = str(event.get("title") or f"Showing for {lead_name}")
    due_date = _task_due(context)
    steps = [
        _step_template("inspect", "Load showing context", f"Review the upcoming appointment, lead context, and showing details for {lead_name}.", step_group="Completed"),
        _step_template("inspect", "Check appointment details", f"Confirm timing, location, and current status for {showing_label}.", step_group="Completed"),
        _step_template("analyze", "Check missing confirmations", "Identify any missing confirmations, logistics, or prep work before the showing.", step_group="Insights"),
        _step_template("analyze", "Generate readiness checklist", "Assemble the short checklist needed before the showing.", step_group="Insights"),
        _step_template(
            "tool",
            "Create showing prep task",
            f"Create the main prep task for {showing_label}.",
            tool_name="createTask",
            tool_arguments={
                "title": f"Prepare showing for {lead_name}",
                "due_date": due_date,
                "priority": "high",
                "notes": f"Created by the agent runtime while preparing {showing_label}: {goal_text}",
                "related_entity_type": "lead" if lead_id is not None else None,
                "related_entity_id": lead_id,
            },
            step_group="Auto actions",
        ),
        _step_template(
            "tool",
            "Create logistics reminder",
            f"Create a logistics and materials reminder for {showing_label}.",
            tool_name="createTask",
            tool_arguments={
                "title": f"Confirm logistics for {lead_name}",
                "due_date": due_date,
                "priority": "medium",
                "notes": "Reminder generated by the agent runtime for showing preparation.",
                "related_entity_type": "lead" if lead_id is not None else None,
                "related_entity_id": lead_id,
            },
            step_group="Auto actions",
        ),
    ]
    if lead_id is not None and (_lead_phone(context) or _lead_email(context)):
        steps.append(
            _step_template(
                "approval",
                "Stage confirmation message",
                f"Pause before sending the final confirmation for {showing_label}.",
                tool_name="sendLeadMessage",
                tool_arguments={
                    "lead_reference": str(lead_id),
                    "channel": "sms" if _lead_phone(context) else "email",
                    "body": _showing_confirmation_body(context),
                    "subject": f"Showing confirmation for {lead_name}",
                },
                requires_approval=True,
                execution_expectation="approval",
                step_group="Pending approval",
            )
        )
    steps.append(_step_template("summary", "Summarize the run", "Present showing readiness, prep tasks, and anything still waiting on approval.", step_group="Next steps"))
    return steps


def _handle_priorities_steps(goal_text: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    top_priority = _priority_context(context)
    priority_title = str(top_priority.get("title") or "Top priority review")
    priority_entity_type = top_priority.get("related_entity_type")
    priority_entity_id = top_priority.get("related_entity_id")
    lead_id = _lead_id(context)
    lead_name = _lead_name(context, "priority contacts")
    steps = [
        _step_template("inspect", "Load daily intelligence", "Review the daily intelligence brief and highest-priority items in the workspace.", step_group="Completed"),
        _step_template("analyze", "Group top priorities", "Group the hottest priorities by urgency, entity, and next action.", step_group="Insights"),
        _step_template(
            "tool",
            "Create top-priority task",
            "Create the primary internal task for the hottest priority.",
            tool_name="createTask",
            tool_arguments={
                "title": priority_title,
                "priority": "high",
                "notes": f"Created by the agent runtime while handling priorities: {goal_text}",
                "related_entity_type": priority_entity_type,
                "related_entity_id": priority_entity_id,
            },
            step_group="Auto actions",
        ),
    ]
    if lead_id is not None:
        steps.append(
            _step_template(
                "tool",
                "Draft highest-value follow-up",
                f"Draft the best follow-up for {lead_name}.",
                tool_name="createLeadFollowup",
                tool_arguments={"lead_id": lead_id, "tone": "warm"},
                step_group="Auto actions",
            )
        )
    if lead_id is not None and (_lead_phone(context) or _lead_email(context)):
        steps.append(
            _step_template(
                "approval",
                "Stage priority outreach",
                "Pause before sending the highest-value external message tied to the current priority.",
                tool_name="sendLeadMessage",
                tool_arguments={
                    "lead_reference": str(lead_id),
                    "channel": "sms" if _lead_phone(context) else "email",
                    "body": _lead_follow_up_body(context),
                    "subject": f"Follow-up for {lead_name}",
                },
                requires_approval=True,
                execution_expectation="approval",
                step_group="Pending approval",
            )
        )
    steps.append(_step_template("summary", "Summarize the run", "Present what was handled, what was automated, and any risky actions waiting for approval.", step_group="Next steps"))
    return steps


GoalScopeBuilder = Callable[[dict[str, Any]], str | None]
GoalStepsBuilder = Callable[[str, dict[str, Any]], list[dict[str, Any]]]


@dataclass(frozen=True)
class AgentGoalPack:
    goal_type: str
    name: str
    description: str
    trigger_phrases: tuple[str, ...]
    required_context_keys: tuple[str, ...]
    tool_expectations: tuple[str, ...]
    missing_context_message: str | None
    build_scope: GoalScopeBuilder
    build_steps: GoalStepsBuilder


GOAL_PACKS: dict[str, AgentGoalPack] = {
    "handle_lead": AgentGoalPack(
        goal_type="handle_lead",
        name="Handle lead",
        description="Review lead context, create safe internal work, and stage outbound follow-up when needed.",
        trigger_phrases=("handle this lead", "take care of this lead", "follow up on this lead", "handle this buyer", "handle this seller", "handle this contact"),
        required_context_keys=("lead",),
        tool_expectations=("getDealTimeline", "createTask", "createLeadFollowup", "sendLeadMessage"),
        missing_context_message="I need an active lead context to handle this lead.",
        build_scope=_lead_scope,
        build_steps=_handle_lead_steps,
    ),
    "handle_deal": AgentGoalPack(
        goal_type="handle_deal",
        name="Handle deal",
        description="Review deal health, surface risks and missing actions, and prepare next steps.",
        trigger_phrases=(
            "take care of this deal",
            "handle this deal",
            "review this deal",
            "what's going on with this deal",
            "handle this transaction",
            "take care of this transaction",
            "review this transaction",
            "prepare this for closing",
            "what does the tc need to do next",
        ),
        required_context_keys=("lead",),
        tool_expectations=("getTransactionCoordinatorSnapshot", "createTask", "createLeadFollowup", "sendEmail"),
        missing_context_message="I need a lead or deal context to take care of this deal.",
        build_scope=_deal_scope,
        build_steps=_handle_deal_steps,
    ),
    "handle_document": AgentGoalPack(
        goal_type="handle_document",
        name="Handle document",
        description="Read, analyze, compare, and organize follow-up work from the active document.",
        trigger_phrases=("handle this disclosure package", "handle this document", "review this document", "review this pdf", "process this file", "handle this loan estimate", "review this packet", "handle this package"),
        required_context_keys=("document",),
        tool_expectations=("getTransactionCoordinatorSnapshot", "analyzeDocumentIntelligence", "compareDocumentToKnowledgeBase", "createTask", "attachNoteToContact"),
        missing_context_message="I need an uploaded document to review before I can handle this request.",
        build_scope=_document_scope,
        build_steps=_handle_document_steps,
    ),
    "prepare_showing": AgentGoalPack(
        goal_type="prepare_showing",
        name="Prepare showing",
        description="Check showing readiness, create prep work, and stage confirmations safely.",
        trigger_phrases=("prepare everything for tomorrow's showing", "prepare this showing", "prepare for this showing", "get this ready for tomorrow", "get this ready for tomorrow's showing"),
        required_context_keys=("lead",),
        tool_expectations=("createTask", "sendLeadMessage"),
        missing_context_message="I need the active showing or lead context before I can prepare it.",
        build_scope=_showing_scope,
        build_steps=_prepare_showing_steps,
    ),
    "handle_priorities": AgentGoalPack(
        goal_type="handle_priorities",
        name="Handle priorities",
        description="Review daily intelligence, act on the top priorities, and stage any risky outreach.",
        trigger_phrases=("handle today's priorities", "handle my priorities", "handle priorities", "what should i do today", "find my hottest buyers"),
        required_context_keys=(),
        tool_expectations=("createTask", "createLeadFollowup", "sendLeadMessage"),
        missing_context_message=None,
        build_scope=_priorities_scope,
        build_steps=_handle_priorities_steps,
    ),
    "review_missing_items": AgentGoalPack(
        goal_type="review_missing_items",
        name="Review missing items",
        description="Review the transaction coordinator snapshot and handle the missing transaction work.",
        trigger_phrases=("figure out what's missing here", "review missing items", "what's missing here", "take care of whatever is missing here"),
        required_context_keys=("lead",),
        tool_expectations=("getTransactionCoordinatorSnapshot", "createTask"),
        missing_context_message="I need a lead or deal context before I can review the missing transaction items.",
        build_scope=_deal_scope,
        build_steps=_review_missing_items_steps,
    ),
}


def detect_goal_pack(message: str, context: dict[str, Any]) -> AgentGoalPack | None:
    normalized = normalize_goal_text(message)
    if not normalized:
        return None
    for pack in GOAL_PACKS.values():
        if any(phrase in normalized for phrase in pack.trigger_phrases):
            return pack
    if normalized in {"handle this", "take care of this", "get this ready for me"}:
        entity_type = str(context.get("entity_type") or "")
        if entity_type == "lead":
            return GOAL_PACKS["handle_lead"]
        if entity_type in {"pipeline", "deal"}:
            return GOAL_PACKS["handle_deal"]
        attachments = context.get("attachments") or context.get("session_attachments")
        if attachments:
            return GOAL_PACKS["handle_document"]
    if "showing" in normalized and any(term in normalized for term in ("prepare", "ready")):
        return GOAL_PACKS["prepare_showing"]
    if any(term in normalized for term in ("document", "pdf", "packet", "file")) and any(term in normalized for term in ("handle", "review", "process")):
        return GOAL_PACKS["handle_document"]
    if any(term in normalized for term in ("missing", "tc need", "closing")) and any(term in normalized for term in ("transaction", "deal", "tc")):
        return GOAL_PACKS["handle_deal"]
    if "priority" in normalized or "priorities" in normalized:
        return GOAL_PACKS["handle_priorities"]
    if "what should i do today" in normalized:
        return GOAL_PACKS["handle_priorities"]
    return None
