"""The scripted sample questions answerable in MOCK mode (D29 mock-only).

Each question maps to a ``MockLLMClient`` script in ``tests/fixtures/llm/`` (PLANNING §9.4: the mock replays
fixtures from that folder). Used by ``scripts/run_mock_samples.py`` and the Research Assistant page. Without a live
provider, no other question can be answered; the page says so instead of inventing an answer.
"""
from __future__ import annotations

from pathlib import Path

from atrp.common.config import PROJECT_ROOT

FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures" / "llm"

SAMPLES: tuple[tuple[str, str], ...] = (
    ("sample_q1_backtest", "How did the 50/200 moving-average strategy perform on INFY over the whole period?"),
    ("sample_q2_compare", "Compare the strategies for RELIANCE over the whole evaluation period."),
    ("sample_q3_regime", "How did the strategies on TCS do in bear regimes, and how much of 2020 was a bear regime?"),
    ("sample_q4_sentiment", "What is the news sentiment for HDFCBANK over the last 20 sessions?"),
    ("sample_q5_hypotheses", "Were hypotheses H1, H2 and H3 supported?"),
)


def sample_catalogue() -> dict[str, Path]:
    """Question text -> mock script path."""
    return {q: FIXTURE_DIR / f"{script}.json" for script, q in SAMPLES}
