"""M1g: GDELT 2.0 GKG filtered feasibility test (PLANNING §8.1) — 3 sample UTC days, no full-archive download.

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_feasibility.py fetch     # network: the 3 days' 15-minute GKG files
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_feasibility.py analyze   # offline: filter, match, measure, manifest

fetch: downloads exactly the 96 x 3 GKG files of SAMPLE_DAYS into data/raw/gdelt_feasibility/<YYYYMMDD>/ (exclusive
       create; an existing file is reused, never overwritten; resumable), records URL, size, SHA-256 and IST time.
analyze: see analyze() — writes only new files (matches Parquet + JSON manifest per PLANNING §8.2).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data.constituents import ist_now

SAMPLE_DAYS = ("2015-07-15", "2020-07-15", "2025-07-15")   # one each in 2015, 2020, 2025 (PLANNING §8.1); UTC days
BASE = "http://data.gdeltproject.org/gdeltv2"
UA = {"User-Agent": "Mozilla/5.0 (research client)"}
MAX_FILES = 3 * 96


def _git() -> dict:
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=PROJECT_ROOT).stdout.strip()
    return {"commit": run("rev-parse", "HEAD"), "dirty_worktree": bool(run("status", "--porcelain"))}


def file_urls(day: str) -> list[str]:
    t0 = datetime.fromisoformat(day)
    return [f"{BASE}/{(t0 + timedelta(minutes=15 * k)):%Y%m%d%H%M%S}.gkg.csv.zip" for k in range(96)]


def _fetch_one(url: str, dest: Path) -> dict:
    if dest.exists():
        data = dest.read_bytes()
        return {"url": url, "path": dest.relative_to(PROJECT_ROOT).as_posix(), "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(), "reused": True}
    for attempt in range(3):
        try:
            t = time.perf_counter()
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:   # noqa: S310
                data = r.read()
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(dest, "xb") as fh:
                fh.write(data)
            return {"url": url, "path": dest.relative_to(PROJECT_ROOT).as_posix(), "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(), "seconds": round(time.perf_counter() - t, 2),
                    "retrieved_at": ist_now().isoformat(), "reused": False}
        except Exception as exc:  # noqa: BLE001 — recorded; retried twice
            err = f"{type(exc).__name__}: {exc}"
    return {"url": url, "error": err}


def fetch() -> int:
    s = load_settings()
    out_dir = s.paths.raw_dir / "gdelt_feasibility"
    jobs = [(u, out_dir / d.replace("-", "") / u.rsplit("/", 1)[1]) for d in SAMPLE_DAYS for u in file_urls(d)]
    assert len(jobs) <= MAX_FILES
    t0 = time.perf_counter()
    started = ist_now().isoformat()
    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(lambda j: _fetch_one(*j), jobs))
    errors = [r for r in results if "error" in r]
    man = {"dataset_id": f"gdelt_feasibility_fetch_{ist_now():%Y%m%dT%H%M%S}IST", "source_name": "GDELT 2.0 GKG",
           "kind": "news", "started_at": started, "finished_at": ist_now().isoformat(), "git": _git(),
           "sample_days_utc": list(SAMPLE_DAYS), "files_expected": len(jobs), "files_ok": len(results) - len(errors),
           "bytes_total": sum(r.get("bytes", 0) for r in results), "wall_seconds": round(time.perf_counter() - t0, 1),
           "files": results}
    p = s.paths.manifests_dir / f"{man['dataset_id']}.json"
    with open(p, "x", encoding="utf-8") as fh:
        json.dump(man, fh, indent=1)
    print(f"files ok {man['files_ok']}/{len(jobs)}, {man['bytes_total']/1e6:.1f} MB, {man['wall_seconds']} s; "
          f"errors {len(errors)}; manifest {p}")
    return 0 if not errors else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        sys.exit(fetch())
    if cmd == "analyze":
        from gdelt_feasibility_analyze import analyze  # noqa: E402  (kept in a separate module)
        sys.exit(analyze())
    print("usage: gdelt_feasibility.py fetch|analyze")
    sys.exit(2)
