"""Research report generator (PLANNING §9.4 "Report generator"; Day 12).

- **Sources** come from the real D36 tools over the hash-verified D59 run: ``compare_strategies("universe",
  "whole")`` and ``get_regime_analysis`` over the evaluation period. Every table names its ``source_id``.
- **Tables are produced by code** (owner decision 2026-11-20): run identification, universe and start-basis counts,
  index regime sessions, and the per-run whole-period table (192 independent runs). No metric summary of any kind
  (no means, medians, extremes or counts of runs by outcome) is computed.
- **Narrative**: the LLM (``MockLLMClient`` only, D29) receives a structured JSON summary as pre-fetched tool
  messages and writes the narrative; it is labelled MOCK and never edited.
- **Checks**: the numerical and citation consistency checker runs on the narrative against the full tool results;
  template checks enforce the D23 naming rule (Schedule A is never called "historical"; a Schedule B run with
  substitutions is named "Schedule B — historical with Schedule A substitutions"), the "independent runs, not one
  portfolio" rule and the Path B status of H1–H3.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from atrp.agent.grounding import CHECKER_KIND, LIMITATIONS, ConsistencyReport, Finding, check_answer
from atrp.agent.tools import NOT_EVALUATED, ToolRegistry
from atrp.common.formatting import inr
from atrp.llm.client import LLMClient
from atrp.llm.types import Message, ToolCall

REPORT_TITLE = "ATRP research report — D59 descriptive baseline (Path B)"
NARRATIVE_PROMPT = """You write the narrative section of the ATRP research report from the structured summaries in the
tool messages. Follow the assistant grounding rules: cite every number with its [source_id]; copy numbers, do not
derive them; the 192 runs are independent single-stock runs, not one portfolio; H1, H2 and H3 were not evaluated
(time); news sentiment is not available (Path B); give no investment advice and no strategy-superiority claim; say
that the narrative is MOCK if you are a mock client."""
PER_RUN_COLUMNS = ("ticker", "strategy", "eval_start", "start_basis", "eval_end", "sessions", "sharpe", "sortino",
                   "cagr", "max_drawdown", "exposure", "win_rate", "completed_cycles", "fills", "total_cost_inr",
                   "final_equity_inr")
UNAVAILABLE = (
    ("H1 (news sentiment improves technical strategies)", NOT_EVALUATED, "Path B, owner decision 2026-11-18 (D49 E3)"),
    ("H2 (sentiment improvement depends on regime)", NOT_EVALUATED, "Path B, owner decision 2026-11-18 (D49 E3)"),
    ("H3 (LSTM superiority)", NOT_EVALUATED, "LSTM gate not passed (D51)"),
    ("News sentiment", "not available (Path B)", "no full GDELT extraction or FinBERT scoring; missing is not neutral"),
    ("Coverage threshold X", "not calculated", "Path B"),
    ("LSTM (M7)", "not implemented", "D51"),
    ("Hybrid strategy (D58)", "deferred", "until after 25 Nov 2026 (D60)"),
    ("Cost schedule B and cost scales 0x / 2x", "not run", "D59: Schedule A at 1x only"),
)
_HISTORICAL_COST = re.compile(r"historical(ly)?\s+(accurate|cost|costs|rates?|schedule)|schedule\s+b", re.I)
_PORTFOLIO = re.compile(r"\b(the|one|a|single|combined|overall)\s+portfolio\b", re.I)


class ReportError(RuntimeError):
    """The report cannot be built from trusted sources (never filled with substitutes)."""


@dataclass(frozen=True)
class Table:
    name: str
    title: str
    source_id: str | None          # None only for tables built from run provenance itself
    columns: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "title": self.title, "source_id": self.source_id, "columns": list(self.columns),
                "rows": [list(r) for r in self.rows], "note": self.note}


@dataclass(frozen=True)
class Report:
    title: str
    run_id: str
    as_of: str
    cost_label: str
    tables: tuple[Table, ...]
    summary: Mapping[str, Any]
    sources: Mapping[str, Mapping[str, Any]]
    narrative: str | None
    narrative_model: str | None
    narrative_is_mock: bool
    narrative_error: str | None
    check: ConsistencyReport | None
    template_findings: tuple[Finding, ...] = field(default_factory=tuple)

    @property
    def consistent(self) -> bool:
        return (self.check is not None and self.check.consistent
                and not any(f.severity == "fail" for f in self.template_findings))


def cost_schedule_label(identifiers: Mapping[str, Any], reference_broker: str,
                        substitutions: bool = False) -> str:
    """D23 naming rule (enforced in the template)."""
    sched, scale = identifiers.get("cost_schedule_id"), identifiers.get("cost_scale")
    if sched == "standardized":
        return f"Schedule A (standardized), reference broker {reference_broker}, scale {scale}x"
    if sched == "historical":
        name = "Schedule B — historical with Schedule A substitutions" if substitutions else "Schedule B — historical"
        return f"{name}, scale {scale}x"
    raise ReportError(f"unknown cost schedule {sched!r}")


def _call(registry: ToolRegistry, cid: str, name: str, **args) -> tuple[ToolCall, dict]:
    call = ToolCall(cid, name, args)
    result = registry.execute(call)
    if result["status"] != "ok":
        raise ReportError(f"{name}{args} returned status {result['status']!r}; the report needs trusted sources")
    return call, result


def build_tables(cmp: Mapping[str, Any], reg: Mapping[str, Any]) -> tuple[Table, ...]:
    """Code-built tables from the two tool results (no metric summaries)."""
    prov = cmp["provenance"]
    ident = prov["identifiers"]
    t_run = Table("run", "Run identification", None, ("field", "value"), (
        ("run_id", prov["run_id"]), ("data end (as of)", prov["as_of"]),
        ("cost schedule", cost_schedule_label(ident, prov["reference_broker"])),
        ("regime variant", ident["regime_variant"]), ("git commit of the run", prov["git_commit"]),
        ("result label", prov["result_label"])), "From the run manifest (hash-verified).")
    d = cmp["data"]
    rows = d["rows"]
    tickers = sorted({r["ticker"] for r in rows})
    basis: dict[str, set[str]] = {}
    for r in rows:
        basis.setdefault(str(r["start_basis"]), set()).add(r["ticker"])
    uni = d["universe"]
    t_uni = Table("universe", "Universe and evaluation starts", cmp["source_id"], ("item", "count", "detail"), (
        ("research universe", uni["research"], "D41/D42"),
        ("D41-eligible (backtested)", uni["d41_eligible"], ""),
        ("D41-ineligible (listed, never backtested)", len(uni["d41_ineligible"]), ", ".join(uni["d41_ineligible"])),
        ("independent runs (stock x strategy)", len(rows), f"{len(tickers)} stocks x {len(d['counts'])} strategies"),
        *((f"start basis: {b}", len(s), "D57") for b, s in sorted(basis.items()))),
        "Counts of rows and stocks in the cited tool output; no metric summary is computed.")
    reg_d = reg["data"]
    t_reg = Table("regimes", "Index (^NSEI) primary regime sessions", reg["source_id"],
                  ("regime", "sessions", "share of labelled sessions", "episodes", "median episode sessions"),
                  tuple((x["regime"], x["sessions"], x["share"], x["episodes"], x["median_episode_sessions"])
                        for x in reg_d["distribution"]),
                  f"{reg_d['period']}; labelled {reg_d['labelled_sessions']}, unlabelled "
                  f"{reg_d['unlabelled_sessions']} (never filled). Primary labels: trailing, unsmoothed.")
    per_run = tuple(tuple(r.get(c) for c in PER_RUN_COLUMNS) for r in sorted(rows, key=lambda r: (r["ticker"],
                                                                                                    r["strategy"])))
    t_runs = Table("per_run", "Per-run whole-period metrics (192 independent runs)", cmp["source_id"],
                   PER_RUN_COLUMNS, per_run,
                   "Each run is one stock and one strategy with its own starting capital; runs are not combined into "
                   "a portfolio. Empty cells are undefined metrics (see the *_reason columns of summary.csv).")
    return t_run, t_uni, t_reg, t_runs


def build_summary(cmp: Mapping[str, Any], reg: Mapping[str, Any], tables: Sequence[Table]) -> dict[str, Any]:
    """The structured JSON summary given to the LLM (no per-run rows)."""
    uni = next(t for t in tables if t.name == "universe")
    return {
        "compare_strategies": {"source_id": cmp["source_id"], "run_id": cmp["provenance"]["run_id"],
                               "as_of": cmp["provenance"]["as_of"], "result_label": cmp["provenance"]["result_label"],
                               "universe": cmp["data"]["universe"], "runs": len(cmp["data"]["rows"]),
                               "counts_table": [list(r) for r in uni.rows],
                               "hypotheses": cmp["data"]["hypotheses"]},
        "regime_analysis": {"source_id": reg["source_id"], "period": reg["data"]["period"],
                            "distribution": reg["data"]["distribution"],
                            "unlabelled_sessions": reg["data"]["unlabelled_sessions"]},
        "unavailable": [{"item": a, "status": b, "reason": c} for a, b, c in UNAVAILABLE],
    }


def template_checks(narrative: str) -> tuple[Finding, ...]:
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", narrative):
        if _HISTORICAL_COST.search(sent) and not re.search(r"\bnot\b|\bno\b", sent, re.I):
            out.append(Finding("d23_naming", "fail", "Schedule A results must not be described with historical-cost "
                                                     "or Schedule B wording (D23)", sent))
        if _PORTFOLIO.search(sent) and not re.search(r"\bnot\b|\bno\b", sent, re.I):
            out.append(Finding("portfolio_wording", "fail", "the 192 runs are independent, not one portfolio", sent))
    if not re.search(r"not\s+(been\s+)?evaluated", narrative, re.I):
        out.append(Finding("hypothesis_status_absent", "fail", "the narrative must state that H1–H3 were not "
                                                               "evaluated (time)"))
    return tuple(out)


def build_report(registry: ToolRegistry, client: LLMClient, *, period_start: str,
                 context_years: Sequence[int] = ()) -> Report:
    """Build the report: real tool sources -> code tables -> MOCK narrative -> checker + template checks.
    ``period_start`` (ISO date) is the configured study-period start; the period ends at the run's data end."""
    c_cmp, cmp = _call(registry, "report_cmp", "compare_strategies", symbol="universe", regime="whole")
    as_of = cmp["provenance"]["as_of"]
    c_reg, reg = _call(registry, "report_reg", "get_regime_analysis", period=f"{period_start}..{as_of}")
    tables = build_tables(cmp, reg)
    summary = build_summary(cmp, reg, tables)
    sources = {cmp["source_id"]: cmp, reg["source_id"]: reg}
    msgs = [Message.system(NARRATIVE_PROMPT),
            Message.user("Write the narrative section of the research report from the structured summaries."),
            Message.assistant(None, (c_cmp, c_reg)),     # pre-fetched by the generator (not chosen by the LLM)
            Message.tool(c_cmp.id, c_cmp.name, json.dumps({"source_id": cmp["source_id"],
                                                            "summary": summary["compare_strategies"]})),
            Message.tool(c_reg.id, c_reg.name, json.dumps({"source_id": reg["source_id"],
                                                            "summary": summary["regime_analysis"],
                                                            "unavailable": summary["unavailable"]}))]
    narrative = model = err = None
    try:
        resp = client.complete(msgs, ())
        if resp.tool_calls:
            err = "the narrative model requested tools; the report generator offers none"
        else:
            narrative, model = resp.text, resp.model
    except Exception as e:  # noqa: BLE001 - reported, never replaced by generated text
        err = f"{type(e).__name__}: {e}"
    check = tfind = None
    if narrative is not None:
        check = check_answer(narrative, sources, is_mock=client.is_mock, context_years=context_years)
        tfind = template_checks(narrative)
    cost_label = cost_schedule_label(cmp["provenance"]["identifiers"], cmp["provenance"]["reference_broker"])
    return Report(REPORT_TITLE, cmp["provenance"]["run_id"], as_of, cost_label, tables, summary, sources,
                  narrative, model, client.is_mock, err, check, tfind or ())


