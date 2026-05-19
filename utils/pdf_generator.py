"""
PDF Report Generator
=====================
Produces a visually polished, multi-page audit report using ReportLab Platypus.

Design:
- Cover page with company branding & score dial
- Executive summary
- Company overview
- Industry context
- Opportunity areas
- Recommended next steps
- Audit scorecard
- Professional footer on every page
"""

import asyncio
import logging
import os
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
    Image,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.graphics.shapes import Drawing, Rect, Circle, String, Line
from reportlab.graphics import renderPDF

from models import LeadSubmission

logger = logging.getLogger("simplifiq.pdf")

# ── Brand colours ────────────────────────────────────────────────────────────
BRAND_DARK   = colors.HexColor("#0F172A")   # Slate 900
BRAND_BLUE   = colors.HexColor("#3B82F6")   # Blue 500
BRAND_LIGHT  = colors.HexColor("#EFF6FF")   # Blue 50
BRAND_ACCENT = colors.HexColor("#6366F1")   # Indigo 500
TEXT_MUTED   = colors.HexColor("#64748B")   # Slate 500
TEXT_BODY    = colors.HexColor("#1E293B")   # Slate 800
BORDER_COLOR = colors.HexColor("#E2E8F0")   # Slate 200
SUCCESS      = colors.HexColor("#10B981")   # Emerald 500
WARNING      = colors.HexColor("#F59E0B")   # Amber 500
DANGER       = colors.HexColor("#EF4444")   # Red 500
WHITE        = colors.white

PAGE_W, PAGE_H = A4
MARGIN = 20 * mm


# ── Style definitions ─────────────────────────────────────────────────────────

def _build_styles():
    base = getSampleStyleSheet()
    styles = {}

    styles["cover_company"] = ParagraphStyle(
        "cover_company",
        fontName="Helvetica-Bold",
        fontSize=28,
        textColor=WHITE,
        alignment=TA_LEFT,
        spaceAfter=4,
    )
    styles["cover_sub"] = ParagraphStyle(
        "cover_sub",
        fontName="Helvetica",
        fontSize=13,
        textColor=colors.HexColor("#CBD5E1"),
        alignment=TA_LEFT,
        spaceAfter=2,
    )
    styles["cover_label"] = ParagraphStyle(
        "cover_label",
        fontName="Helvetica",
        fontSize=10,
        textColor=colors.HexColor("#94A3B8"),
        alignment=TA_LEFT,
    )
    styles["section_title"] = ParagraphStyle(
        "section_title",
        fontName="Helvetica-Bold",
        fontSize=16,
        textColor=BRAND_DARK,
        spaceBefore=14,
        spaceAfter=6,
    )
    styles["subsection_title"] = ParagraphStyle(
        "subsection_title",
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=BRAND_BLUE,
        spaceBefore=10,
        spaceAfter=4,
    )
    styles["body"] = ParagraphStyle(
        "body",
        fontName="Helvetica",
        fontSize=10,
        textColor=TEXT_BODY,
        leading=15,
        spaceAfter=6,
    )
    styles["muted"] = ParagraphStyle(
        "muted",
        fontName="Helvetica",
        fontSize=9,
        textColor=TEXT_MUTED,
        leading=13,
    )
    styles["bullet"] = ParagraphStyle(
        "bullet",
        fontName="Helvetica",
        fontSize=10,
        textColor=TEXT_BODY,
        leftIndent=12,
        leading=15,
        spaceAfter=3,
        bulletIndent=0,
        bulletFontName="Helvetica-Bold",
        bulletFontSize=10,
        bulletColor=BRAND_BLUE,
    )
    styles["tag"] = ParagraphStyle(
        "tag",
        fontName="Helvetica-Bold",
        fontSize=8,
        textColor=BRAND_BLUE,
        backColor=BRAND_LIGHT,
        borderPad=3,
    )
    styles["footer"] = ParagraphStyle(
        "footer",
        fontName="Helvetica",
        fontSize=8,
        textColor=TEXT_MUTED,
        alignment=TA_CENTER,
    )
    styles["page_number"] = ParagraphStyle(
        "page_number",
        fontName="Helvetica",
        fontSize=8,
        textColor=TEXT_MUTED,
        alignment=TA_RIGHT,
    )
    styles["highlight_box"] = ParagraphStyle(
        "highlight_box",
        fontName="Helvetica",
        fontSize=10,
        textColor=TEXT_BODY,
        backColor=BRAND_LIGHT,
        borderColor=BRAND_BLUE,
        borderWidth=1,
        borderPad=8,
        leading=15,
    )
    return styles


# ── Page templates ────────────────────────────────────────────────────────────

