"""ATRP dashboard entry point (M9; PLANNING §2 `app/`, D37 five core pages).

Run (PowerShell): .\\.venv\\Scripts\\python.exe -m streamlit run app\\streamlit_app.py

Pages: Overview (incl. M5 screener table), Stock & Backtest, Strategy & Regime Comparison (incl. sentiment, H1–H3 and
LSTM status), Research Assistant, Reports. The sidebar carries the read-only LLM mode indicator: D29 makes
MockLLMClient the only provider, so there is no live mode to switch to (owner decision 2026-11-20).
"""
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="ATRP research dashboard", layout="wide")

PAGES = Path(__file__).parent / "pages"
MODE_TEXT = ("**LLM mode: MOCK (D29)** — scripted `MockLLMClient`; no live provider, API key or network call is "
             "configured, so there is no live mode to switch to.")
nav = st.navigation([
    st.Page(PAGES / "overview.py", title="Overview", default=True),
    st.Page(PAGES / "stock_backtest.py", title="Stock & Backtest"),
    st.Page(PAGES / "comparison.py", title="Strategy & Regime Comparison"),
    st.Page(PAGES / "research_assistant.py", title="Research Assistant"),
    st.Page(PAGES / "reports.py", title="Reports"),
])
st.sidebar.markdown(MODE_TEXT)
st.sidebar.caption("Research and education only. Saved, hash-verified results; nothing is re-run by the dashboard.")
nav.run()
