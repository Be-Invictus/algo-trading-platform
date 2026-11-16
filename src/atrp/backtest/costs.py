"""Schedule A cost configuration (PLANNING §6.1, D13, D31): strict loader and provenance view.

S3 scope: load and validate ``config/costs/standardized.yaml``. M3 (2026-11-16): ``CostModel`` / ``CostBreakdown``
implement the cost arithmetic with the D53 convention (components at full precision in ``Decimal``, aggregated, only
the total rounded once to Rs 0.01 with ROUND_HALF_UP). The schedule file and its values are not changed.

Validation (every accepted file maps to the approved Schedule A semantics):
- exactly the seven §6.1 components, each with its fixed category, basis and sides (delivery semantics);
- GST base exactly {brokerage, exchange_txn, sebi_fee}; the DP charge is GST-inclusive and outside the GST base;
- labels: ``primary_verified`` needs ``verified_by`` (``student`` or ``claude_code_webfetch``), a URL and a check
  date; ``secondary_only`` must have ``verified_by: null``; ``substituted_schedule_a`` is Schedule B only and refused;
- slippage: ``bps_per_side`` >= 0, label ``modelling_assumption``, scales with ``cost_scale``;
- no defaults, no coercion; unknown, missing and duplicate keys are errors.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from numbers import Integral
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal

import yaml

from atrp.common.config import PROJECT_ROOT, ConfigError, _UniqueKeySafeLoader, file_sha256

if TYPE_CHECKING:
    from atrp.backtest.execution import ExecutionConfig

DEFAULT_STANDARDIZED_PATH = PROJECT_ROOT / "config" / "costs" / "standardized.yaml"
SCHEMA_VERSION = 1
STATUSES = ("draft_pending_student_verification", "frozen")
RATE_LABELS = ("primary_verified", "secondary_only")
VERIFIERS = ("student", "claude_code_webfetch")
GST_BASE = ("brokerage", "exchange_txn", "sebi_fee")

# component -> (category, basis, sides, extra keys)
_SPEC: dict[str, tuple[str, str, tuple[str, ...], set[str]]] = {
    "brokerage": ("broker_dependent", "fraction_of_turnover", ("buy", "sell"), set()),
    "stt": ("statutory_universal", "fraction_of_turnover", ("buy", "sell"), set()),
    "stamp_duty": ("statutory_universal", "fraction_of_turnover", ("buy",), set()),
    "exchange_txn": ("exchange_universal", "fraction_of_turnover", ("buy", "sell"), set()),
    "sebi_fee": ("regulatory_universal", "inr_per_crore_turnover", ("buy", "sell"), set()),
    "gst": ("statutory_universal", "fraction_of_gst_base", ("buy", "sell"), {"gst_base"}),
    "dp_charge": ("broker_dependent", "inr_per_scrip_per_sell_day", ("sell",), {"gst_inclusive"}),
}
_COMMON = {"category", "basis", "value", "sides", "label", "verified_by", "source", "url", "checked_on"}
_TOP = {"schema_version", "schedule_id", "status", "segment", "reference_broker", "sources_checked_on", "components",
        "slippage"}
_SLIP = {"bps_per_side", "applied_as", "scales_with_cost_scale", "label", "approved_on", "rationale"}
_MAX = {"fraction_of_turnover": 0.01, "fraction_of_gst_base": 1.0, "inr_per_crore_turnover": 1e5,
        "inr_per_scrip_per_sell_day": 1e3}


@dataclass(frozen=True)
class CostComponent:
    name: str
    category: str
    basis: str
    value: float
    sides: tuple[str, ...]
    label: str
    verified_by: str | None
    source: str
    url: str
    checked_on: date


@dataclass(frozen=True)
class CostSchedule:
    path: Path
    sha256: str
    schedule_id: str
    status: str
    segment: str
    reference_broker: str
    components: Mapping[str, CostComponent]
    gst_base: tuple[str, ...]
    dp_gst_inclusive: bool
    slippage_bps_per_side: float
    slippage_label: str

    def provenance(self) -> dict[str, str]:
        """Component -> label (for CostBreakdown and every results table), plus slippage."""
        out = {n: c.label for n, c in self.components.items()}
        out["slippage"] = self.slippage_label
        return out

    def unverified(self) -> list[str]:
        """Components still ``secondary_only`` (a reported limitation)."""
        return [n for n, c in self.components.items() if c.label == "secondary_only"]


def _keys(raw: Mapping[str, Any], expected: set[str], where: str) -> None:
    missing, unknown = sorted(expected - set(raw)), sorted(set(raw) - expected)
    if missing:
        raise ConfigError(f"{where}: missing required key(s) {missing}")
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {unknown}")


def _text(v: Any, where: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise ConfigError(f"{where} must be a non-empty string")
    return v


def _number(v: Any, where: str, hi: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= hi:
        raise ConfigError(f"{where} must be a finite number in [0, {hi}], got {v!r}")
    return float(v)


def _component(name: str, raw: Any, where: str) -> CostComponent:
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping")
    category, basis, sides, extra = _SPEC[name]
    _keys(raw, _COMMON | extra, where)
    if raw["category"] != category:
        raise ConfigError(f"{where}.category must be {category!r}, got {raw['category']!r}")
    if raw["basis"] != basis:
        raise ConfigError(f"{where}.basis must be {basis!r}, got {raw['basis']!r}")
    if not isinstance(raw["sides"], list) or tuple(raw["sides"]) != sides:
        raise ConfigError(f"{where}.sides must be {list(sides)}, got {raw['sides']!r}")
    value = _number(raw["value"], f"{where}.value", _MAX[basis])
    label = raw["label"]
    if label not in RATE_LABELS:
        raise ConfigError(f"{where}.label must be one of {RATE_LABELS} (Schedule A), got {label!r}")
    vb = raw["verified_by"]
    if label == "primary_verified" and vb not in VERIFIERS:
        raise ConfigError(f"{where}: primary_verified needs verified_by in {VERIFIERS}, got {vb!r}")
    if label == "secondary_only" and vb is not None:
        raise ConfigError(f"{where}: secondary_only must have verified_by: null")
    url = _text(raw["url"], f"{where}.url")
    if not url.startswith("https://"):
        raise ConfigError(f"{where}.url must be an https URL")
    if type(raw["checked_on"]) is not date:
        raise ConfigError(f"{where}.checked_on must be a date")
    return CostComponent(name, category, basis, value, sides, label, vb, _text(raw["source"], f"{where}.source"), url,
                         raw["checked_on"])


def load_cost_schedule(path: Path | str | None = None) -> CostSchedule:
    """Strictly load Schedule A (``config/costs/standardized.yaml``)."""
    p = Path(path) if path is not None else DEFAULT_STANDARDIZED_PATH
    if not p.is_file():
        raise ConfigError(f"cost schedule not found: {p}")
    try:
        raw = yaml.load(p.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{p.name}: invalid YAML: {exc}") from None
    if not isinstance(raw, dict):
        raise ConfigError(f"{p.name}: top level must be a mapping")
    _keys(raw, _TOP, p.name)
    if type(raw["schema_version"]) is not int or raw["schema_version"] != SCHEMA_VERSION:
        raise ConfigError(f"{p.name}: schema_version must be {SCHEMA_VERSION}")
    fixed = {"schedule_id": "standardized", "segment": "nse_equity_delivery", "reference_broker": "zerodha"}
    for k, v in fixed.items():
        if raw[k] != v:
            raise ConfigError(f"{p.name}: {k} must be {v!r}, got {raw[k]!r}")
    if raw["status"] not in STATUSES:
        raise ConfigError(f"{p.name}: status must be one of {STATUSES}")
    if type(raw["sources_checked_on"]) is not date:
        raise ConfigError(f"{p.name}: sources_checked_on must be a date")
    comps = raw["components"]
    if not isinstance(comps, dict):
        raise ConfigError(f"{p.name}: components must be a mapping")
    _keys(comps, set(_SPEC), f"{p.name}: components")
    parsed = {n: _component(n, comps[n], f"{p.name}: components.{n}") for n in _SPEC}
    gst = comps["gst"]["gst_base"]
    if not isinstance(gst, list) or sorted(gst) != sorted(GST_BASE) or len(gst) != len(GST_BASE):
        raise ConfigError(f"{p.name}: gst.gst_base must be exactly {list(GST_BASE)} (§6.1), got {gst!r}")
    if comps["dp_charge"]["gst_inclusive"] is not True:
        raise ConfigError(f"{p.name}: dp_charge.gst_inclusive must be true (§6.1: no further GST)")
    s = raw["slippage"]
    if not isinstance(s, dict):
        raise ConfigError(f"{p.name}: slippage must be a mapping")
    _keys(s, _SLIP, f"{p.name}: slippage")
    bps = _number(s["bps_per_side"], f"{p.name}: slippage.bps_per_side", 1000.0)
    if s["label"] != "modelling_assumption":
        raise ConfigError(f"{p.name}: slippage.label must be 'modelling_assumption'")
    if s["scales_with_cost_scale"] is not True:
        raise ConfigError(f"{p.name}: slippage.scales_with_cost_scale must be true (§6.1 sensitivity)")
    if type(s["approved_on"]) is not date:
        raise ConfigError(f"{p.name}: slippage.approved_on must be a date")
    _text(s["applied_as"], f"{p.name}: slippage.applied_as")
    _text(s["rationale"], f"{p.name}: slippage.rationale")
    return CostSchedule(p, file_sha256(p), raw["schedule_id"], raw["status"], raw["segment"], raw["reference_broker"],
                        MappingProxyType(parsed), tuple(gst), True, bps, s["label"])


# ====================================================================== M3 cost arithmetic (D53)

PAISA = Decimal("0.01")
_CRORE = Decimal(10_000_000)


class CostError(ValueError):
    """Invalid cost request (side, quantity, price, mismatched schedule)."""


def _dec(x: float | int) -> Decimal:
    """Exact decimal of a number's shortest repr (0.0000307 -> Decimal('0.0000307'), not its binary expansion)."""
    return Decimal(x) if isinstance(x, int) and not isinstance(x, bool) else Decimal(repr(float(x)))


