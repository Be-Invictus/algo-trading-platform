"""M2 trading rules: MA 50/200 level, Wilder RSI(14) and Bollinger(20, 2σ) — D45, D50, ``config/strategies.yaml``.

Each strategy takes its approved config section as ``params`` and refuses any value whose behaviour is not
implemented here (a config change can never silently change behaviour). All three:
- read ``signal_close`` only (D50 P5c) and use the U2 indicator functions (no indicator arithmetic here);
- walk the sessions in order once: the target at session t uses data up to and including close t; nothing is shifted
  (M3 executes at open t+1); long/flat only;
- return 0 before readiness, i.e. before ``warmup_valid_closes`` valid closes have been seen (D45 M2-D4, D50 P4);
- hold the previous target on a session with a missing (or unverified) close: no new decision (D44 M3-4, D50 C4);
- compare with exact floats, no epsilon (D50 P5d).
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from atrp.strategies.base import Strategy, StrategyContractError
from atrp.strategies.indicators import bollinger, sma, wilder_rsi

PRICE_COLUMN = "signal_close"          # D50 P5c


def _require(params: Mapping[str, Any], spec: dict[str, object], where: str) -> None:
    """Every key of ``spec`` must be present; a non-type spec value is the only accepted value."""
    missing = sorted(set(spec) - set(params))
    if missing:
        raise StrategyContractError(f"{where}: missing parameters {missing}")
    for k, expected in spec.items():
        v = params[k]
        if isinstance(expected, type) or isinstance(expected, tuple):
            types = expected if isinstance(expected, tuple) else (expected,)
            if isinstance(v, bool) and bool not in types or not isinstance(v, types):
                raise StrategyContractError(f"{where}: {k} must be {expected}, got {v!r}")
        elif v != expected or type(v) is not type(expected):
            raise StrategyContractError(f"{where}: {k} = {v!r} is not supported (only {expected!r})")


def _walk(n: int, ready: np.ndarray, valid: np.ndarray, decide) -> np.ndarray:
    """Session loop shared by the rules. ``decide(i, current)`` returns the target at a ready, valid session i."""
    out = np.zeros(n, dtype=np.int64)
    current = 0
    for i in range(n):
        if valid[i] and ready[i]:
            current = decide(i, current)
        # missing close: no new decision, previous target held; not ready: target stays 0
        out[i] = current
    return out


def _readiness(close: pd.Series, warmup: int, *indicators: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(valid, ready). Ready = at least ``warmup`` valid closes so far. Every indicator must be defined on every
    ready, valid session (otherwise a NaN comparison would silently decide; refused instead)."""
    valid = close.notna().to_numpy()
    ready = np.cumsum(valid) >= warmup
    for ind in indicators:
        if np.isnan(ind[valid & ready]).any():
            raise StrategyContractError("indicator undefined on a ready session (warm-up inconsistent with window)")
    return valid, ready


class MovingAverageLevel(Strategy):
    """D45 M2-D1 / D50 P1, P4: SMA(fast) > SMA(slow) -> 1; < -> 0; == -> tie_target (0). Applies from readiness."""

    def __init__(self, name: str, params: Mapping[str, Any]):
        super().__init__(name, params)
        _require(self.params, {"kind": "moving_average_level", "fast_window": int, "slow_window": int,
                               "long_when": "fast_above_slow", "tie_target": 0, "warmup_valid_closes": int,
                               "at_readiness": "apply_level_rule"}, name)
        p = self.params
        if not 1 <= p["fast_window"] < p["slow_window"] or p["warmup_valid_closes"] != p["slow_window"]:
            raise StrategyContractError(f"{name}: need 1 <= fast_window < slow_window == warmup_valid_closes")

    def _generate_positions(self, signals: pd.DataFrame) -> pd.Series:
        p = self.params
        close = signals[PRICE_COLUMN]
        fast = sma(close, p["fast_window"]).to_numpy()
        slow = sma(close, p["slow_window"]).to_numpy()
        valid, ready = _readiness(close, p["warmup_valid_closes"], fast, slow)

        def decide(i: int, current: int) -> int:
            if fast[i] > slow[i]:
                return 1
            if fast[i] < slow[i]:
                return 0
            return p["tie_target"]

        return pd.Series(_walk(len(close), ready, valid, decide), index=signals.index, name=self.name)


