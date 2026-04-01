from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.models.managed_download import ManagedDownload
from app.services.assistant_attachments import extract_pdf_text
from app.services.document_intelligence import (
    analyze_document_text,
    build_document_intelligence_answer,
    serialize_document_intelligence,
)
from app.services.document_kb_comparison import (
    analyze_document_text_against_ca_real_estate_kb,
    build_document_kb_comparison_answer,
    serialize_document_kb_comparison,
)
from app.services.downloads import read_download_bytes, serialize_managed_download


ReviewMode = Literal["auto", "summary", "compare"]
PreviewKind = Literal["pdf", "text", "csv", "image", "unsupported"]

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "a",
    "an",
    "and",
    "any",
    "attach",
    "chat",
    "compare",
    "contents",
    "create",
    "csv",
    "did",
    "document",
    "draft",
    "email",
    "file",
    "find",
    "for",
    "from",
    "in",
    "is",
    "it",
    "json",
    "managed",
    "matters",
    "me",
    "my",
    "of",
    "open",
    "packet",
    "pdf",
    "preview",
    "report",
    "review",
    "show",
    "summarize",
    "summary",
    "that",
    "the",
    "this",
    "to",
    "use",
    "what",
    "whats",
    "with",
    "xml",
}
_FOLLOW_UP_PHRASES = (
    "what else did you find",
    "what else matters",
    "compare that",
    "compare it",
    "summarize that",
    "summarize it",
    "review that",
    "review it",
    "attach that",
    "attach it",
)


@dataclass(frozen=True)
class DownloadCandidate:
    download: ManagedDownload
    score: int
    reasons: tuple[str, ...]


