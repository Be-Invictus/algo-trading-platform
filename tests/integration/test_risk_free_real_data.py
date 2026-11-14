"""S3-2 real data: the saved official RBI Handbook XLSX files reproduce config/risk_free.yaml exactly."""
from __future__ import annotations

import hashlib
import json
from datetime import date

import pytest

from atrp.common.config import PROJECT_ROOT
from atrp.data.risk_free import (combine, daily_rate, load_risk_free_config, parse_handbook_xlsx, period_average,
                                 window_yields)

MANIFEST = PROJECT_ROOT / "data" / "manifests" / "rbi_tbill91_handbook_20261114T134131IST.json"
pytestmark = pytest.mark.skipif(not MANIFEST.exists(), reason="RBI raw files not present on this machine")


def test_originals_unchanged_and_config_reproduced():
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    tables = []
    for f in man["files"]:
        p = PROJECT_ROOT / f["original"]["path"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == f["original"]["sha256"]       # original preserved
        tables.append(parse_handbook_xlsx(p))
    assert len(tables) == 11
    s = combine(tables)                                                                       # raises on any conflict
    w = window_yields(s, date(2015, 1, 1), date(2026, 11, 9))
    assert (len(w), min(w), max(w)) == (564, date(2015, 7, 2), date(2026, 6, 24))
    assert sorted(str(d) for d, _, _ in s.no_yield_rows) == ["2016-01-27", "2016-02-24", "2023-03-29", "2025-02-20",
                                                             "2026-03-25"]
    cfg = load_risk_free_config(sessions_per_year=252)
    assert period_average(w.values()) == cfg.y_bar                                            # exact reproduction
    assert daily_rate(cfg.y_bar, 252) == cfg.rf_daily
    assert all(2.0 < y < 8.0 for y in w.values())
