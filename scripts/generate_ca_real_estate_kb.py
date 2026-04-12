from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "backend" / "data"
AUTHORING_DIR = DATA_DIR / "ca_real_estate_kb"
RECORDS_DIR = AUTHORING_DIR / "records"
OUTPUT_PATH = DATA_DIR / "ca_real_estate_knowledge_base.json"
SOURCE = "starter_kb_internal"

RECORD_FILES = (
    "compliance.json",
    "workflows.json",
    "client_education.json",
    "scenarios.json",
)

REQUIRED_RECORD_FIELDS = {
    "title",
    "topic",
    "subtopic",
    "category",
    "layer",
    "question",
    "answer",
    "practical_note",
    "summary",
    "body",
    "tags",
    "source_refs",
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_sources() -> dict[str, dict[str, Any]]:
    raw = _load_json(AUTHORING_DIR / "sources.json")
    if not isinstance(raw, list):
        raise ValueError("sources.json must contain a list.")
    sources: dict[str, dict[str, Any]] = {}
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Each source must be an object.")
        source_id = str(item.get("id") or "").strip()
        if not source_id:
            raise ValueError("Each source requires an id.")
        sources[source_id] = item
    return sources


def load_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for filename in RECORD_FILES:
        payload = _load_json(RECORDS_DIR / filename)
        if not isinstance(payload, list):
            raise ValueError(f"{filename} must contain a list.")
        for item in payload:
            if not isinstance(item, dict):
                raise ValueError(f"{filename} contains a non-object record.")
            item["_authoring_file"] = filename
            records.append(item)
    return records


def _clean_str(value: Any) -> str:
    return str(value or "").strip()


def _clean_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    cleaned: list[str] = []
    for value in values:
        item = _clean_str(value)
        if item and item not in cleaned:
            cleaned.append(item)
    return cleaned


def _clean_qa_pairs(values: Any) -> list[dict[str, str]]:
    if not isinstance(values, list):
        return []
    pairs: list[dict[str, str]] = []
    for item in values:
        if not isinstance(item, dict):
            continue
        question = _clean_str(item.get("question") or item.get("q"))
        answer = _clean_str(item.get("answer") or item.get("a"))
        if question and answer:
            pairs.append({"question": question, "answer": answer})
    return pairs


def _clean_examples(values: Any) -> list[dict[str, str]]:
    if not isinstance(values, list):
        return []
    examples: list[dict[str, str]] = []
    for item in values:
        if isinstance(item, dict):
            label = _clean_str(item.get("label") or item.get("kind"))
            text = _clean_str(item.get("text"))
            if label and text:
                examples.append({"label": label, "text": text})
    return examples


def _primary_source(record: dict[str, Any], sources: dict[str, dict[str, Any]]) -> dict[str, Any]:
    source_refs = _clean_list(record.get("source_refs"))
    if not source_refs:
        raise ValueError(f"Record {record.get('title')!r} must include source_refs.")
    resolved: list[dict[str, Any]] = []
    for source_id in source_refs:
        if source_id not in sources:
            raise ValueError(f"Unknown source_ref {source_id!r} on record {record.get('title')!r}.")
        resolved.append(sources[source_id])
    resolved.sort(key=lambda item: (-float(item.get("trust_score", 0.0)), str(item.get("label") or "")))
    return resolved[0]


def _citation_label(record: dict[str, Any], sources: dict[str, dict[str, Any]]) -> str:
    explicit = _clean_str(record.get("citation_label"))
    if explicit:
        return explicit
    labels = [_clean_str(sources[source_id]["label"]) for source_id in _clean_list(record.get("source_refs"))]
    return "; ".join(item for item in labels if item)


def _source_url(record: dict[str, Any], sources: dict[str, dict[str, Any]]) -> str:
    explicit = _clean_str(record.get("source_url"))
    if explicit:
        return explicit
    for source_id in _clean_list(record.get("source_refs")):
        url = _clean_str(sources[source_id].get("url"))
        if url:
            return url
    return ""


def _validate_record(record: dict[str, Any], sources: dict[str, dict[str, Any]]) -> dict[str, Any]:
    missing = sorted(REQUIRED_RECORD_FIELDS - set(record))
    if missing:
        raise ValueError(f"Record {record.get('title')!r} is missing required fields: {missing}")

    title = _clean_str(record.get("title"))
    if not title:
        raise ValueError("Each record must have a non-empty title.")

    topic = _clean_str(record.get("topic"))
    subtopic = _clean_str(record.get("subtopic"))
    category = _clean_str(record.get("category"))
    layer = _clean_str(record.get("layer"))
    question = _clean_str(record.get("question"))
    answer = _clean_str(record.get("answer"))
    practical_note = _clean_str(record.get("practical_note"))
    summary = _clean_str(record.get("summary"))
    body = _clean_str(record.get("body"))
    tags = _clean_list(record.get("tags"))
    aliases = _clean_list(record.get("aliases"))
    related_topics = _clean_list(record.get("related_topics"))
    prohibited_advice_flags = _clean_list(record.get("prohibited_advice_flags"))
    escalation_targets = _clean_list(record.get("escalation_targets"))
    qa_pairs = _clean_qa_pairs(record.get("qa_pairs"))
    examples = _clean_examples(record.get("examples"))
    effective_date = _clean_str(record.get("effective_date"))

    if not all([topic, subtopic, category, layer, question, answer, practical_note, summary, body]):
        raise ValueError(f"Record {title!r} contains empty required content fields.")
    if not (3 <= len(tags) <= 8):
        raise ValueError(f"Record {title!r} must include between 3 and 8 tags.")

    source_refs = _clean_list(record.get("source_refs"))
    if not source_refs:
        raise ValueError(f"Record {title!r} must include at least one source_ref.")
    for source_ref in source_refs:
        if source_ref not in sources:
            raise ValueError(f"Record {title!r} references unknown source {source_ref!r}.")

    primary_source = _primary_source(record, sources)
    source_type = _clean_str(record.get("source_type") or primary_source.get("source_type"))
    authority_level = _clean_str(record.get("authority_level") or primary_source.get("authority_level"))
    jurisdiction = _clean_str(record.get("jurisdiction") or primary_source.get("jurisdiction") or "CA")
    trust_score = float(record.get("trust_score") or primary_source.get("trust_score") or 0.0)

    if not source_type or not authority_level or not jurisdiction:
        raise ValueError(f"Record {title!r} must resolve source_type, authority_level, and jurisdiction.")
    if trust_score <= 0:
        raise ValueError(f"Record {title!r} must resolve a positive trust_score.")

    return {
        "title": title,
        "topic": topic,
        "subtopic": subtopic,
        "category": category,
        "layer": layer,
        "jurisdiction": jurisdiction,
        "source_type": source_type,
        "authority_level": authority_level,
        "summary": summary,
        "body": body,
        "question": question,
        "answer": answer,
        "practical_note": practical_note,
        "tags": tags,
        "source": SOURCE,
        "citation_label": _citation_label(record, sources),
        "effective_date": effective_date or None,
        "source_url": _source_url(record, sources),
        "trust_score": round(trust_score, 3),
        "related_topics": related_topics,
        "qa_pairs": qa_pairs,
        "examples": examples,
        "prohibited_advice_flags": prohibited_advice_flags,
        "aliases": aliases,
        "escalation_targets": escalation_targets,
        "source_refs": source_refs,
    }


def build_entries(records: list[dict[str, Any]], sources: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    validated = [_validate_record(record, sources) for record in records]
    entries: list[dict[str, Any]] = []
    for index, record in enumerate(validated, start=1):
        entries.append(
            {
                "id": f"ca_re_{index:04d}",
                **record,
            }
        )
    return entries


def main() -> None:
    sources = load_sources()
    records = load_records()
    entries = build_entries(records, sources)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(entries)} entries to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
