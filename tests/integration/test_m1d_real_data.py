"""M1d integration test on the real local cache (skipped when data/ is absent, e.g. a fresh clone)."""
from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.cache import read_download
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.corporate_actions import reconstruct_unadjusted, split_events, validate_split_events

S = load_settings()
pytestmark = pytest.mark.skipif(not S.paths.metadata_db.is_file(), reason="local data/atrp.sqlite not present")


@pytest.fixture(scope="module")
def frames():
    conn = db.connect(S.paths.metadata_db)
    try:
        rows = conn.execute(
            "SELECT v.*, i.yahoo_ticker FROM v_current_download v JOIN instrument i USING (instrument_id)"
            " WHERE i.instrument_id IN (SELECT instrument_id FROM snapshot_member WHERE snapshot_id = 1)"
            " OR i.yahoo_ticker = '^NSEI'").fetchall()
        return {r["yahoo_ticker"]: read_download(r, PROJECT_ROOT) for r in rows}
    finally:
        conn.close()


def test_all_51_reconstruct_with_invariants(frames):
    assert len(frames) == 51
    total = 0
    for t, df in frames.items():
        before = df.copy(deep=True)
        ev = split_events(df)
        total += len(ev)
        out = reconstruct_unadjusted(df, ev)
        f = out["factor_F"].to_numpy()
        assert (f >= 1).all() and f[-1] == 1.0, t
        assert (np.diff(f) <= 0).all(), t                       # F never increases over time
        changes = {out.index[i] for i in np.nonzero(np.diff(f))[0] + 1}
        assert changes == {e.ex_date for e in ev if e.ex_date != out.index[0]}, t
        m = out["split_adj_close"].notna()
        np.testing.assert_array_equal(out.loc[m, "unadj_close"], out.loc[m, "split_adj_close"] * out.loc[m, "factor_F"])
        assert out["unadj_close"].isna().sum() == df["close"].isna().sum(), t   # NaN never filled
        assert df.equals(before), t                                              # source frame untouched
    assert total == 43


def test_all_ex_dates_are_d35_sessions_and_pass_checks(frames):
    end = date(2026, 11, 9)
    base, _ = xbom_sessions(S.study_period.warmup_start, end)
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=S.study_period.warmup_start, end=end)
    sessions = set(cal.sessions(S.study_period.warmup_start, end))
    for t, df in frames.items():
        for v in validate_split_events(df, split_events(df), sessions=sessions):
            assert v["issues"] == [], (t, v)
