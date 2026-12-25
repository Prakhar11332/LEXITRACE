"""Contract executive summary and downloadable PDF report generation."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_contract_summary(
    filename: str,
    page_count: int,
    risks: list[dict],
    contradictions: list[dict],
    obligations: list[dict],
    entities: dict,
) -> dict:
    """Create a structured summary dictionary covering all modules."""
    risk_counts = {"High": 0, "Medium": 0, "Low": 0}
    category_counts: dict[str, int] = {}
    one_sided_count = 0

    for r in risks:
        level = r.get("risk_level", "Low")
        risk_counts[level] = risk_counts.get(level, 0) + 1
        cat = r.get("category", "Other")
        category_counts[cat] = category_counts.get(cat, 0) + 1
        if r.get("one_sided"):
            one_sided_count += 1

    parties = entities.get("parties") or []
    dates = entities.get("dates") or []
    amounts = entities.get("amounts") or []

    highlights = [
        f"Analyzed {len(risks)} clauses across {page_count} page(s) of {filename}.",
        f"Risk breakdown: {risk_counts['High']} High, {risk_counts['Medium']} Medium, {risk_counts['Low']} Low"
        + (f", including {one_sided_count} potentially one-sided clause(s)." if one_sided_count else "."),
        f"Detected {len(contradictions)} potential cross-clause contradiction(s).",
        f"Extracted {len(obligations)} obligation/prohibition/entitlement sentence(s).",
    ]
    if parties:
        highlights.append(f"Parties mentioned: {', '.join(parties[:4])}.")
    if dates:
        highlights.append(f"Key dates referenced: {', '.join(dates[:4])}.")
    if amounts:
        highlights.append(f"Key monetary amounts: {', '.join(amounts[:4])}.")

    return {
        "filename": filename,
        "page_count": page_count,
        "clause_count": len(risks),
        "risk_counts": risk_counts,
        "category_counts": category_counts,
        "one_sided_count": one_sided_count,
        "contradiction_count": len(contradictions),
        "obligation_count": len(obligations),
        "entities": entities,
        "highlights": highlights,
        "disclaimer": "Not legal advice. LexiTrace provides automated document analysis for informational purposes only.",
    }


def generate_pdf_report(analysis_result: dict) -> bytes:
    """Render a clean downloadable PDF report summarizing all LexiTrace findings."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
        title=f"LexiTrace Report - {analysis_result.get('filename', 'Document')}",
    )

    navy = colors.HexColor("#10213A")
    gold = colors.HexColor("#A88438")
    slate = colors.HexColor("#475569")
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LTTitle",
        parent=styles["Title"],
        textColor=navy,
        fontName="Times-Bold",
        fontSize=22,
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "LTH2",
        parent=styles["Heading2"],
        textColor=navy,
        fontName="Times-Bold",
        fontSize=13,
        spaceBefore=14,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "LTBody",
        parent=styles["BodyText"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#1E293B"),
    )
    disclaimer_style = ParagraphStyle(
        "LTDisclaimer",
        parent=styles["BodyText"],
        fontSize=8.5,
        textColor=slate,
        spaceAfter=10,
    )

    summary = analysis_result.get("summary", {})
    filename = escape(str(analysis_result.get("filename", "Document")))
    story = [
        Paragraph("LexiTrace Legal Analysis Report", title_style),
        Paragraph(f"Document: <b>{filename}</b>", body_style),
        Paragraph(
            "<i>Not legal advice. Automated NLP analysis for review assistance only.</i>",
            disclaimer_style,
        ),
        Paragraph("Executive Summary", h2_style),
    ]

    for bullet in summary.get("highlights", []):
        story.append(Paragraph(f"&bull; {escape(str(bullet))}", body_style))
    story.append(Spacer(1, 8))

    rc = summary.get("risk_counts", {})
    stat_table = Table(
        [
            ["Total Clauses", "High Risk", "Medium Risk", "Low Risk", "Contradictions", "Obligations"],
            [
                str(summary.get("clause_count", 0)),
                str(rc.get("High", 0)),
                str(rc.get("Medium", 0)),
                str(rc.get("Low", 0)),
                str(summary.get("contradiction_count", 0)),
                str(summary.get("obligation_count", 0)),
            ],
        ],
        colWidths=[1.15 * inch] * 6,
    )
    stat_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8F6F1")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(stat_table)

    # Top Risky Clauses
    risks = [
        r for r in analysis_result.get("clauses", []) if r.get("risk_level") in ("High", "Medium")
    ]
    story.append(Paragraph("Flagged Risk Clauses", h2_style))
    if not risks:
        story.append(Paragraph("No High or Medium risk clauses flagged.", body_style))
    else:
        for r in risks[:25]:
            sided = " [One-sided]" if r.get("one_sided") else ""
            src = f" ({r.get('source', 'ml').upper()})"
            header = (
                f"<b>[{escape(str(r.get('id')))}] Page {escape(str(r.get('page')))} — "
                f"{escape(str(r.get('category')))}{escape(src)} | {escape(str(r.get('risk_level')))}"
                f"{escape(sided)}</b>"
            )
            story.append(Paragraph(header, body_style))
            story.append(Paragraph(escape(str(r.get("explanation", ""))), body_style))
            story.append(Spacer(1, 5))

    # Contradictions
    contradictions = analysis_result.get("contradictions", [])
    story.append(Paragraph("Cross-Clause Contradictions", h2_style))
    if not contradictions:
        story.append(Paragraph("No cross-clause contradictions detected.", body_style))
    else:
        for c in contradictions[:15]:
            line = (
                f"<b>Clause [{escape(str(c.get('clause_a_id')))}] (p.{escape(str(c.get('clause_a_page')))}) "
                f"vs [{escape(str(c.get('clause_b_id')))}] (p.{escape(str(c.get('clause_b_page')))}) — "
                f"{escape(str(c.get('severity')))}</b>: {escape(str(c.get('explanation', '')))}"
            )
            story.append(Paragraph(line, body_style))
            story.append(Spacer(1, 4))

    # Obligations
    obligations = analysis_result.get("obligations", [])
    story.append(Paragraph("Key Obligations & Deadlines", h2_style))
    if not obligations:
        story.append(Paragraph("No explicit obligations extracted.", body_style))
    else:
        rows = [["Clause", "Who", "Deadline", "Consequence"]]
        for ob in obligations[:20]:
            rows.append(
                [
                    Paragraph(escape(str(ob.get("clause_id", ""))), body_style),
                    Paragraph(escape(str(ob.get("who", "Not stated"))[:60]), body_style),
                    Paragraph(escape(str(ob.get("deadline", "Not stated"))[:60]), body_style),
                    Paragraph(escape(str(ob.get("consequence", "Not stated"))[:80]), body_style),
                ]
            )
        ob_table = Table(rows, colWidths=[0.8 * inch, 1.5 * inch, 1.8 * inch, 2.8 * inch])
        ob_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), gold),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(ob_table)

    doc.build(story)
    return buf.getvalue()
