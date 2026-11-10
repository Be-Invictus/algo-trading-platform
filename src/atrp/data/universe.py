"""Universe-reduction fallback rule (D41, approved 2026-11-10).

Default: all constituents of the snapshot are studied. A stock is excluded only if the provider
has no usable data for it, or it has fewer than ``min_valid_sessions`` valid sessions after the
``indicator_warmup_sessions`` warm-up (excluded corporate-action periods don't count). That check
needs downloaded data and is applied in Module 1 validation; this module holds the parts that
must be fixed *before* any data is seen:

- the **selection order**: a seeded random permutation of the snapshot's ISINs, frozen in
  ``config/universe_order.yaml``;
- the **runtime reduction**: only in the fixed steps 50 -> 40 -> 30 -> 20 (never below 20), and
  only when a measured runtime estimate requires it. The selected universe is the first N stocks
  of the frozen order that are not excluded by the data rule, identical for every strategy and
  hypothesis.

Nothing here uses prices, returns, Sharpe ratios or any other result.

Order method: the ISINs are sorted, then ordered by ``SHA-256("<seed>:<ISIN>")``. This is a
seeded random permutation that depends only on the seed and the ISIN set (not on input order or
the Python/NumPy version), so anyone can recompute it by hand.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml

from atrp.data.constituents import isin_is_valid

ORDER_METHOD = "sort ISINs ascending; then order by sha256('<seed>:<ISIN>') hex digest ascending"
REDUCTION_STEPS = (50, 40, 30, 20)   # D41
MIN_UNIVERSE = 20                    # D41: never below 20
# D41 (2): the only predefined reasons a stock may be excluded (data quality / history only).
EXCLUSION_REASONS = frozenset({"no_usable_data", "insufficient_valid_sessions"})


class UniverseOrderError(ValueError):
    """The selection-order file is missing, malformed or inconsistent with its own inputs."""


@dataclass(frozen=True)
class OrderEntry:
    rank: int
    isin: str
    yahoo_ticker: str


@dataclass(frozen=True)
class UniverseOrder:
    seed: int
    snapshot_id: int
    snapshot_as_of_date: str
    snapshot_file_sha256: str
    method: str
    entries: tuple[OrderEntry, ...]

    @property
    def isins(self) -> list[str]:
        return [e.isin for e in self.entries]


def _order_key(seed: int, isin: str) -> str:
    return hashlib.sha256(f"{seed}:{isin}".encode("ascii")).hexdigest()


def selection_order(isins: Iterable[str], seed: int) -> list[str]:
    """Return the D41 selection order of ``isins`` for ``seed`` (see module docstring).

    Raises:
        ValueError: duplicate or invalid ISINs, or a negative seed.
    """
    items = list(isins)
    if seed < 0:
        raise ValueError("seed must be >= 0")
    if len(set(items)) != len(items):
        raise ValueError("duplicate ISINs")
    bad = [i for i in items if not isin_is_valid(i)]
    if bad:
        raise ValueError(f"invalid ISINs: {bad}")
    return sorted(sorted(items), key=lambda i: _order_key(seed, i))


@dataclass(frozen=True)
class UniverseSelection:
    """Result of applying D41 at one step, including every stock skipped and why."""
    step: int
    selected: tuple[str, ...]
    skipped: tuple[tuple[int, str, str], ...]   # (rank in frozen order, ISIN, reason) passed over
    excluded: tuple[tuple[int, str, str], ...]  # every excluded stock (rank, ISIN, reason)


def select_universe(order: Sequence[str], step: int, *, excluded: Mapping[str, str] | None = None,
                    steps: Sequence[int] = REDUCTION_STEPS) -> UniverseSelection:
    """Apply D41 at ``step``: the first ``step`` ISINs of the frozen order that are not excluded by
    the predefined data rule. Fewer are selected only if fewer remain.

    ``excluded`` maps ISIN -> reason, which must be one of ``EXCLUSION_REASONS`` (data quality or
    history only; never a performance result). ``skipped`` lists the excluded stocks the
    selection passed over to reach ``step`` stocks; ``excluded`` lists all of them. Because every
    step takes a prefix of the same filtered order, the 20-stock universe is always inside the
    30, the 30 inside the 40, and so on.

    Raises:
        ValueError: ``step`` is not one of the fixed steps or is below the floor; an excluded
            ISIN is not in the order; or a reason is not a predefined one.
    """
    if step not in steps:
        raise ValueError(f"step {step} is not one of the fixed D41 steps {list(steps)}")
    if step < MIN_UNIVERSE:
        raise ValueError(f"step {step} is below the D41 floor of {MIN_UNIVERSE}")
    ex = dict(excluded or {})
    unknown = set(ex) - set(order)
    if unknown:
        raise ValueError(f"excluded ISINs not in the order: {sorted(unknown)}")
    bad = {i: r for i, r in ex.items() if r not in EXCLUSION_REASONS}
    if bad:
        raise ValueError(f"exclusion reasons must be one of {sorted(EXCLUSION_REASONS)}: {bad}")
    rank = {isin: r for r, isin in enumerate(order, start=1)}
    selected = [i for i in order if i not in ex][:step]
    cutoff = rank[selected[-1]] if selected else 0
    if len(selected) < step:          # ran out: every excluded stock was passed over
        cutoff = len(order)
    all_ex = tuple(sorted((rank[i], i, r) for i, r in ex.items()))
    return UniverseSelection(step=step, selected=tuple(selected),
                             skipped=tuple(e for e in all_ex if e[0] <= cutoff), excluded=all_ex)


def render_order_file(order: UniverseOrder) -> str:
    """Render the frozen order as YAML (with a header explaining its status)."""
    lines = [
        "# D41 universe selection order (approved 2026-11-10). FROZEN: generated once by",
        "# scripts/freeze_universe_order.py before the study's price download (M1c) and before any results.",
        "# Used only if a measured runtime estimate forces a reduction (50 -> 40 -> 30 -> 20, never < 20):",
        "# take the first N stocks in this order that are not excluded by the D41 data rule.",
        "# Never edit by hand; a change is a dated preregistration amendment.",
        f"seed: {order.seed}",
        f"snapshot_id: {order.snapshot_id}",
        f'snapshot_as_of_date: "{order.snapshot_as_of_date}"',
        f'snapshot_file_sha256: "{order.snapshot_file_sha256}"',
        f'method: "{order.method}"',
        "order:",
    ]
    lines += [f'  - {{rank: {e.rank}, isin: "{e.isin}", ticker: "{e.yahoo_ticker}"}}' for e in order.entries]
    return "\n".join(lines) + "\n"


def load_order_file(path: Path | str, *, expected_seed: int, expected_size: int) -> UniverseOrder:
    """Load and verify the frozen order: seed, size, ranks, and that the order equals a fresh
    recomputation from its own ISINs (so a hand edit is detected).

    Raises:
        UniverseOrderError: on any inconsistency.
    """
    p = Path(path)
    if not p.is_file():
        raise UniverseOrderError(f"order file not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    keys = {"seed", "snapshot_id", "snapshot_as_of_date", "snapshot_file_sha256", "method", "order"}
    if not isinstance(raw, dict) or set(raw) != keys:
        raise UniverseOrderError(f"{p}: expected keys {sorted(keys)}")
    if raw["seed"] != expected_seed:
        raise UniverseOrderError(f"{p}: seed {raw['seed']} != seeds.global {expected_seed}")
    if raw["method"] != ORDER_METHOD:
        raise UniverseOrderError(f"{p}: unexpected method {raw['method']!r}")
    try:
        entries = tuple(OrderEntry(int(e["rank"]), str(e["isin"]), str(e["ticker"])) for e in raw["order"])
    except (KeyError, TypeError, ValueError) as exc:
        raise UniverseOrderError(f"{p}: malformed order entries: {exc}") from exc
    if len(entries) != expected_size:
        raise UniverseOrderError(f"{p}: {len(entries)} entries, expected {expected_size}")
    if [e.rank for e in entries] != list(range(1, len(entries) + 1)):
        raise UniverseOrderError(f"{p}: ranks must be 1..{len(entries)} in order")
    isins = [e.isin for e in entries]
    try:
        recomputed = selection_order(isins, expected_seed)
    except ValueError as exc:
        raise UniverseOrderError(f"{p}: {exc}") from exc
    if recomputed != isins:
        raise UniverseOrderError(f"{p}: order does not match the D41 recomputation (edited by hand?)")
    return UniverseOrder(seed=raw["seed"], snapshot_id=int(raw["snapshot_id"]),
                         snapshot_as_of_date=str(raw["snapshot_as_of_date"]),
                         snapshot_file_sha256=str(raw["snapshot_file_sha256"]),
                         method=raw["method"], entries=entries)
