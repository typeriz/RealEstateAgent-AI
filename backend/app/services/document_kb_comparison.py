from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.models.assistant_attachment import AssistantAttachment
from app.models.document import Document
from app.services.assistant_operator_policy import append_legal_disclaimer, format_operator_response
from app.services.california_real_estate_kb import (
    CaliforniaRealEstateKbMatch,
    kb_answer_requires_disclaimer,
    search_ca_real_estate_kb,
    serialize_ca_real_estate_kb_match,
)
from app.services.document_intelligence import (
    classify_document_text,
    document_type_label,
    knowledge_base_focus_query_for_document_type,
)


CoverageStatus = Literal["found", "likely_found", "unclear", "not_found"]

_TERM_EXPANSIONS = {
    "tds": "transfer disclosure statement",
    "spq": "seller property questionnaire",
    "nhd": "natural hazard disclosure",
    "apr": "annual percentage rate",
    "arm": "adjustable rate mortgage",
    "ltv": "loan to value",
    "dti": "debt to income",
    "dre": "california department of real estate",
}
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:/[a-z0-9]+)?")
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "for",
    "in",
    "is",
    "of",
    "or",
    "the",
    "to",
    "with",
}
_GENERIC_ALIASES = {
    "agency",
    "disclosure",
    "disclosures",
    "title",
    "escrow",
    "loan",
    "mortgage",
    "property",
}
_EXPLICIT_CONCEPT_ALIASES = {
    "tds": "transfer disclosure statement",
    "transfer disclosure statement": "transfer disclosure statement",
    "nhd": "natural hazard disclosure",
    "natural hazard disclosure": "natural hazard disclosure",
    "spq": "seller property questionnaire",
    "seller property questionnaire": "seller property questionnaire",
    "apr": "annual percentage rate",
    "annual percentage rate": "annual percentage rate",
    "arm": "adjustable rate mortgage",
    "adjustable rate mortgage": "adjustable rate mortgage",
    "ltv": "loan to value",
    "loan to value": "loan to value",
    "dti": "debt to income",
    "debt to income": "debt to income",
    "dual agency": "dual agency",
    "fiduciary duty": "fiduciary duty",
    "agency relationship disclosure": "agency relationship disclosure",
    "title insurance": "title insurance",
}
_CONCEPT_ALIAS_OVERRIDES = {
    "transfer disclosure statement": ("tds", "transfer disclosure statement"),
    "natural hazard disclosure": ("nhd", "natural hazard disclosure"),
    "seller property questionnaire": ("spq", "seller property questionnaire"),
    "annual percentage rate": ("apr", "annual percentage rate"),
    "adjustable rate mortgage": ("arm", "adjustable rate mortgage"),
    "loan to value": ("ltv", "loan to value"),
    "debt to income": ("dti", "debt to income"),
    "agency relationship disclosure": ("agency relationship disclosure", "agency disclosure"),
}
_CATEGORY_SEED_QUERIES = {
    "disclosures": "California disclosure package transfer disclosure statement seller property questionnaire natural hazard disclosure agency relationship disclosure material facts",
    "financing": "California financing annual percentage rate adjustable rate mortgage debt to income loan to value loan estimate mortgage concepts",
    "agency": "California agency fiduciary duty dual agency agency relationship disclosure",
    "escrow_title": "California escrow title insurance vesting deeds recordation transfer tax",
    "property": "California appraisal home inspection zoning easement property tax natural hazards",
}


@dataclass(frozen=True)
class ComparisonCoverageItem:
    concept: str
    topic: str
    status: CoverageStatus
    reason: str
    evidence_snippet: str
    confidence: float
    aliases_checked: tuple[str, ...]


@dataclass(frozen=True)
class DocumentKbComparisonResult:
    document_id: str
    filename: str
    document_type: str
    document_type_label: str
    query: str
    comparison_query: str
    summary: str
    coverage: tuple[ComparisonCoverageItem, ...]
    kb_matches: tuple[CaliforniaRealEstateKbMatch, ...]
    follow_up_suggestions: tuple[str, ...]
    recommended_actions: tuple[dict[str, object], ...]
    disclaimer_required: bool
    ocr_required: bool


