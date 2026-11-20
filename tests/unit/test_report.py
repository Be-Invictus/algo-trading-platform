"""GenAI 3: report generator (``atrp.reporting.report``) with in-memory tools and dict mock scripts. Offline.

The tool results here are small synthetic test inputs (not results).
"""
from __future__ import annotations

import socket

import pytest

from atrp.agent import tools as T
from atrp.llm import MockLLMClient, ToolSpec
from atrp.reporting import report as R

PROV = {"run_id": "baseline_test", "config_hash": "c" * 64, "as_of": "2015-01-10", "result_label": "Descriptive (test)",
        "hypotheses": {"H1": T.NOT_EVALUATED, "H2": T.NOT_EVALUATED, "H3": T.NOT_EVALUATED},
        "git_commit": "0" * 40, "identifiers": {"cost_schedule_id": "standardized", "cost_scale": 1.0,
                                                 "regime_variant": "primary"},
        "reference_broker": "zerodha (delivery), brokerage Rs 0", "file": "results/baseline_test/summary.csv",
        "file_sha256": "f" * 64, "manifest": "results/baseline_test/manifest.json", "manifest_sha256": "m" * 64}
ROWS = [{"ticker": t, "strategy": s, "eval_start": "2015-01-01", "start_basis": b, "eval_end": "2015-01-10",
         "sessions": 8, "cell": "whole", "sharpe": sh, "sortino": None, "cagr": 0.05, "max_drawdown": 0.2,
         "exposure": 0.5, "win_rate": None, "completed_cycles": 1.0, "fills": 2.0, "total_cost_inr": 100.0,
         "final_equity_inr": 1010000.0}
        for t, b in (("AAA.NS", "study_start"), ("BBB.NS", "readiness")) for s, sh in (("buy_and_hold", 0.11),
                                                                                       ("ma_50_200", 0.22))]


def _cmp(**_):
    return {"tool": "compare_strategies", "source_id": "cmp-1111111111", "status": "ok", "provenance": dict(PROV),
            "data": {"scope": "universe", "regime": "whole", "rows": ROWS,
                     "counts": {"buy_and_hold": {"stocks": 2}, "ma_50_200": {"stocks": 2}},
                     "universe": {"research": 3, "d41_eligible": 2, "d41_ineligible": ["CCC.NS"]},
                     "aggregate": None, "hypotheses": dict(PROV["hypotheses"])}}


def _reg(period):
    return {"tool": "get_regime_analysis", "source_id": "reg-2222222222", "status": "ok",
            "provenance": {"run_id": "regimes_test", "config_hash": "r" * 64, "as_of": "2015-01-10"},
            "data": {"period": period, "sessions": 8, "labelled_sessions": 7, "unlabelled_sessions": 1,
                     "distribution": [{"regime": "bull", "sessions": 4, "share": 0.5714, "episodes": 1,
                                       "median_episode_sessions": 4.0},
                                      {"regime": "bear", "sessions": 3, "share": 0.4286, "episodes": 1,
                                       "median_episode_sessions": 3.0},
                                      {"regime": "sideways", "sessions": 0, "share": 0.0, "episodes": 0,
                                       "median_episode_sessions": None}], "episodes": []}}


def _registry(cmp=_cmp):
    r = T.ToolRegistry()
    r.register(T.Tool(ToolSpec("compare_strategies", "t", {"type": "object", "properties": {
        "symbol": {"type": "string"}, "regime": {"type": "string"}}, "required": ["symbol", "regime"],
        "additionalProperties": False}), cmp, "cmp"))
    r.register(T.Tool(ToolSpec("get_regime_analysis", "t", {"type": "object", "properties": {
        "period": {"type": "string"}}, "required": ["period"], "additionalProperties": False}), _reg, "reg"))
    return r


GOOD = ("MOCK narrative: the baseline has 4 independent runs over 2 D41-eligible stocks of the 3-stock universe "
        "[{source_id:report_cmp}]. The index was bull in 4 sessions and bear in 3 sessions, with 1 unlabelled "
        "[{source_id:report_reg}]. H1, H2 and H3 were not evaluated (time).")


def _client(text=GOOD, calls=None):
    resp = {"text": text, "tool_calls": calls or []}
    if calls:
        resp["text"] = None
    return MockLLMClient({"script_id": "rep", "label": "MOCK report test",
                          "steps": [{"expect_last_role": "tool", "response": resp}]})


def _build(client=None, registry=None):
    return R.build_report(registry or _registry(), client or _client(), period_start="2015-01-01",
                          context_years=(2015,))


