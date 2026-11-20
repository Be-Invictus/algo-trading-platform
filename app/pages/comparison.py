"""Strategy & Regime Comparison page (M9, D37 with the Path B scope; Day 13 / Milestone C under Path B).

Shows the D59 descriptive baseline per stock (``compare_strategies``; no aggregate, no ranking), the sentiment status
(``get_sentiment``: not available, Path B), H1–H3 "not evaluated (time)" and the LSTM status (M7 not implemented).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from atrp.agent.tools import CELLS, UNIVERSE, build_registry
from atrp.dashboard.data import baseline_run
from atrp.llm import ToolCall
from atrp.reporting.report import UNAVAILABLE

COLUMNS = ("ticker", "strategy", "eval_start", "n_returns", "sharpe", "sharpe_reason", "sortino", "exposure", "cagr",
           "max_drawdown", "final_equity_inr")


@st.cache_resource
def _registry():
    return build_registry()


def main() -> None:
    st.title("Strategy & Regime Comparison")
    st.info("**Descriptive baseline only (D59, Path B).** H1, H2 and H3 were not evaluated (time); no hypothesis test "
            "was run. Tables list saved per-run values side by side; no strategy is ranked or called superior, and "
            "no cross-stock aggregate is computed.")
    try:
        run, reg = baseline_run(), _registry()
    except Exception as e:  # noqa: BLE001
        st.error(f"The saved D59 baseline could not be loaded: {type(e).__name__}: {e}")
        return
    eligible = sorted(run.summary["ticker"].unique())
    c1, c2 = st.columns(2)
    scope = c1.selectbox("Scope", [UNIVERSE, *eligible], key="cmp_scope")
    regime = c2.selectbox("Regime cell", list(CELLS), key="cmp_regime")
    res = reg.execute(ToolCall("ui", "compare_strategies", {"symbol": scope, "regime": regime}))
    d = res["data"]
    st.caption(f"Source `[{res['source_id']}]` · run `{res['provenance']['run_id']}` · as of "
               f"{res['provenance']['as_of']} · {len(d['rows'])} rows")
    rows = pd.DataFrame(d["rows"])
    st.dataframe(rows[[c for c in COLUMNS if c in rows.columns]], hide_index=True, width="stretch")
    if scope == UNIVERSE:
        st.caption(f"Universe: {d['universe']['research']} research stocks, {d['universe']['d41_eligible']} "
                   f"D41-eligible; not backtested: {', '.join(d['universe']['d41_ineligible'])}. {d['aggregate_note']}.")

    st.subheader("Hypotheses")
    st.dataframe(pd.DataFrame([{"hypothesis": h, "status": s} for h, s in d["hypotheses"].items()]),
                 hide_index=True, width="stretch")
    st.subheader("Sentiment")
    sym = eligible[0] if scope == UNIVERSE else scope
    sent = reg.execute(ToolCall("ui", "get_sentiment", {"symbol": sym, "window": 20}))
    st.warning(f"News sentiment for {sent['data']['symbol']}: **{sent['status']}** — {sent['data']['reason']} "
               f"(source `[{sent['source_id']}]`)")
    st.subheader("LSTM (M7) and other unavailable items")
    st.dataframe(pd.DataFrame(UNAVAILABLE, columns=["item", "status", "reason"]), hide_index=True, width="stretch")


main()
