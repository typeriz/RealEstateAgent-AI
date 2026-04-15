from __future__ import annotations

import base64
import json
import io
import re
from html import escape as html_escape
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4
from typing import Literal
from textwrap import wrap

from sqlalchemy.orm import Session

from app.models.assistant_proposal_sheet import AssistantProposalSheet
from app.services.downloads import create_managed_download


def clamp_number(value: float, minimum: float = 0) -> float:
    return max(float(value or 0), minimum)


def calculate_loan_amount(home_price: float, down_payment: float) -> float:
    return clamp_number(home_price - down_payment)


def calculate_down_payment_percent(home_price: float, down_payment: float) -> float:
    if home_price <= 0:
        return 0
    return (down_payment / home_price) * 100


def calculate_monthly_principal_and_interest(loan_amount: float, annual_rate_percent: float, term_years: int) -> float:
    principal = clamp_number(loan_amount)
    total_payments = max(int(term_years) * 12, 1)
    monthly_rate = clamp_number(annual_rate_percent) / 100 / 12
    if monthly_rate == 0:
        return principal / total_payments
    factor = (1 + monthly_rate) ** total_payments
    return principal * ((monthly_rate * factor) / (factor - 1))


def estimate_mortgage_scenario(
    *,
    home_price: float,
    down_payment: float,
    annual_rate_percent: float,
    term_years: int,
    annual_taxes: float = 0,
    annual_insurance: float = 0,
    monthly_pmi: float = 0,
    monthly_hoa: float = 0,
) -> dict[str, float]:
    loan_amount = calculate_loan_amount(home_price, down_payment)
    principal_and_interest = calculate_monthly_principal_and_interest(loan_amount, annual_rate_percent, term_years)
    monthly_taxes = clamp_number(annual_taxes) / 12
    monthly_insurance = clamp_number(annual_insurance) / 12
    total_monthly_payment = principal_and_interest + monthly_taxes + monthly_insurance + clamp_number(monthly_pmi) + clamp_number(monthly_hoa)
    total_interest = (principal_and_interest * term_years * 12) - loan_amount
    return {
        "loan_amount": loan_amount,
        "down_payment_percent": calculate_down_payment_percent(home_price, down_payment),
        "principal_and_interest": principal_and_interest,
        "total_monthly_payment": total_monthly_payment,
        "monthly_taxes": monthly_taxes,
        "monthly_insurance": monthly_insurance,
        "total_interest": total_interest,
    }


def calculate_dti(gross_monthly_income: float, monthly_debt_payments: float, proposed_housing_payment: float) -> dict[str, float | str]:
    if gross_monthly_income <= 0:
        return {
            "front_end_ratio": 0,
            "back_end_ratio": 0,
            "interpretation": "Add monthly income to calculate DTI.",
        }
    front_end_ratio = (proposed_housing_payment / gross_monthly_income) * 100
    back_end_ratio = ((monthly_debt_payments + proposed_housing_payment) / gross_monthly_income) * 100
    interpretation = "Strong affordability profile."
    if back_end_ratio >= 43:
        interpretation = "Higher DTI. Review compensating factors and product fit carefully."
    elif back_end_ratio >= 36:
        interpretation = "Moderate DTI. Likely workable, but structure matters."
    return {
        "front_end_ratio": front_end_ratio,
        "back_end_ratio": back_end_ratio,
        "interpretation": interpretation,
    }


def calculate_ltv(property_value: float, loan_amount: float) -> dict[str, float | str]:
    if property_value <= 0:
        return {"ltv": 0, "band": "Enter property value to calculate leverage."}
    ltv = (loan_amount / property_value) * 100
    band = "Under 80%: typically strongest leverage profile."
    if ltv >= 95:
        band = "High leverage: expect tighter overlays and insurance considerations."
    elif ltv >= 80:
        band = "80%+: mortgage insurance may apply depending on product."
    return {"ltv": ltv, "band": band}


def estimate_closing_costs(loan_amount: float, low_percent: float, high_percent: float) -> dict[str, float]:
    low = clamp_number(loan_amount) * (clamp_number(low_percent) / 100)
    high = clamp_number(loan_amount) * (clamp_number(high_percent) / 100)
    return {"low": low, "mid": (low + high) / 2, "high": high}