def _normalize(value: str | None) -> str:
    lowered = (value or "").lower()
    lowered = lowered.replace("what's", "whats")
    lowered = re.sub(r"[^a-z0-9]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def _tokens(value: str | None) -> list[str]:
    return [token for token in _TOKEN_PATTERN.findall(_normalize(value)) if token not in _STOPWORDS]


def _is_follow_up_query(query: str) -> bool:
    normalized = _normalize(query)
    return any(phrase in normalized for phrase in _FOLLOW_UP_PHRASES)


def _preview_kind(download: ManagedDownload) -> PreviewKind:
    mime_type = (download.mime_type or "").lower()
    filename = (download.filename or "").lower()
    if mime_type == "application/pdf" or filename.endswith(".pdf") or download.category == "pdf":
        return "pdf"
    if mime_type.startswith("image/") or download.category == "image":
        return "image"
    if mime_type.endswith("/csv") or "csv" in mime_type or filename.endswith(".csv") or download.category == "csv":
        return "csv"
    if (
        mime_type.startswith("text/")
        or filename.endswith((".txt", ".md", ".markdown", ".xml", ".json", ".rtf"))
        or download.category == "document"
    ):
        return "text"
    return "unsupported"


def infer_download_category_hint(query: str, explicit_hint: str | None = None) -> str | None:
    if explicit_hint:
        return explicit_hint
    normalized = _normalize(query)
    if any(term in normalized for term in ("spreadsheet", "excel", "xlsx", "xls")):
        return "spreadsheet"
    if "csv" in normalized:
        return "csv"
    if "pdf" in normalized:
        return "pdf"
    if any(term in normalized for term in ("image", "photo", "jpg", "jpeg", "png", "svg", "gif", "webp")):
        return "image"
    if any(term in normalized for term in ("xml", "json", "txt", "text", "markdown", "md", "document")):
        return "document"
    if "report" in normalized:
        return "report"
    return None


def infer_review_mode(query: str, requested_mode: ReviewMode = "auto") -> ReviewMode:
    if requested_mode != "auto":
        return requested_mode
    normalized = _normalize(query)
    if any(
        phrase in normalized
        for phrase in (
            "compare",
            "california",
            "requirements",
            "missing",
            "coverage",
            "cover what",
            "covers",
            "present",
            "not found",
        )
    ):
        return "compare"
    return "summary"


def _scoped_download_query(db: Session, *, team_id: int | None, user_id: int | None):
    query = db.query(ManagedDownload).filter(ManagedDownload.assistant_accessible.is_(True))
    if team_id is not None:
        query = query.filter(ManagedDownload.team_id == team_id)
    elif user_id is not None:
        query = query.filter(ManagedDownload.user_id == user_id)
    return query


def _candidate_haystack(download: ManagedDownload) -> str:
    tags = " ".join(str(item) for item in (download.tags or []))
    return _normalize(
        " ".join(
            [
                download.filename or "",
                download.original_filename or "",
                download.category or "",
                download.source_label or "",
                tags,
                download.related_entity_type or "",
            ]
        )
    )


def _score_candidate(
    download: ManagedDownload,
    *,
    reference: str,
    tokens: list[str],
    category_hint: str | None,
    context: dict[str, Any],
    active_download_id: str | None,
    follow_up_query: bool,
) -> DownloadCandidate:
    haystack = _candidate_haystack(download)
    filename_norm = _normalize(download.filename)
    reasons: list[str] = []
    score = 0

    if reference and reference in haystack:
        score += 80
        reasons.append("reference phrase matched")
    if reference and reference == filename_norm:
        score += 40
        reasons.append("filename exact match")

    for token in tokens:
        if token in filename_norm:
            score += 18
            reasons.append(f"filename:{token}")
        elif token in haystack:
            score += 10
            reasons.append(f"token:{token}")

    if category_hint and download.category == category_hint:
        score += 10
        reasons.append(f"category:{category_hint}")
    if category_hint == "document" and download.category in {"document", "pdf"}:
        score += 6
        reasons.append("document-family match")

    context_entity_type = str(context.get("entity_type") or "").strip()
    context_entity_id = context.get("entity_id")
    if (
        context_entity_type
        and context_entity_id is not None
        and download.related_entity_type == context_entity_type
        and download.related_entity_id == context_entity_id
    ):
        score += 12
        reasons.append("related entity match")

    if follow_up_query and active_download_id and download.id == active_download_id:
        score += 30
        reasons.append("active download follow-up")

    return DownloadCandidate(download=download, score=score, reasons=tuple(dict.fromkeys(reasons)))


def resolve_download_review_candidates(
    db: Session,
    *,
    query: str,
    context: dict[str, Any],
    team_id: int | None,
    user_id: int | None,
    reference: str | None = None,
    download_id: str | None = None,
    category_hint: str | None = None,
    limit: int = 5,
) -> list[DownloadCandidate]:
    if download_id:
        row = _scoped_download_query(db, team_id=team_id, user_id=user_id).filter(ManagedDownload.id == download_id).first()
        if row is None:
            return []
        return [DownloadCandidate(download=row, score=999, reasons=("explicit id match",))]

    active_download_id = str(context.get("active_download_id") or "").strip() or None
    follow_up_query = _is_follow_up_query(query)
    resolved_reference = _normalize(reference or query)
    resolved_tokens = _tokens(reference or query)
    if not resolved_tokens and active_download_id and follow_up_query:
        row = _scoped_download_query(db, team_id=team_id, user_id=user_id).filter(ManagedDownload.id == active_download_id).first()
        if row is None:
            return []
        return [DownloadCandidate(download=row, score=999, reasons=("active download follow-up",))]

    rows = (
        _scoped_download_query(db, team_id=team_id, user_id=user_id)
        .order_by(ManagedDownload.created_at.desc(), ManagedDownload.id.desc())
        .limit(60)
        .all()
    )
    ranked = [
        _score_candidate(
            row,
            reference=resolved_reference,
            tokens=resolved_tokens,
            category_hint=category_hint,
            context=context,
            active_download_id=active_download_id,
            follow_up_query=follow_up_query,
        )
        for row in rows
    ]
    ranked = [item for item in ranked if item.score > 0]
    ranked.sort(
        key=lambda item: (
            -item.score,
            -(item.download.created_at.timestamp() if item.download.created_at else 0.0),
            item.download.filename.lower(),
        )
    )
    return ranked[:limit]


def _is_clear_winner(candidates: list[DownloadCandidate]) -> bool:
    if len(candidates) <= 1:
        return bool(candidates)
    top = candidates[0].score
    second = candidates[1].score
    return top >= second + 12 or second <= 12


def _decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _csv_preview(text: str) -> dict[str, Any] | None:
    try:
        reader = csv.reader(io.StringIO(text))
        rows = [row for row in reader]
    except csv.Error:
        return None
    if not rows:
        return None
    header = rows[0]
    body = rows[1:5]
    return {"headers": header[:6], "rows": [row[:6] for row in body]}


def _excerpt(text: str, *, limit: int = 420) -> str:
    compact = re.sub(r"\s+", " ", text or "").strip()
    if len(compact) <= limit:
        return compact
    return f"{compact[: limit - 3].rstrip()}..."


def _extract_readable_content(download: ManagedDownload) -> tuple[PreviewKind, str, dict[str, Any]]:
    kind = _preview_kind(download)
    raw = read_download_bytes(download)
    if kind == "pdf":
        text, total_pages = extract_pdf_text(raw)
        return kind, text, {"total_pages": total_pages}
    if kind == "csv":
        text = _decode_text(raw)
        return kind, text, {"csv_preview": _csv_preview(text)}
    if kind == "text":
        text = _decode_text(raw)
        if download.filename.lower().endswith(".json"):
            try:
                parsed = json.loads(text)
                pretty = json.dumps(parsed, indent=2)
                return kind, pretty, {}
            except json.JSONDecodeError:
                return kind, text, {}
        return kind, text, {}
    return kind, "", {}


def review_managed_download(
    db: Session,
    *,
    query: str,
    context: dict[str, Any],
    team_id: int | None,
    user_id: int | None,
    reference: str | None = None,
    download_id: str | None = None,
    mode: ReviewMode = "auto",
    category_hint: str | None = None,
) -> dict[str, Any]:
    effective_category_hint = infer_download_category_hint(query, category_hint)
    candidates = resolve_download_review_candidates(
        db,
        query=query,
        context=context,
        team_id=team_id,
        user_id=user_id,
        reference=reference,
        download_id=download_id,
        category_hint=effective_category_hint,
    )
    if not candidates:
        return {
            "status": "failed",
            "title": "Document not found",
            "description": "The requested document could not be found in your downloads shelf.",
            "route": "/downloads",
            "result_payload": {"type": "download_review_unavailable", "reason": "not_found"},
        }

    if not _is_clear_winner(candidates):
        items = []
        for candidate in candidates[:5]:
            item = serialize_managed_download(candidate.download)
            items.append(
                {
                    **item,
                    "score": candidate.score,
                    "match_reasons": list(candidate.reasons),
                    "use_prompt": f"Review managed download {candidate.download.id}",
                    "open_route": f"/downloads?download={candidate.download.id}&preview=1",
                }
            )
        return {
            "status": "completed",
            "title": "Choose a download to review",
            "description": "I found multiple plausible managed downloads. Pick the one you want me to inspect.",
            "route": "/downloads",
            "result_payload": {
                "type": "download_match_candidates",
                "query": query,
                "reference": reference or query,
                "candidates": items,
            },
        }

    selected = candidates[0].download
    preview_kind, raw_text, metadata = _extract_readable_content(selected)
    if preview_kind in {"image", "unsupported"} or not raw_text.strip():
        item = serialize_managed_download(selected)
        return {
            "status": "completed",
            "title": f"Preview unavailable: {selected.filename}",
            "description": "I found the file, but it does not have readable text that I can summarize in chat yet.",
            "route": f"/downloads?download={selected.id}&preview=1",
            "entity_type": "download",
            "entity_id": selected.id,
            "result_payload": {
                "type": "download_review_unavailable",
                "query": query,
                "download": item,
                "preview_kind": preview_kind,
                "reason": "This file exists in Downloads, but it does not have readable text available for a chat summary yet.",
            },
        }

    resolved_mode = infer_review_mode(query, mode)
    item = serialize_managed_download(selected)
    route = f"/downloads?download={selected.id}&preview=1"

    if resolved_mode == "compare":
        comparison = analyze_document_text_against_ca_real_estate_kb(
            document_id=selected.id,
            filename=selected.filename,
            raw_text=raw_text,
            query=query,
            top_k=8,
            max_concepts=6,
            related_entity_type=context.get("entity_type"),
            related_entity_id=context.get("entity_id"),
        )
        comparison_payload = serialize_document_kb_comparison(comparison)
        highlights = [
            f"{entry['concept']}: {str(entry['status']).replace('_', ' ')}"
            for entry in comparison_payload.get("coverage", [])[:4]
            if isinstance(entry, dict)
        ]
        return {
            "status": "completed",
            "title": f"Download review: {selected.filename}",
            "description": comparison.summary,
            "route": route,
            "entity_type": "download",
            "entity_id": selected.id,
            "result_payload": {
                "type": "download_review",
                "query": query,
                "mode": resolved_mode,
                "preview_kind": preview_kind,
                "download": item,
                "assistant_answer": build_document_kb_comparison_answer(comparison),
                "summary": comparison.summary,
                "highlights": highlights,
                "excerpt": _excerpt(raw_text),
                "csv_preview": metadata.get("csv_preview"),
                "comparison": comparison_payload,
                "suggested_prompts": [
                    "What else did you find?",
                    "Attach that to an email draft",
                ],
            },
        }

    analysis = analyze_document_text(
        document_id=selected.id,
        filename=selected.filename,
        raw_text=raw_text,
        related_entity_type=context.get("entity_type"),
        related_entity_id=context.get("entity_id"),
    )
    analysis_payload = serialize_document_intelligence(analysis)
    highlights = [
        f"{entry['label']}: {entry['value']}"
        for entry in analysis_payload.get("key_highlights", [])[:4]
        if isinstance(entry, dict)
    ]
    action_items = analysis_payload.get("action_items", [])
    for entry in action_items[:2]:
        if isinstance(entry, dict):
            highlights.append(f"{entry.get('title')}: {entry.get('description')}")

    return {
        "status": "completed",
        "title": f"Download review: {selected.filename}",
        "description": analysis.summary,
        "route": route,
        "entity_type": "download",
        "entity_id": selected.id,
        "result_payload": {
            "type": "download_review",
            "query": query,
            "mode": resolved_mode,
            "preview_kind": preview_kind,
            "download": item,
            "assistant_answer": build_document_intelligence_answer(analysis, query=query, tasks_staged=False),
            "summary": analysis.summary,
            "highlights": highlights[:5],
            "excerpt": _excerpt(raw_text),
            "csv_preview": metadata.get("csv_preview"),
            "analysis": analysis_payload,
            "suggested_prompts": [
                analysis.compare_prompt or "Compare that to California requirements",
                "Attach that to an email draft",
            ],
        },
    }
