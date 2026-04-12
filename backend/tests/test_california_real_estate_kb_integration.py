from __future__ import annotations

from types import SimpleNamespace

from app.schemas.assistant import AssistantActionCardResponse, AssistantMessageResponse
from app.services import assistant as assistant_service
from app.services.assistant_tools import execute_tool
from app.services.california_real_estate_kb import (
    build_grounded_ca_real_estate_answer,
    get_ca_real_estate_kb_entry,
    kb_answer_requires_disclaimer,
    kb_match_needs_web_fallback,
    load_ca_real_estate_kb,
    search_ca_real_estate_kb,
)
from app.services.california_real_estate_research import (
    WebResearchSource,
    build_california_real_estate_research_response,
)

def test_ca_real_estate_kb_loads_and_indexes():
    entries = load_ca_real_estate_kb()

    assert len(entries) >= 40
    assert entries[0].id == "ca_re_0001"
    assert entries[0].layer
    assert entries[0].authority_level
    assert entries[0].source_type
    assert get_ca_real_estate_kb_entry(entries[min(10, len(entries) - 1)].id) is not None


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
    assert all(item["authority_level"] for item in result.result_payload["items"])
    assert all(item["citation_label"] for item in result.result_payload["items"])


def test_ca_real_estate_kb_retrieval_prioritizes_authoritative_disclosure_content():
    matches = search_ca_real_estate_kb("Do I need to disclose a roof leak to a buyer in California?", top_k=3)

    assert matches
    assert matches[0].entry.topic == "Disclosures"
    assert matches[0].entry.subtopic in {"Material Facts", "Agent Visual Inspection"}
    assert matches[0].entry.authority_level in {"statute", "official_guidance"}
    assert matches[0].entry.layer in {"law", "compliance_risk"}


def test_ca_real_estate_kb_retrieval_handles_seller_concealment_scenario():
    matches = search_ca_real_estate_kb("What should I do if my seller wants to hide prior water damage?", top_k=3)

    assert matches
    assert matches[0].entry.subtopic in {"Seller Concealment Request", "Broker Escalation"}
    assert matches[0].entry.layer in {"scenario", "compliance_risk"}
    assert "broker" in matches[0].entry.escalation_targets


def test_ca_real_estate_kb_retrieval_handles_neighborhood_and_school_language():
    matches = search_ca_real_estate_kb(
        "What can I say about schools or whether a neighborhood is good for families?",
        top_k=3,
    )

    assert matches
    assert matches[0].entry.subtopic == "Objective Neighborhood Guidance"
    assert matches[0].entry.layer in {"scenario", "compliance_risk", "client_education"}


def test_ca_real_estate_kb_retrieval_handles_financing_product_basics():
    matches = search_ca_real_estate_kb("Explain FHA vs VA vs conventional vs jumbo simply", top_k=3)

    assert matches
    assert matches[0].entry.topic == "Financing and Mortgages"
    assert matches[0].entry.subtopic == "Loan Product Basics"
    assert matches[0].entry.layer in {"faq", "client_education"}


def test_ca_real_estate_kb_low_coverage_query_needs_web_fallback():
    matches = search_ca_real_estate_kb(
        "if someone sells a house but doesnt record the deed for the county and leave for 21 years, but comes back, can they claim the house back",
        top_k=5,
    )

    assert matches
    assert kb_match_needs_web_fallback(
        "if someone sells a house but doesnt record the deed for the county and leave for 21 years, but comes back, can they claim the house back",
        matches,
    ) is True


def test_california_real_estate_research_uses_web_fallback_when_kb_coverage_is_weak(monkeypatch):
    monkeypatch.setattr(
        "app.services.california_real_estate_research.search_web_for_ca_real_estate_answer",
        lambda query, top_k=4: (
            WebResearchSource(
                title="What is the effect of an unrecorded deed? (Civ. Code 1217)",
                url="https://example.com/unrecorded-deed",
                domain="example.com",
                snippet="An unrecorded deed is generally valid between the parties, but recording protects against later bona fide purchasers and related title disputes.",
                score=42.0,
            ),
        ),
    )
    monkeypatch.setattr(
        "app.services.california_real_estate_research._synthesize_web_fallback_answer",
        lambda query, matches, web_sources: (
            "An unrecorded deed is usually still valid between the parties, but failing to record can create serious title problems, especially if later purchasers or possession issues are involved. "
            "Whether someone can come back after 21 years and reclaim the house depends on facts like who had possession, whether adverse possession elements were met, and whether court action is needed.\n\n"
            "This is informational, not legal advice."
        ),
    )

    result = build_california_real_estate_research_response(
        "if someone sells a house but doesnt record the deed for the county and leave for 21 years, but comes back, can they claim the house back"
    )

    assert result.fallback_mode in {"hybrid", "web"}
    assert result.web_sources
    assert "unrecorded deed" in result.answer.lower()
    assert "informational, not legal advice" in result.answer.lower()


