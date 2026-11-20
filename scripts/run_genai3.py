"""GenAI 3 (Day 12): build the research report and run the 10-question evaluation + negative controls (MOCK).

Writes one new folder ``results/agent_eval/agent_eval_<timestamp>IST/`` (never overwrites). The report tables and
all metrics are computed by code from the saved, hash-verified D59 run; narratives and answers are scripted
``MockLLMClient`` fixtures (D29). A MOCK pipeline test, not a measure of answer quality.

Usage (PowerShell): .\\.venv\\Scripts\\python.exe -X utf8 scripts\\run_genai3.py
"""
from __future__ import annotations

import json
import sys

from atrp.agent.agent import MOCK_LABEL
from atrp.agent.tools import build_registry
from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.llm import MockLLMClient
from atrp.reporting import evaluation as ev
from atrp.reporting.evidence import git_state, new_eval_id, write_evidence
from atrp.reporting.report import build_report, render_markdown, report_to_json


def main() -> int:
    settings = load_settings()
    years = (settings.study_period.start.year,)
    registry = build_registry()
    report = build_report(registry, MockLLMClient.from_file(ev.script_path("report_narrative")),
                          period_start=settings.study_period.start.isoformat(), context_years=years)
    md = render_markdown(report, initial_capital_inr=settings.portfolio.initial_capital_inr, mock_label=MOCK_LABEL)
    records, controls, metrics = ev.run_evaluation(registry, context_years=years)
    cmp_prov = next(r["provenance"] for r in report.sources.values() if r["tool"] == "compare_strategies")
    reg_prov = next(r["provenance"] for r in report.sources.values() if r["tool"] == "get_regime_analysis")
    run_dir = PROJECT_ROOT / "results" / cmp_prov["run_id"]
    manifest = {
        "label": ev.EVAL_LABEL, "created_by": "scripts/run_genai3.py", "git": git_state(),
        "llm": {"client": "MockLLMClient", "decision": "D29 mock-only", "live_calls": 0},
        "baseline": {"run_id": cmp_prov["run_id"], "manifest": cmp_prov["manifest"],
                     "manifest_sha256": cmp_prov["manifest_sha256"], "summary_sha256": cmp_prov["file_sha256"],
                     "config_hash": cmp_prov["config_hash"],
                     "summary_sha256_now": file_sha256(run_dir / "summary.csv")},
        "regime_labels": {"dataset": reg_prov["run_id"], "file": reg_prov["file"],
                          "sha256": reg_prov["file_sha256"], "config_hash": reg_prov["config_hash"]},
        "fixtures_sha256": ev.fixture_hashes(),
        "hypotheses": cmp_prov["hypotheses"],
        "report_consistent": report.consistent,
    }
    files = {"report.md": md, "report.json": ev.dumps(report_to_json(report)),
             "evaluation.json": ev.dumps({"label": ev.EVAL_LABEL, "questions": records}),
             "evaluation.csv": ev.records_frame(records).to_csv(index=False, lineterminator="\n"),
             "negative_controls.json": ev.dumps({"label": "negative controls (deliberately wrong MOCK answers); "
                                                          "not part of the 10-question metrics",
                                                 "controls": controls}),
             "metrics.json": ev.dumps(metrics)}
    folder = write_evidence(PROJECT_ROOT / "results" / "agent_eval", new_eval_id(), files, manifest)
    print(f"evidence: {folder.relative_to(PROJECT_ROOT).as_posix()}")
    print(f"report consistent: {report.consistent}; narrative model: {report.narrative_model}")
    print(json.dumps({k: v for k, v in metrics.items() if isinstance(v, dict)}, indent=1))
    ok = report.consistent and metrics["questions_passed"]["numerator"] == len(records) \
        and metrics["negative_controls_detected"]["numerator"] == len(controls)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
