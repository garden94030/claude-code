"""Pydantic models shared across extractor / classifier / translator / renderer."""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class EditorialStyle(str, Enum):
    """Four editorial voices the second pass can adopt.

    The style name describes *where* that tone is typically found; the
    corresponding prompt in ``prompts/styles.py`` describes *how* to write in it.
    """

    DEFENSE = "defense"      # 國防 / 軍事雜誌式
    NEWS = "news"            # 中央社式新聞體
    ECONOMY = "economy"      # 經濟學人中文版式
    LONGFORM = "longform"    # 紐時中文版式


class Block(BaseModel):
    """A single text block extracted from the source PDF.

    ``bbox`` is (x0, y0, x1, y1) in PDF points.  ``order`` is the reading-order
    index within the page.  ``kind`` loosely follows BabelDOC's block taxonomy.
    """

    page: int
    order: int
    kind: Literal["heading", "body", "caption", "list", "table", "footnote", "other"] = "body"
    bbox: tuple[float, float, float, float]
    text: str
    font_size: float | None = None


class TranslatedBlock(BaseModel):
    """A block plus its literal and editorial renderings."""

    block: Block
    literal_zh: str
    editorial_zh: str
    style_used: EditorialStyle

    @property
    def display_zh(self) -> str:
        return self.editorial_zh or self.literal_zh


class GlossaryEntry(BaseModel):
    term_en: str
    term_zh: str
    note: str | None = None
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)


class Glossary(BaseModel):
    entries: list[GlossaryEntry] = []

    def as_prompt_block(self) -> str:
        if not self.entries:
            return "(no glossary)"
        lines = [f"- {e.term_en} => {e.term_zh}" + (f"  # {e.note}" if e.note else "")
                 for e in self.entries]
        return "\n".join(lines)

    def merge(self, other: "Glossary") -> "Glossary":
        seen = {e.term_en.lower(): e for e in self.entries}
        for e in other.entries:
            seen.setdefault(e.term_en.lower(), e)
        return Glossary(entries=list(seen.values()))


class RunReport(BaseModel):
    """Emitted as run_report.json at the end of a pipeline run."""

    input_pdf: str
    pages: int
    blocks: int
    model: str
    style_distribution: dict[str, int] = {}
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    wall_seconds: float = 0.0
