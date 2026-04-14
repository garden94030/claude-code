"""Two-pass translator: literal pass + editorial pass.

Both passes push system prompts through the backend's prompt-caching path so
the per-paragraph marginal cost is dominated by the short user content plus
the translated output.

Each pass batches multiple paragraphs into a single request, serialised with
numeric tags so the response can be split reliably.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

from .backends import LLMBackend
from .classifier import classify_blocks
from .models import Block, EditorialStyle, Glossary, RunReport, TranslatedBlock
from .prompts import LITERAL_SYSTEM_PROMPT
from .prompts.styles import build_editorial_system


# ---- Batching helpers ---------------------------------------------------------

_TAG_OPEN = "<<<P{idx}>>>"
_TAG_CLOSE = "<<<END{idx}>>>"


def _format_batch(texts: list[str]) -> str:
    parts = []
    for i, t in enumerate(texts):
        parts.append(_TAG_OPEN.format(idx=i))
        parts.append(t)
        parts.append(_TAG_CLOSE.format(idx=i))
    return "\n".join(parts)


def _parse_batch(raw: str, expected: int) -> list[str] | None:
    out: list[str] = []
    for i in range(expected):
        pattern = re.escape(_TAG_OPEN.format(idx=i)) + r"(.*?)" + re.escape(_TAG_CLOSE.format(idx=i))
        m = re.search(pattern, raw, re.S)
        if not m:
            return None
        out.append(m.group(1).strip())
    return out


# ---- Core translator ---------------------------------------------------------


@dataclass
class TranslatorConfig:
    max_tokens_per_call: int = 4096
    batch_size: int = 8
    target_lang_label: str = "繁體中文（臺灣）"


class Translator:
    def __init__(
        self,
        backend: LLMBackend,
        config: TranslatorConfig | None = None,
    ) -> None:
        self.backend = backend
        self.config = config or TranslatorConfig()

    # ---------- pass 1: literal ----------

    def literal_pass(self, blocks: list[Block], *, glossary: Glossary) -> list[str]:
        system_segments = [
            LITERAL_SYSTEM_PROMPT,
            "<glossary>\n" + glossary.as_prompt_block() + "\n</glossary>",
        ]
        results: list[str] = [""] * len(blocks)
        bs = self.config.batch_size
        for start in range(0, len(blocks), bs):
            batch = blocks[start : start + bs]
            user = (
                "請翻譯以下各段英文為繁體中文，保持順序。每段夾在 <<<Pn>>> ... <<<ENDn>>> 標籤之間；"
                "輸出也請沿用同樣的標籤包裹。\n\n"
                + _format_batch([b.text for b in batch])
            )
            resp = self.backend.complete(
                system_segments=system_segments,
                user=user,
                max_tokens=self.config.max_tokens_per_call,
            )
            parsed = _parse_batch(resp.text, len(batch))
            if parsed is None:
                for i, b in enumerate(batch):
                    single = self.backend.complete(
                        system_segments=system_segments,
                        user=f"請翻譯以下英文為繁體中文：\n\n{b.text}",
                        max_tokens=self.config.max_tokens_per_call,
                    )
                    results[start + i] = single.text.strip()
            else:
                for i, zh in enumerate(parsed):
                    results[start + i] = zh
        return results

    # ---------- pass 2: editorial, grouped by style ----------

    def editorial_pass(
        self,
        blocks: list[Block],
        literal_zh: list[str],
        styles: list[EditorialStyle],
        *,
        glossary: Glossary,
    ) -> list[str]:
        out: list[str] = [""] * len(blocks)
        by_style: dict[EditorialStyle, list[int]] = {}
        for i, s in enumerate(styles):
            by_style.setdefault(s, []).append(i)

        for style, idxs in by_style.items():
            system_segments = [
                build_editorial_system(style),
                "<glossary>\n" + glossary.as_prompt_block() + "\n</glossary>",
            ]
            bs = self.config.batch_size
            for start in range(0, len(idxs), bs):
                sub = idxs[start : start + bs]
                pairs = [
                    f"英文原文：\n{blocks[i].text}\n\n第一輪直譯：\n{literal_zh[i]}"
                    for i in sub
                ]
                user = (
                    "以下每段包含英文原文與第一輪直譯稿。請依你的編輯風格守則，"
                    "改寫為發表級的繁體中文譯文。保持事實、數據、引號、順序不變。"
                    "每段以 <<<Pn>>>...<<<ENDn>>> 標籤包覆，請沿用相同標籤輸出。\n\n"
                    + _format_batch(pairs)
                )
                resp = self.backend.complete(
                    system_segments=system_segments,
                    user=user,
                    max_tokens=self.config.max_tokens_per_call,
                )
                parsed = _parse_batch(resp.text, len(sub))
                if parsed is None:
                    for j, i in enumerate(sub):
                        out[i] = literal_zh[i]
                else:
                    for j, i in enumerate(sub):
                        out[i] = parsed[j]
        return out

    # ---------- public orchestration ----------

    def translate(
        self,
        blocks: list[Block],
        *,
        glossary: Glossary,
        styles: list[EditorialStyle] | None = None,
    ) -> tuple[list[TranslatedBlock], RunReport]:
        t0 = time.time()
        if styles is None:
            styles = classify_blocks(blocks, backend=self.backend)
        literal = self.literal_pass(blocks, glossary=glossary)
        editorial = self.editorial_pass(blocks, literal, styles, glossary=glossary)

        tbs = [
            TranslatedBlock(
                block=b,
                literal_zh=lit,
                editorial_zh=ed,
                style_used=st,
            )
            for b, lit, ed, st in zip(blocks, literal, editorial, styles)
        ]

        dist: dict[str, int] = {}
        for s in styles:
            dist[s.value] = dist.get(s.value, 0) + 1

        stats = self.backend.stats
        report = RunReport(
            input_pdf="",
            pages=max((b.page for b in blocks), default=0),
            blocks=len(blocks),
            model=self.backend.model,
            style_distribution=dist,
            input_tokens=stats.input_tokens,
            output_tokens=stats.output_tokens,
            cache_read_tokens=stats.cache_read_tokens,
            cache_creation_tokens=stats.cache_creation_tokens,
            wall_seconds=time.time() - t0,
        )
        return tbs, report
