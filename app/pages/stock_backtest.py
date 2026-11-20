"""Stock & Backtest page (M9, D37; Day 13): one stock and strategy from the saved D59 baseline.

Metrics come from the existing ``get_backtest_summary`` tool (source_id + provenance); the equity path from the run's
hash-checked ``equity.parquet``. Each run is independent with its own starting capital; nothing is aggregated.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from atrp.agent.tools import build_registry
from atrp.common.config import load_settings
from atrp.dashboard.data import DashboardDataError, baseline_run, equity_curve, inr
from atrp.llm import ToolCall

METRICS = ("n_returns", "sharpe", "sharpe_reason", "sortino", "sortino_reason", "exposure", "cagr", "max_drawdown",
           "win_rate", "win_rate_reason", "completed_cycles", "fills", "total_cost_inr", "final_equity_inr")


@st.cache_resource
def _registry():
    return build_registry()


def main() -> None:
    st.title("Stock & Backtest")
    st.caption("Saved D59 descriptive baseline — historical backtest, not a prediction and not investment advice.")
    try:
        run, reg = baseline_run(), _registry()
    except Exception as e:  # noqa: BLE001
        st.error(f"The saved D59 baseline could not be loaded: {type(e).__name__}: {e}")
        return
    tickers = sorted(run.starts["ticker"])
    strategies = sorted(run.summary["strategy"].unique())
    c1, c2 = st.columns(2)
    ticker = c1.selectbox("Stock (research universe)", tickers, index=tickers.index("INFY.NS")
                          if "INFY.NS" in tickers else 0, key="sb_ticker")
    strategy = c2.selectbox("Strategy", strategies, key="sb_strategy")
    ident = run.manifest["identifiers"]
    res = reg.execute(ToolCall("ui", "get_backtest_summary", {"symbol": ticker, "strategy": strategy,
                                                              "cost_schedule": ident["cost_schedule_id"],
                                                              "scale": ident["cost_scale"]}))
    st.caption(f"Source `[{res['source_id']}]` · run `{res['provenance']['run_id']}` · as of "
               f"{res['provenance']['as_of']}")
    if res["status"] != "ok":
        st.warning(f"Not available: {res['data']['reason']}")
        return
    cells = res["data"]["cells"]
    whole = cells["whole"]
    st.markdown(f"Evaluation {whole['eval_start']} → {whole['eval_end']} (start basis `{whole['start_basis']}`); "
                f"starting capital {inr(load_settings().portfolio.initial_capital_inr, 0)}; final equity "
                f"{inr(whole['final_equity_inr'])}.")
    table = pd.DataFrame([{"cell": c, **{k: cells[c].get(k) for k in METRICS}} for c in ("whole", "bull", "bear",
                                                                                          "sideways")])
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Regime cells attribute returns to the index's primary regime label (descriptive only). CAGR, drawdown "
               "and win rate are whole-run metrics; empty cells are undefined metrics with the stated reason.")
    try:
        eq = equity_curve(run, ticker, strategy)
    except DashboardDataError as e:
        st.error(f"Equity curve unavailable: {e}")
        return
    st.subheader("Equity of this independent run (₹)")
    st.line_chart(eq.set_index(pd.to_datetime(eq["session_date"]))["equity"], height=280)
    st.caption(f"{len(eq)} saved sessions from `equity.parquet` (hash-checked against the run manifest).")


main()
