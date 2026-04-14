"""Glossary auto-extraction and persistence.

Given the raw extracted blocks, we:

1. Scan for candidate terms (capitalised multi-word NEs, all-caps acronyms,
   weapon-model tokens like ``F-16V``, ``A2/AD``).
2. Rank by frequency and hand the top-K to Claude for a one-shot glossary
   proposal.
3. Emit a YAML file that the user can edit by hand; subsequent runs load it
   back via ``load_glossary``.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import yaml

from .models import Block, Glossary, GlossaryEntry


_ACRONYM_RE = re.compile(r"\b([A-Z]{2,}(?:/[A-Z0-9]+)?)\b")
_MODEL_RE = re.compile(r"\b([A-Z]+-?\d+[A-Z]?)\b")          # F-16V, MQ-9, Type-055
_PROPER_RE = re.compile(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+){1,3})\b")


def extract_candidates(blocks: list[Block], top_k: int = 80) -> list[str]:
    counter: Counter[str] = Counter()
    for b in blocks:
        for m in _ACRONYM_RE.finditer(b.text):
            counter[m.group(1)] += 1
        for m in _MODEL_RE.finditer(b.text):
            counter[m.group(1)] += 1
        for m in _PROPER_RE.finditer(b.text):
            counter[m.group(1)] += 1
    # Drop trivial common-English capitalised words.
    stop = {"The", "This", "That", "These", "Those", "United", "New", "According"}
    filtered = [(t, c) for t, c in counter.items() if t not in stop and c >= 2]
    filtered.sort(key=lambda x: (-x[1], x[0]))
    return [t for t, _ in filtered[:top_k]]


def propose_glossary(
    candidates: list[str],
    *,
    anthropic_client,
    model: str,
) -> Glossary:
    if not candidates:
        return Glossary()
    system = (
        "You are a bilingual terminology editor for Traditional Chinese (Taiwan) "
        "publications covering defense, economics, and international affairs.  "
        "Given a list of English terms, return a JSON array where each element "
        'is {"en": "...", "zh": "...", "note": "optional short note", '
        '"confidence": 0.0-1.0}.  Use Taiwan-standard translations.  If you are '
        "not confident, still provide a best guess and set confidence low (< 0.5). "
        "Return only the JSON array — no prose."
    )
    user = "\n".join(f"- {c}" for c in candidates)
    msg = anthropic_client.messages.create(
        model=model,
        max_tokens=4096,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
    )
    raw = "".join(p.text for p in msg.content if getattr(p, "type", "") == "text")
    raw = re.sub(r"```(?:json)?|```", "", raw).strip()
    try:
        arr = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\[.*\]", raw, re.S)
        if not m:
            return Glossary()
        try:
            arr = json.loads(m.group(0))
        except json.JSONDecodeError:
            return Glossary()

    entries: list[GlossaryEntry] = []
    for item in arr:
        if not isinstance(item, dict):
            continue
        en = str(item.get("en", "")).strip()
        zh = str(item.get("zh", "")).strip()
        if not en or not zh:
            continue
        entries.append(GlossaryEntry(
            term_en=en,
            term_zh=zh,
            note=item.get("note"),
            confidence=float(item.get("confidence", 0.5)),
        ))
    return Glossary(entries=entries)


def save_glossary(glossary: Glossary, path: Path) -> None:
    data = [e.model_dump(exclude_none=True) for e in glossary.entries]
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def load_glossary(path: Path) -> Glossary:
    if not path.exists():
        return Glossary()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return Glossary(entries=[GlossaryEntry(**d) for d in data])
