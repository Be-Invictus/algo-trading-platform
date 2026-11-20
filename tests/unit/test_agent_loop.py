"""GenAI 2: the single research-agent loop (``atrp.agent.agent``) with ``MockLLMClient`` and in-memory tools.

Offline; the tools here are small test doubles registered in a real ``ToolRegistry`` (their values are test inputs,
not results).
"""
from __future__ import annotations

import json

import pytest

from atrp.agent import tools as T
from atrp.agent.agent import MAX_TOOL_CALLS, MOCK_LABEL, ResearchAgent, model_payload
from atrp.llm import LLMClient, LLMResponse, Message, MockLLMClient, ToolCall, ToolSpec, Usage

PROV = {"run_id": "run_test", "config_hash": "h" * 64, "as_of": "2026-11-09"}


def _spec(name, props=None, required=()):
    return ToolSpec(name, f"test tool {name}", {"type": "object", "additionalProperties": False,
                                                "required": list(required), "properties": props or {}})


def _res(name, sid, status="ok", data=None):
    return {"tool": name, "source_id": sid, "status": status, "data": data, "provenance": dict(PROV)}


def _boom(**_):
    raise RuntimeError("C:\\secret\\path failed")


def _integrity(**_):
    raise T.ResultIntegrityError("summary.csv SHA-256 differs at C:\\Users\\x")


@pytest.fixture()
def reg():
    r = T.ToolRegistry()
    r.register(T.Tool(_spec("get_value", {"n": {"type": "integer", "minimum": 1, "maximum": 99}}, ["n"]),
                      lambda n: _res("get_value", f"bt-{n:010d}", data={"sharpe": 0.4316, "n": n}), "bt"))
    r.register(T.Tool(_spec("get_missing"), lambda: _res("get_missing", "sent-aaaaaaaaaa", "not_available",
                                                         {"sentiment": None, "reason": "not available (Path B)"}),
                      "sent"))
    r.register(T.Tool(_spec("get_boom"), _boom, "x"))
    r.register(T.Tool(_spec("get_integrity"), _integrity, "x"))
    r.register(T.Tool(_spec("get_rows"), lambda: _res("get_rows", "cmp-bbbbbbbbbb", data={
        "rows": [{"ticker": f"S{i}.NS", "sharpe": i / 100, "cagr": None, "pad": "x" * 40} for i in range(60)]}), "cmp"))
    return r


def _call(cid, name, **args):
    return {"id": cid, "name": name, "arguments": args}


def _script(*steps):
    out = []
    for s in steps:
        if isinstance(s, str):
            out.append({"response": {"text": s, "tool_calls": []}})
        else:
            out.append({"response": {"text": None, "tool_calls": list(s)}})
    return MockLLMClient({"script_id": "loop", "label": "MOCK loop test", "steps": out})


def test_round_trip_answer_trace_and_check(reg):
    client = _script([_call("c1", "get_value", n=7)], "MOCK: Sharpe 0.43 [{source_id:c1}].")
    res = ResearchAgent(client, reg).ask("What is the value?")
    assert res.status == "answered" and res.answer == "MOCK: Sharpe 0.43 [bt-0000000007]."
    assert res.is_mock and res.label == MOCK_LABEL and res.model == "MOCK:loop"
    (e,) = res.trace
    assert (e.tool, e.status, e.source_id, e.arguments, e.sent_to_model) == ("get_value", "ok", "bt-0000000007",
                                                                            {"n": 7}, "full")
    assert e.provenance == PROV and res.tool_calls_executed == 1
    assert res.check.consistent and "number_matches_cited_source" in res.check.codes("pass")
    roles = [m.role for m in res.messages]
    assert roles == ["system", "user", "assistant", "tool", "assistant"]
    assert json.loads(res.messages[3].content)["source_id"] == "bt-0000000007"