def amortized_balance(loan_amount: float, annual_rate_percent: float, term_years: int, paid_months: int) -> float:
    monthly_payment = calculate_monthly_principal_and_interest(loan_amount, annual_rate_percent, term_years)
    monthly_rate = clamp_number(annual_rate_percent) / 100 / 12
    if monthly_rate == 0:
        return max(loan_amount - monthly_payment * paid_months, 0)
    growth = (1 + monthly_rate) ** paid_months
    return loan_amount * growth - monthly_payment * ((growth - 1) / monthly_rate)


def compare_arm_products(
    loan_amount: float,
    *,
    fixed30_rate: float,
    arm5_rate: float,
    arm7_rate: float,
    arm10_rate: float,
) -> dict[str, dict[str, float]]:
    fixed30_payment = calculate_monthly_principal_and_interest(loan_amount, fixed30_rate, 30)
    arm5_payment = calculate_monthly_principal_and_interest(loan_amount, arm5_rate, 30)
    arm7_payment = calculate_monthly_principal_and_interest(loan_amount, arm7_rate, 30)
    arm10_payment = calculate_monthly_principal_and_interest(loan_amount, arm10_rate, 30)
    return {
        "fixed30": {
            "rate": fixed30_rate,
            "payment": fixed30_payment,
            "interest": fixed30_payment * 30 * 12 - loan_amount,
        },
        "arm5": {
            "rate": arm5_rate,
            "payment": arm5_payment,
            "interest": arm5_payment * 60 - (loan_amount - amortized_balance(loan_amount, arm5_rate, 30, 60)),
        },
        "arm7": {
            "rate": arm7_rate,
            "payment": arm7_payment,
            "interest": arm7_payment * 84 - (loan_amount - amortized_balance(loan_amount, arm7_rate, 30, 84)),
        },
        "arm10": {
            "rate": arm10_rate,
            "payment": arm10_payment,
            "interest": arm10_payment * 120 - (loan_amount - amortized_balance(loan_amount, arm10_rate, 30, 120)),
        },
    }


@dataclass
class ProposalSheetResult:
    proposal_id: str
    file_name: str
    summary: str
    csv_content: str
    workbook_download_id: str | None = None
    pdf_download_id: str | None = None


def _currency(value: float) -> str:
    return f"${value:,.0f}"


def _percent(value: float) -> str:
    return f"{value:.2f}%"


def _proposal_file_name(client_name: str | None) -> str:
    slug = (client_name or "client").strip().lower().replace(" ", "-")
    slug = "".join(ch for ch in slug if ch.isalnum() or ch in {"-", "_"}) or "client"
    return f"{slug}-proposal-workbook.xls"


def _proposal_variant_label(variant: Literal["buyer", "agent", "refinance"]) -> str:
    return {
        "buyer": "Buyer Proposal",
        "agent": "Agent Comparison",
        "refinance": "Refinance Review",
    }[variant]


def _render_metric_cards(metrics: list[tuple[str, str, str]]) -> str:
    return "".join(
        f"""
        <div class="metric">
          <span>{html_escape(label)}</span>
          <strong>{html_escape(value)}</strong>
          <small>{html_escape(hint)}</small>
        </div>
        """
        for label, value, hint in metrics
    )


def _render_table(title: str, headers: list[str], rows: list[list[str]]) -> str:
    header_html = "".join(f"<th>{html_escape(item)}</th>" for item in headers)
    body_rows = []
    for row in rows:
        body_rows.append("<tr>" + "".join(f"<td>{html_escape(cell)}</td>" for cell in row) + "</tr>")
    return f"""
      <section class="section">
        <div class="section-head">{html_escape(title)}</div>
        <table class="sheet-table">
          <thead><tr>{header_html}</tr></thead>
          <tbody>{''.join(body_rows)}</tbody>
        </table>
      </section>
    """


