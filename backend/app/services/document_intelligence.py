from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy.orm import Session

from app.models.assistant_attachment import AssistantAttachment
from app.models.document import Document
from app.services.assistant_operator_policy import append_legal_disclaimer, format_operator_response


DocumentType = Literal[
    "loan_estimate",
    "purchase_agreement",
    "inspection_report",
    "disclosure_package",
    "addendum",
    "listing_packet",
    "escrow_title_document",
    "unknown",
]

ActionPriority = Literal["high", "medium", "low"]

_DATE_PATTERN = re.compile(
    r"\b(20\d{2}[-/]\d{2}[-/]\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{1,2}(?:,\s*20\d{2})?)\b",
    flags=re.IGNORECASE,
)
_ADDRESS_PATTERN = re.compile(
    r"\b\d{2,6}\s+[A-Za-z0-9.'#\- ]+\s(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Way|Place|Pl|Terrace|Ter|Circle|Cir|Highway|Hwy)\b(?:,\s*[A-Za-z .'-]+)?",
    flags=re.IGNORECASE,
)
_TYPE_LABELS: dict[DocumentType, str] = {
    "loan_estimate": "Loan Estimate",
    "purchase_agreement": "Purchase Agreement",
    "inspection_report": "Inspection Report",
    "disclosure_package": "Disclosure Package",
    "addendum": "Addendum",
    "listing_packet": "Listing Packet",
    "escrow_title_document": "Escrow / Title Document",
    "unknown": "General Document",
}
_TYPE_SIGNALS: dict[DocumentType, tuple[str, ...]] = {
    "loan_estimate": ("loan estimate", "cash to close", "closing cost details", "annual percentage rate", "projected payments"),
    "purchase_agreement": ("purchase agreement", "residential purchase agreement", "purchase price", "initial deposit", "close of escrow", "contingency"),
    "inspection_report": ("inspection report", "inspector", "defect", "observed", "recommend", "safety", "foundation", "roof", "electrical", "plumbing"),
    "disclosure_package": ("transfer disclosure statement", "seller property questionnaire", "natural hazard disclosure", "agency relationship disclosure", "lead-based paint", "mello-roos", "disclosure"),
    "addendum": ("addendum", "amendment", "counter offer", "revised", "extended", "amended"),
    "listing_packet": ("listing packet", "marketing remarks", "property features", "amenities", "neighborhood highlights", "offered at"),
    "escrow_title_document": ("escrow", "title insurance", "vesting", "preliminary report", "settlement statement", "escrow instructions", "grant deed"),
    "unknown": tuple(),
}
_FILE_HINTS: dict[DocumentType, tuple[str, ...]] = {
    "loan_estimate": ("loan_estimate", "loan-estimate", "le_"),
    "purchase_agreement": ("purchase_agreement", "contract", "rpa"),
    "inspection_report": ("inspection", "report"),
    "disclosure_package": ("disclosure", "nhd", "tds"),
    "addendum": ("addendum", "amendment", "counteroffer"),
    "listing_packet": ("listing", "packet", "brochure"),
    "escrow_title_document": ("escrow", "title", "prelim"),
    "unknown": tuple(),
}
_DISCLOSURES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Transfer Disclosure Statement", ("transfer disclosure statement", "tds")),
    ("Seller Property Questionnaire", ("seller property questionnaire", "spq")),
    ("Natural Hazard Disclosure", ("natural hazard disclosure", "nhd")),
    ("Agency Relationship Disclosure", ("agency relationship disclosure", "agency disclosure")),
    ("Lead-Based Paint Disclosure", ("lead-based paint", "lead based paint")),
)
_KB_FOCUS: dict[DocumentType, str] = {
    "loan_estimate": "California financing annual percentage rate loan estimate adjustable rate mortgage debt to income loan to value cash to close closing costs",
    "purchase_agreement": "California purchase agreement contingencies close of escrow earnest money deposit possession contract deadlines",
    "inspection_report": "California home inspection report structural safety water electrical plumbing repair follow up",
    "disclosure_package": "California disclosure package transfer disclosure statement seller property questionnaire natural hazard disclosure agency relationship disclosure material facts",
    "addendum": "California addendum amendment revised closing date revised purchase price contingency changes",
    "listing_packet": "California listing packet property features marketing summary amenities property facts",
    "escrow_title_document": "California escrow title vesting title insurance grant deed preliminary report settlement statement recordation",
}


