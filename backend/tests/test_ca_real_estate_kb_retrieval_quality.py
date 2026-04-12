from __future__ import annotations

from app.services.california_real_estate_kb import search_ca_real_estate_kb
from app.services.california_real_estate_research import _filter_web_sources_for_query, WebResearchSource


def test_retrieval_prefers_broker_escalation_for_uncertain_compliance_questions():
    matches = search_ca_real_estate_kb("What should I do when I'm not sure whether something needs to be disclosed?", top_k=3)

    assert matches
    assert matches[0].entry.subtopic in {"Broker Escalation", "Legal Advice Boundary"}
    assert matches[0].entry.layer in {"workflow", "compliance_risk", "scenario"}


def test_retrieval_surfaces_attorney_referral_guidance():
    matches = search_ca_real_estate_kb("When should I tell the client to talk to an attorney or CPA?", top_k=3)

    assert matches
    assert matches[0].entry.subtopic in {"Specialist Referral Guidance", "Legal Advice Boundary"}
    assert any(target in matches[0].entry.escalation_targets for target in ("attorney", "cpa"))


def test_compliance_web_filter_keeps_only_official_sources():
    sources = (
        WebResearchSource(
            title="Private legal blog",
            url="https://example.com/disclosure-law",
            domain="example.com",
            snippet="Blog summary",
            score=30.0,
        ),
        WebResearchSource(
            title="California DRE Reference",
            url="https://dre.ca.gov/files/pdf/forms/re425.pdf",
            domain="dre.ca.gov",
            snippet="Official guidance",
            score=28.0,
        ),
        WebResearchSource(
            title="California Legislature",
            url="https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=CIV&sectionNum=2079.",
            domain="leginfo.legislature.ca.gov",
            snippet="Statute text",
            score=26.0,
        ),
    )

    filtered = _filter_web_sources_for_query(
        "Do I need to disclose water damage under California law?",
        [],
        sources,
    )

    assert [source.domain for source in filtered] == ["dre.ca.gov", "leginfo.legislature.ca.gov"]
