"""Research Assistant page (app/pages/research_assistant.py) rendered with Streamlit's AppTest, offline.

The registry holds small in-memory test tools and the catalogue holds dict mock scripts (test inputs, not results),
injected through ``st.session_state``. Covers failures, the 8-call limit, empty input, unscripted questions, state
and the absence of network access. The real-data page test is in tests/integration.
"""
from __future__ import annotations

import socket

import pytest
from streamlit.testing.v1 import AppTest

from atrp.agent import tools as T
from atrp.common.config import PROJECT_ROOT
from atrp.llm import ToolSpec

PAGE = str(PROJECT_ROOT / "app" / "pages" / "research_assistant.py")
PROV = {"run_id": "run_test", "config_hash": "h" * 64, "as_of": "2026-11-09"}
Q_OK, Q_FAIL, Q_LIMIT, Q_SENT = "ok question", "failing question", "limit question", "sentiment question"


def _spec(name, props=None, required=()):
    return ToolSpec(name, f"test {name}", {"type": "object", "additionalProperties": False,
                                           "required": list(required), "properties": props or {}})


def _boom(**_):
    raise RuntimeError("C:\\internal\\path exploded")


def _registry():
    r = T.ToolRegistry()
    r.register(T.Tool(_spec("get_value", {"n": {"type": "integer", "minimum": 1, "maximum": 99}}, ["n"]),
                      lambda n: {"tool": "get_value", "source_id": f"bt-{n:010d}", "status": "ok",
                                 "data": {"sharpe": 0.4316}, "provenance": dict(PROV)}, "bt"))
    r.register(T.Tool(_spec("get_sentiment"), lambda: {
        "tool": "get_sentiment", "source_id": "sent-aaaaaaaaaa", "status": "not_available",
        "data": {"sentiment": None, "reason": "not available (Path B)"},
        "provenance": {"run_id": None, "config_hash": None, "as_of": None}}, "sent"))
    r.register(T.Tool(_spec("get_boom"), _boom, "x"))
    return r


def _script(sid, *steps):
    out = [{"response": {"text": s, "tool_calls": []}} if isinstance(s, str)
           else {"response": {"text": None, "tool_calls": list(s)}} for s in steps]
    return {"script_id": sid, "label": "MOCK page test", "steps": out}


def _c(cid, name, **a):
    return {"id": cid, "name": name, "arguments": a}


CATALOGUE = {
    Q_OK: _script("ok", [_c("c1", "get_value", n=7)], "MOCK: Sharpe was 0.43 [{source_id:c1}]. H1, H2 and H3 were "
                                                       "not evaluated (time). See also [bt-9999999999]."),
    Q_FAIL: _script("fail", [_c("c1", "get_boom"), _c("c2", "get_value", n=0)],
                    "MOCK: both tool calls failed, so no data is available."),
    Q_LIMIT: _script("limit", *[[_c(f"c{i}", "get_value", n=i)] for i in range(1, 10)],
                     "MOCK: stopped at the tool-call limit [{source_id:c1}]."),
    Q_SENT: _script("sent", [_c("c1", "get_sentiment")],
                    "MOCK: sentiment is not available [{source_id:c1}] (Path B)."),
}


def _app():
    at = AppTest.from_file(PAGE, default_timeout=30)
    at.session_state["ra_registry"] = _registry()
    at.session_state["ra_catalogue"] = dict(CATALOGUE)
    at.session_state["ra_context_years"] = (2015,)
    return at.run()


def _ask(at, q):
    at.selectbox(key="ra_sample").select(q)
    return at.button(key="ra_ask").click().run()


def _md(at):
    return "\n".join(m.value for m in at.markdown)


def _all_text(at):
    parts = [m.value for m in at.markdown] + [x.value for x in at.caption] + [x.value for x in at.warning] + \
        [x.value for x in at.info] + [x.value for x in at.error] + [x.value for x in at.success] + \
        [x.value for x in at.text]
    return "\n".join(str(p) for p in parts)


def test_page_loads_with_mock_and_unavailable_notices():
    at = _app()
    assert not at.exception
    assert at.title[0].value == "Research Assistant"
    text = _all_text(at)
    assert "MOCK mode (D29)" in text and "No live language model" in text
    assert "not a hallucination detector" in text
    assert "H1, H2 and H3 — not evaluated (time)" in text and "LSTM (M7) — not implemented" in text
    assert "deferred (D60)" in text and "No questions asked yet" in text


