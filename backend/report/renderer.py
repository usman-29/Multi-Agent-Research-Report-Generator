"""
PDF renderer — converts structured report_sections dict into a styled PDF.
Uses ReportLab Platypus for layout.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.core.logging_config import get_logger

logger = get_logger(__name__)

_ORDER = ["executive_summary", "findings", "analysis", "recommendations", "references"]
_TITLES = {
    "executive_summary": "Executive Summary",
    "findings": "Research Findings",
    "analysis": "Analysis",
    "recommendations": "Recommendations",
    "references": "References",
}


def render_pdf(sections: dict[str, Any], task_id: str, output_dir: str) -> str:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
    )

    output_path = Path(output_dir) / f"{task_id}.pdf"

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=2.5 * cm,
        leftMargin=2.5 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
    )

    base = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "NTitle",
        parent=base["Title"],
        fontSize=24,
        spaceAfter=6,
        textColor=colors.HexColor("#1a1a2e"),
    )
    subtitle_style = ParagraphStyle(
        "NSubtitle",
        parent=base["Normal"],
        fontSize=11,
        spaceAfter=20,
        textColor=colors.HexColor("#555577"),
    )
    heading_style = ParagraphStyle(
        "NHeading",
        parent=base["Heading1"],
        fontSize=14,
        spaceBefore=18,
        spaceAfter=6,
        textColor=colors.HexColor("#16213e"),
    )
    body_style = ParagraphStyle(
        "NBody",
        parent=base["Normal"],
        fontSize=11,
        leading=17,
        spaceAfter=7,
    )
    ref_style = ParagraphStyle(
        "NRef",
        parent=base["Normal"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#444466"),
    )

    accent = colors.HexColor("#e94560")
    rule_light = colors.HexColor("#ddddee")

    story: list = []

    # ── Cover page ──────────────────────────────────────────────────────────
    story.append(Spacer(1, 3 * cm))
    story.append(Paragraph("NEXUS", title_style))
    story.append(Paragraph("Research Intelligence Report", subtitle_style))
    story.append(HRFlowable(width="100%", thickness=3, color=accent, spaceAfter=8))
    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph(f"Task ID: {task_id}", ref_style))
    story.append(PageBreak())

    # ── Sections ─────────────────────────────────────────────────────────────
    for key in _ORDER:
        if key not in sections:
            continue

        content = sections[key]
        story.append(Paragraph(_TITLES[key], heading_style))
        story.append(HRFlowable(width="100%", thickness=0.5, color=rule_light, spaceAfter=6))

        if key == "references" and isinstance(content, list):
            for idx, ref in enumerate(content, 1):
                story.append(Paragraph(f"{idx}. {ref}", ref_style))
        elif isinstance(content, str):
            for para in content.split("\n"):
                para = para.strip()
                if para:
                    story.append(Paragraph(para, body_style))

        story.append(Spacer(1, 0.6 * cm))

    doc.build(story)
    logger.info("pdf_rendered", task_id=task_id, path=str(output_path))
    return str(output_path)
