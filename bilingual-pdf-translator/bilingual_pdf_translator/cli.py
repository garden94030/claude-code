"""Command-line entrypoint.

Usage:
    translate-pdf path/to/input.pdf \\
        --out-dir ./out \\
        --pages 1-10 \\
        --formats bilingual_pdf,bilingual_docx,overlay_pdf \\
        --model claude-sonnet-4-6 \\
        --glossary ./terms.yaml
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from .backends import make_backend
from .classifier import classify_blocks
from .extractor import extract_blocks
from .glossary import (
    extract_candidates,
    load_glossary,
    propose_glossary,
    save_glossary,
)
from .models import Block, EditorialStyle, Glossary, RunReport, TranslatedBlock
from .page_range import slice_pdf
from .renderers import render_bilingual_docx, render_bilingual_pdf, render_overlay_pdf
from .translator import Translator, TranslatorConfig


app = typer.Typer(add_completion=False, help="Editor-grade bilingual PDF translator.")
console = Console()


def _dry_run_translate(
    blocks: list[Block],
    styles: list[EditorialStyle],
) -> tuple[list[TranslatedBlock], RunReport]:
    """Produce placeholder TranslatedBlocks without calling any API.

    Useful for verifying extraction / classification / rendering without
    incurring token cost.
    """
    translated = [
        TranslatedBlock(
            block=b,
            literal_zh=f"[第一輪直譯 placeholder] {b.text[:60]}…",
            editorial_zh=f"[{s.value} 風格 placeholder] {b.text[:60]}…",
            style_used=s,
        )
        for b, s in zip(blocks, styles)
    ]
    dist: dict[str, int] = {}
    for s in styles:
        dist[s.value] = dist.get(s.value, 0) + 1
    report = RunReport(
        input_pdf="",
        pages=max((b.page for b in blocks), default=0),
        blocks=len(blocks),
        model="dry-run",
        style_distribution=dist,
    )
    return translated, report


@app.command()
def translate(
    input_pdf: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
    out_dir: Annotated[Path, typer.Option("--out-dir", "-o")] = Path("./out"),
    pages: Annotated[
        str,
        typer.Option(
            "--pages",
            help="Page range spec, e.g. '1-10' or '1-5,12,20-30'.  Empty = all.",
        ),
    ] = "",
    formats: Annotated[
        str,
        typer.Option(
            "--formats",
            help="Comma-separated: bilingual_pdf,bilingual_docx,overlay_pdf",
        ),
    ] = "bilingual_pdf,bilingual_docx,overlay_pdf",
    provider: Annotated[
        str,
        typer.Option(
            "--provider",
            help="LLM provider: openai | anthropic | auto",
        ),
    ] = "auto",
    model: Annotated[
        str,
        typer.Option(
            "--model",
            help="Provider-specific model name.  Defaults: "
                 "openai=gpt-4o-mini, anthropic=claude-sonnet-4-6",
        ),
    ] = "",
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
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run",
                     help="Skip all LLM calls; emit placeholder translations.  "
                          "Useful for verifying extraction and rendering."),
    ] = False,
) -> None:
    """Translate INPUT_PDF and write bilingual artifacts into OUT_DIR."""
    out_dir.mkdir(parents=True, exist_ok=True)
    chosen_formats = {s.strip() for s in formats.split(",") if s.strip()}

    # ---- slice page range if requested ----
    working_pdf = input_pdf
    if pages:
        working_pdf = slice_pdf(input_pdf, pages, out_dir=out_dir / "_sliced")
        console.print(f"[dim]sliced to pages '{pages}' -> {working_pdf}[/]")
    stem = working_pdf.stem

    console.rule("[bold]1. Extracting layout & text")
    blocks = extract_blocks(working_pdf, use_babeldoc=not no_babeldoc)
    console.print(f"  extracted [cyan]{len(blocks)}[/] blocks across "
                  f"[cyan]{max((b.page for b in blocks), default=0)}[/] pages")

    backend = None
    if not dry_run:
        backend = make_backend(provider, model or None)
        console.print(f"[dim]backend: {provider} / model: {backend.model}[/]")

    console.rule("[bold]2. Glossary")
    glossary: Glossary = Glossary()
    if glossary_path and glossary_path.exists():
        glossary = load_glossary(glossary_path)
        console.print(f"  loaded [cyan]{len(glossary.entries)}[/] existing entries")
    if auto_glossary and not dry_run:
        candidates = extract_candidates(blocks)
        console.print(f"  scanning {len(candidates)} candidate terms")
        proposed = propose_glossary(candidates, backend=backend)
        glossary = glossary.merge(proposed)
        out_glossary = glossary_path or (out_dir / f"{stem}.glossary.yaml")
        save_glossary(glossary, out_glossary)
        console.print(f"  wrote glossary -> [green]{out_glossary}[/]")
    elif dry_run:
        console.print("[yellow]  dry-run: skipping glossary extraction[/]")

    console.rule("[bold]3. Classifying paragraphs")
    styles = classify_blocks(blocks, backend=backend)
    dist = Counter(s.value for s in styles)
    console.print(f"  style distribution: {dict(dist)}")

    console.rule("[bold]4. Two-pass translation")
    if dry_run:
        translated, report = _dry_run_translate(blocks, styles)
        console.print("[yellow]  dry-run: using placeholder translations[/]")
    else:
        translator = Translator(
            backend=backend,
            config=TranslatorConfig(batch_size=batch_size),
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
        render_overlay_pdf(working_pdf, translated, p)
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