def _cover_background(canvas, doc):
    canvas.saveState()
    # Full dark background
    canvas.setFillColor(BRAND_DARK)
    canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    # Decorative blue strip on left
    canvas.setFillColor(BRAND_BLUE)
    canvas.rect(0, 0, 6 * mm, PAGE_H, fill=1, stroke=0)
    # Subtle accent block top-right
    canvas.setFillColor(colors.HexColor("#1E3A5F"))
    canvas.rect(PAGE_W - 80 * mm, PAGE_H - 60 * mm, 80 * mm, 60 * mm, fill=1, stroke=0)
    # Bottom accent strip
    canvas.setFillColor(BRAND_ACCENT)
    canvas.rect(0, 0, PAGE_W, 3 * mm, fill=1, stroke=0)
    canvas.restoreState()


def _content_background(canvas, doc):
    canvas.saveState()
    # Left brand stripe
    canvas.setFillColor(BRAND_BLUE)
    canvas.rect(0, 0, 2.5 * mm, PAGE_H, fill=1, stroke=0)
    # Footer bar
    canvas.setFillColor(colors.HexColor("#F8FAFC"))
    canvas.rect(0, 0, PAGE_W, 14 * mm, fill=1, stroke=0)
    canvas.setStrokeColor(BORDER_COLOR)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, 14 * mm, PAGE_W - MARGIN, 14 * mm)
    # Footer text
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(TEXT_MUTED)
    canvas.drawString(MARGIN, 6 * mm, "SimplifIQ Confidential — Prepared exclusively for the recipient")
    canvas.drawRightString(PAGE_W - MARGIN, 6 * mm, f"Page {doc.page}")
    canvas.restoreState()


# ── Score bar helper ──────────────────────────────────────────────────────────

def _score_color(score: int):
    if score >= 8:
        return SUCCESS
    if score >= 6:
        return WARNING
    return DANGER


def _build_score_table(audit_scores: dict, styles: dict) -> Table:
    rows = []
    for key, val in audit_scores.items():
        label = key.replace("_", " ").title()
        score = val.get("score", 5)
        note = val.get("note", "")
        color = _score_color(score)

        bar_data = [[
            Paragraph(f"<b>{label}</b>", styles["body"]),
            Paragraph(note, styles["muted"]),
            Paragraph(f"<b>{score}/10</b>", ParagraphStyle(
                "score_val", fontName="Helvetica-Bold", fontSize=11,
                textColor=color, alignment=TA_RIGHT
            )),
        ]]
        bar_table = Table(bar_data, colWidths=[55 * mm, 80 * mm, 25 * mm])
        bar_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        rows.append(bar_table)

        # Score bar graphic
        bar_width = 160 * mm
        filled = bar_width * score / 10
        d = Drawing(bar_width, 6)
        d.add(Rect(0, 0, bar_width, 6, fillColor=BORDER_COLOR, strokeColor=None))
        d.add(Rect(0, 0, filled, 6, fillColor=color, strokeColor=None))
        rows.append(d)
        rows.append(Spacer(1, 6))

    t = Table([[r] for r in rows], colWidths=[160 * mm])
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [WHITE, colors.HexColor("#FAFAFA")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


# ── Opportunity card ──────────────────────────────────────────────────────────

def _opportunity_card(idx: int, item: dict, styles: dict) -> Table:
    number = Paragraph(f"<b>0{idx}</b>", ParagraphStyle(
        "opp_num", fontName="Helvetica-Bold", fontSize=18,
        textColor=BRAND_BLUE, alignment=TA_CENTER,
    ))
    title = Paragraph(f"<b>{item.get('title', '')}</b>", ParagraphStyle(
        "opp_title", fontName="Helvetica-Bold", fontSize=11, textColor=BRAND_DARK,
    ))
    desc = Paragraph(item.get("description", ""), styles["body"])

    card = Table(
        [[number, [title, desc]]],
        colWidths=[18 * mm, 145 * mm],
    )
    card.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (0, 0), BRAND_LIGHT),
        ("BACKGROUND", (1, 0), (1, 0), WHITE),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("LINEAFTER", (0, 0), (0, 0), 1, BRAND_BLUE),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    return card


# ── Main generator ────────────────────────────────────────────────────────────

async def generate_report(lead_id: str, lead: LeadSubmission, enriched: dict) -> str:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _build_pdf, lead_id, lead, enriched)