def _normalize_text(value: str) -> str:
    normalized = value.lower()
    for term, expansion in _TERM_EXPANSIONS.items():
        normalized = re.sub(rf"\b{re.escape(term)}\b", expansion, normalized)
    normalized = re.sub(r"[^a-z0-9/]+", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def _tokenize(value: str) -> list[str]:
    return [token for token in _TOKEN_PATTERN.findall(_normalize_text(value)) if token not in _STOPWORDS]


def _resolve_document_record(db: Session, document_id: str) -> tuple[str, str, str]:
    attachment = db.query(AssistantAttachment).filter(AssistantAttachment.id == document_id).first()
    document = db.query(Document).filter(Document.id == document_id).first()

    if document is None and attachment and attachment.document_id:
        document = db.query(Document).filter(Document.id == attachment.document_id).first()

    if document is None and attachment is None:
        raise ValueError("The requested document could not be found.")

    resolved_document_id = str(document.id if document else document_id)
    filename = (document.filename if document else None) or (attachment.original_filename if attachment else "document.pdf")
    text = (document.extracted_text if document else None) or (attachment.extracted_text if attachment else "") or ""
    return resolved_document_id, str(filename), str(text)


def _category_from_text(text: str, query: str) -> str:
    normalized = _normalize_text(f"{query} {text[:6000]}")
    category_scores = {
        "disclosures": sum(normalized.count(term) for term in ("disclosure", "tds", "transfer disclosure statement", "spq", "nhd", "natural hazard")),
        "financing": sum(normalized.count(term) for term in ("loan", "apr", "arm", "ltv", "dti", "interest rate", "mortgage")),
        "agency": sum(normalized.count(term) for term in ("agency", "fiduciary", "dual agency", "representation")),
        "escrow_title": sum(normalized.count(term) for term in ("escrow", "title", "deed", "vesting", "recording", "transfer tax")),
        "property": sum(normalized.count(term) for term in ("appraisal", "inspection", "zoning", "easement", "property tax")),
    }
    return max(category_scores, key=category_scores.get)


def _explicit_concept_queries(value: str) -> list[str]:
    normalized = _normalize_text(value)
    explicit: list[str] = []
    for alias, canonical in _EXPLICIT_CONCEPT_ALIASES.items():
        if alias in normalized and canonical not in explicit:
            explicit.append(canonical)
    return explicit


def _comparison_seed_query(query: str, text: str, document_type: str | None = None) -> str:
    normalized_query = _normalize_text(query)
    if document_type:
        typed = knowledge_base_focus_query_for_document_type(document_type)  # type: ignore[arg-type]
        if typed:
            return typed
    if any(term in normalized_query for term in ("disclosure", "tds", "spq", "nhd")):
        return _CATEGORY_SEED_QUERIES["disclosures"]
    if any(term in normalized_query for term in ("apr", "dti", "ltv", "loan estimate", "arm", "mortgage", "loan")):
        return _CATEGORY_SEED_QUERIES["financing"]
    if any(term in normalized_query for term in ("agency", "fiduciary", "dual agency")):
        return _CATEGORY_SEED_QUERIES["agency"]
    if any(term in normalized_query for term in ("escrow", "title", "deed", "vesting", "recording")):
        return _CATEGORY_SEED_QUERIES["escrow_title"]
    category = _category_from_text(text, query)
    return _CATEGORY_SEED_QUERIES[category]


def _gather_relevant_matches(query: str, text: str, *, top_k: int, document_type: str | None = None) -> list[CaliforniaRealEstateKbMatch]:
    combined: list[CaliforniaRealEstateKbMatch] = []
    seen_ids: set[str] = set()

    primary_query = _comparison_seed_query(query, text, document_type)
    search_queries = [
        query,
        primary_query,
        *_explicit_concept_queries(query),
        *_explicit_concept_queries(text[:6000]),
    ]
    for search_query in search_queries:
        for match in search_ca_real_estate_kb(search_query, top_k=top_k):
            if match.entry.id in seen_ids:
                continue
            seen_ids.add(match.entry.id)
            combined.append(match)

    combined.sort(key=lambda item: (-item.score, item.entry.topic, item.entry.subtopic, item.entry.id))
    return combined


def _group_matches_by_concept(matches: list[CaliforniaRealEstateKbMatch], *, max_concepts: int) -> list[list[CaliforniaRealEstateKbMatch]]:
    grouped: dict[tuple[str, str], list[CaliforniaRealEstateKbMatch]] = {}
    for match in matches:
        key = (match.entry.topic, match.entry.subtopic)
        grouped.setdefault(key, []).append(match)
    ordered_groups = sorted(
        grouped.values(),
        key=lambda group: (-max(item.score for item in group), group[0].entry.topic, group[0].entry.subtopic),
    )
    return ordered_groups[:max_concepts]


def _concept_aliases(group: list[CaliforniaRealEstateKbMatch]) -> tuple[str, ...]:
    base_entry = group[0].entry
    concept_key = _normalize_text(base_entry.subtopic)
    aliases: list[str] = [concept_key]
    aliases.extend(_CONCEPT_ALIAS_OVERRIDES.get(concept_key, ()))
    aliases.extend(_normalize_text(alias) for alias in base_entry.aliases)
    aliases.extend(_normalize_text(topic) for topic in base_entry.related_topics)
    aliases.extend(_normalize_text(tag) for item in group for tag in item.entry.tags)
    deduped: list[str] = []
    for alias in aliases:
        clean = _normalize_text(alias)
        if clean and clean not in deduped:
            deduped.append(clean)
    return tuple(deduped)


def _is_strong_alias(alias: str) -> bool:
    normalized = _normalize_text(alias)
    if not normalized or normalized in _GENERIC_ALIASES:
        return False
    if normalized in {"tds", "spq", "nhd", "apr", "arm", "ltv", "dti"}:
        return True
    return " " in normalized or "/" in normalized


def _extract_evidence_snippet(raw_text: str, normalized_text: str, aliases: tuple[str, ...], fallback_terms: list[str]) -> str:
    candidates = [*aliases, *fallback_terms]
    raw_lower = raw_text.lower()
    for candidate in candidates:
        if not candidate:
            continue
        for part in (candidate, candidate.replace("/", " / ")):
            plain = part.lower()
            index = raw_lower.find(plain)
            if index >= 0:
                start = max(0, index - 90)
                end = min(len(raw_text), index + len(plain) + 150)
                snippet = raw_text[start:end].replace("\n", " ").strip()
                return re.sub(r"\s+", " ", snippet)
    if fallback_terms and any(term in normalized_text for term in fallback_terms):
        return f"Related wording found: {', '.join(fallback_terms[:3])}."
    return ""


def _alias_occurrence_negated(normalized_text: str, alias: str) -> bool:
    for match in re.finditer(re.escape(alias), normalized_text):
        lookback = normalized_text[max(0, match.start() - 40):match.start()]
        lookahead = normalized_text[match.end():min(len(normalized_text), match.end() + 35)]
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
                " omitted from ",
                " not included ",
                " not provided ",
            )
        ):
            return True
    return False


