"""M1f symbol history (atrp.data.symbol_history) and the optional strict bhavcopy match. Synthetic only; no network."""
from __future__ import annotations

from datetime import date

import pytest
import yaml

from atrp.common.config import PROJECT_ROOT
from atrp.data.bhavcopy import BhavRow, match_row
from atrp.data.symbol_history import SymbolHistoryError, load_symbol_history, match_historical

EV = ["NSE/CML/1 (test)"]


def write(tmp_path, listings, **extra):
    p = tmp_path / "sh.yaml"
    p.write_text(yaml.safe_dump({"instruments": [{"ticker": "X.NS", "listings": listings, **extra}]}), encoding="utf-8")
    return p


def L(frm, to, sym="OLD", isin="INE000A01011", status="verified", evidence=EV, **kw):
    d = {"from": frm, "to": to, "status": status, "evidence": evidence, **kw}
    if status == "verified":
        d.update(nse_symbol=sym, isin=isin)
    return d


TWO = [L("2014-01-01", "2020-12-31"), L("2021-01-01", None, sym="NEW")]


def row(sym, isin, close=100.0):
    return BhavRow(sym, "EQ", isin, close, close, close, close, 1.0)


# ---------------------------------------------------------------- loader rules

def test_valid_file_and_lookup(tmp_path):
    h = load_symbol_history(write(tmp_path, TWO))["X.NS"]
    assert h.listing_on(date(2020, 12, 31)).nse_symbol == "OLD"      # 'to' is inclusive
    assert h.listing_on(date(2021, 1, 1)).nse_symbol == "NEW"        # 'from' is inclusive
    assert h.listing_on(date(2030, 1, 1)).nse_symbol == "NEW"        # open-ended
    with pytest.raises(SymbolHistoryError):
        h.listing_on(date(2013, 12, 31))                             # before the first range


@pytest.mark.parametrize("listings,msg", [
    ([L("2014-01-01", "2020-12-31"), L("2021-01-02", None, sym="NEW")], "contiguous"),       # gap
    ([L("2014-01-01", "2020-12-31"), L("2020-12-31", None, sym="NEW")], "contiguous"),       # overlap
    ([L("2014-01-01", None), L("2021-01-01", None, sym="NEW")], "open-ended"),
    ([L("2014-01-01", "2020-12-31")], "last listing must be open-ended"),
    ([L("2014-01-01", "2020-12-31"), L("2021-01-01", None)], "identical"),
    ([L("2021-01-01", "2020-12-31"), L("2021-01-01", None, sym="NEW")], "ends before"),
    ([L("2014-01-01", None, isin=None)], "both nse_symbol and isin"),
    ([L("2014-01-01", None, sym=None)], "both nse_symbol and isin"),
    ([L("2014-01-01", None, evidence=[])], "NSE primary evidence"),
    ([L("2014-01-01", None, evidence=["Zerodha bulletin"])], "NSE primary evidence"),
    ([L("2014-01-01", None, evidence=["NSE/CML/1", "press report"])], "NSE primary evidence"),
    ([L("2014-01-01", None, status="maybe")], "status"),
    ([{"from": "2014-01-01", "status": "verified", "nse_symbol": "A", "isin": "B", "evidence": EV}], "explicit"),
])
def test_loader_rejects(tmp_path, listings, msg):
    with pytest.raises(SymbolHistoryError, match=msg):
        load_symbol_history(write(tmp_path, listings))


def test_unresolved_listing_must_not_name_symbol_or_isin(tmp_path):
    bad = [{"from": "2014-01-01", "to": "2020-12-31", "status": "unresolved", "nse_symbol": "OLD"},
           L("2021-01-01", None)]
    with pytest.raises(SymbolHistoryError, match="unresolved"):
        load_symbol_history(write(tmp_path, bad))


def test_secondary_evidence_is_separate_and_never_matches(tmp_path):
    p = write(tmp_path, [{"from": "2014-01-01", "to": "2020-12-31", "status": "unresolved", "evidence": []},
                         L("2021-01-01", None)],
              secondary_evidence=["Press: was listed as OLD / INE000A01011 before 2021"])
    h = load_symbol_history(p)["X.NS"]
    assert h.secondary_evidence == ("Press: was listed as OLD / INE000A01011 before 2021",)
    rows = {"INE000A01011": row("OLD", "INE000A01011")}
    assert match_historical(rows, h, date(2019, 6, 3)) == (None, "unresolved")


def test_unknown_keys_rejected(tmp_path):
    with pytest.raises(SymbolHistoryError, match="unknown"):
        load_symbol_history(write(tmp_path, TWO, guess="x"))


# ---------------------------------------------------------------- matching: symbol AND ISIN required

def test_match_requires_both_symbol_and_isin(tmp_path):
    h = load_symbol_history(write(tmp_path, TWO))["X.NS"]
    d_old, d_new = date(2020, 6, 1), date(2021, 6, 1)
    good_old = {"INE000A01011": row("OLD", "INE000A01011")}
    assert match_historical(good_old, h, d_old)[1] == "symbol+isin"
    # same ISIN under the other period's symbol -> no match on either side of the boundary
    assert match_historical(good_old, h, d_new) == (None, "isin_symbol_mismatch")
    assert match_historical({"INE000A01011": row("NEW", "INE000A01011")}, h, d_old) == (None, "isin_symbol_mismatch")
    # right symbol, wrong ISIN -> no match (no symbol-only fallback)
    assert match_historical({"INE999A01011": row("OLD", "INE999A01011")}, h, d_old) == (None, "no_row")


def test_bhavcopy_match_row_default_unchanged_and_strict_option():
    rows = {"INE111A01011": row("ABC", "INE111A01011"), "INE222A01011": row("XYZ", "INE222A01011")}
    assert match_row(rows, "INE111A01011", "ZZZ")[1] == "isin"              # default: ISIN first
    assert match_row(rows, "INE999A01011", "XYZ")[1] == "symbol"            # default: symbol fallback
    assert match_row(rows, "INE111A01011", "ABC", require_symbol_and_isin=True)[1] == "symbol+isin"
    assert match_row(rows, "INE111A01011", "ZZZ", require_symbol_and_isin=True) == (None, "none")
    assert match_row(rows, "INE999A01011", "XYZ", require_symbol_and_isin=True) == (None, "none")


# ---------------------------------------------------------------- the committed file

def test_committed_symbol_history_is_valid_and_complete():
    h = load_symbol_history(PROJECT_ROOT / "config" / "symbol_history.yaml")
    assert set(h) == {"SHRIRAMFIN.NS", "ETERNAL.NS", "HDFCBANK.NS"}
    s = h["SHRIRAMFIN.NS"]
    assert [(x.nse_symbol, x.isin, str(x.start)) for x in s.listings] == [
        ("SRTRANSFIN", "INE721A01013", "2014-01-01"), ("SHRIRAMFIN", "INE721A01013", "2022-12-20"),
        ("SHRIRAMFIN", "INE721A01047", "2025-01-10")]
    e = h["ETERNAL.NS"]
    assert e.listings[0].status == "unresolved" and str(e.listings[1].start) == "2021-07-23"
    assert {x.isin for x in e.listings if x.isin} == {"INE758T01015"}        # ISIN continuity
    b = h["HDFCBANK.NS"]
    assert {x.nse_symbol for x in b.listings} == {"HDFCBANK"}
    assert str(b.listings[1].start) == "2019-09-20"                          # per the official files
    for t in h.values():
        assert t.listings[0].start == date(2014, 1, 1)
