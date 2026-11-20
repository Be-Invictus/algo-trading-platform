"""GenAI tool registry (PLANNING §9.4; D36 confirmed 2026-11-19 with the Path B scope).

Exactly the four D36 tools, as thin wrappers over saved platform results:

- ``get_backtest_summary(symbol, strategy, cost_schedule, scale)`` — rows of the D59 baseline ``summary.csv``;
- ``compare_strategies(symbol | "universe", regime)`` — the D59 descriptive table for one cell; H1, H2 and H3 are
  returned as stated in the run manifest ("not evaluated (time)"); for ``"universe"`` only per-stock rows and
  counts are returned — no cross-stock aggregate is computed (owner decision 2026-11-20);
- ``get_regime_analysis(period)`` — frozen primary regime labels (``atrp.analytics.regime_slicing.load_labels``,
  hash-verified) summarised with ``atrp.analytics.regimes.distribution`` / ``episodes``;
- ``get_sentiment(symbol, window)`` — always ``not_available`` under Path B (no real-data sentiment; D58/D60); no
  number is returned, and missing sentiment is never reported as neutral or zero (D38).

Every result is ``{"tool", "source_id", "status", "data", "provenance"}`` with ``status`` in ``ok`` /
``unavailable`` / ``not_available``; ``provenance`` always has ``run_id``, ``config_hash`` and ``as_of`` (``None``
when no source exists). ``source_id`` is ``<prefix>-<first 10 hex of SHA-256(tool, canonical arguments, SHA-256 of
the source file)>``: deterministic and reproducible from the provenance, never invented.

Saved results are read only after the run manifest's output SHA-256 values are verified; dry-run folders are refused.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Mapping

import pandas as pd

from atrp.analytics.regime_slicing import RegimeLabels, load_labels
from atrp.analytics.regimes import distribution, episodes, load_regimes_config
from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.llm.types import Message, ToolCall, ToolSpec

NOT_EVALUATED = "not evaluated (time)"
CELLS = ("whole", "bull", "bear", "sideways")
COST_SCHEDULES = ("standardized", "historical")
UNIVERSE = "universe"
STATUS_OK, STATUS_UNAVAILABLE, STATUS_NOT_AVAILABLE = "ok", "unavailable", "not_available"
SENTIMENT_REASON = ("not available (Path B): no real-data sentiment exists in this submission — full GDELT extraction "
                    "and FinBERT scoring were not run (owner decision 2026-11-18, D49 E3) and the hybrid strategy is "
                    "deferred (D58, D60). This is missing data, not neutral or zero sentiment (D38).")
# Columns repeated on every summary row that are moved into provenance instead of the per-row data.
_PROVENANCE_COLUMNS = ("run_label", "label", "cost_schedule_id", "cost_scale", "regime_variant", "reference_broker",
                       "cost_provenance", "secondary_only_components")
_SYMBOL = re.compile(r"^[A-Z0-9&\-]+(\.NS)?$")
_DATE = r"\d{4}-\d{2}-\d{2}"
_PERIOD = re.compile(rf"^(?:(\d{{4}})|({_DATE})\.\.({_DATE}))$")


class ToolError(RuntimeError):
    """Base class for tool-layer errors."""


class ToolNotFoundError(ToolError, KeyError):
    """The model asked for a tool that is not registered."""


class ToolArgumentError(ToolError, ValueError):
    """Arguments fail the tool's schema or semantic validation."""


class ResultIntegrityError(ToolError):
    """A saved result is missing, is a dry run, or does not match its manifest (never repaired)."""


# --------------------------------------------------------------------------------------------------- registry
@dataclass(frozen=True)
class Tool:
    spec: ToolSpec
    func: Callable[..., dict]
    source_prefix: str


