"""Paragraph-level editorial-style classifier.

Strategy:

1. Cheap heuristic first — keyword buckets cover the common case and cost no
   tokens.  For many defense / finance / news pieces this alone is enough.
2. LLM fallback for ambiguous paragraphs in a single batched call.  The LLM is
   instructed to return only a style token per paragraph, and its output is
   validated against the ``EditorialStyle`` enum.

The batched LLM call re-uses the same Claude client the translator uses so we
pick up prompt caching for the system instruction.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .models import Block, EditorialStyle

# ---- heuristic keyword buckets -------------------------------------------------

_DEFENSE_TERMS = {
    "missile", "warhead", "drone", "uav", "ucav", "sortie", "battalion",
    "brigade", "regiment", "doctrine", "deterrence", "nuclear", "warship",
    "aircraft carrier", "submarine", "infantry", "artillery", "munition",
    "pla", "nato", "indo-pacific", "joint force", "logistics", "radar",
    "stealth", "hypersonic", "beyond visual range", "bvr", "a2/ad",
}

_ECONOMY_TERMS = {
    "gdp", "inflation", "central bank", "federal reserve", "fed ", "ecb",
    "monetary", "fiscal", "bond", "yield", "equity", "market", "earnings",
    "valuation", "ipo", "m&a", "merger", "acquisition", "supply chain",
    "semiconductor industry", "quarter", "forecast", "recession", "tariff",
    "trade war", "export", "import", "capex", "cpi", "ppi",
}

_NEWS_CUES = {
    "reuters", "ap reports", "press release", "spokesperson said",
    "on wednesday", "on thursday", "announced today", "in a statement",
    "according to", "briefing", "press conference",
}


@dataclass
class ClassificationResult:
    style: EditorialStyle
    confidence: float  # 0..1
    reason: str


def _score_keywords(text: str, terms: set[str]) -> int:
    t = text.lower()
    return sum(1 for term in terms if term in t)


def heuristic_classify(text: str) -> ClassificationResult:
    t = text.lower()

    defense = _score_keywords(t, _DEFENSE_TERMS)
    economy = _score_keywords(t, _ECONOMY_TERMS)
    news = _score_keywords(t, _NEWS_CUES)

    # News cue is strong (short, factual press-release style)
    if news >= 1 and len(text) < 800 and defense < 2 and economy < 2:
        return ClassificationResult(EditorialStyle.NEWS, 0.75,
                                    f"news cues={news}, short paragraph")
    # Defense dominates
    if defense >= 2 and defense > economy:
        return ClassificationResult(EditorialStyle.DEFENSE, 0.8,
                                    f"defense terms={defense}")
    # Economy dominates
    if economy >= 2 and economy > defense:
        return ClassificationResult(EditorialStyle.ECONOMY, 0.8,
                                    f"economy terms={economy}")
    # Mixed / long paragraph -> longform analysis voice
    if len(text) > 600 and (defense + economy) >= 1:
        return ClassificationResult(EditorialStyle.LONGFORM, 0.5,
                                    "long mixed paragraph")
    return ClassificationResult(EditorialStyle.LONGFORM, 0.25,
                                "no strong heuristic signal")


_VALID_TOKENS = {s.value for s in EditorialStyle}


def _parse_llm_response(raw: str, expected_count: int) -> list[EditorialStyle] | None:
    """LLM is asked to emit one JSON array of style tokens.  Be defensive."""
    # Strip code fences if any.
    text = re.sub(r"```(?:json)?|```", "", raw).strip()
    try:
        arr = json.loads(text)
    except json.JSONDecodeError:
        # Try to grab the first array in the text.
        m = re.search(r"\[[^\]]*\]", text, re.S)
        if not m:
            return None
        try:
            arr = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    if not isinstance(arr, list) or len(arr) != expected_count:
        return None
    out: list[EditorialStyle] = []
    for item in arr:
        token = str(item).strip().lower()
        if token not in _VALID_TOKENS:
            return None
        out.append(EditorialStyle(token))
    return out


def llm_classify_batch(
    blocks: list[Block],
    *,
    anthropic_client,
    model: str,
) -> list[EditorialStyle]:
    """Ask Claude to label a batch of paragraphs that the heuristic wasn't sure of."""
    if not blocks:
        return []
    numbered = "\n".join(
        f"[{i}] {b.text[:600]}" + (" …" if len(b.text) > 600 else "")
        for i, b in enumerate(blocks)
    )
    system = (
        "You classify English paragraphs into one of four editorial voices that "
        "best suits translating them into Traditional Chinese:\n"
        " - defense  : military, weapons, national-defense policy, doctrine\n"
        " - news     : straight news, press releases, official statements\n"
        " - economy  : macro-economics, markets, finance, corporate policy\n"
        " - longform : features, profiles, investigative, cultural, analytical\n"
        "Return ONLY a JSON array of lowercase tokens, one per numbered paragraph, "
        "in order.  No prose, no explanation."
    )
    msg = anthropic_client.messages.create(
        model=model,
        max_tokens=512,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": numbered}],
    )
    raw = "".join(part.text for part in msg.content if getattr(part, "type", "") == "text")
    parsed = _parse_llm_response(raw, len(blocks))
    if parsed is None:
        # Give up gracefully; default each to longform.
        return [EditorialStyle.LONGFORM] * len(blocks)
    return parsed


def classify_blocks(
    blocks: list[Block],
    *,
    anthropic_client=None,
    model: str = "claude-sonnet-4-6",
    llm_confidence_threshold: float = 0.5,
    llm_batch_size: int = 25,
) -> list[EditorialStyle]:
    """Classify every block, using the LLM only for heuristic-unsure cases."""
    results: list[EditorialStyle | None] = []
    unsure_indices: list[int] = []
    for i, b in enumerate(blocks):
        h = heuristic_classify(b.text)
        if h.confidence >= llm_confidence_threshold:
            results.append(h.style)
        else:
            results.append(None)
            unsure_indices.append(i)

    if unsure_indices and anthropic_client is not None:
        for start in range(0, len(unsure_indices), llm_batch_size):
            batch_idx = unsure_indices[start : start + llm_batch_size]
            batch = [blocks[i] for i in batch_idx]
            labels = llm_classify_batch(batch, anthropic_client=anthropic_client, model=model)
            for i, label in zip(batch_idx, labels):
                results[i] = label

    # Any remaining None (no client) -> fall back to heuristic's best guess.
    return [r if r is not None else heuristic_classify(blocks[i].text).style
            for i, r in enumerate(results)]
