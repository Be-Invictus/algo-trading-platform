"""D56 on the real local data: the official NSE correction of TATACONSUM 2024-07-18..25 in the D41-bound D43 build.

Skipped when the local D43 builds are absent. Compares the D41-bound build with the previous build
(``d43_execution_20261111T105517IST.json``) and with the official bhavcopy files named in config/price_corrections.yaml.
"""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from atrp.backtest.execution import paisa_price
from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.price_corrections import load_price_corrections, verify_sources
from atrp.data.signals import execution_manifest
from atrp.data.universe import exclusion_map, load_d41_eligibility, load_exclusions, load_order_file

PREV = PROJECT_ROOT / "data" / "manifests" / "d43_execution_20261111T105517IST.json"
pytestmark = pytest.mark.skipif(not PREV.is_file(), reason="local D43 builds not present")
T = "TATACONSUM.NS"
SESSIONS = [date(2024, 7, d) for d in (18, 19, 22, 23, 24, 25)]
FIELDS = ("open", "high", "low", "close", "volume")


@pytest.fixture(scope="module")
def builds():
    cur_path = execution_manifest()
    cur = json.loads(cur_path.read_text(encoding="utf-8"))
    prev = json.loads(PREV.read_text(encoding="utf-8"))
    assert cur_path.name != PREV.name, "the D41-bound build must be the D56 rebuild"
    return cur, prev


def _ser(man: dict, ticker: str) -> pd.DataFrame:
    (o,) = [x for x in man["outputs"] if x["ticker"] == ticker]
    assert file_sha256(PROJECT_ROOT / o["path"]) == o["sha256"]
    return pd.read_parquet(PROJECT_ROOT / o["path"])


def test_manifest_records_d56_provenance(builds):
    cur, _ = builds
    pc = cur["price_corrections"]
    cfg = load_price_corrections(PROJECT_ROOT / "config" / "price_corrections.yaml")
    assert pc["decision"] == "D56" and pc["config"]["sha256"] == cfg.sha256
    assert len(pc["cells"]) == 60 and len(pc["source_checks"]) == 6
    assert {c["session"] for c in pc["cells"]} == {d.isoformat() for d in SESSIONS}
    assert {c["ticker"] for c in pc["cells"]} == {T}
    assert PREV.name in pc["previous_execution_manifests"]


def test_sources_still_verify(builds):
    base, _ = xbom_sessions(date(2014, 1, 1), date(2026, 12, 31))
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=date(2014, 1, 1), end=date(2026, 12, 31))
    assert len(verify_sources(load_price_corrections(PROJECT_ROOT / "config" / "price_corrections.yaml"),
                              PROJECT_ROOT, cal)) == 6


def test_corrected_values_equal_official(builds):
    cur, _ = builds
    tc = _ser(cur, T)
    cfg = load_price_corrections(PROJECT_ROOT / "config" / "price_corrections.yaml")
    for e in cfg.entries:
        for f in FIELDS:
            for col in (f"exec_{f}", f"signal_{f}"):            # F = 1, g = 1 on these rows
                v = float(tc.at[e.session, col])
                got = Decimal(repr(v)) if f == "volume" else Decimal(repr(paisa_price(v)))
                assert got == e.official[f], (e.session, col)


def test_only_the_six_sessions_change(builds):
    cur, prev = builds
    a, b = _ser(prev, T), _ser(cur, T)
    assert list(a.index) == list(b.index) and list(a.columns) == list(b.columns)
    diff = ~((a == b) | (a.isna() & b.isna()))
    changed = {(a.index[i], a.columns[j]) for i, j in zip(*np.where(diff.to_numpy()))}
    px = {(d, f"{k}_{f}") for d in SESSIONS for k in ("exec", "signal") for f in FIELDS}
    assert changed - px <= {(d, "stock_return") for d in SESSIONS + [date(2024, 7, 26)]}
    assert px <= changed
    assert b.at[date(2024, 7, 16), "exec_close"] == a.at[date(2024, 7, 16), "exec_close"] == 1176.25


def test_other_stocks_and_inputs_unchanged(builds):
    cur, prev = builds
    old = {o["ticker"]: o["sha256"] for o in prev["outputs"]}
    others = [o for o in cur["outputs"] if o["ticker"] != T]
    assert len(others) == 48 and all(o["sha256"] == old[o["ticker"]] for o in others)
    assert cur["inputs"] == prev["inputs"]                       # M1d inputs (and their hashes) unchanged
    for i in cur["inputs"]:
        assert file_sha256(PROJECT_ROOT / i["path"]) == i["sha256"]
    assert cur["unadjusted_manifest"] == prev["unadjusted_manifest"]


def test_windows_and_d41_unchanged(builds):
    cur, prev = builds
    assert cur["windows"]["sha256"] == prev["windows"]["sha256"] and cur["windows"]["rows"] == 8
    assert cur["d41_preview"] == prev["d41_preview"]
    s = load_settings()
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excl = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    st = load_d41_eligibility(PROJECT_ROOT / "config" / "d41_eligibility.yaml", [i for i in order.isins if i not in excl])
    assert len(st) == 49 and sum(x.eligible for x in st) == 48
    assert {x.ticker for x in st if not x.eligible} == {"ADANIENT.NS"}
