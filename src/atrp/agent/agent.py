"""Single tool-calling research agent (PLANNING §9.4; GenAI 2). One agent, no multi-agent orchestration.

``ResearchAgent.ask(question)``:

1. sends ``[system prompt, *history, user question]`` and the registered tool specs to the ``LLMClient``;
2. executes each requested tool through the :class:`~atrp.agent.tools.ToolRegistry` (registered tools only), with a
   hard limit of ``max_tool_calls`` (8) per question — a call beyond the limit is refused with a structured
   ``tool_call_limit`` error and the model gets one more turn to answer; asking for tools again ends the loop with
   status ``tool_limit_exceeded`` and no answer;
3. returns tool results to the model as tool messages; tool failures become structured error messages that keep
   their type (``unknown_tool``, ``invalid_arguments``, ``integrity_failure``, ``execution_failure``) and never
   carry data, paths or tracebacks; unavailable data stays a normal tool result with its own status;
4. stops at the first response without tool calls and runs the numerical and citation consistency checker
   (:func:`atrp.agent.grounding.check_answer`) on that answer against this turn's tool results.

Large results: the full result is kept in the trace and used by the checker; the model receives it as is when it
fits ``model_char_limit``, otherwise a lossless columnar form of ``data.rows`` (all-null columns omitted and named),
otherwise an explicit ``too_large`` notice. No rows are dropped and no aggregate is computed.

Mock clients (D29): the result carries ``is_mock`` and a display label; the answer text is never edited.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from atrp.agent.grounding import SYSTEM_PROMPT, ConsistencyReport, check_answer
from atrp.agent.tools import (ResultIntegrityError, ToolArgumentError, ToolNotFoundError, ToolRegistry,
                              tool_result_message)
from atrp.llm.client import LLMClient
from atrp.llm.types import LLMError, Message, ToolCall

MAX_TOOL_CALLS = 8
MODEL_CHAR_LIMIT = 80_000
MOCK_LABEL = ("MOCK — scripted output replayed by MockLLMClient (D29 mock-only); not a live language model and not an "
              "answer-quality result")


@dataclass(frozen=True)
class TraceEntry:
    """One requested tool call, executed or not. ``status`` is the tool's own status (ok / unavailable /
    not_available) or ``error`` / ``refused``."""

    index: int
    call_id: str
    tool: str
    arguments: Mapping[str, Any]
    status: str
    source_id: str | None
    provenance: Mapping[str, Any] | None
    error_type: str | None
    error: str | None
    result: Mapping[str, Any] | None
    sent_to_model: str              # full | columnar | too_large | error

    def summary(self) -> dict[str, Any]:
        return {"index": self.index, "tool": self.tool, "arguments": dict(self.arguments), "status": self.status,
                "source_id": self.source_id, "error_type": self.error_type, "sent_to_model": self.sent_to_model}


@dataclass(frozen=True)
class AgentResult:
    status: str                     # answered | tool_limit_exceeded | model_error | turn_limit
    answer: str | None
    model: str | None
    is_mock: bool
    label: str | None
    tool_calls_requested: int
    tool_calls_executed: int
    trace: tuple[TraceEntry, ...]
    messages: tuple[Message, ...]
    check: ConsistencyReport | None
    error: str | None = None

    @property
    def sources(self) -> dict[str, Mapping[str, Any]]:
        return {e.source_id: e.result for e in self.trace if e.source_id and e.result is not None}


def _error_payload(call: ToolCall, error_type: str, message: str) -> dict[str, Any]:
    return {"tool": call.name, "source_id": None, "status": "error", "error_type": error_type, "message": message}


def model_payload(result: Mapping[str, Any], limit: int) -> tuple[dict[str, Any], str]:
    """What the model receives for ``result`` and the form used (``full`` / ``columnar`` / ``too_large``)."""
    full = dict(result)
    if len(json.dumps(full, ensure_ascii=False)) <= limit:
        return full, "full"
    data = result.get("data")
    rows = data.get("rows") if isinstance(data, Mapping) else None
    if isinstance(rows, list) and rows and all(isinstance(r, Mapping) for r in rows):
        cols = list(rows[0])
        kept = [c for c in cols if any(r.get(c) is not None for r in rows)]
        compact = {**data, "rows": {"format": "columnar", "columns": kept,
                                    "values": [[r.get(c) for c in kept] for r in rows],
                                    "omitted_all_null_columns": [c for c in cols if c not in kept]}}
        out = {**full, "data": compact}
        if len(json.dumps(out, ensure_ascii=False)) <= limit:
            return out, "columnar"
    n = len(rows) if isinstance(rows, list) else None
    return {"tool": result.get("tool"), "source_id": result.get("source_id"), "status": result.get("status"),
            "data": {"too_large": True, "rows": n,
                     "message": "result too large for the model context; it is kept in the trace. Ask a narrower "
                                "question (one stock, or one regime cell)."},
            "provenance": result.get("provenance")}, "too_large"


class ResearchAgent:
    """The single research assistant: one ``LLMClient``, one ``ToolRegistry``."""

    def __init__(self, client: LLMClient, registry: ToolRegistry, *, max_tool_calls: int = MAX_TOOL_CALLS,
                 model_char_limit: int = MODEL_CHAR_LIMIT, system_prompt: str = SYSTEM_PROMPT,
                 context_years: Iterable[int] = ()):
        if not 1 <= max_tool_calls <= MAX_TOOL_CALLS:
            raise ValueError(f"max_tool_calls must be in 1..{MAX_TOOL_CALLS}")
        self.client, self.registry = client, registry
        self.max_tool_calls, self.model_char_limit = max_tool_calls, model_char_limit
        self.system_prompt = system_prompt
        self.context_years = tuple(context_years)

    def _execute(self, call: ToolCall, index: int) -> tuple[TraceEntry, Message]:
        def err(kind: str, msg: str) -> tuple[TraceEntry, Message]:
            payload = _error_payload(call, kind, msg)
            return (TraceEntry(index, call.id, call.name, dict(call.arguments), "error", None, None, kind, msg, None,
                               "error"), tool_result_message(call, payload))
        try:
            result = self.registry.execute(call)
        except ToolNotFoundError:
            return err("unknown_tool", f"tool {call.name!r} is not registered; available: "
                                       f"{list(self.registry.names())}")
        except ToolArgumentError as e:
            return err("invalid_arguments", str(e))
        except ResultIntegrityError:
            return err("integrity_failure", "a saved result failed its integrity check; no data returned")
        except Exception as e:  # noqa: BLE001 - agent boundary: reported, never converted into a result
            return err("execution_failure", f"tool raised {type(e).__name__}; no data returned")
        payload, form = model_payload(result, self.model_char_limit)
        return (TraceEntry(index, call.id, call.name, dict(call.arguments), result["status"], result["source_id"],
                           result["provenance"], None, None, result, form), tool_result_message(call, payload))

    def ask(self, question: str, history: Sequence[Message] = ()) -> AgentResult:
        """Answer one question. ``history`` (earlier user/assistant/tool messages) is context only: the checker
        accepts citations from this question's tool calls alone."""
        msgs: list[Message] = [Message.system(self.system_prompt), *history, Message.user(question)]
        specs = self.registry.specs()
        trace: list[TraceEntry] = []
        seen_ids = {c.id for m in history for c in m.tool_calls}
        executed = requested = 0
        limit_hit = False
        model: str | None = None

        def done(status: str, answer: str | None = None, error: str | None = None) -> AgentResult:
            check = None
            if answer is not None:
                sources = {e.source_id: e.result for e in trace if e.source_id and e.result is not None}
                check = check_answer(answer, sources, question=question, is_mock=self.client.is_mock,
                                     context_years=self.context_years)
            return AgentResult(status, answer, model, self.client.is_mock, MOCK_LABEL if self.client.is_mock else None,
                               requested, executed, tuple(trace), tuple(msgs), check, error)

        for _ in range(self.max_tool_calls + 2):           # each non-final turn uses >= 1 call: bounded loop
            try:
                resp = self.client.complete(msgs, specs)
            except LLMError as e:
                return done("model_error", error=f"{type(e).__name__}: {e}")
            model = resp.model
            if not resp.tool_calls:
                msgs.append(Message.assistant(resp.text))
                return done("answered", resp.text)
            dup = [c.id for c in resp.tool_calls if c.id in seen_ids]
            if dup:
                return done("model_error", error=f"malformed response: repeated tool call id(s) {dup}")
            seen_ids.update(c.id for c in resp.tool_calls)
            msgs.append(Message.assistant(resp.text, resp.tool_calls))
            if limit_hit:                                   # already refused once: stop, no answer
                for c in resp.tool_calls:
                    requested += 1
                    trace.append(TraceEntry(requested, c.id, c.name, dict(c.arguments), "refused", None, None,
                                            "tool_call_limit", "requested after the tool-call limit", None, "error"))
                return done("tool_limit_exceeded",
                            error=f"model kept requesting tools after the {self.max_tool_calls}-call limit")
            for c in resp.tool_calls:
                requested += 1
                if executed >= self.max_tool_calls:
                    limit_hit = True
                    msg = f"tool-call limit of {self.max_tool_calls} per question reached; call not executed"
                    trace.append(TraceEntry(requested, c.id, c.name, dict(c.arguments), "refused", None, None,
                                            "tool_call_limit", msg, None, "error"))
                    msgs.append(tool_result_message(c, _error_payload(c, "tool_call_limit", msg)))
                    continue
                executed += 1
                entry, tmsg = self._execute(c, requested)
                trace.append(entry)
                msgs.append(tmsg)
        return done("turn_limit", error="model-turn safety limit reached without a final answer")
