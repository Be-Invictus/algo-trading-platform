"""GenAI 1 acceptance (PLANNING §9.3 Day 10, §9.4; D29 mock-only, D36 Path B scope).

On the real saved D59 baseline (``results/baseline_*``, hash-verified): the four D36 tools return grounded results
whose values equal the saved files, and the mock-driven round trip (scripted tool call -> real tool -> result back to
the mock -> scripted final answer citing the real ``source_id``) passes. The mock output is labelled MOCK; this is a
pipeline test, not a live-provider or answer-quality test. Skipped without the local results.
"""
from __future__ import annotations

import json

import pandas as pd
import pytest

from atrp.agent import tools as T
from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.llm import Message, MockLLMClient, ToolCall

RUNS = sorted(p for p in (PROJECT_ROOT / "results").glob("baseline_*") if (p / "manifest.json").is_file())
pytestmark = pytest.mark.skipif(len(RUNS) != 1, reason="needs exactly one local D59 baseline run")
FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "llm" / "round_trip_backtest.json"


@pytest.fixture(scope="module")
def reg():
    return T.build_registry()


@pytest.fixture(scope="module")
def summary():
    return pd.read_csv(RUNS[0] / "summary.csv")


def test_registry_is_the_d36_set_over_a_verified_run(reg):
    assert reg.names() == T.D36_TOOLS
    man = json.loads((RUNS[0] / "manifest.json").read_text(encoding="utf-8"))
    assert man["dry_run"] is False
    assert file_sha256(RUNS[0] / "summary.csv") == man["outputs"]["summary.csv"]["sha256"]


def test_backtest_summary_equals_saved_rows(reg, summary):
    r = reg.execute(ToolCall("x", "get_backtest_summary", {"symbol": "INFY", "strategy": "ma_50_200",
                                                           "cost_schedule": "standardized", "scale": 1.0}))
    assert r["status"] == "ok" and r["provenance"]["run_id"] == RUNS[0].name
    for cell, rec in r["data"]["cells"].items():
        row = summary[(summary.ticker == "INFY.NS") & (summary.strategy == "ma_50_200") & (summary.cell == cell)]
        assert len(row) == 1
        for col in ("n_returns", "sharpe", "sortino", "exposure", "final_equity_inr"):
            v = row.iloc[0][col]
            assert rec[col] == (None if pd.isna(v) else v)


def test_universe_compare_has_48_stocks_and_no_hypothesis_outcome(reg):
    r = reg.execute(ToolCall("x", "compare_strategies", {"symbol": "universe", "regime": "whole"}))
    d = r["data"]
    assert d["universe"] == {"research": 49, "d41_eligible": 48, "d41_ineligible": ["ADANIENT.NS"]}
    assert len(d["rows"]) == 192 and d["aggregate"] is None
    assert set(d["hypotheses"].values()) == {T.NOT_EVALUATED}


def test_regime_analysis_matches_label_file(reg):
    r = reg.execute(ToolCall("x", "get_regime_analysis", {"period": "2015-01-01..2026-11-09"}))
    lab = pd.read_parquet(PROJECT_ROOT / r["provenance"]["file"])
    lab = lab[pd.to_datetime(lab.session_date) >= "2015-01-01"]
    got = {x["regime"]: x["sessions"] for x in r["data"]["distribution"]}
    assert got == {k: int((lab.regime == k).sum()) for k in ("bull", "bear", "sideways")}
    assert r["data"]["unlabelled_sessions"] == int(lab.regime.isna().sum())


def test_sentiment_not_available_on_real_registry(reg):
    r = reg.execute(ToolCall("x", "get_sentiment", {"symbol": "RELIANCE", "window": 20}))
    assert r["status"] == "not_available" and r["data"]["sentiment"] is None


def test_mock_round_trip_on_saved_results(reg):
    client = MockLLMClient.from_file(FIXTURE)
    msgs = [Message.system("Use only this turn's tool outputs and cite [source_id]. No investment advice."),
            Message.user("What does the saved baseline show for INFY with the 50/200 moving-average strategy?")]
    first = client.complete(msgs, reg.specs())
    (call,) = first.tool_calls
    result = reg.execute(call)
    assert result["status"] == "ok" and result["source_id"].startswith("bt-")
    assert {"run_id", "config_hash", "as_of"} <= set(result["provenance"])
    msgs += [Message.assistant(None, first.tool_calls), T.tool_result_message(call, result)]
    final = client.complete(msgs, reg.specs())
    assert final.model == "MOCK:round_trip_backtest" and "MOCK" in final.text
    assert f"[{result['source_id']}]" in final.text and final.tool_calls == ()
    assert client.remaining == 0
