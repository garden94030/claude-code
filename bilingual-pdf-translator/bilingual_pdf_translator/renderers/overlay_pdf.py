"""Traditional-Chinese-only PDF that preserves the original layout.

Preferred path: hand off to BabelDOC's renderer with our translated strings
injected.  This preserves figures, tables, and original typography.

Fallback path: use PyMuPDF to cover each block's bbox with a white rectangle
and draw the translated Chinese on top.  This is less pretty — fonts don't
match and text may overflow — but it keeps the pipeline functional without
BabelDOC installed.
"""
from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF

from ..models import TranslatedBlock


def _render_via_pymupdf(
    src_pdf: Path,
    translated: list[TranslatedBlock],
    out_path: Path,
) -> None:
    doc = fitz.open(src_pdf)
    try:
        # Try to load a CJK font Adobe ships; if unavailable we fall back to
        # PyMuPDF's built-in "china-s" CID font which supports Traditional too.
        for tb in translated:
            page = doc[tb.block.page - 1]
            x0, y0, x1, y1 = tb.block.bbox
            # Cover the English text with a white rectangle.
            page.draw_rect(fitz.Rect(x0, y0, x1, y1),
                           color=(1, 1, 1), fill=(1, 1, 1), overlay=True)
            # Insert translated Chinese back into the same rect.
            page.insert_textbox(
                fitz.Rect(x0, y0, x1, y1),
                tb.display_zh,
                fontsize=max(8.0, (tb.block.font_size or 10.0) - 1.0),
                fontname="china-s",  # built-in CID; handles CJK
                align=fitz.TEXT_ALIGN_LEFT,
            )
        doc.save(out_path, deflate=True, garbage=3)
    finally:
        doc.close()


def _render_via_babeldoc(
    src_pdf: Path,
    translated: list[TranslatedBlock],
    out_path: Path,
) -> bool:
    """Return True if BabelDOC handled the render, False to trigger fallback."""
    try:
        from babeldoc.translation_config import TranslationConfig  # type: ignore
        from babeldoc.high_level import do_translate  # type: ignore
    except Exception:
        return False

    # BabelDOC's public API currently drives its own translator plugin.
    # Rather than fight its internals, the clean contract we support is:
    # "write a simple file-based translator stub that returns our pre-computed
    # translations keyed by text".  Leaving that integration as a targeted
    # follow-up; for now, fall back.
    _ = TranslationConfig, do_translate  # noqa: F841
    return False


def render_overlay_pdf(
    src_pdf: Path,
    translated: list[TranslatedBlock],
    out_path: Path,
) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if _render_via_babeldoc(Path(src_pdf), translated, out_path):
        return
    _render_via_pymupdf(Path(src_pdf), translated, out_path)
