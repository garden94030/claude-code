"""Google Gemini backend using the ``google-genai`` SDK.

The newer Gemini API accepts a single ``system_instruction`` string and a
user content turn.  Context caching is available via ``client.caches`` but is
only worthwhile for very large, repeated prompts; for the typical paragraph-
sized requests here we pass the concatenated system segments directly each
call and let Gemini's implicit caching (when available on the selected model)
handle the rest.
"""
from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential

from .base import LLMBackend, LLMResponse, TokenStats


class GeminiBackend(LLMBackend):
    def __init__(self, model: str = "gemini-2.0-flash",
                 client=None) -> None:
        self.model = model
        if client is None:
            from google import genai  # imported lazily; SDK is optional
            client = genai.Client()
        self._client = client
        self._stats = TokenStats()

    @property
    def stats(self) -> TokenStats:
        return self._stats

    @retry(stop=stop_after_attempt(4),
           wait=wait_exponential(multiplier=2, min=2, max=30),
           reraise=True)
    def complete(self, *, system_segments: list[str], user: str,
                 max_tokens: int = 4096) -> LLMResponse:
        from google.genai import types  # lazy

        system = "\n\n".join(seg for seg in system_segments if seg)
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
        )
        resp = self._client.models.generate_content(
            model=self.model,
            contents=user,
            config=config,
        )
        text = getattr(resp, "text", None) or ""

        meta = getattr(resp, "usage_metadata", None)
        prompt_tokens = getattr(meta, "prompt_token_count", 0) or 0
        output_tokens = getattr(meta, "candidates_token_count", 0) or 0
        cached = getattr(meta, "cached_content_token_count", 0) or 0

        self._stats.input_tokens += prompt_tokens
        self._stats.output_tokens += output_tokens
        self._stats.cache_read_tokens += cached
        return LLMResponse(text=text, usage=TokenStats(
            input_tokens=prompt_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cached,
        ))
