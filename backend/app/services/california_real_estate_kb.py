from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.services.assistant_operator_policy import LEGAL_INFORMATIONAL_DISCLAIMER, format_operator_response


KB_SOURCE = "starter_kb_internal"
KB_ENTRY_COUNT = 500
KB_PATH = Path(__file__).resolve().parents[2] / "data" / "ca_real_estate_knowledge_base.json"
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:/[a-z0-9]+)?")
_QUESTION_WORDS = ("what", "why", "when", "how", "who", "can", "does", "do")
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
}
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "at",
    "by",
    "can",
    "does",
    "do",
    "for",
    "how",
    "in",
    "is",
    "of",
    "on",
    "the",
    "to",
    "what",
    "when",
    "why",
    "with",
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
    normalized_topic: str
    normalized_subtopic: str
    normalized_question: str
    normalized_answer: str
    normalized_practical_note: str
    normalized_tags: tuple[str, ...]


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


def _normalize_text(value: str) -> str:
    lowered = value.lower()
    expanded = lowered
    for term, expansion in _TERM_EXPANSIONS.items():
        expanded = re.sub(rf"\b{re.escape(term)}\b", expansion, expanded)
    expanded = re.sub(r"[^a-z0-9/]+", " ", expanded)
    return re.sub(r"\s+", " ", expanded).strip()


def _tokenize(value: str, *, keep_stopwords: bool = False) -> list[str]:
    tokens = _TOKEN_PATTERN.findall(_normalize_text(value))
    if keep_stopwords:
        return tokens
    return [token for token in tokens if token not in _STOPWORDS]


