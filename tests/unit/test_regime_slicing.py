"""M4 T2 regime-slicing tests (synthetic; label artifacts are written only to pytest's tmp_path)."""
from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from atrp.analytics import metrics as m
from atrp.analytics import regime_slicing as rs
from atrp.analytics.regimes import load_regimes_config
from atrp.backtest.engine import CorporateActions
from atrp.common.config import file_sha256

from test_engine import S, _engine, _pos, _prices

P = 252


def _labels(values, start=None, dates=None):
    dates = dates if dates is not None else S[:len(values)]
    ser = pd.Series(values, index=pd.Index(dates, dtype=object), dtype=object)
    return rs.RegimeLabels(ser, "primary", start or dates[0], "m.json", "x", "l.parquet", "y", "z")


def _frame(dates, values):
    return pd.DataFrame({"session_date": pd.to_datetime([d.isoformat() for d in dates]), "regime": values})


# ---------------------------------------------------------------- label frame parsing (fail closed)

def test_parse_label_frame_converts_dates_and_nan_to_none():
    ser = rs.parse_label_frame(_frame(S[:3], ["bull", np.nan, "bear"]))
    assert list(ser.index) == S[:3] and all(type(d) is date for d in ser.index)
    assert ser.tolist() == ["bull", None, "bear"]


@pytest.mark.parametrize("dates, values, match", [
    ([S[0], S[0]], ["bull", "bear"], "duplicate"),
    ([S[1], S[0]], ["bull", "bear"], "not sorted"),
    ([S[0], S[1]], ["bull", 1], "unexpected label value"),
    ([S[0], S[1]], ["bull", "crash"], "unknown regime"),
])
def test_parse_label_frame_rejects_bad_frames(dates, values, match):
    with pytest.raises(rs.RegimeSliceError, match=match):
        rs.parse_label_frame(_frame(dates, values))


def test_parse_label_frame_rejects_unexpected_date_types():
    with pytest.raises(rs.RegimeSliceError, match="datetime64"):
        rs.parse_label_frame(pd.DataFrame({"session_date": [d.isoformat() for d in S[:2]], "regime": ["bull"] * 2}))
    tz = _frame(S[:2], ["bull"] * 2)
    tz["session_date"] = tz["session_date"].dt.tz_localize("Asia/Kolkata")
    with pytest.raises(rs.RegimeSliceError, match="tz-naive"):
        rs.parse_label_frame(tz)
    tm = pd.DataFrame({"session_date": pd.to_datetime([datetime(2024, 1, 1, 9, 15)]), "regime": ["bull"]})
    with pytest.raises(rs.RegimeSliceError, match="time component"):
        rs.parse_label_frame(tm)


# ---------------------------------------------------------------- artifact loading and hash checks

def _artifact(tmp_path, cfg, *, variant="primary", cfg_sha=None, tamper=False):
    lp = tmp_path / "labels.parquet"
    _frame(S[:4], ["bull", "bull", None, "sideways"]).to_parquet(lp)
    man = {"config": {"sha256": cfg_sha or cfg.sha256, "rule": {"name": variant},
                      "label_start": cfg.label_start.isoformat()},
           "outputs": [{"path": "labels.parquet", "sha256": file_sha256(lp)}]}
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps(man), encoding="utf-8")
    if tamper:
        _frame(S[:4], ["bear", "bull", None, "sideways"]).to_parquet(lp)
    return mp


def test_load_labels_verifies_hashes_and_variant(tmp_path):
    cfg = load_regimes_config()
    lab = rs.load_labels(_artifact(tmp_path, cfg), cfg, root=tmp_path)
    assert lab.labels.tolist() == ["bull", "bull", None, "sideways"] and lab.config_sha256 == cfg.sha256
    with pytest.raises(rs.RegimeSliceError, match="pinned"):
        rs.load_labels(tmp_path / "manifest.json", cfg, root=tmp_path, expected_labels_sha256="0" * 64)


