"""GenAI 3 on the real saved D59 run: report, 10-question evaluation, negative controls and the Reports page.

MOCK narrative/answers (D29); real tools, checker and metrics. Evidence is written only to pytest's tmp_path.
Skipped without the local results.
"""
from __future__ import annotations

import dataclasses
import json
import socket

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from atrp.agent.agent import MOCK_LABEL, ResearchAgent
from atrp.agent.tools import build_registry
from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.llm import MockLLMClient
from atrp.reporting import evaluation as ev
from atrp.reporting.evidence import new_eval_id, write_evidence
from atrp.reporting.report import build_report, render_markdown, report_to_json

RUNS = sorted(p for p in (PROJECT_ROOT / "results").glob("baseline_*") if (p / "manifest.json").is_file())
pytestmark = pytest.mark.skipif(len(RUNS) != 1, reason="needs exactly one local D59 baseline run")
YEARS = (2015,)


@pytest.fixture(scope="module")
def reg():
    return build_registry()


@pytest.fixture(scope="module")
def report(reg):
    s = load_settings()
    return build_report(reg, MockLLMClient.from_file(ev.script_path("report_narrative")),
                        period_start=s.study_period.start.isoformat(), context_years=YEARS)


@pytest.fixture(scope="module")
def evaluation(reg):
    return ev.run_evaluation(reg, context_years=YEARS)


def test_report_numbers_trace_to_results_files(report):
    assert report.consistent and report.narrative_is_mock and report.run_id == RUNS[0].name
    per_run = next(t for t in report.tables if t.name == "per_run")
    csv = pd.read_csv(RUNS[0] / "summary.csv")
    whole = csv[csv.cell == "whole"].set_index(["ticker", "strategy"])
    assert len(per_run.rows) == len(whole) == 192
    cols = per_run.columns
    for row in per_run.rows:
        src = whole.loc[(row[0], row[1])]
        for c in ("sharpe", "cagr", "max_drawdown", "final_equity_inr", "total_cost_inr"):
            v = row[cols.index(c)]
            assert (v is None and pd.isna(src[c])) or v == src[c]
    reg_t = next(t for t in report.tables if t.name == "regimes")
    labels = pd.read_parquet(PROJECT_ROOT / report.sources[reg_t.source_id]["provenance"]["file"])
    labels = labels[(pd.to_datetime(labels.session_date) >= "2015-01-01")]
    assert {r[0]: r[1] for r in reg_t.rows} == {k: int((labels.regime == k).sum())
                                               for k in ("bull", "bear", "sideways")}
    assert report.cost_label.startswith("Schedule A (standardized)")


def test_report_rendering_keeps_status_and_labels(report):
    md = render_markdown(report, initial_capital_inr=load_settings().portfolio.initial_capital_inr,
                         mock_label=MOCK_LABEL)
    for s in ("192 independent single-stock runs, each starting with ₹1,000,000", "not a portfolio",
              "H1, H2 and H3 were not evaluated (time)", "## Narrative — MOCK", "not available (Path B)",
              "deferred", "not implemented", "not a hallucination detector"):
        assert s in md, s
    j = report_to_json(report)
    json.dumps(j, allow_nan=False)
    assert j["sources"][next(iter(j["sources"]))]["provenance"]["run_id"]


def test_ten_questions_and_metrics(evaluation):
    records, controls, m = evaluation
    assert [r["qid"] for r in records] == [q.qid for q in ev.QUESTIONS]
    assert all(r["is_mock"] and r["model"].startswith("MOCK:") for r in records)
    assert m["questions_passed"] == {"numerator": 10, "denominator": 10, "rate": 1.0}, \
        [(r["qid"], r["checker_summary"]) for r in records if not r["passed"]]
    assert m["consistency_with_backtest_results"]["denominator"] == 6
    assert m["correct_refusal"] == {"numerator": 1, "denominator": 1, "rate": 1.0}
    assert m["missing_data_handling"]["numerator"] == 3
    by = {r["qid"]: r for r in records}
    assert by["Q09"]["tools_called"] == [] and by["Q07"]["trace"][0]["status"] == "not_available"
    assert by["Q10"]["trace"][0]["status"] == "unavailable"
    assert m["negative_controls_detected"] == {"numerator": 5, "denominator": 5, "rate": 1.0}


