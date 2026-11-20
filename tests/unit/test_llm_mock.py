"""GenAI 1: provider-independent LLM types, ``LLMClient`` and the deterministic ``MockLLMClient`` (PLANNING §9.4,
D29 mock-only). Offline; no network."""
from __future__ import annotations

import copy
import json
import socket

import pytest

from atrp.common.config import PROJECT_ROOT
from atrp.llm import (LLMClient, LLMInputError, LLMResponse, Message, MockLLMClient, MockScriptError,
                      MockScriptExhausted, ToolCall, ToolSpec, Usage)

FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "llm" / "round_trip_backtest.json"
SPEC = ToolSpec("get_x", "test tool", {"type": "object", "properties": {}})


def _script(**over):
    s = {"script_id": "t1", "label": "MOCK test script",
         "steps": [{"expect_last_role": "user",
                    "response": {"text": None, "tool_calls": [{"id": "c1", "name": "get_x", "arguments": {"a": 1}}]}},
                   {"expect_last_role": "tool",
                    "response": {"text": "answer [{source_id:c1}]", "tool_calls": []}}]}
    s.update(over)
    return s


def _tool_msg(call_id="c1", payload=None):
    return Message.tool(call_id, "get_x", json.dumps(payload if payload is not None else {"source_id": "bt-abc"}))


# ------------------------------------------------------------------------------------------------ types
def test_llmclient_is_abstract():
    with pytest.raises(TypeError):
        LLMClient()  # type: ignore[abstract]


def test_message_rules():
    assert Message.user("hi").role == "user"
    with pytest.raises(LLMInputError):
        Message("robot", "x")  # type: ignore[arg-type]
    with pytest.raises(LLMInputError):
        Message.user("")
    with pytest.raises(LLMInputError):
        Message.assistant()
    with pytest.raises(LLMInputError):
        Message("user", "x", (ToolCall("c", "t"),))
    with pytest.raises(LLMInputError):
        Message("tool", "x")          # no tool_call_id / name
    with pytest.raises(LLMInputError):
        Message("user", "x", tool_call_id="c")


def test_toolcall_and_response_validation():
    with pytest.raises(LLMInputError):
        ToolCall("", "t")
    with pytest.raises(LLMInputError):
        ToolCall("c", "t", {"x": float("nan")})
    with pytest.raises(LLMInputError):
        ToolCall("c", "t", {"x": object()})
    with pytest.raises(LLMInputError):
        LLMResponse(None, (), Usage(), "m")
    with pytest.raises(LLMInputError):
        LLMResponse(None, (ToolCall("c", "t"), ToolCall("c", "u")), Usage(), "m")
    with pytest.raises(LLMInputError):
        Usage(input_tokens=-1)
    with pytest.raises(LLMInputError):
        ToolSpec("bad name", "d", {"type": "object"})


# ------------------------------------------------------------------------------------------------ mock
def test_replays_tool_call_then_text_with_mock_labels():
    m = MockLLMClient(_script())
    assert m.is_mock and m.remaining == 2
    r1 = m.complete([Message.user("q")], [SPEC])
    assert r1.text is None and r1.tool_calls == (ToolCall("c1", "get_x", {"a": 1}),)
    assert r1.model == "MOCK:t1" and r1.usage == Usage(None, None)
    msgs = [Message.user("q"), Message.assistant(None, r1.tool_calls), _tool_msg()]
    r2 = m.complete(msgs, [SPEC])
    assert r2.text == "answer [bt-abc]" and r2.tool_calls == () and r2.model.startswith("MOCK:")
    assert m.remaining == 0 and len(m.calls) == 2


def test_deterministic_across_instances():
    outs = []
    for _ in range(2):
        m = MockLLMClient(_script())
        r1 = m.complete([Message.user("q")], [SPEC])
        r2 = m.complete([Message.user("q"), Message.assistant(None, r1.tool_calls), _tool_msg()], [SPEC])
        outs.append((r1, r2))
    assert outs[0] == outs[1]


def test_exhausted_script_raises():
    m = MockLLMClient(_script(steps=[{"response": {"text": "only", "tool_calls": []}}]))
    m.complete([Message.user("q")])
    with pytest.raises(MockScriptExhausted):
        m.complete([Message.user("q")])


@pytest.mark.parametrize("mutate", [
    lambda s: s.pop("label"),
    lambda s: s.update(label="scripted test"),                        # label without MOCK
    lambda s: s.update(extra=1),
    lambda s: s.update(steps=[]),
    lambda s: s.update(script_id="bad id"),
    lambda s: s["steps"][0]["response"].update(tool_calls=[]),          # neither text nor calls
    lambda s: s["steps"][0]["response"].pop("text"),
    lambda s: s["steps"][0]["response"].update(text=""),
    lambda s: s["steps"][0]["response"]["tool_calls"][0].update(arguments=[1]),
    lambda s: s["steps"][0]["response"]["tool_calls"][0].pop("id"),
    lambda s: s["steps"][1]["response"].update(tool_calls=[{"id": "c1", "name": "get_x", "arguments": {}}]),
    lambda s: s["steps"][0]["response"].update(usage={"input_tokens": "3"}),
    lambda s: s["steps"][0].update(expect_last_role="robot"),
    lambda s: s["steps"][0].update(unexpected=True),
])
def test_malformed_scripts_refused(mutate):
    s = copy.deepcopy(_script())
    mutate(s)
    with pytest.raises(MockScriptError):
        MockLLMClient(s)


def test_duplicate_call_ids_refused():
    step = {"response": {"text": None, "tool_calls": [{"id": "c1", "name": "get_x", "arguments": {}}]}}
    with pytest.raises(MockScriptError):
        MockLLMClient(_script(steps=[step, copy.deepcopy(step)]))


def test_conversation_mismatch_errors():
    m = MockLLMClient(_script())
    with pytest.raises(MockScriptError):
        m.complete([Message.system("s")], [SPEC])                         # expected last role 'user'
    with pytest.raises(MockScriptError):
        MockLLMClient(_script()).complete([Message.user("q")], [])           # tool not offered
    with pytest.raises(LLMInputError):
        MockLLMClient(_script()).complete([])


@pytest.mark.parametrize("tool_msgs", [
    [],                                                       # no tool message for c1
    [_tool_msg("c2")],                                        # wrong call id
    [Message.tool("c1", "get_x", "not json")],
    [_tool_msg(payload={"data": 1})],                         # no source_id
    [_tool_msg(), _tool_msg()],                               # ambiguous
])
def test_placeholder_never_guesses(tool_msgs):
    m = MockLLMClient(_script(steps=[{"response": {"text": "x [{source_id:c1}]", "tool_calls": []}}]))
    with pytest.raises(MockScriptError):
        m.complete([Message.user("q"), *tool_msgs])


def test_from_file_fixture_is_labelled_mock(tmp_path):
    m = MockLLMClient.from_file(FIXTURE)
    assert "MOCK" in m.label and m.model == "MOCK:round_trip_backtest" and m.remaining == 2
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(MockScriptError):
        MockLLMClient.from_file(bad)
    with pytest.raises(MockScriptError):
        MockLLMClient.from_file(tmp_path / "missing.json")


def test_mock_makes_no_network_access(monkeypatch):
    def _blocked(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket, "socket", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)
    m = MockLLMClient(_script())
    r1 = m.complete([Message.user("q")], [SPEC])
    m.complete([Message.user("q"), Message.assistant(None, r1.tool_calls), _tool_msg()], [SPEC])
