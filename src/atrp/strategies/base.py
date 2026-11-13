"""The strategy contract shared by M2 (MA, RSI, Bollinger), M6 (hybrid) and M7 (LSTM) — PLANNING §3, D45, D50.

A strategy maps signal data to target positions; it never executes. Contract:

- Input ``signals``: a DataFrame indexed by session (unique, strictly increasing), with ``signal_*`` columns only
  (never ``exec_*``, ``stock_return`` or exclusion windows: D43 decision 4, D44 T11); ``signal_close`` is required
  (D50 P5c). Unverified sessions arrive as missing values (D50 C3/C4).
- Output: a ``pd.Series`` of integer targets in {0, 1} (0 = cash, 1 = long; long/flat only) with an index identical to
  the input (same values, order and dtype), no NaN. The target at session t uses data up to and including close t and
  is never shifted inside the strategy: the backtest engine (M3) executes it at open t+1.

``Strategy.generate_positions`` is the only public entry point. It validates the input, calls the subclass's
``_generate_positions`` on a deep copy (so a strategy can never mutate the caller's data), and validates the output.
Every violation raises :class:`StrategyContractError`; nothing is coerced, filled or repaired.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any

import numpy as np
import pandas as pd

SIGNAL_PREFIX = "signal_"
REQUIRED_SIGNAL_COLUMNS = ("signal_close",)        # D50 P5c
VALID_TARGETS = (0, 1)


class StrategyContractError(ValueError):
    """A strategy's input or output violates the contract (never silently corrected)."""


def validate_signals(signals: object, required: Sequence[str] = REQUIRED_SIGNAL_COLUMNS) -> pd.DataFrame:
    """Check the strategy input contract; return the DataFrame unchanged."""
    if not isinstance(signals, pd.DataFrame):
        raise StrategyContractError(f"signals must be a pandas DataFrame, got {type(signals).__name__}")
    bad = [c for c in signals.columns if not (isinstance(c, str) and c.startswith(SIGNAL_PREFIX))]
    if bad:
        raise StrategyContractError(f"signals may contain only '{SIGNAL_PREFIX}*' columns; found {bad}")
    missing = [c for c in required if c not in signals.columns]
    if missing:
        raise StrategyContractError(f"signals are missing required columns {missing}")
    if signals.columns.duplicated().any():
        raise StrategyContractError("signals have duplicate column names")
    idx = signals.index
    if not idx.is_unique:
        raise StrategyContractError("signals index (sessions) must be unique")
    if len(idx) > 1 and not idx.is_monotonic_increasing:
        raise StrategyContractError("signals index (sessions) must be strictly increasing")
    return signals


def validate_positions(positions: object, signals_index: pd.Index) -> pd.Series:
    """Check the strategy output contract against the input index; return the Series unchanged."""
    if not isinstance(positions, pd.Series):
        raise StrategyContractError(f"positions must be a pandas Series, got {type(positions).__name__}")
    dtype = positions.dtype
    if positions.isna().any():
        raise StrategyContractError(f"positions contain {int(positions.isna().sum())} NaN/missing value(s)")
    if not (isinstance(dtype, np.dtype) and np.issubdtype(dtype, np.integer)):
        raise StrategyContractError(f"positions must have a NumPy integer dtype, got {dtype} "
                                    "(bool, float and nullable dtypes are not accepted)")
    if len(positions) != len(signals_index):
        raise StrategyContractError(f"positions length {len(positions)} != input length {len(signals_index)}")
    if positions.index.dtype != signals_index.dtype or not positions.index.equals(signals_index):
        raise StrategyContractError("positions index must be identical to the input index "
                                    "(same sessions, order and dtype; no shift)")
    values = positions.to_numpy()
    invalid = ~np.isin(values, VALID_TARGETS)
    if invalid.any():
        examples = sorted({int(v) for v in values[invalid]})[:5]
        raise StrategyContractError(f"positions must be 0 or 1; found {examples}")
    return positions


class Strategy(ABC):
    """Base class for every strategy. Subclasses implement :meth:`_generate_positions` only."""

    def __init__(self, name: str, params: Mapping[str, Any]):
        if not isinstance(name, str) or not name.strip():
            raise StrategyContractError("strategy name must be a non-empty string")
        if not isinstance(params, Mapping):
            raise StrategyContractError(f"params must be a mapping, got {type(params).__name__}")
        self._name = name
        self._params = MappingProxyType(dict(params))      # read-only view of an owned copy

    @property
    def name(self) -> str:
        return self._name

    @property
    def params(self) -> Mapping[str, Any]:
        """Parameters from ``config/strategies.yaml`` (read-only; never hard-coded)."""
        return self._params

    def generate_positions(self, signals: pd.DataFrame) -> pd.Series:
        """Validated target positions in {0, 1}, one per input session (see the module docstring)."""
        validate_signals(signals)
        positions = self._generate_positions(signals.copy(deep=True))
        return validate_positions(positions, signals.index)

    @abstractmethod
    def _generate_positions(self, signals: pd.DataFrame) -> pd.Series:
        """Targets for every session of ``signals`` (a private copy), using data up to and including each close."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}(name={self._name!r})"
