"""D41 tests: universe-reduction configuration, frozen selection order and selection rule."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import pytest
import yaml

from atrp.common.config import ConfigError, load_settings
from atrp.data.constituents import parse_constituent_csv
from atrp.data.universe import (MIN_UNIVERSE, ORDER_METHOD, REDUCTION_STEPS, OrderEntry, UniverseOrder,
                                UniverseOrderError, exclusion_map, load_exclusions, load_order_file,
                                render_order_file,
                                select_universe, selection_order)

from atrp.common.config import DEFAULT_SETTINGS_PATH

BASE = yaml.safe_load(DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8"))


def variant(tmp_path: Path, section: str, key: str, value) -> Path:
    data = copy.deepcopy(BASE)
    data[section][key] = value
    p = tmp_path / "settings.yaml"
    p.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return p


def load(p: Path, tmp_path: Path):
    return load_settings(p, root=tmp_path)


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "ind_nifty50list_20261110.csv"
SEED = 20261111


@pytest.fixture(scope="module")
def members():
    rows = parse_constituent_csv(FIXTURE.read_bytes(), expected_size=50)
    return {r.isin: r.yahoo_ticker for r in rows}


@pytest.fixture(scope="module")
def order(members):
    return selection_order(members, SEED)


# ---------------------------------------------------------------- configuration

def test_settings_carry_approved_d41_values():
    s = load_settings()
    ur = s.universe_reduction
    assert (ur.indicator_warmup_sessions, ur.min_valid_sessions, ur.steps) == (200, 252, (50, 40, 30, 20))
    assert ur.order_file.name == "universe_order.yaml" and ur.order_file.is_absolute()


@pytest.mark.parametrize("key,value", [
    ("indicator_warmup_sessions", 100), ("min_valid_sessions", 200), ("steps", [50, 40, 30, 10]),
    ("steps", [50, 30, 20]), ("steps", [40, 50, 30, 20]), ("steps", []), ("steps", "50,40"),
    ("min_valid_sessions", "252"), ("order_file", r"C:\order.yaml"),
])
def test_d41_values_cannot_be_changed_silently(tmp_path, key, value):
    with pytest.raises(ConfigError):
        load(variant(tmp_path, "universe_reduction", key, value), tmp_path)


def test_universe_reduction_section_required(tmp_path):
    data = {k: v for k, v in BASE.items() if k != "universe_reduction"}
    p = tmp_path / "s.yaml"
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="universe_reduction"):
        load(p, tmp_path)


def test_steps_must_start_at_expected_constituents(tmp_path):
    with pytest.raises(ConfigError):
        load(variant(tmp_path, "universe", "expected_constituents", 51), tmp_path)


# ---------------------------------------------------------------- selection order

def test_order_is_a_permutation_and_reproducible(members, order):
    assert sorted(order) == sorted(members)
    assert selection_order(list(members), SEED) == order
    assert selection_order(reversed(list(members)), SEED) == order  # independent of input order


def test_order_matches_the_documented_method_by_hand(members, order):
    by_hand = sorted(sorted(members), key=lambda i: hashlib.sha256(f"{SEED}:{i}".encode()).hexdigest())
    assert order == by_hand


def test_order_depends_on_seed_and_is_not_alphabetical(members, order):
    assert selection_order(members, SEED + 1) != order
    assert order != sorted(members)


@pytest.mark.parametrize("bad", [["INE002A01018", "INE002A01018"], ["INE002A01019"], ["X"]])
def test_order_rejects_duplicate_or_invalid_isins(bad):
    with pytest.raises(ValueError):
        selection_order(bad, SEED)


def test_negative_seed_rejected(members):
    with pytest.raises(ValueError):
        selection_order(members, -1)


# ---------------------------------------------------------------- selection rule

@pytest.mark.parametrize("step", REDUCTION_STEPS)
def test_selection_takes_prefix_of_frozen_order(order, step):
    sel = select_universe(order, step)
    assert list(sel.selected) == order[:step] and sel.skipped == () and sel.excluded == ()


def test_smaller_universes_are_nested(order):
    sets = [set(select_universe(order, s).selected) for s in REDUCTION_STEPS]
    assert all(a >= b for a, b in zip(sets, sets[1:]))


def test_nested_universes_preserved_with_exclusions(order):
    ex = {order[2]: "no_usable_data", order[25]: "insufficient_valid_sessions",
          order[45]: "insufficient_valid_sessions"}
    sels = [select_universe(order, s, excluded=ex) for s in REDUCTION_STEPS]
    sets = [set(s.selected) for s in sels]
    assert all(a >= b for a, b in zip(sets, sets[1:]))
    assert [len(s.selected) for s in sels] == [47, 40, 30, 20]


def test_data_excluded_stocks_are_skipped_and_next_in_order_taken(order):
    ex = {order[0]: "no_usable_data", order[5]: "insufficient_valid_sessions"}
    sel = select_universe(order, 20, excluded=ex)
    assert len(sel.selected) == 20 and not set(ex) & set(sel.selected)
    assert list(sel.selected) == [i for i in order if i not in ex][:20]
    assert sel.selected[-1] == order[21]  # two skipped, so the 22nd stock in the order is taken


def test_every_skipped_stock_is_recorded_with_rank_and_reason(order):
    ex = {order[0]: "no_usable_data", order[5]: "insufficient_valid_sessions",
          order[40]: "insufficient_valid_sessions"}
    sel = select_universe(order, 20, excluded=ex)
    assert sel.skipped == ((1, order[0], "no_usable_data"), (6, order[5], "insufficient_valid_sessions"))
    assert sel.excluded == sel.skipped + ((41, order[40], "insufficient_valid_sessions"),)


def test_fewer_returned_only_if_fewer_remain(order):
    ex = {i: "no_usable_data" for i in order[:3]}
    sel = select_universe(order, 50, excluded=ex)
    assert len(sel.selected) == 47 and len(sel.skipped) == 3


@pytest.mark.parametrize("reason", ["low_sharpe", "poor_performance", "", "manual"])
def test_only_predefined_exclusion_reasons_allowed(order, reason):
    with pytest.raises(ValueError, match="reasons"):
        select_universe(order, 50, excluded={order[0]: reason})


@pytest.mark.parametrize("step", [45, 25, 10, 0, 51])
def test_only_fixed_steps_allowed(order, step):
    with pytest.raises(ValueError):
        select_universe(order, step)


def test_floor_is_20(order):
    assert MIN_UNIVERSE == 20
    with pytest.raises(ValueError, match="floor"):
        select_universe(order, 10, steps=(50, 10))


def test_unknown_excluded_isin_rejected(order):
    with pytest.raises(ValueError, match="not in the order"):
        select_universe(order, 50, excluded={"INE000A00000": "no_usable_data"})


# ---------------------------------------------------------------- frozen order file

def _order_obj(members, order):
    return UniverseOrder(seed=SEED, snapshot_id=1, snapshot_as_of_date="2026-11-10",
                         snapshot_file_sha256="f5ba4027d935ae72879d5c24bbebf0e8439ec8ed504ffdf4175fde69206244b3",
                         method=ORDER_METHOD,
                         entries=tuple(OrderEntry(r, i, members[i]) for r, i in enumerate(order, 1)))


def test_render_and_load_round_trip(tmp_path, members, order):
    p = tmp_path / "o.yaml"
    obj = _order_obj(members, order)
    p.write_text(render_order_file(obj), encoding="utf-8")
    assert load_order_file(p, expected_seed=SEED, expected_size=50) == obj


def test_hand_edited_order_is_detected(tmp_path, members, order):
    swapped = [order[1], order[0]] + order[2:]
    obj = _order_obj(members, order)
    obj = UniverseOrder(**{**obj.__dict__, "entries": tuple(
        OrderEntry(r, i, members[i]) for r, i in enumerate(swapped, 1))})
    p = tmp_path / "o.yaml"
    p.write_text(render_order_file(obj), encoding="utf-8")
    with pytest.raises(UniverseOrderError, match="recomputation"):
        load_order_file(p, expected_seed=SEED, expected_size=50)


def test_wrong_seed_or_size_rejected(tmp_path, members, order):
    p = tmp_path / "o.yaml"
    p.write_text(render_order_file(_order_obj(members, order)), encoding="utf-8")
    with pytest.raises(UniverseOrderError, match="seed"):
        load_order_file(p, expected_seed=SEED + 1, expected_size=50)
    with pytest.raises(UniverseOrderError, match="entries"):
        load_order_file(p, expected_seed=SEED, expected_size=49)


EXCL = Path(__file__).resolve().parents[2] / "config" / "universe_exclusions.yaml"
TMPV_ISIN = "INE155A01022"


def test_committed_exclusions_exclude_tmpv_only(order):
    ex = load_exclusions(EXCL, order)
    assert [(e.isin, e.ticker, e.reason) for e in ex] == [(TMPV_ISIN, "TMPV.NS", "corporate_action_excluded")]
    assert "option C" in ex[0].decision and "NSE/FAOP/70615" in ex[0].evidence


@pytest.mark.parametrize("step", REDUCTION_STEPS)
def test_tmpv_never_in_any_research_universe(order, step):
    sel = select_universe(order, step, excluded=exclusion_map(load_exclusions(EXCL, order)))
    assert TMPV_ISIN not in sel.selected
    assert (order.index(TMPV_ISIN) + 1, TMPV_ISIN, "corporate_action_excluded") in sel.excluded


def test_full_research_universe_is_49(order):
    sel = select_universe(order, 50, excluded=exclusion_map(load_exclusions(EXCL, order)))
    assert len(sel.selected) == 49


@pytest.mark.parametrize("entry,msg", [
    ({"isin": "INE000A00000", "ticker": "X", "reason": "corporate_action_excluded", "decision": "d", "evidence": "e"},
     "not in the frozen order"),
    ({"isin": TMPV_ISIN, "ticker": "TMPV.NS", "reason": "low_sharpe", "decision": "d", "evidence": "e"},
     "reason must be"),
    ({"isin": TMPV_ISIN, "ticker": "TMPV.NS", "reason": "corporate_action_excluded", "decision": "", "evidence": "e"},
     "required"),
    ({"isin": TMPV_ISIN, "ticker": "TMPV.NS"}, "malformed"),
])
def test_invalid_exclusions_rejected(tmp_path, order, entry, msg):
    p = tmp_path / "x.yaml"
    p.write_text(yaml.safe_dump({"exclusions": [entry]}), encoding="utf-8")
    with pytest.raises(UniverseOrderError, match=msg):
        load_exclusions(p, order)


def test_committed_order_file_is_valid_and_matches_snapshot_fixture(members):
    """The frozen config/universe_order.yaml must equal the D41 order of the M1b snapshot file."""
    s = load_settings()
    frozen = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                             expected_size=s.universe.expected_constituents)
    assert frozen.snapshot_file_sha256 == hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    assert frozen.isins == selection_order(members, s.seeds["global"])
    assert {e.isin: e.yahoo_ticker for e in frozen.entries} == members


# ---------------------------------------------------------------- D41 eligibility file (rule 2)

from atrp.data.universe import d41_exclusion_map, load_d41_eligibility


def _elig(tmp_path, stocks):
    p = tmp_path / "e.yaml"
    p.write_text(yaml.safe_dump({"rule": {"indicator_warmup_sessions": 200, "min_valid_sessions": 252},
                                 "stocks": stocks}), encoding="utf-8")
    return p


def _st(isin, n, **kw):
    after = max(0, n - 200)
    e = dict(ticker=isin, isin=isin, verified_start="2014-01-01", valid_sessions=n, after_warmup=after,
             eligible=after >= 252, reason="" if after >= 252 else "insufficient_valid_sessions")
    e.update(kw)
    return e


def test_d41_file_lists_every_stock_and_keeps_ineligible_listed(tmp_path, order):
    stocks = [_st(i, 3171) for i in order[:-1]] + [_st(order[-1], 243)]
    st = load_d41_eligibility(_elig(tmp_path, stocks), order)
    assert len(st) == len(order) and d41_exclusion_map(st) == {order[-1]: "insufficient_valid_sessions"}
    sel = select_universe(order, 50, excluded=d41_exclusion_map(st))
    assert len(sel.selected) == 49 and sel.excluded[0][1:] == (order[-1], "insufficient_valid_sessions")


def test_d41_threshold_boundary(tmp_path, order):
    stocks = [_st(i, 452) for i in order[:-1]] + [_st(order[-1], 451)]   # 252 passes, 251 fails
    st = load_d41_eligibility(_elig(tmp_path, stocks), order)
    assert [s.eligible for s in st][-2:] == [True, False]


@pytest.mark.parametrize("bad,msg", [
    (dict(eligible=True, reason=""), "inconsistent with the D41 rule"),
    (dict(reason="low_sharpe"), "needs reason"),
    (dict(after_warmup=99), "after_warmup inconsistent"),
])
def test_d41_file_rejects_inconsistent_entries(tmp_path, order, bad, msg):
    stocks = [_st(i, 3171) for i in order[:-1]] + [_st(order[-1], 243, **bad)]
    with pytest.raises(UniverseOrderError, match=msg):
        load_d41_eligibility(_elig(tmp_path, stocks), order)


def test_d41_file_must_cover_the_research_universe_exactly(tmp_path, order):
    with pytest.raises(UniverseOrderError, match="exactly once"):
        load_d41_eligibility(_elig(tmp_path, [_st(i, 3171) for i in order[:-1]]), order)   # one missing