def _validate_args(spec: ToolSpec, args: Mapping[str, Any]) -> dict[str, Any]:
    """Validate against the small JSON-Schema subset used here (object; string/number; enum; pattern; minimum;
    maximum; required; no additional properties)."""
    props: Mapping[str, Any] = spec.parameters.get("properties", {})
    extra = set(args) - set(props)
    missing = set(spec.parameters.get("required", ())) - set(args)
    if extra or missing:
        raise ToolArgumentError(f"{spec.name}: unexpected arguments {sorted(extra)}, missing {sorted(missing)}")
    out: dict[str, Any] = {}
    for k, v in args.items():
        p = props[k]
        if p["type"] == "string":
            if not isinstance(v, str) or not v.strip():
                raise ToolArgumentError(f"{spec.name}.{k}: expected a non-empty string, got {v!r}")
            if "pattern" in p and not re.fullmatch(p["pattern"], v):
                raise ToolArgumentError(f"{spec.name}.{k}: {v!r} does not match {p['pattern']}")
        elif p["type"] in ("number", "integer"):
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ToolArgumentError(f"{spec.name}.{k}: expected a finite number, got {v!r}")
            if p["type"] == "integer" and not float(v).is_integer():
                raise ToolArgumentError(f"{spec.name}.{k}: expected an integer, got {v!r}")
            if "minimum" in p and v < p["minimum"] or "maximum" in p and v > p["maximum"]:
                raise ToolArgumentError(f"{spec.name}.{k}: {v!r} outside [{p.get('minimum')}, {p.get('maximum')}]")
        else:  # pragma: no cover - specs are defined in this module
            raise ToolError(f"unsupported schema type {p['type']!r}")
        if "enum" in p and v not in p["enum"]:
            raise ToolArgumentError(f"{spec.name}.{k}: {v!r} not in {list(p['enum'])}")
        out[k] = int(v) if p["type"] == "integer" else v
    return out


class ToolRegistry:
    """Name -> tool. ``execute`` validates arguments, then calls the wrapped platform function."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.spec.name in self._tools:
            raise ToolError(f"tool {tool.spec.name!r} is already registered")
        self._tools[tool.spec.name] = tool

    def names(self) -> tuple[str, ...]:
        return tuple(self._tools)

    def specs(self) -> tuple[ToolSpec, ...]:
        return tuple(t.spec for t in self._tools.values())

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError:
            raise ToolNotFoundError(f"unknown tool {name!r}; registered: {list(self._tools)}") from None

    def execute(self, call: ToolCall) -> dict:
        """Resolve ``call.name``, validate ``call.arguments`` and return the tool's structured result."""
        tool = self.get(call.name)
        result = tool.func(**_validate_args(tool.spec, call.arguments))
        _check_result(result, call.name)
        return result


def _check_result(r: Any, name: str) -> None:
    if not isinstance(r, dict) or set(r) != {"tool", "source_id", "status", "data", "provenance"}:
        raise ToolError(f"{name}: malformed tool result")
    if r["tool"] != name or not isinstance(r["source_id"], str) or not r["source_id"]:
        raise ToolError(f"{name}: result needs its tool name and a source_id")
    if not {"run_id", "config_hash", "as_of"} <= set(r["provenance"]):
        raise ToolError(f"{name}: provenance needs run_id, config_hash and as_of")
    json.dumps(r, allow_nan=False)  # raises on NaN/inf or non-JSON values


def tool_result_message(call: ToolCall, result: Mapping[str, Any]) -> Message:
    """The ``tool`` message that returns ``result`` to the model (canonical JSON, NaN refused)."""
    return Message.tool(call.id, call.name, json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False))


# ------------------------------------------------------------------------------------------- saved results
def _rel(p: Path, root: Path) -> str:
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def _json_value(v: Any) -> Any:
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):     # numpy scalar
        return _json_value(v.item())
    if isinstance(v, (date, pd.Timestamp)):
        return v.isoformat()
    return v


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [{k: _json_value(v) for k, v in row.items()} for row in df.to_dict(orient="records")]


@dataclass(frozen=True)
class BaselineRun:
    """A verified, non-dry-run D59 baseline result folder."""

    run_id: str
    run_dir: Path
    manifest: Mapping[str, Any]
    manifest_rel: str
    manifest_sha256: str
    summary: pd.DataFrame
    summary_sha256: str
    starts: pd.DataFrame
    starts_sha256: str
    root: Path

    @property
    def config_hash(self) -> str:
        """SHA-256 of the canonical JSON of the manifest's per-file ``config_sha256`` map (one digest per run)."""
        canon = json.dumps(self.manifest["config_sha256"], sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canon.encode("utf-8")).hexdigest()

    @property
    def as_of(self) -> str:
        return str(self.manifest["calendar"]["run_end"])

    def provenance(self, file_name: str) -> dict[str, Any]:
        m = self.manifest
        sha = {"summary.csv": self.summary_sha256, "starts.csv": self.starts_sha256}[file_name]
        return {"run_id": self.run_id, "config_hash": self.config_hash, "as_of": self.as_of,
                "result_label": m["label"], "hypotheses": dict(m["hypotheses"]),
                "manifest": self.manifest_rel, "manifest_sha256": self.manifest_sha256,
                "file": f"{_rel(self.run_dir, self.root)}/{file_name}", "file_sha256": sha,
                "git_commit": m["git"]["commit"], "identifiers": dict(m["identifiers"]),
                "reference_broker": m["reference_broker"], "cost_provenance": dict(m["cost_provenance"]),
                "config_sha256": dict(m["config_sha256"])}


