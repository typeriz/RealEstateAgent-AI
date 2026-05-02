from uuid import uuid4

from app.core.database import SessionLocal
from app.models.document import Document
from app.services.document_intelligence import analyze_document_intelligence, classify_document_text
from app.services.document_kb_comparison import analyze_document_text_against_ca_real_estate_kb


def _create_document(text: str, filename: str = "document.pdf") -> str:
    db = SessionLocal()
    try:
        document = Document(id=uuid4().hex, filename=filename, extracted_text=text)
        db.add(document)
        db.commit()
        return document.id
    finally:
        db.close()


def test_classify_loan_estimate_text():
    result = classify_document_text(
        filename="loan_estimate.pdf",
        extracted_text=(
            "Loan Estimate\n"
            "Loan Terms\n"
            "Loan Amount $821,000\n"
            "Interest Rate 6.5%\n"
            "Annual Percentage Rate (APR) 6.73%\n"
            "Projected Payments\n"
            "Cash to Close $118,400\n"
        ),
    )
    assert result.document_type == "loan_estimate"
    assert result.confidence > 0.6


def test_extract_purchase_agreement_deadlines_and_actions():
    document_id = _create_document(
        (
            "Residential Purchase Agreement\n"
            "Buyer: Jane Buyer\n"
            "Seller: Sam Seller\n"
            "Property Address: 123 Main Street, Pasadena\n"
            "Purchase Price $925,000\n"
            "Initial Deposit $25,000\n"
            "Inspection Contingency Removal 04/12/2026\n"
            "Loan Contingency 04/18/2026\n"
            "Close of Escrow 2026-04-30\n"
        ),
        filename="purchase_agreement.pdf",
    )
    db = SessionLocal()
    try:
        result = analyze_document_intelligence(db, document_id=document_id, query="What are the key dates?")
    finally:
        db.close()

    assert result.document_type == "purchase_agreement"
    assert any(item.title == "Close of Escrow" for item in result.deadlines)
    assert any("Track contingency removals" == item.title for item in result.action_items)
    assert result.extracted_fields["purchase_price"] == 925000.0


def test_extract_disclosure_package_presence_and_unclear_items():
    document_id = _create_document(
        (
            "Disclosure Package\n"
            "Transfer Disclosure Statement\n"
            "Seller Property Questionnaire\n"
            "Agency Relationship Disclosure\n"
            "Seller states there was a roof repair in 2024.\n"
        ),
        filename="disclosures.pdf",
    )
    db = SessionLocal()
    try:
        result = analyze_document_intelligence(db, document_id=document_id, query="What disclosures are in this packet?")
    finally:
        db.close()

    assert result.document_type == "disclosure_package"
    present = result.extracted_fields["disclosures_present"]
    unclear = result.extracted_fields["disclosures_unclear"]
    assert "Transfer Disclosure Statement" in present
    assert "Seller Property Questionnaire" in present
    assert "Natural Hazard Disclosure" in unclear


def test_unknown_document_fallback_stays_cautious():
    document_id = _create_document(
        "General notes about a client conversation and a few bullet points with no clear real estate document structure.",
        filename="notes.pdf",
    )
    db = SessionLocal()
    try:
        result = analyze_document_intelligence(db, document_id=document_id, query="Summarize this")
    finally:
        db.close()

    assert result.document_type == "unknown"
    assert result.risks_or_uncertainties


def test_inspection_report_extracts_follow_up_issues():
    document_id = _create_document(
        (
            "Home Inspection Report\n"
            "Inspector observed active leak under kitchen sink.\n"
            "Electrical panel has unsafe double-tapped breakers.\n"
            "Foundation crack noted near garage wall.\n"
        ),
        filename="inspection_report.pdf",
    )
    db = SessionLocal()
    try:
        result = analyze_document_intelligence(db, document_id=document_id, query="What repairs should I pay attention to?")
    finally:
        db.close()

    assert result.document_type == "inspection_report"
    assert any("leak" in item.description.lower() or "electrical" in item.description.lower() for item in result.action_items)


def test_document_kb_comparison_treats_negated_disclosure_as_not_found():
    result = analyze_document_text_against_ca_real_estate_kb(
        document_id="doc-negated",
        filename="disclosures.pdf",
        raw_text="Disclosure package. No natural hazard disclosure was included in this excerpt.",
        query="Does this packet include a natural hazard disclosure?",
    )

    coverage = {item.concept: item for item in result.coverage}
    assert coverage["Natural Hazard Disclosure"].status == "not_found"


def test_document_kb_comparison_does_not_cross_credit_disclosure_forms():
    result = analyze_document_text_against_ca_real_estate_kb(
        document_id="doc-disclosures",
        filename="purchase_agreement.pdf",
        raw_text=(
            "Residential Purchase Agreement\n"
            "Disclosure package includes Transfer Disclosure Statement and Seller Property Questionnaire.\n"
            "Natural Hazard Disclosure not found in this excerpt.\n"
        ),
        query="Review this purchase agreement for deadlines, contingencies, closing terms, and coverage gaps.",
    )

    coverage = {item.concept: item for item in result.coverage}
    assert coverage["Transfer Disclosure Statement"].status == "found"
    assert coverage["Seller Property Questionnaire"].status == "found"
    assert coverage["Natural Hazard Disclosure"].status == "not_found"


def test_document_kb_comparison_does_not_overcredit_generic_title_aliases():
    result = analyze_document_text_against_ca_real_estate_kb(
        document_id="doc-title",
        filename="settlement_notes.pdf",
        raw_text="Escrow notes mention a title fee, escrow fee, and recording fee. No policy or title insurance wording appears.",
        query="Does this mention title insurance?",
    )

    coverage = {item.concept: item for item in result.coverage}
    assert coverage["Title Insurance"].status in {"unclear", "not_found"}
