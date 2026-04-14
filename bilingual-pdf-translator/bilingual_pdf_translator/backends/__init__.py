"""Pluggable LLM backends (Anthropic / OpenAI).

The rest of the pipeline only sees :class:`LLMBackend`, so switching between
providers is a one-line CLI flag.
"""
from __future__ import annotations

import os

from .base import LLMBackend, LLMResponse, TokenStats


def make_backend(provider: str, model: str | None = None) -> LLMBackend:
    """Factory: pick a backend by name, or auto-detect from env.

    provider:
        "anthropic" | "openai" | "gemini" | "auto"

    Auto-detection order: OpenAI -> Gemini -> Anthropic.
    """
    provider = provider.lower()
    if provider == "auto":
        if os.environ.get("OPENAI_API_KEY"):
            provider = "openai"
        elif os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
            provider = "gemini"
        elif os.environ.get("ANTHROPIC_API_KEY"):
            provider = "anthropic"
        else:
            raise RuntimeError(
                "No OPENAI_API_KEY, GEMINI_API_KEY/GOOGLE_API_KEY, or "
                "ANTHROPIC_API_KEY in environment; cannot auto-detect a backend."
            )

    if provider == "anthropic":
        from .anthropic_backend import AnthropicBackend
        return AnthropicBackend(model=model or "claude-sonnet-4-6")
    if provider == "openai":
        from .openai_backend import OpenAIBackend
        return OpenAIBackend(model=model or "gpt-4o-mini")
    if provider in ("gemini", "google"):
        from .gemini_backend import GeminiBackend
        return GeminiBackend(model=model or "gemini-2.0-flash")
    raise ValueError(f"unknown provider: {provider!r}")


__all__ = ["LLMBackend", "LLMResponse", "TokenStats", "make_backend"]