class WilderRsiStrategy(Strategy):
    """D45 M2-D2/M2-D3, D50 P4/P5a/P5b: flat and RSI < entry_below -> 1; long and RSI > exit_above -> 0 (strict).
    Starts flat at readiness; a trigger on the readiness session itself counts."""

    def __init__(self, name: str, params: Mapping[str, Any]):
        super().__init__(name, params)
        _require(self.params, {"kind": "rsi_wilder", "period": int, "seed": "simple_mean_first_period",
                               "entry_below": (int, float), "exit_above": (int, float),
                               "flat_window_rsi": (int, float), "zero_loss_rsi": (int, float),
                               "warmup_valid_closes": int, "at_readiness": "flat_until_trigger"}, name)
        p = self.params
        if p["warmup_valid_closes"] != p["period"] + 1:
            raise StrategyContractError(f"{name}: warmup_valid_closes must be period + 1")
        if not 0 <= p["entry_below"] < p["exit_above"] <= 100:
            raise StrategyContractError(f"{name}: need 0 <= entry_below < exit_above <= 100")

    def _generate_positions(self, signals: pd.DataFrame) -> pd.Series:
        p = self.params
        close = signals[PRICE_COLUMN]
        rsi = wilder_rsi(close, p["period"], flat_value=float(p["flat_window_rsi"]),
                         zero_loss_value=float(p["zero_loss_rsi"])).to_numpy()
        valid, ready = _readiness(close, p["warmup_valid_closes"], rsi)
        entry, exit_ = p["entry_below"], p["exit_above"]

        def decide(i: int, current: int) -> int:
            if current == 0 and rsi[i] < entry:
                return 1
            if current == 1 and rsi[i] > exit_:
                return 0
            return current

        return pd.Series(_walk(len(close), ready, valid, decide), index=signals.index, name=self.name)


class BollingerStrategy(Strategy):
    """D50 C1/P2/P3/P4/P5e: flat and close < lower -> 1; long and close >= middle -> 0. Starts flat at readiness;
    sigma = 0 has no special case (lower == middle == close: the strict entry cannot trigger, the exit does)."""

    def __init__(self, name: str, params: Mapping[str, Any]):
        super().__init__(name, params)
        _require(self.params, {"kind": "bollinger", "window": int, "num_std": (int, float), "std_ddof": 0,
                               "entry": "close_below_lower", "exit": "close_at_or_above_middle",
                               "zero_std": "no_special_case", "warmup_valid_closes": int,
                               "at_readiness": "flat_until_trigger"}, name)
        p = self.params
        if p["warmup_valid_closes"] != p["window"] or p["num_std"] < 0:
            raise StrategyContractError(f"{name}: need warmup_valid_closes == window and num_std >= 0")

    def _generate_positions(self, signals: pd.DataFrame) -> pd.Series:
        p = self.params
        close = signals[PRICE_COLUMN]
        bands = bollinger(close, p["window"], float(p["num_std"]), ddof=p["std_ddof"])
        lower, middle, c = bands["lower"].to_numpy(), bands["middle"].to_numpy(), close.to_numpy()
        valid, ready = _readiness(close, p["warmup_valid_closes"], lower, middle)

        def decide(i: int, current: int) -> int:
            if current == 0 and c[i] < lower[i]:
                return 1
            if current == 1 and c[i] >= middle[i]:
                return 0
            return current

        return pd.Series(_walk(len(close), ready, valid, decide), index=signals.index, name=self.name)
