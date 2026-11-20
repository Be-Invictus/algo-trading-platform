"""LLM layer (M8/M9, PLANNING §9.4): provider-independent ``LLMClient`` and the deterministic ``MockLLMClient``.

D29 (2026-11-18): mock-only for this submission; no real-provider adapter, API key or dependency.
"""
from atrp.llm.client import LLMClient
from atrp.llm.mock import MockLLMClient, MockScriptError, MockScriptExhausted
from atrp.llm.types import LLMError, LLMInputError, LLMResponse, Message, ToolCall, ToolSpec, Usage

__all__ = ["LLMClient", "MockLLMClient", "MockScriptError", "MockScriptExhausted", "LLMError", "LLMInputError",
           "LLMResponse", "Message", "ToolCall", "ToolSpec", "Usage"]
