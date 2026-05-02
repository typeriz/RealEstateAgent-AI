from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.lead import Lead
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.services.deal_timeline import DealTimelineBundle, compute_deal_timeline, serialize_deal_timeline
from app.services.document_intelligence import analyze_document_intelligence
from app.services.document_kb_comparison import analyze_document_against_ca_real_estate_kb
from app.services.policy_lab import get_active_policy_runtime, tc_sort_score


TCHealthStatus = Literal["green", "yellow", "red"]
TCConceptStatus = Literal["found", "likely_found", "unclear", "not_found"]

_STATUS_RANK: dict[TCConceptStatus, int] = {
    "not_found": 0,
    "unclear": 1,
    "likely_found": 2,
    "found": 3,
}
_HEALTH_LABELS: dict[TCHealthStatus, str] = {
    "green": "Green / Healthy",
    "yellow": "Yellow / Needs Attention",
    "red": "Red / At Risk",
}
_CONCEPT_LABELS = {
    "purchase_agreement": "Purchase agreement",
    "addenda": "Addenda",
    "disclosure_package": "Disclosure package",
    "tds": "TDS",
    "spq": "SPQ",
    "nhd": "NHD",
    "inspection_report": "Inspection report",
    "loan_estimate": "Loan estimate",
    "escrow_title_document": "Escrow / title documents",
}
_KEY_HEALTH_CONCEPTS = {"purchase_agreement", "disclosure_package", "tds", "spq", "nhd"}
_EXPLICIT_TEXT_CONCEPT_ALIASES: dict[str, tuple[str, ...]] = {
    "disclosure_package": ("disclosure package", "seller disclosure package"),
    "tds": ("transfer disclosure statement", "tds"),
    "spq": ("seller property questionnaire", "spq"),
    "nhd": ("natural hazard disclosure", "nhd"),
}


@dataclass(frozen=True)
class TCDocumentConceptStatus:
    concept: str
    label: str
    status: TCConceptStatus
    source_document_ids: tuple[str, ...] = ()
    source_document_names: tuple[str, ...] = ()
    evidence_snippets: tuple[str, ...] = ()
    should_verify: bool = False
    recommendation: str | None = None


@dataclass(frozen=True)
class TCDocumentCoverage:
    summary: str
    counts: dict[str, int]
    concepts: tuple[TCDocumentConceptStatus, ...]
    follow_up_recommendations: tuple[str, ...]


@dataclass(frozen=True)
class TCObligation:
    id: str
    title: str
    due_date: str | None
    status: str
    source: str
    description: str
    has_task_coverage: bool
    days_until_due: int | None
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


@dataclass(frozen=True)
class TCMissingItem:
    id: str
    category: str
    title: str
    description: str
    reason: str
    severity: str
    status: str
    preferred_action_kind: str
    suggested_prompt: str
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


@dataclass(frozen=True)
class TCRisk:
    id: str
    severity: str
    title: str
    description: str
    reason: str
    suggested_action: str
    signal: str
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


@dataclass(frozen=True)
class TCRecommendation:
    id: str
    title: str
    description: str
    priority: str
    action_kind: str
    suggested_prompt: str
    source: str
    auto_action_eligible: bool = False
    external_requires_approval: bool = False
    related_entity_type: str | None = None
    related_entity_id: str | int | None = None


@dataclass(frozen=True)
class TCCommunicationDraftNeed:
    id: str
    audience: str
    channel: str
    subject: str
    body: str
    reason: str
    requires_approval: bool = True


@dataclass(frozen=True)
class TCQuickAction:
    id: str
    label: str
    kind: str
    route: str | None = None
    prompt: str | None = None
    task_id: int | None = None
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class DealHealthSnapshot:
    status: TCHealthStatus
    label: str
    summary: str
    reasons: tuple[str, ...]
    top_risks: tuple[str, ...]
    next_deadline: str | None
    missing_item_count: int
    stale_activity: bool


@dataclass(frozen=True)
class TransactionCoordinatorSnapshot:
    lead_id: int
    active: bool
    activation_reasons: tuple[str, ...]
    health: DealHealthSnapshot
    document_coverage: TCDocumentCoverage
    obligations: tuple[TCObligation, ...]
    risks: tuple[TCRisk, ...]
    missing_items: tuple[TCMissingItem, ...]
    next_actions: tuple[TCRecommendation, ...]
    communication_draft_needs: tuple[TCCommunicationDraftNeed, ...]
    quick_actions: tuple[TCQuickAction, ...]
    timeline: tuple[dict[str, object], ...]
    documents: tuple[dict[str, object], ...]
    generated_at: str


@dataclass(frozen=True)
class TCDashboardRow:
    lead_id: int
    lead_name: str
    stage: str
    health_status: str
    health_label: str
    top_risk: str | None
    missing_item_count: int
    next_deadline: str | None
    deadline_status: str | None
    coverage_status: str
    stale_activity: bool
    quick_actions: tuple[TCQuickAction, ...]


@dataclass(frozen=True)
class TCDashboardSummary:
    active_deals: int
    at_risk_deals: int
    missing_doc_alerts: int
    overdue_coordination_tasks: int
    deadlines_due_this_week: int


@dataclass(frozen=True)
class TCMissingCoverageGroup:
    concept: str
    label: str
    count: int
    lead_ids: tuple[int, ...]
    lead_names: tuple[str, ...]


@dataclass(frozen=True)
class TCRecentUpdate:
    id: str
    lead_id: int
    lead_name: str
    title: str
    description: str
    update_type: str
    timestamp: str | None


@dataclass(frozen=True)
class TCDashboardFilter:
    id: str
    label: str
    count: int