_MANIFEST_KEYS = ("run_id", "dry_run", "label", "hypotheses", "git", "identifiers", "reference_broker",
                  "cost_provenance", "config_sha256", "data_sha256", "calendar", "outputs")


def find_baseline_run(results_dir: Path) -> Path:
    """The single non-dry-run ``baseline_*`` folder in ``results_dir``; zero or several -> error (pass it explicitly)."""
    found = sorted(p for p in results_dir.glob("baseline_*") if p.is_dir())
    if len(found) != 1:
        raise ResultIntegrityError(f"expected exactly one baseline_* run in {results_dir}, found "
                                   f"{[p.name for p in found]}; pass run_dir explicitly")
    return found[0]


def load_baseline_run(run_dir: Path | str, root: Path | None = None) -> BaselineRun:
    """Load a D59 run after checking: manifest keys, not a dry run, folder name = run_id, output SHA-256 values."""
    root = root or PROJECT_ROOT
    rd = Path(run_dir)
    rd = rd if rd.is_absolute() else root / rd
    mp = rd / "manifest.json"
    if not mp.is_file():
        raise ResultIntegrityError(f"run manifest not found: {mp}")
    m = json.loads(mp.read_text(encoding="utf-8"))
    missing = [k for k in _MANIFEST_KEYS if k not in m]
    if missing:
        raise ResultIntegrityError(f"run manifest lacks {missing}")
    if m["dry_run"] is not False:
        raise ResultIntegrityError(f"{rd.name} is a dry run (script check, not results); refused")
    if m["run_id"] != rd.name:
        raise ResultIntegrityError(f"manifest run_id {m['run_id']!r} differs from folder {rd.name!r}")
    shas: dict[str, str] = {}
    for name in ("summary.csv", "starts.csv"):
        p = rd / name
        expected = (m["outputs"].get(name) or {}).get("sha256")
        if not p.is_file() or not expected:
            raise ResultIntegrityError(f"{name} missing or not hash-bound in the manifest")
        shas[name] = file_sha256(p)
        if shas[name] != expected:
            raise ResultIntegrityError(f"{name} SHA-256 differs from the run manifest")
    summary = pd.read_csv(rd / "summary.csv", dtype={"ticker": str, "strategy": str, "cell": str})
    starts = pd.read_csv(rd / "starts.csv", dtype={"ticker": str, "d41_reason": str})
    return BaselineRun(m["run_id"], rd, m, _rel(mp, root), file_sha256(mp), summary, shas["summary.csv"], starts,
                       shas["starts.csv"], root)


def _source_id(prefix: str, tool: str, args: Mapping[str, Any], source_sha256: str) -> str:
    canon = json.dumps({"tool": tool, "args": dict(args), "source_sha256": source_sha256}, sort_keys=True,
                       separators=(",", ":"))
    return f"{prefix}-{hashlib.sha256(canon.encode('utf-8')).hexdigest()[:10]}"


def _result(tool: str, prefix: str, args: Mapping[str, Any], source_sha256: str, status: str, data: Any,
            provenance: Mapping[str, Any]) -> dict:
    return {"tool": tool, "source_id": _source_id(prefix, tool, args, source_sha256), "status": status,
            "data": data, "provenance": dict(provenance)}