@dataclass(frozen=True)
class DocumentTypeResult:
    document_type: DocumentType
    confidence: float
    signals: tuple[str, ...]


@dataclass(frozen=True)
class ExtractedDeadline:
    title: str
    date: str | None
    description: str


@dataclass(frozen=True)
class ExtractedActionItem:
    title: str
    description: str
    priority: ActionPriority


@dataclass(frozen=True)
class DocumentKeyHighlight:
    label: str
    value: str


@dataclass(frozen=True)
class DocumentExtractionSummary:
    document_id: str
    filename: str
    document_type: DocumentType
    confidence: float
    classification_signals: tuple[str, ...]
    summary: str
    extracted_fields: dict[str, object]
    key_highlights: tuple[DocumentKeyHighlight, ...]
    deadlines: tuple[ExtractedDeadline, ...]
    action_items: tuple[ExtractedActionItem, ...]
    risks_or_uncertainties: tuple[str, ...]
    evidence_snippets: tuple[str, ...]
    recommended_actions: tuple[dict[str, object], ...]
    compare_prompt: str | None
    compare_focus_query: str | None
    disclaimer_required: bool
    ocr_required: bool


def document_type_label(document_type: DocumentType) -> str:
    return _TYPE_LABELS.get(document_type, "General Document")


def knowledge_base_focus_query_for_document_type(document_type: DocumentType) -> str | None:
    return _KB_FOCUS.get(document_type)


def _clean_text(value: str) -> str:
    return re.sub(r"--- PAGE \d+ ---", "", value or "")


def _normalize(value: str) -> str:
    normalized = _clean_text(value).lower()
    replacements = {
        "tds": "transfer disclosure statement",
        "spq": "seller property questionnaire",
        "nhd": "natural hazard disclosure",
        "apr": "annual percentage rate",
        "dti": "debt to income",
        "ltv": "loan to value",
        "arm": "adjustable rate mortgage",
    }
    for short, full in replacements.items():
        normalized = re.sub(rf"\b{re.escape(short)}\b", full, normalized)
    return re.sub(r"\s+", " ", normalized)


def _lines(value: str) -> list[str]:
    return [line.strip() for line in re.split(r"\r?\n+", _clean_text(value)) if line.strip()]


def _short(value: str, limit: int = 150) -> str:
    compact = re.sub(r"\s+", " ", value).strip()
    if len(compact) <= limit:
        return compact
    return f"{compact[: limit - 3].rstrip()}..."


def _resolve_document_record(db: Session, document_id: str) -> tuple[str, str, str]:
    attachment = db.query(AssistantAttachment).filter(AssistantAttachment.id == document_id).first()
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None and attachment and attachment.document_id:
        document = db.query(Document).filter(Document.id == attachment.document_id).first()
    if document is None and attachment is None:
        raise ValueError("The requested document could not be found.")
    resolved_id = str(document.id if document else document_id)
    filename = (document.filename if document else None) or (attachment.original_filename if attachment else "document.pdf")
    text = (document.extracted_text if document else None) or (attachment.extracted_text if attachment else "") or ""
    return resolved_id, str(filename), str(text)


def classify_document_text(*, filename: str | None, extracted_text: str) -> DocumentTypeResult:
    normalized = _normalize(extracted_text[:12000])
    filename_key = re.sub(r"[^a-z0-9]+", "_", (filename or "").lower())
    scores: dict[DocumentType, int] = {key: 0 for key in _TYPE_SIGNALS}
    signals: dict[DocumentType, list[str]] = {key: [] for key in _TYPE_SIGNALS}
    for document_type, needles in _TYPE_SIGNALS.items():
        for needle in needles:
            if needle in normalized:
                scores[document_type] += 3 if needle in {"disclosure", "escrow", "title"} else 6
                if needle not in signals[document_type]:
                    signals[document_type].append(needle)
    for document_type, hints in _FILE_HINTS.items():
        for hint in hints:
            if hint in filename_key:
                scores[document_type] += 5
                if f"filename:{hint}" not in signals[document_type]:
                    signals[document_type].append(f"filename:{hint}")
    ranked = sorted(((key, value) for key, value in scores.items() if key != "unknown"), key=lambda item: (-item[1], item[0]))
    top_type, top_score = ranked[0] if ranked else ("unknown", 0)
    second_score = ranked[1][1] if len(ranked) > 1 else 0
    if top_score < 9 or (top_score < 14 and top_score - second_score < 3):
        return DocumentTypeResult("unknown", 0.34 if top_score else 0.12, tuple(signals.get(top_type, [])[:3]))
    confidence = min(0.96, 0.42 + (top_score / 28.0) + max(0.0, (top_score - second_score) / 30.0))
    return DocumentTypeResult(top_type, round(confidence, 3), tuple(signals[top_type][:4]))


