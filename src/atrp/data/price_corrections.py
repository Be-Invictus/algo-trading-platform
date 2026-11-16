"""D56: official NSE price/volume correction overlay for the D43 execution build (approved 2026-11-16).

Applied by ``scripts/build_execution_prices.py`` after ``build_series`` and before ``stock_return``. Every check fails
closed with ``PriceCorrectionError``; the build validates everything before it writes any output.

Conventions (identical to the existing pipeline, no new factor convention):
- M1d: ``unadj_price = split_adj_price x F`` and ``unadj_volume = split_adj_volume / F``.
- D43: ``exec = unadj x g``, ``exec_volume = unadj_volume / g``, ``signal = split_adj`` (TRENT: ``exec / F``).
- An official NSE price is an unadjusted (exec-level) price. A correction is allowed only where ``level_g == 1``, so
  ``exec_price = official``, ``signal_price = official / F``, ``exec_volume = official_qty``,
  ``signal_volume = official_qty x F`` (exact inverses of the definitions above). Rows with ``level_g != 1`` are refused.
- Official values are taken verbatim from the UDiFF bhavcopy fields OpnPric, HghPric, LwPric, ClsPric, TtlTradgVol.
  No scaling factor is used. Raw Yahoo and M1d files are never touched.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import Any

import pandas as pd
import yaml

from atrp.common.config import ConfigError, _UniqueKeySafeLoader, file_sha256
from atrp.data.calendar import TradingCalendar

SCHEMA_VERSION = 1
PRICE_FIELDS = ("open", "high", "low", "close")
FIELDS = PRICE_FIELDS + ("volume",)
UDIFF_COLUMNS = {"open": "OpnPric", "high": "HghPric", "low": "LwPric", "close": "ClsPric", "volume": "TtlTradgVol"}
_TOP = {"schema_version", "decision", "approved_by", "approved_on", "corrections"}
_ENTRY = {"ticker", "isin", "session", "source", "official", "expected_original"}
_SOURCE = {"file", "sha256", "manifest", "manifest_sha256"}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class PriceCorrectionError(ValueError):
    """A correction record, its evidence or its application violates D56. Never repaired silently."""


@dataclass(frozen=True)
class PriceCorrection:
    ticker: str
    isin: str
    session: date
    source_file: str
    source_sha256: str
    manifest: str
    manifest_sha256: str
    official: Mapping[str, Decimal]
    expected_original: Mapping[str, Decimal]


@dataclass(frozen=True)
class PriceCorrections:
    path: Path
    sha256: str
    decision: str
    approved_by: str
    approved_on: date
    entries: tuple[PriceCorrection, ...]

    def for_ticker(self, ticker: str) -> tuple[PriceCorrection, ...]:
        return tuple(e for e in self.entries if e.ticker == ticker)


# ---------------------------------------------------------------- strict loading

def _keys(raw: Any, expected: set[str], where: str) -> None:
    if not isinstance(raw, dict):
        raise PriceCorrectionError(f"{where} must be a mapping")
    missing, unknown = sorted(expected - set(raw)), sorted(set(raw) - expected)
    if missing:
        raise PriceCorrectionError(f"{where}: missing key(s) {missing}")
    if unknown:
        raise PriceCorrectionError(f"{where}: unknown key(s) {unknown}")


def _text(v: Any, where: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise PriceCorrectionError(f"{where} must be a non-empty string")
    return v


def _rel_path(v: Any, where: str) -> str:
    s = _text(v, where)
    p = PurePosixPath(s)
    if p.is_absolute() or PureWindowsPath(s).is_absolute() or PureWindowsPath(s).drive or ".." in p.parts \
            or "\\" in s:
        raise PriceCorrectionError(f"{where} must be a project-relative POSIX path, got {s!r}")
    return s


def _sha(v: Any, where: str) -> str:
    if not isinstance(v, str) or not _HEX64.match(v):
        raise PriceCorrectionError(f"{where} must be a lowercase 64-hex SHA-256")
    return v


def _decimal(v: Any, where: str) -> Decimal:
    if not isinstance(v, str):
        raise PriceCorrectionError(f"{where} must be a quoted decimal string, got {v!r}")
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise PriceCorrectionError(f"{where}: not a decimal: {v!r}") from None
    if not d.is_finite() or d <= 0:
        raise PriceCorrectionError(f"{where} must be finite and > 0, got {v!r}")
    return d


def _values(raw: Any, where: str, *, official: bool) -> Mapping[str, Decimal]:
    _keys(raw, set(FIELDS), where)
    out = {f: _decimal(raw[f], f"{where}.{f}") for f in FIELDS}
    if out["volume"] != out["volume"].to_integral_value():
        raise PriceCorrectionError(f"{where}.volume must be a whole number of shares")
    if official:
        for f in PRICE_FIELDS:
            if out[f] != out[f].quantize(Decimal("0.01")):
                raise PriceCorrectionError(f"{where}.{f} must have at most two decimals (official paisa price)")
    return MappingProxyType(out)


def load_price_corrections(path: Path | str) -> PriceCorrections:
    """Strictly load the correction config. No defaults; unknown, missing or duplicate keys are errors."""
    p = Path(path)
    if not p.is_file():
        raise PriceCorrectionError(f"correction config not found: {p}")
    try:
        raw = yaml.load(p.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except (yaml.YAMLError, ConfigError) as exc:          # ConfigError: duplicate mapping key (project loader)
        raise PriceCorrectionError(f"{p.name}: invalid YAML: {exc}") from None
    _keys(raw, _TOP, p.name)
    if type(raw["schema_version"]) is not int or raw["schema_version"] != SCHEMA_VERSION:
        raise PriceCorrectionError(f"{p.name}: schema_version must be {SCHEMA_VERSION}")
    decision = _text(raw["decision"], f"{p.name}: decision")
    if not re.fullmatch(r"D\d+", decision):
        raise PriceCorrectionError(f"{p.name}: decision must look like 'D56', got {decision!r}")
    approved_by = _text(raw["approved_by"], f"{p.name}: approved_by")
    if type(raw["approved_on"]) is not date:
        raise PriceCorrectionError(f"{p.name}: approved_on must be a date")
    items = raw["corrections"]
    if not isinstance(items, list) or not items:
        raise PriceCorrectionError(f"{p.name}: corrections must be a non-empty list")
    entries, seen = [], set()
    for i, e in enumerate(items):
        where = f"{p.name}: corrections[{i}]"
        _keys(e, _ENTRY, where)
        if type(e["session"]) is not date:
            raise PriceCorrectionError(f"{where}.session must be a date")
        key = (_text(e["ticker"], f"{where}.ticker"), e["session"])
        if key in seen:
            raise PriceCorrectionError(f"{where}: duplicate correction for {key}")
        seen.add(key)
        _keys(e["source"], _SOURCE, f"{where}.source")
        s = e["source"]
        entries.append(PriceCorrection(
            key[0], _text(e["isin"], f"{where}.isin"), e["session"], _rel_path(s["file"], f"{where}.source.file"),
            _sha(s["sha256"], f"{where}.source.sha256"), _rel_path(s["manifest"], f"{where}.source.manifest"),
            _sha(s["manifest_sha256"], f"{where}.source.manifest_sha256"),
            _values(e["official"], f"{where}.official", official=True),
            _values(e["expected_original"], f"{where}.expected_original", official=False)))
    return PriceCorrections(p, file_sha256(p), decision, approved_by, raw["approved_on"], tuple(entries))


# ---------------------------------------------------------------- evidence verification

def _official_row(data: bytes, e: PriceCorrection) -> dict[str, str]:
    if not data.startswith(b"PK\x03\x04"):
        raise PriceCorrectionError(f"{e.source_file}: not a ZIP archive")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        members = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(members) != 1:
            raise PriceCorrectionError(f"{e.source_file}: expected one CSV member, found {members}")
        text = zf.read(members[0]).decode("utf-8-sig")
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as exc:
        raise PriceCorrectionError(f"{e.source_file}: unreadable ZIP/CSV: {exc}") from None
    reader = csv.DictReader(io.StringIO(text))
    need = {"TradDt", "ISIN", "SctySrs", *UDIFF_COLUMNS.values()}
    if not need <= set(reader.fieldnames or []):
        raise PriceCorrectionError(f"{e.source_file}: not a UDiFF bhavcopy (missing {sorted(need - set(reader.fieldnames or []))})")
    rows = list(reader)
    dates = {(r.get("TradDt") or "").strip() for r in rows}
    if dates != {e.session.isoformat()}:
        raise PriceCorrectionError(f"{e.source_file}: trade dates {sorted(dates)[:3]} != {e.session}")
    eq = [r for r in rows if (r.get("ISIN") or "").strip() == e.isin and (r.get("SctySrs") or "").strip() == "EQ"]
    if len(eq) != 1:
        raise PriceCorrectionError(f"{e.source_file}: {len(eq)} EQ rows for ISIN {e.isin} (need exactly 1)")
    return eq[0]


def verify_sources(corrections: PriceCorrections, root: Path, calendar: TradingCalendar) -> list[dict]:
    """Verify every correction against its hash-bound official file and D44 manifest; returns check records."""
    checks = []
    for e in corrections.entries:
        if not calendar.is_session(e.session):
            raise PriceCorrectionError(f"{e.ticker} {e.session}: not a D35 calendar session")
        mp = root / e.manifest
        if not mp.is_file() or file_sha256(mp) != e.manifest_sha256:
            raise PriceCorrectionError(f"{e.manifest}: missing or SHA-256 differs from the correction config")
        try:
            man = json.loads(mp.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise PriceCorrectionError(f"{e.manifest}: unreadable: {exc}") from None
        recs = [f for f in man.get("files", []) if isinstance(f, dict) and f.get("path") == e.source_file]
        if len(recs) != 1:
            raise PriceCorrectionError(f"{e.manifest}: {len(recs)} records for {e.source_file} (need exactly 1)")
        r = recs[0]
        if r.get("sha256") != e.source_sha256 or r.get("date") != e.session.isoformat() \
                or r.get("status") not in ("fetched", "reused") or not (r.get("validation") or {}).get("ok"):
            raise PriceCorrectionError(f"{e.manifest}: record for {e.source_file} does not confirm a validated file "
                                       f"with SHA-256 {e.source_sha256[:12]}… for {e.session}")
        zp = root / e.source_file
        if not zp.is_file():
            raise PriceCorrectionError(f"{e.source_file}: source ZIP missing")
        data = zp.read_bytes()
        if file_sha256(zp) != e.source_sha256:
            raise PriceCorrectionError(f"{e.source_file}: SHA-256 differs from the correction config")
        row = _official_row(data, e)
        for f, col in UDIFF_COLUMNS.items():
            v = Decimal(row[col].strip())
            if v != e.official[f]:
                raise PriceCorrectionError(f"{e.ticker} {e.session} {f}: configured {e.official[f]} != official {v}")
        checks.append({"ticker": e.ticker, "isin": e.isin, "session": e.session.isoformat(), "file": e.source_file,
                       "sha256": e.source_sha256, "manifest": e.manifest, "manifest_sha256": e.manifest_sha256,
                       "symbol": row.get("TckrSymb", "").strip(), "official_matches_config": True})
    return checks


# ---------------------------------------------------------------- application

def _exact(x: float) -> Decimal:
    return Decimal(repr(float(x)))


def apply_price_corrections(series: pd.DataFrame, ticker: str,
                            corrections: PriceCorrections) -> tuple[pd.DataFrame, list[dict]]:
    """Return (corrected copy, cell records). Unchanged input (and no records) if ``ticker`` has no correction."""
    entries = corrections.for_ticker(ticker)
    if not entries:
        return series, []
    out = series.copy()
    records = []
    for e in entries:
        d = e.session
        if d not in out.index:
            raise PriceCorrectionError(f"{ticker} {d}: session not in the built series")
        if not bool(out.at[d, "verified"]):
            raise PriceCorrectionError(f"{ticker} {d}: row is not verified; D56 corrects verified rows only")
        g, F = float(out.at[d, "level_g"]), float(out.at[d, "factor_F"])
        if g != 1.0:
            raise PriceCorrectionError(f"{ticker} {d}: level_g = {g!r}; corrections are defined only where level_g == 1")
        if not math.isfinite(F) or F <= 0:
            raise PriceCorrectionError(f"{ticker} {d}: invalid factor_F {F!r}")
        for f in FIELDS:
            ec, sc = f"exec_{f}", f"signal_{f}"
            orig_e, orig_s = float(out.at[d, ec]), float(out.at[d, sc])
            if _exact(orig_e) != e.expected_original[f]:
                raise PriceCorrectionError(f"{ticker} {d} {ec}: stored {orig_e!r} != expected_original "
                                           f"{e.expected_original[f]} (upstream data changed)")
            implied = orig_e / F if f != "volume" else orig_e * F       # existing signal convention (g == 1)
            if not math.isclose(orig_s, implied, rel_tol=1e-12, abs_tol=0.0):
                raise PriceCorrectionError(f"{ticker} {d} {sc}: stored {orig_s!r} inconsistent with {ec} and F={F!r}")
            new_e = float(e.official[f])
            new_s = new_e / F if f != "volume" else new_e * F
            out.at[d, ec], out.at[d, sc] = new_e, new_s
            records.append({"ticker": ticker, "isin": e.isin, "session": d.isoformat(), "column": ec,
                            "original": repr(orig_e), "replacement": repr(new_e)})
            records.append({"ticker": ticker, "isin": e.isin, "session": d.isoformat(), "column": sc,
                            "original": repr(orig_s), "replacement": repr(new_s)})
    return out, records