# ------------------------------------------------------------------------------------------- the four tools
class PlatformTools:
    """The D36 tools bound to one verified D59 run and its hash-bound regime labels."""

    def __init__(self, run: BaselineRun, labels: RegimeLabels):
        self.run = run
        self.labels = labels
        s = run.summary
        self.strategies: tuple[str, ...] = tuple(sorted(s["strategy"].unique()))
        self.run_tickers: tuple[str, ...] = tuple(sorted(s["ticker"].unique()))
        if set(s["cell"].unique()) != set(CELLS):
            raise ResultIntegrityError(f"summary cells {sorted(s['cell'].unique())} differ from {list(CELLS)}")
        self.research = {str(r["ticker"]): r for r in run.starts.to_dict(orient="records")}

    # -- helpers
    def _symbol(self, tool: str, symbol: str) -> tuple[str, dict | None]:
        """Normalise ``INFY`` -> ``INFY.NS``; refuse symbols outside the research universe; return the
        ``unavailable`` data for D41-ineligible stocks (listed in the universe, never backtested)."""
        sym = symbol.strip().upper()
        sym = sym if sym.endswith(".NS") else sym + ".NS"
        if sym not in self.research:
            raise ToolArgumentError(f"{tool}: {symbol!r} is not in the {len(self.research)}-stock research universe")
        row = self.research[sym]
        if not bool(row["d41_eligible"]):
            return sym, {"symbol": sym, "reason": f"D41-ineligible ({_json_value(row['d41_reason'])}): in the research "
                                                  "universe but never backtested (D41 rule 2)"}
        if sym not in self.run_tickers:
            raise ResultIntegrityError(f"{sym} is D41-eligible but has no rows in run {self.run.run_id}")
        return sym, None

    def _rows(self, ticker: str | None, strategy: str | None, cell: str | None) -> pd.DataFrame:
        s = self.run.summary
        mask = pd.Series(True, index=s.index)
        if ticker is not None:
            mask &= s["ticker"] == ticker
        if strategy is not None:
            mask &= s["strategy"] == strategy
        if cell is not None:
            mask &= s["cell"] == cell
        return s[mask].drop(columns=[c for c in _PROVENANCE_COLUMNS if c in s.columns])

    # -- get_backtest_summary
    def get_backtest_summary(self, symbol: str, strategy: str, cost_schedule: str, scale: float) -> dict:
        tool, args = "get_backtest_summary", dict(symbol=symbol, strategy=strategy, cost_schedule=cost_schedule,
                                                  scale=float(scale))     # 1 and 1.0 -> one canonical source_id
        prov = self.run.provenance("summary.csv")
        sym, ineligible = self._symbol(tool, symbol)
        args["symbol"] = sym
        ident = self.run.manifest["identifiers"]
        if ineligible:
            return _result(tool, "bt", args, self.run.summary_sha256, STATUS_UNAVAILABLE, ineligible, prov)
        if cost_schedule != ident["cost_schedule_id"]:
            return _result(tool, "bt", args, self.run.summary_sha256, STATUS_UNAVAILABLE,
                           {"reason": f"cost schedule {cost_schedule!r} was not run in this submission; only "
                                      f"{ident['cost_schedule_id']!r} (Schedule A) at scale "
                                      f"{ident['cost_scale']} exists (D59)"}, prov)
        if float(scale) != float(ident["cost_scale"]):
            return _result(tool, "bt", args, self.run.summary_sha256, STATUS_UNAVAILABLE,
                           {"reason": f"cost scale {scale} was not run; only {ident['cost_scale']}x exists "
                                      "(D59; 0x and 2x not run, PLANNING v0.5.33 decision 1)"}, prov)
        rows = self._rows(sym, strategy, None)
        if sorted(rows["cell"]) != sorted(CELLS):
            raise ResultIntegrityError(f"{sym}/{strategy}: expected one row per cell, got {list(rows['cell'])}")
        cells = {r["cell"]: r for r in _records(rows)}
        return _result(tool, "bt", args, self.run.summary_sha256, STATUS_OK,
                       {"symbol": sym, "strategy": strategy, "cells": {c: cells[c] for c in CELLS}}, prov)

    # -- compare_strategies
    def compare_strategies(self, symbol: str, regime: str) -> dict:
        tool, args = "compare_strategies", dict(symbol=symbol, regime=regime)
        prov = self.run.provenance("summary.csv")
        hyps = dict(self.run.manifest["hypotheses"])
        if symbol.strip().lower() == UNIVERSE:
            args["symbol"] = UNIVERSE
            rows = self._rows(None, None, regime)
            recs = _records(rows.sort_values(["ticker", "strategy"]))
            counts = {st: {"stocks": int((rows["strategy"] == st).sum()),
                           "stocks_with_sharpe": int(((rows["strategy"] == st) & rows["sharpe"].notna()).sum())}
                      for st in self.strategies}
            ineligible = sorted(t for t, r in self.research.items() if not bool(r["d41_eligible"]))
            data = {"scope": UNIVERSE, "regime": regime, "rows": recs, "counts": counts,
                    "universe": {"research": len(self.research), "d41_eligible": len(self.run_tickers),
                                 "d41_ineligible": ineligible},
                    "aggregate": None,
                    "aggregate_note": "no cross-stock aggregate is defined for the D59 descriptive baseline; "
                                      "per-stock rows only (owner decision 2026-11-20)",
                    "hypotheses": hyps}
            return _result(tool, "cmp", args, self.run.summary_sha256, STATUS_OK, data, prov)
        sym, ineligible = self._symbol(tool, symbol)
        args["symbol"] = sym
        if ineligible:
            return _result(tool, "cmp", args, self.run.summary_sha256, STATUS_UNAVAILABLE,
                           {**ineligible, "hypotheses": hyps}, prov)
        rows = self._rows(sym, None, regime)
        if sorted(rows["strategy"]) != sorted(self.strategies):
            raise ResultIntegrityError(f"{sym}/{regime}: expected one row per strategy")
        data = {"scope": sym, "regime": regime, "rows": _records(rows.sort_values("strategy")), "hypotheses": hyps}
        return _result(tool, "cmp", args, self.run.summary_sha256, STATUS_OK, data, prov)

    # -- get_regime_analysis
    def get_regime_analysis(self, period: str) -> dict:
        tool, args = "get_regime_analysis", dict(period=period)
        m = _PERIOD.fullmatch(period.strip())
        if not m:
            raise ToolArgumentError(f"{tool}: period must be 'YYYY' or 'YYYY-MM-DD..YYYY-MM-DD', got {period!r}")
        try:
            if m.group(1):
                start, end = date(int(m.group(1)), 1, 1), date(int(m.group(1)), 12, 31)
            else:
                start, end = date.fromisoformat(m.group(2)), date.fromisoformat(m.group(3))
        except ValueError as e:
            raise ToolArgumentError(f"{tool}: invalid date in {period!r}: {e}") from None
        if start > end:
            raise ToolArgumentError(f"{tool}: period start {start} is after end {end}")
        lab = self.labels
        first_session, last_session = lab.labels.index[0], lab.labels.index[-1]
        prov = {"run_id": Path(lab.manifest).stem, "config_hash": lab.config_sha256, "as_of": last_session.isoformat(),
                "variant": lab.variant, "label_rule": "primary: strictly trailing, unsmoothed (PLANNING §6.5)",
                "label_start": lab.label_start.isoformat(), "manifest": lab.manifest,
                "manifest_sha256": lab.manifest_sha256, "file": lab.labels_file, "file_sha256": lab.labels_sha256,
                "bound_by_run": self.run.run_id}
        args["period"] = f"{start.isoformat()}..{end.isoformat()}"
        lo = max(start, lab.label_start, first_session)
        if lo > end or start > last_session:
            return _result(tool, "reg", args, lab.labels_sha256, STATUS_UNAVAILABLE,
                           {"period": args["period"], "reason": f"no regime labels in this period; labels cover "
                                                                f"{lab.label_start}..{last_session}"}, prov)
        sl = lab.labels[(lab.labels.index >= lo) & (lab.labels.index <= end)]
        dist = distribution(sl)
        ep = episodes(sl)
        ep_recs = _records(ep)
        full = lab.labels
        pos0, pos1 = full.index.get_loc(sl.index[0]), full.index.get_loc(sl.index[-1])
        before = full.iloc[pos0 - 1] if pos0 > 0 else None
        after = full.iloc[pos1 + 1] if pos1 + 1 < len(full) else None
        for r in ep_recs:   # episode cut by the period edge: the adjacent outside session has the same label
            r["truncated_by_period_start"] = bool(r["start"] == sl.index[0].isoformat() and before == r["regime"])
            r["truncated_by_period_end"] = bool(r["end"] == sl.index[-1].isoformat() and after == r["regime"])
        data = {"period": args["period"], "covered": {"first_session": sl.index[0].isoformat(),
                                                      "last_session": sl.index[-1].isoformat()},
                "sessions": int(len(sl)), "labelled_sessions": int(sl.notna().sum()),
                "unlabelled_sessions": int(sl.isna().sum()),
                "distribution": _records(dist), "episodes": ep_recs,
                "note": "index (^NSEI) regime labels; per-regime strategy metrics come from compare_strategies "
                        "(descriptive attribution only)"}
        return _result(tool, "reg", args, lab.labels_sha256, STATUS_OK, data, prov)

    # -- get_sentiment
    def get_sentiment(self, symbol: str, window: int) -> dict:
        tool, args = "get_sentiment", dict(symbol=symbol, window=window)
        sym, _ = self._symbol(tool, symbol)
        args["symbol"] = sym
        prov = {"run_id": None, "config_hash": None, "as_of": None,
                "decisions": ["Path B (D49 E3, owner 2026-11-18)", "D38", "D58", "D60"]}
        return _result(tool, "sent", args, "path_b_no_sentiment_source", STATUS_NOT_AVAILABLE,
                       {"symbol": sym, "window_sessions": window, "sentiment": None, "headlines": None,
                        "reason": SENTIMENT_REASON}, prov)


