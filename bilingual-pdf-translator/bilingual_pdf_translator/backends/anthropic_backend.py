"""Anthropic backend with explicit ``cache_control`` on system segments."""
from __future__ import annotations

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from .base import LLMBackend, LLMResponse, TokenStats


class AnthropicBackend(LLMBackend):
    def __init__(self, model: str = "claude-sonnet-4-6",
                 client: anthropic.Anthropic | None = None) -> None:
        self.model = model
        self._client = client or anthropic.Anthropic()
        self._stats = TokenStats()

    @property
    def stats(self) -> TokenStats:
        return self._stats

    @retry(stop=stop_after_attempt(4),
           wait=wait_exponential(multiplier=2, min=2, max=30),
           reraise=True)
    def complete(self, *, system_segments: list[str], user: str,
                 max_tokens: int = 4096) -> LLMResponse:
        system_blocks = [
            {"type": "text", "text": seg, "cache_control": {"type": "ephemeral"}}
            for seg in system_segments
            if seg
        ]
        msg = self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system_blocks,
            messages=[{"role": "user", "content": user}],
        )
        u = msg.usage
        self._stats.input_tokens += getattr(u, "input_tokens", 0) or 0
        self._stats.output_tokens += getattr(u, "output_tokens", 0) or 0
        self._stats.cache_read_tokens += getattr(u, "cache_read_input_tokens", 0) or 0
        self._stats.cache_creation_tokens += getattr(u, "cache_creation_input_tokens", 0) or 0
        text = "".join(p.text for p in msg.content if getattr(p, "type", "") == "text")
        return LLMResponse(text=text, usage=TokenStats(
            input_tokens=getattr(u, "input_tokens", 0) or 0,
            output_tokens=getattr(u, "output_tokens", 0) or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_creation_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
        ))
