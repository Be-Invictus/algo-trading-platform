"""Day 13: dashboard data helpers (``atrp.dashboard.data``, ``atrp.common.formatting``) on synthetic files. Offline."""
from __future__ import annotations

import json

import pandas as pd
import pytest

from atrp.common.config import file_sha256
from atrp.common.formatting import inr
from atrp.dashboard import data as D


@pytest.mark.parametrize("v, d, out", [(1_000_000, 0, "₹10,00,000"), (977899.58, 2, "₹9,77,899.58"),
                                       (2496637.31, 2, "₹24,96,637.31"), (999, 0, "₹999"), (1234.5, 2, "₹1,234.50"),
                                       (-12_000_000, 0, "-₹1,20,00,000"), (0, 2, "₹0.00")])
def test_inr_indian_grouping(v, d, out):
    assert inr(v, d) == out


def _screener(root, rows=2, tamper=False, label=True):
    (root / "data" / "manifests").mkdir(parents=True)
    (root / "data" / "processed" / "screener").mkdir(parents=True)
    (root / "config").mkdir()
    csv = root / "data" / "processed" / "screener" / "screener_x.csv"
    pd.DataFrame({"rank": [1, 2], "status": ["ranked"] * 2, "ticker": ["A.NS", "B.NS"]}).to_csv(csv, index=False)
    man = {"dataset_id": "screener_x", "label": "L", "freshness_note": "F",
           "output": {"path": "data/processed/screener/screener_x.csv", "sha256": file_sha256(csv), "rows": rows},
           "provenance_chain": {"execution_manifest": {"path": "data/manifests/d43_old.json"},
                                "d41_eligibility": {"sha256": "0" * 64}}}
    if label:
        man["data_status"] = "cached historical data, not live"
    (root / "data" / "manifests" / "screener_20991231T000000IST.json").write_text(json.dumps(man), encoding="utf-8")
    (root / "config" / "d41_eligibility.yaml").write_text("x: 1\n", encoding="utf-8")
    if tamper:
        csv.write_text("rank\n9\n", encoding="utf-8")


class _Run:
    manifest = {"data_sha256": {"execution_manifest": {"path": "data/manifests/d43_new.json"}}}


def test_latest_screener_verified_with_provenance_notes(tmp_path):
    _screener(tmp_path)
    s = D.latest_screener(_Run(), root=tmp_path)
    assert s.dataset_id == "screener_x" and len(s.table) == 2
    assert any("d43_old.json" in n and "d43_new.json" in n and "not been re-run" in n for n in s.notes)
    assert any("D41 eligibility file hash differs" in n for n in s.notes)


@pytest.mark.parametrize("kw", [{"tamper": True}, {"rows": 3}, {"label": False}])
def test_latest_screener_refuses_untrusted(tmp_path, kw):
    _screener(tmp_path, **kw)
    with pytest.raises(D.DashboardDataError):
        D.latest_screener(None, root=tmp_path)


def test_equity_curve_hash_checked(tmp_path):
    rd = tmp_path / "run"
    rd.mkdir()
    pd.DataFrame({"ticker": ["A.NS"] * 2 + ["B.NS"], "strategy": ["s"] * 3, "session_date": ["2015-01-02",
                                                                                           "2015-01-01", "2015-01-01"],
                  "equity": [2.0, 1.0, 9.0], "shares": [1, 1, 1], "executed_target": [1, 1, 1]}
                 ).to_parquet(rd / "equity.parquet")

    class R:
        run_dir = rd
        manifest = {"outputs": {"equity.parquet": {"sha256": file_sha256(rd / "equity.parquet")}}}
    eq = D.equity_curve(R, "A.NS", "s")
    assert list(eq["equity"]) == [1.0, 2.0] and list(eq["session_date"]) == ["2015-01-01", "2015-01-02"]
    R.manifest = {"outputs": {"equity.parquet": {"sha256": "0" * 64}}}
    with pytest.raises(D.DashboardDataError):
        D.equity_curve(R, "A.NS", "s")