def test_multiple_sequential_and_parallel_calls(reg):
    client = _script([_call("c1", "get_value", n=1), _call("c2", "get_value", n=2)], [_call("c3", "get_missing")],
                     "MOCK: values 0.43 [{source_id:c1}]; sentiment is not available [{source_id:c3}].")
    res = ResearchAgent(client, reg).ask("q")
    assert res.status == "answered" and [e.index for e in res.trace] == [1, 2, 3]
    assert [e.status for e in res.trace] == ["ok", "ok", "not_available"]
    assert set(res.sources) == {"bt-0000000001", "bt-0000000002", "sent-aaaaaaaaaa"}


def test_final_answer_without_tool_call(reg):
    res = ResearchAgent(_script("MOCK: I cannot answer that without data."), reg).ask("hello")
    assert res.status == "answered" and res.trace == () and res.tool_calls_executed == 0
    assert res.check.consistent


class _UnvalidatedClient(LLMClient):
    """A non-mock stub that asks for a tool that was not offered (MockLLMClient itself refuses to script that)."""

    def __init__(self):
        self.turn = 0

    def complete(self, messages, tools=None):
        self.turn += 1
        if self.turn == 1:
            return LLMResponse(None, (ToolCall("c1", "get_market_data", {"symbol": "INFY"}),), Usage(), "stub")
        return LLMResponse("The requested tool does not exist, so no data is available.", (), Usage(), "stub")


def test_unknown_tool_is_structured_error(reg):
    res = ResearchAgent(_UnvalidatedClient(), reg).ask("q")
    (e,) = res.trace
    assert res.status == "answered" and e.status == "error" and e.error_type == "unknown_tool"
    assert e.source_id is None and not res.is_mock and res.label is None
    assert json.loads(res.messages[3].content)["error_type"] == "unknown_tool"
    assert "mock_unlabelled" not in res.check.codes()


@pytest.mark.parametrize("call, kind", [
    (_call("c1", "get_value", n=0), "invalid_arguments"),
    (_call("c1", "get_value", n="7"), "invalid_arguments"),
    (_call("c1", "get_value"), "invalid_arguments"),
    (_call("c1", "get_boom"), "execution_failure"),
    (_call("c1", "get_integrity"), "integrity_failure"),
])
def test_tool_errors_become_structured_messages(reg, call, kind):
    client = _script([call], "MOCK: the tool failed, so no data is available.")
    res = ResearchAgent(client, reg).ask("q")
    (e,) = res.trace
    assert res.status == "answered" and e.status == "error" and e.error_type == kind
    assert e.source_id is None and e.result is None and res.sources == {}
    payload = json.loads(res.messages[3].content)
    assert payload == {"tool": call["name"], "source_id": None, "status": "error", "error_type": kind,
                       "message": e.error}
    assert "C:\\" not in e.error and "Traceback" not in e.error           # no paths or internals leaked


def test_citing_a_failed_call_is_flagged(reg):
    client = _script([_call("c1", "get_boom")], "MOCK: the value is 0.43 [bt-0000000007].")
    res = ResearchAgent(client, reg).ask("q")
    assert not res.check.consistent and "unknown_source_id" in res.check.codes("fail")


def test_eight_call_limit_and_refused_ninth(reg):
    calls = [[_call(f"c{i}", "get_value", n=i)] for i in range(1, 10)]
    client = _script(*calls, "MOCK: stopped at the tool-call limit; see [{source_id:c1}] 0.43.")
    res = ResearchAgent(client, reg).ask("q")
    assert res.status == "answered" and res.tool_calls_executed == MAX_TOOL_CALLS == 8
    assert res.tool_calls_requested == 9
    ninth = res.trace[-1]
    assert ninth.status == "refused" and ninth.error_type == "tool_call_limit" and ninth.result is None
    assert json.loads(res.messages[-2].content)["error_type"] == "tool_call_limit"