def _classify_concept(group: list[CaliforniaRealEstateKbMatch], *, raw_text: str, normalized_text: str, query: str) -> ComparisonCoverageItem:
    base_entry = group[0].entry
    aliases = _concept_aliases(group)
    significant_tokens = [
        token
        for token in dict.fromkeys(
            [*_tokenize(base_entry.subtopic), *(token for item in group for token in _tokenize(" ".join(item.entry.tags)))]
        )
        if len(token) > 2
    ]
    explicit_requested = any(alias in _normalize_text(query) for alias in aliases)

    exact_aliases = [
        alias for alias in aliases
        if alias and _is_strong_alias(alias) and alias in normalized_text and not _alias_occurrence_negated(normalized_text, alias)
    ]
    negated_aliases = [
        alias for alias in aliases
        if alias and _is_strong_alias(alias) and alias in normalized_text and _alias_occurrence_negated(normalized_text, alias)
    ]
    token_hits = [token for token in significant_tokens if token in normalized_text]

    if exact_aliases:
        snippet = _extract_evidence_snippet(raw_text, normalized_text, tuple(exact_aliases), token_hits)
        return ComparisonCoverageItem(
            concept=base_entry.subtopic,
            topic=base_entry.topic,
            status="found",
            reason=f"The extracted text explicitly references {exact_aliases[0]}.",
            evidence_snippet=snippet,
            confidence=0.96,
            aliases_checked=aliases,
        )

    if negated_aliases:
        snippet = _extract_evidence_snippet(raw_text, normalized_text, tuple(negated_aliases), token_hits)
        return ComparisonCoverageItem(
            concept=base_entry.subtopic,
            topic=base_entry.topic,
            status="not_found",
            reason=f"The extracted text references {negated_aliases[0]} in a negated or uncertain way, so it does not appear clearly included.",
            evidence_snippet=snippet,
            confidence=0.22,
            aliases_checked=aliases,
        )

    threshold = max(2, min(3, len(significant_tokens)))
    if len(token_hits) >= threshold and not explicit_requested:
        snippet = _extract_evidence_snippet(raw_text, normalized_text, aliases, token_hits)
        return ComparisonCoverageItem(
            concept=base_entry.subtopic,
            topic=base_entry.topic,
            status="likely_found",
            reason=f"The extracted text includes related wording such as {', '.join(token_hits[:3])}, so this concept appears present but is not named directly.",
            evidence_snippet=snippet,
            confidence=0.74,
            aliases_checked=aliases,
        )

    if token_hits:
        snippet = _extract_evidence_snippet(raw_text, normalized_text, aliases, token_hits)
        return ComparisonCoverageItem(
            concept=base_entry.subtopic,
            topic=base_entry.topic,
            status="unclear",
            reason=f"There are weak signals such as {', '.join(token_hits[:2])}, but the extracted text does not clearly identify this concept.",
            evidence_snippet=snippet,
            confidence=0.46,
            aliases_checked=aliases,
        )

    reason = (
        f"I did not find a clear reference to {base_entry.subtopic} in the extracted text."
        if explicit_requested
        else f"{base_entry.subtopic} was not clearly identified in the extracted text."
    )
    return ComparisonCoverageItem(
        concept=base_entry.subtopic,
        topic=base_entry.topic,
        status="not_found",
        reason=reason,
        evidence_snippet="",
        confidence=0.12,
        aliases_checked=aliases,
    )


