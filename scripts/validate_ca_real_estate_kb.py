from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "backend" / "data" / "ca_real_estate_knowledge_base.json"
REQUIRED_FIELDS = {
    "id",
    "topic",
    "subtopic",
    "question",
    "answer",
    "practical_note",
    "tags",
    "source",
    "title",
    "category",
    "layer",
    "jurisdiction",
    "source_type",
    "authority_level",
    "summary",
    "body",
    "citation_label",
    "source_url",
    "trust_score",
    "related_topics",
    "qa_pairs",
    "examples",
    "prohibited_advice_flags",
    "aliases",
    "escalation_targets",
}
REQUIRED_TOPICS = {
    "Agency",
    "Disclosures",
    "Contracts",
    "Escrow and Closing",
    "Title, Deeds, and Ownership",
    "Financing and Mortgages",
    "Licensing and Regulation",
    "Ethics, Fair Housing, and Advertising",
}
REQUIRED_LAYERS = {"law", "ethics", "workflow", "faq", "scenario", "compliance_risk", "client_education"}


def main() -> None:
    raw = DATA_PATH.read_text(encoding="utf-8")
    data = json.loads(raw)

    if not isinstance(data, list):
        raise ValueError("Knowledge base must be a JSON array.")
    if len(data) < 40:
        raise ValueError(f"Expected at least 40 entries, found {len(data)}.")

    expected_ids = [f"ca_re_{index:04d}" for index in range(1, len(data) + 1)]
    actual_ids = [entry.get("id") for entry in data]
    if actual_ids != expected_ids:
        raise ValueError("Entry ids are not unique and sequential from ca_re_0001 through the final record.")

    seen_questions: Counter[str] = Counter()
    topic_counts: Counter[str] = Counter()
    layer_counts: Counter[str] = Counter()
    concept_counts: Counter[tuple[str, str]] = Counter()

    for index, entry in enumerate(data, start=1):
        missing = REQUIRED_FIELDS - set(entry)
        if missing:
            raise ValueError(f"Entry {index} is missing required fields: {sorted(missing)}")

        for field in (
            "id",
            "topic",
            "subtopic",
            "question",
            "answer",
            "practical_note",
            "source",
            "title",
            "category",
            "layer",
            "jurisdiction",
            "source_type",
            "authority_level",
            "summary",
            "body",
            "citation_label",
            "source_url",
        ):
            value = entry[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Entry {index} has an empty or invalid '{field}' value.")

        tags = entry["tags"]
        if not isinstance(tags, list) or not (3 <= len(tags) <= 8):
            raise ValueError(f"Entry {index} must have between 3 and 8 tags.")
        if any(not isinstance(tag, str) or not tag.strip() for tag in tags):
            raise ValueError(f"Entry {index} has invalid tags.")

        if entry["source"] != "starter_kb_internal":
            raise ValueError(f"Entry {index} has unexpected source '{entry['source']}'.")
        if not isinstance(entry["trust_score"], (float, int)) or float(entry["trust_score"]) <= 0:
            raise ValueError(f"Entry {index} must have a positive trust_score.")

        for field in ("related_topics", "qa_pairs", "examples", "prohibited_advice_flags", "aliases", "escalation_targets"):
            if not isinstance(entry[field], list):
                raise ValueError(f"Entry {index} must use a list for '{field}'.")

        seen_questions[entry["question"]] += 1
        topic_counts[entry["topic"]] += 1
        layer_counts[entry["layer"]] += 1
        concept_counts[(entry["topic"], entry["subtopic"])] += 1

    duplicates = [question for question, count in seen_questions.items() if count > 1]
    if duplicates:
        raise ValueError(f"Found duplicate questions, for example: {duplicates[:3]}")

    duplicate_concepts = [f"{topic} / {subtopic}" for (topic, subtopic), count in concept_counts.items() if count > 1]
    if duplicate_concepts:
        raise ValueError(f"Found duplicate concept chunks, for example: {duplicate_concepts[:3]}")

    missing_topics = REQUIRED_TOPICS - set(topic_counts)
    if missing_topics:
        raise ValueError(f"Missing required topic coverage: {sorted(missing_topics)}")

    missing_layers = REQUIRED_LAYERS - set(layer_counts)
    if missing_layers:
        raise ValueError(f"Missing required layer coverage: {sorted(missing_layers)}")

    print(f"Validated {len(data)} entries in {DATA_PATH}")
    print("Topic counts:")
    for topic, count in topic_counts.items():
        print(f"  - {topic}: {count}")
    print("Layer counts:")
    for layer, count in layer_counts.items():
        print(f"  - {layer}: {count}")


if __name__ == "__main__":
    main()
