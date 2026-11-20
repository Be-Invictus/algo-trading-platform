"""GenAI 2: run the five sample questions through the mock-driven research assistant and print the transcripts.

Every answer is MOCK output (scripted fixtures replayed by MockLLMClient, D29). The tools are real (saved D59
results, hash-verified) and the consistency checker is real; this is a pipeline demonstration, not a live-provider or
answer-quality evaluation. Writes nothing.

Usage (PowerShell): .\\.venv\\Scripts\\python.exe -X utf8 scripts\\run_mock_samples.py
"""
from __future__ import annotations

import json
import sys

from atrp.agent.agent import ResearchAgent
from atrp.agent.tools import build_registry
from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.agent.samples import SAMPLES
from atrp.llm import MockLLMClient


def run(index: int, script: str, question: str, registry, years) -> bool:
    client = MockLLMClient.from_file(PROJECT_ROOT / "tests" / "fixtures" / "llm" / f"{script}.json")
    res = ResearchAgent(client, registry, context_years=years).ask(question)
    print(f"=== Q{index} [{res.label}]")
    print(f"Question: {question}")
    print(f"Status: {res.status}; model: {res.model}; tool calls executed: {res.tool_calls_executed}")
    for e in res.trace:
        print(f"  tool {e.index}: {e.tool}({json.dumps(dict(e.arguments))}) -> {e.status}; source_id {e.source_id}; "
              f"sent to model: {e.sent_to_model}; run_id {e.provenance.get('run_id') if e.provenance else None}")
    print(f"Answer: {res.answer}")
    s = res.check.summary()
    print(f"Checker ({s['kind']}): consistent={s['consistent']} passed={s['passed']} failed={s['failed']} "
          f"warnings={s['warnings']} unverifiable={s['unverifiable']}")
    for line in s["failures"] + s["warning_list"]:
        print(f"    {line}")
    print()
    return res.status == "answered" and res.check.consistent


def main() -> int:
    registry = build_registry()
    years = (load_settings().study_period.start.year,)
    ok = [run(i, s, q, registry, years) for i, (s, q) in enumerate(SAMPLES, 1)]
    print(f"{sum(ok)}/{len(ok)} sample answers consistent (MOCK pipeline check, not answer quality)")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    sys.exit(main())
