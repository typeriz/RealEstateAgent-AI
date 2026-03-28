from __future__ import annotations

from types import SimpleNamespace

from app.schemas.assistant import AssistantActionCardResponse, AssistantMessageResponse
from app.services import assistant as assistant_service
from app.services.assistant_tools import execute_tool
from app.services.california_real_estate_kb import (
    build_grounded_ca_real_estate_answer,
    get_ca_real_estate_kb_entry,
    kb_answer_requires_disclaimer,
    load_ca_real_estate_kb,
    search_ca_real_estate_kb,
)

def test_ca_real_estate_kb_loads_and_indexes():
    entries = load_ca_real_estate_kb()

    assert len(entries) == 500
    assert entries[0].id == "ca_re_0001"
    assert get_ca_real_estate_kb_entry("ca_re_0081") is not None


def test_ca_real_estate_kb_retrieval_ranks_fiduciary_duty():
    matches = search_ca_real_estate_kb("What is fiduciary duty in California real estate?", top_k=3)

    assert matches
    assert matches[0].entry.subtopic == "Fiduciary Duty"
    assert "fiduciary duty" in matches[0].entry.question.lower()


def test_ca_real_estate_kb_retrieval_handles_tds_alias():
    matches = search_ca_real_estate_kb("What is a TDS?", top_k=3)

    assert matches
    assert matches[0].entry.subtopic == "Transfer Disclosure Statement"
    assert "transfer disclosure statement" in matches[0].entry.answer.lower()


def test_ca_real_estate_kb_answer_adds_disclaimer_for_regulatory_topics():
    matches = search_ca_real_estate_kb("What is dual agency?", top_k=2)
    answer = build_grounded_ca_real_estate_answer("What is dual agency?", matches)

    assert matches
    assert kb_answer_requires_disclaimer(matches) is True
    assert "Knowledge base grounding:" in answer
    assert "informational, not legal advice" in answer.lower()


def test_ca_real_estate_kb_answer_handles_no_results():
    answer = build_grounded_ca_real_estate_answer("What is the purple zebra escrow doctrine?", [])

    assert "couldn't find a confident match" in answer.lower()


def test_ca_real_estate_kb_tool_returns_structured_results():
    result = execute_tool(
        None,  # type: ignore[arg-type]
        "searchCaliforniaRealEstateKnowledgeBase",
        {"query": "What is an NHD?", "top_k": 4},
        {},
    )

    assert result.status == "completed"
    assert result.result_payload["type"] == "knowledge_base_search"
    assert result.result_payload["items"]
    assert any("natural hazard" in item["subtopic"].lower() for item in result.result_payload["items"])


def _preference_stub():
    return SimpleNamespace(
        preferred_provider="fallback",
        preferred_model="deterministic-fallback",
        assistant_name="Ziza",
        tone_style="executive, warm, concise",
    )


def test_assistant_plan_routes_knowledge_question_to_ca_real_estate_kb():
    provider, model, plan = assistant_service._plan_assistant_turn(  # type: ignore[attr-defined]
        None,  # type: ignore[arg-type]
        message="What is fiduciary duty in California real estate?",
        context_summary=None,
        context_payload={"route": "/command-center"},
        preference=_preference_stub(),
        history=[],
        selected_provider=None,
        selected_model=None,
    )

    kb_actions = [action for action in plan["actions"] if action["tool_name"] == "searchCaliforniaRealEstateKnowledgeBase"]

    assert provider == "fallback"
    assert model == "deterministic-fallback"
    assert len(kb_actions) == 1
    assert "fiduciary duty" in plan["reply"].lower()
    assert "knowledge base grounding" in plan["reply"].lower()
    assert "informational, not legal advice" in plan["reply"].lower()


def test_assistant_plan_routes_apr_question_without_legal_disclaimer():
    _, _, plan = assistant_service._plan_assistant_turn(  # type: ignore[attr-defined]
        None,  # type: ignore[arg-type]
        message="Explain APR simply",
        context_summary=None,
        context_payload={"route": "/command-center"},
        preference=_preference_stub(),
        history=[],
        selected_provider=None,
        selected_model=None,
    )

    assert any(action["tool_name"] == "searchCaliforniaRealEstateKnowledgeBase" for action in plan["actions"])
    assert "apr" in plan["reply"].lower()
    assert "knowledge base grounding" in plan["reply"].lower()
    assert "informational, not legal advice" not in plan["reply"].lower()


def test_assistant_kb_followup_plan_prevents_duplicate_search():
    history = [
        AssistantMessageResponse(
            id="msg_1",
            session_id="session_1",
            role="assistant",
            content="Grounded answer already provided.",
            provider="fallback",
            model="deterministic-fallback",
            suggested_prompts=[],
            actions=[
                AssistantActionCardResponse(
                    id="action_1",
                    tool_name="searchCaliforniaRealEstateKnowledgeBase",
                    title="California Real Estate Knowledge Base",
                    description="Found 3 matches.",
                    status="completed",
                    requires_confirmation=False,
                    result_payload={"items": [{"subtopic": "Fiduciary Duty"}]},
                    created_at="2026-03-27T00:00:00Z",
                )
            ],
            attachments=[],
            created_at="2026-03-27T00:00:00Z",
        )
    ]

    provider, model, plan = assistant_service._plan_assistant_turn(  # type: ignore[attr-defined]
        None,  # type: ignore[arg-type]
        message="What is fiduciary duty in California real estate?",
        context_summary=None,
        context_payload={"route": "/command-center"},
        preference=_preference_stub(),
        history=history,
        selected_provider=None,
        selected_model=None,
    )

    assert provider == "fallback"
    assert model == "deterministic-fallback"
    assert plan["actions"] == []
    assert plan["reply"] == ""