# ------------------------------------------------------------------------------------------- specs + builder
def _specs(t: PlatformTools) -> dict[str, tuple[ToolSpec, str]]:
    sym = {"type": "string", "pattern": _SYMBOL.pattern,
           "description": "NSE symbol, e.g. 'INFY' or 'INFY.NS' (49-stock research universe)"}
    cell = {"type": "string", "enum": list(CELLS),
            "description": "'whole' evaluation period, or a primary market regime of the ^NSEI index"}
    strat = {"type": "string", "enum": list(t.strategies)}
    note = " Results are descriptive (D59 baseline); H1, H2 and H3 were not evaluated (time)."
    return {
        "get_backtest_summary": (ToolSpec("get_backtest_summary",
            "Saved backtest metrics (whole period and per regime) for one stock and strategy from the D59 baseline "
            "run, with run provenance." + note,
            {"type": "object", "additionalProperties": False, "required": ["symbol", "strategy", "cost_schedule",
                                                                           "scale"],
             "properties": {"symbol": sym, "strategy": strat,
                            "cost_schedule": {"type": "string", "enum": list(COST_SCHEDULES)},
                            "scale": {"type": "number", "minimum": 0}}}), "bt"),
        "compare_strategies": (ToolSpec("compare_strategies",
            "Saved D59 metrics of all strategies for one stock, or per-stock rows for the whole universe "
            "(symbol='universe'), in one regime cell; includes the hypothesis status." + note,
            {"type": "object", "additionalProperties": False, "required": ["symbol", "regime"],
             "properties": {"symbol": {"type": "string", "pattern": rf"^(universe|{_SYMBOL.pattern[1:-1]})$",
                                       "description": "NSE symbol or 'universe'"},
                            "regime": cell}}), "cmp"),
        "get_regime_analysis": (ToolSpec("get_regime_analysis",
            "Frozen primary regime labels of the ^NSEI index in a period: session counts per regime and episodes.",
            {"type": "object", "additionalProperties": False, "required": ["period"],
             "properties": {"period": {"type": "string", "pattern": _PERIOD.pattern,
                                       "description": "'YYYY' or 'YYYY-MM-DD..YYYY-MM-DD'"}}}), "reg"),
        "get_sentiment": (ToolSpec("get_sentiment",
            "News sentiment for a stock. Under Path B no real-data sentiment exists; the tool reports it as not "
            "available.",
            {"type": "object", "additionalProperties": False, "required": ["symbol", "window"],
             "properties": {"symbol": sym, "window": {"type": "integer", "minimum": 1, "maximum": 252,
                                                      "description": "look-back window in sessions"}}}), "sent"),
    }


