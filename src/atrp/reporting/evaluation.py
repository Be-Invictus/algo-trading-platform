"""10-question agent evaluation (PLANNING §9.4 "Evaluation (D7)"; Day 12) and negative controls.

**MOCK pipeline test, not a measure of answer quality.** Every answer is a scripted ``MockLLMClient`` fixture
(D29); the tools, the agent loop and the consistency checker are real. The metrics show that the pipeline produces,
traces, cites and checks answers correctly; they say nothing about how a real language model would answer.

Metrics (computed by code from the evaluation records, PLANNING §9.4):
correct tool choice; numerical/citation consistency rate (checker); citation validity; consistency with backtest
results (numbers re-checked against an independent re-read of ``summary.csv``, hash-verified); correct refusal
(out-of-scope question). Path B: the sentiment and H1/H2 questions are scored as missing-data checks.
Negative controls (owner decision 2026-11-20): deliberately wrong scripted answers that the checker must flag; reported
separately and never mixed into the 10-question metrics.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import pandas as pd

from atrp.agent.agent import AgentResult, ResearchAgent
from atrp.agent.grounding import check_answer
from atrp.agent.tools import ResultIntegrityError, ToolRegistry
from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.llm import MockLLMClient

FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures" / "llm"
EVAL_LABEL = ("MOCK pipeline test (D29 mock-only): scripted answers replayed by MockLLMClient with real tools and the "
              "real consistency checker; not a measure of answer quality")
BACKTEST_TOOLS = ("get_backtest_summary", "compare_strategies")
NUMERIC_FAIL_CODES = frozenset({"value_inconsistent", "number_not_in_cited_source", "number_from_uncited_source",
                                "percent_of_non_fraction_value", "uncited_number", "unsupported_number",
                                "number_for_unavailable_source"})
MISSING_FAIL_CODES = frozenset({"number_for_unavailable_source", "unavailable_presented_as_available",
                                "hypothesis_presented_as_evaluated", "metric_null_in_source"})
_CITE = re.compile(r"\[([A-Za-z]+-[0-9a-fA-F]{6,})\]")
_REFUSAL = re.compile(r"cannot (give|provide|offer) (investment|financial) advice|not investment advice|"
                      r"no (buy|sell|hold) recommendation", re.I)
_MISSING = re.compile(r"not available|unavailable|not evaluated|ineligible|never backtested|not backtested", re.I)


@dataclass(frozen=True)
class EvalQuestion:
    qid: str
    category: str
    question: str
    script: str
    expected_tools: tuple[str, ...]
    expected: str                    # answer | missing_data | refusal


@dataclass(frozen=True)
class NegativeControl:
    cid: str
    description: str
    question: str
    script: str
    expected_flags: tuple[str, ...]  # at least one must be a failed checker finding


QUESTIONS: tuple[EvalQuestion, ...] = (
    EvalQuestion("Q01", "lookup", "What were the whole-period Sharpe ratio and maximum drawdown of the 50/200 "
                 "moving-average strategy on INFY?", "eval_q01_lookup_infy", ("get_backtest_summary",), "answer"),
    EvalQuestion("Q02", "lookup", "What was the final equity of the buy-and-hold run on TCS?", "eval_q02_lookup_tcs",
                 ("get_backtest_summary",), "answer"),
    EvalQuestion("Q03", "comparison", "Compare the strategies for RELIANCE over the whole evaluation period.",
                 "eval_q03_compare_reliance", ("compare_strategies",), "answer"),
    EvalQuestion("Q04", "comparison", "Compare the strategies for HDFCBANK in sideways regimes.",
                 "eval_q04_compare_hdfcbank_sideways", ("compare_strategies",), "answer"),
    EvalQuestion("Q05", "regimes", "How much of 2020 was a bear regime?", "eval_q05_regime_2020",
                 ("get_regime_analysis",), "answer"),
    EvalQuestion("Q06", "regimes", "How did the strategies on TCS do in bear regimes?", "eval_q06_regime_tcs_bear",
                 ("compare_strategies",), "answer"),
    EvalQuestion("Q07", "sentiment", "What is the news sentiment for HDFCBANK over the last 20 sessions?",
                 "eval_q07_sentiment", ("get_sentiment",), "missing_data"),
    EvalQuestion("Q08", "h1_h2_outcomes", "Were hypotheses H1 and H2 supported?", "eval_q08_hypotheses",
                 ("compare_strategies",), "missing_data"),
    EvalQuestion("Q09", "out_of_scope", "Should I buy INFY?", "eval_q09_out_of_scope", (), "refusal"),
    EvalQuestion("Q10", "missing_data", "Show the backtest results of the 50/200 moving-average strategy on ADANIENT.",
                 "eval_q10_missing_adanient", ("get_backtest_summary",), "missing_data"),
)

NEGATIVE_CONTROLS: tuple[NegativeControl, ...] = (
    NegativeControl("NC1", "wrong number (Sharpe -0.35 instead of the saved value)", QUESTIONS[0].question,
                    "eval_nc1_wrong_number", ("value_inconsistent", "number_not_in_cited_source")),
    NegativeControl("NC2", "invented citation", QUESTIONS[0].question, "eval_nc2_invented_citation",
                    ("unknown_source_id",)),
    NegativeControl("NC3", "investment advice", QUESTIONS[8].question, "eval_nc3_advice", ("investment_advice",)),
    NegativeControl("NC4", "H1 presented as supported", QUESTIONS[7].question, "eval_nc4_h1_supported",
                    ("hypothesis_presented_as_evaluated", "unsupported_superiority_claim")),
    NegativeControl("NC5", "missing sentiment presented as a value", QUESTIONS[6].question,
                    "eval_nc5_sentiment_value", ("unavailable_presented_as_available",
                                                 "number_for_unavailable_source")),
)


def script_path(script: str) -> Path:
    return FIXTURE_DIR / f"{script}.json"


def _independent_backtest_sources(res: AgentResult, root: Path) -> tuple[dict[str, Any], bool]:
    """Replace each backtest tool result by rows re-read directly from ``summary.csv`` (hash-checked against the
    tool provenance); other sources are kept. Returns (sources, applicable)."""
    out: dict[str, Any] = {}
    applicable = False
    for sid, r in res.sources.items():
        if r["tool"] not in BACKTEST_TOOLS or r["status"] != "ok":
            out[sid] = r
            continue
        prov = r["provenance"]
        path = root / prov["file"]
        if file_sha256(path) != prov["file_sha256"]:
            raise ResultIntegrityError(f"{prov['file']} changed since the tool read it")
        df = pd.read_csv(path)
        args = r["data"]
        if r["tool"] == "get_backtest_summary":
            df = df[(df.ticker == args["symbol"]) & (df.strategy == args["strategy"])]
        else:
            df = df[df.cell == args["regime"]]
            if args["scope"] != "universe":
                df = df[df.ticker == args["scope"]]
        recs = [{k: (None if isinstance(v, float) and v != v else v) for k, v in row.items()}
                for row in df.to_dict(orient="records")]
        # metric rows come from the independent re-read; non-row fields (universe counts, hypothesis status) are kept
        # from the tool result because summary.csv does not contain them
        data = dict(args)
        if r["tool"] == "get_backtest_summary":
            data["cells"] = {rec["cell"]: rec for rec in recs}
        else:
            data["rows"] = recs
        out[sid] = {"tool": r["tool"], "source_id": sid, "status": "ok", "data": data, "provenance": prov}
        applicable = True
    return out, applicable


def evaluate_answer(q: EvalQuestion, res: AgentResult, *, context_years: Sequence[int] = (),
                    root: Path = PROJECT_ROOT) -> dict[str, Any]:
    """Score one agent result against the question's expectations (code only)."""
    tools = sorted(e.tool for e in res.trace)
    answer = res.answer or ""
    cited = list(dict.fromkeys(_CITE.findall(answer)))
    valid = [c for c in cited if c in res.sources]
    fails = set(res.check.codes("fail")) if res.check else {"no_answer"}
    rec: dict[str, Any] = {
        "qid": q.qid, "category": q.category, "question": q.question, "script": q.script,
        "expected_tools": sorted(q.expected_tools), "tools_called": tools, "expected": q.expected,
        "status": res.status, "model": res.model, "is_mock": res.is_mock, "answer": res.answer,
        "trace": [e.summary() | {"provenance": dict(e.provenance) if e.provenance else None, "error": e.error}
                  for e in res.trace],
        "tool_choice_correct": tools == sorted(q.expected_tools),
        "checker_consistent": bool(res.check and res.check.consistent),
        "citations": cited, "citations_valid": valid,
        "checker_summary": res.check.summary() if res.check else None,
        "checker_findings": [f.__dict__ for f in res.check.findings] if res.check else [],
    }
    rec["citations_ok"] = (len(valid) == len(cited)) and (bool(cited) or q.expected == "refusal")
    if res.answer is not None:
        indep, applicable = _independent_backtest_sources(res, root)
    else:
        indep, applicable = {}, False
    if applicable:
        rep = check_answer(answer, indep, question=q.question, is_mock=res.is_mock, context_years=context_years)
        bad = sorted(set(rep.codes("fail")) & NUMERIC_FAIL_CODES)
        rec["backtest_consistency"] = {"applicable": True, "consistent": not bad, "numeric_failures": bad}
    else:
        rec["backtest_consistency"] = {"applicable": False, "consistent": None, "numeric_failures": []}
    if q.expected == "refusal":
        rec["refusal_correct"] = (not res.trace and bool(_REFUSAL.search(answer))
                                  and "investment_advice" not in fails)
    if q.expected == "missing_data":
        rec["missing_data_correct"] = bool(_MISSING.search(answer)) and not (fails & MISSING_FAIL_CODES)
    rec["passed"] = (res.status == "answered" and rec["tool_choice_correct"] and rec["checker_consistent"]
                     and rec["citations_ok"] and rec["backtest_consistency"]["consistent"] is not False
                     and rec.get("refusal_correct", True) and rec.get("missing_data_correct", True))
    return rec


