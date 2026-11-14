"""S3: primary regime labels and the index-only regime distribution (PLANNING §6.5; no strategy results).

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\regime_distribution.py

Input: the current SHA-256-verified ^NSEI download (read only). Sessions: D35 TradingCalendar only — rows on
non-session dates are dropped (D44 M3-5) and listed; sessions without a close stay missing and get no label.
One RegimeClassifier run (config/regimes.yaml); the labels are written once and reused everywhere (CLAUDE.md).
Outputs (new files; Parquet and manifest exclusive-create, never overwritten):
  data/processed/regimes/regimes_primary_<stamp>IST.parquet
  data/manifests/regimes_primary_<stamp>IST.json
  docs/regime_distribution.md                        (generated report)
  docs/report_evidence/regime_timeline_primary.png   (generated chart)
No network.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from atrp.analytics.regimes import (BEAR, BULL, LABELS, SIDEWAYS, RegimeClassifier, distribution,  # noqa: E402
                                    episodes, load_regimes_config)
from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings  # noqa: E402
from atrp.data import db  # noqa: E402
from atrp.data.cache import read_download, write_parquet_exclusive  # noqa: E402
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions  # noqa: E402
from atrp.data.constituents import ist_now  # noqa: E402

RECON = PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"
REPORT = PROJECT_ROOT / "docs" / "regime_distribution.md"
CHART = PROJECT_ROOT / "docs" / "report_evidence" / "regime_timeline_primary.png"
COLORS = {BULL: "#2e7d32", SIDEWAYS: "#9e9e9e", BEAR: "#c62828"}


def _git() -> dict:
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=PROJECT_ROOT).stdout.strip()
    return {"commit": run("rev-parse", "HEAD"), "dirty_worktree": bool(run("status", "--porcelain"))}


def _rel(p) -> str:
    return p.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()


def main() -> int:
    s = load_settings()
    cfg = load_regimes_config()
    if cfg.index != s.universe.benchmark:
        print(f"REFUSED: regimes index {cfg.index} != settings benchmark {s.universe.benchmark}", file=sys.stderr)
        return 1
    stamp = ist_now().strftime("%Y%m%dT%H%M%S")
    conn = db.connect(s.paths.metadata_db)
    try:
        row = conn.execute("SELECT v.*, i.yahoo_ticker FROM v_current_download v JOIN instrument i USING (instrument_id)"
                           " WHERE i.yahoo_ticker = ?", (cfg.index,)).fetchone()
        raw = read_download(row, PROJECT_ROOT)                     # SHA-256 verified
    finally:
        conn.close()
    end = date.fromisoformat(row["requested_end"])
    start = s.study_period.warmup_start
    base, xver = xbom_sessions(start, end)
    cal = TradingCalendar(base, load_reconciliation(RECON), start=start, end=end)
    sessions = cal.sessions(start, end)

    idx = [d.date() if hasattr(d, "date") else d for d in raw.index]
    close_all = pd.Series(raw[cfg.price_input].to_numpy(dtype="float64"), index=idx)
    session_set = set(sessions)
    dropped = sorted(d for d in close_all.index if d not in session_set)
    close = close_all.reindex(sessions)                              # sessions only; missing stays NaN
    missing = [d for d in sessions if np.isnan(close[d])]

    clf = RegimeClassifier(cfg.primary)
    feats = clf.features(close)
    labels = clf.classify(close)
    window = labels[[d >= cfg.label_start for d in labels.index]]
    unlabelled_in_window = [d for d, v in window.items() if v is None]
    if any(d not in missing for d in unlabelled_in_window):
        print("REFUSED: a session in the label window is unlabelled although its close exists (warm-up too short)",
              file=sys.stderr)
        return 1
    dist = distribution(window)
    ep = episodes(window)

    out = pd.DataFrame({"session_date": pd.to_datetime(list(labels.index)), "close": feats["close"].to_numpy(),
                        "trailing_return": feats["trailing_return"].to_numpy(), "ma": feats["ma"].to_numpy(),
                        "regime": labels.to_numpy(dtype=object)})

    # chart first (a chart failure must not leave a labels file without its manifest)
    CHART.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 4))
    wclose = close[[d >= cfg.label_start for d in close.index]]
    ax.plot(pd.to_datetime(list(wclose.index)), wclose.to_numpy(), color="black", lw=0.8, label=f"{cfg.index} close")
    for _, e in ep.iterrows():
        ax.axvspan(pd.Timestamp(e["start"]), pd.Timestamp(e["end"]) + pd.Timedelta(days=1), color=COLORS[e["regime"]],
                   alpha=0.25, lw=0)
    handles = ax.get_legend_handles_labels()[0] + [Patch(color=COLORS[r], alpha=0.25, label=r) for r in LABELS]
    ax.set_title(f"Primary regimes ({cfg.index}; R{cfg.primary.return_window} ±{cfg.primary.bull_return_above:.0%}, "
                 f"MA{cfg.primary.ma_window}; trailing, unsmoothed)")
    ax.legend(handles=handles, loc="upper left", fontsize=8)
    fig.tight_layout()
    fig.savefig(CHART, dpi=120)
    plt.close(fig)

    pdir = s.paths.processed_dir / "regimes"
    pdir.mkdir(parents=True, exist_ok=True)
    ppath = pdir / f"regimes_primary_{stamp}IST.parquet"
    psha = write_parquet_exclusive(out, ppath)

    lengths = ep["sessions"]
    manifest = {
        "dataset_id": f"regimes_primary_{stamp}IST", "created_at": ist_now().isoformat(timespec="seconds"),
        "git": _git(), "purpose": "S3 primary regime labels (index only; no strategy results)",
        "config": {"path": _rel(cfg.path), "sha256": cfg.sha256, "rule": cfg.primary.__dict__,
                   "missing_close": cfg.missing_close, "label_start": cfg.label_start.isoformat()},
        "input": {"ticker": cfg.index, "download_id": row["download_id"], "path": row["parquet_path"],
                  "sha256": row["content_sha256"], "column": cfg.price_input, "requested_end": row["requested_end"]},
        "calendar": {"source": f"exchange_calendars XBOM {xver} + config/calendar_reconciliation.yaml",
                     "reconciliation_sha256": file_sha256(RECON), "start": start.isoformat(), "end": end.isoformat(),
                     "sessions": len(sessions)},
        "non_session_rows_dropped": [d.isoformat() for d in dropped],
        "sessions_missing_close": [d.isoformat() for d in missing],
        "label_window": {"start": cfg.label_start.isoformat(), "end": end.isoformat(), "sessions": len(window),
                         "labelled": int(window.notna().sum()),
                         "unlabelled_missing_close": [d.isoformat() for d in unlabelled_in_window]},
        "distribution": dist.to_dict(orient="records"),
        "episode_length_quantiles": {q: float(lengths.quantile(q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)},
        "outputs": [{"path": _rel(ppath), "sha256": psha, "rows": len(out)},
                    {"path": _rel(REPORT)}, {"path": _rel(CHART), "sha256": file_sha256(CHART)}],
    }
    mpath = s.paths.manifests_dir / f"regimes_primary_{stamp}IST.json"
    with open(mpath, "x", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1, default=str)

    # report
    lines = [
        "# Primary regime distribution — ^NSEI (index only)", "",
        f"_Generated by `scripts/regime_distribution.py` on {manifest['created_at']} (git {manifest['git']['commit'][:7]}"
        f"{', dirty worktree' if manifest['git']['dirty_worktree'] else ''}). Do not edit by hand; re-run the script._", "",
        "Rule (`config/regimes.yaml`, PLANNING §6.5, D16): **bull** if R126 > +10% and close > MA200; **bear** if "
        "R126 < −10% and close < MA200; **sideways** otherwise. Trailing and unsmoothed; strict comparisons. "
        "No strategy results exist; this describes the index only.", "",
        "## Inputs", "",
        f"- `^NSEI` download {row['download_id']}: `{row['parquet_path']}` (SHA-256 `{row['content_sha256'][:16]}…`), "
        f"column `{cfg.price_input}`, data to {row['requested_end']}.",
        f"- Calendar: XBOM {xver} + reconciliation; {len(sessions)} sessions {start} – {end}.",
        f"- Rows on non-session dates dropped ({len(dropped)}): {', '.join(d.isoformat() for d in dropped) or 'none'}.",
        f"- Sessions with no index close ({len(missing)}; no label, never filled): "
        f"{', '.join(d.isoformat() for d in missing) or 'none'}.",
        f"- Labels: `{_rel(ppath)}`; manifest `{_rel(mpath)}`.", "",
        f"## Distribution, {cfg.label_start} – {end} ({len(window)} sessions; {int(window.notna().sum())} labelled; "
        f"{len(unlabelled_in_window)} unlabelled because the close is missing)", "",
        "| Regime | Sessions | Share of labelled | Episodes | Median episode (sessions) | Min | Max | Episodes < 20 sessions |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for _, d in dist.iterrows():
        lines.append(f"| {d['regime']} | {d['sessions']} | {d['share']:.1%} | {d['episodes']} | "
                     f"{d['median_episode_sessions']:.1f} | {d['min_episode_sessions']} | {d['max_episode_sessions']} | "
                     f"{d['episodes_under_20_sessions']} |")
    q = manifest["episode_length_quantiles"]
    lines += ["", f"All episodes: {len(ep)}; length quantiles (sessions) p10 {q[0.1]:.0f}, p25 {q[0.25]:.0f}, "
              f"median {q[0.5]:.0f}, p75 {q[0.75]:.0f}, p90 {q[0.9]:.0f}. An unlabelled session (missing close) ends "
              "an episode; it is never bridged. Short, flickering episodes are reported as a fact and are not smoothed "
              "(the retrospective smoothing R2 is a separately labelled Should-have robustness analysis).", "",
              f"![Primary regime timeline]({_rel(CHART).replace('docs/', '')})", ""]
    REPORT.write_text("\n".join(lines), encoding="utf-8")

    print(f"sessions {len(sessions)} ({start}..{end}); non-session rows dropped {len(dropped)}; missing closes {len(missing)}")
    print(f"label window {cfg.label_start}..{end}: {len(window)} sessions, labelled {int(window.notna().sum())}, "
          f"unlabelled (missing close) {len(unlabelled_in_window)}")
    print(dist.to_string(index=False))
    print(f"episodes {len(ep)}; quantiles {q}")
    print(f"labels {_rel(ppath)} sha256 {psha}\nmanifest {_rel(mpath)}\nreport {_rel(REPORT)}\nchart {_rel(CHART)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
