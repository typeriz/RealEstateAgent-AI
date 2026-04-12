from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.services.assistant_operator_policy import LEGAL_INFORMATIONAL_DISCLAIMER, format_operator_response


KB_SOURCE = "starter_kb_internal"
KB_MIN_ENTRY_COUNT = 40
KB_PATH = Path(__file__).resolve().parents[2] / "data" / "ca_real_estate_knowledge_base.json"
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:/[a-z0-9]+)?")
_QUESTION_WORDS = ("what", "why", "when", "how", "who", "can", "does", "do", "should")
_TERM_EXPANSIONS = {
    "tds": "transfer disclosure statement",
    "spq": "seller property questionnaire",
    "nhd": "natural hazard disclosure",
    "apr": "annual percentage rate",
    "arm": "adjustable rate mortgage",
    "ltv": "loan to value",
    "dti": "debt to income",
    "dre": "california department of real estate",
    "pi": "principal and interest",
    "va": "veterans affairs",
    "fha": "federal housing administration",
}
_STOPWORDS = {
    "a",
    "an",
    "and",
    "be",
    "are",
    "at",
    "about",
    "by",
    "can",
    "does",
    "do",
    "for",
    "how",
    "i",
    "if",
    "in",
    "is",
    "it",
    "me",
    "m",
    "my",
    "need",
    "needs",
    "not",
    "of",
    "on",
    "or",
    "say",
    "should",
    "something",
    "sure",
    "that",
    "the",
    "this",
    "to",
    "what",
    "when",
    "whether",
    "why",
    "with",
    "you",
}
_DISCLAIMER_TOPICS = {
    "Agency",
    "Disclosures",
    "Contracts",
    "Escrow and Closing",
    "Title, Deeds, and Ownership",
    "Licensing and Regulation",
    "Ethics, Fair Housing, and Advertising",
}
_LAYER_WEIGHTS: dict[str, dict[str, float]] = {
    "law/regulation": {
        "law": 18.0,
        "compliance_risk": 10.0,
        "ethics": 8.0,
        "workflow": 5.0,
        "scenario": 4.0,
        "faq": 2.0,
        "client_education": 1.0,
    },
    "ethics/compliance": {
        "compliance_risk": 16.0,
        "ethics": 14.0,
        "law": 10.0,
        "scenario": 9.0,
        "workflow": 7.0,
        "faq": 2.0,
        "client_education": 2.0,
    },
    "workflow": {
        "workflow": 16.0,
        "scenario": 10.0,
        "compliance_risk": 7.0,
        "law": 4.0,
        "ethics": 4.0,
        "faq": 4.0,
        "client_education": 4.0,
    },
    "client_education": {
        "client_education": 16.0,
        "faq": 14.0,
        "workflow": 4.0,
        "scenario": 4.0,
        "law": 3.0,
        "ethics": 3.0,
        "compliance_risk": 2.0,
    },
    "scenario": {
        "scenario": 16.0,
        "workflow": 10.0,
        "compliance_risk": 9.0,
        "ethics": 6.0,
        "law": 4.0,
        "faq": 2.0,
        "client_education": 2.0,
    },
}
_AUTHORITY_WEIGHTS = {
    "statute": 16.0,
    "official_guidance": 12.0,
    "federal_guidance": 10.0,
    "practice_guidance": 7.0,
    "educational": 5.0,
}
_SOURCE_TYPE_WEIGHTS = {
    "state_statute": 10.0,
    "official_guidance": 8.0,
    "federal_guidance": 7.0,
    "consumer_guidance": 5.0,
    "practice_guidance": 4.0,
}


