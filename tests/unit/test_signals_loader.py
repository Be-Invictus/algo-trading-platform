"""M2 U7: atrp.data.signals (D50 C3/C4, D43 decision 4, D44 M3-4/M3-5) on synthetic, self-contained fixtures.

Each test builds a temporary project root (eligibility file -> manifest -> Parquet) so nothing depends on the live
data; the real-data contract check is tests/integration/test_signals_real_data.py.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.common.config import file_sha256
from atrp.data.calendar import TradingCalendar
from atrp.data.signals import SIGNAL_COLUMNS, SignalDataError, execution_manifest, load_signals
from atrp.strategies import validate_signals
from atrp.strategies.config import build_strategies, load_strategies_config

START = date(2024, 1, 1)                                   # a Monday
WEEKDAYS = [START + timedelta(days=i) for i in range(70) if (START + timedelta(days=i)).weekday() < 5]
CAL = TradingCalendar(WEEKDAYS, [], start=START, end=START + timedelta(days=69))
TICKER = "TEST.NS"


def frame(n: int = 30, *, dates=None) -> pd.DataFrame:
    """A full execution-style row set: signal_*, exec_*, factor_F, level_g, verified, stock_return."""
    idx = list(dates) if dates is not None else WEEKDAYS[:n]
    n = len(idx)
    close = np.linspace(100.0, 129.0, n)
    df = pd.DataFrame({"exec_open": close * 3, "signal_open": close - 0.5, "exec_high": close * 3 + 1,
                       "signal_high": close + 1.0, "exec_low": close * 3 - 1, "signal_low": close - 1.0,
                       "exec_close": close * 3, "signal_close": close, "exec_volume": 1e6, "signal_volume": 2e6,
                       "factor_F": 3.0, "level_g": 1.0, "verified": True, "stock_return": 0.01},
                      index=pd.Index(idx, name="session_date"))
    return df


def project(tmp_path, df: pd.DataFrame | None = None, *, raw_bytes: bytes | None = None, ticker=TICKER,
            entries=None, manifest_sha=None):
    """tmp project: data file, manifest (outputs), eligibility pointing at the manifest. Returns root."""
    root = tmp_path
    data = root / "data" / "processed" / "execution" / f"001_{ticker}" / "20240101T000000IST.parquet"
    data.parent.mkdir(parents=True, exist_ok=True)
    if raw_bytes is not None:
        data.write_bytes(raw_bytes)
    else:
        (df if df is not None else frame()).to_parquet(data, engine="pyarrow")
    rel = data.relative_to(root).as_posix()
    man = root / "data" / "manifests" / "d43_execution_20240101T000000IST.json"
    man.parent.mkdir(parents=True, exist_ok=True)
    outputs = entries if entries is not None else [{"ticker": ticker, "path": rel, "sha256": file_sha256(data)}]
    man.write_text(json.dumps({"outputs": outputs}), encoding="utf-8")
    (root / "config").mkdir(exist_ok=True)
    (root / "config" / "d41_eligibility.yaml").write_text(yaml.safe_dump({"source": {
        "execution_manifest": man.relative_to(root).as_posix(),
        "sha256": manifest_sha or file_sha256(man)}}), encoding="utf-8")
    return root


def load(root, **kw):
    return load_signals(kw.pop("ticker", TICKER), CAL, root=root, **kw)


# ------------------------------------------------------------------------------------------------ happy path

def test_only_signal_columns_are_exposed_unchanged(tmp_path):
    df = frame()
    r = load(project(tmp_path, df))
    s = r.signals
    assert list(s.columns) == list(SIGNAL_COLUMNS) and s.index.name == "session_date"
    assert all(type(d) is date for d in s.index) and (s.dtypes == "float64").all()
    for forbidden in ("exec_open", "exec_close", "stock_return", "factor_F", "level_g", "verified"):
        assert forbidden not in s.columns
    pd.testing.assert_frame_equal(s, df.loc[:, list(SIGNAL_COLUMNS)], check_index_type=False)   # values untouched
    assert (r.rows_read, r.non_session_rows_excluded, r.sessions_without_bar, r.unverified_rows_blanked) == \
        (30, 0, 0, 0)
    assert r.file_sha256 == file_sha256(tmp_path / r.file) and r.manifest.startswith("data/manifests/")
    validate_signals(s)                                          # meets the Strategy input contract


def test_unverified_rows_are_blanked_entirely(tmp_path):
    df = frame()
    df.loc[df.index[5:9], "verified"] = False
    df.loc[df.index[6], "signal_close"] = -999.0               # garbage on an unverified row is never exposed
    r = load(project(tmp_path, df))
    assert r.unverified_rows_blanked == 4
    assert r.signals.iloc[5:9].isna().all().all()
    assert r.signals.iloc[4]["signal_close"] == df["signal_close"].iloc[4]
    assert r.signals.iloc[9]["signal_close"] == df["signal_close"].iloc[9]      # not filled, not shifted


def test_non_session_rows_excluded_and_sessions_without_bar_inserted_as_nan(tmp_path):
    dates = list(WEEKDAYS[:12])
    dates.remove(WEEKDAYS[4])                                    # a calendar session with no bar
    dates.append(START + timedelta(days=5))                      # a Saturday row (not a session)
    df = frame(dates=sorted(dates))
    r = load(project(tmp_path, df))
    assert r.non_session_rows_excluded == 1 and r.sessions_without_bar == 1
    assert list(r.signals.index) == WEEKDAYS[:12]                # exactly the calendar sessions
    assert r.signals.loc[WEEKDAYS[4]].isna().all()               # inserted, never forward-filled
    assert START + timedelta(days=5) not in r.signals.index


def test_empty_file_gives_an_empty_frame(tmp_path):
    r = load(project(tmp_path, frame().iloc[0:0]))
    assert len(r.signals) == 0 and list(r.signals.columns) == list(SIGNAL_COLUMNS)
    assert (r.unverified_sessions, r.verified_sessions_without_valid_close, r.sessions_without_bar) == (0, 0, 0)


def test_session_accounting_identity_with_every_category(tmp_path):
    """15 calendar sessions: 1 has no source row; 3 unverified session rows; 1 verified row without a close; plus
    2 non-session rows (1 unverified, 1 verified) that are excluded. unverified_rows_blanked counts SOURCE rows (4),
    unverified_sessions counts sessions (3)."""
    sessions = WEEKDAYS[:15]
    sat, sun = START + timedelta(days=5), START + timedelta(days=12)          # non-session dates
    dates = sorted([d for d in sessions if d != sessions[7]] + [sat, sun])
    df = frame(dates=dates)
    df.loc[[sessions[2], sessions[3], sessions[10]], "verified"] = False      # unverified session rows
    df.loc[sat, "verified"] = False                                          # unverified NON-session row
    df.loc[sessions[5], "signal_close"] = np.nan                             # verified, no valid close
    r = load(project(tmp_path, df))
    valid = int(r.signals["signal_close"].notna().sum())
    assert len(r.signals) == 15 and list(r.signals.index) == sessions
    assert (r.rows_read, r.non_session_rows_excluded, r.sessions_without_bar) == (16, 2, 1)
    assert (r.unverified_rows_blanked, r.unverified_sessions, r.verified_sessions_without_valid_close) == (4, 3, 1)
    assert valid == 10 and len(r.signals) == valid + r.unverified_sessions + \
        r.verified_sessions_without_valid_close + r.sessions_without_bar        # 15 = 10 + 3 + 1 + 1
    assert r.signals.loc[[sessions[2], sessions[3], sessions[10], sessions[7]]].isna().all().all()


def test_identity_guard_catches_an_unverified_price_leak(tmp_path, monkeypatch):
    """Every count except 'valid closes' comes from the source rows, so the identity can only break if an unverified
    price survives as a valid close. Simulate exactly that regression (blanking disabled): the loader must refuse."""
    import atrp.data.signals as signals_mod

    df = frame()
    df.loc[df.index[4:7], "verified"] = False
    root = project(tmp_path, df)
    monkeypatch.setattr(signals_mod, "_blank_unverified", lambda out, unverified: None)
    with pytest.raises(SignalDataError, match="session accounting does not reconcile: 30 calendar sessions != 30 "
                                              "valid closes \\+ 3 unverified"):
        load(root)


def test_default_manifest_comes_from_the_eligibility_file(tmp_path):
    root = project(tmp_path)
    assert execution_manifest(root).name == "d43_execution_20240101T000000IST.json"
    assert load(root).manifest == "data/manifests/d43_execution_20240101T000000IST.json"


def test_loaded_signals_run_through_all_three_strategies(tmp_path):
    df = frame(n=48)
    df.loc[df.index[10:13], "verified"] = False
    s = load(project(tmp_path, df)).signals
    for st in build_strategies(load_strategies_config()).values():
        pos = st.generate_positions(s)                           # validated inside
        assert pos.index.equals(s.index) and pos.dtype == np.int64


# ------------------------------------------------------------------------------------------------ provenance errors

def test_missing_or_tampered_provenance_is_refused(tmp_path):
    root = project(tmp_path)
    (root / "config" / "d41_eligibility.yaml").unlink()
    with pytest.raises(SignalDataError, match="d41_eligibility.yaml not found"):
        load(root)
    root = project(tmp_path / "b", manifest_sha="0" * 64)
    with pytest.raises(SignalDataError, match="SHA-256 differs from config/d41_eligibility.yaml"):
        load(root)
    root = project(tmp_path / "c")
    (root / "config" / "d41_eligibility.yaml").write_text("source: {}\n", encoding="utf-8")
    with pytest.raises(SignalDataError, match="execution_manifest / source.sha256 missing"):
        load(root)
    root = project(tmp_path / "d")
    data = next((root / "data" / "processed").rglob("*.parquet"))
    data.write_bytes(data.read_bytes() + b"x")
    with pytest.raises(SignalDataError, match="differs from the manifest"):
        load(root)
    data.unlink()
    with pytest.raises(SignalDataError, match="data file not found"):
        load(root)
    with pytest.raises(SignalDataError, match="manifest not found"):
        load_signals(TICKER, CAL, root=root, manifest="data/manifests/nope.json")


@pytest.mark.parametrize("entries,match", [
    ([], "0 entries for 'TEST.NS'"),
    ([{"ticker": "OTHER.NS", "path": "x", "sha256": "y"}], "0 entries"),
    ([{"ticker": TICKER, "path": "a", "sha256": "b"}, {"ticker": TICKER, "path": "c", "sha256": "d"}], "2 entries"),
    ([{"ticker": TICKER, "sha256": "b"}], "lacks path/sha256"),
    ([{"ticker": TICKER, "path": "C:/abs/file.parquet", "sha256": "b"}], "project-relative"),
    ([{"ticker": TICKER, "path": "../outside.parquet", "sha256": "b"}], "project-relative"),
])
def test_bad_manifest_entries_are_refused(tmp_path, entries, match):
    with pytest.raises(SignalDataError, match=match):
        load(project(tmp_path, entries=entries))


def test_unreadable_manifest_is_refused(tmp_path):
    root = project(tmp_path)
    m = root / "data" / "manifests" / "d43_execution_20240101T000000IST.json"
    m.write_text("{not json", encoding="utf-8")
    with pytest.raises(SignalDataError, match="unreadable"):
        load_signals(TICKER, CAL, root=root, manifest=m)
    m.write_text(json.dumps({"files": []}), encoding="utf-8")
    with pytest.raises(SignalDataError, match="'outputs' list missing"):
        load_signals(TICKER, CAL, root=root, manifest=m)


# ------------------------------------------------------------------------------------------------ malformed data

def test_corrupt_parquet_is_refused(tmp_path):
    with pytest.raises(SignalDataError, match="cannot read"):
        load(project(tmp_path, raw_bytes=b"PAR1 not really parquet"))


def _datetime_index(df):
    df.index = pd.DatetimeIndex(pd.to_datetime(list(df.index)), name="session_date")
    return df


@pytest.mark.parametrize("mutate,match", [
    (lambda d: d.drop(columns="signal_close"), r"required column\(s\) missing: \['signal_close'\]"),
    (lambda d: d.drop(columns="verified"), r"missing: \['verified'\]"),
    (lambda d: d.rename_axis("date"), "index must be 'session_date'"),
    (_datetime_index, "must be dates"),
    (lambda d: d.set_axis(pd.Index([str(x) for x in d.index], name="session_date")), "must be dates"),
    (lambda d: d.set_axis(pd.Index([d.index[0]] + list(d.index[:-1]), name="session_date")), "duplicate"),
    (lambda d: d.iloc[::-1], "not in increasing order"),
    (lambda d: d.assign(verified=1), "boolean mask"),
    (lambda d: d.assign(verified=[True, None] * 15), "boolean mask"),
    (lambda d: d.assign(signal_close=np.arange(30)), "signal_close must be float"),
    (lambda d: d.assign(signal_volume="lots"), "signal_volume must be float"),
    (lambda d: d.assign(signal_close=[100.0] * 29 + [0.0]), r"signal_close has 1 invalid value"),
    (lambda d: d.assign(signal_low=[100.0] * 29 + [-1.0]), "signal_low has 1 invalid"),
    (lambda d: d.assign(signal_high=[100.0] * 29 + [np.inf]), "signal_high has 1 invalid"),
    (lambda d: d.assign(signal_volume=[-5.0] + [1.0] * 29), "signal_volume has 1 invalid"),
])
def test_malformed_data_is_refused_not_repaired(tmp_path, mutate, match):
    with pytest.raises(SignalDataError, match=match):
        load(project(tmp_path, mutate(frame())))


def test_missing_values_on_verified_rows_are_allowed_as_missing(tmp_path):
    df = frame()
    df.loc[df.index[3], "signal_close"] = np.nan                  # a verified session with no close
    r = load(project(tmp_path, df))
    assert np.isnan(r.signals.iloc[3]["signal_close"]) and not np.isnan(r.signals.iloc[4]["signal_close"])


def test_invalid_ticker_argument():
    with pytest.raises(SignalDataError, match="ticker"):
        load_signals("", CAL)