def test_tables_are_code_built_from_sources_without_aggregates():
    rep = _build()
    names = [t.name for t in rep.tables]
    assert names == ["run", "universe", "regimes", "per_run"]
    per_run = next(t for t in rep.tables if t.name == "per_run")
    assert per_run.source_id == "cmp-1111111111" and len(per_run.rows) == 4
    idx = per_run.columns.index("sharpe")
    assert sorted(r[idx] for r in per_run.rows) == [0.11, 0.11, 0.22, 0.22]
    uni = dict((r[0], r[1]) for r in next(t for t in rep.tables if t.name == "universe").rows)
    assert uni["research universe"] == 3 and uni["independent runs (stock x strategy)"] == 4
    assert uni["start basis: readiness"] == 1 and uni["start basis: study_start"] == 1
    reg = next(t for t in rep.tables if t.name == "regimes")
    assert reg.source_id == "reg-2222222222" and [r[1] for r in reg.rows] == [4, 3, 0]
    text = " ".join(" ".join(t.columns) + t.title + t.note for t in rep.tables).lower()
    assert "mean" not in text and "median sharpe" not in text and "average" not in text
    assert "summary_given_to_llm" not in rep.summary and "rows" not in rep.summary["compare_strategies"]


def test_mock_narrative_checked_and_labelled():
    rep = _build()
    assert rep.narrative_is_mock and rep.narrative_model == "MOCK:rep"
    assert "[cmp-1111111111]" in rep.narrative and "[reg-2222222222]" in rep.narrative
    assert rep.consistent and "mock_labelled" in rep.check.codes("pass") and rep.template_findings == ()
    md = R.render_markdown(rep, initial_capital_inr=1_000_000.0, mock_label="MOCK label text")
    for s in ("## Narrative — MOCK", "MOCK label text", "not a portfolio", "₹1,000,000", "not evaluated (time)",
              "Not available in this submission", "not a hallucination detector", "source `[cmp-1111111111]`",
              "Schedule A (standardized)", "Limitations of the checker", "Nothing here is investment advice"):
        assert s in md, s


def test_wrong_number_and_template_rules_are_flagged_not_edited():
    text = ("MOCK: the portfolio of 5 runs used historical costs [{source_id:report_cmp}]. H1 was supported.")
    rep = _build(_client(text))
    assert not rep.consistent and rep.narrative == text.replace("{source_id:report_cmp}", "cmp-1111111111")
    codes = rep.check.codes("fail") + [f.code for f in rep.template_findings]
    for c in ("hypothesis_presented_as_evaluated", "portfolio_wording", "d23_naming", "hypothesis_status_absent"):
        assert c in codes, c
    assert {"value_inconsistent", "number_not_in_cited_source"} & set(codes)
    md = R.render_markdown(rep, initial_capital_inr=1e6, mock_label="M")
    assert "There are failed checks" in md and "portfolio_wording" in md


def test_narrative_failures_are_reported():
    rep = _build(_client(calls=[{"id": "x1", "name": "compare_strategies", "arguments": {}}]))
    assert rep.narrative is None and "MockScriptError" in rep.narrative_error and not rep.consistent
    exhausted = _client("MOCK: plain text without citations.")
    exhausted.complete(_dummy_msgs(), ())                       # use up the only scripted step
    rep = _build(exhausted)
    assert rep.narrative is None and "MockScriptExhausted" in rep.narrative_error
    assert "_No narrative:" in R.render_markdown(rep, initial_capital_inr=1e6, mock_label="M")


def _dummy_msgs():
    from atrp.llm import Message
    return [Message.user("q"), Message.assistant(None, (R.ToolCall("t1", "compare_strategies", {}),)),
            Message.tool("t1", "compare_strategies", '{"source_id": "cmp-1111111111"}')]


def test_untrusted_source_refused():
    def unavailable(**_):
        out = _cmp()
        out["status"] = "unavailable"
        return out
    with pytest.raises(R.ReportError):
        _build(registry=_registry(unavailable))


def test_d23_cost_labels():
    ident = {"cost_schedule_id": "standardized", "cost_scale": 1.0}
    assert R.cost_schedule_label(ident, "zerodha").startswith("Schedule A (standardized)")
    hist = {"cost_schedule_id": "historical", "cost_scale": 1.0}
    assert R.cost_schedule_label(hist, "z", substitutions=True).startswith(
        "Schedule B — historical with Schedule A substitutions")
    with pytest.raises(R.ReportError):
        R.cost_schedule_label({"cost_schedule_id": "x"}, "z")


def test_report_json_keeps_findings_and_sources():
    rep = _build(_client("MOCK: there were 9 runs [{source_id:report_cmp}]. H1–H3 were not evaluated (time)."))
    j = R.report_to_json(rep)
    assert j["consistent"] is False and j["check"]["failed"] >= 1
    assert {f["code"] for f in j["check"]["findings"]} >= {"citation_valid", "mock_labelled"}
    assert set(j["sources"]) == {"cmp-1111111111", "reg-2222222222"}
    assert j["narrative"]["is_mock"] is True and len(j["tables"]) == 4


def test_no_network(monkeypatch):
    def _blocked(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _blocked)
    assert _build().consistent
