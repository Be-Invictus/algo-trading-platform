"""Day 13: all five D37 dashboard pages rendered with AppTest on the real saved results (D59 run, screener run,
GenAI 3 evidence). Skipped without the local results."""
from __future__ import annotations

import socket

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from atrp.common.config import PROJECT_ROOT

RUNS = sorted(p for p in (PROJECT_ROOT / "results").glob("baseline_*") if (p / "manifest.json").is_file())
pytestmark = pytest.mark.skipif(len(RUNS) != 1, reason="needs exactly one local D59 baseline run")
APP = str(PROJECT_ROOT / "app" / "streamlit_app.py")
PAGE = lambda name: str(PROJECT_ROOT / "app" / "pages" / f"{name}.py")  # noqa: E731


def _text(at):
    parts = [*at.markdown, *at.caption, *at.warning, *at.info, *at.error, *at.success]
    return "\n".join(str(x.value) for x in parts)


def _page(name):
    at = AppTest.from_file(PAGE(name), default_timeout=60).run()
    assert not at.exception, at.exception
    return at


def test_entry_default_overview_and_mock_indicator():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and at.title[0].value == "Overview"
    side = "\n".join(str(x.value) for x in [*at.sidebar.markdown, *at.sidebar.caption])
    assert "LLM mode: MOCK (D29)" in side and "no live mode to switch to" in side
    assert not at.sidebar.toggle and not at.sidebar.radio and not at.toggle      # no live/mock switch control
    # AppTest's switch_page runs the page script itself (not the entry script), so the entry's sidebar indicator is
    # only checked on the entry run above; under `streamlit run` the entry script runs on every page.
    for page, title in (("pages/stock_backtest.py", "Stock & Backtest"),
                        ("pages/comparison.py", "Strategy & Regime Comparison"),
                        ("pages/research_assistant.py", "Research Assistant"), ("pages/reports.py", "Reports")):
        at = at.switch_page(page).run()
        assert not at.exception and at.title[0].value == title


def test_overview_status_and_screener_table():
    at = _page("overview")
    text = _text(at)
    assert "192 independent single-stock runs (48 stocks × 4 strategies)" in text
    assert "₹10,00,000" in text and "not a portfolio" in text
    assert "49 research stocks, 48 D41-eligible" in text and "ADANIENT.NS (insufficient_valid_sessions)" in text
    assert "Schedule A (standardized)" in text
    status = at.dataframe[0].value
    assert set(status["status"]) >= {"not evaluated (time)", "not available (Path B)", "not implemented", "deferred"}
    scr = at.dataframe[1].value
    saved = pd.read_csv(PROJECT_ROOT / "data" / "processed" / "screener" / "screener_20261114T195757IST.csv")
    assert list(scr["ticker"]) == list(saved["ticker"]) and list(scr["rank"]) == list(saved["rank"])
    assert "not investment advice" in text and "cached historical data, not live" in text.lower()
    assert "has not been re-run on the later build" in text


def test_stock_backtest_values_match_summary():
    at = _page("stock_backtest")
    t = at.dataframe[0].value.set_index("cell")
    csv = pd.read_csv(RUNS[0] / "summary.csv")
    row = csv[(csv.ticker == "INFY.NS") & (csv.strategy == "bollinger_20_2") & (csv.cell == "whole")].iloc[0]
    assert at.selectbox(key="sb_strategy").value == "bollinger_20_2"
    assert t.loc["whole", "sharpe"] == row["sharpe"] and t.loc["whole", "final_equity_inr"] == row["final_equity_inr"]
    assert "Source `[bt-" in _text(at) and len(at.get("vega_lite_chart")) == 1
    at.selectbox(key="sb_ticker").select("ADANIENT.NS")
    at = at.run()
    assert "Not available: D41-ineligible" in _text(at) and not at.dataframe


def test_comparison_universe_and_status_sections():
    at = _page("comparison")
    rows = at.dataframe[0].value
    assert len(rows) == 192 and "mean" not in " ".join(rows.columns).lower()
    hyp = at.dataframe[1].value
    assert set(hyp["status"]) == {"not evaluated (time)"} and list(hyp["hypothesis"]) == ["H1", "H2", "H3"]
    text = _text(at)
    assert "not_available" in text and "not neutral" in text and "no strategy is ranked" in text
    lstm = at.dataframe[2].value
    assert "not implemented" in set(lstm["status"])
    at.selectbox(key="cmp_scope").select("TCS.NS")
    at.selectbox(key="cmp_regime").select("bear")
    at = at.run()
    tcs = at.dataframe[0].value
    csv = pd.read_csv(RUNS[0] / "summary.csv")
    exp = csv[(csv.ticker == "TCS.NS") & (csv.cell == "bear")].sort_values("strategy")
    assert list(tcs["sharpe"]) == list(exp["sharpe"])


def test_reports_page_shows_committed_evidence():
    at = _page("reports")
    assert at.selectbox(key="rp_folder").value == "agent_eval_20261120T223626IST"
    assert "Narrative: no failed checks" in _text(at) and list(at.dataframe[0].value["numerator"])[-1] == 10


def test_pages_make_no_external_connection(monkeypatch):
    attempts = []
    real = socket.socket.connect

    def guard(sock, address, *a, **k):
        if (address[0] if isinstance(address, tuple) else str(address)) not in ("127.0.0.1", "::1", "localhost"):
            attempts.append(address)
            raise AssertionError(f"network access attempted: {address}")
        return real(sock, address, *a, **k)
    monkeypatch.setattr(socket.socket, "connect", guard)
    for name in ("overview", "stock_backtest", "comparison", "reports"):
        _page(name)
    assert attempts == []
