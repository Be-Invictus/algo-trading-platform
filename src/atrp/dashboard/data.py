"""Read-only, hash-verified data access for the dashboard pages (M9, Day 13).

- the D59 baseline run through :func:`atrp.agent.tools.load_baseline_run` (manifest + output hashes);
- equity curves from the run's ``equity.parquet`` after checking its SHA-256 against the run manifest;
- the latest saved M5 screener run (``data/manifests/screener_*.json`` + its CSV, hash-checked), with factual notes
  where its inputs differ from the inputs of the D59 baseline (no claim is made about the effect of the difference);
- Indian-style ₹ formatting (presentation only).

Nothing here computes a metric, a ranking or an aggregate; values are shown as saved.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from atrp.agent.tools import BaselineRun, ResultIntegrityError, find_baseline_run, load_baseline_run
from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.common.formatting import inr

SCREENER_COLUMNS = ("rank", "status", "ticker", "d41_eligible", "d41_note", "strategies_long", "ma_50_200", "rsi_14",
                    "bollinger_20_2", "ma_trend_strength", "signal_close", "sma_50", "sma_200", "wilder_rsi_14",
                    "unranked_reason", "as_of_session", "data_status")


class DashboardDataError(RuntimeError):
    """A saved artifact is missing or fails its integrity check; the page must say so, never substitute data."""


def baseline_run(root: Path | None = None) -> BaselineRun:
    root = root or PROJECT_ROOT
    return load_baseline_run(find_baseline_run(root / "results"), root)


def equity_curve(run: BaselineRun, ticker: str, strategy: str) -> pd.DataFrame:
    """Saved equity path of one independent run (hash-checked file; rows as saved)."""
    path = run.run_dir / "equity.parquet"
    expected = (run.manifest["outputs"].get("equity.parquet") or {}).get("sha256")
    if not path.is_file() or not expected:
        raise DashboardDataError("equity.parquet missing or not hash-bound in the run manifest")
    if file_sha256(path) != expected:
        raise DashboardDataError("equity.parquet SHA-256 differs from the run manifest")
    df = pd.read_parquet(path, filters=[("ticker", "==", ticker), ("strategy", "==", strategy)],
                         columns=["session_date", "equity", "shares", "executed_target"])
    return df.sort_values("session_date").reset_index(drop=True)


@dataclass(frozen=True)
class ScreenerRun:
    dataset_id: str
    manifest: dict[str, Any]
    manifest_path: str
    table: pd.DataFrame
    notes: tuple[str, ...] = field(default_factory=tuple)


def latest_screener(run: BaselineRun | None = None, root: Path | None = None) -> ScreenerRun:
    """The newest saved screener run whose manifest carries the accepted output labels (``data_status``)."""
    root = root or PROJECT_ROOT
    cands = sorted((root / "data" / "manifests").glob("screener_*.json"), reverse=True)
    for mp in cands:
        man = json.loads(mp.read_text(encoding="utf-8"))
        if "data_status" in man:
            break
    else:
        raise DashboardDataError("no saved screener run with the accepted output labels")
    out = man.get("output") or {}
    csv = root / str(out.get("path", ""))
    if not csv.is_file() or not out.get("sha256"):
        raise DashboardDataError(f"screener output missing for {man['dataset_id']}")
    if file_sha256(csv) != out["sha256"]:
        raise DashboardDataError(f"screener CSV SHA-256 differs from {mp.name}")
    table = pd.read_csv(csv, dtype={"ticker": str, "d41_note": str, "unranked_reason": str})
    if len(table) != out.get("rows"):
        raise DashboardDataError("screener row count differs from its manifest")
    notes: list[str] = []
    if run is not None:
        used = (man.get("provenance_chain") or {}).get("execution_manifest", {}).get("path")
        base = (run.manifest.get("data_sha256") or {}).get("execution_manifest", {}).get("path")
        if used and base and used != base:
            notes.append(f"This screener run was computed on execution build `{used}`; the D59 baseline uses the "
                         f"later build `{base}`. The screener has not been re-run on the later build.")
    elig = (man.get("provenance_chain") or {}).get("d41_eligibility") or {}
    cur = root / "config" / "d41_eligibility.yaml"
    if elig.get("sha256") and cur.is_file() and file_sha256(cur) != elig["sha256"]:
        notes.append("The screener's D41 eligibility file hash differs from the current `config/d41_eligibility.yaml` "
                     "(the current file was regenerated afterwards).")
    return ScreenerRun(man["dataset_id"], man, mp.relative_to(root).as_posix(), table, tuple(notes))


__all__ = ["DashboardDataError", "ResultIntegrityError", "ScreenerRun", "SCREENER_COLUMNS", "baseline_run",
           "equity_curve", "inr", "latest_screener"]
