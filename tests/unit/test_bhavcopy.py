"""M1d tests: bhavcopy URLs, parsing of both archive formats, comparison (no network).

Header lines and sample rows are copied from real files fetched on 2026-11-10
(cm06SEP2017bhav.csv and BhavCopy_NSE_CM_0_0_0_20251013_F_0000.csv)."""
from __future__ import annotations

import io
import math
import zipfile
from datetime import date

import pytest

from atrp.data.bhavcopy import (CLOSE_REL_TOL, BhavcopyError, BhavRow, candidate_urls, compare,
                                legacy_url, match_row, parse_bhavcopy, udiff_url)

LEGACY = (
    "SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,LAST,PREVCLOSE,TOTTRDQTY,TOTTRDVAL,TIMESTAMP,TOTALTRADES,ISIN,\n"
    "RELIANCE,EQ,1626.4,1652.5,1622.8,1645.4,1644,1632.6,11142512,18339508179.8,06-SEP-2017,107540,INE002A01018,\n"
    "TATAMOTORS,EQ,385,386.7,381.85,382.7,382.75,388.15,5953907,2285736261.55,06-SEP-2017,57943,INE155A01022,\n"
    "TATAMOTORS,BE,1,1,1,1,1,1,1,1,06-SEP-2017,1,INE155A01022,\n"
)
UDIFF = (
    "TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,FininstrmActlXpryDt,StrkPric,"
    "OptnTp,FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,"
    "ChngInOpnIntrst,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty,Rmks,Rsvd1,Rsvd2,Rsvd3,Rsvd4\n"
    "2025-10-13,2025-10-13,CM,NSE,STK,2885,INE002A01018,RELIANCE,EQ,,,,,RELIANCE INDUSTRIES LTD,1376.90,1377.70,"
    "1367.80,1375.00,1376.00,1381.70,,1375.00,,,7600682,10433492493.50,175585,F1,1,,,,,\n"
    "2025-10-13,2025-10-13,CM,NSE,STK,3456,INE155A01022,TATAMOTORS,EQ,,,,,TATA MOTORS LIMITED,679.00,679.40,"
    "658.10,660.75,664.00,678.95,,660.75,,,33288645,22144426396.95,389010,F1,1,,,,,\n"
)


def zipped(text: str, name: str = "x.csv") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, text)
    return buf.getvalue()


def test_urls():
    assert legacy_url(date(2017, 9, 6)).endswith("/historical/EQUITIES/2017/SEP/cm06SEP2017bhav.csv.zip")
    assert udiff_url(date(2025, 10, 13)).endswith("/cm/BhavCopy_NSE_CM_0_0_0_20251013_F_0000.csv.zip")
    assert candidate_urls(date(2017, 9, 6))[0] == legacy_url(date(2017, 9, 6))
    assert candidate_urls(date(2025, 10, 13))[0] == udiff_url(date(2025, 10, 13))
    assert len(candidate_urls(date(2024, 7, 8))) == 2


def test_parse_legacy_eq_only_by_isin():
    rows = parse_bhavcopy(zipped(LEGACY))
    assert set(rows) == {"INE002A01018", "INE155A01022"}
    r = rows["INE002A01018"]
    assert (r.symbol, r.close, r.volume) == ("RELIANCE", 1645.4, 11142512.0)
    assert rows["INE155A01022"].close == 382.7          # BE-series row ignored


def test_parse_udiff():
    rows = parse_bhavcopy(zipped(UDIFF))
    t = rows["INE155A01022"]
    assert (t.symbol, t.close, t.volume, t.open) == ("TATAMOTORS", 660.75, 33288645.0, 679.0)


@pytest.mark.parametrize("data,msg", [
    (b"not a zip", "not a zip"),
    (zipped("A,B\n1,2\n"), "unknown bhavcopy header"),
])
def test_parse_errors(data, msg):
    with pytest.raises(BhavcopyError, match=msg):
        parse_bhavcopy(data)


def test_duplicate_eq_isin_rejected():
    dup = LEGACY + "RELIANCE,EQ,1,1,1,1,1,1,1,1,06-SEP-2017,1,INE002A01018,\n"
    with pytest.raises(BhavcopyError, match="duplicate"):
        parse_bhavcopy(zipped(dup))


def test_match_by_isin_then_symbol():
    rows = parse_bhavcopy(zipped(LEGACY))
    assert match_row(rows, "INE002A01018", "IGNORED")[1] == "isin"
    # face-value split: file carries the old ISIN -> fall back to the NSE symbol
    r, how = match_row(rows, "INE002A01099", "RELIANCE")
    assert how == "symbol" and r.close == 1645.4
    # TMPV after the rename still matches the pre-rename TATAMOTORS row through its unchanged ISIN
    assert match_row(rows, "INE155A01022", "TMPV")[0].symbol == "TATAMOTORS"
    assert match_row(rows, "INE000A00000", "NOPE") == (None, "none")


def test_compare_reports_close_and_volume_separately():
    b = BhavRow("RELIANCE", "EQ", "INE002A01018", 1, 1, 1, 1645.4, 11142512)
    ok = compare(b, 1645.4 * (1 + 0.004), 11142512 * 0.5)
    assert ok["close_within_tol"] and ok["close_rel_diff"] == pytest.approx(0.004)
    assert ok["volume_rel_diff"] == pytest.approx(-0.5)   # volume difference does not affect the close verdict
    bad = compare(b, 1645.4 * (1 + CLOSE_REL_TOL + 1e-6), 11142512)
    assert not bad["close_within_tol"]


def test_compare_handles_zero_bhav_values():
    r = compare(BhavRow("X", "EQ", "INE000A00000", 1, 1, 1, 0.0, 0.0), 1.0, 1.0)
    assert math.isnan(r["close_rel_diff"]) and not r["close_within_tol"] and math.isnan(r["volume_rel_diff"])
