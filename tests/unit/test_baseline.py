"""D59 baseline helpers on synthetic data (no project data, no network): D57 start rule, buy-and-hold targets,
summary flattening through the real engine. Synthetic values check the implementation only; not results."""
from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from atrp.analytics import metrics as mt
from atrp.analytics import regime_slicing as rs
from atrp.backtest.costs import CostModel, load_cost_schedule
from atrp.backtest.engine import BacktestEngine, CorporateActions, WindowAction
from atrp.backtest.execution import ExecutionConfig
from atrp.common.config import file_sha256
from atrp.data.calendar import TradingCalendar
from atrp.experiments import baseline as bl

D = [date(2024, 1, 1) + timedelta(days=i) for i in range(400)]
S = [d for d in D if d.weekday() < 5]
CAL = TradingCalendar(S, (), start=S[0], end=S[-1])


def _sig(closes) -> pd.DataFrame:
    return pd.DataFrame({"signal_close": closes}, index=pd.Index(S[:len(closes)], dtype=object))


# ---------------------------------------------------------------- readiness (M2 loader count: valid closes only)
def test_readiness_counts_valid_closes_only():
    closes = [1.0, np.nan, 2.0, np.nan, 3.0, 4.0]
    assert bl.readiness_session(_sig(closes), 3) == S[4]            # NaN rows skipped, never filled
    assert bl.readiness_session(_sig(closes), 4) == S[5]
    assert bl.readiness_session(_sig(closes), 5) is None            # too short -> None, not a guess


def test_readiness_rejects_nonpositive_n():
    with pytest.raises(bl.BaselineError):
        bl.readiness_session(_sig([1.0]), 0)


# ---------------------------------------------------------------- D57 start rule
def test_start_is_study_start_when_ready_earlier():
    assert bl.evaluation_start(S[10], S[3], None) == (S[10], "study_start")


def test_start_equal_dates_is_study_start():
    assert bl.evaluation_start(S[10], S[10], None) == (S[10], "study_start")


def test_start_is_readiness_when_later():
    assert bl.evaluation_start(S[10], S[20], None) == (S[20], "readiness")


def test_d55_stock_starts_at_e():
    assert bl.evaluation_start(S[10], S[5], S[30]) == (S[30], "d55_clean_start")


def test_d55_before_d57_value_refused():
    with pytest.raises(bl.BaselineError, match="precedes"):
        bl.evaluation_start(S[10], S[20], S[15])


def test_no_readiness_refused():
    with pytest.raises(bl.BaselineError, match="readiness"):
        bl.evaluation_start(S[10], None, None)


# ---------------------------------------------------------------- D55 E from a hash-checked window table
def _write_manifest(tmp_path, win: pd.DataFrame, sha: str | None = None):
    p = tmp_path / "windows.parquet"
    win.to_parquet(p, index=False)
    man = tmp_path / "m.json"
    man.write_text(json.dumps({"windows": {"path": "windows.parquet", "sha256": sha or file_sha256(p)}}),
                   encoding="utf-8")
    return man


def test_d55_clean_start_is_latest_window(tmp_path):
    win = pd.DataFrame({"ticker": ["A", "A", "B"], "ex_date": [S[5], S[50], S[9]]})
    assert bl.d55_clean_starts(_write_manifest(tmp_path, win), tmp_path) == {"A": S[50], "B": S[9]}


def test_d55_window_hash_mismatch_refused(tmp_path):
    win = pd.DataFrame({"ticker": ["A"], "ex_date": [S[5]]})
    with pytest.raises(bl.BaselineError, match="SHA-256"):
        bl.d55_clean_starts(_write_manifest(tmp_path, win, sha="0" * 64), tmp_path)


# ---------------------------------------------------------------- buy-and-hold benchmark
def test_buy_and_hold_targets_all_ones_int64():
    t = bl.buy_and_hold_targets(pd.Index(S[:5], dtype=object))
    assert t.dtype == np.int64 and t.tolist() == [1] * 5 and list(t.index) == S[:5]
    with pytest.raises(bl.BaselineError):
        bl.buy_and_hold_targets(pd.Index([], dtype=object))


def _engine() -> BacktestEngine:
    cfg = ExecutionConfig("next_open", 1_000_000.0, 10.0, "standardized", 1.0, False, False)  # type: ignore[arg-type]
    return BacktestEngine(cfg, CostModel(load_cost_schedule(), cfg), CAL, regime_variant="primary")