@pytest.mark.parametrize("kw, match", [({"cfg_sha": "0" * 64}, "config SHA-256"),
                                       ({"variant": "smoothed_retro"}, "variant"),
                                       ({"tamper": True}, "label file SHA-256")])
def test_load_labels_rejects_mismatches(tmp_path, kw, match):
    cfg = load_regimes_config()
    with pytest.raises(rs.RegimeSliceError, match=match):
        rs.load_labels(_artifact(tmp_path, cfg, **kw), cfg, root=tmp_path)


# ---------------------------------------------------------------- attribution and switch days

def test_return_ending_on_t_gets_label_t_nan_unlabelled_and_pre_start_ignored():
    lab = _labels([None, "bull", "bull", None, "bear", "sideways"], start=S[2])
    att = rs.attribute(S[:6], lab)
    assert list(att.index) == S[2:6]                         # S[1] is before label_start; S[0] has no return
    assert att.tolist() == ["bull", rs.UNLABELLED, "bear", "sideways"]


def test_missing_label_row_fails_closed():
    lab = _labels(["bull", "bull", "bull"])
    with pytest.raises(rs.RegimeSliceError, match="no label row"):
        rs.attribute(S[:5], lab)


def test_unsorted_or_non_date_sessions_rejected():
    lab = _labels(["bull"] * 4)
    with pytest.raises(rs.RegimeSliceError, match="strictly increasing"):
        rs.attribute([S[0], S[2], S[1]], lab)
    with pytest.raises(rs.RegimeSliceError, match="datetime.date"):
        rs.attribute([pd.Timestamp(S[0]), pd.Timestamp(S[1])], lab)


def test_switch_days_hand_count():
    # labels:  S0 bull | S1 bull | S2 bear | S3 None | S4 bear | S5 sideways | S6 sideways
    lab = _labels(["bull", "bull", "bear", None, "bear", "sideways", "sideways"])
    # labelled return sessions: S1, S2, S4, S5, S6 -> 5; switches: S2 (bull->bear), S5 (bear->sideways) -> 2;
    # S4 follows an unlabelled session, so it is not a switch day
    assert rs.switch_days(S[:7], lab) == (2, 5)
    late = _labels(["bull", "bear", "bear"], start=S[1])     # S0 label is before label_start -> ignored
    assert rs.switch_days(S[:3], late) == (0, 2)


# ---------------------------------------------------------------- slicing an M3 run

def test_regime_slice_counts_and_cells_match_metric_subsets():
    r = _engine(1.0).run(_prices(8), CorporateActions(), _pos([0, 1, 1, 1, 0, 0, 1, 1]))
    lab = _labels(["bull", "bull", "bear", None, "bull", "sideways", "sideways", "bear"])
    sl = rs.regime_slice(r, lab, 0.0002, P)
    assert sl.counts == {"bull": 2, "bear": 2, "sideways": 2, "unlabelled": 1}
    assert sum(sl.counts.values()) == len(r.equity) - 1
    bull = m.cell_metrics(r, [S[1], S[4]], 0.0002, P)
    assert sl.cells["bull"] == bull
    # switches: S2 bull->bear, S5 bull->sideways, S7 sideways->bear (S4 follows an unlabelled session)
    assert (sl.switch_days, sl.labelled_return_sessions, sl.ignored_before_label_start) == (3, 6, 0)


def test_regime_slice_refuses_variant_mismatch():
    r = _engine(1.0, regime="smoothed_retro").run(_prices(3), CorporateActions(), _pos([0, 0, 0]))
    with pytest.raises(rs.RegimeSliceError, match="regime_variant"):
        rs.regime_slice(r, _labels(["bull"] * 3), 0.0, P)


def test_stale_mark_zero_return_stays_in_its_cell():
    closes = [100.5, 101.5, 102.5, np.nan, 104.5]
    r = _engine(1.0).run(_prices(5, closes=closes), CorporateActions(), _pos([1] * 5))
    assert r.daily_returns.iloc[3] == 0.0
    sl = rs.regime_slice(r, _labels(["bull"] * 5), 0.0, P)
    assert sl.counts["bull"] == 4 and sl.cells["bull"].n_returns == 4