def _load_raw_entries() -> list[dict[str, object]]:
    if not KB_PATH.exists():
        raise RuntimeError(f"California real estate knowledge base file is missing: {KB_PATH}")
    raw = json.loads(KB_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise RuntimeError("California real estate knowledge base must be a JSON array.")
    if len(raw) != KB_ENTRY_COUNT:
        raise RuntimeError(
            f"California real estate knowledge base must contain exactly {KB_ENTRY_COUNT} entries; found {len(raw)}."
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

    if not all([topic, subtopic, question, answer, practical_note]) or not tags:
        raise RuntimeError(f"Knowledge base entry {identifier} contains empty required values.")

    return CaliforniaRealEstateKbEntry(
        id=identifier,
        topic=topic,
        subtopic=subtopic,
        question=question,
        answer=answer,
        practical_note=practical_note,
        tags=tags,
        source=KB_SOURCE,
        normalized_topic=_normalize_text(topic),
        normalized_subtopic=_normalize_text(subtopic),
        normalized_question=_normalize_text(question),
        normalized_answer=_normalize_text(answer),
        normalized_practical_note=_normalize_text(practical_note),
        normalized_tags=tuple(_normalize_text(item) for item in tags),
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
        return -2.5
    return 0.0


def _score_entry(entry: CaliforniaRealEstateKbEntry, query: str) -> tuple[float, tuple[str, ...], str]:
    normalized_query = _normalize_text(query)
    query_terms = tuple(dict.fromkeys(_tokenize(query)))
    if not normalized_query or not query_terms:
        return 0.0, tuple(), ""

    score = 0.0
    reasons: list[str] = []
    matched_terms: set[str] = set()

    field_values = {
        "topic": entry.normalized_topic,
        "subtopic": entry.normalized_subtopic,
        "question": entry.normalized_question,
        "answer": entry.normalized_answer,
        "practical_note": entry.normalized_practical_note,
        "tags": " ".join(entry.normalized_tags),
    }
    field_weights = {
        "topic": 10.0,
        "subtopic": 14.0,
        "question": 18.0,
        "answer": 8.0,
        "practical_note": 6.0,
        "tags": 12.0,
    }

    for field_name, field_value in field_values.items():
        if normalized_query and normalized_query in field_value:
            phrase_boost = {
                "topic": 18.0,
                "subtopic": 28.0,
                "question": 40.0,
                "answer": 14.0,
                "practical_note": 10.0,
                "tags": 24.0,
            }[field_name]
            score += phrase_boost
            reasons.append(f"{field_name.replace('_', ' ')} phrase match")

        field_term_hits = [term for term in query_terms if term in field_value]
        if field_term_hits:
            matched_terms.update(field_term_hits)
            score += field_weights[field_name] * len(field_term_hits)
            if field_name == "tags":
                reasons.append(f"matched tags: {', '.join(field_term_hits[:3])}")
            elif field_name in {"topic", "subtopic"}:
                reasons.append(f"matched {field_name}")

    score += _match_question_style(query, entry.question)

    if matched_terms:
        coverage = len(matched_terms) / max(len(query_terms), 1)
        score += coverage * 18.0

    if entry.normalized_question.startswith("what is") and normalized_query.startswith("what is"):
        score += 3.0

    if score <= 0:
        return 0.0, tuple(), ""

    snippet = entry.answer
    if len(snippet) > 240:
        snippet = f"{snippet[:237].rstrip()}..."

    unique_reasons: list[str] = []
    for reason in reasons:
        if reason not in unique_reasons:
            unique_reasons.append(reason)

    return score, tuple(unique_reasons[:4]), snippet


def search_ca_real_estate_kb(query: str, top_k: int = 5) -> list[CaliforniaRealEstateKbMatch]:
    scored_matches: list[CaliforniaRealEstateKbMatch] = []
    for entry in load_ca_real_estate_kb():
        score, reasons, snippet = _score_entry(entry, query)
        if score <= 0:
            continue
        scored_matches.append(
            CaliforniaRealEstateKbMatch(
                entry=entry,
                score=round(score, 3),
                snippet=snippet,
                match_reasons=reasons,
                matched_terms=tuple(sorted(set(_tokenize(query)).intersection(_tokenize(entry.question + " " + entry.answer + " " + entry.subtopic + " " + entry.topic + " " + " ".join(entry.tags))))),
                query_term_count=len(tuple(dict.fromkeys(_tokenize(query)))),
            )
        )

    scored_matches.sort(
        key=lambda match: (
            -match.score,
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
        tag_blob = " ".join(match.entry.normalized_tags)
        if any(term in tag_blob for term in ("dre", "disclosure", "agency", "fair housing", "licensing", "escrow", "title", "contract")):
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
    lines: list[str] = []

    if mode == "exam":
        lines.append(primary.answer)
        lines.append(f"Exam angle: {primary.practical_note}")
    elif mode == "client":
        lines.append(f"Simply put, {primary.answer[0].lower() + primary.answer[1:] if primary.answer else primary.answer}")
        lines.append(primary.practical_note)
    else:
        lines.append(primary.answer)
        lines.append(primary.practical_note)

    grounding_lines = []
    for match in matches[:2]:
        grounding_lines.append(
            f"- {match.entry.topic} / {match.entry.subtopic}: {match.entry.question}"
        )
    if grounding_lines:
        lines.append("Knowledge base grounding:")
        lines.extend(grounding_lines)

    answer = format_operator_response(
        summary=lines[0],
        what_matters=[lines[1]] + ([f"Grounded in {line[2:]}" for line in grounding_lines] if grounding_lines else []),
        next_steps=[],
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
        "question": match.entry.question,
        "answer": match.entry.answer,
        "practical_note": match.entry.practical_note,
        "tags": list(match.entry.tags),
        "snippet": match.snippet,
        "match_reasons": list(match.match_reasons),
        "matched_terms": list(match.matched_terms),
    }


def kb_match_needs_web_fallback(query: str, matches: list[CaliforniaRealEstateKbMatch]) -> bool:
    if not matches:
        return True
    query_terms = _tokenize(query)
    if not query_terms:
        return False
    top_match = matches[0]
    high_signal_reason = any(
        reason in {"question phrase match", "answer phrase match", "subtopic phrase match"}
        for reason in top_match.match_reasons
    )
    if top_match.term_coverage >= 0.55:
        return False
    if high_signal_reason and top_match.term_coverage >= 0.35:
        return False
    meaningful_terms = [term for term in query_terms if len(term) >= 4]
    if len(meaningful_terms) >= 4 and top_match.term_coverage < 0.34:
        return True
    return top_match.term_coverage < 0.25
