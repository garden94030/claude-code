# bilingual-pdf-translator

Editor-grade two-pass English → Traditional Chinese PDF translator with layout
preservation and bilingual output.

This tool combines two things that neither off-the-shelf service does at once:

1. **Layout-preserving extraction** via [BabelDOC](https://github.com/funstory-ai/BabelDOC)
   (with a PyMuPDF fallback).
2. **Two-pass editorial translation** via an LLM backend (OpenAI, Gemini, *or* Anthropic):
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

Core install (lightweight — uses PyMuPDF extractor, works on Python 3.11 / 3.12):

```bash
cd bilingual-pdf-translator
pip install -e .
```

Optional: add BabelDOC for its layout-aware extractor (heavy ML deps —
`onnxruntime`, `opencv`, `scikit-image`; not yet available for Python 3.13t):

```bash
pip install -e ".[babeldoc]"
```

Without BabelDOC installed, always pass `--no-babeldoc` on the CLI (or the
code will just fall back silently).

Then set **one** of the following (auto-detection order is OpenAI → Gemini → Anthropic):

```bash
export OPENAI_API_KEY=sk-...
# or
export GEMINI_API_KEY=...            # also accepts GOOGLE_API_KEY
# or
export ANTHROPIC_API_KEY=sk-ant-...
```

BabelDOC is pulled in as a dependency; it may download model weights on first
use.  If you prefer a lighter install, pass `--no-babeldoc` to fall back on
PyMuPDF's native block extractor.

## Usage

```bash
translate-pdf path/to/input.pdf \
    --out-dir ./out \
    --pages 1-10 \
    --provider openai \
    --model gpt-4o-mini \
    --formats bilingual_pdf,bilingual_docx,overlay_pdf
```

### CLI flags

| Flag | Default | Purpose |
|---|---|---|
| `--out-dir` / `-o` | `./out` | Where to write all artifacts. |
| `--pages` | *all pages* | Page-range spec, e.g. `1-10` or `1-5,12,20-30`. |
| `--provider` | `auto` | `openai` / `gemini` / `anthropic` / `auto` (env-detected). |
| `--model` | backend default | OpenAI: `gpt-4o-mini`; Gemini: `gemini-2.0-flash`; Anthropic: `claude-sonnet-4-6`. |
| `--formats` | all three | Comma list: `bilingual_pdf,bilingual_docx,overlay_pdf`. |
| `--glossary` | *(auto)* | Path to a YAML glossary to reuse / update across runs. |
| `--auto-glossary/--no-auto-glossary` | on | Scan for terms and propose translations before Pass 1. |
| `--no-babeldoc` | off | Skip BabelDOC, use PyMuPDF extractor only (faster install). |
| `--batch-size` | 8 | Paragraphs per API call in each pass. |
| `--dry-run` | off | Skip LLM calls; emit placeholder Chinese.  Useful to check layout and classification cheaply. |

### Recommended workflow for a long document (e.g. 383 pages)

1. **Pilot** on the first 10 pages to audit layout, classification and terminology:
   ```bash
   translate-pdf big.pdf --out-dir ./pilot --pages 1-10
   ```
2. **Hand-edit** `pilot/big.pages-1to10.glossary.yaml` — pin translations you
   want enforced across the whole document (e.g. 「第一島鏈」、「聯合火力打擊」).
3. **Full run** with your curated glossary:
   ```bash
   translate-pdf big.pdf --out-dir ./full \
       --glossary ./pilot/big.pages-1to10.glossary.yaml
   ```

## Windows quick-start

If your source PDFs live somewhere like
`C:\Users\<you>\OneDrive\…\translate\` (OneDrive path, CJK folder names OK):

```powershell
# 1. One-time install (Python 3.11+ from python.org)
cd C:\Users\<you>\OneDrive\…\translate
git clone <this-repo> bilingual-pdf-translator
cd bilingual-pdf-translator
python -m pip install -e .

# 2. Set your API key for the current shell (pick one)
$env:OPENAI_API_KEY   = "sk-..."
# $env:GEMINI_API_KEY   = "..."
# $env:ANTHROPIC_API_KEY= "sk-ant-..."
# or persist for all future shells:
setx OPENAI_API_KEY "sk-..."

# 3. Translate a document
translate-pdf "C:\Users\<you>\OneDrive\…\translate\SR324_TIDALWAVE.pdf" `
    --out-dir "C:\Users\<you>\OneDrive\…\translate\out" `
    --provider openai --model gpt-4o `
    --pages 1-10 --no-babeldoc
```

OneDrive sometimes marks files as "online-only"; right-click →
*Always keep on this device* if you hit I/O errors.

## Cost & performance notes

- Both passes batch ~8 paragraphs per API call by default (`--batch-size`).
- System prompts and glossary are cache-eligible:
  - **OpenAI**: automatic prompt caching kicks in at ≥ 1024 prompt tokens.
  - **Gemini**: implicit caching on supported models; explicit
    `client.caches` can be used for very large system prompts (not wired in
    by default).
  - **Anthropic**: explicit `cache_control: ephemeral` on each system block.
- Token usage and cached-token counts are reported in `*.run_report.json`.
- For a 383-page report with an average ~400-word paragraph, expect roughly
  2–3× the raw input token count in total billed input (two passes + glossary +
  classifier), plus ~1× output tokens.  Use the pilot run's report to
  extrapolate before committing to a full run.

## Project layout

```
bilingual_pdf_translator/
├── backends/
│   ├── base.py             Common LLMBackend interface
│   ├── anthropic_backend.py
│   ├── openai_backend.py
│   └── gemini_backend.py
├── page_range.py           Parse/slice '1-10,15,20-30' specs
├── extractor.py            BabelDOC + PyMuPDF fallback
├── classifier.py           Heuristic + LLM paragraph-style classifier
├── translator.py           Two-pass translator (backend-agnostic)
├── glossary.py             Auto-extract + YAML persistence
├── prompts/
│   ├── literal.py          Pass-1 system prompt
│   └── styles.py           Four editorial-style prompts
├── renderers/
│   ├── bilingual_pdf.py
│   ├── bilingual_docx.py
│   └── overlay_pdf.py
└── cli.py                  Typer CLI
sample/
└── build_sample_pdf.py     Builds a synthetic 4-style demo PDF for testing.
```

## Caveats

- The `overlay_pdf` renderer currently falls back to a best-effort PyMuPDF
  re-draw.  Deep BabelDOC integration (injecting our translations into its
  renderer) is a planned follow-up.
- The classifier's heuristic layer is intentionally simple; ambiguous
  paragraphs are punted to the LLM for a batched label call.
- No automated tests yet — the priority was the end-to-end pipeline.