@dataclass(frozen=True)
class CaliforniaRealEstateKbEntry:
    id: str
    topic: str
    subtopic: str
    question: str
    answer: str
    practical_note: str
    tags: tuple[str, ...]
    source: str
    title: str
    category: str
    layer: str
    jurisdiction: str
    source_type: str
    authority_level: str
    summary: str
    body: str
    citation_label: str
    effective_date: str | None
    source_url: str
    trust_score: float
    related_topics: tuple[str, ...]
    qa_pairs: tuple[dict[str, str], ...]
    examples: tuple[dict[str, str], ...]
    prohibited_advice_flags: tuple[str, ...]
    aliases: tuple[str, ...]
    escalation_targets: tuple[str, ...]
    source_refs: tuple[str, ...]
    normalized_topic: str
    normalized_subtopic: str
    normalized_question: str
    normalized_answer: str
    normalized_practical_note: str
    normalized_title: str
    normalized_category: str
    normalized_layer: str
    normalized_summary: str
    normalized_body: str
    normalized_tags: tuple[str, ...]
    normalized_related_topics: tuple[str, ...]
    normalized_aliases: tuple[str, ...]
    normalized_qa_pairs: tuple[str, ...]
    normalized_examples: tuple[str, ...]
    normalized_escalation_targets: tuple[str, ...]
    normalized_search_text: str


@dataclass(frozen=True)
class CaliforniaRealEstateKbMatch:
    entry: CaliforniaRealEstateKbEntry
    score: float
    snippet: str
    match_reasons: tuple[str, ...]
    matched_terms: tuple[str, ...] = ()
    query_term_count: int = 0

    @property
    def term_coverage(self) -> float:
        if self.query_term_count <= 0:
            return 0.0
        return len(self.matched_terms) / self.query_term_count


@dataclass(frozen=True)
class QueryProfile:
    normalized_query: str
    query_terms: tuple[str, ...]
    intent: Literal["law/regulation", "ethics/compliance", "workflow", "client_education", "scenario"]
    needs_law: bool
    needs_compliance: bool
    needs_workflow: bool
    needs_client_education: bool
    needs_scenario: bool


def _normalize_text(value: str) -> str:
    lowered = value.lower()
    expanded = lowered
    for term, expansion in _TERM_EXPANSIONS.items():
        expanded = re.sub(rf"\b{re.escape(term)}\b", expansion, expanded)
    expanded = expanded.replace("&", " and ")
    expanded = re.sub(r"[^a-z0-9/]+", " ", expanded)
    return re.sub(r"\s+", " ", expanded).strip()


def _tokenize(value: str, *, keep_stopwords: bool = False) -> list[str]:
    tokens = _TOKEN_PATTERN.findall(_normalize_text(value))
    if keep_stopwords:
        return tokens
    return [token for token in tokens if token not in _STOPWORDS]


def _clean_list(values: object) -> tuple[str, ...]:
    if not isinstance(values, list):
        return tuple()
    cleaned: list[str] = []
    for value in values:
        item = str(value or "").strip()
        if item and item not in cleaned:
            cleaned.append(item)
    return tuple(cleaned)


def _clean_qa_pairs(values: object) -> tuple[dict[str, str], ...]:
    if not isinstance(values, list):
        return tuple()
    pairs: list[dict[str, str]] = []
    for item in values:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or item.get("q") or "").strip()
        answer = str(item.get("answer") or item.get("a") or "").strip()
        if question and answer:
            pairs.append({"question": question, "answer": answer})
    return tuple(pairs)


def _clean_examples(values: object) -> tuple[dict[str, str], ...]:
    if not isinstance(values, list):
        return tuple()
    examples: list[dict[str, str]] = []
    for item in values:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or item.get("kind") or "").strip()
        text = str(item.get("text") or "").strip()
        if label and text:
            examples.append({"label": label, "text": text})
    return tuple(examples)


def _normalize_join(values: tuple[str, ...]) -> str:
    return " ".join(_normalize_text(value) for value in values if value)


