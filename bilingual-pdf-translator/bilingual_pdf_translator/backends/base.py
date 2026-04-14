"""Backend interface the rest of the pipeline programs against."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class TokenStats:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0


@dataclass
class LLMResponse:
    text: str
    usage: TokenStats = field(default_factory=TokenStats)


class LLMBackend(ABC):
    """Minimal contract: send a (cacheable) system + a user turn, get text back.

    ``system_segments`` is a list of strings.  Implementations that support
    fine-grained prompt caching (Anthropic ``cache_control``) may mark every
    segment as cache-eligible; implementations that cache automatically
    (OpenAI) just concatenate.  Keeping segments separate gives callers a
    stable interface.
    """

    model: str

    @abstractmethod
    def complete(
        self,
        *,
        system_segments: list[str],
        user: str,
        max_tokens: int = 4096,
    ) -> LLMResponse: ...

    @property
    @abstractmethod
    def stats(self) -> TokenStats:
        """Cumulative stats across all calls on this instance."""