def _money_near(text: str, *labels: str) -> float | None:
    for label in labels:
        match = re.search(rf"{label}[^\n$0-9]{{0,40}}\$\s*([0-9][0-9,]*(?:\.\d{{1,2}})?)", text, re.IGNORECASE)
        if match:
            return float(match.group(1).replace(",", ""))
    return None


def _percent_near(text: str, *labels: str) -> float | None:
    for label in labels:
        match = re.search(rf"{label}[^\n%0-9]{{0,25}}([0-9]{{1,2}}(?:\.\d{{1,3}})?)\s*%", text, re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def _date_near(text: str, *labels: str) -> str | None:
    for label in labels:
        match = re.search(rf"{label}[^\n]{{0,45}}?({_DATE_PATTERN.pattern})", text, re.IGNORECASE)
        if match:
            value = match.group(1).replace("/", "-")
            for pattern in ("%Y-%m-%d", "%m-%d-%Y", "%m-%d-%y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
                try:
                    return datetime.strptime(value, pattern).date().isoformat()
                except ValueError:
                    continue
    return None


def _name_near(text: str, label: str) -> str | None:
    match = re.search(rf"{label}\s*[:\-]?\s*([A-Z][A-Za-z .,&'-]{{2,80}})", _clean_text(text), re.IGNORECASE)
    return _short(match.group(1), 80) if match else None


def _address(text: str) -> str | None:
    match = _ADDRESS_PATTERN.search(_clean_text(text))
    return _short(match.group(0), 120) if match else None


def _evidence(text: str, *keywords: str) -> tuple[str, ...]:
    matches: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", _clean_text(text)):
        lowered = sentence.lower()
        if any(keyword in lowered for keyword in keywords):
            snippet = _short(sentence)
            if snippet and snippet not in matches:
                matches.append(snippet)
        if len(matches) >= 3:
            break
    if matches:
        return tuple(matches)
    for line in _lines(text):
        lowered = line.lower()
        if any(keyword in lowered for keyword in keywords):
            snippet = _short(line)
            if snippet and snippet not in matches:
                matches.append(snippet)
        if len(matches) >= 3:
            break
    return tuple(matches)


def _highlight(label: str, value: object) -> DocumentKeyHighlight | None:
    if value in (None, "", [], {}):
        return None
    if isinstance(value, float):
        display = f"${value:,.0f}" if label.lower() in {"price", "deposit", "cash to close", "closing costs", "loan amount", "payment"} else f"{value:.3g}%"
    elif isinstance(value, list):
        display = ", ".join(str(item) for item in value[:3])
    else:
        display = str(value)
    return DocumentKeyHighlight(label, display)


def _deadline_set(text: str) -> tuple[ExtractedDeadline, ...]:
    pairs = (
        ("Close of Escrow", ("close of escrow", "closing date")),
        ("Inspection Deadline", ("inspection contingency", "inspection removal")),
        ("Loan Contingency", ("loan contingency",)),
        ("Appraisal Contingency", ("appraisal contingency",)),
        ("Possession", ("possession",)),
    )
    items: list[ExtractedDeadline] = []
    for title, labels in pairs:
        found = _date_near(text, *labels)
        if found:
            items.append(ExtractedDeadline(title, found, f"Extracted from nearby {labels[0]} language."))
    seen: set[tuple[str, str | None]] = set()
    deduped: list[ExtractedDeadline] = []
    for item in items:
        key = (item.title, item.date)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return tuple(deduped[:4])


def _extract_loan_estimate(text: str) -> tuple[dict[str, object], tuple[ExtractedDeadline, ...], tuple[ExtractedActionItem, ...], tuple[str, ...], tuple[str, ...], tuple[DocumentKeyHighlight, ...], str]:
    fields = {
        "loan_amount": _money_near(text, "loan amount"),
        "interest_rate_percent": _percent_near(text, "interest rate", "rate"),
        "apr_percent": _percent_near(text, "annual percentage rate", "apr"),
        "cash_to_close": _money_near(text, "cash to close"),
        "closing_costs": _money_near(text, "closing costs", "total closing costs"),
        "principal_interest_payment": _money_near(text, "principal & interest", "principal and interest"),
        "lender_name": _name_near(text, "lender"),
        "loan_structure": "ARM" if "adjustable rate" in text.lower() else ("Fixed" if "fixed rate" in text.lower() or "30 year" in text.lower() else None),
    }
    fee_lines = [line for line in _lines(text) if any(term in line.lower() for term in ("origination", "underwriting", "appraisal", "title", "recording", "fee"))][:4]
    if fee_lines:
        fields["notable_fees"] = fee_lines
    actions = [
        ExtractedActionItem("Confirm cash to close", "Verify the funds needed and whether that number is expected to change before closing.", "high")
        if fields["cash_to_close"] else None,
        ExtractedActionItem("Review APR versus rate", "Compare APR to the note rate so the borrower understands total financing cost.", "medium")
        if fields["apr_percent"] and fields["interest_rate_percent"] else None,
        ExtractedActionItem("Review lender and settlement fees", "Look closely at origination, appraisal, title, and other fee lines for borrower questions.", "medium")
        if fee_lines else None,
    ]
    risks = [
        "APR was not clearly identified in the extracted text." if fields["apr_percent"] is None else None,
        "Cash to close was not clearly identified in the extracted text." if fields["cash_to_close"] is None else None,
        "This appears to mention adjustable-rate language, so future payment changes may need closer review." if fields["loan_structure"] == "ARM" else None,
    ]
    highlights = tuple(item for item in (
        _highlight("Loan Amount", fields["loan_amount"]),
        _highlight("Rate", fields["interest_rate_percent"]),
        _highlight("APR", fields["apr_percent"]),
        _highlight("Cash to Close", fields["cash_to_close"]),
        _highlight("Closing Costs", fields["closing_costs"]),
        _highlight("Loan Type", fields["loan_structure"]),
    ) if item)
    return (
        fields,
        tuple(),
        tuple(item for item in actions if item),
        tuple(item for item in risks if item),
        _evidence(text, "loan estimate", "cash to close", "closing costs", "apr", "interest rate"),
        highlights,
        "This appears to be a loan estimate focused on borrowing costs, projected payments, and cash-to-close terms.",
    )


def _extract_purchase_agreement(text: str) -> tuple[dict[str, object], tuple[ExtractedDeadline, ...], tuple[ExtractedActionItem, ...], tuple[str, ...], tuple[str, ...], tuple[DocumentKeyHighlight, ...], str]:
    contingencies = [name for name, terms in {
        "Inspection": ("inspection contingency", "inspection removal"),
        "Loan": ("loan contingency",),
        "Appraisal": ("appraisal contingency",),
        "Sale Of Other Property": ("sale of buyer's property", "sale of other property"),
    }.items() if any(term in text.lower() for term in terms)]
    fields = {
        "buyer_names": _name_near(text, "buyer"),
        "seller_names": _name_near(text, "seller"),
        "property_address": _address(text),
        "purchase_price": _money_near(text, "purchase price"),
        "initial_deposit": _money_near(text, "initial deposit", "earnest money", "deposit"),
        "contingencies": contingencies,
        "closing_date": _date_near(text, "close of escrow", "closing date", "close escrow"),
        "possession_date": _date_near(text, "possession", "possession date"),
    }
    deadlines = list(_deadline_set(text))
    if fields["closing_date"] and not any(item.title == "Close of Escrow" for item in deadlines):
        deadlines.append(ExtractedDeadline("Close of Escrow", str(fields["closing_date"]), "Closing date referenced in the agreement."))
    actions = [
        ExtractedActionItem("Track earnest money deposit", "Confirm when the deposit is due and whether escrow has received it.", "high")
        if fields["initial_deposit"] else None,
        ExtractedActionItem("Track contingency removals", f"Monitor these contingencies: {', '.join(contingencies[:3])}.", "high")
        if contingencies else None,
        ExtractedActionItem("Prepare for close of escrow", "Coordinate financing, escrow, and walkthrough items before closing.", "medium")
        if fields["closing_date"] else None,
    ]
    risks = [
        "Specific contingencies were not clearly identified in the extracted text." if not contingencies else None,
        "A closing date was not clearly identified in the extracted text." if fields["closing_date"] is None else None,
    ]
    highlights = tuple(item for item in (
        _highlight("Property", fields["property_address"]),
        _highlight("Price", fields["purchase_price"]),
        _highlight("Deposit", fields["initial_deposit"]),
        _highlight("Close of Escrow", fields["closing_date"]),
        _highlight("Possession", fields["possession_date"]),
        _highlight("Contingencies", fields["contingencies"]),
    ) if item)
    return (
        fields,
        tuple(deadlines[:4]),
        tuple(item for item in actions if item),
        tuple(item for item in risks if item),
        _evidence(text, "purchase price", "initial deposit", "contingency", "close of escrow", "buyer", "seller"),
        highlights,
        "This appears to be a purchase agreement outlining the property, price, deposit, contingencies, and closing timing.",
    )


def _extract_inspection_report(text: str) -> tuple[dict[str, object], tuple[ExtractedDeadline, ...], tuple[ExtractedActionItem, ...], tuple[str, ...], tuple[str, ...], tuple[DocumentKeyHighlight, ...], str]:
    categories = {
        "Safety": ("safety", "unsafe", "hazard", "trip hazard"),
        "Structural": ("foundation", "structure", "settlement", "crack"),
        "Water": ("leak", "moisture", "water intrusion", "mold"),
        "Electrical": ("electrical", "panel", "wiring", "gfci"),
        "Plumbing": ("plumbing", "pipe", "water heater", "sewer"),
        "Roof": ("roof", "shingle", "flashing", "gutter"),
    }
    findings: list[dict[str, str]] = []
    for line in _lines(text):
        lower = line.lower()
        for category, terms in categories.items():
            if any(term in lower for term in terms):
                severity = "high" if category in {"Safety", "Structural", "Water"} else "medium"
                findings.append({"category": category, "severity": severity, "description": _short(line, 140)})
                break
        if len(findings) >= 6:
            break
    fields = {
        "property_address": _address(text),
        "major_findings": findings[:5],
        "notable_categories": [item["category"] for item in findings[:4]],
    }
    actions = tuple(
        ExtractedActionItem(f"Review {finding['category'].lower()} concern", finding["description"], "high" if finding["severity"] == "high" else "medium")
        for finding in findings[:3]
    )
    risks = tuple(f"Potential {finding['category'].lower()} concern noted: {finding['description']}" for finding in findings[:3] if finding["severity"] == "high")
    highlights = tuple(item for item in (
        _highlight("Property", fields["property_address"]),
        _highlight("Focus Areas", fields["notable_categories"]),
    ) if item)
    evidence = tuple(item["description"] for item in findings[:3]) or _evidence(text, "inspection", "defect", "recommend", "repair")
    return fields, tuple(), actions, risks, evidence, highlights, "This appears to be an inspection report highlighting observed issues, repair items, and follow-up areas."


def _extract_disclosure_package(text: str) -> tuple[dict[str, object], tuple[ExtractedDeadline, ...], tuple[ExtractedActionItem, ...], tuple[str, ...], tuple[str, ...], tuple[DocumentKeyHighlight, ...], str]:
    lower = text.lower()
    present = [concept for concept, aliases in _DISCLOSURES if any(alias in lower for alias in aliases)]
    unclear = [concept for concept, aliases in _DISCLOSURES if not any(alias in lower for alias in aliases)]
    seller_lines = [line for line in _lines(text) if any(term in line.lower() for term in ("seller is aware", "seller states", "seller has", "seller discloses"))][:3]
    fields = {
        "disclosures_present": present,
        "disclosures_unclear": unclear[:4],
        "notable_seller_statements": seller_lines,
    }
    actions = tuple(
        ExtractedActionItem(f"Verify {concept}", f"{concept} was not clearly identified in the extracted text and may need follow-up verification.", "medium")
        for concept in unclear[:3]
    )
    risks = tuple(f"{concept} was not clearly identified in the extracted text." for concept in unclear[:3])
    highlights = tuple(item for item in (
        _highlight("Present", fields["disclosures_present"]),
        _highlight("Unclear", fields["disclosures_unclear"]),
    ) if item)
    return fields, tuple(), actions, risks, _evidence(text, "transfer disclosure statement", "seller property questionnaire", "natural hazard disclosure", "agency relationship disclosure", "lead-based paint"), highlights, "This appears to be a disclosure package with California disclosure forms and seller-facing disclosure content."


def _extract_addendum(text: str) -> tuple[dict[str, object], tuple[ExtractedDeadline, ...], tuple[ExtractedActionItem, ...], tuple[str, ...], tuple[str, ...], tuple[DocumentKeyHighlight, ...], str]:
    lowered = text.lower()
    amendment_type = "General addendum"
    if any(term in lowered for term in ("closing date", "close of escrow", "extended")):
        amendment_type = "Timeline / closing addendum"
    elif any(term in lowered for term in ("purchase price", "credit")):
        amendment_type = "Price / credit addendum"
    elif "repair" in lowered:
        amendment_type = "Repair addendum"
    changes = [line for line in _lines(text) if any(term in line.lower() for term in ("revised", "extended", "amended", "credit", "repair", "closing date", "purchase price"))][:4]
    fields = {
        "amendment_type": amendment_type,
        "revised_purchase_price": _money_near(text, "revised purchase price", "purchase price", "new purchase price"),
        "revised_closing_date": _date_near(text, "revised closing date", "close of escrow", "closing date", "extended to"),
        "property_address": _address(text),
        "changes": changes,
    }
    actions = [
        ExtractedActionItem("Update closing timeline", "Coordinate calendars and transaction follow-ups around the revised closing date.", "high")
        if fields["revised_closing_date"] else None,
        ExtractedActionItem("Review amended terms", "Confirm all parties understand the changed terms in this addendum.", "medium")
        if changes else None,
    ]
    risks = ("The specific amended terms were not obvious in the extracted text.",) if not changes else tuple()
    highlights = tuple(item for item in (
        _highlight("Addendum Type", fields["amendment_type"]),
        _highlight("Revised Price", fields["revised_purchase_price"]),
        _highlight("Revised Closing", fields["revised_closing_date"]),
        _highlight("Property", fields["property_address"]),
    ) if item)
    return fields, _deadline_set(text), tuple(item for item in actions if item), risks, tuple(_short(line, 150) for line in changes[:3]) or _evidence(text, "addendum", "amended", "revised", "extended"), highlights, "This appears to be an addendum that changes one or more transaction terms such as dates, price, or credits."


def _extract_listing_packet(text: str) -> tuple[dict[str, object], tuple[ExtractedDeadline, ...], tuple[ExtractedActionItem, ...], tuple[str, ...], tuple[str, ...], tuple[DocumentKeyHighlight, ...], str]:
    features = [line for line in _lines(text) if any(term in line.lower() for term in ("bed", "bath", "sq ft", "square feet", "amenit", "feature", "highlight"))][:4]
    fields = {
        "property_address": _address(text),
        "list_price": _money_near(text, "offered at", "list price", "price"),
        "features": features,
    }
    highlights = tuple(item for item in (
        _highlight("Property", fields["property_address"]),
        _highlight("List Price", fields["list_price"]),
        _highlight("Highlights", fields["features"]),
    ) if item)
    actions = (ExtractedActionItem("Use highlighted property features", "Pull the strongest amenities and highlights into listing copy or client-facing marketing.", "low"),)
    return fields, tuple(), actions, tuple(), tuple(_short(line, 130) for line in features[:3]) or _evidence(text, "property features", "amenities", "marketing", "highlight"), highlights, "This appears to be a listing packet or property overview with marketing details, features, and property facts."


def _extract_escrow_title(text: str) -> tuple[dict[str, object], tuple[ExtractedDeadline, ...], tuple[ExtractedActionItem, ...], tuple[str, ...], tuple[str, ...], tuple[DocumentKeyHighlight, ...], str]:
    references = [line for line in _lines(text) if any(term in line.lower() for term in ("title insurance", "preliminary report", "vesting", "grant deed", "recording requested by", "escrow instructions"))][:4]
    fields = {
        "property_address": _address(text),
        "escrow_company": _name_near(text, "escrow"),
        "title_company": _name_near(text, "title"),
        "vesting": _name_near(text, "vesting"),
        "settlement_fees": _money_near(text, "settlement fee", "escrow fee", "title fee"),
        "document_references": references,
    }
    actions = [
        ExtractedActionItem("Confirm vesting language", "Verify the intended vesting matches how the client wants title to be held.", "high")
        if fields["vesting"] else None,
        ExtractedActionItem("Review escrow/title conditions", "Check title, escrow, and settlement references for signatures, responses, or exceptions.", "medium")
        if references else None,
    ]
    risks = ("Vesting was not clearly identified in the extracted text.",) if fields["vesting"] is None else tuple()
    highlights = tuple(item for item in (
        _highlight("Property", fields["property_address"]),
        _highlight("Vesting", fields["vesting"]),
        _highlight("Settlement Fee", fields["settlement_fees"]),
    ) if item)
    return fields, tuple(), tuple(item for item in actions if item), risks, tuple(_short(line, 150) for line in references[:3]) or _evidence(text, "escrow", "title insurance", "vesting", "grant deed"), highlights, "This appears to be an escrow or title document covering title, vesting, settlement references, or recordation details."


def _extract_unknown(text: str) -> tuple[dict[str, object], tuple[ExtractedDeadline, ...], tuple[ExtractedActionItem, ...], tuple[str, ...], tuple[str, ...], tuple[DocumentKeyHighlight, ...], str]:
    key_points = _lines(text)[:4]
    deadlines = _deadline_set(text)
    actions = tuple(ExtractedActionItem(f"Review {item.title.lower()}", item.description, "medium") for item in deadlines[:2])
    fields = {"property_address": _address(text), "key_points": key_points}
    highlights = tuple(item for item in (
        _highlight("Property", fields["property_address"]),
        _highlight("Key Points", fields["key_points"]),
    ) if item)
    return fields, deadlines, actions, ("Document type confidence is limited, so specialized extraction may be incomplete.",), tuple(_short(line, 140) for line in key_points[:3]), highlights, "I could extract document text, but the type is not clear enough to apply a specialized real estate extractor confidently."


_EXTRACTORS = {
    "loan_estimate": _extract_loan_estimate,
    "purchase_agreement": _extract_purchase_agreement,
    "inspection_report": _extract_inspection_report,
    "disclosure_package": _extract_disclosure_package,
    "addendum": _extract_addendum,
    "listing_packet": _extract_listing_packet,
    "escrow_title_document": _extract_escrow_title,
    "unknown": _extract_unknown,
}


def _recommended_actions(
    document_id: str,
    filename: str,
    deadlines: tuple[ExtractedDeadline, ...],
    action_items: tuple[ExtractedActionItem, ...],
    related_entity_type: str | None,
    related_entity_id: int | None,
) -> tuple[dict[str, object], ...]:
    actions: list[dict[str, object]] = []
    for item in deadlines[:2]:
        actions.append(
            {
                "tool_name": "createTask",
                "arguments": {
                    "title": item.title,
                    "due_date": item.date,
                    "priority": "high",
                    "notes": f"Extracted from {filename}: {item.description}",
                    "related_entity_type": related_entity_type,
                    "related_entity_id": related_entity_id,
                    "source_document_id": document_id,
                    "source_document_name": filename,
                    "source_finding_type": "deadline",
                    "source_finding_key": f"{item.title}:{item.date or 'missing'}",
                    "require_due_date": True,
                },
                "label": f"Create deadline task for {item.title}",
            }
        )
    for item in action_items[: max(0, 3 - len(actions))]:
        actions.append(
            {
                "tool_name": "createTask",
                "arguments": {
                    "title": item.title,
                    "priority": item.priority,
                    "notes": f"Extracted from {filename}: {item.description}",
                    "related_entity_type": related_entity_type,
                    "related_entity_id": related_entity_id,
                    "source_document_id": document_id,
                    "source_document_name": filename,
                    "source_finding_type": "action_item",
                    "source_finding_key": item.title,
                },
                "label": f"Create follow-up task for {item.title}",
            }
        )
    return tuple(actions)


def analyze_document_text(
    *,
    document_id: str,
    filename: str,
    raw_text: str,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> DocumentExtractionSummary:
    if not raw_text.strip():
        return DocumentExtractionSummary(document_id, filename, "unknown", 0.0, tuple(), "This document appears to be scanned or empty in extracted text, so type detection and extraction are limited.", {}, tuple(), tuple(), tuple(), ("OCR may be required before this document can be analyzed reliably.",), tuple(), tuple(), None, None, True, True)
    classification = classify_document_text(filename=filename, extracted_text=raw_text)
    fields, deadlines, action_items, risks, evidence, highlights, base_summary = _EXTRACTORS[classification.document_type](raw_text)
    compare_prompt = f"Compare this document to California real estate knowledge-base concepts: {filename}" if classification.document_type in {"loan_estimate", "purchase_agreement", "disclosure_package", "escrow_title_document", "addendum"} else None
    disclaimer_required = classification.document_type in {"loan_estimate", "purchase_agreement", "disclosure_package", "escrow_title_document", "addendum"}
    return DocumentExtractionSummary(
        document_id,
        filename,
        classification.document_type,
        classification.confidence,
        classification.signals,
        f"This appears to be a {document_type_label(classification.document_type).lower()}. {base_summary}" if classification.document_type != "unknown" else f"This document most likely needs a general review. {base_summary}",
        fields,
        highlights,
        deadlines,
        action_items,
        risks,
        evidence,
        _recommended_actions(document_id, filename, deadlines, action_items, related_entity_type, related_entity_id),
        compare_prompt,
        knowledge_base_focus_query_for_document_type(classification.document_type),
        disclaimer_required,
        False,
    )


def analyze_document_intelligence(db: Session, *, document_id: str, query: str, related_entity_type: str | None = None, related_entity_id: int | None = None) -> DocumentExtractionSummary:
    resolved_id, filename, raw_text = _resolve_document_record(db, document_id)
    return analyze_document_text(
        document_id=resolved_id,
        filename=filename,
        raw_text=raw_text,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )


def build_document_intelligence_answer(result: DocumentExtractionSummary, *, query: str, tasks_staged: bool = False) -> str:
    if result.ocr_required:
        return append_legal_disclaimer(
            format_operator_response(
                summary=result.summary,
                next_steps=["Run OCR or provide cleaner extracted text so I can inspect the document reliably."],
            )
        )
    normalized = query.lower()
    summary_line = f"This looks like a {document_type_label(result.document_type).lower()} ({round(result.confidence * 100)}% confidence). {result.summary}"
    what_matters: list[str] = []
    next_steps: list[str] = []
    if any(term in normalized for term in ("what kind", "what is this", "is this a", "document type")) and result.classification_signals:
        what_matters.append(f"Type signals: {', '.join(result.classification_signals[:3])}.")
    if result.key_highlights:
        for item in result.key_highlights[:5]:
            what_matters.append(f"{item.label}: {item.value}")
    if any(term in normalized for term in ("date", "deadline", "contingenc", "closing", "key dates")) and result.deadlines:
        for item in result.deadlines[:4]:
            what_matters.append(f"{item.title}: {item.date or 'date not clear'}. {item.description}")
    elif result.deadlines and result.document_type in {"purchase_agreement", "addendum"}:
        for item in result.deadlines[:3]:
            what_matters.append(f"{item.title}: {item.date or 'date not clear'}")
    if any(term in normalized for term in ("repair", "issue", "concern", "pay attention", "matters", "fees", "cost", "disclosure")) and result.action_items:
        for item in result.action_items[:3]:
            what_matters.append(f"{item.title}: {item.description}")
    elif result.action_items and not result.deadlines:
        for item in result.action_items[:2]:
            next_steps.append(f"{item.title}: {item.description}")
    if result.risks_or_uncertainties:
        for item in result.risks_or_uncertainties[:3]:
            what_matters.append(f"Verify: {item}")
    if tasks_staged and result.recommended_actions:
        next_steps.append("I staged follow-up tasks for review before anything is created.")
    answer = format_operator_response(
        summary=summary_line,
        what_matters=what_matters[:5],
        next_steps=next_steps[:4],
    )
    if result.disclaimer_required:
        answer = append_legal_disclaimer(answer)
    return answer


def serialize_document_intelligence(result: DocumentExtractionSummary) -> dict[str, object]:
    return {
        "type": "document_intelligence",
        "document_id": result.document_id,
        "filename": result.filename,
        "document_type": result.document_type,
        "document_type_label": document_type_label(result.document_type),
        "confidence": result.confidence,
        "classification_signals": list(result.classification_signals),
        "summary": result.summary,
        "extracted_fields": result.extracted_fields,
        "key_highlights": [{"label": item.label, "value": item.value} for item in result.key_highlights],
        "deadlines": [{"title": item.title, "date": item.date, "description": item.description} for item in result.deadlines],
        "action_items": [{"title": item.title, "description": item.description, "priority": item.priority} for item in result.action_items],
        "risks_or_uncertainties": list(result.risks_or_uncertainties),
        "evidence_snippets": list(result.evidence_snippets),
        "recommended_actions": list(result.recommended_actions),
        "compare_prompt": result.compare_prompt,
        "compare_focus_query": result.compare_focus_query,
        "disclaimer_required": result.disclaimer_required,
        "ocr_required": result.ocr_required,
    }