def _prices(n: int) -> pd.DataFrame:
    o = [100.0 + i for i in range(n)]
    return pd.DataFrame({"exec_open": o, "exec_close": [x + 0.5 for x in o], "verified": [True] * n},
                        index=pd.Index(S[:n], dtype=object, name="session_date"))


def _labels(n: int) -> rs.RegimeLabels:
    vals = (["bull"] * 10 + ["bear"] * 10 + ["sideways"] * 10 + [None] * 10)[:n]
    lab = pd.Series(vals, index=pd.Index(S[:n], dtype=object), dtype=object)
    return rs.RegimeLabels(lab, "primary", S[0], "m.json", "x", "l.parquet", "y", "z")


def test_buy_and_hold_through_engine_respects_d43_window():
    n = 40
    w = WindowAction(ex_date=S[20], exit_fill=S[19], forced_decision=S[18], event_type="rights")
    tgt = bl.buy_and_hold_targets(pd.Index(S[:n], dtype=object))
    r = _engine().run(_prices(n), CorporateActions(windows=(w,), windows_sha256="w"), tgt)
    sides = list(zip(r.trades["session"], r.trades["side"]))
    assert sides == [(S[1], "buy"), (S[19], "sell"), (S[20], "buy")]        # forced exit E-1, own target re-buys at E
    assert r.own_target.tolist() == [1] * n and r.executed_target.loc[S[18]] == 0


