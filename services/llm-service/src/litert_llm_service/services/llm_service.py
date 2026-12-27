from typing import Any, Mapping, Sequence

from .litert_engine import LiteRTEngine


class LLMService:
    """Orchestrates a chat completion through the LiteRT engine."""

    def __init__(
        self,
        engine: LiteRTEngine,
        max_new_tokens: int = 256,
        temperature: float = 0.0,
        top_k: int = 40,
        top_p: float = 0.95,
    ) -> None:
        self._engine = engine
        self._max_new_tokens = max_new_tokens
        self._temperature = temperature
        self._top_k = top_k
        self._top_p = top_p

    @property
    def engine(self) -> LiteRTEngine:
        return self._engine

    def generate(
        self,
        messages: Sequence[Mapping[str, Any]] | None = None,
        max_new_tokens: int | None = None,
        prompt: str | None = None,
    ) -> str:
        """Generate a completion, returning assistant text.

        Accepts either an OpenAI-style message list or a bare prompt string
        (which is wrapped as a single user message).
        """
        limit = (
            self._max_new_tokens
            if max_new_tokens is None or max_new_tokens < 1
            else max_new_tokens
        )
        if prompt is not None:
            msgs: list[Mapping[str, Any]] = [{"role": "user", "content": prompt}]
        elif messages is not None:
            msgs = list(messages)
        else:
            raise ValueError("either messages or prompt must be provided")
        return self._engine.generate(msgs, limit)

    def count_tokens(self, text: str) -> int:
        return self._engine.count_tokens(text)