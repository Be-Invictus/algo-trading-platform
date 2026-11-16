"""D56 correction overlay: strict loading, evidence verification and application (synthetic data; no network)."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.data.calendar import TradingCalendar
from atrp.data.price_corrections import (PriceCorrectionError, apply_price_corrections, load_price_corrections,
                                         verify_sources)

ISIN, T = "INE000X01011", "XYZ.NS"
D1, D2 = date(2024, 7, 18), date(2024, 7, 19)
HDR = ("TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,FininstrmActlXpryDt,StrkPric,"
       "OptnTp,FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,"
       "ChngInOpnIntrst,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty,Rmks,Rsvd1,Rsvd2,Rsvd3,Rsvd4\n")
OFFICIAL = {D1: ("1175.00", "1194.60", "1170.00", "1193.40", "2559563"),
            D2: ("1200.00", "1200.10", "1183.00", "1188.00", "1385064")}
STORED = {D1: (1160.574462890625, 1179.933837890625, 1155.6358642578125, 1178.74853515625, 2591377.0),
          D2: (1185.2674560546875, 1185.3663330078125, 1168.4761962890625, 1173.414794921875, 1402279.0)}
FIELDS = ("open", "high", "low", "close", "volume")


def _cal() -> TradingCalendar:
    s, e = date(2024, 7, 1), date(2024, 7, 31)
    days = [s + timedelta(n) for n in range((e - s).days + 1) if (s + timedelta(n)).weekday() < 5]
    return TradingCalendar(days, (), start=s, end=e)


def _zip(d: date, *, trad=None, rows=1, isin=ISIN, override=None) -> bytes:
    o = list(override or OFFICIAL[d])
    line = (f"{trad or d},{d},CM,NSE,STK,1,{isin},XYZ,EQ,,,,,X,{o[0]},{o[1]},{o[2]},{o[3]},1,1,,1,,,{o[4]},1,1,F1,1,,,,,\n")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo(f"BhavCopy_{d:%Y%m%d}.csv", date_time=(2024, 7, 1, 0, 0, 0)), HDR + line * rows)
    return buf.getvalue()


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _root(tmp: Path, zips: dict[date, bytes] | None = None, *, manifest_patch=None) -> tuple[Path, dict]:
    zips = zips or {d: _zip(d) for d in OFFICIAL}
    files, entries = [], []
    for d, b in zips.items():
        rel = f"data/raw/bhavcopy/{d:%Y%m%d}/BhavCopy_{d:%Y%m%d}.zip"
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp / rel).write_bytes(b)
        files.append({"date": d.isoformat(), "status": "fetched", "path": rel, "sha256": _sha(b),
                      "validation": {"ok": True}})
    man = {"files": files}
    if manifest_patch:
        manifest_patch(man)
    mrel = "data/manifests/d44_test.json"
    (tmp / mrel).parent.mkdir(parents=True, exist_ok=True)
    (tmp / mrel).write_text(json.dumps(man), encoding="utf-8")
    msha = _sha((tmp / mrel).read_bytes())
    for d, b in zips.items():
        o = OFFICIAL[d]
        entries.append({"ticker": T, "isin": ISIN, "session": d,
                        "source": {"file": f"data/raw/bhavcopy/{d:%Y%m%d}/BhavCopy_{d:%Y%m%d}.zip", "sha256": _sha(b),
                                   "manifest": mrel, "manifest_sha256": msha},
                        "official": dict(zip(FIELDS, o)),
                        "expected_original": dict(zip(FIELDS, (repr(v) if f != "volume" else str(int(v))
                                                               for f, v in zip(FIELDS, STORED[d]))))})
    cfg = {"schema_version": 1, "decision": "D56", "approved_by": "student", "approved_on": date(2026, 11, 16),
           "corrections": entries}
    return tmp, cfg


def _write(tmp: Path, cfg: dict) -> Path:
    p = tmp / "config" / "price_corrections.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return p


def _series(*, g=1.0, F=1.0, verified=True) -> pd.DataFrame:
    idx = pd.Index([date(2024, 7, 16), D1, D2, date(2024, 7, 22)], dtype=object, name="session_date")
    df = pd.DataFrame(index=idx)
    for i, f in enumerate(FIELDS):
        vals = [1000.0 + i, STORED[D1][i], STORED[D2][i], 2000.0 + i]
        df[f"exec_{f}"] = vals
        df[f"signal_{f}"] = [v / F if f != "volume" else v * F for v in vals]
    df["factor_F"], df["level_g"], df["verified"] = F, g, verified
    df["stock_return"] = np.nan
    return df


# ---------------------------------------------------------------- loading

def test_load_valid(tmp_path):
    root, cfg = _root(tmp_path)
    pc = load_price_corrections(_write(root, cfg))
    assert pc.decision == "D56" and len(pc.entries) == 2
    assert pc.entries[0].official["close"] == Decimal("1193.40")
    assert pc.for_ticker("OTHER.NS") == ()


@pytest.mark.parametrize("mutate,msg", [
    (lambda c: c.update(extra=1), "unknown key"),
    (lambda c: c.pop("decision"), "missing key"),
    (lambda c: c.update(schema_version=2), "schema_version"),
    (lambda c: c.update(corrections=[]), "non-empty"),
    (lambda c: c["corrections"].append(dict(c["corrections"][0])), "duplicate correction"),
    (lambda c: c["corrections"][0]["official"].update(close=1193.40), "quoted decimal"),
    (lambda c: c["corrections"][0]["official"].update(close="1193.405"), "two decimals"),
    (lambda c: c["corrections"][0]["official"].update(volume="2559563.5"), "whole number"),
    (lambda c: c["corrections"][0]["official"].update(open="-1"), "> 0"),
    (lambda c: c["corrections"][0]["official"].pop("low"), "missing key"),
    (lambda c: c["corrections"][0]["source"].update(sha256="ABC"), "SHA-256"),
    (lambda c: c["corrections"][0]["source"].update(file="C:/abs/x.zip"), "project-relative"),
    (lambda c: c["corrections"][0]["source"].update(file="../x.zip"), "project-relative"),
    (lambda c: c["corrections"][0].update(session="2024-07-18"), "must be a date"),
])
def test_load_rejects_malformed(tmp_path, mutate, msg):
    root, cfg = _root(tmp_path)
    mutate(cfg)
    with pytest.raises(PriceCorrectionError, match=msg):
        load_price_corrections(_write(root, cfg))


def test_load_rejects_duplicate_yaml_keys(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("schema_version: 1\nschema_version: 1\n", encoding="utf-8")
    with pytest.raises(PriceCorrectionError, match="invalid YAML"):
        load_price_corrections(p)


# ---------------------------------------------------------------- evidence verification

def test_verify_sources_ok(tmp_path):
    root, cfg = _root(tmp_path)
    checks = verify_sources(load_price_corrections(_write(root, cfg)), root, _cal())
    assert [c["session"] for c in checks] == ["2024-07-18", "2024-07-19"]


@pytest.mark.parametrize("case,msg", [
    ("missing_zip", "source ZIP missing"),
    ("zip_tampered", "SHA-256 differs"),
    ("manifest_tampered", "manifest|SHA-256 differs"),
    ("wrong_date", "trade dates"),
    ("no_isin_row", "0 EQ rows"),
    ("two_rows", "2 EQ rows"),
    ("value_differs", "configured"),
    ("not_session", "not a D35 calendar session"),
    ("manifest_unvalidated", "does not confirm"),
    ("not_zip", "not a ZIP"),
])
def test_verify_sources_fails_closed(tmp_path, case, msg):
    zips = {d: _zip(d) for d in OFFICIAL}
    patch = None
    if case == "wrong_date":
        zips[D1] = _zip(D1, trad=date(2024, 7, 17))
    elif case == "no_isin_row":
        zips[D1] = _zip(D1, isin="INE999Z01011")
    elif case == "two_rows":
        zips[D1] = _zip(D1, rows=2)
    elif case == "value_differs":
        zips[D1] = _zip(D1, override=("1175.00", "1194.60", "1170.00", "1193.45", "2559563"))
    elif case == "not_zip":
        zips[D1] = b"<html>no</html>"
    elif case == "manifest_unvalidated":
        patch = lambda m: m["files"][0]["validation"].update(ok=False)       # noqa: E731
    root, cfg = _root(tmp_path, zips, manifest_patch=patch)
    if case == "value_differs":            # config keeps the true official value; the file disagrees
        pass
    pc = load_price_corrections(_write(root, cfg))
    cal = _cal()
    if case == "missing_zip":
        (root / cfg["corrections"][0]["source"]["file"]).unlink()
    elif case == "zip_tampered":
        (root / cfg["corrections"][0]["source"]["file"]).write_bytes(_zip(D1, override=OFFICIAL[D2]))
    elif case == "manifest_tampered":
        (root / "data/manifests/d44_test.json").write_text("{}", encoding="utf-8")
    elif case == "not_session":
        cal = TradingCalendar([d for d in _cal().sessions(date(2024, 7, 1), date(2024, 7, 31)) if d != D1], (),
                              start=date(2024, 7, 1), end=date(2024, 7, 31))
    with pytest.raises(PriceCorrectionError, match=msg):
        verify_sources(pc, root, cal)


# ---------------------------------------------------------------- application

def test_apply_sets_exactly_ten_cells_per_session(tmp_path):
    root, cfg = _root(tmp_path)
    pc = load_price_corrections(_write(root, cfg))
    before = _series()
    after, recs = apply_price_corrections(before, T, pc)
    assert len(recs) == 20
    for d in (D1, D2):
        for f, v in zip(FIELDS, OFFICIAL[d]):
            assert after.at[d, f"exec_{f}"] == float(v) and after.at[d, f"signal_{f}"] == float(v)
            assert Decimal(repr(float(after.at[d, f"exec_{f}"]))) == Decimal(v)
    untouched = [date(2024, 7, 16), date(2024, 7, 22)]
    pd.testing.assert_frame_equal(after.loc[untouched], before.loc[untouched])
    assert before.at[D1, "exec_close"] == STORED[D1][3]                     # input not mutated
    assert {r["column"] for r in recs} == {f"{k}_{f}" for k in ("exec", "signal") for f in FIELDS}


def test_apply_signal_convention_with_factor(tmp_path):
    root, cfg = _root(tmp_path)
    pc = load_price_corrections(_write(root, cfg))
    after, _ = apply_price_corrections(_series(F=2.0), T, pc)
    assert after.at[D1, "signal_close"] == 1193.40 / 2.0                    # official / F
    assert after.at[D1, "signal_volume"] == 2559563.0 * 2.0                 # official qty x F
    assert after.at[D1, "exec_close"] == 1193.40


def test_apply_no_entry_returns_input_unchanged(tmp_path):
    root, cfg = _root(tmp_path)
    s = _series()
    out, recs = apply_price_corrections(s, "OTHER.NS", load_price_corrections(_write(root, cfg)))
    assert out is s and recs == []


@pytest.mark.parametrize("kind,msg", [("g", "level_g"), ("unverified", "not verified"), ("orig", "expected_original"),
                                      ("missing", "not in the built series"), ("signal", "inconsistent")])
def test_apply_fails_closed(tmp_path, kind, msg):
    root, cfg = _root(tmp_path)
    pc = load_price_corrections(_write(root, cfg))
    s = _series(g=1.0124297 if kind == "g" else 1.0, verified=kind != "unverified")
    if kind == "orig":
        s.at[D1, "exec_open"] = 1160.58
    elif kind == "missing":
        s = s.drop(index=D2)
    elif kind == "signal":
        s.at[D1, "signal_high"] = 1.0
    with pytest.raises(PriceCorrectionError, match=msg):
        apply_price_corrections(s, T, pc)


def test_apply_is_deterministic(tmp_path):
    root, cfg = _root(tmp_path)
    pc = load_price_corrections(_write(root, cfg))
    a, ra = apply_price_corrections(_series(), T, pc)
    b, rb = apply_price_corrections(_series(), T, pc)
    pd.testing.assert_frame_equal(a, b)
    assert ra == rb
