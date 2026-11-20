"""Research Assistant page on the real saved D59 run (hash-verified tools) with the MOCK sample scripts.

Rendered with Streamlit's AppTest; the entry point with navigation is also loaded. MOCK output; a UI/pipeline test,
not an answer-quality evaluation. Skipped without the local results.
"""
from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from atrp.agent.samples import SAMPLES
from atrp.common.config import PROJECT_ROOT

RUNS = sorted(p for p in (PROJECT_ROOT / "results").glob("baseline_*") if (p / "manifest.json").is_file())
pytestmark = pytest.mark.skipif(len(RUNS) != 1, reason="needs exactly one local D59 baseline run")
PAGE = str(PROJECT_ROOT / "app" / "pages" / "research_assistant.py")
QUESTIONS = {s: q for s, q in SAMPLES}


def _text(at):
    parts = [m.value for m in at.markdown] + [x.value for x in at.caption] + [x.value for x in at.warning] + \
        [x.value for x in at.info] + [x.value for x in at.error] + [x.value for x in at.success]
    return "\n".join(str(p) for p in parts)


@pytest.fixture(scope="module")
def answered():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    assert not at.exception
    for _, q in SAMPLES:
        at.selectbox(key="ra_sample").select(q)
        at = at.button(key="ra_ask").click().run()
        assert not at.exception
    return at


def test_entry_point_reaches_research_assistant():
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    at = at.switch_page("pages/research_assistant.py").run()
    assert not at.exception and at.title[0].value == "Research Assistant"


def test_all_samples_answered_mock_labelled_and_consistent(answered):
    hist = answered.session_state["ra_history"]
    assert [h["question"] for h in hist] == [q for _, q in SAMPLES]
    for h in hist:
        r = h["result"]
        assert r.status == "answered" and r.is_mock and r.answer.startswith("[MOCK") and r.check.consistent
    text = _text(answered)
    assert text.count(":orange-badge[MOCK]") == 5
    assert text.count("Consistency check: no failed checks") == 5
    assert "❌" not in text                                              # every citation resolves


def test_trace_and_citations_use_real_source_ids(answered):
    hist = answered.session_state["ra_history"]
    frames = [d.value for d in answered.dataframe]
    assert len(frames) == 5
    for h, df in zip(hist, frames):
        ids = [e.source_id for e in h["result"].trace]
        assert list(df["source_id"]) == ids
        for sid in ids:
            assert f"✅ `[{sid}]` — valid" in _text(answered)
    assert list(frames[0]["source_id"]) == ["bt-121c8ed22b"]


def test_sentiment_and_hypotheses_status(answered):
    hist = answered.session_state["ra_history"]
    sent = hist[3]["result"]
    assert sent.trace[0].status == "not_available" and sent.trace[0].result["data"]["sentiment"] is None
    assert "status **not_available**" in _text(answered)
    hyp = hist[4]["result"]
    assert "not evaluated (time)" in hyp.answer and "hypothesis_status_ok" in hyp.check.codes("pass")
    assert hyp.trace[0].sent_to_model == "columnar"