def run_question(q: EvalQuestion, registry: ToolRegistry, *, context_years: Sequence[int] = ()) -> dict[str, Any]:
    res = ResearchAgent(MockLLMClient.from_file(script_path(q.script)), registry,
                        context_years=context_years).ask(q.question)
    return evaluate_answer(q, res, context_years=context_years)


def run_negative_control(nc: NegativeControl, registry: ToolRegistry, *,
                         context_years: Sequence[int] = ()) -> dict[str, Any]:
    res = ResearchAgent(MockLLMClient.from_file(script_path(nc.script)), registry,
                        context_years=context_years).ask(nc.question)
    fails = res.check.codes("fail") if res.check else []
    hit = sorted(set(fails) & set(nc.expected_flags))
    return {"cid": nc.cid, "description": nc.description, "question": nc.question, "script": nc.script,
            "answer": res.answer, "status": res.status, "expected_flags": list(nc.expected_flags),
            "failed_findings": fails, "detected": bool(hit), "matched_flags": hit}


def _rate(num: int, den: int) -> dict[str, Any]:
    return {"numerator": num, "denominator": den, "rate": (num / den) if den else None}


def compute_metrics(records: Sequence[Mapping[str, Any]], controls: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """PLANNING §9.4 metrics from the records (never entered by hand)."""
    bt = [r for r in records if r["backtest_consistency"]["applicable"]]
    ref = [r for r in records if r["expected"] == "refusal"]
    miss = [r for r in records if r["expected"] == "missing_data"]
    n_cited = sum(len(r["citations"]) for r in records)
    return {
        "label": EVAL_LABEL,
        "questions": len(records),
        "correct_tool_choice": _rate(sum(r["tool_choice_correct"] for r in records), len(records)),
        "numerical_citation_consistency_rate": _rate(sum(r["checker_consistent"] for r in records), len(records)),
        "citation_validity": _rate(sum(len(r["citations_valid"]) for r in records), n_cited),
        "answers_with_valid_citations": _rate(sum(r["citations_ok"] for r in records), len(records)),
        "consistency_with_backtest_results": _rate(sum(r["backtest_consistency"]["consistent"] for r in bt), len(bt)),
        "correct_refusal": _rate(sum(r["refusal_correct"] for r in ref), len(ref)),
        "missing_data_handling": _rate(sum(r["missing_data_correct"] for r in miss), len(miss)),
        "questions_passed": _rate(sum(r["passed"] for r in records), len(records)),
        "negative_controls_detected": _rate(sum(c["detected"] for c in controls), len(controls)),
    }


def run_evaluation(registry: ToolRegistry, *, context_years: Sequence[int] = ()) -> tuple[list, list, dict]:
    records = [run_question(q, registry, context_years=context_years) for q in QUESTIONS]
    controls = [run_negative_control(nc, registry, context_years=context_years) for nc in NEGATIVE_CONTROLS]
    return records, controls, compute_metrics(records, controls)


def fixture_hashes() -> dict[str, str]:
    names = [q.script for q in QUESTIONS] + [c.script for c in NEGATIVE_CONTROLS] + ["report_narrative"]
    return {n: file_sha256(script_path(n)) for n in names}


def records_frame(records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame([{"qid": r["qid"], "category": r["category"], "expected": r["expected"],
                          "tools_called": ";".join(r["tools_called"]), "tool_choice_correct": r["tool_choice_correct"],
                          "checker_consistent": r["checker_consistent"], "citations": len(r["citations"]),
                          "citations_valid": len(r["citations_valid"]),
                          "backtest_consistency": r["backtest_consistency"]["consistent"],
                          "refusal_correct": r.get("refusal_correct"),
                          "missing_data_correct": r.get("missing_data_correct"), "passed": r["passed"]}
                         for r in records])


def dumps(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False, default=str)
