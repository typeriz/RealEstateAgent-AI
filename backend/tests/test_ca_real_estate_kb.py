from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "backend" / "data" / "ca_real_estate_knowledge_base.json"


def test_ca_real_estate_kb_shape_and_count():
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    assert isinstance(data, list)
    assert len(data) >= 40
    assert data[0]["id"] == "ca_re_0001"
    assert data[-1]["id"] == f"ca_re_{len(data):04d}"

    for entry in data:
        assert entry["source"] == "starter_kb_internal"
        assert entry["topic"].strip()
        assert entry["subtopic"].strip()
        assert entry["question"].strip()
        assert entry["answer"].strip()
        assert entry["practical_note"].strip()
        assert 3 <= len(entry["tags"]) <= 8
        assert entry["layer"].strip()
        assert entry["authority_level"].strip()
        assert entry["source_type"].strip()
        assert entry["jurisdiction"].strip()
        assert entry["citation_label"].strip()
        assert entry["source_url"].strip()
        assert isinstance(entry["trust_score"], (float, int))
        assert isinstance(entry["related_topics"], list)
        assert isinstance(entry["qa_pairs"], list)
        assert isinstance(entry["examples"], list)
        assert isinstance(entry["prohibited_advice_flags"], list)
        assert isinstance(entry["aliases"], list)
        assert isinstance(entry["escalation_targets"], list)


def test_ca_real_estate_kb_has_layer_and_topic_breadth():
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    layers = {entry["layer"] for entry in data}
    topics = {entry["topic"] for entry in data}

    assert {"law", "ethics", "workflow", "faq", "scenario", "compliance_risk", "client_education"} <= layers
    assert {
        "Agency",
        "Disclosures",
        "Contracts",
        "Escrow and Closing",
        "Title, Deeds, and Ownership",
        "Financing and Mortgages",
        "Licensing and Regulation",
        "Ethics, Fair Housing, and Advertising",
    } <= topics