def _runner():
    import importlib.util
    from atrp.common.config import PROJECT_ROOT
    spec = importlib.util.spec_from_file_location("run_baseline", PROJECT_ROOT / "experiments" / "run_baseline.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_full_run_refused_without_committed_preregistration(monkeypatch):
    """D59 order: dry run -> preregistration commit -> pipeline. The gate runs before any data is read."""
    mod = _runner()
    monkeypatch.setattr(mod, "_git", lambda *a, **k: "")        # simulate: preregistration not tracked
    with pytest.raises(SystemExit, match="refused: docs/preregistration.md must be committed"):
        mod.main([])


def test_runner_argument_rules():
    mod = _runner()
    with pytest.raises(SystemExit):
        mod.main(["--dry-run"])                                  # dry run needs --tickers
    with pytest.raises(SystemExit):
        mod.main(["--tickers", "INFY.NS"])                       # --tickers only with --dry-run


def test_summary_rows_flatten_whole_and_regimes():
    n = 40
    tgt = bl.buy_and_hold_targets(pd.Index(S[:n], dtype=object))
    res = _engine().run(_prices(n), CorporateActions(), tgt)
    run = mt.run_metrics(res, 0.0002, 252)
    sl = rs.regime_slice(res, _labels(n), 0.0002, 252)
    rows = bl.summary_rows("SYN", bl.BENCHMARK, res, run, sl, start=S[0], start_basis="study_start",
                           d55_affected=False, cost_provenance=load_cost_schedule().provenance())
    assert [r["cell"] for r in rows] == list(bl.CELLS)
    whole = rows[0]
    assert whole["label"] == bl.BENCHMARK_LABEL and whole["cost_scale"] == 1.0 and whole["regime_variant"] == "primary"
    assert whole["n_returns"] == n - 1 and whole["completed_cycles"] == 0 and whole["fills"] == 1
    assert whole["final_equity_inr"] == float(res.equity.iloc[-1])
    assert whole["unlabelled_return_sessions"] == sl.counts[rs.UNLABELLED] == 10
    assert {r["cell"]: r["n_returns"] for r in rows[1:]} == {k: sl.counts[k] for k in ("bull", "bear", "sideways")}
    assert rows[1]["completed_cycles"] is None and np.isnan(rows[1]["cagr"])     # whole-run metrics only on 'whole'
    assert whole["sharpe"] == run.whole.sharpe.value
    ef = bl.equity_frame("SYN", bl.BENCHMARK, res)
    assert len(ef) == n and ef["equity"].tolist() == res.equity.tolist()


# ---------------------------------------------------------------- cost provenance labels (PLANNING §6.1)
FROZEN_LABELS = ("brokerage=primary_verified;stt=secondary_only;stamp_duty=secondary_only;"
                 "exchange_txn=primary_verified;sebi_fee=secondary_only;gst=secondary_only;"
                 "dp_charge=primary_verified;slippage=modelling_assumption")


def test_cost_labels_match_frozen_schedule_a():
    """Labels come from the frozen config (hash-pinned), copied unchanged; secondary_only = schedule.unverified()."""
    sch = load_cost_schedule()
    assert sch.sha256 == "4dcc7dc3745acd2da021b3920097db903c8c7ec9adbcc2eca8ed578d7cdb4808"
    cols = bl.cost_label_columns(sch.provenance())
    assert cols["cost_provenance"] == FROZEN_LABELS
    assert cols["secondary_only_components"] == ";".join(sch.unverified()) == "stt;stamp_duty;sebi_fee;gst"


def test_cost_labels_refused_when_missing_or_unknown():
    with pytest.raises(bl.BaselineError, match="required"):
        bl.cost_label_columns({})
    with pytest.raises(bl.BaselineError, match="unknown"):
        bl.cost_label_columns({"stt": "verified_somehow"})


def test_cost_labels_on_every_summary_row_and_consistent():
    n = 40
    res = _engine().run(_prices(n), CorporateActions(), bl.buy_and_hold_targets(pd.Index(S[:n], dtype=object)))
    run, sl = mt.run_metrics(res, 0.0002, 252), rs.regime_slice(res, _labels(n), 0.0002, 252)
    sch = load_cost_schedule()
    rows = bl.summary_rows("SYN", bl.BENCHMARK, res, run, sl, start=S[0], start_basis="study_start",
                           d55_affected=False, cost_provenance=sch.provenance())
    assert len(rows) == len(bl.CELLS)
    assert {r["cost_provenance"] for r in rows} == {FROZEN_LABELS}
    assert {r["secondary_only_components"] for r in rows} == {"stt;stamp_duty;sebi_fee;gst"}
    assert {(r["cost_schedule_id"], r["cost_scale"]) for r in rows} == {(sch.schedule_id, 1.0)}
    with pytest.raises(TypeError):                                    # labels are a required argument
        bl.summary_rows("SYN", bl.BENCHMARK, res, run, sl, start=S[0], start_basis="study_start",
                        d55_affected=False)


# ---------------------------------------------------------------- frozen-preregistration gate (owner decision 2, (b))
# Every scenario runs in its own temporary Git repository (local identity, GIT_* environment removed); nothing is
# committed in the project repository, and the actual runner is never launched.
import os
import subprocess
from pathlib import Path

PREREG_REL = "docs/preregistration.md"
SYN_DRAFT = ("# Prereg\n\n"
             "> **STATUS: DRAFT FOR OWNER REVIEW (prepared 2026-11-19). NOT COMMITTED. NOT FROZEN.**\n"
             "> Draft base line one.\n> Draft base line two.\n>\n"
             "> Owner decisions on this draft (2026-11-19): (1) ... (4) ...\n\n"
             "## 16. Freeze rule and amendments\n\nAny later change is a dated amendment.\n\n### Amendments\n\n_None._\n")


def _frozen_line(day: str) -> str:
    return (f"> **STATUS: FROZEN — committed on {day}. Any subsequent change must follow the dated amendment "
            f"procedure in §16.**")


def _freeze(text: str, day: str) -> str:
    """The approved commit-2 transformation: the draft status block (status line up to the '>' separator) becomes
    the single frozen line; everything else, including the owner-decision paragraph and §16, is kept."""
    lines = text.split("\n")
    i = next(k for k, l in enumerate(lines) if "STATUS: DRAFT" in l)
    j = next(k for k in range(i + 1, len(lines)) if lines[k] == ">")
    return "\n".join(lines[:i] + [_frozen_line(day)] + lines[j:])


def _g(repo: Path, *args: str, day: str | None = None) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    if day:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{day}T10:00:00+05:30"
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _new_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _g(repo, "init", "-q")
    for k, v in (("user.name", "gate-test"), ("user.email", "gate-test@example.invalid"),
                 ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
        _g(repo, "config", k, v)
    assert Path(_g(repo, "rev-parse", "--show-toplevel")).resolve() == repo.resolve()   # isolated repository
    return repo


def _commit(repo: Path, text: str, day: str, msg: str) -> None:
    p = repo / PREREG_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))
    _g(repo, "add", PREREG_REL)
    _g(repo, "commit", "-q", "-m", msg, day=day)


