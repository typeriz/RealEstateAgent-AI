from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "backend" / "data" / "ca_real_estate_knowledge_base.json"
REQUIRED_FIELDS = {"id", "topic", "subtopic", "question", "answer", "practical_note", "tags", "source"}


def main() -> None:
    raw = DATA_PATH.read_text(encoding="utf-8")
    data = json.loads(raw)

    if not isinstance(data, list):
        raise ValueError("Knowledge base must be a JSON array.")
    if len(data) != 500:
        raise ValueError(f"Expected 500 entries, found {len(data)}.")

    expected_ids = [f"ca_re_{index:04d}" for index in range(1, 501)]
    actual_ids = [entry.get("id") for entry in data]
    if actual_ids != expected_ids:
        raise ValueError("Entry ids are not unique and sequential from ca_re_0001 to ca_re_0500.")

    seen_questions: Counter[str] = Counter()
    topic_counts: Counter[str] = Counter()

    for index, entry in enumerate(data, start=1):
        missing = REQUIRED_FIELDS - set(entry)
        if missing:
            raise ValueError(f"Entry {index} is missing required fields: {sorted(missing)}")

        for field in ("id", "topic", "subtopic", "question", "answer", "practical_note", "source"):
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

        seen_questions[entry["question"]] += 1
        topic_counts[entry["topic"]] += 1

    duplicates = [question for question, count in seen_questions.items() if count > 1]
    if duplicates:
        raise ValueError(f"Found duplicate questions, for example: {duplicates[:3]}")

    print(f"Validated {len(data)} entries in {DATA_PATH}")
    print("Topic counts:")
    for topic, count in topic_counts.items():
        print(f"  - {topic}: {count}")


if __name__ == "__main__":
    main()
