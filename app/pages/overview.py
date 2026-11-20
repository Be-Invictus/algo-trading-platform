"""Overview page (M9, D37; Day 13): study status from the saved D59 run and the M5 screener table (saved run).

Reads saved, hash-verified results only. Every number shown is a saved value or a count of saved rows.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from atrp.common.config import load_settings
from atrp.dashboard.data import SCREENER_COLUMNS, DashboardDataError, baseline_run, inr, latest_screener
from atrp.reporting.report import UNAVAILABLE, cost_schedule_label


def main() -> None:
    st.title("Overview")
    st.caption("Research and education only — cached historical data, not live; nothing here is investment advice.")
    try:
        run = baseline_run()
    except Exception as e:  # noqa: BLE001 - shown, never replaced
        st.error(f"The saved D59 baseline could not be loaded: {type(e).__name__}: {e}")
        return
    m = run.manifest
    whole = run.summary[run.summary["cell"] == "whole"]
    starts = run.starts
    inel = starts[~starts["d41_eligible"].astype(bool)]
    capital = load_settings().portfolio.initial_capital_inr
    st.subheader("Study status")
    st.markdown(
        f"- **Baseline run:** `{run.run_id}` (D59, descriptive only) · data end {run.as_of}\n"
        f"- **Runs:** {len(whole)} independent single-stock runs ({whole['ticker'].nunique()} stocks × "
        f"{whole['strategy'].nunique()} strategies), each starting with {inr(capital, 0)} of its own capital — not a "
        "portfolio\n"
        f"- **Universe:** {len(starts)} research stocks, {whole['ticker'].nunique()} D41-eligible; ineligible: "
        + ", ".join(f"{r.ticker} ({r.d41_reason})" for r in inel.itertuples()) + "\n"
        f"- **Costs:** {cost_schedule_label(m['identifiers'], m['reference_broker'])}\n"
        f"- **Regimes:** {m['identifiers']['regime_variant']} labels (trailing, unsmoothed)")
    st.dataframe(pd.DataFrame(UNAVAILABLE, columns=["item", "status", "reason"]), hide_index=True, width="stretch")

    st.subheader("M5 screener (saved run)")
    try:
        scr = latest_screener(run)
    except DashboardDataError as e:
        st.error(f"The saved screener run cannot be shown: {e}")
        return
    man = scr.manifest
    st.warning(f"{man['label']}. {man['freshness_note']}")
    st.caption(f"Run `{scr.dataset_id}` · rule `{man['config']['screener']['rule']}` (frozen "
               f"`config/strategies.yaml`) · ranked {man['counts']['ranked']}, unranked {man['counts']['unranked']} · "
               f"manifest `{scr.manifest_path}`")
    for note in scr.notes:
        st.info(note)
    cols = [c for c in SCREENER_COLUMNS if c in scr.table.columns]
    st.dataframe(scr.table[cols], hide_index=True, width="stretch")
    st.caption("Ranks come from the saved screener output as computed; D41-ineligible stocks keep their rank and are "
               "marked (excluded from backtests and inference).")


main()
