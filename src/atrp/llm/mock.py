"""Deterministic, offline ``MockLLMClient`` (PLANNING §9.4; D29 mock-only).

The mock replays a JSON script (``tests/fixtures/llm/*.json``) one step per ``complete`` call. It never contacts a
network service and never invents content: every response is the scripted text or tool calls. The single exception
is a citation placeholder ``{source_id:<tool_call_id>}`` in scripted text, which is replaced by the ``source_id``
field of the tool-result message that answers ``<tool_call_id>`` in the conversation passed to ``complete``; if that
message or field is absent the mock raises (it never guesses). Nothing else is interpolated.

Labelling (owner decision 2026-11-20): ``LLMResponse.model`` is always ``"MOCK:<script_id>"``, token usage is
``None`` (not counted) unless the script states it, and ``is_mock`` is True. The script's ``label`` must contain the
word ``MOCK``. Mock output is never presented as live output or as an answer-quality result.

Script format::

    {"script_id": "...", "label": "MOCK ...", "description": "... (optional)",
     "steps": [{"expect_last_role": "user" | "tool" | ... (optional),
                "response": {"text": str | null,
                             "tool_calls": [{"id": "...", "name": "...", "arguments": {...}}],
                             "usage": {"input_tokens": int, "output_tokens": int} (optional)}}]}
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from atrp.llm.client import LLMClient
from atrp.llm.types import ROLES, LLMError, LLMInputError, LLMResponse, Message, ToolCall, ToolSpec, Usage

MOCK_MODEL_PREFIX = "MOCK:"
PLACEHOLDER = re.compile(r"\{source_id:([A-Za-z0-9_\-]+)\}")
_TOP_KEYS = {"script_id", "label", "description", "steps"}
_STEP_KEYS = {"expect_last_role", "response"}
_RESPONSE_KEYS = {"text", "tool_calls", "usage"}
_CALL_KEYS = {"id", "name", "arguments"}


class MockScriptError(LLMError):
    """The script is malformed, or the conversation does not match what the script expects."""


class MockScriptExhausted(MockScriptError):
    """``complete`` was called after the last scripted step."""


def _keys(obj: Any, allowed: set[str], required: set[str], where: str) -> Mapping[str, Any]:
    if not isinstance(obj, dict):
        raise MockScriptError(f"{where}: expected a JSON object")
    extra, missing = set(obj) - allowed, required - set(obj)
    if extra or missing:
        raise MockScriptError(f"{where}: unexpected keys {sorted(extra)}, missing keys {sorted(missing)}")
    return obj


def _parse_step(raw: Any, i: int) -> tuple[str | None, str | None, tuple[ToolCall, ...], Usage]:
    step = _keys(raw, _STEP_KEYS, {"response"}, f"step {i}")
    expect = step.get("expect_last_role")
    if expect is not None and expect not in ROLES:
        raise MockScriptError(f"step {i}: unknown expect_last_role {expect!r}")
    resp = _keys(step["response"], _RESPONSE_KEYS, {"text", "tool_calls"}, f"step {i} response")
    text = resp["text"]
    if text is not None and (not isinstance(text, str) or not text.strip()):
        raise MockScriptError(f"step {i}: text must be a non-empty string or null")
    if not isinstance(resp["tool_calls"], list):
        raise MockScriptError(f"step {i}: tool_calls must be a list")
    try:
        calls = tuple(ToolCall(**dict(_keys(c, _CALL_KEYS, _CALL_KEYS, f"step {i} tool call")))
                      for c in resp["tool_calls"])
        usage = Usage(**_keys(resp.get("usage", {}), {"input_tokens", "output_tokens"}, set(), f"step {i} usage"))
    except LLMInputError as e:
        raise MockScriptError(f"step {i}: {e}") from e
    if text is None and not calls:
        raise MockScriptError(f"step {i}: a response needs text or tool calls")
    if text is not None:
        cited = set(PLACEHOLDER.findall(text))
        if calls and cited:
            raise MockScriptError(f"step {i}: placeholders are only allowed in a text-only (final) response")
    return expect, text, calls, usage


class MockLLMClient(LLMClient):
    """Replays a validated script; deterministic and offline."""

    def __init__(self, script: Mapping[str, Any]):
        top = _keys(dict(script) if isinstance(script, Mapping) else script, _TOP_KEYS, {"script_id", "label", "steps"},
                    "script")
        sid, label = top["script_id"], top["label"]
        if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9_\-]+", sid):
            raise MockScriptError(f"script_id must match [A-Za-z0-9_-]+, got {sid!r}")
        if not isinstance(label, str) or "MOCK" not in label:
            raise MockScriptError("script label must contain the word 'MOCK'")
        if not isinstance(top["steps"], list) or not top["steps"]:
            raise MockScriptError("steps must be a non-empty list")
        self.script_id: str = sid
        self.label: str = label
        self._steps = [_parse_step(s, i) for i, s in enumerate(top["steps"])]
        ids = [c.id for _, _, calls, _ in self._steps for c in calls]
        if len(ids) != len(set(ids)):
            raise MockScriptError(f"tool call ids must be unique within a script: {ids}")
        self._pos = 0
        self.calls: list[tuple[tuple[Message, ...], tuple[ToolSpec, ...]]] = []   # inputs seen, for inspection

    @classmethod
    def from_file(cls, path: Path | str) -> "MockLLMClient":
        """Load a script from a UTF-8 JSON file."""
        p = Path(path)
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise MockScriptError(f"cannot read mock script {p}: {e}") from e
        return cls(raw)

    @property
    def is_mock(self) -> bool:
        return True

    @property
    def model(self) -> str:
        return MOCK_MODEL_PREFIX + self.script_id

    @property
    def remaining(self) -> int:
        """Scripted steps not yet replayed."""
        return len(self._steps) - self._pos

    def complete(self, messages: Sequence[Message], tools: Sequence[ToolSpec] | None = None) -> LLMResponse:
        msgs, specs = tuple(messages), tuple(tools or ())
        if not msgs or not all(isinstance(m, Message) for m in msgs):
            raise LLMInputError("messages must be a non-empty sequence of Message")
        if not all(isinstance(t, ToolSpec) for t in specs):
            raise LLMInputError("tools must be ToolSpec instances")
        if self._pos >= len(self._steps):
            raise MockScriptExhausted(f"mock script {self.script_id!r} has no step {self._pos} "
                                      f"(all {len(self._steps)} steps replayed)")
        expect, text, calls, usage = self._steps[self._pos]
        if expect is not None and msgs[-1].role != expect:
            raise MockScriptError(f"step {self._pos}: expected last message role {expect!r}, got {msgs[-1].role!r}")
        offered = {t.name for t in specs}
        unknown = [c.name for c in calls if c.name not in offered]
        if unknown:
            raise MockScriptError(f"step {self._pos}: scripted tool call(s) {unknown} not among offered tools "
                                  f"{sorted(offered)}")
        if text is not None:
            text = PLACEHOLDER.sub(lambda m: _source_id_for(m.group(1), msgs, self._pos), text)
        self.calls.append((msgs, specs))
        self._pos += 1
        return LLMResponse(text, calls, usage, self.model)


def _source_id_for(call_id: str, msgs: Sequence[Message], step: int) -> str:
    hits = [m for m in msgs if m.role == "tool" and m.tool_call_id == call_id]
    if len(hits) != 1:
        raise MockScriptError(f"step {step}: placeholder needs exactly one tool message for {call_id!r}, "
                              f"found {len(hits)}")
    try:
        payload = json.loads(hits[0].content or "")
    except json.JSONDecodeError as e:
        raise MockScriptError(f"step {step}: tool message for {call_id!r} is not JSON") from e
    sid = payload.get("source_id") if isinstance(payload, dict) else None
    if not isinstance(sid, str) or not sid:
        raise MockScriptError(f"step {step}: tool message for {call_id!r} has no source_id")
    return sid
