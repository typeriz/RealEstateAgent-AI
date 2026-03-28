from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "backend" / "data" / "ca_real_estate_knowledge_base.json"


def test_ca_real_estate_kb_shape_and_count():
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    assert isinstance(data, list)
    assert len(data) == 500
    assert data[0]["id"] == "ca_re_0001"
    assert data[-1]["id"] == "ca_re_0500"

    for entry in data:
        assert entry["source"] == "starter_kb_internal"
        assert entry["topic"].strip()
        assert entry["subtopic"].strip()
        assert entry["question"].strip()
        assert entry["answer"].strip()
        assert entry["practical_note"].strip()
        assert 3 <= len(entry["tags"]) <= 8
