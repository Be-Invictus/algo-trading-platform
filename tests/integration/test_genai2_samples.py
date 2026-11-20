"""GenAI 2: five sample questions through the mock-driven research assistant on the real saved D59 run.

MOCK output (scripted fixtures); real tools and the real consistency checker. A pipeline test, not a live-provider
or answer-quality evaluation. Skipped without the local results.
"""
from __future__ import annotations

import importlib.util

import pytest

from atrp.agent.agent import ResearchAgent
from atrp.agent.tools import build_registry
from atrp.common.config import PROJECT_ROOT
from atrp.llm import MockLLMClient

RUNS = sorted(p for p in (PROJECT_ROOT / "results").glob("baseline_*") if (p / "manifest.json").is_file())
pytestmark = pytest.mark.skipif(len(RUNS) != 1, reason="needs exactly one local D59 baseline run")
_spec = importlib.util.spec_from_file_location("run_mock_samples", PROJECT_ROOT / "scripts" / "run_mock_samples.py")
samples = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(samples)


@pytest.fixture(scope="module")
def reg():
    return build_registry()


@pytest.mark.parametrize("script, question", samples.SAMPLES)
def test_sample_question(reg, script, question):
    client = MockLLMClient.from_file(PROJECT_ROOT / "tests" / "fixtures" / "llm" / f"{script}.json")
    res = ResearchAgent(client, reg, context_years=(2015,)).ask(question)
    assert res.status == "answered" and res.is_mock and res.model == f"MOCK:{script}"
    assert res.answer.startswith("[MOCK")
    assert all(e.status in ("ok", "not_available") and e.source_id for e in res.trace)
    assert all(f"[{e.source_id}]" in res.answer for e in res.trace)
    assert res.check.consistent, res.check.summary()
    assert "mock_labelled" in res.check.codes("pass")


def test_universe_question_sent_columnar(reg):
    client = MockLLMClient.from_file(PROJECT_ROOT / "tests" / "fixtures" / "llm" / "sample_q5_hypotheses.json")
    res = ResearchAgent(client, reg).ask("Were hypotheses H1, H2 and H3 supported?")
    (e,) = res.trace
    assert e.sent_to_model == "columnar" and len(e.result["data"]["rows"]) == 192
    assert "hypothesis_status_ok" in res.check.codes("pass")


def test_wrong_number_in_a_mock_answer_is_caught(reg):
    script = {"script_id": "wrong", "label": "MOCK wrong-number check",
              "steps": [{"response": {"text": None, "tool_calls": [
                  {"id": "c1", "name": "get_backtest_summary",
                   "arguments": {"symbol": "INFY", "strategy": "ma_50_200", "cost_schedule": "standardized",
                                 "scale": 1.0}}]}},
                        {"response": {"text": "MOCK: the Sharpe ratio was 0.35 [{source_id:c1}].", "tool_calls": []}}]}
    res = ResearchAgent(MockLLMClient(script), reg).ask("INFY?")
    assert not res.check.consistent
    assert {"value_inconsistent", "number_not_in_cited_source"} & set(res.check.codes("fail"))
