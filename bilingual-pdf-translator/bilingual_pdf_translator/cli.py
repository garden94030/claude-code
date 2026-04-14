"""Command-line entrypoint.

Usage:
    translate-pdf path/to/input.pdf \\
        --out-dir ./out \\
        --formats bilingual_pdf,bilingual_docx,overlay_pdf \\
        --model claude-sonnet-4-6 \\
        --glossary ./terms.yaml
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import anthropic
import typer
from rich.console import Console

from .classifier import classify_blocks
from .extractor import extract_blocks
from .glossary import (
    extract_candidates,
    load_glossary,
    propose_glossary,
    save_glossary,
)
from .models import Glossary
from .renderers import render_bilingual_docx, render_bilingual_pdf, render_overlay_pdf
from .translator import Translator, TranslatorConfig


app = typer.Typer(add_completion=False, help="Editor-grade bilingual PDF translator.")
console = Console()


@app.command()
def translate(
    input_pdf: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
    out_dir: Annotated[Path, typer.Option("--out-dir", "-o")] = Path("./out"),
    formats: Annotated[
        str,
        typer.Option(
            "--formats",
            help="Comma-separated: bilingual_pdf,bilingual_docx,overlay_pdf",
        ),
    ] = "bilingual_pdf,bilingual_docx,overlay_pdf",
    model: Annotated[str, typer.Option("--model")] = "claude-sonnet-4-6",
    glossary_path: Annotated[
        Path | None,
        typer.Option("--glossary", help="YAML glossary to load / update."),
    ] = None,
    auto_glossary: Annotated[
        bool,
        typer.Option("--auto-glossary/--no-auto-glossary",
                     help="Auto-extract terms before translating."),
    ] = True,
    no_babeldoc: Annotated[
        bool,
        typer.Option("--no-babeldoc",
                     help="Skip BabelDOC extractor, use PyMuPDF directly."),
    ] = False,
    batch_size: Annotated[int, typer.Option("--batch-size")] = 8,
) -> None:
    """Translate INPUT_PDF and write bilingual artifacts into OUT_DIR."""
    out_dir.mkdir(parents=True, exist_ok=True)
    chosen_formats = {s.strip() for s in formats.split(",") if s.strip()}
    stem = input_pdf.stem

    console.rule("[bold]1. Extracting layout & text")
    blocks = extract_blocks(input_pdf, use_babeldoc=not no_babeldoc)
    console.print(f"  extracted [cyan]{len(blocks)}[/] blocks across "
                  f"[cyan]{max((b.page for b in blocks), default=0)}[/] pages")

    client = anthropic.Anthropic()

    console.rule("[bold]2. Glossary")
    glossary: Glossary = Glossary()
    if glossary_path and glossary_path.exists():
        glossary = load_glossary(glossary_path)
        console.print(f"  loaded [cyan]{len(glossary.entries)}[/] existing entries")
    if auto_glossary:
        candidates = extract_candidates(blocks)
        console.print(f"  scanning {len(candidates)} candidate terms")
        proposed = propose_glossary(candidates, anthropic_client=client, model=model)
        glossary = glossary.merge(proposed)
        out_glossary = glossary_path or (out_dir / f"{stem}.glossary.yaml")
        save_glossary(glossary, out_glossary)
        console.print(f"  wrote glossary -> [green]{out_glossary}[/]")

    console.rule("[bold]3. Classifying paragraphs")
    styles = classify_blocks(blocks, anthropic_client=client, model=model)
    from collections import Counter
    dist = Counter(s.value for s in styles)
    console.print(f"  style distribution: {dict(dist)}")

    console.rule("[bold]4. Two-pass translation")
    translator = Translator(
        config=TranslatorConfig(model=model, batch_size=batch_size),
        client=client,
    )
    translated, report = translator.translate(
        blocks, glossary=glossary, styles=styles,
    )
    report.input_pdf = str(input_pdf)

    console.rule("[bold]5. Rendering outputs")
    if "bilingual_pdf" in chosen_formats:
        p = out_dir / f"{stem}.bilingual.pdf"
        render_bilingual_pdf(translated, p, source_title=stem)
        console.print(f"  [green]bilingual PDF[/]  -> {p}")
    if "bilingual_docx" in chosen_formats:
        p = out_dir / f"{stem}.bilingual.docx"
        render_bilingual_docx(translated, p, source_title=stem)
        console.print(f"  [green]bilingual DOCX[/] -> {p}")
    if "overlay_pdf" in chosen_formats:
        p = out_dir / f"{stem}.zh.pdf"
        render_overlay_pdf(input_pdf, translated, p)
        console.print(f"  [green]繁中覆蓋 PDF[/]  -> {p}")

    # Write run report
    report_path = out_dir / f"{stem}.run_report.json"
    report_path.write_text(
        json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    console.print(f"  run report -> {report_path}")
    console.rule("[bold green]Done")


if __name__ == "__main__":
    app()