@dataclass(frozen=True)
class TransactionsDashboardSnapshot:
    summary: TCDashboardSummary
    rows: tuple[TCDashboardRow, ...]
    missing_coverage_groups: tuple[TCMissingCoverageGroup, ...]
    upcoming_obligations: tuple[dict[str, object], ...]
    recent_updates: tuple[TCRecentUpdate, ...]
    filters: tuple[TCDashboardFilter, ...]
    generated_at: str


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_datetime(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    normalized = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y"):
            try:
                parsed = datetime.strptime(value, pattern)
                return parsed.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
    return None


def _days_until(value: str | None, now: datetime) -> int | None:
    parsed = _ensure_datetime(value)
    if parsed is None:
        return None
    return int((parsed - now).total_seconds() // 86400)


def _normalize_text(value: str | None) -> str:
    return " ".join((value or "").lower().replace("_", " ").replace("-", " ").split())


def _format_status(value: str) -> str:
    return value.replace("_", " ")


def _tc_stage_active(stage: str | None) -> bool:
    return _normalize_text(stage) in {"offer", "pending"}


def _coverage_query(document_type: str) -> str | None:
    if document_type == "disclosure_package":
        return (
            "Review this disclosure package for Transfer Disclosure Statement, "
            "Seller Property Questionnaire, Natural Hazard Disclosure, and other California disclosure coverage."
        )
    if document_type == "purchase_agreement":
        return "Review this purchase agreement for deadlines, contingencies, closing terms, and coverage gaps."
    if document_type == "addendum":
        return "Review this addendum for revised closing dates, revised contingency dates, and follow-up needs."
    if document_type == "loan_estimate":
        return "Review this loan estimate for rate, APR, cash to close, and loan follow-up needs."
    if document_type == "escrow_title_document":
        return "Review this escrow or title document for escrow steps, title issues, and closing follow-up needs."
    return None


def _kb_concept_key(raw_concept: str) -> str | None:
    normalized = _normalize_text(raw_concept)
    if "transfer disclosure" in normalized:
        return "tds"
    if "seller property questionnaire" in normalized:
        return "spq"
    if "natural hazard" in normalized:
        return "nhd"
    if "loan estimate" in normalized:
        return "loan_estimate"
    if "escrow" in normalized or "title" in normalized:
        return "escrow_title_document"
    if "purchase agreement" in normalized:
        return "purchase_agreement"
    return None


def _alias_occurrence_negated(normalized_text: str, alias: str) -> bool:
    for match in re.finditer(re.escape(alias), normalized_text):
        lookback = normalized_text[max(0, match.start() - 40):match.start()]
        lookahead = normalized_text[match.end():min(len(normalized_text), match.end() + 18)]
        if any(
            phrase in lookback or phrase in lookahead
            for phrase in (
                " no ",
                " not ",
                " without ",
                " missing ",
                " absent ",
                " unclear ",
                " no clear ",
                " not clearly ",
                " omitted ",
                " not included ",
                " not provided ",
            )
        ):
            return True
    return False


def _evidence_for_alias(raw_text: str, alias: str) -> str:
    raw_lower = raw_text.lower()
    index = raw_lower.find(alias)
    if index < 0:
        return ""
    start = max(0, index - 90)
    end = min(len(raw_text), index + len(alias) + 150)
    return " ".join(raw_text[start:end].split())


def _update_concept_status(
    bucket: dict[str, dict[str, Any]],
    *,
    concept: str,
    status: TCConceptStatus,
    document_id: str | None,
    document_name: str | None,
    evidence: str | None = None,
    recommendation: str | None = None,
) -> None:
    current = bucket.setdefault(
        concept,
        {
            "label": _CONCEPT_LABELS[concept],
            "status": "not_found",
            "source_document_ids": [],
            "source_document_names": [],
            "evidence_snippets": [],
            "should_verify": False,
            "recommendation": None,
        },
    )
    existing_status = current["status"]
    if _STATUS_RANK[status] >= _STATUS_RANK[existing_status]:
        current["status"] = status
    if document_id and document_id not in current["source_document_ids"]:
        current["source_document_ids"].append(document_id)
    if document_name and document_name not in current["source_document_names"]:
        current["source_document_names"].append(document_name)
    if evidence:
        snippet = evidence.strip()
        if snippet and snippet not in current["evidence_snippets"]:
            current["evidence_snippets"].append(snippet[:240])
    if recommendation and not current["recommendation"]:
        current["recommendation"] = recommendation
    if status in {"unclear", "not_found", "likely_found"}:
        current["should_verify"] = True


def _apply_explicit_text_coverage(concepts: dict[str, dict[str, Any]], document: Document) -> None:
    raw_text = document.extracted_text or ""
    normalized = _normalize_text(raw_text)
    if not normalized:
        return

    for concept, aliases in _EXPLICIT_TEXT_CONCEPT_ALIASES.items():
        for alias in aliases:
            normalized_alias = _normalize_text(alias)
            if normalized_alias not in normalized:
                continue
            negated = _alias_occurrence_negated(normalized, normalized_alias)
            _update_concept_status(
                concepts,
                concept=concept,
                status="not_found" if negated else "found",
                document_id=document.id,
                document_name=document.filename,
                evidence=_evidence_for_alias(raw_text, alias),
                recommendation=(
                    f"{_CONCEPT_LABELS[concept]} is referenced in a negated or unclear way. Verify the actual packet before treating it as present."
                    if negated
                    else None
                ),
            )
            break


def _load_related_tasks(db: Session, *, lead_id: int, pipeline_ids: list[int]) -> list[Task]:
    filters = [(Task.related_entity_type == "lead") & (Task.related_entity_id == lead_id)]
    if pipeline_ids:
        filters.append((Task.related_entity_type == "pipeline") & (Task.related_entity_id.in_(pipeline_ids)))
    return db.query(Task).filter(or_(*filters)).order_by(Task.due_date.asc()).all()


def _build_document_coverage(
    *,
    stage: str,
    document_records: list[Document],
    analyses: list[tuple[Document, Any, Any | None]],
) -> TCDocumentCoverage:
    concepts: dict[str, dict[str, Any]] = {
        key: {
            "label": label,
            "status": "not_found",
            "source_document_ids": [],
            "source_document_names": [],
            "evidence_snippets": [],
            "should_verify": False,
            "recommendation": None,
        }
        for key, label in _CONCEPT_LABELS.items()
    }

    for document, intelligence, kb_result in analyses:
        doc_type = str(intelligence.document_type)
        _apply_explicit_text_coverage(concepts, document)
        if doc_type == "purchase_agreement":
            _update_concept_status(
                concepts,
                concept="purchase_agreement",
                status="found",
                document_id=document.id,
                document_name=document.filename,
                evidence=intelligence.summary,
                recommendation="Track the contract deadlines and next review step.",
            )
        elif doc_type == "addendum":
            _update_concept_status(
                concepts,
                concept="addenda",
                status="found",
                document_id=document.id,
                document_name=document.filename,
                evidence=intelligence.summary,
                recommendation="Review the revised terms and refresh reminders tied to changed dates.",
            )
        elif doc_type == "disclosure_package":
            _update_concept_status(
                concepts,
                concept="disclosure_package",
                status="found",
                document_id=document.id,
                document_name=document.filename,
                evidence=intelligence.summary,
                recommendation="Review the packet and verify the named disclosure forms are present.",
            )
        elif doc_type == "inspection_report":
            _update_concept_status(
                concepts,
                concept="inspection_report",
                status="found",
                document_id=document.id,
                document_name=document.filename,
                evidence=intelligence.summary,
                recommendation="Review findings and create any repair or negotiation follow-up tasks.",
            )
        elif doc_type == "loan_estimate":
            _update_concept_status(
                concepts,
                concept="loan_estimate",
                status="found",
                document_id=document.id,
                document_name=document.filename,
                evidence=intelligence.summary,
                recommendation="Review rate, APR, cash to close, and borrower follow-up needs.",
            )
        elif doc_type == "escrow_title_document":
            _update_concept_status(
                concepts,
                concept="escrow_title_document",
                status="found",
                document_id=document.id,
                document_name=document.filename,
                evidence=intelligence.summary,
                recommendation="Review escrow and title instructions, then confirm the next milestone owner.",
            )

        if kb_result is not None:
            for item in kb_result.coverage:
                concept_key = _kb_concept_key(item.concept)
                if concept_key is None or concept_key not in concepts:
                    continue
                recommendation = (
                    f"Verify whether {item.concept} appears elsewhere in the packet or attachments."
                    if item.status in {"unclear", "not_found"}
                    else "Confirm the named reference matches the latest packet."
                    if item.status == "likely_found"
                    else None
                )
                _update_concept_status(
                    concepts,
                    concept=concept_key,
                    status=item.status,
                    document_id=document.id,
                    document_name=document.filename,
                    evidence=item.evidence_snippet or item.reason,
                    recommendation=recommendation,
                )

    if _tc_stage_active(stage):
        if concepts["purchase_agreement"]["status"] == "not_found":
            concepts["purchase_agreement"]["recommendation"] = "The purchase agreement was not found in extracted text. You should verify the contract packet is linked."
            concepts["purchase_agreement"]["should_verify"] = True
        if concepts["disclosure_package"]["status"] == "not_found":
            concepts["disclosure_package"]["recommendation"] = "The disclosure package was not found in extracted text. You should verify whether the packet was uploaded or scanned clearly."
            concepts["disclosure_package"]["should_verify"] = True

    if concepts["disclosure_package"]["status"] == "not_found":
        for concept in ("tds", "spq", "nhd"):
            concepts[concept]["recommendation"] = "These disclosure concepts were not found in extracted text. You should verify whether the packet or appendices include them."
            concepts[concept]["should_verify"] = True

    ordered_concepts = tuple(
        TCDocumentConceptStatus(
            concept=concept,
            label=data["label"],
            status=data["status"],
            source_document_ids=tuple(data["source_document_ids"]),
            source_document_names=tuple(data["source_document_names"]),
            evidence_snippets=tuple(data["evidence_snippets"][:3]),
            should_verify=bool(data["should_verify"]),
            recommendation=data["recommendation"],
        )
        for concept, data in concepts.items()
    )
    counts = {
        "found": len([item for item in ordered_concepts if item.status == "found"]),
        "likely_found": len([item for item in ordered_concepts if item.status == "likely_found"]),
        "unclear": len([item for item in ordered_concepts if item.status == "unclear"]),
        "not_found": len([item for item in ordered_concepts if item.status == "not_found"]),
    }
    follow_up: list[str] = []
    for item in ordered_concepts:
        if item.recommendation and item.recommendation not in follow_up and item.status in {"unclear", "not_found", "likely_found"}:
            follow_up.append(item.recommendation)
    summary = (
        "No transaction documents were found for this lead yet."
        if not document_records
        else f"Found {counts['found']} document concepts clearly, {counts['likely_found']} likely found, {counts['unclear']} unclear, and {counts['not_found']} not found in extracted text."
    )
    return TCDocumentCoverage(summary=summary, counts=counts, concepts=ordered_concepts, follow_up_recommendations=tuple(follow_up[:6]))


def _matching_missing_action(bundle: DealTimelineBundle, obligation_title: str) -> bool:
    normalized = _normalize_text(obligation_title)
    for item in bundle.missing_actions:
        if normalized in _normalize_text(item.title) or _normalize_text(item.title).replace("track ", "") in normalized:
            return True
    return False


def _build_obligations(bundle: DealTimelineBundle) -> tuple[TCObligation, ...]:
    now = _utcnow()
    items: list[TCObligation] = []
    for item in bundle.timeline:
        if item.type != "deadline":
            continue
        days_until = _days_until(item.date, now)
        has_task_coverage = not _matching_missing_action(bundle, item.title)
        if item.status == "overdue":
            status = "overdue"
        elif days_until is not None and days_until <= 2:
            status = "due_soon"
        else:
            status = "tracked"
        items.append(
            TCObligation(
                id=item.id,
                title=item.title,
                due_date=item.date,
                status=status,
                source=item.source,
                description=item.description,
                has_task_coverage=has_task_coverage,
                days_until_due=days_until,
                related_entity_type=item.related_entity_type,
                related_entity_id=item.related_entity_id,
            )
        )
    items.sort(key=lambda obligation: (_ensure_datetime(obligation.due_date) or datetime.max.replace(tzinfo=timezone.utc), obligation.title.lower()))
    return tuple(items)


def _dedupe_missing_items(items: list[TCMissingItem]) -> tuple[TCMissingItem, ...]:
    seen: set[str] = set()
    ordered: list[TCMissingItem] = []
    for item in items:
        if item.title in seen:
            continue
        seen.add(item.title)
        ordered.append(item)
    return tuple(ordered)


def _build_missing_items(
    *,
    lead_name: str,
    coverage: TCDocumentCoverage,
    bundle: DealTimelineBundle,
    overdue_tasks: list[Task],
) -> tuple[TCMissingItem, ...]:
    items: list[TCMissingItem] = [
        TCMissingItem(
            id=item.id,
            category="follow_up",
            title=item.title,
            description=item.description,
            reason=item.reason,
            severity=item.severity,
            status="appears_missing",
            preferred_action_kind=item.preferred_action_kind,
            suggested_prompt=item.suggested_prompt,
            related_entity_type=item.related_entity_type,
            related_entity_id=item.related_entity_id,
        )
        for item in bundle.missing_actions
    ]
    for concept in coverage.concepts:
        if concept.status not in {"unclear", "not_found"}:
            continue
        items.append(
            TCMissingItem(
                id=f"coverage-{concept.concept}",
                category="document_coverage",
                title=f"Verify {concept.label}",
                description=f"{concept.label} is {_format_status(concept.status)} in extracted text.",
                reason=concept.recommendation or f"{concept.label} is not clearly confirmed yet.",
                severity="high" if concept.concept in _KEY_HEALTH_CONCEPTS and concept.status == "not_found" else "medium",
                status="should_verify" if concept.status == "unclear" else "appears_missing",
                preferred_action_kind="task",
                suggested_prompt=f"Create a task to verify {concept.label} for {lead_name}.",
                related_entity_type="lead",
            )
        )
    for task in overdue_tasks:
        items.append(
            TCMissingItem(
                id=f"overdue-task-{task.id}",
                category="coordination_task",
                title=f"Resolve overdue task: {task.title}",
                description="An overdue coordination task is still open.",
                reason="The transaction has an overdue internal task that still needs a clear owner or next step.",
                severity="high" if task.priority == "high" else "medium",
                status="appears_missing",
                preferred_action_kind="task",
                suggested_prompt=f"Review and update the overdue task '{task.title}' for {lead_name}.",
                related_entity_type=task.related_entity_type,
                related_entity_id=task.related_entity_id,
            )
        )
    return _dedupe_missing_items(items)


def _build_risks(
    *,
    coverage: TCDocumentCoverage,
    bundle: DealTimelineBundle,
    analyses: list[tuple[Document, Any, Any | None]],
) -> tuple[TCRisk, ...]:
    risks = [
        TCRisk(
            id=item.id,
            severity=item.severity,
            title=item.title,
            description=item.description,
            reason=item.reason,
            suggested_action=item.suggested_action,
            signal=f"timeline_{_normalize_text(item.title).replace(' ', '_')}",
            related_entity_type=item.related_entity_type,
            related_entity_id=item.related_entity_id,
        )
        for item in bundle.risks
    ]
    for concept in coverage.concepts:
        if concept.status not in {"unclear", "not_found"} or concept.concept not in _KEY_HEALTH_CONCEPTS:
            continue
        risks.append(
            TCRisk(
                id=f"risk-coverage-{concept.concept}",
                severity="high" if concept.status == "not_found" and concept.concept == "purchase_agreement" else "medium",
                title=f"{concept.label} is {_format_status(concept.status)}",
                description=f"{concept.label} is {_format_status(concept.status)} in extracted text and should be verified.",
                reason=concept.recommendation or f"{concept.label} does not appear clearly in the current packet.",
                suggested_action=f"Verify whether {concept.label} appears in the packet, appendices, or a separate upload.",
                signal=f"tc_{concept.concept}",
                related_entity_type="lead",
            )
        )
    for document, intelligence, _ in analyses:
        if getattr(intelligence, "ocr_required", False):
            risks.append(
                TCRisk(
                    id=f"risk-ocr-{document.id}",
                    severity="low",
                    title=f"Low-confidence extraction for {document.filename}",
                    description="The extracted text is limited, so timeline and coverage signals may be incomplete.",
                    reason="This document likely needs OCR or a clearer upload before the TC layer can rely on it.",
                    suggested_action="Upload a clearer file or run OCR if this document matters to the transaction.",
                    signal="tc_low_text_document",
                    related_entity_type="document",
                    related_entity_id=document.id,
                )
            )
    deduped: list[TCRisk] = []
    seen: set[str] = set()
    for risk in risks:
        if risk.title in seen:
            continue
        seen.add(risk.title)
        deduped.append(risk)
    return tuple(deduped)


def _build_next_actions(
    *,
    lead_name: str,
    bundle: DealTimelineBundle,
    coverage: TCDocumentCoverage,
    obligations: tuple[TCObligation, ...],
) -> tuple[TCRecommendation, ...]:
    actions = [
        TCRecommendation(
            id=item.id,
            title=item.title,
            description=item.rationale,
            priority=item.priority,
            action_kind=item.kind,
            suggested_prompt=item.suggested_prompt,
            source=item.source,
            auto_action_eligible=item.kind in {"task", "note", "calendar"},
            external_requires_approval=item.kind == "message",
            related_entity_type=item.related_entity_type,
            related_entity_id=item.related_entity_id,
        )
        for item in bundle.next_best_actions
    ]
    for concept in coverage.concepts:
        if concept.status not in {"unclear", "not_found"}:
            continue
        actions.append(
            TCRecommendation(
                id=f"next-coverage-{concept.concept}",
                title=f"Verify {concept.label}",
                description=concept.recommendation or f"{concept.label} is not clearly confirmed yet.",
                priority="high" if concept.concept in _KEY_HEALTH_CONCEPTS and concept.status == "not_found" else "medium",
                action_kind="task",
                suggested_prompt=f"Create a transaction coordinator task to verify {concept.label} for {lead_name}.",
                source="transaction_coordinator",
                auto_action_eligible=True,
                related_entity_type="lead",
            )
        )
    for obligation in obligations:
        if obligation.status == "due_soon" and not obligation.has_task_coverage:
            actions.append(
                TCRecommendation(
                    id=f"next-obligation-{obligation.id}",
                    title=f"Track {obligation.title}",
                    description="This deadline is approaching and does not appear to have open task coverage.",
                    priority="high",
                    action_kind="task",
                    suggested_prompt=f"Create a task to track {obligation.title} for {lead_name} due {obligation.due_date or 'soon'}.",
                    source="transaction_coordinator",
                    auto_action_eligible=True,
                    related_entity_type=obligation.related_entity_type,
                    related_entity_id=obligation.related_entity_id,
                )
            )
    seen: set[str] = set()
    deduped: list[TCRecommendation] = []
    for action in actions:
        if action.title in seen:
            continue
        seen.add(action.title)
        deduped.append(action)
    return tuple(deduped[:8])


def _build_communication_drafts(
    *,
    lead: Lead,
    coverage: TCDocumentCoverage,
    obligations: tuple[TCObligation, ...],
) -> tuple[TCCommunicationDraftNeed, ...]:
    needs: list[TCCommunicationDraftNeed] = []
    recipient_label = lead.lead_name
    if lead.email:
        for concept in coverage.concepts:
            if concept.status not in {"unclear", "not_found"}:
                continue
            needs.append(
                TCCommunicationDraftNeed(
                    id=f"draft-{concept.concept}",
                    audience="buyer",
                    channel="email",
                    subject=f"Transaction follow-up for {recipient_label}",
                    body=(
                        f"Hi {recipient_label},\n\n"
                        f"I reviewed the transaction file and {concept.label.lower()} is {_format_status(concept.status)} in the extracted packet. "
                        "Please send the latest copy or let me know where it appears so we can keep the timeline current.\n\n"
                        "Thank you."
                    ),
                    reason=f"{concept.label} is {_format_status(concept.status)} and may need clarification.",
                    requires_approval=True,
                )
            )
            break
        for obligation in obligations:
            if obligation.status == "due_soon" and not obligation.has_task_coverage:
                needs.append(
                    TCCommunicationDraftNeed(
                        id=f"draft-obligation-{obligation.id}",
                        audience="buyer",
                        channel="email",
                        subject=f"Upcoming deadline for {recipient_label}",
                        body=(
                            f"Hi {recipient_label},\n\n"
                            f"This is a quick operational reminder that {obligation.title.lower()} is coming up"
                            f"{f' on {obligation.due_date}' if obligation.due_date else ' soon'}. "
                            "Let me know if you need anything gathered or confirmed before that date.\n\n"
                            "Thank you."
                        ),
                        reason="An upcoming deadline appears close and does not have clear task coverage yet.",
                        requires_approval=True,
                    )
                )
                break
    return tuple(needs[:3])


def _build_quick_actions(
    *,
    lead: Lead,
    bundle: DealTimelineBundle,
    coverage: TCDocumentCoverage,
    tasks: list[Task],
) -> tuple[TCQuickAction, ...]:
    actions = [
        TCQuickAction(id="open-deal", label="Open Deal", kind="route", route=f"/leads/{lead.id}"),
        TCQuickAction(id="create-task", label="Create Task", kind="assistant_prompt", prompt=f"Create a transaction coordination task for {lead.lead_name}."),
        TCQuickAction(id="add-note", label="Add Note", kind="assistant_prompt", prompt=f"Add an internal note summarizing the latest transaction status for {lead.lead_name}."),
        TCQuickAction(id="draft-follow-up", label="Draft Follow-Up", kind="assistant_prompt", prompt=f"Draft a transaction follow-up for {lead.lead_name} based on the current deal status."),
        TCQuickAction(id="schedule-reminder", label="Schedule Reminder", kind="assistant_prompt", prompt=f"Schedule a reminder for the next transaction deadline for {lead.lead_name}."),
        TCQuickAction(id="view-full-timeline", label="View Full Timeline", kind="route", route=f"/leads/{lead.id}"),
    ]
    latest_document = bundle.documents[0] if bundle.documents else None
    if latest_document is not None:
        actions.append(TCQuickAction(id="compare-document", label="Compare Document", kind="assistant_prompt", prompt=f"Compare {latest_document.filename} to the California real estate knowledge base and explain what is unclear.", metadata={"document_id": latest_document.document_id}))
        actions.append(TCQuickAction(id="open-relevant-doc", label="Open Relevant Doc", kind="assistant_prompt", prompt=f"Open the most relevant transaction document for {lead.lead_name}.", metadata={"document_id": latest_document.document_id}))
    review_task = next((task for task in tasks if task.status != "completed" and task.review_state != "reviewed" and task.origin_type == "document"), None)
    if review_task is not None:
        actions.append(TCQuickAction(id="mark-reviewed", label="Mark Reviewed", kind="task_review", route="/tasks", task_id=review_task.id, metadata={"review_state": "reviewed"}))
    if any(item.status in {"unclear", "not_found"} for item in coverage.concepts):
        actions.append(TCQuickAction(id="review-missing-items", label="Review Missing Items", kind="assistant_prompt", prompt=f"Review the missing transaction items for {lead.lead_name} and create the safe internal follow-ups."))
    return tuple(actions[:8])


def _build_health(
    *,
    stage: str,
    coverage: TCDocumentCoverage,
    obligations: tuple[TCObligation, ...],
    risks: tuple[TCRisk, ...],
    missing_items: tuple[TCMissingItem, ...],
    tasks: list[Task],
) -> DealHealthSnapshot:
    now = _utcnow()
    overdue_high_signal_task = any(task.status != "completed" and task.priority == "high" and task.due_date is not None and (_ensure_datetime(task.due_date.isoformat()) or now) < now for task in tasks)
    missing_purchase_agreement = stage == "pending" and any(concept.concept == "purchase_agreement" and concept.status == "not_found" for concept in coverage.concepts)
    overdue_deadline = any(item.status == "overdue" for item in obligations)
    uncovered_due_soon = any(item.status == "due_soon" and not item.has_task_coverage for item in obligations)
    key_coverage_gaps = [concept.label for concept in coverage.concepts if concept.concept in _KEY_HEALTH_CONCEPTS and concept.status in {"unclear", "not_found"}]
    deadline_without_task = any(item.days_until_due is not None and item.days_until_due <= 7 and not item.has_task_coverage for item in obligations)
    recent_follow_up_gap = any(item.title in {"Review inspection findings", "Review disclosure package", "Review addendum changes"} for item in missing_items)
    stale_activity = any("stale" in item.title.lower() for item in risks)

    reasons: list[str] = []
    status: TCHealthStatus = "green"
    if overdue_deadline:
        status = "red"
        reasons.append("A tracked deadline is already overdue.")
    if overdue_high_signal_task:
        status = "red"
        reasons.append("A high-priority coordination task is overdue.")
    if missing_purchase_agreement:
        status = "red"
        reasons.append("The lead is in pending and the purchase agreement was not found in extracted text.")
    if uncovered_due_soon:
        status = "red"
        reasons.append("A deadline is within two days and does not appear to have task coverage.")
    if status != "red":
        if key_coverage_gaps:
            status = "yellow"
            reasons.append(f"Key coverage still needs review: {', '.join(key_coverage_gaps[:3])}.")
        if deadline_without_task:
            status = "yellow"
            reasons.append("A tracked deadline is within seven days without a matching task.")
        if recent_follow_up_gap:
            status = "yellow"
            reasons.append("A recent transaction document appears to need follow-up or review.")
        if stale_activity:
            status = "yellow"
            reasons.append("The active deal looks stale across tasks, notes, calendar, or document activity.")
    if not reasons:
        reasons.append("The current transaction signals look covered and the tracked deadlines have follow-up.")
    next_deadline = next((item.due_date for item in obligations if item.due_date), None)
    summary = (
        "The transaction is at risk because one or more deadlines or key coverage items need immediate attention."
        if status == "red"
        else "The transaction needs attention because some coverage or follow-up work is still unclear."
        if status == "yellow"
        else "The transaction looks healthy based on the currently linked documents, tasks, and timeline signals."
    )
    return DealHealthSnapshot(status=status, label=_HEALTH_LABELS[status], summary=summary, reasons=tuple(reasons[:4]), top_risks=tuple(risk.title for risk in risks[:3]), next_deadline=next_deadline, missing_item_count=len(missing_items), stale_activity=stale_activity)


def _activation_reasons(*, stage: str, bundle: DealTimelineBundle, document_records: list[Document]) -> tuple[str, ...]:
    reasons: list[str] = []
    if _tc_stage_active(stage):
        reasons.append(f"stage_{stage}")
    if any(item.type == "deadline" for item in bundle.timeline):
        reasons.append("document_deadlines_found")
    if any(document.filename for document in document_records):
        reasons.append("transaction_documents_found")
    return tuple(dict.fromkeys(reasons))


def _missing_item_signals(item: TCMissingItem) -> list[str]:
    signals: list[str] = []
    if item.category == "document_coverage":
        normalized_title = _normalize_text(item.title)
        if "purchase agreement" in normalized_title:
            signals.append("missing_purchase_agreement")
        if "verify" in normalized_title:
            signals.append("document_coverage_unclear" if item.status == "should_verify" else "document_coverage_not_found")
    if item.category == "coordination_task":
        signals.append("stale_activity")
    if item.category == "follow_up":
        normalized_title = _normalize_text(item.title)
        if "purchase agreement" in normalized_title:
            signals.append("missing_purchase_agreement")
        if "disclosure" in normalized_title or "tds" in normalized_title or "spq" in normalized_title or "nhd" in normalized_title:
            signals.append("document_coverage_unclear")
    return list(dict.fromkeys(signals))


def _next_action_signals(action: TCRecommendation) -> list[str]:
    signals: list[str] = []
    normalized_title = _normalize_text(action.title)
    normalized_description = _normalize_text(action.description)
    if "purchase agreement" in normalized_title or "purchase agreement" in normalized_description:
        signals.append("missing_purchase_agreement")
    if any(term in normalized_title for term in ["disclosure", "tds", "spq", "nhd"]) or any(
        term in normalized_description for term in ["disclosure", "tds", "spq", "nhd", "not clearly confirmed"]
    ):
        signals.append("document_coverage_unclear")
    if "deadline" in normalized_title or "deadline" in normalized_description:
        signals.append("obligation_due_soon")
    return list(dict.fromkeys(signals))


def _quick_action_signals(action: TCQuickAction) -> list[str]:
    normalized_id = _normalize_text(action.id)
    normalized_label = _normalize_text(action.label)
    if "review missing items" in normalized_label:
        return ["document_coverage_unclear"]
    if "create task" in normalized_label or "task" in normalized_id or action.kind == "task_review":
        return ["stale_activity"]
    if "draft" in normalized_id or "follow up" in normalized_label:
        return ["document_coverage_unclear"]
    return []


def _sort_missing_items(
    items: tuple[TCMissingItem, ...],
    *,
    runtime,
) -> tuple[TCMissingItem, ...]:
    indexed = list(enumerate(items))
    ordered = sorted(
        indexed,
        key=lambda item: (
            -tc_sort_score(
                priority_label=item[1].severity,
                action_kind=item[1].preferred_action_kind,
                related_signals=_missing_item_signals(item[1]),
                requires_approval=item[1].preferred_action_kind == "message",
                runtime=runtime,
            ),
            item[0],
        ),
    )
    return tuple(value for _, value in ordered)


def _sort_next_actions(
    actions: tuple[TCRecommendation, ...],
    *,
    runtime,
) -> tuple[TCRecommendation, ...]:
    indexed = list(enumerate(actions))
    ordered = sorted(
        indexed,
        key=lambda item: (
            -tc_sort_score(
                priority_label=item[1].priority,
                action_kind=item[1].action_kind,
                related_signals=_next_action_signals(item[1]),
                requires_approval=item[1].external_requires_approval,
                runtime=runtime,
            ),
            item[0],
        ),
    )
    return tuple(value for _, value in ordered)


def _quick_action_priority_label(action: TCQuickAction) -> str:
    normalized_id = _normalize_text(action.id)
    normalized_label = _normalize_text(action.label)
    if action.kind == "task_review" or "create task" in normalized_label or "review" in normalized_label:
        return "high"
    if "draft" in normalized_id or "follow up" in normalized_label or "schedule" in normalized_label:
        return "medium"
    return "low"


def _quick_action_action_kind(action: TCQuickAction) -> str:
    normalized_id = _normalize_text(action.id)
    normalized_label = _normalize_text(action.label)
    if action.kind == "task_review" or "create task" in normalized_label or "review" in normalized_label:
        return "task"
    if "draft" in normalized_id or "follow up" in normalized_label:
        return "message"
    if "schedule" in normalized_label:
        return "calendar"
    return "route"


def _sort_quick_actions(
    actions: tuple[TCQuickAction, ...],
    *,
    runtime,
) -> tuple[TCQuickAction, ...]:
    indexed = list(enumerate(actions))
    ordered = sorted(
        indexed,
        key=lambda item: (
            -tc_sort_score(
                priority_label=_quick_action_priority_label(item[1]),
                action_kind=_quick_action_action_kind(item[1]),
                related_signals=_quick_action_signals(item[1]),
                requires_approval="draft" in _normalize_text(item[1].id),
                runtime=runtime,
            ),
            item[0],
        ),
    )
    return tuple(value for _, value in ordered)


def _dashboard_row_signals(row: TCDashboardRow) -> list[str]:
    signals: list[str] = []
    if row.deadline_status == "overdue":
        signals.append("obligation_overdue")
    elif row.deadline_status == "due_soon":
        signals.append("obligation_due_soon")
    if row.coverage_status == "not_found":
        signals.append("document_coverage_not_found")
    elif row.coverage_status == "unclear":
        signals.append("document_coverage_unclear")
    if row.stale_activity:
        signals.append("stale_activity")
    return signals


def _dashboard_row_priority(row: TCDashboardRow) -> str:
    if row.health_status == "red":
        return "critical"
    if row.deadline_status in {"overdue", "due_soon"} or row.coverage_status in {"unclear", "not_found"}:
        return "high"
    if row.stale_activity:
        return "medium"
    return "low"


def compute_transaction_coordinator_snapshot(db: Session, *, lead_id: int, team_id: int | None = None) -> TransactionCoordinatorSnapshot:
    lead_query = db.query(Lead).filter(Lead.id == lead_id)
    if team_id is not None:
        lead_query = lead_query.filter(Lead.team_id == team_id)
    lead = lead_query.first()
    if lead is None:
        raise ValueError("Lead not found.")
    runtime_policy = get_active_policy_runtime(db, lead.team_id or team_id)
    bundle = compute_deal_timeline(db, lead_id=lead_id, team_id=team_id)
    document_records = db.query(Document).filter(Document.lead_id == lead.id).order_by(Document.created_at.desc()).all()
    pipeline_query = db.query(PipelineItem).filter(PipelineItem.lead_id == lead.id)
    if team_id is not None:
        pipeline_query = pipeline_query.filter(PipelineItem.team_id == team_id)
    pipeline_ids = [item.id for item in pipeline_query.all()]
    tasks = _load_related_tasks(db, lead_id=lead.id, pipeline_ids=pipeline_ids)
    analyses: list[tuple[Document, Any, Any | None]] = []
    for document in document_records:
        intelligence = analyze_document_intelligence(db, document_id=document.id, query="Review this transaction document for deadlines, document coverage, and follow-up needs.", related_entity_type="lead", related_entity_id=lead.id)
        kb_result = None
        query = _coverage_query(str(intelligence.document_type))
        if query:
            kb_result = analyze_document_against_ca_real_estate_kb(db, document_id=document.id, query=query, related_entity_type="lead", related_entity_id=lead.id)
        analyses.append((document, intelligence, kb_result))

    coverage = _build_document_coverage(stage=bundle.summary.stage, document_records=document_records, analyses=analyses)
    obligations = _build_obligations(bundle)
    now = _utcnow()
    overdue_tasks = [task for task in tasks if task.status != "completed" and task.due_date and (_ensure_datetime(task.due_date.isoformat()) or now) < now]
    missing_items = _sort_missing_items(
        _build_missing_items(lead_name=lead.lead_name, coverage=coverage, bundle=bundle, overdue_tasks=overdue_tasks),
        runtime=runtime_policy,
    )
    risks = _build_risks(coverage=coverage, bundle=bundle, analyses=analyses)
    next_actions = _sort_next_actions(
        _build_next_actions(lead_name=lead.lead_name, bundle=bundle, coverage=coverage, obligations=obligations),
        runtime=runtime_policy,
    )
    communication_draft_needs = _build_communication_drafts(lead=lead, coverage=coverage, obligations=obligations)
    quick_actions = _sort_quick_actions(
        _build_quick_actions(lead=lead, bundle=bundle, coverage=coverage, tasks=tasks),
        runtime=runtime_policy,
    )
    health = _build_health(stage=bundle.summary.stage, coverage=coverage, obligations=obligations, risks=risks, missing_items=missing_items, tasks=tasks)
    activation_reasons = _activation_reasons(stage=bundle.summary.stage, bundle=bundle, document_records=document_records)
    serialized_bundle = serialize_deal_timeline(bundle)
    return TransactionCoordinatorSnapshot(
        lead_id=lead.id,
        active=bool(activation_reasons),
        activation_reasons=activation_reasons,
        health=health,
        document_coverage=coverage,
        obligations=obligations,
        risks=risks,
        missing_items=missing_items,
        next_actions=next_actions,
        communication_draft_needs=communication_draft_needs,
        quick_actions=quick_actions,
        timeline=tuple(serialized_bundle["timeline"]),
        documents=tuple(serialized_bundle["documents"]),
        generated_at=bundle.generated_at,
    )


def _coverage_status_for_row(coverage: TCDocumentCoverage) -> str:
    if any(item.status == "not_found" for item in coverage.concepts if item.concept in _KEY_HEALTH_CONCEPTS):
        return "not_found"
    if any(item.status == "unclear" for item in coverage.concepts if item.concept in _KEY_HEALTH_CONCEPTS):
        return "unclear"
    if any(item.status == "likely_found" for item in coverage.concepts if item.concept in _KEY_HEALTH_CONCEPTS):
        return "likely_found"
    return "found"


def compute_transactions_dashboard_summary(
    db: Session,
    *,
    team_id: int,
    user_id: int | None = None,
    user_email: str | None = None,
    user_role: str | None = None,
) -> TransactionsDashboardSnapshot:
    runtime_policy = get_active_policy_runtime(db, team_id)
    leads_query = db.query(Lead).filter(Lead.team_id == team_id).order_by(Lead.updated_at.desc())
    if str(user_role or "") == "agent":
        leads_query = leads_query.filter(or_(Lead.assigned_agent_id == user_id, Lead.assigned_agent_email == user_email))
    leads = leads_query.all()

    rows: list[TCDashboardRow] = []
    missing_groups: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "lead_ids": [], "lead_names": [], "label": ""})
    upcoming_obligations: list[dict[str, object]] = []
    recent_updates: list[TCRecentUpdate] = []
    at_risk_deals = 0
    missing_doc_alerts = 0
    overdue_coordination_tasks = 0
    deadlines_due_this_week = 0

    for lead in leads:
        snapshot = compute_transaction_coordinator_snapshot(db, lead_id=lead.id, team_id=team_id)
        if not snapshot.active:
            continue
        if snapshot.health.status == "red":
            at_risk_deals += 1
        overdue_coordination_tasks += len([item for item in snapshot.missing_items if item.category == "coordination_task"])
        deadlines_due_this_week += len([item for item in snapshot.obligations if item.days_until_due is not None and 0 <= item.days_until_due <= 7])
        missing_doc_alerts += len([item for item in snapshot.missing_items if item.category == "document_coverage"])
        for concept in snapshot.document_coverage.concepts:
            if concept.status not in {"unclear", "not_found"}:
                continue
            group = missing_groups[concept.concept]
            group["count"] += 1
            group["label"] = concept.label
            if lead.id not in group["lead_ids"]:
                group["lead_ids"].append(lead.id)
            if lead.lead_name not in group["lead_names"]:
                group["lead_names"].append(lead.lead_name)
        for obligation in snapshot.obligations:
            if obligation.due_date is None:
                continue
            upcoming_obligations.append({"id": f"{lead.id}-{obligation.id}", "lead_id": lead.id, "lead_name": lead.lead_name, "title": obligation.title, "due_date": obligation.due_date, "status": obligation.status, "has_task_coverage": obligation.has_task_coverage})
        latest_document = next((document for document in snapshot.documents if document.get("uploaded_at")), None)
        if latest_document is not None:
            recent_updates.append(TCRecentUpdate(id=f"doc-{lead.id}-{latest_document.get('document_id')}", lead_id=lead.id, lead_name=lead.lead_name, title=f"Document updated: {latest_document.get('filename')}", description=str(latest_document.get("summary") or "Transaction document updated."), update_type="document", timestamp=str(latest_document.get("uploaded_at"))))
        else:
            recent_updates.append(TCRecentUpdate(id=f"timeline-{lead.id}", lead_id=lead.id, lead_name=lead.lead_name, title="Transaction timeline refreshed", description=snapshot.health.summary, update_type="timeline", timestamp=snapshot.generated_at))
        next_deadline = next((item for item in snapshot.obligations if item.due_date), None)
        row_stage = lead.status
        rows.append(TCDashboardRow(lead_id=lead.id, lead_name=lead.lead_name, stage=row_stage, health_status=snapshot.health.status, health_label=snapshot.health.label, top_risk=snapshot.health.top_risks[0] if snapshot.health.top_risks else None, missing_item_count=len(snapshot.missing_items), next_deadline=next_deadline.due_date if next_deadline else None, deadline_status=next_deadline.status if next_deadline else None, coverage_status=_coverage_status_for_row(snapshot.document_coverage), stale_activity=snapshot.health.stale_activity, quick_actions=snapshot.quick_actions))

    rows.sort(
        key=lambda row: (
            -tc_sort_score(
                priority_label=_dashboard_row_priority(row),
                action_kind="task",
                related_signals=_dashboard_row_signals(row),
                requires_approval=False,
                runtime=runtime_policy,
            ),
            {"red": 0, "yellow": 1, "green": 2}.get(row.health_status, 3),
            _ensure_datetime(row.next_deadline) or datetime.max.replace(tzinfo=timezone.utc),
            row.lead_name.lower(),
        )
    )
    upcoming_obligations.sort(key=lambda item: (_ensure_datetime(str(item.get("due_date"))) or datetime.max.replace(tzinfo=timezone.utc), str(item.get("lead_name") or "").lower()))
    recent_updates.sort(key=lambda item: _ensure_datetime(item.timestamp) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    filters = (
        TCDashboardFilter(id="at_risk", label="At Risk", count=len([row for row in rows if row.health_status == "red"])),
        TCDashboardFilter(id="closing_soon", label="Closing Soon", count=len([row for row in rows if row.next_deadline and row.deadline_status in {"due_soon", "overdue"}])),
        TCDashboardFilter(id="missing_disclosures", label="Missing Disclosures", count=len([row for row in rows if row.coverage_status in {"unclear", "not_found"}])),
        TCDashboardFilter(id="needs_review", label="Needs Review", count=len([row for row in rows if row.health_status != "green"])),
        TCDashboardFilter(id="stale_activity", label="Stale Activity", count=len([row for row in rows if row.stale_activity])),
    )
    summary = TCDashboardSummary(active_deals=len(rows), at_risk_deals=at_risk_deals, missing_doc_alerts=missing_doc_alerts, overdue_coordination_tasks=overdue_coordination_tasks, deadlines_due_this_week=deadlines_due_this_week)
    missing_coverage_groups = tuple(TCMissingCoverageGroup(concept=concept, label=data["label"], count=data["count"], lead_ids=tuple(data["lead_ids"]), lead_names=tuple(data["lead_names"])) for concept, data in sorted(missing_groups.items(), key=lambda item: (-item[1]["count"], item[0])))
    return TransactionsDashboardSnapshot(summary=summary, rows=tuple(rows), missing_coverage_groups=missing_coverage_groups, upcoming_obligations=tuple(upcoming_obligations[:12]), recent_updates=tuple(recent_updates[:12]), filters=filters, generated_at=_utcnow().isoformat().replace("+00:00", "Z"))


def build_transaction_coordinator_answer(snapshot: TransactionCoordinatorSnapshot, *, query: str | None = None) -> str:
    lines: list[str] = [snapshot.health.summary]
    if snapshot.health.reasons:
        lines.append("Why:")
        for reason in snapshot.health.reasons[:3]:
            lines.append(f"- {reason}")
    if snapshot.document_coverage.follow_up_recommendations:
        lines.append("Document coverage to verify:")
        for item in snapshot.document_coverage.follow_up_recommendations[:3]:
            lines.append(f"- {item}")
    if snapshot.next_actions:
        lines.append("Next actions:")
        for action in snapshot.next_actions[:3]:
            lines.append(f"- {action.title}: {action.description}")
    lines.append("This is operational guidance based on the current file, not legal advice.")
    return "\n".join(lines)


def serialize_transaction_coordinator_snapshot(snapshot: TransactionCoordinatorSnapshot) -> dict[str, object]:
    return {
        "type": "transaction_coordinator",
        "lead_id": snapshot.lead_id,
        "active": snapshot.active,
        "activation_reasons": list(snapshot.activation_reasons),
        "health": {"status": snapshot.health.status, "label": snapshot.health.label, "summary": snapshot.health.summary, "reasons": list(snapshot.health.reasons), "top_risks": list(snapshot.health.top_risks), "next_deadline": snapshot.health.next_deadline, "missing_item_count": snapshot.health.missing_item_count, "stale_activity": snapshot.health.stale_activity},
        "document_coverage": {"summary": snapshot.document_coverage.summary, "counts": snapshot.document_coverage.counts, "concepts": [{"concept": item.concept, "label": item.label, "status": item.status, "source_document_ids": list(item.source_document_ids), "source_document_names": list(item.source_document_names), "evidence_snippets": list(item.evidence_snippets), "should_verify": item.should_verify, "recommendation": item.recommendation} for item in snapshot.document_coverage.concepts], "follow_up_recommendations": list(snapshot.document_coverage.follow_up_recommendations)},
        "obligations": [{"id": item.id, "title": item.title, "due_date": item.due_date, "status": item.status, "source": item.source, "description": item.description, "has_task_coverage": item.has_task_coverage, "days_until_due": item.days_until_due, "related_entity_type": item.related_entity_type, "related_entity_id": item.related_entity_id} for item in snapshot.obligations],
        "risks": [{"id": item.id, "severity": item.severity, "title": item.title, "description": item.description, "reason": item.reason, "suggested_action": item.suggested_action, "signal": item.signal, "related_entity_type": item.related_entity_type, "related_entity_id": item.related_entity_id} for item in snapshot.risks],
        "missing_items": [{"id": item.id, "category": item.category, "title": item.title, "description": item.description, "reason": item.reason, "severity": item.severity, "status": item.status, "preferred_action_kind": item.preferred_action_kind, "suggested_prompt": item.suggested_prompt, "related_entity_type": item.related_entity_type, "related_entity_id": item.related_entity_id} for item in snapshot.missing_items],
        "next_actions": [{"id": item.id, "title": item.title, "description": item.description, "priority": item.priority, "action_kind": item.action_kind, "suggested_prompt": item.suggested_prompt, "source": item.source, "auto_action_eligible": item.auto_action_eligible, "external_requires_approval": item.external_requires_approval, "related_entity_type": item.related_entity_type, "related_entity_id": item.related_entity_id} for item in snapshot.next_actions],
        "communication_draft_needs": [{"id": item.id, "audience": item.audience, "channel": item.channel, "subject": item.subject, "body": item.body, "reason": item.reason, "requires_approval": item.requires_approval} for item in snapshot.communication_draft_needs],
        "quick_actions": [{"id": item.id, "label": item.label, "kind": item.kind, "route": item.route, "prompt": item.prompt, "task_id": item.task_id, "metadata": item.metadata} for item in snapshot.quick_actions],
        "timeline": list(snapshot.timeline),
        "documents": list(snapshot.documents),
        "generated_at": snapshot.generated_at,
    }


def serialize_transactions_dashboard_summary(snapshot: TransactionsDashboardSnapshot) -> dict[str, object]:
    return {
        "type": "transactions_summary",
        "summary": {"active_deals": snapshot.summary.active_deals, "at_risk_deals": snapshot.summary.at_risk_deals, "missing_doc_alerts": snapshot.summary.missing_doc_alerts, "overdue_coordination_tasks": snapshot.summary.overdue_coordination_tasks, "deadlines_due_this_week": snapshot.summary.deadlines_due_this_week},
        "rows": [{"lead_id": item.lead_id, "lead_name": item.lead_name, "stage": item.stage, "health_status": item.health_status, "health_label": item.health_label, "top_risk": item.top_risk, "missing_item_count": item.missing_item_count, "next_deadline": item.next_deadline, "deadline_status": item.deadline_status, "coverage_status": item.coverage_status, "stale_activity": item.stale_activity, "quick_actions": [{"id": action.id, "label": action.label, "kind": action.kind, "route": action.route, "prompt": action.prompt, "task_id": action.task_id, "metadata": action.metadata} for action in item.quick_actions]} for item in snapshot.rows],
        "missing_coverage_groups": [{"concept": item.concept, "label": item.label, "count": item.count, "lead_ids": list(item.lead_ids), "lead_names": list(item.lead_names)} for item in snapshot.missing_coverage_groups],
        "upcoming_obligations": list(snapshot.upcoming_obligations),
        "recent_updates": [{"id": item.id, "lead_id": item.lead_id, "lead_name": item.lead_name, "title": item.title, "description": item.description, "update_type": item.update_type, "timestamp": item.timestamp} for item in snapshot.recent_updates],
        "filters": [{"id": item.id, "label": item.label, "count": item.count} for item in snapshot.filters],
        "generated_at": snapshot.generated_at,
    }
