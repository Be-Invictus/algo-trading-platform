"""M2 U1: the Strategy contract (PLANNING §3, D45, D50) — input and output validation, template method, immutability.

Only the contract is tested here; indicator values and trading rules come in U2/U3. The dummy strategies below are
test doubles, not research strategies.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from atrp.strategies import Strategy, StrategyContractError, validate_positions, validate_signals


def sessions(n: int = 5) -> pd.Index:
    return pd.Index([date(2020, 7, 1) + timedelta(days=i) for i in range(n)], name="session_date")


def signals(n: int = 5, **extra) -> pd.DataFrame:
    idx = sessions(n)
    df = pd.DataFrame({"signal_close": np.linspace(100.0, 104.0, n), "signal_open": np.linspace(99.0, 103.0, n)},
                      index=idx)
    for k, v in extra.items():
        df[k] = v
    return df


class Returns(Strategy):
    """Returns whatever the test supplies (built from the input it receives)."""

    def __init__(self, make, name="dummy", params=None):
        super().__init__(name, params or {"window": 3})
        self.make = make
        self.seen = None

    def _generate_positions(self, sig):
        self.seen = sig
        return self.make(sig)


def ones(sig):
    return pd.Series(1, index=sig.index, dtype="int64")


# ------------------------------------------------------------------------------------------------ valid outputs

def test_valid_positions_pass_and_are_returned_unchanged():
    s = signals()
    out = Returns(lambda sig: pd.Series([0, 1, 1, 0, 1], index=sig.index, dtype="int64")).generate_positions(s)
    assert out.tolist() == [0, 1, 1, 0, 1] and out.dtype == np.int64 and out.index.equals(s.index)


@pytest.mark.parametrize("dtype", ["int8", "int16", "int32", "int64", "uint8"])
def test_any_numpy_integer_dtype_is_accepted(dtype):
    s = signals()
    out = Returns(lambda sig: pd.Series(1, index=sig.index, dtype=dtype)).generate_positions(s)
    assert out.dtype == np.dtype(dtype)


def test_empty_input_gives_empty_valid_output():
    s = signals(0)
    out = Returns(lambda sig: pd.Series([], index=sig.index, dtype="int64")).generate_positions(s)
    assert len(out) == 0


def test_datetime_index_is_supported_when_output_matches():
    s = signals()
    s.index = pd.DatetimeIndex(pd.to_datetime(list(s.index)), name="session_date")
    assert Returns(ones).generate_positions(s).index.equals(s.index)


def test_missing_closes_are_allowed_as_input():                        # D50 C4: unverified sessions = missing rows
    s = signals()
    s.iloc[2, 0] = np.nan
    assert Returns(ones).generate_positions(s).tolist() == [1] * 5


# ------------------------------------------------------------------------------------------------ invalid outputs

@pytest.mark.parametrize("make,msg", [
    (lambda sig: [1] * len(sig), "must be a pandas Series"),
    (lambda sig: np.ones(len(sig), dtype=int), "must be a pandas Series"),
    (lambda sig: pd.DataFrame({"t": 1}, index=sig.index), "must be a pandas Series"),
    (lambda sig: pd.Series(1.0, index=sig.index), "integer dtype"),                       # float 0.0/1.0
    (lambda sig: pd.Series(True, index=sig.index), "integer dtype"),                      # bool
    (lambda sig: pd.Series(1, index=sig.index, dtype="Int64"), "integer dtype"),          # nullable
    (lambda sig: pd.Series("1", index=sig.index), "integer dtype"),                       # strings
    (lambda sig: pd.Series([1.0, np.nan, 0.0, 1.0, 1.0], index=sig.index), "NaN"),
    (lambda sig: pd.Series([1, pd.NA, 0, 1, 1], index=sig.index, dtype="Int64"), "NaN"),
    (lambda sig: pd.Series([0, 1, 2, 1, 0], index=sig.index, dtype="int64"), r"0 or 1; found \[2\]"),
    (lambda sig: pd.Series([0, -1, 1, 1, 0], index=sig.index, dtype="int64"), r"found \[-1\]"),
])
def test_invalid_position_values_or_types_are_refused(make, msg):
    with pytest.raises(StrategyContractError, match=msg):
        Returns(make).generate_positions(signals())


@pytest.mark.parametrize("make,msg", [
    (lambda sig: pd.Series(1, index=sig.index[:-1], dtype="int64"), "length"),            # missing session
    (lambda sig: pd.Series(1, index=sig.index.append(pd.Index([date(2020, 8, 1)])), dtype="int64"), "length"),
    (lambda sig: pd.Series(1, index=pd.Index([d + timedelta(days=1) for d in sig.index]), dtype="int64"),
     "identical"),                                                                        # shifted by one session
    (lambda sig: pd.Series(1, index=sig.index[::-1], dtype="int64"), "identical"),          # reordered
    (lambda sig: pd.Series(1, index=pd.RangeIndex(len(sig)), dtype="int64"), "identical"),  # positional index
    (lambda sig: pd.Series(1, index=pd.DatetimeIndex(pd.to_datetime(list(sig.index))), dtype="int64"),
     "identical"),                                                                        # same days, other dtype
])
def test_mismatched_index_is_refused(make, msg):
    with pytest.raises(StrategyContractError, match=msg):
        Returns(make).generate_positions(signals())


def test_validate_positions_directly():
    idx = sessions(3)
    ok = pd.Series([0, 1, 0], index=idx, dtype="int64")
    assert validate_positions(ok, idx) is ok
    with pytest.raises(StrategyContractError):
        validate_positions(pd.Series([0, 1, 0], index=idx, dtype="float64"), idx)


# ------------------------------------------------------------------------------------------------ invalid inputs

@pytest.mark.parametrize("bad_col", ["exec_close", "stock_return", "factor_F", "level_g", "verified", "close"])
def test_non_signal_columns_are_refused_before_the_strategy_runs(bad_col):
    st = Returns(ones)
    with pytest.raises(StrategyContractError, match="only 'signal_\\*' columns"):
        st.generate_positions(signals(**{bad_col: 1.0}))
    assert st.seen is None                                             # the strategy body never ran


def test_required_signal_close_and_input_shape():
    with pytest.raises(StrategyContractError, match="missing required columns"):
        Returns(ones).generate_positions(signals().drop(columns="signal_close"))
    with pytest.raises(StrategyContractError, match="DataFrame"):
        Returns(ones).generate_positions(pd.Series([1.0, 2.0]))
    dup = signals()
    dup.index = pd.Index([dup.index[0]] * 2 + list(dup.index[2:]), name="session_date")
    with pytest.raises(StrategyContractError, match="unique"):
        Returns(ones).generate_positions(dup)
    with pytest.raises(StrategyContractError, match="increasing"):
        Returns(ones).generate_positions(signals().iloc[::-1])
    with pytest.raises(StrategyContractError, match="only 'signal_\\*'"):
        Returns(ones).generate_positions(signals().rename(columns={"signal_open": 5}))
    assert validate_signals(signals()) is not None


# ------------------------------------------------------------------------------------------------ template method

def test_strategy_receives_a_private_copy_and_cannot_mutate_the_input():
    s = signals()
    before = s.copy(deep=True)

    def mutate(sig):
        sig.loc[:, "signal_close"] = -1.0
        return ones(sig)

    st = Returns(mutate)
    st.generate_positions(s)
    pd.testing.assert_frame_equal(s, before)                            # caller's data unchanged
    assert st.seen is not s


def test_validation_is_deterministic():
    s = signals()
    st = Returns(lambda sig: pd.Series([0, 1, 0, 1, 1], index=sig.index, dtype="int64"))
    a, b = st.generate_positions(s), st.generate_positions(s)
    pd.testing.assert_series_equal(a, b)
    bad = Returns(lambda sig: pd.Series(2, index=sig.index, dtype="int64"))
    for _ in range(2):
        with pytest.raises(StrategyContractError, match=r"found \[2\]"):
            bad.generate_positions(s)


# ------------------------------------------------------------------------------------------------ construction

def test_strategy_is_abstract():
    with pytest.raises(TypeError):
        Strategy("x", {})


def test_name_and_params_validation_and_read_only_params():
    p = {"window": 20}
    st = Returns(ones, name="bollinger_20_2", params=p)
    assert st.name == "bollinger_20_2" and dict(st.params) == {"window": 20}
    with pytest.raises(TypeError):
        st.params["window"] = 5                                         # read-only
    p["window"] = 99
    assert st.params["window"] == 20                                    # owned copy, unaffected by the caller
    for bad in ("", "   ", None, 3):
        with pytest.raises(StrategyContractError, match="name"):
            Returns(ones, name=bad)
    with pytest.raises(StrategyContractError, match="mapping"):
        Strategy.__init__(Returns(ones), "x", [("window", 3)])
    assert "bollinger_20_2" in repr(st)
