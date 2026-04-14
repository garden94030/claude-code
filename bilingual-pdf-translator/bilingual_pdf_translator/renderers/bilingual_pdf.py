"""Render a two-column (left=English, right=Traditional Chinese) PDF.

Uses reportlab's Platypus flowables so paragraphs wrap naturally and pages
break on their own.  This does NOT try to mirror the original PDF's visual
layout pixel-perfectly — that's what ``overlay_pdf.py`` is for.  Instead it
produces a clean review-friendly side-by-side document.
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..models import TranslatedBlock


_CJK_FONT_REGISTERED = False


def _ensure_cjk_font() -> str:
    """Register a built-in CJK font and return its name."""
    global _CJK_FONT_REGISTERED
    name = "STSong-Light"  # reportlab ships this CID font; renders Traditional Chinese fine
    if not _CJK_FONT_REGISTERED:
        pdfmetrics.registerFont(UnicodeCIDFont(name))
        _CJK_FONT_REGISTERED = True
    return name


def _escape(text: str) -> str:
    # Paragraph parses a tiny HTML subset; escape the ampersand and angles.
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )


def render_bilingual_pdf(
    translated: list[TranslatedBlock],
    out_path: Path,
    *,
    source_title: str = "",
) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cjk_font = _ensure_cjk_font()

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=source_title or "Bilingual Translation",
    )

    styles = getSampleStyleSheet()
    en_style = ParagraphStyle(
        "EN", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=9, leading=12, textColor=colors.black,
    )
    zh_style = ParagraphStyle(
        "ZH", parent=styles["BodyText"], fontName=cjk_font,
        fontSize=10, leading=14, textColor=colors.black,
    )
    style_tag = ParagraphStyle(
        "Tag", parent=styles["BodyText"], fontName=cjk_font,
        fontSize=7, leading=9, textColor=colors.grey,
    )
    page_label = ParagraphStyle(
        "PageLabel", parent=styles["BodyText"], fontName=cjk_font,
        fontSize=9, leading=12, textColor=colors.darkblue,
    )

    story: list = []
    current_page: int | None = None

    for tb in translated:
        if tb.block.page != current_page:
            if current_page is not None:
                story.append(PageBreak())
            current_page = tb.block.page
            story.append(
                Paragraph(
                    f"— 原文第 {current_page} 頁 / Source page {current_page} —",
                    page_label,
                )
            )
            story.append(Spacer(1, 0.3 * cm))

        left = Paragraph(_escape(tb.block.text), en_style)
        right = Paragraph(_escape(tb.display_zh), zh_style)
        tag = Paragraph(f"風格：{tb.style_used.value}", style_tag)

        tbl = Table(
            [[left, right]],
            colWidths=[(A4[0] - 3 * cm) / 2.0] * 2,
        )
        tbl.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        story.append(tbl)
        story.append(tag)
        story.append(Spacer(1, 0.25 * cm))

    doc.build(story)