def _build_summary(filename: str, coverage: list[ComparisonCoverageItem]) -> str:
    found = [item.concept for item in coverage if item.status == "found"]
    likely = [item.concept for item in coverage if item.status == "likely_found"]
    unclear = [item.concept for item in coverage if item.status in {"unclear", "not_found"}]

    if not coverage:
        return f"I could not compare {filename} against a confident set of California real estate knowledge-base concepts."

    parts: list[str] = []
    if found:
        parts.append(f"{filename} appears to clearly cover {', '.join(found[:2])}.")
    if likely:
        parts.append(f"It also likely touches {', '.join(likely[:2])}.")
    if unclear:
        parts.append(f"I did not clearly identify {', '.join(unclear[:2])} in the extracted text.")
    if not parts:
        parts.append(f"I reviewed {filename} against relevant California real estate concepts, but the signals were limited.")
    return " ".join(parts)


def _follow_up_suggestions(coverage: list[ComparisonCoverageItem]) -> tuple[str, ...]:
    suggestions: list[str] = []
    for item in coverage:
        if item.status in {"unclear", "not_found"}:
            suggestions.append(f"Verify whether {item.concept} appears elsewhere in the packet, appendices, or scanned pages.")
        elif item.status == "likely_found":
            suggestions.append(f"Confirm whether the {item.concept} reference is explicit enough for your file review.")
    deduped: list[str] = []
    for suggestion in suggestions:
        if suggestion not in deduped:
            deduped.append(suggestion)
    return tuple(deduped[:4])


def _recommended_actions(
    filename: str,
    document_id: str,
    coverage: list[ComparisonCoverageItem],
    *,
    related_entity_type: str | None,
    related_entity_id: int | None,
) -> tuple[dict[str, object], ...]:
    actions: list[dict[str, object]] = []
    for item in coverage:
        if item.status not in {"unclear", "not_found"}:
            continue
        actions.append(
            {
                "tool_name": "createTask",
                "arguments": {
                    "title": f"Verify {item.concept} in {filename}",
                    "priority": "medium",
                    "notes": f"Document comparison did not clearly confirm {item.concept}. Reason: {item.reason}",
                    "related_entity_type": related_entity_type,
                    "related_entity_id": related_entity_id,
                    "source_document_id": document_id,
                    "source_document_name": filename,
                    "source_finding_type": "comparison_gap",
                    "source_finding_key": item.concept,
                },
                "label": f"Create review task for {item.concept}",
            }
        )
        if len(actions) >= 3:
            break
    return tuple(actions)