def test_answer_trace_citations_and_check():
    at = _ask(_app(), Q_OK)
    assert not at.exception
    text = _all_text(at)
    assert "MOCK: Sharpe was 0.43 [bt-0000000007]" in text
    assert ":orange-badge[MOCK]" in _md(at)
    df = at.dataframe[0].value
    assert list(df["tool"]) == ["get_value"] and list(df["source_id"]) == ["bt-0000000007"]
    assert "✅ `[bt-0000000007]` — valid" in text
    assert "❌ `[bt-9999999999]` — **missing source**" in text            # invalid citation shown as missing
    assert "Consistency check: 1 failed check(s)" in text                  # the unknown source id fails
    assert "unknown_source_id" in text and "hypothesis_status_ok" in text and "Limitations" in text
    assert "not a hallucination detector" in text


def test_failed_tool_calls_are_shown_as_failures():
    at = _ask(_app(), Q_FAIL)
    df = at.dataframe[0].value
    assert list(df["status"]) == ["error", "error"]
    assert list(df["error_type"]) == ["execution_failure", "invalid_arguments"]
    assert list(df["source_id"]) == ["—", "—"]
    errors = "\n".join(e.value for e in at.error)
    assert "execution_failure" in errors and "invalid_arguments" in errors
    assert "C:\\internal" not in _all_text(at)
    assert "2 failed or refused" in "\n".join(e.label for e in at.expander)


def test_eight_call_limit_is_preserved():
    at = _ask(_app(), Q_LIMIT)
    df = at.dataframe[0].value
    assert len(df) == 9 and list(df["status"])[-1] == "refused" and (df["status"] == "ok").sum() == 8
    assert any("8 executed / 9 requested (limit 8)" in e.label for e in at.expander)
    assert "tool_call_limit" in "\n".join(e.value for e in at.error)


def test_unavailable_sentiment_not_shown_as_sentiment():
    at = _ask(_app(), Q_SENT)
    text = _all_text(at)
    assert "sentiment is not available" in text and "status **not_available**" in text
    assert "unavailable_stated" in text and "Consistency check: no failed checks" in text


def test_conversation_state_preserved_and_associated():
    at = _ask(_app(), Q_OK)
    at = _ask(at, Q_SENT)
    hist = at.session_state["ra_history"]
    assert [h["question"] for h in hist] == [Q_OK, Q_SENT]
    assert hist[0]["result"].trace[0].tool == "get_value" and hist[1]["result"].trace[0].tool == "get_sentiment"
    assert not hist[0]["result"].check.consistent and hist[1]["result"].check.consistent
    assert [m.name for m in at.chat_message] == ["user", "assistant", "user", "assistant"]
    assert len(at.dataframe) == 2
    at = at.button(key="ra_clear").click().run()
    assert at.session_state["ra_history"] == []


def test_empty_and_unscripted_input():
    at = _app()
    at = at.chat_input(key="ra_chat").set_value("   ").run()
    assert at.session_state["ra_history"] == [] and "Empty question" in _all_text(at)
    at = at.button(key="ra_ask").click().run()                              # Ask with nothing selected
    assert at.session_state["ra_history"] == [] and "Choose a sample question first" in _all_text(at)
    at = at.chat_input(key="ra_chat").set_value("Should I buy INFY?").run()
    (h,) = at.session_state["ra_history"]
    assert h["kind"] == "no_script" and h["result"] is None
    assert "no live language model is configured" in _all_text(at) and not at.dataframe
    at = at.chat_input(key="ra_chat").set_value("  OK QUESTION ").run()      # typed sample question matches
    assert at.session_state["ra_history"][-1]["kind"] == "agent"


def test_registry_failure_is_reported(monkeypatch):
    import atrp.agent.tools as tools_mod

    def _fail(*a, **k):
        raise T.ResultIntegrityError("summary.csv SHA-256 differs from the run manifest")
    monkeypatch.setattr(tools_mod, "build_registry", _fail)
    at = AppTest.from_file(PAGE, default_timeout=30)
    at.session_state["ra_catalogue"] = dict(CATALOGUE)
    at.run()
    assert not at.exception
    assert "could not be loaded" in "\n".join(e.value for e in at.error)
    assert not at.selectbox


def test_no_network_access(monkeypatch):
    """Any non-loopback connection fails the test (asyncio's Windows event loop uses a 127.0.0.1 socket pair)."""
    attempts = []
    real_connect = socket.socket.connect

    def _guard(sock, address, *a, **k):
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in ("127.0.0.1", "::1", "localhost"):
            attempts.append(address)
            raise AssertionError(f"network access attempted: {address}")
        return real_connect(sock, address, *a, **k)

    def _blocked(address, *a, **k):
        attempts.append(address)
        raise AssertionError(f"network access attempted: {address}")
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _guard)
    at = _ask(_app(), Q_OK)
    assert not at.exception and at.session_state["ra_history"][0]["result"].status == "answered"
    assert attempts == []