def test_tool_requests_after_limit_end_the_loop(reg):
    calls = [[_call(f"c{i}", "get_value", n=i)] for i in range(1, 11)]
    res = ResearchAgent(_script(*calls), reg).ask("q")
    assert res.status == "tool_limit_exceeded" and res.answer is None and res.check is None
    assert res.tool_calls_executed == 8 and [e.status for e in res.trace[-2:]] == ["refused", "refused"]


def test_limit_inside_one_response(reg):
    batch = [_call(f"c{i}", "get_value", n=i) for i in range(1, 11)]
    res = ResearchAgent(_script(batch, "MOCK: done."), reg).ask("q")
    assert res.tool_calls_executed == 8 and sum(e.status == "refused" for e in res.trace) == 2


def test_lower_limit_and_bad_limit(reg):
    res = ResearchAgent(_script([_call("c1", "get_value", n=1)], [_call("c2", "get_value", n=2)], "MOCK: x."),
                        reg, max_tool_calls=1).ask("q")
    assert res.tool_calls_executed == 1 and res.trace[-1].status == "refused"
    for bad in (0, 9):
        with pytest.raises(ValueError):
            ResearchAgent(_script("MOCK"), reg, max_tool_calls=bad)


def test_malformed_model_response_is_model_error(reg):
    client = _script([_call("c1", "get_value", n=1)], "MOCK: [{source_id:c9}]")    # placeholder for a missing call
    res = ResearchAgent(client, reg).ask("q")
    assert res.status == "model_error" and res.answer is None and "MockScriptError" in res.error
    assert len(res.trace) == 1                                                          # executed call kept


def test_repeated_tool_call_id_is_model_error(reg):
    hist = [Message.user("earlier"), Message.assistant(None, (ToolCall("c1", "get_value", {"n": 1}),))]
    res = ResearchAgent(_script([_call("c1", "get_value", n=1)]), reg).ask("q", history=hist)
    assert res.status == "model_error" and "repeated tool call id" in res.error


def test_script_exhaustion_is_model_error(reg):
    res = ResearchAgent(_script([_call("c1", "get_value", n=1)]), reg).ask("q")
    assert res.status == "model_error" and "MockScriptExhausted" in res.error


def test_history_is_context_only(reg):
    hist = [Message.user("earlier"), Message.assistant("MOCK earlier answer")]
    client = _script("MOCK: 0.43 [bt-0000000007]")
    res = ResearchAgent(client, reg).ask("q", history=hist)
    assert [m.role for m in client.calls[0][0]] == ["system", "user", "assistant", "user"]
    assert "unknown_source_id" in res.check.codes("fail")      # earlier-turn citations are not this turn's sources


def test_large_rows_sent_columnar_and_full_result_kept(reg):
    client = _script([_call("c1", "get_rows")], "MOCK: S5.NS has Sharpe 0.05 [{source_id:c1}].")
    full_len = len(json.dumps(reg.execute(ToolCall("x", "get_rows", {})), ensure_ascii=False))
    res = ResearchAgent(client, reg, model_char_limit=full_len - 1).ask("q")
    (e,) = res.trace
    assert e.sent_to_model == "columnar" and len(e.result["data"]["rows"]) == 60
    sent = json.loads(res.messages[3].content)["data"]["rows"]
    assert sent["format"] == "columnar" and len(sent["values"]) == 60
    assert sent["omitted_all_null_columns"] == ["cagr"] and "aggregate" not in json.dumps(sent)
    assert res.check.consistent


def test_too_large_notice(reg):
    client = _script([_call("c1", "get_rows")], "MOCK: the result was too large; ask about one stock.")
    res = ResearchAgent(client, reg, model_char_limit=500).ask("q")
    assert res.trace[0].sent_to_model == "too_large" and res.trace[0].status == "ok"
    sent = json.loads(res.messages[3].content)
    assert sent["data"]["too_large"] is True and sent["data"]["rows"] == 60 and sent["source_id"] == "cmp-bbbbbbbbbb"


def test_model_payload_full_when_small():
    r = _res("t", "bt-0000000001", data={"x": 1})
    assert model_payload(r, 10_000) == (r, "full")
