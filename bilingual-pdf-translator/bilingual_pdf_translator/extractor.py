"""PDF text-block extraction.

Primary path: delegate to BabelDOC's layout engine (installed as a dependency)
so we inherit its paragraph-grouping and reading-order heuristics.

Fallback path: if BabelDOC is unavailable at runtime (e.g. in CI or local dev
without the heavy model weights) we degrade gracefully to PyMuPDF block
extraction.  Downstream stages only need ``Block`` instances so the rest of the
pipeline doesn't care which path ran.
"""
from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF

from .models import Block


def _classify_kind(text: str, font_size: float | None, page_median: float) -> str:
    stripped = text.strip()
    if not stripped:
        return "other"
    if font_size and page_median and font_size >= page_median * 1.25 and len(stripped) < 120:
        return "heading"
    if stripped.startswith(("•", "-", "*")) or stripped[:3].rstrip(".").isdigit():
        return "list"
    if stripped.lower().startswith(("figure ", "fig. ", "table ")):
        return "caption"
    return "body"


def extract_blocks_pymupdf(pdf_path: Path) -> list[Block]:
    """Fallback extractor using PyMuPDF's native block segmentation."""
    doc = fitz.open(pdf_path)
    results: list[Block] = []
    try:
        for page_index, page in enumerate(doc, start=1):
            raw = page.get_text("dict")
            sizes = [
                span["size"]
                for blk in raw.get("blocks", [])
                for ln in blk.get("lines", [])
                for span in ln.get("spans", [])
            ]
            median_size = sorted(sizes)[len(sizes) // 2] if sizes else 0.0
            for order, blk in enumerate(raw.get("blocks", [])):
                if blk.get("type") != 0:  # 0 == text
                    continue
                text_parts: list[str] = []
                span_sizes: list[float] = []
                for line in blk.get("lines", []):
                    for span in line.get("spans", []):
                        text_parts.append(span.get("text", ""))
                        span_sizes.append(span.get("size", 0.0))
                    text_parts.append("\n")
                text = "".join(text_parts).strip()
                if not text:
                    continue
                font_size = max(span_sizes) if span_sizes else None
                results.append(
                    Block(
                        page=page_index,
                        order=order,
                        kind=_classify_kind(text, font_size, median_size),
                        bbox=tuple(blk["bbox"]),
                        text=text,
                        font_size=font_size,
                    )
                )
    finally:
        doc.close()
    return results


def extract_blocks_babeldoc(pdf_path: Path) -> list[Block]:
    """Delegate to BabelDOC's layout parser when available.

    BabelDOC's internal API is not strictly stable across versions, so we
    import lazily and fall back on ImportError / AttributeError.
    """
    try:
        from babeldoc.document_il.frontend.il_creater import ILCreater  # type: ignore
        from babeldoc.translation_config import TranslationConfig  # type: ignore
    except Exception:  # pragma: no cover
        return extract_blocks_pymupdf(pdf_path)

    try:
        cfg = TranslationConfig(
            input_file=str(pdf_path),
            output_dir=str(pdf_path.parent / ".babeldoc_cache"),
            lang_in="en",
            lang_out="zh-TW",
        )
        il = ILCreater(cfg).create()
        blocks: list[Block] = []
        for page_index, page in enumerate(getattr(il, "pages", []), start=1):
            for order, para in enumerate(getattr(page, "paragraphs", [])):
                bbox = getattr(para, "bbox", None)
                text = getattr(para, "text", "") or ""
                if not text.strip() or bbox is None:
                    continue
                blocks.append(
                    Block(
                        page=page_index,
                        order=order,
                        kind="body",
                        bbox=(bbox.x0, bbox.y0, bbox.x1, bbox.y1),
                        text=text.strip(),
                        font_size=getattr(para, "font_size", None),
                    )
                )
        if blocks:
            return blocks
    except Exception:  # pragma: no cover
        pass
    return extract_blocks_pymupdf(pdf_path)


def extract_blocks(pdf_path: Path, *, use_babeldoc: bool = True) -> list[Block]:
    """Public entrypoint — try BabelDOC, fall back to PyMuPDF."""
    pdf_path = Path(pdf_path)
    if use_babeldoc:
        return extract_blocks_babeldoc(pdf_path)
    return extract_blocks_pymupdf(pdf_path)