def _two_commit_repo(tmp_path: Path, draft: str = SYN_DRAFT, d1: str = "2026-11-19", d2: str = "2026-11-20",
                     header_day: str | None = None) -> Path:
    repo = _new_repo(tmp_path)
    _commit(repo, draft, d1, "commit 1: draft preregistration")
    _commit(repo, _freeze(draft, header_day or d2), d2, "commit 2: freeze")
    return repo


def _refused(repo: Path, match: str) -> None:
    with pytest.raises(SystemExit, match=match):
        _runner()._prereg_gate(repo)


def test_gate_opens_after_draft_then_freeze_with_matching_date(tmp_path):        # matrix 1, 11
    repo = _two_commit_repo(tmp_path)
    out = _runner()._prereg_gate(repo)
    assert out["freeze_commit_date"] == out["header_date"] == "2026-11-20"
    assert out["freeze_commit"] == _g(repo, "rev-parse", "HEAD")
    assert out["draft_commit_parent"] == _g(repo, "rev-parse", "HEAD^")


def test_gate_closed_after_commit_1_draft_only(tmp_path):                         # matrix 2, 10
    repo = _new_repo(tmp_path)
    _commit(repo, SYN_DRAFT, "2026-11-19", "commit 1: draft")
    _refused(repo, "draft status")


def test_gate_refuses_missing_status_header(tmp_path):                            # matrix 3
    repo = _new_repo(tmp_path)
    _commit(repo, SYN_DRAFT, "2026-11-19", "draft")
    no_header = "\n".join(l for l in _freeze(SYN_DRAFT, "2026-11-20").split("\n") if "STATUS:" not in l)
    _commit(repo, no_header, "2026-11-20", "header removed")
    _refused(repo, "no single valid frozen status line")


@pytest.mark.parametrize("bad", [
    "> **STATUS: FROZEN — committed 2026-11-20.**",                                                # wording cut
    "> STATUS: FROZEN — committed on 2026-11-20. Any subsequent change must follow the dated amendment procedure "
    "in §16.",                                                                                      # no bold
    "> **STATUS: FROZEN - committed on 2026-11-20. Any subsequent change must follow the dated amendment procedure "
    "in §16.**",                                                                                    # hyphen, not dash
    "> **STATUS: FROZEN — committed on 2026-11-20. Any subsequent change must follow the dated amendment procedure "
    "in §15.**",                                                                                    # wrong section
    "> **STATUS: FROZEN — committed on 20-11-2026. Any subsequent change must follow the dated amendment procedure "
    "in §16.**",                                                                                    # date format
])
def test_gate_refuses_malformed_frozen_header(tmp_path, bad):                     # matrix 4
    repo = _new_repo(tmp_path)
    _commit(repo, SYN_DRAFT, "2026-11-19", "draft")
    _commit(repo, _freeze(SYN_DRAFT, "2026-11-20").replace(_frozen_line("2026-11-20"), bad), "2026-11-20", "bad")
    _refused(repo, "no single valid frozen status line")


def test_gate_refuses_header_date_not_matching_freeze_commit(tmp_path):           # matrix 5
    repo = _two_commit_repo(tmp_path, d2="2026-11-20", header_day="2026-11-21")
    _refused(repo, r"2026-11-21 != committer date 2026-11-20")


def test_gate_refuses_impossible_header_date(tmp_path):                           # matrix 5 (invalid calendar date)
    repo = _two_commit_repo(tmp_path, d2="2026-11-20", header_day="2026-02-30")
    _refused(repo, "not a valid date")


def test_gate_refuses_working_tree_change_after_freeze(tmp_path):                 # matrix 6 (uncommitted)
    repo = _two_commit_repo(tmp_path)
    p = repo / PREREG_REL
    p.write_bytes(p.read_bytes() + b"\nedited after the freeze\n")
    _refused(repo, r"tracked=True, modified=True")


@pytest.mark.parametrize("d3", ["2026-11-20", "2026-11-21"])
def test_gate_refuses_commit_changing_prereg_after_freeze(tmp_path, d3):          # matrix 6 (committed)
    repo = _two_commit_repo(tmp_path)
    _commit(repo, (repo / PREREG_REL).read_text(encoding="utf-8") + "\nlater change\n", d3, "commit 3")
    _refused(repo, "committer date|does not hold the draft")


