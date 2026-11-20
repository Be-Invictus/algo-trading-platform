"""GenAI 3: evaluation set definition, metric computation and the evidence folder. Offline."""
from __future__ import annotations

import json

import pytest

from atrp.reporting import evaluation as ev
from atrp.reporting.evidence import OUTPUTS, EvidenceError, list_evidence, load_evidence, new_eval_id, write_evidence


def test_ten_questions_cover_the_d7_categories():
    assert len(ev.QUESTIONS) == 10 and len({q.qid for q in ev.QUESTIONS}) == 10
    cats = {q.category for q in ev.QUESTIONS}
    assert cats == {"lookup", "comparison", "regimes", "sentiment", "h1_h2_outcomes", "out_of_scope", "missing_data"}
    by = {q.qid: q for q in ev.QUESTIONS}
    assert by["Q09"].expected == "refusal" and by["Q09"].expected_tools == ()
    assert {q.qid for q in ev.QUESTIONS if q.expected == "missing_data"} == {"Q07", "Q08", "Q10"}
    for q in ev.QUESTIONS:
        assert ev.script_path(q.script).is_file()
        assert set(q.expected_tools) <= {"get_backtest_summary", "compare_strategies", "get_regime_analysis",
                                         "get_sentiment"}


def test_fixtures_are_labelled_mock():
    for name, sha in ev.fixture_hashes().items():
        script = json.loads(ev.script_path(name).read_text(encoding="utf-8"))
        assert "MOCK" in script["label"] and len(sha) == 64
    for nc in ev.NEGATIVE_CONTROLS:
        assert "negative control" in json.loads(ev.script_path(nc.script).read_text(encoding="utf-8"))["label"]


def _rec(qid, expected="answer", ok=True, bt=True, cited=1):
    r = {"qid": qid, "expected": expected, "tool_choice_correct": ok, "checker_consistent": ok,
         "citations": ["a"] * cited, "citations_valid": ["a"] * (cited if ok else 0), "citations_ok": ok,
         "backtest_consistency": {"applicable": bt, "consistent": ok if bt else None}, "passed": ok}
    if expected == "refusal":
        r["refusal_correct"] = ok
    if expected == "missing_data":
        r["missing_data_correct"] = ok
    return r


def test_metrics_are_computed_from_records():
    recs = [_rec("Q1"), _rec("Q2", ok=False), _rec("Q3", "refusal", bt=False, cited=0),
            _rec("Q4", "missing_data", bt=False)]
    m = ev.compute_metrics(recs, [{"detected": True}, {"detected": False}])
    assert m["correct_tool_choice"] == {"numerator": 3, "denominator": 4, "rate": 0.75}
    assert m["citation_validity"] == {"numerator": 2, "denominator": 3, "rate": 2 / 3}
    assert m["consistency_with_backtest_results"] == {"numerator": 1, "denominator": 2, "rate": 0.5}
    assert m["correct_refusal"]["rate"] == 1.0 and m["missing_data_handling"]["denominator"] == 1
    assert m["negative_controls_detected"] == {"numerator": 1, "denominator": 2, "rate": 0.5}
    assert "not a measure of answer quality" in m["label"]
    assert ev.compute_metrics([], [])["questions_passed"]["rate"] is None


def _files():
    return {n: f"content of {n}\n" for n in OUTPUTS}


def test_evidence_written_once_and_verified(tmp_path):
    folder = write_evidence(tmp_path, "agent_eval_20990101T000000IST", {**_files(), "report.json": "{}",
                                                                         "evaluation.json": "{}",
                                                                         "negative_controls.json": "{}",
                                                                         "metrics.json": "{}"}, {"label": "MOCK"})
    assert sorted(p.name for p in folder.iterdir()) == sorted([*OUTPUTS, "manifest.json"])
    assert list_evidence(tmp_path) == [folder]
    ev_ = load_evidence(folder)
    assert ev_["manifest"]["eval_id"] == folder.name and ev_["metrics"] == {}
    with pytest.raises(EvidenceError, match="never overwritten"):
        write_evidence(tmp_path, folder.name, _files(), {})
    (folder / "metrics.json").write_text('{"questions_passed": 10}', encoding="utf-8")
    with pytest.raises(EvidenceError, match="does not match"):
        load_evidence(folder)


def test_evidence_requires_all_outputs(tmp_path):
    files = _files()
    files.pop("metrics.json")
    with pytest.raises(EvidenceError):
        write_evidence(tmp_path, "agent_eval_x", files, {})
    assert new_eval_id().startswith("agent_eval_") and new_eval_id().endswith("IST")
