from __future__ import annotations

from typing import Any

from app.services.assistant_operator_policy import format_operator_response


def _normalize_text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _string_list(values: Any, *, limit: int = 8) -> list[str]:
    if not isinstance(values, list):
        return []
    items: list[str] = []
    seen: set[str] = set()
    for value in values:
        normalized = _normalize_text(value)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        items.append(normalized)
        if len(items) >= limit:
            break
    return items


def _dict_list(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []
    return [item for item in values if isinstance(item, dict)]


def _route_family(route: str | None) -> str:
    normalized = _normalize_text(route)
    if not normalized:
        return "generic"
    if normalized.startswith("/workspace") or normalized.startswith("/listings"):
        return "workspace"
    if normalized.startswith("/leads"):
        return "leads"
    if normalized.startswith("/pipeline"):
        return "pipeline"
    if normalized.startswith("/mail"):
        return "mail"
    if normalized.startswith("/downloads"):
        return "downloads"
    if normalized.startswith("/calendar"):
        return "calendar"
    if normalized.startswith("/tasks"):
        return "tasks"
    if normalized.startswith("/dashboard"):
        return "dashboard"
    if normalized.startswith("/notifications"):
        return "notifications"
    if normalized.startswith("/finance"):
        return "finance"
    if normalized.startswith("/command-center"):
        return "command-center"
    return "generic"


def build_page_context_summary(page_context: dict[str, Any] | None, route: str | None = None) -> str | None:
    if not isinstance(page_context, dict):
        return None
    page_title = _normalize_text(page_context.get("page_title")) or _normalize_text(route) or "Current page"
    page_summary = _normalize_text(page_context.get("page_summary"))
    selected_entities = _dict_list(page_context.get("selected_entities"))
    panels = _dict_list(page_context.get("panels"))
    actions = _string_list(page_context.get("visible_actions"), limit=6)

    parts = [f"Current page snapshot: {page_title}."]
    if page_summary:
        parts.append(page_summary)
    if selected_entities:
        focus = ", ".join(_normalize_text(item.get("label")) for item in selected_entities[:2] if _normalize_text(item.get("label")))
        if focus:
            parts.append(f"Current focus: {focus}.")
    if panels:
        panel_titles = ", ".join(_normalize_text(item.get("title")) for item in panels[:4] if _normalize_text(item.get("title")))
        if panel_titles:
            parts.append(f"Visible sections: {panel_titles}.")
    if actions:
        parts.append(f"Visible actions: {', '.join(actions)}.")
    return " ".join(parts)


def review_current_page(context: dict[str, Any], query: str | None = None) -> dict[str, Any]:
    route = _normalize_text(context.get("route")) or "/"
    page_context = context.get("page_context") if isinstance(context.get("page_context"), dict) else {}
    page_title = _normalize_text(page_context.get("page_title")) or route
    page_summary = _normalize_text(page_context.get("page_summary"))
    selected_entities = _dict_list(page_context.get("selected_entities"))
    panels = _dict_list(page_context.get("panels"))
    visible_actions = _string_list(page_context.get("visible_actions"), limit=8)
    visible_text = _string_list(page_context.get("visible_text"), limit=10)
    family = _route_family(route)

    key_sections = []
    for panel in panels[:5]:
        key_sections.append(
            {
                "title": _normalize_text(panel.get("title")) or "Section",
                "summary": _normalize_text(panel.get("summary")) or ", ".join(_string_list(panel.get("items"), limit=3)) or "Visible on screen.",
            }
        )

    focus_label = _normalize_text(selected_entities[0].get("label")) if selected_entities else ""
    findings: list[str] = []
    next_steps: list[str] = []
    suggested_prompts: list[dict[str, str]] = []

    if family == "workspace":
        findings.extend(
            item for item in [
                f"The workspace is focused on {focus_label}." if focus_label else "The workspace is open with listing operations and studio tools visible.",
                page_summary or None,
                key_sections[1]["summary"] if len(key_sections) > 1 else None,
                key_sections[2]["summary"] if len(key_sections) > 2 else None,
            ]
            if item
        )
        next_steps = [
            "Review the selected listing for missing facts or verification gaps.",
            "Refine or regenerate the listing copy before publishing.",
            "Turn the current recommendations into concrete follow-up tasks.",
        ]
        suggested_prompts = [
            {"label": "Review listing completeness", "prompt": "Review this listing and tell me what is missing."},
            {"label": "Prepare listing copy", "prompt": "Prepare listing copy from what is on this page."},
            {"label": "Create follow-up tasks", "prompt": "Create follow-up tasks from what is on this page."},
        ]
    elif family == "leads":
        findings.extend(item for item in [
            f"The lead page is focused on {focus_label}." if focus_label else "A lead workflow is open on screen.",
            page_summary or None,
        ] if item)
        next_steps = [
            "Check recent activity and identify any stalled follow-up.",
            "Draft the next message or task for this lead.",
            "Review timeline or calendar commitments tied to this lead.",
        ]
        suggested_prompts = [
            {"label": "Handle this lead", "prompt": "Handle this lead."},
            {"label": "Draft follow-up", "prompt": "Draft the right follow-up for this lead."},
            {"label": "Check timeline", "prompt": "What risks or next steps do you see for this lead?"},
        ]
    elif family == "pipeline":
        findings.extend(item for item in [
            "The pipeline or deal view is open.",
            page_summary or None,
            key_sections[0]["summary"] if key_sections else None,
        ] if item)
        next_steps = [
            "Review risk, deadlines, and missing actions on this deal.",
            "Create internal recovery tasks for anything overdue.",
            "Stage outbound communication only after the internal gaps are clear.",
        ]
        suggested_prompts = [
            {"label": "Handle this deal", "prompt": "Handle this deal."},
            {"label": "Review risks", "prompt": "Review this deal and tell me what is at risk."},
            {"label": "Create recovery tasks", "prompt": "Create recovery tasks from this deal page."},
        ]
    elif family == "downloads":
        findings.extend(item for item in [
            "The downloads shelf is open.",
            page_summary or None,
            key_sections[0]["summary"] if key_sections else None,
        ] if item)
        next_steps = [
            "Review the selected file and summarize what matters.",
            "Compare a document-like file against California requirements if needed.",
            "Attach a useful file to an email draft when outreach is next.",
        ]
        suggested_prompts = [
            {"label": "Review this download", "prompt": "Review the selected download and tell me what matters."},
            {"label": "Compare to CA", "prompt": "Compare this file to California requirements."},
            {"label": "Attach to email", "prompt": "Attach that to an email draft."},
        ]
    elif family == "mail":
        findings.extend(item for item in [
            "The mail workspace is open.",
            page_summary or None,
            key_sections[0]["summary"] if key_sections else None,
        ] if item)
        next_steps = [
            "Review the active thread or compose state before sending anything.",
            "Draft the reply or follow-up message that best matches the visible context.",
            "Schedule follow-up work if the thread needs a reminder instead of an immediate send.",
        ]
        suggested_prompts = [
            {"label": "Summarize this thread", "prompt": "Summarize the current mail thread."},
            {"label": "Draft reply", "prompt": "Draft the right reply for what is on this page."},
            {"label": "Schedule follow-up", "prompt": "Create a follow-up task from this mail page."},
        ]
    elif family in {"calendar", "tasks", "dashboard", "notifications", "finance", "command-center"}:
        findings.extend(item for item in [
            page_summary or None,
            key_sections[0]["summary"] if key_sections else None,
        ] if item)
        next_steps = [
            "Handle the highest-value visible priority first.",
            "Create or update internal tasks before staging outward communication.",
            "Use the visible actions on this page as the next execution path.",
        ]
        suggested_prompts = [
            {"label": "What matters here", "prompt": "What matters most on this page?"},
            {"label": "Handle this", "prompt": "Handle what is on this page."},
            {"label": "Create tasks", "prompt": "Create tasks from what is on this page."},
        ]
    else:
        findings.extend(item for item in [
            page_summary or None,
            visible_text[0] if visible_text else None,
            visible_text[1] if len(visible_text) > 1 else None,
        ] if item)
        next_steps = [
            "Summarize the visible sections and decide which record or workflow needs attention first.",
            "Use the primary visible actions before guessing about hidden state.",
        ]
        suggested_prompts = [
            {"label": "Review this page", "prompt": "Review this page."},
            {"label": "What should I do here", "prompt": "What should I do here?"},
        ]

    summary = findings[0] if findings else (
        page_summary or f"I reviewed {page_title} and summarized the visible sections."
    )
    assistant_answer = format_operator_response(
        summary=summary,
        what_matters=findings[1:4],
        next_steps=next_steps[:3],
    )

    return {
        "title": f"{page_title} review",
        "description": assistant_answer,
        "status": "completed",
        "route": route,
        "entity_type": str(context.get("entity_type") or "") or None,
        "entity_id": str(context.get("entity_id") or "") or None,
        "result_payload": {
            "type": "page_review",
            "query": _normalize_text(query),
            "summary": summary,
            "assistant_answer": assistant_answer,
            "page": {
                "title": page_title,
                "route": route,
                "summary": page_summary or summary,
                "focus": focus_label or None,
            },
            "key_sections": key_sections,
            "findings": findings[:5],
            "recommended_next_steps": next_steps[:4],
            "suggested_prompts": suggested_prompts[:3],
            "visible_actions": visible_actions,
            "route_hints": _string_list(page_context.get("route_hints"), limit=6),
        },
    }