def test_independent_backtest_check_catches_tool_drift(reg):
    """If a tool result and the answer agree with each other but not with summary.csv, the re-read flags it."""
    q = ev.QUESTIONS[0]
    res = ResearchAgent(MockLLMClient.from_file(ev.script_path(q.script)), reg, context_years=YEARS).ask(q.question)
    e = res.trace[0]
    drift = json.loads(json.dumps(e.result))
    drift["data"]["cells"]["whole"]["sharpe"] = -0.5
    new_entry = dataclasses.replace(e, result=drift)
    answer = res.answer.replace("-0.2010", "-0.5000")
    from atrp.agent.grounding import check_answer
    tampered = dataclasses.replace(res, trace=(new_entry,), answer=answer,
                                   check=check_answer(answer, {e.source_id: drift}, is_mock=True,
                                                      context_years=YEARS))
    rec = ev.evaluate_answer(q, tampered, context_years=YEARS)
    assert rec["checker_consistent"] is True                      # consistent with the (drifted) tool output
    assert rec["backtest_consistency"]["consistent"] is False and not rec["passed"]


def test_no_external_network(reg, monkeypatch):
    def _blocked(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _blocked)
    rec = ev.run_question(ev.QUESTIONS[2], reg, context_years=YEARS)
    assert rec["passed"]


def _write(tmp_path, report, evaluation):
    records, controls, m = evaluation
    md = render_markdown(report, initial_capital_inr=1_000_000.0, mock_label=MOCK_LABEL)
    files = {"report.md": md, "report.json": ev.dumps(report_to_json(report)),
             "evaluation.json": ev.dumps({"label": ev.EVAL_LABEL, "questions": records}),
             "evaluation.csv": ev.records_frame(records).to_csv(index=False),
             "negative_controls.json": ev.dumps({"controls": controls}), "metrics.json": ev.dumps(m)}
    return write_evidence(tmp_path, new_eval_id(), files, {"label": ev.EVAL_LABEL, "git": {"commit": "abc1234",
                                                                                           "dirty_worktree": True},
                                                            "baseline": {"run_id": report.run_id}})


def test_reports_page_shows_saved_evidence(tmp_path, report, evaluation):
    folder = _write(tmp_path, report, evaluation)
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "pages" / "reports.py"), default_timeout=60)
    at.session_state["rp_root"] = str(tmp_path)
    at.run()
    assert not at.exception and at.title[0].value == "Reports"
    text = "\n".join(str(x.value) for x in [*at.markdown, *at.warning, *at.success, *at.caption, *at.info])
    assert "pipeline test, not a measure of answer quality" in text and "not a hallucination detector" in text
    assert "## Narrative — MOCK" in text and "Narrative: no failed checks" in text
    metrics = at.dataframe[0].value
    assert list(metrics["numerator"]) == [10, 10, 9, 10, 6, 1, 3, 10]
    assert len(at.dataframe[1].value) == 10 and list(at.dataframe[2].value["detected"]) == [True] * 5
    (folder / "metrics.json").write_text("{}", encoding="utf-8")                # tamper -> refused
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "pages" / "reports.py"), default_timeout=60)
    at.session_state["rp_root"] = str(tmp_path)
    at.run()
    assert "cannot be shown" in "\n".join(e.value for e in at.error) and not at.dataframe


def test_reports_page_without_evidence(tmp_path):
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "pages" / "reports.py"), default_timeout=60)
    at.session_state["rp_root"] = str(tmp_path / "none")
    at.run()
    assert not at.exception and "No saved report yet" in "\n".join(x.value for x in at.info)


def test_entry_point_has_two_pages():
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception and at.title[0].value == "Research Assistant"
    assert "Overview, Stock & Backtest, Comparison) are not built yet" in "\n".join(c.value for c in at.caption)