D36_TOOLS: tuple[str, ...] = ("get_backtest_summary", "compare_strategies", "get_regime_analysis", "get_sentiment")


def build_registry(run_dir: Path | str | None = None, root: Path | None = None) -> ToolRegistry:
    """Registry of the four D36 tools over one verified D59 run (``results/baseline_*`` if ``run_dir`` is None)
    and the regime labels that run's manifest binds by SHA-256."""
    root = root or PROJECT_ROOT
    run = load_baseline_run(run_dir if run_dir is not None else find_baseline_run(root / "results"), root)
    bind = run.manifest["data_sha256"].get("regime_labels") or {}
    if not bind.get("manifest") or not bind.get("sha256"):
        raise ResultIntegrityError("run manifest does not bind regime labels")
    if run.manifest["identifiers"].get("regime_variant") != "primary":
        raise ResultIntegrityError("run regime_variant is not 'primary'")
    labels = load_labels(bind["manifest"], load_regimes_config(), variant="primary",
                         expected_labels_sha256=bind["sha256"], root=root)
    tools = PlatformTools(run, labels)
    reg = ToolRegistry()
    for name, (spec, prefix) in _specs(tools).items():
        reg.register(Tool(spec, getattr(tools, name), prefix))
    if reg.names() != D36_TOOLS:
        raise ToolError(f"registry {reg.names()} differs from the D36 tool set {D36_TOOLS}")
    return reg
