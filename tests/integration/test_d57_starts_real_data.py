"""D57 evaluation starts on the real local build: the 49-stock table recorded in PLANNING §0 D57 (2026-11-18).

D57 requires the experiment scripts' tests to reproduce this table exactly: 32 stocks at 2015-01-01, 9 later
(readiness), 7 at their D55 clean start E, ADANIENT D41-ineligible. Uses the same code path as
experiments/run_baseline.py (``atrp.experiments.baseline.research_starts``). Skipped without the local build.
"""
from __future__ import annotations

from collections import Counter
from datetime import date

import pytest

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.signals import execution_manifest
from atrp.data.universe import (d41_exclusion_map, exclusion_map, load_d41_eligibility, load_exclusions,
                                load_order_file, select_universe)
from atrp.experiments import baseline as bl
from atrp.strategies.config import load_strategies_config

MANIFESTS = list((PROJECT_ROOT / "data" / "manifests").glob("d43_execution_*.json"))
pytestmark = pytest.mark.skipif(not MANIFESTS, reason="no local D43 execution build")

LATER = {"TECHM.NS": date(2016, 1, 8), "INDIGO.NS": date(2016, 9, 1), "BAJFINANCE.NS": date(2017, 6, 30),
         "BSE.NS": date(2017, 11, 23), "SBILIFE.NS": date(2018, 7, 19), "HDFCLIFE.NS": date(2018, 9, 5),
         "MAXHEALTH.NS": date(2021, 6, 10), "ETERNAL.NS": date(2022, 5, 13), "JIOFIN.NS": date(2024, 6, 14)}
D55_E = {"BHARTIARTL.NS": date(2021, 9, 27), "GRASIM.NS": date(2024, 1, 10), "ITC.NS": date(2025, 1, 6),
         "RELIANCE.NS": date(2023, 7, 20), "SHRIRAMFIN.NS": date(2020, 7, 9), "TATASTEEL.NS": date(2018, 1, 31),
         "TRENT.NS": date(2026, 1, 1)}


@pytest.fixture(scope="module")
def table():
    s = load_settings()
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excl = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    research = [i for i in order.isins if i not in excl]
    st = {x.isin: x for x in load_d41_eligibility(PROJECT_ROOT / "config" / "d41_eligibility.yaml", research)}
    sel = select_universe(order.isins, 50, excluded={**excl, **d41_exclusion_map(st.values())})
    eligible = {st[i].ticker for i in sel.selected}
    start, end = s.study_period.warmup_start, date(2026, 11, 9)
    base, _ = xbom_sessions(start, end)
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=start, end=end)
    study_start = cal.sessions(s.study_period.start, end)[0]
    n_ready = int(load_strategies_config().strategies["ma_50_200"]["warmup_valid_closes"])
    man = execution_manifest()
    recs, files = bl.research_starts([st[i] for i in research], eligible, cal, study_start, n_ready,
                                     bl.d55_clean_starts(man), man)
    return {"recs": recs, "files": files, "study_start": study_start, "n_ready": n_ready, "eligible": eligible}


def test_universe_counts(table):
    recs = table["recs"]
    assert len(recs) == 49 and len(table["eligible"]) == 48 and len(table["files"]) == 49
    inel = [r for r in recs if not r.d41_eligible]
    assert [r.ticker for r in inel] == ["ADANIENT.NS"] and inel[0].start is None and inel[0].d41_reason


def test_d57_table_reproduced_exactly(table):
    recs = {r.ticker: r for r in table["recs"] if r.d41_eligible}
    assert table["study_start"] == date(2015, 1, 1) and table["n_ready"] == 200
    assert Counter(r.basis for r in recs.values()) == {"study_start": 32, "readiness": 9, "d55_clean_start": 7}
    assert {t: r.start for t, r in recs.items() if r.basis == "readiness"} == LATER
    assert {t: r.start for t, r in recs.items() if r.basis == "d55_clean_start"} == D55_E
    assert all(r.start == date(2015, 1, 1) for r in recs.values() if r.basis == "study_start")
    for r in recs.values():                                   # D57: E after R(s) for all seven
        assert r.readiness is not None and (r.d55_clean_start is None or r.d55_clean_start > r.readiness)