def _load_raw_entries() -> list[dict[str, object]]:
    if not KB_PATH.exists():
        raise RuntimeError(f"California real estate knowledge base file is missing: {KB_PATH}")
    raw = json.loads(KB_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise RuntimeError("California real estate knowledge base must be a JSON array.")
    if len(raw) < KB_MIN_ENTRY_COUNT:
        raise RuntimeError(
            f"California real estate knowledge base must contain at least {KB_MIN_ENTRY_COUNT} entries; found {len(raw)}."
        )
    return raw


def _validate_raw_entry(index: int, payload: dict[str, object]) -> CaliforniaRealEstateKbEntry:
    required = ("id", "topic", "subtopic", "question", "answer", "practical_note", "tags", "source")
    missing = [field for field in required if field not in payload]
    if missing:
        raise RuntimeError(f"Knowledge base entry {index + 1} is missing required fields: {', '.join(missing)}")

    identifier = str(payload["id"])
    expected_id = f"ca_re_{index + 1:04d}"
    if identifier != expected_id:
        raise RuntimeError(f"Knowledge base entry {index + 1} must use id {expected_id}; found {identifier}")

    if str(payload["source"]).strip() != KB_SOURCE:
        raise RuntimeError(f"Knowledge base entry {identifier} must use source {KB_SOURCE}")

    tags_value = payload["tags"]
    if not isinstance(tags_value, list) or not tags_value:
        raise RuntimeError(f"Knowledge base entry {identifier} must include a non-empty tags array.")

    topic = str(payload["topic"]).strip()
    subtopic = str(payload["subtopic"]).strip()
    question = str(payload["question"]).strip()
    answer = str(payload["answer"]).strip()
    practical_note = str(payload["practical_note"]).strip()
    tags = tuple(str(item).strip() for item in tags_value if str(item).strip())
    title = str(payload.get("title") or subtopic).strip()
    category = str(payload.get("category") or "reference").strip()
    layer = str(payload.get("layer") or "faq").strip()
    jurisdiction = str(payload.get("jurisdiction") or "CA").strip()
    source_type = str(payload.get("source_type") or "practice_guidance").strip()
    authority_level = str(payload.get("authority_level") or "practice_guidance").strip()
    summary = str(payload.get("summary") or answer).strip()
    body = str(payload.get("body") or f"{answer} {practical_note}").strip()
    citation_label = str(payload.get("citation_label") or KB_SOURCE).strip()
    effective_date = str(payload.get("effective_date") or "").strip() or None
    source_url = str(payload.get("source_url") or "").strip()
    trust_score = float(payload.get("trust_score") or 0.0)
    related_topics = _clean_list(payload.get("related_topics"))
    qa_pairs = _clean_qa_pairs(payload.get("qa_pairs"))
    examples = _clean_examples(payload.get("examples"))
    prohibited_advice_flags = _clean_list(payload.get("prohibited_advice_flags"))
    aliases = _clean_list(payload.get("aliases"))
    escalation_targets = _clean_list(payload.get("escalation_targets"))
    source_refs = _clean_list(payload.get("source_refs"))

    if not all([topic, subtopic, question, answer, practical_note, title, category, layer, jurisdiction, source_type, authority_level, summary, body, citation_label, source_url]) or not tags:
        raise RuntimeError(f"Knowledge base entry {identifier} contains empty required values.")

    normalized_qa_pairs = tuple(
        _normalize_text(f"{item['question']} {item['answer']}")
        for item in qa_pairs
    )
    normalized_examples = tuple(
        _normalize_text(f"{item['label']} {item['text']}")
        for item in examples
    )
    normalized_aliases = tuple(_normalize_text(item) for item in aliases)
    normalized_related_topics = tuple(_normalize_text(item) for item in related_topics)
    normalized_escalation_targets = tuple(_normalize_text(item) for item in escalation_targets)
    normalized_tags = tuple(_normalize_text(item) for item in tags)
    normalized_search_text = " ".join(
        filter(
            None,
            [
                _normalize_text(topic),
                _normalize_text(subtopic),
                _normalize_text(question),
                _normalize_text(answer),
                _normalize_text(practical_note),
                _normalize_text(title),
                _normalize_text(category),
                _normalize_text(layer),
                _normalize_text(summary),
                _normalize_text(body),
                _normalize_join(tags),
                _normalize_join(related_topics),
                _normalize_join(aliases),
                " ".join(normalized_qa_pairs),
                " ".join(normalized_examples),
                _normalize_join(escalation_targets),
            ],
        )
    )

    return CaliforniaRealEstateKbEntry(
        id=identifier,
        topic=topic,
        subtopic=subtopic,
        question=question,
        answer=answer,
        practical_note=practical_note,
        tags=tags,
        source=KB_SOURCE,
        title=title,
        category=category,
        layer=layer,
        jurisdiction=jurisdiction,
        source_type=source_type,
        authority_level=authority_level,
        summary=summary,
        body=body,
        citation_label=citation_label,
        effective_date=effective_date,
        source_url=source_url,
        trust_score=trust_score,
        related_topics=related_topics,
        qa_pairs=qa_pairs,
        examples=examples,
        prohibited_advice_flags=prohibited_advice_flags,
        aliases=aliases,
        escalation_targets=escalation_targets,
        source_refs=source_refs,
        normalized_topic=_normalize_text(topic),
        normalized_subtopic=_normalize_text(subtopic),
        normalized_question=_normalize_text(question),
        normalized_answer=_normalize_text(answer),
        normalized_practical_note=_normalize_text(practical_note),
        normalized_title=_normalize_text(title),
        normalized_category=_normalize_text(category),
        normalized_layer=_normalize_text(layer),
        normalized_summary=_normalize_text(summary),
        normalized_body=_normalize_text(body),
        normalized_tags=normalized_tags,
        normalized_related_topics=normalized_related_topics,
        normalized_aliases=normalized_aliases,
        normalized_qa_pairs=normalized_qa_pairs,
        normalized_examples=normalized_examples,
        normalized_escalation_targets=normalized_escalation_targets,
        normalized_search_text=normalized_search_text,
    )


@lru_cache(maxsize=1)
def load_ca_real_estate_kb() -> tuple[CaliforniaRealEstateKbEntry, ...]:
    return tuple(_validate_raw_entry(index, payload) for index, payload in enumerate(_load_raw_entries()))


@lru_cache(maxsize=1)
def _kb_index() -> dict[str, CaliforniaRealEstateKbEntry]:
    return {entry.id: entry for entry in load_ca_real_estate_kb()}


def get_ca_real_estate_kb_entry(entry_id: str) -> CaliforniaRealEstateKbEntry | None:
    return _kb_index().get(entry_id)


def _match_question_style(query: str, question: str) -> float:
    query_tokens = _tokenize(query, keep_stopwords=True)
    question_tokens = _tokenize(question, keep_stopwords=True)
    if not query_tokens or not question_tokens:
        return 0.0
    query_word = query_tokens[0]
    question_word = question_tokens[0]
    if query_word in _QUESTION_WORDS and question_word in _QUESTION_WORDS:
        if query_word == question_word:
            return 6.0
        return -1.5
    return 0.0


def _build_query_profile(query: str) -> QueryProfile:
    normalized = _normalize_text(query)
    query_terms = tuple(dict.fromkeys(_tokenize(query)))
    needs_scenario = any(
        phrase in normalized
        for phrase in (
            "what should i do",
            "how should i",
            "can i say",
            "how do i respond",
            "seller wants",
            "buyer asks",
            "if my seller",
            "if my buyer",
        )
    )
    needs_workflow = any(
        phrase in normalized
        for phrase in (
            "what should i do",
            "what do i do next",
            "workflow",
            "process",
            "steps",
            "timeline",
            "open house",
            "closing process",
            "escrow process",
            "consultation",
        )
    )
    needs_law = any(
        phrase in normalized
        for phrase in (
            "do i need to",
            "must",
            "required",
            "under california law",
            "legal",
            "disclose",
            "dual agency",
            "fiduciary",
            "trust fund",
            "material fact",
        )
    )
    needs_compliance = any(
        phrase in normalized
        for phrase in (
            "can i say",
            "fair housing",
            "steering",
            "advertis",
            "hide",
            "conceal",
            "protected class",
            "schools",
            "neighborhood",
            "good for families",
            "crime",
            "not sure whether something needs to be disclosed",
            "not sure whether",
        )
    )
    needs_client_education = any(
        phrase in normalized
        for phrase in (
            "explain",
            "simply",
            "plain english",
            "what is",
            "difference between",
            "basics",
        )
    )

    if needs_scenario:
        intent: Literal["law/regulation", "ethics/compliance", "workflow", "client_education", "scenario"] = "scenario"
    elif needs_law:
        intent = "law/regulation"
    elif needs_compliance:
        intent = "ethics/compliance"
    elif needs_workflow:
        intent = "workflow"
    else:
        intent = "client_education"

    return QueryProfile(
        normalized_query=normalized,
        query_terms=query_terms,
        intent=intent,
        needs_law=needs_law,
        needs_compliance=needs_compliance,
        needs_workflow=needs_workflow,
        needs_client_education=needs_client_education,
        needs_scenario=needs_scenario,
    )


def _intent_weight(entry: CaliforniaRealEstateKbEntry, profile: QueryProfile) -> float:
    score = _LAYER_WEIGHTS.get(profile.intent, {}).get(entry.layer, 0.0)
    if profile.needs_law and entry.authority_level in {"statute", "official_guidance"}:
        score += _AUTHORITY_WEIGHTS.get(entry.authority_level, 0.0)
    elif profile.needs_compliance and entry.authority_level in {"statute", "official_guidance", "federal_guidance"}:
        score += _AUTHORITY_WEIGHTS.get(entry.authority_level, 0.0) - 2.0
    elif profile.needs_client_education:
        score += min(_AUTHORITY_WEIGHTS.get(entry.authority_level, 0.0), 6.0)
    else:
        score += min(_AUTHORITY_WEIGHTS.get(entry.authority_level, 0.0), 8.0)
    score += _SOURCE_TYPE_WEIGHTS.get(entry.source_type, 0.0)
    if entry.jurisdiction.upper() == "CA":
        score += 4.0
    score += min(entry.trust_score * 6.0, 6.0)
    return score


def _score_entry(entry: CaliforniaRealEstateKbEntry, query: str, profile: QueryProfile) -> tuple[float, tuple[str, ...], str]:
    normalized_query = profile.normalized_query
    query_terms = profile.query_terms
    if not normalized_query or not query_terms:
        return 0.0, tuple(), ""

    score = 0.0
    reasons: list[str] = []
    matched_terms: set[str] = set()

    field_values = {
        "topic": entry.normalized_topic,
        "subtopic": entry.normalized_subtopic,
        "title": entry.normalized_title,
        "category": entry.normalized_category,
        "layer": entry.normalized_layer,
        "question": entry.normalized_question,
        "answer": entry.normalized_answer,
        "practical_note": entry.normalized_practical_note,
        "summary": entry.normalized_summary,
        "body": entry.normalized_body,
        "tags": " ".join(entry.normalized_tags),
        "aliases": " ".join(entry.normalized_aliases),
        "related_topics": " ".join(entry.normalized_related_topics),
        "qa_pairs": " ".join(entry.normalized_qa_pairs),
        "examples": " ".join(entry.normalized_examples),
        "escalation_targets": " ".join(entry.normalized_escalation_targets),
    }
    field_weights = {
        "topic": 10.0,
        "subtopic": 16.0,
        "title": 12.0,
        "category": 5.0,
        "layer": 5.0,
        "question": 18.0,
        "answer": 8.0,
        "practical_note": 7.0,
        "summary": 12.0,
        "body": 8.0,
        "tags": 12.0,
        "aliases": 16.0,
        "related_topics": 6.0,
        "qa_pairs": 12.0,
        "examples": 8.0,
        "escalation_targets": 6.0,
    }
    phrase_boosts = {
        "topic": 16.0,
        "subtopic": 30.0,
        "title": 24.0,
        "category": 10.0,
        "layer": 8.0,
        "question": 42.0,
        "answer": 16.0,
        "practical_note": 12.0,
        "summary": 24.0,
        "body": 14.0,
        "tags": 24.0,
        "aliases": 36.0,
        "related_topics": 10.0,
        "qa_pairs": 28.0,
        "examples": 18.0,
        "escalation_targets": 16.0,
    }

    for field_name, field_value in field_values.items():
        if not field_value:
            continue
        if normalized_query in field_value:
            score += phrase_boosts[field_name]
            reasons.append(f"{field_name.replace('_', ' ')} phrase match")
        field_term_hits = [term for term in query_terms if term in field_value]
        if field_term_hits:
            matched_terms.update(field_term_hits)
            score += field_weights[field_name] * len(field_term_hits)
            if field_name in {"topic", "subtopic", "title"}:
                reasons.append(f"matched {field_name}")
            elif field_name == "aliases":
                reasons.append("matched alias")
            elif field_name == "tags":
                reasons.append(f"matched tags: {', '.join(field_term_hits[:3])}")

    for alias in entry.normalized_aliases:
        if alias and (normalized_query == alias or normalized_query.startswith(alias) or alias.startswith(normalized_query)):
            score += 18.0
            reasons.append("exact alias alignment")
            break

    score += _match_question_style(query, entry.question)
    score += _intent_weight(entry, profile)

    if profile.needs_compliance and entry.layer in {"law", "compliance_risk", "ethics"}:
        score += 6.0
    if profile.needs_workflow and entry.layer == "workflow":
        score += 6.0
    if profile.needs_scenario and entry.layer == "scenario":
        score += 6.0
    if profile.needs_client_education and entry.layer in {"client_education", "faq"}:
        score += 5.0

    if matched_terms:
        coverage = len(matched_terms) / max(len(query_terms), 1)
        score += coverage * 18.0

    if query_terms and all(term in entry.normalized_search_text for term in query_terms[: min(4, len(query_terms))]):
        score += 4.0

    if entry.escalation_targets and any(target in normalized_query for target in entry.normalized_escalation_targets):
        score += 8.0
    if any(phrase in normalized_query for phrase in ("not sure", "unclear", "uncertain")) and entry.subtopic in {
        "Broker Escalation",
        "Legal Advice Boundary",
    }:
        score += 70.0
        reasons.append("uncertainty escalation fit")
    if any(phrase in normalized_query for phrase in ("attorney", "cpa", "title officer", "escrow officer")) and entry.subtopic in {
        "Specialist Referral Guidance",
        "Legal Advice Boundary",
    }:
        score += 18.0
        reasons.append("specialist referral fit")

    if score <= 0:
        return 0.0, tuple(), ""

    snippet = entry.summary or entry.answer
    if len(snippet) > 240:
        snippet = f"{snippet[:237].rstrip()}..."

    unique_reasons: list[str] = []
    for reason in reasons:
        if reason not in unique_reasons:
            unique_reasons.append(reason)

    return score, tuple(unique_reasons[:5]), snippet


def search_ca_real_estate_kb(query: str, top_k: int = 5) -> list[CaliforniaRealEstateKbMatch]:
    profile = _build_query_profile(query)
    deduped_matches: dict[tuple[str, str], CaliforniaRealEstateKbMatch] = {}
    query_terms = tuple(dict.fromkeys(_tokenize(query)))
    for entry in load_ca_real_estate_kb():
        score, reasons, snippet = _score_entry(entry, query, profile)
        if score <= 0:
            continue
        matched_terms = tuple(sorted(set(query_terms).intersection(set(_tokenize(entry.normalized_search_text)))))
        match = CaliforniaRealEstateKbMatch(
            entry=entry,
            score=round(score, 3),
            snippet=snippet,
            match_reasons=reasons,
            matched_terms=matched_terms,
            query_term_count=len(query_terms),
        )
        key = (entry.topic, entry.subtopic)
        prior = deduped_matches.get(key)
        if prior is None or match.score > prior.score:
            deduped_matches[key] = match

    scored_matches = list(deduped_matches.values())
    scored_matches.sort(
        key=lambda match: (
            -match.score,
            -match.entry.trust_score,
            -_AUTHORITY_WEIGHTS.get(match.entry.authority_level, 0.0),
            match.entry.topic,
            match.entry.subtopic,
            match.entry.id,
        )
    )
    return scored_matches[: max(1, min(top_k, 10))]


def _answer_mode(query: str) -> Literal["practical", "exam", "client"]:
    normalized = query.lower()
    if "exam" in normalized or "dre" in normalized or "license test" in normalized:
        return "exam"
    if "client" in normalized or "simple" in normalized or "plain english" in normalized or "simply" in normalized:
        return "client"
    return "practical"


def kb_answer_requires_disclaimer(matches: list[CaliforniaRealEstateKbMatch]) -> bool:
    if not matches:
        return False
    for match in matches[:3]:
        if match.entry.topic in _DISCLAIMER_TOPICS:
            return True
        if match.entry.layer in {"law", "ethics", "compliance_risk", "scenario"}:
            return True
        if match.entry.authority_level in {"statute", "official_guidance"} and match.entry.topic != "Financing and Mortgages":
            return True
    return False


def build_grounded_ca_real_estate_answer(query: str, matches: list[CaliforniaRealEstateKbMatch]) -> str:
    if not matches:
        return (
            "I couldn't find a confident match for that in the current California real estate knowledge base. "
            "If you want, I can help narrow the question to a topic like agency, disclosures, escrow, title, financing, or licensing."
        )

    mode = _answer_mode(query)
    primary = matches[0].entry
    summary = primary.answer
    if mode == "client" and primary.answer:
        summary = f"Simply put, {primary.answer}"

    what_matters = [primary.practical_note]
    if primary.citation_label:
        what_matters.append(f"Authority: {primary.citation_label}")
    if primary.escalation_targets:
        what_matters.append(f"Escalate when needed to: {', '.join(primary.escalation_targets)}")

    grounding_lines = [
        f"Grounded in {match.entry.topic} / {match.entry.subtopic} ({match.entry.citation_label})"
        for match in matches[:2]
    ]

    answer = format_operator_response(
        summary=summary,
        what_matters=what_matters,
        next_steps=[],
    )
    if grounding_lines:
        answer = f"{answer}\n\nKnowledge base grounding:\n" + "\n".join(
            f"- {line.removeprefix('Grounded in ')}" for line in grounding_lines
        )
    if kb_answer_requires_disclaimer(matches):
        answer = f"{answer}\n\n{LEGAL_INFORMATIONAL_DISCLAIMER}"
    return answer


def serialize_ca_real_estate_kb_match(match: CaliforniaRealEstateKbMatch) -> dict[str, object]:
    return {
        "id": match.entry.id,
        "score": match.score,
        "term_coverage": round(match.term_coverage, 3),
        "topic": match.entry.topic,
        "subtopic": match.entry.subtopic,
        "title": match.entry.title,
        "category": match.entry.category,
        "layer": match.entry.layer,
        "jurisdiction": match.entry.jurisdiction,
        "source_type": match.entry.source_type,
        "authority_level": match.entry.authority_level,
        "question": match.entry.question,
        "answer": match.entry.answer,
        "summary": match.entry.summary,
        "body": match.entry.body,
        "practical_note": match.entry.practical_note,
        "citation_label": match.entry.citation_label,
        "effective_date": match.entry.effective_date,
        "source_url": match.entry.source_url,
        "trust_score": match.entry.trust_score,
        "related_topics": list(match.entry.related_topics),
        "qa_pairs": list(match.entry.qa_pairs),
        "examples": list(match.entry.examples),
        "prohibited_advice_flags": list(match.entry.prohibited_advice_flags),
        "aliases": list(match.entry.aliases),
        "escalation_targets": list(match.entry.escalation_targets),
        "tags": list(match.entry.tags),
        "snippet": match.snippet,
        "match_reasons": list(match.match_reasons),
        "matched_terms": list(match.matched_terms),
    }


def kb_match_needs_web_fallback(query: str, matches: list[CaliforniaRealEstateKbMatch]) -> bool:
    if not matches:
        return True
    profile = _build_query_profile(query)
    top_match = matches[0]
    high_signal_reason = any(
        reason in {"question phrase match", "answer phrase match", "subtopic phrase match", "aliases phrase match", "exact alias alignment"}
        for reason in top_match.match_reasons
    )
    if high_signal_reason and top_match.term_coverage >= 0.3:
        return False
    if top_match.term_coverage >= 0.55:
        return False
    if profile.needs_law or profile.needs_compliance:
        if top_match.entry.layer in {"law", "ethics", "compliance_risk", "scenario"} and top_match.term_coverage >= 0.28:
            return False
        if top_match.entry.authority_level in {"statute", "official_guidance"} and top_match.term_coverage >= 0.24:
            return False
    if profile.needs_workflow and top_match.entry.layer in {"workflow", "scenario"} and top_match.term_coverage >= 0.24:
        return False
    meaningful_terms = [term for term in profile.query_terms if len(term) >= 4]
    if len(meaningful_terms) >= 4 and top_match.term_coverage < 0.34:
        return True
    return top_match.term_coverage < 0.22