# ------------------------------------------------------------------------------------------------ rendering
def _fmt(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.6g}" if abs(v) < 1e6 else f"{v:.2f}"
    return str(v).replace("|", "\\|")


def _md_table(t: Table) -> str:
    head = "| " + " | ".join(t.columns) + " |\n|" + "---|" * len(t.columns) + "\n"
    return head + "\n".join("| " + " | ".join(_fmt(v) for v in r) + " |" for r in t.rows)


def render_markdown(rep: Report, *, initial_capital_inr: float, mock_label: str) -> str:
    """Markdown report: code sections, the labelled MOCK narrative, tables, limitations, checker findings."""
    out = [f"# {rep.title}", "",
           f"Run `{rep.run_id}` · data end {rep.as_of} · {rep.cost_label}.", "",
           f"**Descriptive baseline only.** {len(next(t for t in rep.tables if t.name == 'per_run').rows)} "
           f"independent single-stock runs, each starting with {inr(initial_capital_inr, 0)} of its own capital; they "
           "are not a portfolio. H1, H2 and H3 were not evaluated (time); no hypothesis test was run and no "
           "strategy is ranked or claimed superior. Nothing here is investment advice.", "",
           "## Narrative" + (" — MOCK" if rep.narrative_is_mock else ""), ""]
    if rep.narrative_is_mock:
        out += [f"> **{mock_label}**", ""]
    out += [rep.narrative if rep.narrative else f"_No narrative: {rep.narrative_error}_", ""]
    out += ["## Tables (generated by code from the cited tool outputs)", ""]
    for t in rep.tables:
        src = f" — source `[{t.source_id}]`" if t.source_id else " — source: run manifest"
        out += [f"### {t.title}{src}", "", _md_table(t), "", f"_{t.note}_" if t.note else "", ""]
    out += ["## Not available in this submission", "", "| item | status | reason |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in UNAVAILABLE] + [""]
    out += ["## Consistency check of the narrative", "", f"**{CHECKER_KIND}.** "
            + ("No failed checks." if rep.consistent else "There are failed checks — see below."), ""]
    if rep.check is not None:
        for title, items in (("Failed", rep.check.failed + tuple(f for f in rep.template_findings
                                                                 if f.severity == "fail")),
                             ("Warnings", rep.check.warnings), ("Unverifiable", rep.check.unverifiable),
                             ("Passed", rep.check.passed)):
            out += [f"**{title} ({len(items)})**", ""] + [f"- `{f.code}` — {f.message}" for f in items] + [""]
    out += ["**Limitations of the checker**", ""] + [f"- {x}" for x in LIMITATIONS] + [""]
    return "\n".join(out)


def report_to_json(rep: Report) -> dict[str, Any]:
    return {"title": rep.title, "run_id": rep.run_id, "as_of": rep.as_of, "cost_label": rep.cost_label,
            "tables": [t.as_dict() for t in rep.tables], "summary_given_to_llm": rep.summary,
            "sources": {sid: {"tool": r["tool"], "status": r["status"], "provenance": r["provenance"]}
                        for sid, r in rep.sources.items()},
            "narrative": {"text": rep.narrative, "model": rep.narrative_model, "is_mock": rep.narrative_is_mock,
                          "error": rep.narrative_error},
            "check": None if rep.check is None else {
                **rep.check.summary(), "findings": [f.__dict__ for f in rep.check.findings],
                "limitations": list(rep.check.limitations)},
            "template_findings": [f.__dict__ for f in rep.template_findings],
            "consistent": rep.consistent, "unavailable": [list(x) for x in UNAVAILABLE]}
