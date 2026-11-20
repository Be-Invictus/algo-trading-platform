"""ATRP dashboard entry point (M9; PLANNING §2 `app/`, D37).

Run (PowerShell): .\\.venv\\Scripts\\python.exe -m streamlit run app\\streamlit_app.py

Built so far: Research Assistant (Day 11) and Reports (Day 12). The other D37 pages (Overview, Stock & Backtest,
Strategy & Regime Comparison) are not built yet and are not shown as placeholders.
"""
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="ATRP research dashboard", layout="wide")

PAGES = Path(__file__).parent / "pages"
nav = st.navigation([st.Page(PAGES / "research_assistant.py", title="Research Assistant", default=True),
                     st.Page(PAGES / "reports.py", title="Reports")])
st.sidebar.caption("Other dashboard pages (Overview, Stock & Backtest, Comparison) are not built yet.")
nav.run()
