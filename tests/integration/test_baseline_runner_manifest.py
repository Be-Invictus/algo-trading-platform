"""End-to-end check of experiments/run_baseline.py on real local data, written only to pytest's temporary directory.

One-stock dry run (INFY.NS, 4 runs) with ``paths.results_dir`` redirected to ``tmp_path``: verifies the manifest and
every summary row carry the cost-provenance labels of the frozen Schedule A (PLANNING §6.1), the dry-run labelling,
the Path B hypothesis status, seeds = not used, and the output hashes. Asserts that the project's ``results/`` folder
is not changed. The outputs are a script check, never results. Skipped without the local build.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from dataclasses import replace

import pandas as pd
import pytest

from atrp.backtest.costs import load_cost_schedule
from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.experiments import baseline as bl

MANIFESTS = list((PROJECT_ROOT / "data" / "manifests").glob("d43_execution_*.json"))
pytestmark = pytest.mark.skipif(not MANIFESTS, reason="no local D43 execution build")

FROZEN_LABELS = ("brokerage=primary_verified;stt=secondary_only;stamp_duty=secondary_only;"
                 "exchange_txn=primary_verified;sebi_fee=secondary_only;gst=secondary_only;"
                 "dp_charge=primary_verified;slippage=modelling_assumption")


def _listing(p):
    return sorted(x.relative_to(p).as_posix() for x in p.rglob("*")) if p.exists() else None


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    out_root = tmp_path_factory.mktemp("baseline_results")
    spec = importlib.util.spec_from_file_location("run_baseline", PROJECT_ROOT / "experiments" / "run_baseline.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    s = load_settings()
    mod.load_settings = lambda: replace(s, paths=replace(s.paths, results_dir=out_root))   # temp output only
    project_results = PROJECT_ROOT / "results"
    before = _listing(project_results)
    assert mod.main(["--dry-run", "--tickers", "INFY.NS"]) == 0
    assert _listing(project_results) == before, "the project's results/ folder changed"
    dirs = [d for d in out_root.iterdir() if d.is_dir()]
    assert len(dirs) == 1 and dirs[0].name.startswith("dryrun_baseline_")
    return dirs[0]


def test_manifest_cost_provenance_end_to_end(run_dir):
    m = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    sch = load_cost_schedule()
    assert m["cost_provenance"] == sch.provenance()
    assert m["secondary_only_components"] == sch.unverified() == ["stt", "stamp_duty", "sebi_fee", "gst"]
    assert m["config_sha256"]["cost_schedule"] == sch.sha256
    assert m["identifiers"] == {"cost_schedule_id": "standardized", "cost_scale": 1.0, "regime_variant": "primary"}
    assert m["dry_run"] is True and m["label"] == bl.DRY_RUN_LABEL
    assert m["hypotheses"] == {"H1": "not evaluated (time)", "H2": "not evaluated (time)",
                               "H3": "not evaluated (time)"}
    assert m["seeds"]["used"] is None and m["runs"] == 4
    for name, o in m["outputs"].items():
        assert hashlib.sha256((run_dir / name).read_bytes()).hexdigest() == o["sha256"], name


def test_every_summary_row_carries_cost_labels(run_dir):
    s = pd.read_csv(run_dir / "summary.csv", keep_default_na=False)
    assert len(s) == 4 * len(bl.CELLS)                                   # 4 runs x (whole, bull, bear, sideways)
    assert set(s["cost_provenance"]) == {FROZEN_LABELS}
    assert set(s["secondary_only_components"]) == {"stt;stamp_duty;sebi_fee;gst"}
    assert set(s["run_label"]) == {bl.DRY_RUN_LABEL}
    assert set(s["cost_schedule_id"]) == {"standardized"} and set(s["cost_scale"]) == {1.0}
    assert set(s["strategy"]) == {"ma_50_200", "rsi_14", "bollinger_20_2", bl.BENCHMARK}