def _build_pdf(lead_id: str, lead: LeadSubmission, enriched: dict) -> str:
    os.makedirs("reports", exist_ok=True)
    path = f"reports/{lead_id}.pdf"
    styles = _build_styles()

    doc = BaseDocTemplate(
        path,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=18 * mm,
    )

    cover_frame = Frame(MARGIN, MARGIN, PAGE_W - 2 * MARGIN, PAGE_H - 2 * MARGIN, id="cover")
    content_frame = Frame(MARGIN + 5 * mm, 18 * mm, PAGE_W - 2 * MARGIN - 5 * mm, PAGE_H - MARGIN - 22 * mm, id="content")

    doc.addPageTemplates([
        PageTemplate(id="Cover", frames=[cover_frame], onPage=_cover_background),
        PageTemplate(id="Content", frames=[content_frame], onPage=_content_background),
    ])

    story = []
    date_str = datetime.utcnow().strftime("%B %d, %Y")

    # ════════════════════════════════════════
    # COVER PAGE
    # ════════════════════════════════════════
    story.append(Spacer(1, 30 * mm))
    story.append(Paragraph("BUSINESS INTELLIGENCE REPORT", ParagraphStyle(
        "cover_eyebrow", fontName="Helvetica", fontSize=10,
        textColor=BRAND_BLUE, spaceAfter=8,
    )))
    story.append(Paragraph(lead.company_name, styles["cover_company"]))
    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="60%", thickness=2, color=BRAND_BLUE, spaceAfter=10))

    # Scores overview on cover
    scores = enriched.get("audit_score", {})
    avg_score = round(sum(v.get("score", 5) for v in scores.values()) / max(len(scores), 1), 1)

    score_data = [
        [
            Paragraph(f"<b>{avg_score}/10</b>", ParagraphStyle(
                "big_score", fontName="Helvetica-Bold", fontSize=36,
                textColor=WHITE, alignment=TA_CENTER,
            )),
            Paragraph("Overall Score", ParagraphStyle(
                "score_lbl", fontName="Helvetica", fontSize=10,
                textColor=colors.HexColor("#94A3B8"), alignment=TA_CENTER,
            )),
        ]
    ]
    cover_score = Table([[
        Paragraph(f"<b>{avg_score}</b>", ParagraphStyle(
            "big_score", fontName="Helvetica-Bold", fontSize=48,
            textColor=BRAND_BLUE, alignment=TA_CENTER,
        )),
        Paragraph("/10\nOverall Business Score", ParagraphStyle(
            "score_lbl", fontName="Helvetica", fontSize=11,
            textColor=colors.HexColor("#94A3B8"),
        )),
    ]], colWidths=[30 * mm, 60 * mm])
    story.append(cover_score)

    story.append(Spacer(1, 20 * mm))

    meta_rows = [
        ("Prepared for", f"{lead.full_name}  •  {lead.role or 'Leadership'}"),
        ("Industry", lead.industry or "Technology"),
        ("Company Size", lead.company_size or "N/A"),
        ("Report Date", date_str),
        ("Report ID", lead_id),
    ]
    for label, val in meta_rows:
        story.append(Paragraph(label.upper(), styles["cover_label"]))
        story.append(Paragraph(val, styles["cover_sub"]))
        story.append(Spacer(1, 3))

    # Tags
    story.append(Spacer(1, 8 * mm))
    tags = enriched.get("tags", [])
    if tags:
        tag_str = "  ·  ".join(tags)
        story.append(Paragraph(tag_str, ParagraphStyle(
            "cover_tags", fontName="Helvetica", fontSize=9,
            textColor=BRAND_BLUE,
        )))

    story.append(NextPageTemplate("Content"))
    story.append(PageBreak())

    # ════════════════════════════════════════
    # PAGE 2 — EXECUTIVE SUMMARY
    # ════════════════════════════════════════
    story.append(Paragraph("Executive Summary", styles["section_title"]))
    story.append(HRFlowable(width="100%", thickness=1, color=BRAND_BLUE, spaceAfter=10))

    # Personalised message callout
    msg = enriched.get("personalized_message", "")
    if msg:
        story.append(Table(
            [[Paragraph(f"<i>{msg}</i>", styles["highlight_box"])]],
            colWidths=[PAGE_W - 2 * MARGIN - 5 * mm],
        ))
        story.append(Spacer(1, 8))

    story.append(Paragraph(enriched.get("summary", ""), styles["body"]))
    story.append(Spacer(1, 4))

    # Two-column snapshot
    col1 = [
        Paragraph("<b>What They Do</b>", styles["subsection_title"]),
        Paragraph(enriched.get("what_they_do", ""), styles["body"]),
        Spacer(1, 6),
        Paragraph("<b>Target Market</b>", styles["subsection_title"]),
        Paragraph(enriched.get("target_market", ""), styles["body"]),
    ]
    col2 = [
        Paragraph("<b>Business Model</b>", styles["subsection_title"]),
        Paragraph(enriched.get("business_model", ""), styles["body"]),
        Spacer(1, 6),
        Paragraph("<b>Industry Context</b>", styles["subsection_title"]),
        Paragraph(enriched.get("industry_context", ""), styles["body"]),
    ]
    tw = PAGE_W - 2 * MARGIN - 5 * mm
    snap = Table([[col1, col2]], colWidths=[tw / 2 - 4, tw / 2 - 4])
    snap.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBETWEEN", (0, 0), (1, 0), 0.5, BORDER_COLOR),
        ("RIGHTPADDING", (0, 0), (0, 0), 12),
        ("LEFTPADDING", (1, 0), (1, 0), 12),
    ]))
    story.append(snap)

    # ── Strengths & Challenges ──
    story.append(Spacer(1, 10))
    sw = (tw - 8) / 2
    strengths_items = [Paragraph(f"✓  {s}", styles["bullet"]) for s in enriched.get("key_strengths", [])]
    challenge_items = [Paragraph(f"!  {c}", styles["bullet"]) for c in enriched.get("observed_challenges", [])]

    sc_table = Table(
        [[
            [Paragraph("<b>Key Strengths</b>", styles["subsection_title"])] + strengths_items,
            [Paragraph("<b>Observed Challenges</b>", styles["subsection_title"])] + challenge_items,
        ]],
        colWidths=[sw, sw],
    )
    sc_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#F0FDF4")),
        ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#FFF7ED")),
        ("BOX", (0, 0), (0, 0), 0.5, SUCCESS),
        ("BOX", (1, 0), (1, 0), 0.5, WARNING),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (0, 0), 4),
        ("LEFTPADDING", (1, 0), (1, 0), 10),
    ]))
    story.append(sc_table)

    # ════════════════════════════════════════
    # PAGE 3 — OPPORTUNITY AREAS
    # ════════════════════════════════════════
    story.append(PageBreak())
    story.append(Paragraph("Opportunity Areas", styles["section_title"]))
    story.append(HRFlowable(width="100%", thickness=1, color=BRAND_BLUE, spaceAfter=6))
    story.append(Paragraph(
        "Based on our analysis, we've identified the following high-impact opportunities most relevant to your current stage and industry.",
        styles["body"],
    ))
    story.append(Spacer(1, 8))

    for i, opp in enumerate(enriched.get("opportunity_areas", []), start=1):
        story.append(_opportunity_card(i, opp, styles))
        story.append(Spacer(1, 8))

    # ════════════════════════════════════════
    # PAGE 4 — RECOMMENDED NEXT STEPS + SCORECARD
    # ════════════════════════════════════════
    story.append(PageBreak())
    story.append(Paragraph("Recommended Next Steps", styles["section_title"]))
    story.append(HRFlowable(width="100%", thickness=1, color=BRAND_ACCENT, spaceAfter=8))

    steps = enriched.get("recommended_next_steps", [])
    step_data = []
    for idx, s in enumerate(steps, start=1):
        row = [
            Paragraph(f"<b>{idx}</b>", ParagraphStyle(
                "step_num", fontName="Helvetica-Bold", fontSize=14,
                textColor=WHITE, alignment=TA_CENTER,
            )),
            [
                Paragraph(f"<b>{s.get('step', '')}</b>", styles["subsection_title"]),
                Paragraph(s.get("rationale", ""), styles["body"]),
            ],
        ]
        step_data.append(row)

    step_table = Table(step_data, colWidths=[14 * mm, tw - 14 * mm])
    step_styles = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.HexColor("#EEF2FF"), WHITE, colors.HexColor("#EEF2FF")]),
    ]
    for i in range(len(steps)):
        step_styles.append(("BACKGROUND", (0, i), (0, i), BRAND_ACCENT))
    step_table.setStyle(TableStyle(step_styles))
    story.append(step_table)

    # ── Audit Scorecard ──
    story.append(Spacer(1, 14))
    story.append(Paragraph("Business Audit Scorecard", styles["section_title"]))
    story.append(HRFlowable(width="100%", thickness=1, color=BRAND_BLUE, spaceAfter=8))
    story.append(Paragraph(
        "Each dimension has been evaluated based on publicly available data, website signals, and stated business context.",
        styles["body"],
    ))
    story.append(Spacer(1, 8))
    story.append(_build_score_table(enriched.get("audit_score", {}), styles))

    # ── CTA Footer ──
    story.append(Spacer(1, 16))
    cta_table = Table(
        [[Paragraph(
            f"<b>Ready to explore these opportunities together?</b><br/>Reply to this report or book a discovery call with our team. We'd love to learn more about {lead.company_name} and how we can help you achieve your goals.",
            ParagraphStyle(
                "cta_text", fontName="Helvetica", fontSize=10,
                textColor=WHITE, leading=15,
            ),
        )]],
        colWidths=[tw],
    )
    cta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BRAND_DARK),
        ("LEFTPADDING", (0, 0), (-1, -1), 16),
        ("RIGHTPADDING", (0, 0), (-1, -1), 16),
        ("TOPPADDING", (0, 0), (-1, -1), 14),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
    ]))
    story.append(cta_table)

    doc.build(story)
    logger.info(f"PDF generated: {path}")
    return path
