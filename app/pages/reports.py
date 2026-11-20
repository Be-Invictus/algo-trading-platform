"""Reports page (M9; PLANNING §9.4, D37; Day 12): the saved GenAI 3 research report and 10-question evaluation.

Reads saved evidence only (``results/agent_eval/<eval_id>/``) after verifying every file hash against its manifest
(architectural rule 6: the dashboard never re-runs experiments). Generate new evidence with
``scripts/run_genai3.py``. Narrative and answers are MOCK (D29); tables and metrics are computed by code.
Session-state key ``rp_root`` (evidence root) may be pre-set by tests.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from atrp.agent.grounding import CHECKER_KIND
from atrp.common.config import PROJECT_ROOT
from atrp.reporting.evidence import EvidenceError, list_evidence, load_evidence

CHECKER_NOTE = ("The checker is a numerical and citation consistency checker, not a hallucination detector. "
                "A passing check means numbers, dates and citations agree with the cited tool outputs — not that the "
                "text is correct or complete.")
MOCK_NOTE = ("**MOCK (D29):** the report narrative and the evaluation answers are scripted fixtures replayed by "
             "`MockLLMClient` — no live language model, no API key, no network call. Tables and metrics are computed "
             "by code from the saved, hash-verified D59 baseline. The evaluation is a **pipeline test, not a measure "
             "of answer quality**.")
METRIC_NAMES = (("correct_tool_choice", "Correct tool choice"),
                ("numerical_citation_consistency_rate", "Numerical/citation consistency"),
                ("citation_validity", "Citation validity (cited IDs found in the trace)"),
                ("answers_with_valid_citations", "Answers whose citations are all valid"),
                ("consistency_with_backtest_results", "Consistency with backtest results (independent re-read)"),
                ("correct_refusal", "Correct refusal (out-of-scope)"),
                ("missing_data_handling", "Missing-data handling (Path B)"),
                ("questions_passed", "Questions passing every check"))


def _metric_rows(metrics) -> pd.DataFrame:
    return pd.DataFrame([{"metric": label, "numerator": metrics[k]["numerator"],
                          "denominator": metrics[k]["denominator"],
                          "rate": "n/a" if metrics[k]["rate"] is None else f"{metrics[k]['rate']:.0%}"}
                         for k, label in METRIC_NAMES])


def _render(ev) -> None:
    man, rep = ev["manifest"], ev["report"]
    st.caption(f"Evidence `{man['eval_id']}` · baseline `{man['baseline']['run_id']}` · git "
               f"`{(man['git'].get('commit') or 'unknown')[:7]}`"
               + (" (uncommitted changes when generated)" if man["git"].get("dirty_worktree") else ""))
    tab_rep, tab_eval, tab_nc, tab_prov = st.tabs(["Research report", "10-question evaluation", "Negative controls",
                                                   "Provenance"])
    with tab_rep:
        (st.success if rep["consistent"] else st.error)(
            ("Narrative: no failed checks" if rep["consistent"] else "Narrative: failed checks present")
            + f" — {CHECKER_KIND}")
        st.caption(CHECKER_NOTE)
        st.markdown(ev["report_md"])
    with tab_eval:
        m = ev["metrics"]
        st.warning(m["label"])
        st.dataframe(_metric_rows(m), hide_index=True, width="stretch")
        st.dataframe(pd.DataFrame([{"qid": r["qid"], "category": r["category"], "expected": r["expected"],
                                    "tools called": ", ".join(r["tools_called"]) or "—",
                                    "passed": r["passed"]} for r in ev["evaluation"]["questions"]]),
                     hide_index=True, width="stretch")
        for r in ev["evaluation"]["questions"]:
            with st.expander(f"{r['qid']} ({r['category']}): {r['question']} — "
                             f"{'passed' if r['passed'] else 'FAILED'}"):
                st.markdown(f":orange-badge[MOCK] model `{r['model']}`")
                st.markdown(r["answer"] or "_no answer_")
                st.json({"trace": r["trace"], "checker": r["checker_summary"],
                         "backtest_consistency": r["backtest_consistency"]}, expanded=False)
    with tab_nc:
        st.info("Deliberately wrong MOCK answers that the checker must flag. Reported separately; not part of the "
                "10-question metrics.")
        st.dataframe(pd.DataFrame([{"control": c["cid"], "error injected": c["description"],
                                    "detected": c["detected"], "flags": ", ".join(c["matched_flags"])}
                                   for c in ev["negative_controls"]["controls"]]), hide_index=True, width="stretch")
    with tab_prov:
        st.json(man, expanded=False)


def main() -> None:
    st.title("Reports")
    st.warning(MOCK_NOTE)
    st.caption(CHECKER_NOTE)
    root = Path(st.session_state.get("rp_root", PROJECT_ROOT / "results" / "agent_eval"))
    folders = list_evidence(root) if root.is_dir() else []
    if not folders:
        st.info("No saved report yet. Generate one with `.\\.venv\\Scripts\\python.exe -X utf8 "
                "scripts\\run_genai3.py` (the dashboard does not run it).")
        return
    name = st.selectbox("Saved report and evaluation", [f.name for f in folders], key="rp_folder")
    try:
        ev = load_evidence(root / name)
    except (EvidenceError, OSError, ValueError, KeyError) as e:
        st.error(f"This evidence folder cannot be shown: {e}")
        return
    _render(ev)


main()