def round_total(total: Decimal) -> Decimal:
    """D53: the only rounding step - nearest paisa (Rs 0.01), ROUND_HALF_UP."""
    return total.quantize(PAISA, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class CostBreakdown:
    """PLANNING §3 M3. Components are unrounded (full precision, after cost_scale); ``total`` is rounded once (D53)."""
    side: str
    quantity: int
    price: float
    trade_date: date
    brokerage: Decimal
    stt: Decimal
    stamp_duty: Decimal
    exchange_txn: Decimal
    sebi_fee: Decimal
    gst: Decimal
    dp_charge: Decimal
    unrounded_total: Decimal
    total: Decimal                       # rounded to Rs 0.01, ROUND_HALF_UP (D53)
    provenance: Mapping[str, str]        # component -> primary_verified | secondary_only
    reference_broker: str
    cost_scale: float

    @property
    def total_inr(self) -> float:
        """The rounded total as the float used by sizing and by the ledger debit/credit (one value for both)."""
        return float(self.total)


class CostModel:
    """Schedule A cost model (§6.1), built from the loaded schedule and the run's ``ExecutionConfig``.

    Per trade: turnover T = quantity x fill price; fraction-of-turnover components = rate x T; SEBI fee = (Rs per
    crore) x T / 1e7; GST = rate x (brokerage + exchange_txn + sebi_fee); DP charge = flat Rs per scrip per sell day
    (GST-inclusive; the engine makes at most one sell fill per stock per session, so it is charged once per sell call).
    Every component is multiplied by ``cost_scale`` (§6.1: 0x is frictionless). No intermediate rounding; only the
    aggregate is rounded (D53).
    """

    def __init__(self, schedule: CostSchedule, config: ExecutionConfig):
        if config.cost_schedule_id != schedule.schedule_id:
            raise CostError(f"ExecutionConfig cost_schedule_id {config.cost_schedule_id!r} does not match schedule "
                            f"{schedule.schedule_id!r}")
        self.schedule = schedule
        self.cost_scale = config.cost_scale
        self._scale = _dec(config.cost_scale)
        self._rate = {n: _dec(c.value) for n, c in schedule.components.items()}
        self._sides = {n: c.sides for n, c in schedule.components.items()}
        self._provenance = MappingProxyType({n: c.label for n, c in schedule.components.items()})

    def cost(self, side: Literal["buy", "sell"], quantity: int, price: float, trade_date: date) -> CostBreakdown:
        if side not in ("buy", "sell"):
            raise CostError(f"side must be 'buy' or 'sell', got {side!r}")
        if isinstance(quantity, bool) or not isinstance(quantity, Integral) or int(quantity) <= 0:
            raise CostError(f"quantity must be a positive integer, got {quantity!r}")
        if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0:
            raise CostError(f"price must be a finite number > 0, got {price!r}")
        if not isinstance(trade_date, date):
            raise CostError(f"trade_date must be a date, got {trade_date!r}")
        q = int(quantity)
        turnover = Decimal(q) * _dec(price)
        zero = Decimal(0)

        def on(name: str) -> bool:
            return side in self._sides[name]

        comp: dict[str, Decimal] = {}
        for name in ("brokerage", "stt", "stamp_duty", "exchange_txn"):
            comp[name] = self._rate[name] * turnover if on(name) else zero
        comp["sebi_fee"] = self._rate["sebi_fee"] * turnover / _CRORE if on("sebi_fee") else zero
        gst_base = sum((comp[n] for n in self.schedule.gst_base), zero)
        comp["gst"] = self._rate["gst"] * gst_base if on("gst") else zero
        comp["dp_charge"] = self._rate["dp_charge"] if on("dp_charge") else zero
        comp = {n: v * self._scale for n, v in comp.items()}        # scale every component (§6.1)
        unrounded = sum(comp.values(), zero)
        return CostBreakdown(side, q, float(price), trade_date, comp["brokerage"], comp["stt"], comp["stamp_duty"],
                             comp["exchange_txn"], comp["sebi_fee"], comp["gst"], comp["dp_charge"], unrounded,
                             round_total(unrounded), self._provenance, self.schedule.reference_broker,
                             self.cost_scale)