def test_gate_refuses_untracked_preregistration(tmp_path):                        # matrix 7
    repo = _new_repo(tmp_path)
    (repo / "README").write_text("x", encoding="utf-8")
    _g(repo, "add", "README")
    _g(repo, "commit", "-q", "-m", "init", day="2026-11-19")
    (repo / "docs").mkdir()
    (repo / PREREG_REL).write_bytes(_freeze(SYN_DRAFT, "2026-11-20").encode("utf-8"))
    _refused(repo, r"tracked=False")


@pytest.mark.parametrize("kind", ["untracked", "modified", "staged"])
def test_gate_refuses_dirty_working_tree(tmp_path, kind):                         # matrix 8
    repo = _two_commit_repo(tmp_path)
    other = repo / "other.txt"
    if kind == "untracked":
        other.write_text("x", encoding="utf-8")
    else:
        other.write_text("x", encoding="utf-8")
        _g(repo, "add", "other.txt")
        _g(repo, "commit", "-q", "-m", "other", day="2026-11-20")
        other.write_text("y", encoding="utf-8")
        if kind == "staged":
            _g(repo, "add", "other.txt")
    _refused(repo, "working tree not clean")


def test_gate_refuses_staged_preregistration_change(tmp_path):                    # matrix 9 (existing condition)
    repo = _two_commit_repo(tmp_path)
    p = repo / PREREG_REL
    p.write_bytes(p.read_bytes() + b"\nstaged edit\n")
    _g(repo, "add", PREREG_REL)
    _refused(repo, r"modified=True")


def test_gate_refuses_single_commit_freeze_without_draft_commit(tmp_path):        # matrix 9, 11 (sequence)
    repo = _new_repo(tmp_path)
    (repo / "README").write_text("x", encoding="utf-8")
    _g(repo, "add", "README")
    _g(repo, "commit", "-q", "-m", "init", day="2026-11-19")
    _commit(repo, _freeze(SYN_DRAFT, "2026-11-20"), "2026-11-20", "frozen directly")
    _refused(repo, "two-commit sequence not found")


def test_gate_refuses_freeze_commit_that_changes_other_content(tmp_path):         # matrix 11 (content guard)
    repo = _new_repo(tmp_path)
    _commit(repo, SYN_DRAFT, "2026-11-19", "draft")
    _commit(repo, _freeze(SYN_DRAFT, "2026-11-20").replace("_None._", "_Edited._"), "2026-11-20", "freeze + edit")
    _refused(repo, "other than the status block")


def test_gate_accepts_the_real_preregistration_after_the_planned_two_commits(tmp_path):
    """The real draft preregistration, read from Git history (the commit that added the file, i.e. commit 1), not
    from the working copy, so the test holds before and after the freeze commit. Replayed as commit 1, then the
    planned header transformation as commit 2: the gate opens; committed as a draft only, it stays closed. The
    project repository is not touched."""
    from atrp.common.config import PROJECT_ROOT
    first = _g(PROJECT_ROOT, "log", "--diff-filter=A", "--format=%H", "--", PREREG_REL).splitlines()[-1]
    real = _g(PROJECT_ROOT, "show", f"{first}:{PREREG_REL}").replace("\r\n", "\n")
    assert sum("STATUS:" in l for l in real.split("\n")) == 1 and "STATUS: DRAFT" in real
    head_before = _g(PROJECT_ROOT, "rev-parse", "HEAD")
    status_before = _g(PROJECT_ROOT, "status", "--porcelain")
    repo = _new_repo(tmp_path)
    _commit(repo, real, "2026-11-19", "commit 1: draft preregistration")
    _refused(repo, "draft status")
    _commit(repo, _freeze(real, "2026-11-20"), "2026-11-20", "commit 2: freeze")
    out = _runner()._prereg_gate(repo)
    assert out["header_date"] == "2026-11-20"
    frozen = (repo / PREREG_REL).read_text(encoding="utf-8")
    assert "Owner decisions on this draft (2026-11-19)" in frozen and "## 16. Freeze rule and amendments" in frozen
    assert _g(PROJECT_ROOT, "rev-parse", "HEAD") == head_before                        # project history untouched
    assert _g(PROJECT_ROOT, "status", "--porcelain") == status_before                  # project tree untouched
