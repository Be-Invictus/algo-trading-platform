"""Provider-independent LLM client interface (PLANNING §4, §9.4; D6).

``LLMClient.complete(messages, tools) -> LLMResponse(text, tool_calls, usage, model)``. The agent and the report
generator depend only on this class. D29 (decided 2026-11-18): the only implementation for this submission is
:class:`atrp.llm.mock.MockLLMClient`; no real-provider adapter, API key or dependency is authorised.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from atrp.llm.types import LLMResponse, Message, ToolSpec


class LLMClient(ABC):
    """Abstract chat-completion client with tool calling."""

    @property
    def is_mock(self) -> bool:
        """True for scripted/recorded clients. UIs and documents must label such output as mock, never as live."""
        return False

    @abstractmethod
    def complete(self, messages: Sequence[Message], tools: Sequence[ToolSpec] | None = None) -> LLMResponse:
        """Return the model's next turn for ``messages``, optionally offering ``tools`` it may call."""
