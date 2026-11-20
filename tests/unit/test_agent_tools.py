"""GenAI 1: the D36 tool registry (``atrp.agent.tools``) on a small synthetic saved-result folder.

Offline. The synthetic run mimics the D59 output layout (manifest + summary.csv + starts.csv); its numbers are
test inputs, not results. Covers registration, argument validation, unavailable data, provenance, source_id
determinism, integrity refusals and the mock-driven tool-call round trip.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta

import pandas as pd
import pytest

from atrp.agent import tools as T
from atrp.analytics.regime_slicing import RegimeLabels
from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.llm import Message, MockLLMClient, ToolCall

FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "llm" / "round_trip_backtest.json"
RUN_ID = "baseline_20990101T000000IST"
TICKERS = ("INFY.NS", "M&M.NS")
STRATS = ("buy_and_hold", "ma_50_200")
SOURCE_ID = re.compile(r"^(bt|cmp|reg|sent)-[0-9a-f]{10}$")


def _summary() -> pd.DataFrame:
    rows, k = [], 0
    for t in TICKERS:
        for s in STRATS:
            for c in T.CELLS:
                k += 1
                rows.append({"run_label": "Descriptive baseline result (test)", "ticker": t, "strategy": s,
                             "label": "x", "cost_schedule_id": "standardized", "cost_scale": 1.0,
                             "regime_variant": "primary", "reference_broker": "zerodha (delivery), brokerage Rs 0",
                             "cost_provenance": "brokerage=primary_verified", "secondary_only_components": "stt",
                             "eval_start": "2015-01-01", "eval_end": "2015-03-31", "cell": c, "n_returns": 10 + k,
                             "sharpe": None if (s == "ma_50_200" and c == "bear") else round(0.01 * k, 4),
                             "sharpe_reason": "no_exposure" if (s == "ma_50_200" and c == "bear") else None})
    return pd.DataFrame(rows)


def _write_run(root, *, dry_run=False, run_id=RUN_ID, folder=RUN_ID):
    rd = root / "results" / folder
    rd.mkdir(parents=True)
    _summary().to_csv(rd / "summary.csv", index=False)
    pd.DataFrame({"ticker": ["INFY.NS", "ADANIENT.NS", "M&M.NS"], "d41_eligible": [True, False, True],
                  "d41_reason": [None, "insufficient_valid_sessions", None]}).to_csv(rd / "starts.csv", index=False)
    man = {"run_id": run_id, "dry_run": dry_run, "label": "Descriptive baseline result (test)",
           "hypotheses": {"H1": T.NOT_EVALUATED, "H2": T.NOT_EVALUATED, "H3": T.NOT_EVALUATED},
           "git": {"commit": "0" * 40}, "identifiers": {"cost_schedule_id": "standardized", "cost_scale": 1.0,
                                                         "regime_variant": "primary"},
           "reference_broker": "zerodha (delivery), brokerage Rs 0", "cost_provenance": {"brokerage": "primary_verified"},
           "config_sha256": {"strategies": "a" * 64, "regimes": "b" * 64}, "data_sha256": {},
           "calendar": {"run_end": "2015-03-31"},
           "outputs": {n: {"sha256": file_sha256(rd / n)} for n in ("summary.csv", "starts.csv")}}
    (rd / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    return rd


def _labels() -> RegimeLabels:
    days = [date(2014, 12, 30), date(2014, 12, 31)] + [date(2015, 1, 1) + timedelta(days=i) for i in range(10)]
    vals = [None, None, "bull", "bull", "bull", None, "bear", "bear", "sideways", "sideways", "bull", "bull"]
    s = pd.Series(vals, index=pd.Index(days, dtype=object, name="session_date"), dtype=object, name="regime")
    return RegimeLabels(s, "primary", date(2015, 1, 1), "data/manifests/regimes_primary_TEST.json", "m" * 64,
                        "data/processed/regimes/regimes_primary_TEST.parquet", "f" * 64, "c" * 64)


def _registry(run) -> T.ToolRegistry:
    tools = T.PlatformTools(run, _labels())
    reg = T.ToolRegistry()
    for name, (spec, prefix) in T._specs(tools).items():
        reg.register(T.Tool(spec, getattr(tools, name), prefix))
    return reg


@pytest.fixture()
def run(tmp_path):
    _write_run(tmp_path)
    return T.load_baseline_run(tmp_path / "results" / RUN_ID, root=tmp_path)


@pytest.fixture()
def reg(run):
    return _registry(run)


def _call(reg, name, **args):
    return reg.execute(ToolCall("c", name, args))


BT = dict(symbol="INFY", strategy="ma_50_200", cost_schedule="standardized", scale=1.0)


# ------------------------------------------------------------------------------------------- registration
def test_registers_exactly_the_d36_tools(reg):
    assert reg.names() == T.D36_TOOLS
    assert [s.name for s in reg.specs()] == list(T.D36_TOOLS)
    for s in reg.specs():
        assert s.parameters["additionalProperties"] is False and s.parameters["required"]


def test_duplicate_and_unknown_tools(reg):
    with pytest.raises(T.ToolError):
        reg.register(reg.get("get_sentiment"))
    with pytest.raises(T.ToolNotFoundError):
        reg.execute(ToolCall("c", "get_market_data", {}))
    with pytest.raises(T.ToolNotFoundError):
        reg.execute(ToolCall("c", "get_lstm_results", {}))


# ------------------------------------------------------------------------------------------- valid calls
def test_backtest_summary_values_and_provenance(reg, run, tmp_path):
    r = _call(reg, "get_backtest_summary", **BT)
    assert r["status"] == "ok" and SOURCE_ID.match(r["source_id"]) and r["source_id"].startswith("bt-")
    csv = pd.read_csv(tmp_path / "results" / RUN_ID / "summary.csv")
    for cell, rec in r["data"]["cells"].items():
        row = csv[(csv.ticker == "INFY.NS") & (csv.strategy == "ma_50_200") & (csv.cell == cell)].iloc[0]
        assert rec["n_returns"] == row["n_returns"]
        assert rec["sharpe"] == (None if pd.isna(row["sharpe"]) else row["sharpe"])   # NaN -> None, never filled
    assert r["data"]["cells"]["bear"]["sharpe"] is None and r["data"]["cells"]["bear"]["sharpe_reason"] == "no_exposure"
    p = r["provenance"]
    assert p["run_id"] == RUN_ID and p["as_of"] == "2015-03-31"
    assert p["file_sha256"] == file_sha256(tmp_path / "results" / RUN_ID / "summary.csv")
    canon = json.dumps(run.manifest["config_sha256"], sort_keys=True, separators=(",", ":"))
    assert p["config_hash"] == hashlib.sha256(canon.encode()).hexdigest()
    assert set(p["hypotheses"].values()) == {T.NOT_EVALUATED}
    assert "run_label" not in r["data"]["cells"]["whole"]           # moved to provenance
    json.dumps(r, allow_nan=False)


def test_source_id_deterministic_and_argument_sensitive(reg, run, tmp_path):
    a = _call(reg, "get_backtest_summary", **BT)
    assert _call(reg, "get_backtest_summary", **{**BT, "symbol": "INFY.NS"})["source_id"] == a["source_id"]
    assert _call(reg, "get_backtest_summary", **{**BT, "strategy": "buy_and_hold"})["source_id"] != a["source_id"]
    assert _call(reg, "get_backtest_summary", **{**BT, "scale": 1})["source_id"] == a["source_id"]   # 1 == 1.0
    expected = T._source_id("bt", "get_backtest_summary", {**BT, "symbol": "INFY.NS"}, run.summary_sha256)
    assert a["source_id"] == expected
    assert T._source_id("bt", "get_backtest_summary", {**BT, "symbol": "INFY.NS"}, "0" * 64) != expected


def test_compare_one_stock_and_universe(reg):
    r = _call(reg, "compare_strategies", symbol="M&M.NS", regime="bull")
    assert r["status"] == "ok" and [x["strategy"] for x in r["data"]["rows"]] == list(STRATS)
    assert r["data"]["hypotheses"] == {"H1": T.NOT_EVALUATED, "H2": T.NOT_EVALUATED, "H3": T.NOT_EVALUATED}
    u = _call(reg, "compare_strategies", symbol="universe", regime="bear")
    d = u["data"]
    assert len(d["rows"]) == len(TICKERS) * len(STRATS) and d["aggregate"] is None
    assert d["counts"]["ma_50_200"] == {"stocks": 2, "stocks_with_sharpe": 0}
    assert d["universe"] == {"research": 3, "d41_eligible": 2, "d41_ineligible": ["ADANIENT.NS"]}


def test_regime_analysis_counts_unlabelled_and_flags_truncation(reg):
    r = _call(reg, "get_regime_analysis", period="2015-01-02..2015-01-07")
    d = r["data"]
    assert r["status"] == "ok" and r["source_id"].startswith("reg-")
    assert (d["sessions"], d["labelled_sessions"], d["unlabelled_sessions"]) == (6, 5, 1)
    dist = {x["regime"]: x["sessions"] for x in d["distribution"]}
    assert dist == {"bull": 2, "bear": 2, "sideways": 1}
    first, last = d["episodes"][0], d["episodes"][-1]
    assert first["regime"] == "bull" and first["truncated_by_period_start"] is True    # 2015-01-01 is bull too
    assert last["regime"] == "sideways" and last["truncated_by_period_end"] is True
    assert r["provenance"]["run_id"] == "regimes_primary_TEST" and r["provenance"]["config_hash"] == "c" * 64
    whole = _call(reg, "get_regime_analysis", period="2015")
    assert whole["data"]["covered"] == {"first_session": "2015-01-01", "last_session": "2015-01-10"}
    assert not any(e["truncated_by_period_start"] for e in whole["data"]["episodes"])


def test_sentiment_is_not_available_and_has_no_numbers(reg):
    r = _call(reg, "get_sentiment", symbol="INFY", window=5)
    assert r["status"] == "not_available" and r["source_id"].startswith("sent-")
    assert r["data"]["sentiment"] is None and r["data"]["headlines"] is None
    assert "not neutral" in r["data"]["reason"]
    assert r["provenance"]["run_id"] is None and r["provenance"]["config_hash"] is None
    numbers = [v for k, v in r["data"].items() if isinstance(v, (int, float)) and k != "window_sessions"]
    assert numbers == []


# ------------------------------------------------------------------------------------------- unavailable
@pytest.mark.parametrize("over, why", [({"cost_schedule": "historical"}, "not run"), ({"scale": 2.0}, "not run"),
                                       ({"scale": 0}, "not run"), ({"symbol": "ADANIENT"}, "D41-ineligible")])
def test_unavailable_results_are_explicit(reg, over, why):
    r = _call(reg, "get_backtest_summary", **{**BT, **over})
    assert r["status"] == "unavailable" and why in r["data"]["reason"] and SOURCE_ID.match(r["source_id"])
    assert "cells" not in r["data"]


def test_unavailable_compare_and_regime_period(reg):
    r = _call(reg, "compare_strategies", symbol="ADANIENT.NS", regime="whole")
    assert r["status"] == "unavailable" and "rows" not in r["data"]
    for period in ("2014", "2016", "2014-01-01..2014-12-31"):
        r = _call(reg, "get_regime_analysis", period=period)
        assert r["status"] == "unavailable" and "distribution" not in r["data"]


# ------------------------------------------------------------------------------------------- invalid arguments
@pytest.mark.parametrize("name, args", [
    ("get_backtest_summary", {k: v for k, v in BT.items() if k != "scale"}),              # missing
    ("get_backtest_summary", {**BT, "extra": 1}),                                          # extra
    ("get_backtest_summary", {**BT, "scale": "1"}),                                        # wrong type
    ("get_backtest_summary", {**BT, "scale": True}),
    ("get_backtest_summary", {**BT, "scale": -1}),
    ("get_backtest_summary", {**BT, "strategy": "lstm"}),
    ("get_backtest_summary", {**BT, "symbol": "infy"}),                                    # pattern (upper case)
    ("get_backtest_summary", {**BT, "symbol": "TCS"}),                                     # not in universe
    ("compare_strategies", {"symbol": "INFY", "regime": "crash"}),
    ("compare_strategies", {"symbol": "Universe", "regime": "bull"}),
    ("get_regime_analysis", {"period": "2020-01"}),
    ("get_regime_analysis", {"period": "2020-02-30..2020-03-01"}),
    ("get_regime_analysis", {"period": "2021-01-01..2020-01-01"}),
    ("get_sentiment", {"symbol": "INFY", "window": 0}),
    ("get_sentiment", {"symbol": "INFY", "window": 2.5}),
])
def test_invalid_arguments_raise(reg, name, args):
    with pytest.raises(T.ToolArgumentError):
        reg.execute(ToolCall("c", name, args))


# ------------------------------------------------------------------------------------------- integrity
def test_tampered_summary_refused(tmp_path):
    rd = _write_run(tmp_path)
    with open(rd / "summary.csv", "a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(T.ResultIntegrityError, match="SHA-256"):
        T.load_baseline_run(rd, root=tmp_path)


def test_dry_run_and_mismatched_run_id_refused(tmp_path):
    with pytest.raises(T.ResultIntegrityError, match="dry run"):
        T.load_baseline_run(_write_run(tmp_path, dry_run=True), root=tmp_path)
    with pytest.raises(T.ResultIntegrityError, match="differs from folder"):
        T.load_baseline_run(_write_run(tmp_path, run_id="other", folder="baseline_x"), root=tmp_path)
    with pytest.raises(T.ResultIntegrityError, match="not found"):
        T.load_baseline_run(tmp_path / "nowhere", root=tmp_path)


def test_find_baseline_run_needs_exactly_one(tmp_path):
    (tmp_path / "results").mkdir()
    with pytest.raises(T.ResultIntegrityError):
        T.find_baseline_run(tmp_path / "results")
    _write_run(tmp_path)
    (tmp_path / "results" / "dryrun_baseline_x").mkdir()            # dry-run folders are not candidates
    assert T.find_baseline_run(tmp_path / "results").name == RUN_ID
    (tmp_path / "results" / "baseline_second").mkdir()
    with pytest.raises(T.ResultIntegrityError, match="exactly one"):
        T.find_baseline_run(tmp_path / "results")


def test_missing_rows_raise_not_fabricate(run):
    broken = T.BaselineRun(**{**run.__dict__, "summary": run.summary[run.summary.cell != "bear"]})
    with pytest.raises(T.ResultIntegrityError):
        T.PlatformTools(broken, _labels())
    partial = T.BaselineRun(**{**run.__dict__, "summary": run.summary.iloc[1:]})
    with pytest.raises(T.ResultIntegrityError):
        T.PlatformTools(partial, _labels()).get_backtest_summary("INFY.NS", "buy_and_hold", "standardized", 1.0)


def test_malformed_tool_result_rejected(reg):
    bad = T.Tool(reg.get("get_sentiment").spec, lambda **k: {"tool": "get_sentiment", "source_id": "x",
                                                                "status": "ok", "data": float("nan"),
                                                                "provenance": {"run_id": None, "config_hash": None,
                                                                               "as_of": None}}, "sent")
    r2 = T.ToolRegistry()
    r2.register(bad)
    with pytest.raises(ValueError):
        r2.execute(ToolCall("c", "get_sentiment", {"symbol": "INFY", "window": 1}))


# ------------------------------------------------------------------------------------------- round trip
def test_mock_round_trip_on_synthetic_run(reg):
    client = MockLLMClient.from_file(FIXTURE)
    msgs = [Message.system("Answer only from tool outputs."), Message.user("Summarise INFY ma_50_200.")]
    first = client.complete(msgs, reg.specs())
    assert first.text is None and len(first.tool_calls) == 1
    call = first.tool_calls[0]
    result = reg.execute(call)
    msgs += [Message.assistant(None, first.tool_calls), T.tool_result_message(call, result)]
    assert json.loads(msgs[-1].content) == result
    final = client.complete(msgs, reg.specs())
    assert final.model == "MOCK:round_trip_backtest" and final.text.startswith("[MOCK")
    assert f"[{result['source_id']}]" in final.text and client.remaining == 0
