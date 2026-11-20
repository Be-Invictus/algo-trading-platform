"""Provider-independent message, tool-call and response types (PLANNING §4, §9.4; D6, D29).

Every LLM-facing component (agent, report generator) depends only on these types and on
:class:`atrp.llm.client.LLMClient`. No provider-specific field appears here, so changing provider means writing one
adapter file (none exists for this submission: D29, mock-only).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal, Mapping

Role = Literal["system", "user", "assistant", "tool"]
ROLES: tuple[str, ...] = ("system", "user", "assistant", "tool")


class LLMError(RuntimeError):
    """Base class for LLM-layer errors (never swallowed; the caller decides how to report them)."""


class LLMInputError(LLMError, ValueError):
    """Malformed messages, tool specifications or tool calls passed to or returned by a client."""


def _check_json_value(value: Any, where: str) -> None:
    """Arguments must be plain JSON values (str, finite numbers, bool, None, lists, dicts with str keys)."""
    if value is None or isinstance(value, (str, bool)):
        return
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise LLMInputError(f"{where}: non-finite number {value!r}")
        return
    if isinstance(value, list):
        for i, v in enumerate(value):
            _check_json_value(v, f"{where}[{i}]")
        return
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise LLMInputError(f"{where}: non-string key {k!r}")
            _check_json_value(v, f"{where}.{k}")
        return
    raise LLMInputError(f"{where}: unsupported value type {type(value).__name__}")


@dataclass(frozen=True)
class ToolCall:
    """A request from the model to run one registered tool. ``arguments`` is a JSON object."""

    id: str
    name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise LLMInputError("tool call id must be a non-empty string")
        if not isinstance(self.name, str) or not self.name.strip():
            raise LLMInputError("tool call name must be a non-empty string")
        if not isinstance(self.arguments, Mapping):
            raise LLMInputError(f"tool call {self.id!r}: arguments must be a JSON object")
        _check_json_value(dict(self.arguments), f"tool call {self.id!r} arguments")


@dataclass(frozen=True)
class ToolSpec:
    """What the model is told about a tool: name, description and a JSON-Schema object for its arguments."""

    name: str
    description: str
    parameters: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.isidentifier():
            raise LLMInputError(f"tool name must be an identifier, got {self.name!r}")
        if not isinstance(self.description, str) or not self.description.strip():
            raise LLMInputError(f"tool {self.name!r}: description must be a non-empty string")
        if not isinstance(self.parameters, Mapping) or self.parameters.get("type") != "object":
            raise LLMInputError(f"tool {self.name!r}: parameters must be a JSON-Schema object")


@dataclass(frozen=True)
class Message:
    """One conversation message. ``tool`` messages carry the ``tool_call_id`` they answer and the tool ``name``."""

    role: Role
    content: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None

    def __post_init__(self) -> None:
        if self.role not in ROLES:
            raise LLMInputError(f"unknown role {self.role!r}")
        if self.content is not None and not isinstance(self.content, str):
            raise LLMInputError("message content must be a string or None")
        if not isinstance(self.tool_calls, tuple) or not all(isinstance(c, ToolCall) for c in self.tool_calls):
            raise LLMInputError("tool_calls must be a tuple of ToolCall")
        if self.tool_calls and self.role != "assistant":
            raise LLMInputError("only assistant messages may carry tool calls")
        if self.role == "tool":
            if not self.tool_call_id or not self.name or self.content is None:
                raise LLMInputError("tool messages need tool_call_id, name and content")
        elif self.tool_call_id is not None:
            raise LLMInputError("tool_call_id is only valid on tool messages")
        if self.role in ("system", "user") and not self.content:
            raise LLMInputError(f"{self.role} message needs non-empty content")
        if self.role == "assistant" and not self.content and not self.tool_calls:
            raise LLMInputError("assistant message needs content or tool calls")

    @classmethod
    def system(cls, content: str) -> "Message":
        return cls("system", content)

    @classmethod
    def user(cls, content: str) -> "Message":
        return cls("user", content)

    @classmethod
    def assistant(cls, content: str | None = None, tool_calls: tuple[ToolCall, ...] = ()) -> "Message":
        return cls("assistant", content, tuple(tool_calls))

    @classmethod
    def tool(cls, tool_call_id: str, name: str, content: str) -> "Message":
        return cls("tool", content, (), tool_call_id, name)


@dataclass(frozen=True)
class Usage:
    """Token usage. ``None`` means "not counted" (e.g. the mock), never zero."""

    input_tokens: int | None = None
    output_tokens: int | None = None

    def __post_init__(self) -> None:
        for name in ("input_tokens", "output_tokens"):
            v = getattr(self, name)
            if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
                raise LLMInputError(f"usage.{name} must be a non-negative int or None, got {v!r}")


@dataclass(frozen=True)
class LLMResponse:
    """``LLMClient.complete`` result (approved interface: text, tool_calls, usage, model)."""

    text: str | None
    tool_calls: tuple[ToolCall, ...]
    usage: Usage
    model: str

    def __post_init__(self) -> None:
        if self.text is not None and not isinstance(self.text, str):
            raise LLMInputError("response text must be a string or None")
        if not isinstance(self.tool_calls, tuple) or not all(isinstance(c, ToolCall) for c in self.tool_calls):
            raise LLMInputError("response tool_calls must be a tuple of ToolCall")
        if not self.text and not self.tool_calls:
            raise LLMInputError("response needs text or tool calls")
        ids = [c.id for c in self.tool_calls]
        if len(ids) != len(set(ids)):
            raise LLMInputError(f"duplicate tool call ids in one response: {ids}")
        if not isinstance(self.usage, Usage):
            raise LLMInputError("usage must be a Usage")
        if not isinstance(self.model, str) or not self.model.strip():
            raise LLMInputError("model must be a non-empty string")
