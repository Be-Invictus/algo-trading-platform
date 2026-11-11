"""M1f integration test on the real official files (skipped when data/ is absent).

Read-only. Re-measures g = official close / M1d reconstructed close with strict (symbol, ISIN) matching from
config/symbol_history.yaml and pins the findings reported to the student on 2026-11-11.
"""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.bhavcopy import parse_bhavcopy
from atrp.data.symbol_history import load_symbol_history, match_historical

S = load_settings()
RAW = S.paths.raw_dir / "bhavcopy"
RECON = PROJECT_ROOT / "data/manifests/m1d_unadjusted_20261111T011733IST.json"
pytestmark = pytest.mark.skipif(not RAW.is_dir() or not RECON.is_file(), reason="local official files not present")


@pytest.fixture(scope="module")
def measured():
    hist = load_symbol_history(PROJECT_ROOT / "config" / "symbol_history.yaml")
    man = json.loads(RECON.read_text(encoding="utf-8"))
    recon = {}
    for o in man["outputs"]:
        if o["ticker"] in hist:
            p = PROJECT_ROOT / o["path"]
            assert file_sha256(p) == o["sha256"]
            recon[o["ticker"]] = pd.read_parquet(p)["unadj_close"]
    out = {t: [] for t in hist}
    unmatched = {t: 0 for t in hist}
    for day in sorted(RAW.iterdir()):
        z = sorted(day.glob("*.zip"))
        if not z:
            continue
        d = date(int(day.name[:4]), int(day.name[4:6]), int(day.name[6:]))
        rows = parse_bhavcopy(z[0].read_bytes())
        for t, h in hist.items():
            if d not in recon[t].index:
                continue
            row, _ = match_historical(rows, h, d)
            if row is None:
                unmatched[t] += 1
                continue
            out[t].append((d, row.symbol, row.isin, row.close / float(recon[t].loc[d]), row.close))
    return out, unmatched


def test_every_file_with_a_reconstructed_price_is_matched(measured):
    obs, unmatched = measured
    assert unmatched == {"SHRIRAMFIN.NS": 0, "ETERNAL.NS": 0, "HDFCBANK.NS": 0}
    assert len(obs["SHRIRAMFIN.NS"]) >= 149 and len(obs["HDFCBANK.NS"]) >= 149 and len(obs["ETERNAL.NS"]) >= 64


@pytest.mark.parametrize("t", ["ETERNAL.NS", "HDFCBANK.NS"])
def test_eternal_and_hdfcbank_equal_official_everywhere(measured, t):
    g = np.array([x[3] for x in measured[0][t]])
    assert np.all(np.abs(g - 1.0) < 1e-6)


def test_eternal_isin_continuity_across_rename(measured):
    obs = measured[0]["ETERNAL.NS"]
    assert {x[2] for x in obs} == {"INE758T01015"}
    assert {x[1] for x in obs if x[0] <= date(2025, 4, 8)} == {"ZOMATO"}
    assert {x[1] for x in obs if x[0] >= date(2025, 4, 9)} == {"ETERNAL"}
    assert obs[0][0] == date(2021, 7, 23)


def test_hdfcbank_continuous_around_the_amalgamation(measured):
    obs = {x[0]: x for x in measured[0]["HDFCBANK.NS"]}
    for d in (date(2023, 7, 12), date(2023, 7, 13), date(2023, 7, 17)):
        assert obs[d][1:3] == ("HDFCBANK", "INE040A01034") and abs(obs[d][3] - 1) < 1e-6


def test_shriramfin_single_step_at_the_2020_rights_ex_date(measured):
    obs = measured[0]["SHRIRAMFIN.NS"]
    pre = np.array([x[3] for x in obs if x[0] <= date(2020, 7, 8)])
    post = np.array([x[3] for x in obs if x[0] >= date(2020, 7, 9)])
    assert len(pre) >= 80 and len(post) >= 69
    assert pre.max() / pre.min() - 1 < 1e-6 and post.max() / post.min() - 1 < 1e-6       # constant on each side
    assert abs(post.mean() - 1.0) < 1e-6
    step = pre.mean() / post.mean()
    cum = next(r for r in obs if r[0] == date(2020, 7, 8))
    official_cum = cum[4]                                                  # official close on 2020-07-08
    theory = (26 * official_cum + 3 * 570) / (29 * official_cum)          # NSE/FAOP/44945: 3:26 @ Rs 570
    assert abs(step - 1 / theory) < 1e-5
    assert cum[1:3] == ("SRTRANSFIN", "INE721A01013")


def test_shriramfin_symbol_boundaries_follow_the_circulars(measured):
    obs = {x[0]: x[1:3] for x in measured[0]["SHRIRAMFIN.NS"]}
    assert obs[date(2022, 12, 19)] == ("SRTRANSFIN", "INE721A01013")
    assert obs[date(2022, 12, 20)] == ("SHRIRAMFIN", "INE721A01013")
    assert obs[date(2025, 1, 9)] == ("SHRIRAMFIN", "INE721A01013")
    assert obs[date(2025, 1, 10)] == ("SHRIRAMFIN", "INE721A01047")