def _encode_payload(payload: dict[str, object]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_payload(blob: str) -> dict[str, object]:
    decoded = base64.urlsafe_b64decode(blob.encode("ascii"))
    payload = json.loads(decoded.decode("utf-8"))
    return payload if isinstance(payload, dict) else {}


def _proposal_payload_from_html(content: str) -> dict[str, object] | None:
    match = re.search(r"<!--PROPOSAL_DATA:([A-Za-z0-9_\-=/]+)-->", content)
    if not match:
        return None
    try:
        return _decode_payload(match.group(1))
    except Exception:
        return None


def _proposal_pdf_bytes(payload: dict[str, object]) -> bytes:
    def escape_pdf(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def line_items(text: str, width: int = 86) -> list[str]:
        chunks = wrap(text, width=width, break_long_words=False, break_on_hyphens=False)
        return chunks or [""]
    def table_lines(rows: list[list[str]], prefix: str) -> list[str]:
        return [f"{prefix} " + " | ".join(str(cell) for cell in row) for row in rows if isinstance(row, list)]

    title = str(payload.get("title") or "Mortgage proposal")
    variant_label = str(payload.get("variant_label") or "Finance proposal")
    client_name = str(payload.get("client_name") or "Client")
    selection_note = str(payload.get("selection_note") or "")
    summary = str(payload.get("summary") or "")
    metrics = payload.get("metrics") or []
    scenario_rows = payload.get("scenario_rows") or []
    comparison_rows = payload.get("comparison_rows") or []
    variant_rows = payload.get("variant_rows") or []
    generated_at = str(payload.get("generated_at") or "")

    lines: list[tuple[str, int, str]] = []
    lines.append(("F2", 20, variant_label))
    lines.append(("F1", 12, f"{title} | Prepared for {client_name}"))
    lines.append(("F1", 10, f"Generated {generated_at}"))
    lines.append(("F2", 13, "Snapshot"))
    for wrapped in line_items(selection_note, width=88):
        lines.append(("F1", 11, wrapped))
    for metric in metrics:
        if isinstance(metric, dict):
            lines.append(("F1", 11, f"{metric.get('label')}: {metric.get('value')} - {metric.get('hint')}"))
    lines.append(("F2", 13, "Primary Scenario"))
    for row in table_lines(scenario_rows, "-"):
        for wrapped in line_items(row, width=92):
            lines.append(("F1", 10, wrapped))
    lines.append(("F2", 13, "Fixed and ARM Comparison"))
    for row in table_lines(comparison_rows, "-"):
        for wrapped in line_items(row, width=92):
            lines.append(("F1", 10, wrapped))
    lines.append(("F2", 13, "Variant Notes"))
    for row in table_lines(variant_rows, "-"):
        for wrapped in line_items(row, width=92):
            lines.append(("F1", 10, wrapped))
    lines.append(("F2", 13, "Summary"))
    for wrapped in line_items(summary, width=92):
        lines.append(("F1", 10, wrapped))
    lines.append(("F2", 13, "Advisor note"))
    lines.append(("F1", 10, "Use the workbook to walk clients from comfort to flexibility without changing screens."))
    lines.append(("F2", 13, "Disclaimer"))
    lines.append(("F1", 10, "Figures are estimates and should be verified with lender disclosures and current market pricing before presentation."))

    content_commands = ["BT", "1 0 0 1 48 748 Tm", "/F2 20 Tf", "14 TL"]
    current_font = None
    current_size = None
    for font, size, text in lines:
        if current_font != font or current_size != size:
            content_commands.append(f"/{font} {size} Tf")
            content_commands.append(f"{max(size + 4, 12)} TL")
            current_font = font
            current_size = size
        content_commands.append(f"({escape_pdf(text)}) Tj")
        content_commands.append("T*")
    content_commands.append("ET")
    content = "\n".join(content_commands)

    objects: list[bytes] = []

    def add_object(content_text: str) -> int:
        objects.append(content_text.encode("utf-8"))
        return len(objects)

    font_id = add_object("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_object("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    content_id = add_object(f"<< /Length {len(content.encode('utf-8'))} >>\nstream\n{content}\nendstream")
    pages_object_id = len(objects) + 2
    page_id = add_object(f"<< /Type /Page /Parent {pages_object_id} 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 {font_id} 0 R /F2 {font_bold_id} 0 R >> >> /Contents {content_id} 0 R >>")
    pages_id = add_object(f"<< /Type /Pages /Kids [{page_id} 0 R] /Count 1 >>")
    catalog_id = add_object(f"<< /Type /Catalog /Pages {pages_id} 0 R >>")

    pdf = io.BytesIO()
    pdf.write(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(pdf.tell())
        pdf.write(f"{index} 0 obj\n".encode("utf-8"))
        pdf.write(obj)
        pdf.write(b"\nendobj\n")
    xref_offset = pdf.tell()
    pdf.write(f"xref\n0 {len(objects)+1}\n".encode("utf-8"))
    pdf.write(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.write(f"{offset:010d} 00000 n \n".encode("utf-8"))
    pdf.write(f"trailer\n<< /Size {len(objects)+1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode("utf-8"))
    return pdf.getvalue()


def _render_proposal_workbook(
    *,
    title: str,
    client_name: str | None,
    recipient_email: str | None,
    variant: Literal["buyer", "agent", "refinance"],
    home_price: float,
    down_payment: float,
    annual_rate_percent: float,
    term_years: int,
    annual_taxes: float,
    annual_insurance: float,
    monthly_pmi: float,
    monthly_hoa: float,
    fixed30_rate: float,
    arm5_rate: float,
    arm7_rate: float,
    arm10_rate: float,
    current_loan_balance: float | None,
    current_rate_percent: float | None,
    current_term_years: int | None,
    current_monthly_payment: float | None,
    scenario: dict[str, float],
    arm_rates: dict[str, dict[str, float]],
) -> str:
    now = datetime.now(timezone.utc)
    payment_gap = arm_rates["fixed30"]["payment"] - scenario["principal_and_interest"]
    selected_total = scenario["total_monthly_payment"]
    selected_cash_to_close = down_payment + estimate_closing_costs(scenario["loan_amount"], 2, 5)["mid"]
    workbook_title = _proposal_variant_label(variant)

    if variant == "refinance":
        refinance_payment = current_monthly_payment
        if refinance_payment is None and current_loan_balance and current_rate_percent and current_term_years:
            refinance_payment = calculate_monthly_principal_and_interest(current_loan_balance, current_rate_percent, current_term_years)
    else:
        refinance_payment = None

    scenario_rows = [
        ["Home price", _currency(home_price)],
        ["Down payment", _currency(down_payment)],
        ["Down payment %", f"{scenario['down_payment_percent']:.1f}%"],
        ["Loan amount", _currency(scenario["loan_amount"])],
        ["Selected rate", _percent(annual_rate_percent)],
        ["Term", f"{term_years} years"],
        ["Principal + interest", _currency(scenario["principal_and_interest"])],
        ["Taxes / month", _currency(scenario["monthly_taxes"])],
        ["Insurance / month", _currency(scenario["monthly_insurance"])],
        ["PMI / month", _currency(monthly_pmi)],
        ["HOA / month", _currency(monthly_hoa)],
        ["Total monthly payment", _currency(selected_total)],
        ["Estimated total interest", _currency(scenario["total_interest"])],
    ]

    comparison_rows = [
        ["Selected Structure", _percent(annual_rate_percent), _currency(scenario["principal_and_interest"]), _currency(scenario["total_interest"]), "Current scenario"],
        ["30-Year Fixed", _percent(arm_rates["fixed30"]["rate"]), _currency(arm_rates["fixed30"]["payment"]), _currency(arm_rates["fixed30"]["interest"]), f"vs selected: {_currency(arm_rates['fixed30']['payment'] - scenario['principal_and_interest'])}"],
        ["5-Year ARM", _percent(arm_rates["arm5"]["rate"]), _currency(arm_rates["arm5"]["payment"]), _currency(arm_rates["arm5"]["interest"]), "Intro payment view"],
        ["7-Year ARM", _percent(arm_rates["arm7"]["rate"]), _currency(arm_rates["arm7"]["payment"]), _currency(arm_rates["arm7"]["interest"]), "Middle-ground intro rate"],
        ["10-Year ARM", _percent(arm_rates["arm10"]["rate"]), _currency(arm_rates["arm10"]["payment"]), _currency(arm_rates["arm10"]["interest"]), "Longest intro window"],
    ]

    variant_rows: list[list[str]]
    if variant == "buyer":
        variant_rows = [
            ["Buyer-friendly summary", f"Lead with the total monthly payment, cash to close, and the tradeoff between payment stability and leverage."],
            ["Estimated cash to close", _currency(selected_cash_to_close)],
            ["Best talking point", "Use the 30-year fixed vs ARM comparison to frame comfort, flexibility, and future payment risk."],
        ]
    elif variant == "agent":
        variant_rows = [
            ["Agent-facing comparison", "Use the payment gap and product spread to position financing options quickly in client conversations."],
            ["Best talking point", f"30-year fixed payment gap vs selected structure: {_currency(payment_gap)}."],
            ["Conversation angle", "Frame fixed versus ARM choices alongside leverage, monthly savings, and qualification comfort."],
        ]
    else:
        variant_rows = [
            ["Current loan balance", _currency(current_loan_balance or scenario["loan_amount"])],
            ["Current rate", _percent(current_rate_percent or annual_rate_percent)],
            ["Current payment", _currency(refinance_payment or scenario["principal_and_interest"])],
            ["New payment", _currency(scenario["principal_and_interest"])],
            ["Payment delta", _currency((refinance_payment or scenario["principal_and_interest"]) - scenario["principal_and_interest"])],
            ["Refinance angle", "Show break-even potential and keep the proposed structure side-by-side with the existing loan."],
        ]

    selection_note = "Branded finance workbook with side-by-side scenarios, fixed/ARM comparisons, and client-ready notes."
    if variant == "refinance":
        selection_note = "Refinance-focused workbook comparing current payment versus the proposed structure and intro rate options."
    elif variant == "agent":
        selection_note = "Agent-facing workbook optimized for quick client explanations and side-by-side product positioning."

    metrics_payload = [
        {"label": "Loan", "value": _currency(scenario["loan_amount"]), "hint": "Current loan amount"},
        {"label": "Payment", "value": _currency(selected_total), "hint": "Estimated total monthly payment"},
        {"label": "LTV", "value": _percent(calculate_down_payment_percent(home_price, down_payment if home_price else 0)), "hint": "Initial leverage"},
        {"label": "Cash to close", "value": _currency(selected_cash_to_close), "hint": "Down payment plus estimated closing costs"},
    ]
    summary = (
        f"Prepared a branded workbook for {client_name or 'the client'} with estimated "
        f"{_currency(scenario['total_monthly_payment'])} total monthly payment on a {_currency(scenario['loan_amount'])} loan, fixed/ARM comparisons, and client-ready notes."
    )
    payload = {
        "title": title,
        "variant": variant,
        "variant_label": workbook_title,
        "client_name": client_name or "Client",
        "recipient_email": recipient_email,
        "selection_note": selection_note,
        "summary": summary,
        "generated_at": now.isoformat(),
        "metrics": metrics_payload,
        "scenario_rows": scenario_rows,
        "comparison_rows": comparison_rows,
        "variant_rows": variant_rows,
    }

    return f"""
    <!doctype html>
    <html>
      <head>
        <meta charset="utf-8" />
        <style>
          :root {{
            color-scheme: dark;
            --bg: #14161a;
            --panel: #1d2026;
            --panel-soft: #252932;
            --border: rgba(255,255,255,.10);
            --text: #f5f1ea;
            --muted: rgba(245,241,234,.72);
            --accent: #f2b21f;
          }}
          body {{
            margin: 0;
            padding: 28px;
            background: linear-gradient(180deg, #101215 0%, #171a1f 100%);
            color: var(--text);
            font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
          }}
          .sheet {{
            max-width: 1120px;
            margin: 0 auto;
            border: 1px solid var(--border);
            border-radius: 28px;
            overflow: hidden;
            background: rgba(18,20,24,.96);
            box-shadow: 0 24px 80px rgba(0,0,0,.35);
          }}
          .hero {{
            padding: 30px 32px 24px;
            background: radial-gradient(circle at top left, rgba(242,178,31,.18), transparent 34%), linear-gradient(180deg, rgba(255,255,255,.04), rgba(255,255,255,0));
            border-bottom: 1px solid var(--border);
          }}
          .eyebrow {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            font-size: 12px;
            letter-spacing: .18em;
            text-transform: uppercase;
            color: var(--accent);
            margin-bottom: 14px;
          }}
          h1 {{
            margin: 0;
            font-size: 34px;
            line-height: 1;
            letter-spacing: -.05em;
          }}
          .subtitle {{
            margin: 14px 0 0;
            color: var(--muted);
            font-size: 16px;
            line-height: 1.6;
            max-width: 840px;
          }}
          .meta {{
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 12px;
            margin-top: 24px;
          }}
          .metric {{
            padding: 14px;
            border-radius: 18px;
            background: rgba(255,255,255,.03);
            border: 1px solid var(--border);
            min-width: 0;
          }}
          .metric span {{
            display: block;
            color: var(--muted);
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: .12em;
          }}
          .metric strong {{
            display: block;
            margin-top: 8px;
            font-size: 22px;
          }}
          .metric small {{
            display: block;
            margin-top: 6px;
            color: var(--muted);
            line-height: 1.45;
          }}
          .body {{
            padding: 24px 32px 30px;
          }}
          .section {{
            margin-top: 18px;
          }}
          .section-head {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
            margin-bottom: 10px;
            color: var(--accent);
            font-size: 12px;
            letter-spacing: .16em;
            text-transform: uppercase;
          }}
          .section-card {{
            padding: 16px;
            border-radius: 20px;
            border: 1px solid var(--border);
            background: rgba(255,255,255,.03);
          }}
          .section-note {{
            color: var(--muted);
            line-height: 1.6;
            margin: 0;
          }}
          .sheet-table {{
            width: 100%;
            border-collapse: collapse;
            overflow: hidden;
            border-radius: 18px;
            border: 1px solid var(--border);
            background: rgba(255,255,255,.02);
          }}
          .sheet-table th,
          .sheet-table td {{
            padding: 12px 14px;
            border-bottom: 1px solid rgba(255,255,255,.06);
            text-align: left;
            vertical-align: top;
            font-size: 13px;
          }}
          .sheet-table th {{
            color: var(--accent);
            background: rgba(242,178,31,.08);
            text-transform: uppercase;
            letter-spacing: .08em;
            font-size: 11px;
          }}
          .sheet-table tr:last-child td {{
            border-bottom: none;
          }}
          .columns {{
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 14px;
          }}
          .callout {{
            padding: 16px;
            border-radius: 18px;
            border: 1px solid rgba(242,178,31,.24);
            background: rgba(242,178,31,.08);
          }}
          .callout strong {{
            display: block;
            margin-bottom: 8px;
          }}
          .footnote {{
            margin-top: 16px;
            color: var(--muted);
            font-size: 12px;
            line-height: 1.5;
          }}
          @media (max-width: 900px) {{
            .meta,
            .columns {{
              grid-template-columns: 1fr 1fr;
            }}
          }}
          @media (max-width: 640px) {{
            body {{ padding: 12px; }}
            .hero,
            .body {{ padding: 18px; }}
            .meta,
            .columns {{
              grid-template-columns: 1fr;
            }}
            h1 {{ font-size: 28px; }}
          }}
        </style>
      </head>
      <body>
        <div class="sheet">
          <div class="hero">
            <div class="eyebrow">{html_escape(workbook_title)} | {html_escape(title)}</div>
            <h1>{html_escape(title)}</h1>
            <p class="subtitle">
              {html_escape(selection_note)} This workbook is formatted for Excel-compatible download and email attachment delivery.
            </p>
            <div class="meta">
              {_render_metric_cards([
                ("Client", client_name or "Client", recipient_email or "Ready to email"),
                ("Scenario", f"{_currency(home_price)} home", f"{scenario['down_payment_percent']:.1f}% down payment"),
                ("Monthly payment", _currency(selected_total), f"{_percent(annual_rate_percent)} rate | {term_years} years"),
                ("Generated", now.strftime("%b %d, %Y"), "Assistant-built proposal"),
              ])}
            </div>
          </div>
          <div class="body">
            <div class="columns">
              <div class="section-card">
                <div class="section-head">Key Snapshot</div>
                <p class="section-note">{html_escape(selection_note)}</p>
                <div class="footnote">
                  Use this as a talking-points sheet for buyers, agents, and refinance conversations. It includes the selected structure and comparison options in one document.
                </div>
              </div>
              <div class="callout">
                <strong>Advisor note</strong>
                <div class="section-note">
                  Lead with total monthly payment, cash to close, and the payment spread between fixed and ARM structures.
                </div>
              </div>
            </div>
            {_render_table("Primary Scenario", ["Metric", "Value"], scenario_rows)}
            {_render_table("Fixed and ARM Comparison", ["Structure", "Rate", "Monthly P&I", "Interest View", "Talking Point"], comparison_rows)}
            {_render_table("Variant Notes", ["Item", "Value"], variant_rows)}
            <div class="section-card">
              <div class="section-head">Why this works</div>
              <p class="section-note">
                The selected scenario and each comparison option stay together in one workbook so you can walk clients from comfort to flexibility without changing screens.
              </p>
            </div>
            <div class="footnote">
              Prepared by the command center finance assistant. Figures are estimates and should be verified with lender disclosures and current market pricing before presentation.
            </div>
          </div>
        </div>
        <!--PROPOSAL_DATA:{_encode_payload(payload)}-->
      </body>
    </html>
    """


def list_proposal_sheets_for_draft(db: Session, draft_id: str) -> list[AssistantProposalSheet]:
    return (
        db.query(AssistantProposalSheet)
        .filter(AssistantProposalSheet.draft_id == draft_id)
        .order_by(AssistantProposalSheet.created_at.asc())
        .all()
    )


def get_proposal_sheet(db: Session, proposal_id: str, *, user_id: int | None = None) -> AssistantProposalSheet | None:
    query = db.query(AssistantProposalSheet).filter(AssistantProposalSheet.id == proposal_id)
    if user_id is not None:
        query = query.filter(AssistantProposalSheet.user_id == user_id)
    return query.first()


def link_proposal_sheet_to_draft(db: Session, proposal_id: str, draft_id: str) -> AssistantProposalSheet | None:
    proposal = get_proposal_sheet(db, proposal_id)
    if proposal is None:
        return None
    proposal.draft_id = draft_id
    db.commit()
    db.refresh(proposal)
    return proposal


def serialize_proposal_sheet(sheet: AssistantProposalSheet) -> dict[str, str | None]:
    file_name = sheet.file_name if sheet.file_name.lower().endswith(".xls") else f"{sheet.file_name.rsplit('.', 1)[0]}.xls"
    return {
        "id": sheet.id,
        "draft_id": sheet.draft_id,
        "title": sheet.title,
        "client_name": sheet.client_name,
        "recipient_email": sheet.recipient_email,
        "file_name": file_name,
        "summary": sheet.summary,
        "download_path": f"/integrations/mail/proposals/{sheet.id}/download",
    }


def create_proposal_sheet(
    db: Session,
    *,
    title: str,
    client_name: str | None,
    recipient_email: str | None,
    variant: Literal["buyer", "agent", "refinance"] = "buyer",
    home_price: float,
    down_payment: float,
    annual_rate_percent: float,
    term_years: int,
    annual_taxes: float = 0,
    annual_insurance: float = 0,
    monthly_pmi: float = 0,
    monthly_hoa: float = 0,
    fixed30_rate: float | None = None,
    arm5_rate: float | None = None,
    arm7_rate: float | None = None,
    arm10_rate: float | None = None,
    current_loan_balance: float | None = None,
    current_rate_percent: float | None = None,
    current_term_years: int | None = None,
    current_monthly_payment: float | None = None,
    draft_id: str | None = None,
    user_id: int | None = None,
    team_id: int | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> ProposalSheetResult:
    scenario = estimate_mortgage_scenario(
        home_price=home_price,
        down_payment=down_payment,
        annual_rate_percent=annual_rate_percent,
        term_years=term_years,
        annual_taxes=annual_taxes,
        annual_insurance=annual_insurance,
        monthly_pmi=monthly_pmi,
        monthly_hoa=monthly_hoa,
    )
    loan_amount = scenario["loan_amount"]
    arm_rates = compare_arm_products(
        loan_amount,
        fixed30_rate=fixed30_rate if fixed30_rate is not None else annual_rate_percent,
        arm5_rate=arm5_rate if arm5_rate is not None else max(annual_rate_percent - 0.75, 0),
        arm7_rate=arm7_rate if arm7_rate is not None else max(annual_rate_percent - 0.55, 0),
        arm10_rate=arm10_rate if arm10_rate is not None else max(annual_rate_percent - 0.35, 0),
    )
    csv_content = _render_proposal_workbook(
        title=title,
        client_name=client_name,
        recipient_email=recipient_email,
        variant=variant,
        home_price=home_price,
        down_payment=down_payment,
        annual_rate_percent=annual_rate_percent,
        term_years=term_years,
        annual_taxes=annual_taxes,
        annual_insurance=annual_insurance,
        monthly_pmi=monthly_pmi,
        monthly_hoa=monthly_hoa,
        fixed30_rate=fixed30_rate if fixed30_rate is not None else annual_rate_percent,
        arm5_rate=arm5_rate if arm5_rate is not None else max(annual_rate_percent - 0.75, 0),
        arm7_rate=arm7_rate if arm7_rate is not None else max(annual_rate_percent - 0.55, 0),
        arm10_rate=arm10_rate if arm10_rate is not None else max(annual_rate_percent - 0.35, 0),
        current_loan_balance=current_loan_balance,
        current_rate_percent=current_rate_percent,
        current_term_years=current_term_years,
        current_monthly_payment=current_monthly_payment,
        scenario=scenario,
        arm_rates=arm_rates,
    )

    proposal_id = uuid4().hex
    file_name = _proposal_file_name(client_name)
    summary_suffix = {
        "buyer": "buyer-friendly payment guidance",
        "agent": "agent-facing product comparison",
        "refinance": "refinance payment comparison",
    }[variant]
    summary = (
        f"Prepared a branded workbook for {client_name or 'the client'} with estimated "
        f"{_currency(scenario['total_monthly_payment'])} total monthly payment on a {_currency(loan_amount)} loan, fixed/ARM comparisons, and {summary_suffix}."
    )

    row = AssistantProposalSheet(
        id=proposal_id,
        user_id=user_id,
        draft_id=draft_id,
        title=title,
        client_name=client_name,
        recipient_email=recipient_email,
        file_name=file_name,
        summary=summary,
        csv_content=csv_content,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    workbook_download = create_managed_download(
        db,
        filename=file_name,
        original_filename=file_name,
        content=row.csv_content.encode("utf-8"),
        mime_type="application/vnd.ms-excel",
        category="spreadsheet",
        source_label="finance_export",
        created_by="assistant",
        team_id=team_id,
        user_id=user_id,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        tags=["finance", "proposal", variant],
    )
    proposal_payload = _proposal_payload_from_html(row.csv_content)
    pdf_download_id: str | None = None
    if proposal_payload is not None:
        pdf_name = f"{file_name.rsplit('.', 1)[0]}.pdf"
        pdf_download = create_managed_download(
            db,
            filename=pdf_name,
            original_filename=pdf_name,
            content=_proposal_pdf_bytes(proposal_payload),
            mime_type="application/pdf",
            category="pdf",
            source_label="finance_export",
            created_by="assistant",
            team_id=team_id,
            user_id=user_id,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            tags=["finance", "proposal", variant],
        )
        pdf_download_id = pdf_download.id
    return ProposalSheetResult(
        proposal_id=row.id,
        file_name=row.file_name,
        summary=row.summary or summary,
        csv_content=row.csv_content,
        workbook_download_id=workbook_download.id,
        pdf_download_id=pdf_download_id,
    )
