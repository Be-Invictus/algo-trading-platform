"""NSE capital-market bhavcopy: URLs, parsing and comparison with reconstructed prices (M1d).

Two archive formats (both verified reachable from Windows on 2026-11-10):
- legacy: ``content/historical/EQUITIES/<YYYY>/<MON>/cm<DD><MON><YYYY>bhav.csv.zip``
  columns SYMBOL, SERIES, ..., CLOSE, ..., TOTTRDQTY, ..., ISIN
- UDiFF:  ``content/cm/BhavCopy_NSE_CM_0_0_0_<YYYYMMDD>_F_0000.csv.zip``
  columns ..., ISIN, TckrSymb, SctySrs, ..., ClsPric, ..., TtlTradgVol, ...
Rows are matched by ISIN and series EQ (robust to symbol changes such as TATAMOTORS -> TMPV).
Comparison reports close-price and volume differences separately; nothing is adjusted to fit.
"""
from __future__ import annotations

import csv
import io
import math
import zipfile
from dataclasses import dataclass
from datetime import date

BASE = "https://nsearchives.nseindia.com/content"
UDIFF_FROM = date(2024, 7, 8)   # first date tried in UDiFF format; the other format is the fallback
CLOSE_REL_TOL = 0.005           # D42: 0.5% relative close-price tolerance

_LEGACY = {"symbol": "SYMBOL", "series": "SERIES", "isin": "ISIN", "open": "OPEN", "high": "HIGH",
           "low": "LOW", "close": "CLOSE", "volume": "TOTTRDQTY"}
_UDIFF = {"symbol": "TckrSymb", "series": "SctySrs", "isin": "ISIN", "open": "OpnPric", "high": "HghPric",
          "low": "LwPric", "close": "ClsPric", "volume": "TtlTradgVol"}


class BhavcopyError(ValueError):
    """Unreadable or unexpected bhavcopy content."""


@dataclass(frozen=True)
class BhavRow:
    symbol: str
    series: str
    isin: str
    open: float
    high: float
    low: float
    close: float
    volume: float


def legacy_url(d: date) -> str:
    mon = d.strftime("%b").upper()
    return f"{BASE}/historical/EQUITIES/{d.year}/{mon}/cm{d.day:02d}{mon}{d.year}bhav.csv.zip"


def udiff_url(d: date) -> str:
    return f"{BASE}/cm/BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"


def candidate_urls(d: date) -> list[str]:
    """URLs to try in order (preferred format for the date first, the other as fallback)."""
    return [udiff_url(d), legacy_url(d)] if d >= UDIFF_FROM else [legacy_url(d), udiff_url(d)]


def parse_bhavcopy(data: bytes) -> dict[str, BhavRow]:
    """Parse a bhavcopy ZIP (either format) into {ISIN: row} for series EQ only.

    Raises:
        BhavcopyError: not a zip, no CSV member, unknown header, or duplicate EQ ISIN.
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise BhavcopyError(f"not a zip archive: {exc}") from exc
    members = [n for n in zf.namelist() if n.lower().endswith(".csv")]
    if len(members) != 1:
        raise BhavcopyError(f"expected one CSV member, found {members}")
    text = zf.read(members[0]).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    header = set(reader.fieldnames or [])
    cols = _UDIFF if set(_UDIFF.values()) <= header else _LEGACY if set(_LEGACY.values()) <= header else None
    if cols is None:
        raise BhavcopyError(f"unknown bhavcopy header: {sorted(header)[:12]}")
    out: dict[str, BhavRow] = {}
    for rec in reader:
        if (rec.get(cols["series"]) or "").strip() != "EQ":
            continue
        isin = rec[cols["isin"]].strip()
        if isin in out:
            raise BhavcopyError(f"duplicate EQ row for ISIN {isin}")
        out[isin] = BhavRow(rec[cols["symbol"]].strip(), "EQ", isin,
                            *(float(rec[cols[c]]) for c in ("open", "high", "low", "close", "volume")))
    return out


def match_row(rows: dict[str, BhavRow], isin: str | None, symbol: str) -> tuple[BhavRow | None, str]:
    """Find an instrument's EQ row: by ISIN first; else by NSE symbol (needed because a face-value
    split changes the ISIN, so pre-split files carry the old ISIN). Returns (row, method)."""
    if isin and isin in rows:
        return rows[isin], "isin"
    hits = [r for r in rows.values() if r.symbol == symbol]
    if len(hits) == 1:
        return hits[0], "symbol"
    if len(hits) > 1:
        raise BhavcopyError(f"symbol {symbol} matches {len(hits)} EQ rows")
    return None, "none"


def compare(bhav: BhavRow, unadj_close: float, unadj_volume: float) -> dict:
    """Close and volume differences, reported separately (relative to the official bhavcopy)."""
    close_rel = unadj_close / bhav.close - 1.0 if bhav.close else math.nan
    vol_rel = unadj_volume / bhav.volume - 1.0 if bhav.volume else math.nan
    return {
        "bhav_symbol": bhav.symbol, "bhav_close": bhav.close, "recon_close": unadj_close,
        "close_rel_diff": close_rel,
        "close_within_tol": bool(math.isfinite(close_rel) and abs(close_rel) <= CLOSE_REL_TOL),
        "bhav_volume": bhav.volume, "recon_volume": unadj_volume, "volume_rel_diff": vol_rel,
    }
