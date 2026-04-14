"""OpenAI backend using the Chat Completions API.

OpenAI performs prompt caching automatically for prompts >= 1024 tokens when
the leading tokens match a previous request.  No explicit cache markers are
needed; we just concatenate ``system_segments`` into a single system message
and let the server side decide.

Cached-token counts are reported via ``usage.prompt_tokens_details.cached_tokens``.
"""
from __future__ import annotations

import openai
from tenacity import retry, stop_after_attempt, wait_exponential

from .base import LLMBackend, LLMResponse, TokenStats


class OpenAIBackend(LLMBackend):
    def __init__(self, model: str = "gpt-4o-mini",
                 client: openai.OpenAI | None = None) -> None:
        self.model = model
        self._client = client or openai.OpenAI()
        self._stats = TokenStats()

    @property
    def stats(self) -> TokenStats:
        return self._stats

    @retry(stop=stop_after_attempt(4),
           wait=wait_exponential(multiplier=2, min=2, max=30),
           reraise=True)
    def complete(self, *, system_segments: list[str], user: str,
                 max_tokens: int = 4096) -> LLMResponse:
        system = "\n\n".join(seg for seg in system_segments if seg)
        resp = self._client.chat.completions.create(
            model=self.model,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        choice = resp.choices[0]
        text = choice.message.content or ""
        u = resp.usage
        # prompt_tokens_details.cached_tokens may be absent on older models
        cached = 0
        details = getattr(u, "prompt_tokens_details", None)
        if details is not None:
            cached = getattr(details, "cached_tokens", 0) or 0
        input_tokens = (u.prompt_tokens or 0) if u else 0
        output_tokens = (u.completion_tokens or 0) if u else 0

        self._stats.input_tokens += input_tokens
        self._stats.output_tokens += output_tokens
        self._stats.cache_read_tokens += cached
        return LLMResponse(text=text, usage=TokenStats(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cached,
        ))