def test_ca_real_estate_kb_tool_includes_web_sources_when_fallback_runs(monkeypatch):
    monkeypatch.setattr(
        "app.services.assistant_tools.build_california_real_estate_research_response",
        lambda query, top_k=5: build_california_real_estate_research_response(query, top_k=top_k),
    )
    monkeypatch.setattr(
        "app.services.california_real_estate_research.search_web_for_ca_real_estate_answer",
        lambda query, top_k=4: (
            WebResearchSource(
                title="California Code, Code of Civil Procedure - CCP § 325",
                url="https://example.com/ccp-325",
                domain="example.com",
                snippet="Adverse possession in California generally depends on open and notorious possession, payment of taxes, and the statutory period.",
                score=41.0,
            ),
        ),
    )
    monkeypatch.setattr(
        "app.services.california_real_estate_research._synthesize_web_fallback_answer",
        lambda query, matches, web_sources: (
            "Adverse possession in California generally requires possession, tax payment, and the statutory period. "
            "An unrecorded deed does not automatically let a prior owner reclaim property after decades.\n\n"
            "This is informational, not legal advice."
        ),
    )

    result = execute_tool(
        None,  # type: ignore[arg-type]
        "searchCaliforniaRealEstateKnowledgeBase",
        {
            "query": "if someone sells a house but doesnt record the deed for the county and leave for 21 years, but comes back, can they claim the house back",
            "top_k": 5,
        },
        {},
    )

    assert result.status == "completed"
    assert result.result_payload["fallback_mode"] in {"hybrid", "web"}
    assert result.result_payload["sources"]
    assert "adverse possession" in result.result_payload["answer"].lower()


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


def test_assistant_plan_uses_generic_preview_when_web_fallback_is_needed():
    _, _, plan = assistant_service._plan_assistant_turn(  # type: ignore[attr-defined]
        None,  # type: ignore[arg-type]
        message="if someone sells a house but doesnt record the deed for the county and leave for 21 years, but comes back, can they claim the house back",
        context_summary=None,
        context_payload={"route": "/command-center"},
        preference=_preference_stub(),
        history=[],
        selected_provider=None,
        selected_model=None,
    )

    assert any(action["tool_name"] == "searchCaliforniaRealEstateKnowledgeBase" for action in plan["actions"])
    assert "current web sources" in plan["reply"].lower()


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


def test_assistant_kb_followup_plan_surfaces_grounded_answer_when_initial_reply_was_generic():
    history = [
        AssistantMessageResponse(
            id="msg_2",
            session_id="session_2",
            role="assistant",
            content="I am retrieving the standard California real estate guidance for you.",
            provider="fallback",
            model="deterministic-fallback",
            suggested_prompts=[],
            actions=[
                AssistantActionCardResponse(
                    id="action_2",
                    tool_name="searchCaliforniaRealEstateKnowledgeBase",
                    title="California Real Estate Knowledge Base",
                    description="Found 5 grounded California real estate knowledge matches.",
                    status="completed",
                    requires_confirmation=False,
                    result_payload={
                        "type": "knowledge_base_search",
                        "answer": (
                            "An earnest money deposit is not automatically forfeited just because a buyer backs out. "
                            "What happens usually depends on the contract terms, contingencies, and any valid basis to cancel.\n\n"
                            "This is informational, not legal advice."
                        ),
                        "items": [{"subtopic": "Earnest Money Deposit"}],
                    },
                    created_at="2026-03-27T00:00:00Z",
                )
            ],
            attachments=[],
            created_at="2026-03-27T00:00:00Z",
        )
    ]

    provider, model, plan = assistant_service._plan_assistant_turn(  # type: ignore[attr-defined]
        None,  # type: ignore[arg-type]
        message="If a buyer backs out, what happens to the earnest money deposit?",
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
    assert "earnest money deposit" in plan["reply"].lower()
    assert "informational, not legal advice" in plan["reply"].lower()
