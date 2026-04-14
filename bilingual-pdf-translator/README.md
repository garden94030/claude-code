# bilingual-pdf-translator

Editor-grade two-pass English → Traditional Chinese PDF translator with layout
preservation and bilingual output.

This tool combines two things that neither off-the-shelf service does at once:

1. **Layout-preserving extraction** via [BabelDOC](https://github.com/funstory-ai/BabelDOC)
   (with a PyMuPDF fallback).
2. **Two-pass editorial translation** via the Claude API:
   - **Pass 1 – literal**: faithful, information-complete Traditional Chinese.
   - **Pass 2 – editorial**: rewrites each paragraph in one of four editorial
     voices chosen per-paragraph by a classifier:
     - `defense`  – national-defense / military magazine register
     - `news`     – CNA-style Taiwan news-wire register
     - `economy`  – *The Economist (Chinese Edition)*-style analytical register
     - `longform` – *NYT (Chinese Edition)*-style feature / narrative register

Outputs three artifacts per run:

| File | Purpose |
|---|---|
| `<name>.bilingual.pdf`  | Side-by-side English / Traditional Chinese review PDF. |
| `<name>.bilingual.docx` | Editable two-column Word document. |
| `<name>.zh.pdf`         | Traditional-Chinese-only overlay preserving layout. |

Plus `<name>.glossary.yaml` (auto-extracted, user-editable) and
`<name>.run_report.json` (token usage & style distribution).

## Install

```bash
cd bilingual-pdf-translator
pip install -e .
export ANTHROPIC_API_KEY=sk-...
```

BabelDOC is pulled in as a dependency; it may download model weights on first
use.  If you prefer a lighter install, pass `--no-babeldoc` to fall back on
PyMuPDF's native block extractor.

## Usage

```bash
translate-pdf path/to/SR324_TIDALWAVE.pdf \
    --out-dir ./out \
    --model claude-sonnet-4-6 \
    --formats bilingual_pdf,bilingual_docx,overlay_pdf
```

Recommended workflow for a long document (e.g. 383 pages):

1. Run on first 10 pages as a pilot:
   ```bash
   pypdf extract ... page-range 1-10   # or any PDF page-slicer
   translate-pdf first10.pdf --out-dir ./pilot
   ```
2. Review `pilot/first10.glossary.yaml` — hand-edit translations you want
   pinned (e.g. 中科院、台海、第一島鏈).
3. Run the full document with `--glossary ./pilot/first10.glossary.yaml` so
   your terms are reused across the whole 383 pages.

## Cost & performance notes

- Both passes batch ~8 paragraphs per API call by default (`--batch-size`).
- System prompts and glossary go through Claude prompt caching, so per-call
  cost is dominated by the new user content plus output.
- Token usage is reported in `*.run_report.json` after each run.

## Project layout

```
bilingual_pdf_translator/
├── extractor.py        BabelDOC + PyMuPDF fallback
├── classifier.py       Heuristic + LLM paragraph-style classifier
├── translator.py       Two-pass Claude translator with batching & caching
├── glossary.py         Auto-extract + YAML persistence
├── prompts/
│   ├── literal.py      Pass-1 system prompt
│   └── styles.py       Four editorial-style prompts
├── renderers/
│   ├── bilingual_pdf.py
│   ├── bilingual_docx.py
│   └── overlay_pdf.py
└── cli.py              Typer CLI
```

## Caveats

- The `overlay_pdf` renderer currently falls back to a best-effort PyMuPDF
  re-draw.  Deep BabelDOC integration (injecting our translations into its
  renderer) is listed as a follow-up in the plan file.
- The classifier's heuristic layer is intentionally simple; ambiguous
  paragraphs are punted to Claude for a batched label call.
- No automated tests yet — the design priority was the end-to-end pipeline.
