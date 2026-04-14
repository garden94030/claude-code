"""Parse a ``--pages`` spec and slice a PDF into a smaller working copy.

Spec grammar (1-indexed, inclusive on both sides, BabelDOC-compatible):

    "1-10"          -> pages 1..10
    "5"             -> page 5 only
    "1-5,12,20-30"  -> union of the three ranges
    ""  or None     -> all pages (no slicing)
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import fitz  # PyMuPDF


def parse_spec(spec: str | None, total_pages: int) -> list[int]:
    """Return a sorted, de-duplicated list of 0-indexed page numbers.

    Raises ValueError on malformed input or out-of-range pages.
    """
    if not spec or not spec.strip():
        return list(range(total_pages))
    pages: set[int] = set()
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            lo_str, hi_str = chunk.split("-", 1)
            lo, hi = int(lo_str), int(hi_str)
            if lo < 1 or hi < lo or hi > total_pages:
                raise ValueError(f"page range out of bounds: {chunk!r} "
                                 f"(document has {total_pages} pages)")
            pages.update(range(lo - 1, hi))
        else:
            n = int(chunk)
            if n < 1 or n > total_pages:
                raise ValueError(f"page out of bounds: {n} "
                                 f"(document has {total_pages} pages)")
            pages.add(n - 1)
    return sorted(pages)


def slice_pdf(src: Path, spec: str | None, out_dir: Path | None = None) -> Path:
    """Write a sliced copy of *src* containing only *spec* pages.

    Returns the path to the sliced PDF.  If *spec* selects every page (or is
    empty) returns *src* unchanged to avoid an unnecessary copy.
    """
    src = Path(src)
    doc = fitz.open(src)
    total = doc.page_count
    try:
        indices = parse_spec(spec, total)
        if indices == list(range(total)):
            return src
        sliced = fitz.open()
        sliced.insert_pdf(doc, from_page=indices[0], to_page=indices[-1])
        # If the user asked for non-contiguous pages, re-do it properly.
        if indices != list(range(indices[0], indices[-1] + 1)):
            sliced.close()
            sliced = fitz.open()
            for idx in indices:
                sliced.insert_pdf(doc, from_page=idx, to_page=idx)

        out_dir = Path(out_dir) if out_dir else Path(tempfile.gettempdir())
        out_dir.mkdir(parents=True, exist_ok=True)
        suffix = spec.replace(",", "_").replace("-", "to") if spec else "all"
        out_path = out_dir / f"{src.stem}.pages-{suffix}.pdf"
        sliced.save(out_path)
        sliced.close()
        return out_path
    finally:
        doc.close()
