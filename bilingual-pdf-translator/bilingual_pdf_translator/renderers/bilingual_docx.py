"""Render a bilingual .docx using a two-column table (left=English, right=中文)."""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.shared import Cm, Pt

from ..models import TranslatedBlock


def render_bilingual_docx(
    translated: list[TranslatedBlock],
    out_path: Path,
    *,
    source_title: str = "",
) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()
    if source_title:
        doc.add_heading(source_title, level=1)

    current_page: int | None = None
    table = None

    for tb in translated:
        if tb.block.page != current_page:
            current_page = tb.block.page
            doc.add_heading(f"原文第 {current_page} 頁", level=2)
            table = doc.add_table(rows=0, cols=2)
            table.autofit = False
            for col, width in zip(table.columns, (Cm(8.5), Cm(8.5))):
                for cell in col.cells:
                    cell.width = width

        assert table is not None
        row = table.add_row()
        row.cells[0].vertical_alignment = WD_ALIGN_VERTICAL.TOP
        row.cells[1].vertical_alignment = WD_ALIGN_VERTICAL.TOP

        en_p = row.cells[0].paragraphs[0]
        en_run = en_p.add_run(tb.block.text)
        en_run.font.size = Pt(10)

        zh_p = row.cells[1].paragraphs[0]
        zh_run = zh_p.add_run(tb.display_zh)
        zh_run.font.size = Pt(11)

        # style tag in a smaller row
        tag_row = table.add_row()
        tag_cell = tag_row.cells[0].merge(tag_row.cells[1])
        tag_run = tag_cell.paragraphs[0].add_run(f"[風格：{tb.style_used.value}]")
        tag_run.font.size = Pt(8)
        tag_run.italic = True

    doc.save(str(out_path))