def analyze_document_text_against_ca_real_estate_kb(
    *,
    document_id: str,
    filename: str,
    raw_text: str,
    query: str,
    top_k: int = 8,
    max_concepts: int = 6,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> DocumentKbComparisonResult:
    classification = classify_document_text(filename=filename, extracted_text=raw_text)
    if not raw_text.strip():
        return DocumentKbComparisonResult(
            document_id=document_id,
            filename=filename,
            document_type=classification.document_type,
            document_type_label=document_type_label(classification.document_type),
            query=query,
            comparison_query=query,
            summary="This document appears to be scanned or empty in extracted text, so comparison confidence is limited.",
            coverage=tuple(),
            kb_matches=tuple(),
            follow_up_suggestions=("Run OCR or review the original file manually before relying on a comparison.",),
            recommended_actions=tuple(),
            disclaimer_required=True,
            ocr_required=True,
        )

    relevant_matches = _gather_relevant_matches(query, raw_text, top_k=top_k, document_type=classification.document_type)
    grouped = _group_matches_by_concept(relevant_matches, max_concepts=max_concepts)
    normalized_text = _normalize_text(raw_text)
    coverage = [
        _classify_concept(group, raw_text=raw_text, normalized_text=normalized_text, query=query)
        for group in grouped
    ]
    comparison_query = _comparison_seed_query(query, raw_text, classification.document_type)
    return DocumentKbComparisonResult(
        document_id=document_id,
        filename=filename,
        document_type=classification.document_type,
        document_type_label=document_type_label(classification.document_type),
        query=query,
        comparison_query=comparison_query,
        summary=_build_summary(filename, coverage),
        coverage=tuple(coverage),
        kb_matches=tuple(relevant_matches[:max(top_k, 6)]),
        follow_up_suggestions=_follow_up_suggestions(coverage),
        recommended_actions=_recommended_actions(
            filename,
            document_id,
            coverage,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
        ),
        disclaimer_required=kb_answer_requires_disclaimer(relevant_matches),
        ocr_required=False,
    )


def analyze_document_against_ca_real_estate_kb(
    db: Session,
    *,
    document_id: str,
    query: str,
    top_k: int = 8,
    max_concepts: int = 6,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> DocumentKbComparisonResult:
    resolved_document_id, filename, raw_text = _resolve_document_record(db, document_id)
    return analyze_document_text_against_ca_real_estate_kb(
        document_id=resolved_document_id,
        filename=filename,
        raw_text=raw_text,
        query=query,
        top_k=top_k,
        max_concepts=max_concepts,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )


def build_document_kb_comparison_answer(result: DocumentKbComparisonResult) -> str:
    if result.ocr_required:
        return append_legal_disclaimer(
            format_operator_response(
                summary=result.summary,
                next_steps=["Run OCR or review the original file manually before relying on a comparison."],
            )
        )
    what_matters: list[str] = []
    if result.coverage:
        for item in result.coverage[:5]:
            label = item.status.replace("_", " ")
            evidence = f' Evidence: "{item.evidence_snippet}"' if item.evidence_snippet else ""
            what_matters.append(f"{item.concept} ({item.topic}): {label}. {item.reason}{evidence}")
    answer = format_operator_response(
        summary=f"Based on the uploaded document and the California real estate knowledge base, {result.summary}",
        what_matters=what_matters[:5],
        next_steps=list(result.follow_up_suggestions[:3]),
    )
    if result.disclaimer_required:
        answer = append_legal_disclaimer(answer)
    return answer


def serialize_document_kb_comparison(result: DocumentKbComparisonResult) -> dict[str, object]:
    status_counts = {
        "found": len([item for item in result.coverage if item.status == "found"]),
        "likely_found": len([item for item in result.coverage if item.status == "likely_found"]),
        "unclear": len([item for item in result.coverage if item.status == "unclear"]),
        "not_found": len([item for item in result.coverage if item.status == "not_found"]),
    }
    return {
        "type": "document_kb_comparison",
        "document_id": result.document_id,
        "filename": result.filename,
        "document_type": result.document_type,
        "document_type_label": result.document_type_label,
        "query": result.query,
        "comparison_query": result.comparison_query,
        "summary": result.summary,
        "coverage": [
            {
                "concept": item.concept,
                "topic": item.topic,
                "status": item.status,
                "reason": item.reason,
                "evidence_snippet": item.evidence_snippet,
                "confidence": item.confidence,
                "aliases_checked": list(item.aliases_checked),
            }
            for item in result.coverage
        ],
        "kb_matches": [serialize_ca_real_estate_kb_match(match) for match in result.kb_matches[:6]],
        "follow_up_suggestions": list(result.follow_up_suggestions),
        "recommended_actions": list(result.recommended_actions),
        "assistant_answer": build_document_kb_comparison_answer(result),
        "disclaimer_required": result.disclaimer_required,
        "ocr_required": result.ocr_required,
        "status_counts": status_counts,
    }
