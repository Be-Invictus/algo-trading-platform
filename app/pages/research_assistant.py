"""Research Assistant page (M8/M9; PLANNING §9.4, D37): chat + tool trace + citations + consistency check.

Uses the existing ``ResearchAgent`` (one agent, ≤ 8 tool calls, structured tool errors) and the existing checker;
nothing here re-implements them. D29 mock-only: answers are scripted ``MockLLMClient`` fixtures, so only the sample
questions can be answered; any other question gets an explicit notice and no tool is called. Tools are real and read
the saved, hash-verified D59 baseline. The conversation lives in ``st.session_state`` only (no persistence).

Session-state keys: ``ra_history`` (list of interactions), ``ra_registry`` (ToolRegistry), ``ra_catalogue``
(question -> mock script path or dict), ``ra_context_years``. Tests may pre-set the last three.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st

from atrp.agent.agent import MAX_TOOL_CALLS, ResearchAgent
from atrp.agent.grounding import CHECKER_KIND, LIMITATIONS
from atrp.llm import MockLLMClient

CHECKER_NOTE = ("The checker is a numerical and citation consistency checker, not a hallucination detector. "
                "A passing check means the numbers, dates and citations agree with this turn's tool outputs — "
                "not that the answer is correct or complete.")
MOCK_NOTE = ("**MOCK mode (D29):** answers are scripted fixtures replayed by `MockLLMClient`. No live language model, "
             "no API key and no network call are used. The tools and the consistency checker are real and read the "
             "saved D59 descriptive baseline (`results/baseline_*`, hash-verified).")
UNAVAILABLE_NOTE = ("**Not available in this submission:** news sentiment (Path B — not neutral, simply missing); "
                    "H1, H2 and H3 — not evaluated (time); LSTM (M7) — not implemented; hybrid strategy (D58) — "
                    "deferred (D60). The assistant reports these as unavailable; it gives no investment advice.")
NO_SCRIPT = ("MOCK mode has no scripted answer for this question, and no live language model is configured (D29), "
             "so it cannot be answered. No tool was called. Please choose one of the sample questions.")
_CITE = re.compile(r"\[([A-Za-z]+-[0-9a-fA-F]{6,})\]")


# ------------------------------------------------------------------------------------------------ state
def _state():
    ss = st.session_state
    ss.setdefault("ra_history", [])
    if "ra_catalogue" not in ss:
        from atrp.agent.samples import sample_catalogue
        ss["ra_catalogue"] = sample_catalogue()
    if "ra_context_years" not in ss:
        try:
            from atrp.common.config import load_settings
            ss["ra_context_years"] = (load_settings().study_period.start.year,)
        except Exception:  # noqa: BLE001 - only an allow-list for the checker; empty is stricter, never looser
            ss["ra_context_years"] = ()
    if "ra_registry" not in ss:
        try:
            from atrp.agent.tools import build_registry
            ss["ra_registry"] = build_registry()
        except Exception as e:  # noqa: BLE001
            ss["ra_registry"] = None
            ss["ra_registry_error"] = f"{type(e).__name__}: {e}"
    return ss


def _ask(ss, question: str) -> None:
    key = next((q for q in ss["ra_catalogue"] if q.strip().casefold() == question.strip().casefold()), None)
    if key is None:
        ss["ra_history"].append({"question": question, "kind": "no_script", "result": None, "notice": NO_SCRIPT})
        return
    script = ss["ra_catalogue"][key]
    try:
        client = MockLLMClient.from_file(script) if isinstance(script, (str, Path)) else MockLLMClient(script)
        agent = ResearchAgent(client, ss["ra_registry"], context_years=ss["ra_context_years"])
        with st.spinner("Running the research assistant (MOCK)…"):
            result = agent.ask(question)
        ss["ra_history"].append({"question": question, "kind": "agent", "result": result, "notice": None})
    except Exception as e:  # noqa: BLE001 - shown to the user, never turned into an answer
        ss["ra_history"].append({"question": question, "kind": "error", "result": None,
                                 "notice": f"The assistant failed before answering ({type(e).__name__}). "
                                           "No answer is shown."})


# ------------------------------------------------------------------------------------------------ rendering
def _trace_frame(result) -> pd.DataFrame:
    return pd.DataFrame([{"#": e.index, "tool": e.tool, "arguments": json.dumps(dict(e.arguments)),
                          "status": e.status, "source_id": e.source_id or "—", "error_type": e.error_type or "",
                          "error": e.error or "", "sent to model": e.sent_to_model} for e in result.trace],
                        columns=["#", "tool", "arguments", "status", "source_id", "error_type", "error",
                                 "sent to model"])


def _render_citations(result) -> None:
    cited = list(dict.fromkeys(_CITE.findall(result.answer or "")))
    st.markdown("**Citations**")
    if not cited:
        st.caption("No citations in this answer.")
    by_id = {e.source_id: e for e in result.trace if e.source_id}
    for sid in cited:
        e = by_id.get(sid)
        if e is not None:
            st.markdown(f"- ✅ `[{sid}]` — valid: `{e.tool}` result, status **{e.status}**")
        else:
            st.markdown(f"- ❌ `[{sid}]` — **missing source**: not in this turn's tool trace")
    uncited = [s for s in by_id if s not in cited]
    if uncited:
        st.caption("Tool results not cited in the answer: " + ", ".join(f"[{s}]" for s in uncited))


def _render_trace(result) -> None:
    n_err = sum(e.status in ("error", "refused") for e in result.trace)
    title = (f"Tool trace — {result.tool_calls_executed} executed / {result.tool_calls_requested} requested "
             f"(limit {MAX_TOOL_CALLS})" + (f" — {n_err} failed or refused" if n_err else ""))
    with st.expander(title, expanded=bool(n_err)):
        if not result.trace:
            st.caption("No tool was called.")
            return
        st.dataframe(_trace_frame(result), hide_index=True, width="stretch")
        for e in result.trace:
            label = f"Call {e.index}: `{e.tool}` → **{e.status}**"
            if e.status in ("error", "refused"):
                st.error(f"{label} — {e.error_type}: {e.error}")
            else:
                st.markdown(f"{label} — source `[{e.source_id}]`, sent to model: {e.sent_to_model}")
            st.json({"arguments": dict(e.arguments)}, expanded=False)
            if e.provenance is not None:
                st.json({"provenance": dict(e.provenance)}, expanded=False)
            if e.result is not None:
                st.json({"tool_result": e.result}, expanded=False)


def _render_check(result) -> None:
    rep = result.check
    if rep is None:
        st.warning("No consistency check: there is no answer to check.")
        return
    head = ("Consistency check: no failed checks" if rep.consistent
            else f"Consistency check: {len(rep.failed)} failed check(s)")
    (st.success if rep.consistent else st.error)(head + f" — {CHECKER_KIND}")
    st.caption(CHECKER_NOTE)
    with st.expander(f"Checker findings — passed {len(rep.passed)}, failed {len(rep.failed)}, "
                     f"warnings {len(rep.warnings)}, unverifiable {len(rep.unverifiable)}", expanded=not rep.consistent):
        for title, items in (("Failed", rep.failed), ("Warnings", rep.warnings), ("Unverifiable", rep.unverifiable),
                             ("Passed", rep.passed)):
            st.markdown(f"**{title} ({len(items)})**")
            for f in items:
                st.markdown(f"- `{f.code}` — {f.message}" + (f"  \n  _“{f.text}”_" if f.text else ""))
        st.markdown("**Limitations**")
        for lim in LIMITATIONS:
            st.markdown(f"- {lim}")


def _render(item) -> None:
    with st.chat_message("user"):
        st.text(item["question"])
    with st.chat_message("assistant"):
        result = item["result"]
        if result is None:
            (st.warning if item["kind"] == "no_script" else st.error)(item["notice"])
            return
        if result.is_mock:
            st.markdown(f":orange-badge[MOCK] {result.label} · model `{result.model}`")
        if result.status == "answered":
            st.markdown(result.answer)
        else:
            st.error(f"No answer (status `{result.status}`): {result.error}")
        _render_trace(result)
        if result.answer is not None:
            _render_citations(result)
        _render_check(result)


# ------------------------------------------------------------------------------------------------ page
def main() -> None:
    st.title("Research Assistant")
    st.warning(MOCK_NOTE)
    st.info(UNAVAILABLE_NOTE)
    st.caption(CHECKER_NOTE)
    ss = _state()
    if ss["ra_registry"] is None:
        st.error("The research tools could not be loaded, so no question can be answered: "
                 f"{ss.get('ra_registry_error', 'unknown error')}")
        return
    with st.sidebar:
        if st.button("Clear conversation", key="ra_clear"):
            ss["ra_history"] = []
    questions = list(ss["ra_catalogue"])
    col1, col2 = st.columns([4, 1], vertical_alignment="bottom")
    choice = col1.selectbox("Sample questions (answerable in MOCK mode)", questions, index=None,
                            placeholder="Choose a sample question", key="ra_sample")
    ask = col2.button("Ask", key="ra_ask", type="primary")
    typed = st.chat_input("Type a question (MOCK mode answers only the sample questions)", key="ra_chat")
    if ask:
        if choice:
            _ask(ss, choice)
        else:
            st.warning("Choose a sample question first.")
    if typed is not None:
        if typed.strip():
            _ask(ss, typed.strip())
        else:
            st.warning("Empty question — nothing was sent.")
    if not ss["ra_history"]:
        st.caption("No questions asked yet in this session.")
    for item in ss["ra_history"]:
        _render(item)


main()
