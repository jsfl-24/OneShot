"""Wraps a .litertlm large model through the litert_lm.Engine API.

This module deliberately contains no HTTP or application logic: it only knows
how to load a .litertlm LiteRT-LM container and run chat completions against
it. Tokenization, KV-cache management and autoregressive decoding are handled
by the litert_lm runtime itself.
"""

import logging
import threading
from pathlib import Path
from typing import Any, Mapping, Sequence

import litert_lm

logger = logging.getLogger(__name__)

_ROLE_MAP = {
    "system": "system",
    "user": "user",
    "assistant": "model",
}


class LiteRTEngine:
    """Owns a litert_lm.Engine and runs chat completions against it.

    A new Conversation is created for each generate() call (stateless). Calls
    are serialized with a lock because litert_lm.Engine is not safe for
    concurrent conversation use.
    """

    def __init__(
        self,
        model_path: str | Path,
        num_threads: int = 4,
        temperature: float = 0.0,
        top_k: int = 40,
        top_p: float = 0.95,
    ) -> None:
        if not Path(model_path).is_file():
            raise FileNotFoundError(
                f"Gemma model file not found at {model_path}. "
                "Set MODEL_PATH or ONESHOT_MODELS_DIR."
            )
        self._lock = threading.Lock()
        self.temperature = float(temperature)
        self.top_k = int(top_k)
        self.top_p = float(top_p)

        backend = litert_lm.Backend.CPU(thread_count=num_threads)
        logger.info("Loading LiteRT-LM model from %s", model_path)
        self._engine = litert_lm.Engine(str(model_path), backend=backend)

    @property
    def bos_token_id(self) -> int | None:
        return self._engine.bos_token_id

    @property
    def eos_token_ids(self) -> list[int]:
        return list(self._engine.eos_token_ids)

    def tokenize(self, text: str) -> list[int]:
        return self._engine.tokenize(text)

    def detokenize(self, ids: list[int]) -> str:
        return self._engine.detokenize(ids)

    def count_tokens(self, text: str) -> int:
        return len(self.tokenize(text))

    def generate(
        self,
        messages: Sequence[Mapping[str, Any]],
        max_new_tokens: int,
    ) -> str:
        """Generate a chat completion for a list of OpenAI-style messages.

        Accepts messages with roles 'system', 'user' and 'assistant'. History
        up to the final message is seeded into a new conversation and the last
        message drives the completion.
        """
        system_message, history, last = self._split_messages(list(messages))
        sampler_config = self._build_sampler_config()
        with self._lock:
            with self._engine.create_conversation(
                system_message=system_message,
                messages=history,
                sampler_config=sampler_config,
            ) as conversation:
                response = conversation.send_message(
                    last["content"],
                    max_output_tokens=int(max_new_tokens),
                )
        return self._extract_text(response)

    def _split_messages(
        self, messages: list[Mapping[str, Any]]
    ) -> tuple[str | None, list[dict[str, str]], dict[str, str]]:
        if not messages:
            raise ValueError("messages must not be empty")
        mapped: list[dict[str, str]] = []
        system_message: str | None = None
        for message in messages:
            role = str(message.get("role", "user"))
            content = str(message.get("content", ""))
            lite_role = _ROLE_MAP.get(role, "user")
            if lite_role == "system":
                if system_message is None:
                    system_message = content
                continue
            mapped.append({"role": lite_role, "content": content})
        if not mapped:
            raise ValueError("messages must contain at least one non-system turn")
        last = mapped.pop()
        if last["role"] != "user":
            logger.warning(
                "final message role is %r; litert_lm may handle it as a "
                "prefilled turn",
                last["role"],
            )
        return system_message, mapped, last

    def _build_sampler_config(self) -> litert_lm.SamplerConfig | None:
        if (
            self.temperature == 0.0
            and self.top_k == 40
            and self.top_p == 0.95
        ):
            return None
        return litert_lm.SamplerConfig(
            top_k=self.top_k,
            top_p=self.top_p,
            temperature=self.temperature,
        )

    @staticmethod
    def _extract_text(response: Mapping[str, Any]) -> str:
        """Pull the assistant text out of a litert_lm response mapping."""
        content = response.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts: list[str] = []
            for item in content:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, Mapping):
                    text = item.get("text")
                    if isinstance(text, str):
                        parts.append(text)
            if parts:
                return "".join(parts)
        raise RuntimeError(
            f"could not locate generated text in response: {response!r}"
        )

    def close(self) -> None:
        with self._lock:
            self._engine.close()
