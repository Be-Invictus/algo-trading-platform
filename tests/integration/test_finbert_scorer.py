"""FinBERT scorer acceptance (M1g/S1): stable on 3 fixed sentences. Uses the locally cached model only (no network);
skipped if the model is not in the Hugging Face cache."""
from __future__ import annotations

import numpy as np
import pytest

SENTENCES = [   # the Phase 0 Stage B sentences
    "Reliance Industries reports record quarterly profit, beating analyst estimates.",
    "Shares of the bank fell sharply after it disclosed a rise in bad loans.",
    "The company will hold its annual general meeting on Thursday.",
]


@pytest.fixture(scope="module")
def scorer():
    try:
        from atrp.sentiment.finbert import FinBertScorer
        return FinBertScorer()
    except OSError as exc:      # not cached locally
        pytest.skip(f"FinBERT not in the local cache: {exc}")


def test_three_fixed_sentences_stable_and_labelled(scorer):
    a = scorer.score(SENTENCES)
    b = scorer.score(SENTENCES)
    assert list(a["label"]) == ["positive", "negative", "neutral"]      # same labels as the Stage B smoke test
    cols = ["p_positive", "p_negative", "p_neutral"]
    assert np.array_equal(a[cols].to_numpy(), b[cols].to_numpy())       # identical on re-run
    assert np.allclose(a[cols].sum(axis=1), 1.0, atol=1e-6)
    # Stage B recorded values (2026-11-10): positive 0.9438 / negative 0.9720 / neutral 0.9215
    assert a.loc[0, "p_positive"] == pytest.approx(0.9438, abs=5e-4)
    assert a.loc[1, "p_negative"] == pytest.approx(0.9720, abs=5e-4)
    assert a.loc[2, "p_neutral"] == pytest.approx(0.9215, abs=5e-4)


def test_batch_and_single_agree(scorer):
    batch = scorer.score(SENTENCES)
    single = [scorer.score([s]).iloc[0] for s in SENTENCES]
    for i, row in enumerate(single):
        for c in ("p_positive", "p_negative", "p_neutral"):
            assert row[c] == pytest.approx(batch.loc[i, c], abs=1e-5)


def test_empty_text_is_rejected_not_scored_neutral(scorer):
    with pytest.raises(ValueError):
        scorer.score(["fine headline", "  "])
    with pytest.raises(ValueError):
        scorer.score([None])
