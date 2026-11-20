"""GenAI 3 evidence folder ``results/agent_eval/<eval_id>/`` (owner decision 2026-11-20): write once, verify on read.

Files: ``report.md``, ``report.json``, ``evaluation.json``, ``evaluation.csv``, ``negative_controls.json``,
``metrics.json`` and ``manifest.json`` (SHA-256 of every other file, git commit and worktree state, baseline run and
hashes, fixture hashes, versions, MOCK label). A folder is never overwritten; the dashboard reads a folder only after
its hashes verify.
"""
from __future__ import annotations

import json
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from atrp.common.config import PROJECT_ROOT, file_sha256

IST = ZoneInfo("Asia/Kolkata")
OUTPUTS = ("report.md", "report.json", "evaluation.json", "evaluation.csv", "negative_controls.json", "metrics.json")


class EvidenceError(RuntimeError):
    """An evidence folder exists already, is incomplete, or fails its hash check."""


def _git(*args: str, root: Path) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True,
                          encoding="utf-8").stdout.strip()


def git_state(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    try:
        return {"commit": _git("rev-parse", "HEAD", root=root),
                "dirty_worktree": bool(_git("status", "--porcelain", root=root))}
    except (OSError, subprocess.CalledProcessError) as e:
        return {"commit": None, "dirty_worktree": None, "error": type(e).__name__}


def new_eval_id(now: datetime | None = None) -> str:
    now = now or datetime.now(IST)
    return f"agent_eval_{now.astimezone(IST):%Y%m%dT%H%M%S}IST"


def write_evidence(out_root: Path, eval_id: str, files: Mapping[str, str], manifest: Mapping[str, Any]) -> Path:
    """Create ``out_root/eval_id`` (must not exist) with ``files`` (name -> text) and the manifest."""
    if set(files) != set(OUTPUTS):
        raise EvidenceError(f"expected outputs {sorted(OUTPUTS)}, got {sorted(files)}")
    folder = out_root / eval_id
    out_root.mkdir(parents=True, exist_ok=True)
    try:
        folder.mkdir()
    except FileExistsError:
        raise EvidenceError(f"{folder} already exists; evidence is never overwritten") from None
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    man = {"eval_id": eval_id, **manifest,
           "outputs": {n: {"sha256": file_sha256(folder / n)} for n in OUTPUTS},
           "versions": {"python": sys.version.split()[0], "platform": platform.platform()}}
    (folder / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                                          newline="\n")
    return folder


def list_evidence(out_root: Path) -> list[Path]:
    return sorted((p for p in out_root.glob("agent_eval_*") if (p / "manifest.json").is_file()), reverse=True)


def load_evidence(folder: Path) -> dict[str, Any]:
    """Read a folder after verifying every output hash against its manifest."""
    mp = folder / "manifest.json"
    if not mp.is_file():
        raise EvidenceError(f"no manifest in {folder}")
    man = json.loads(mp.read_text(encoding="utf-8"))
    outs = man.get("outputs") or {}
    for n in OUTPUTS:
        p = folder / n
        if not p.is_file() or n not in outs:
            raise EvidenceError(f"{n} missing from {folder.name}")
        if file_sha256(p) != outs[n]["sha256"]:
            raise EvidenceError(f"{n} in {folder.name} does not match its manifest hash")
    return {"manifest": man, "report_md": (folder / "report.md").read_text(encoding="utf-8"),
            **{k: json.loads((folder / f"{k}.json").read_text(encoding="utf-8"))
               for k in ("report", "evaluation", "negative_controls", "metrics")}}
