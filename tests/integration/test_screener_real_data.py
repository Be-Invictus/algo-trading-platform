"""M5 on the real cached data (read only; writes nothing): provenance chain, common as-of session, every research
stock listed exactly once, ranked/unranked groups consistent with the frozen rule."""
from __future__ import annotations

import json
import sqlite3

import pytest

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.signals import execution_manifest, load_signals
from atrp.data.universe import exclusion_map, load_d41_eligibility, load_exclusions, load_order_file
from atrp.screener.core import RANKED, UNRANKED, StockInput, common_as_of, screen
from atrp.screener.provenance import requested_ends_from_chain
from atrp.strategies.config import load_strategies_config

DB = PROJECT_ROOT / "data" / "atrp.sqlite"
pytestmark = pytest.mark.skipif(not DB.exists(), reason="price data not present on this machine")


def test_real_screener():
    s = load_settings()
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excl = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    research = [i for i in order.isins if i not in excl]
    d41 = {st.isin: st for st in load_d41_eligibility(PROJECT_ROOT / "config" / "d41_eligibility.yaml", research)}
    tickers = [d41[i].ticker for i in research]
    exec_man = execution_manifest()
    um = json.loads((PROJECT_ROOT / json.loads(exec_man.read_text(encoding="utf-8"))["unadjusted_manifest"])
                    .read_text(encoding="utf-8"))
    conn = sqlite3.connect(f"file:{s.paths.metadata_db.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        current = {r["yahoo_ticker"]: dict(r) for r in conn.execute(
            "SELECT i.yahoo_ticker, v.download_id, v.content_sha256, v.requested_end FROM v_current_download v "
            "JOIN instrument i USING (instrument_id)")}
    finally:
        conn.close()
    ends = requested_ends_from_chain(tickers, um["inputs"], current)
    start, end = s.study_period.warmup_start, min(ends.values())
    cal = TradingCalendar(xbom_sessions(start, end)[0], load_reconciliation(PROJECT_ROOT / "config" /
                                                                            "calendar_reconciliation.yaml"),
                          start=start, end=end)
    asof = common_as_of(ends, cal)
    assert cal.is_session(asof.as_of) and asof.as_of <= asof.data_end
    stocks = [StockInput(d41[i].ticker, i, load_signals(d41[i].ticker, cal, manifest=exec_man).signals,
                         d41[i].eligible, d41[i].reason) for i in research]
    res = screen(stocks, asof, load_strategies_config())
    t = res.table
    assert len(research) == 49 and sorted(t["ticker"]) == sorted(tickers)        # 49 research stocks, none dropped
    assert set(t["status"]) <= {RANKED, UNRANKED}
    assert (t.loc[t["status"] == UNRANKED, "unranked_reason"] != "").all()
    ranked = t[t["status"] == RANKED]
    keys = list(zip(-ranked["strategies_long"], -ranked["ma_trend_strength"], ranked["ticker"]))
    assert keys == sorted(keys)
    assert int((~t["d41_eligible"]).sum()) == sum(not d41[i].eligible for i in research)   # column only
