"""INDEPENDENT reference generator for the M2 indicator fixtures (M2-A1). Run once; its output CSV is committed.

    .\\.venv\\Scripts\\python.exe -I tests\\fixtures\\m2\\generate_indicator_reference.py

Deliberately independent of the implementation under test: it imports nothing from ``atrp`` and uses no numpy or
pandas. Every value is computed in exact rational arithmetic (``fractions.Fraction``) on the exact binary values of the
float inputs the implementation will read, with plain loops over explicit windows (no running sums); square roots use
``decimal`` at 60 digits. Only the final value is rounded to a float (``repr`` = shortest round-trip form).

Definitions (D45, D50; valid rows only, missing closes skipped, no forward-fill; D50 C4):
- SMA(w): mean of the last w valid closes; defined from the w-th valid close.
- Bollinger(w, k, ddof=0): middle = SMA(w); sigma = sqrt(sum((x - mean)^2) / w); upper/lower = middle +/- k*sigma.
- Wilder RSI(n): changes between consecutive valid closes; first average gain/loss = simple mean of the first n
  changes (at the (n+1)-th valid close); then avg = (avg_prev*(n-1) + current)/n. RSI = 100*G/(G+L);
  G = L = 0 -> 50 (D45 M2-D3); L = 0 < G -> 100 (D50 P5b).
"""
from __future__ import annotations

import csv
from decimal import Decimal, getcontext
from fractions import Fraction
from pathlib import Path

getcontext().prec = 60
OUT = Path(__file__).with_name("indicator_reference.csv")


def lcg(seed: int):
    x = seed
    while True:
        x = (1103515245 * x + 12345) % (2 ** 31)
        yield x


def series_trend_noise() -> list[str | None]:
    """260 sessions of a deterministic paisa-precision random walk with missing (unverified) sessions."""
    g, price, out = lcg(20261113), 100000, []          # price in paisa
    for i in range(260):
        step = next(g) % 401 - 200                      # -2.00 .. +2.00 rupees
        price = max(1000, price + step)
        out.append(None if i in (7, 8, 61, 150, 151, 152, 230) else f"{price // 100}.{price % 100:02d}")
    return out


def series_flat_up_down() -> list[str | None]:
    """30 flat sessions (flat RSI = 50, sigma = 0), 25 strictly rising (zero loss: RSI 100), 25 falling (RSI 0
    until the first rise), a single gap, then mixed."""
    out = ["250.00"] * 30
    out += [f"{250 + 0.5 * (i + 1):.2f}" for i in range(25)]
    out += [None]
    out += [f"{262.5 - 0.75 * (i + 1):.2f}" for i in range(25)]
    out += ["244.10", "244.10", "246.35", "243.90", "245.00"]
    return out


def series_short() -> list[str | None]:
    """Fewer valid closes than any warm-up except SMA(3)-style checks: 12 values, one gap."""
    return ["10.00", "10.50", None, "10.25", "10.75", "11.00", "10.90", "10.95", "11.20", "11.10", "11.40", "11.30"]


SERIES = {"trend_noise": series_trend_noise(), "flat_up_down": series_flat_up_down(), "short": series_short()}


def exact(s: str) -> Fraction:
    return Fraction(float(s))                           # the exact binary value the implementation reads


def sqrt_fraction(q: Fraction) -> Decimal:
    return (Decimal(q.numerator) / Decimal(q.denominator)).sqrt()


def ref_sma(vals: list[Fraction | None], w: int) -> list[Fraction | None]:
    out, seen = [], []
    for v in vals:
        if v is None:
            out.append(None)
            continue
        seen.append(v)
        if len(seen) < w:
            out.append(None)
        else:
            window = seen[-w:]
            total = Fraction(0)
            for x in window:
                total += x
            out.append(total / w)
    return out


def ref_bollinger(vals, w: int, k: int) -> list[tuple[Decimal, Decimal, Decimal] | None]:
    out, seen = [], []
    for v in vals:
        if v is None:
            out.append(None)
            continue
        seen.append(v)
        if len(seen) < w:
            out.append(None)
            continue
        window = seen[-w:]
        mean = sum(window, Fraction(0)) / w
        var = sum(((x - mean) ** 2 for x in window), Fraction(0)) / w            # population (ddof = 0)
        mid = Decimal(mean.numerator) / Decimal(mean.denominator)
        sd = sqrt_fraction(var)
        out.append((mid, mid + k * sd, mid - k * sd))
    return out


def ref_rsi(vals, n: int) -> list[Fraction | None]:
    out, prev, gains, losses, g, l = [], None, [], [], None, None
    for v in vals:
        if v is None:
            out.append(None)
            continue
        if prev is None:
            prev = v
            out.append(None)
            continue
        d = v - prev
        prev = v
        gain, loss = (d if d > 0 else Fraction(0)), (-d if d < 0 else Fraction(0))
        if g is None:
            gains.append(gain)
            losses.append(loss)
            if len(gains) < n:
                out.append(None)
                continue
            g, l = sum(gains, Fraction(0)) / n, sum(losses, Fraction(0)) / n
        else:
            g, l = (g * (n - 1) + gain) / n, (l * (n - 1) + loss) / n
        if g == 0 and l == 0:
            out.append(Fraction(50))
        elif l == 0:
            out.append(Fraction(100))
        else:
            out.append(100 * g / (g + l))
    return out


def fmt(x) -> str:
    if x is None:
        return ""
    return repr(float(x))       # float(Fraction) and float(Decimal) both give the nearest float


def build_rows() -> list[dict]:
    rows = []
    for sid, raw in SERIES.items():
        vals = [None if s is None else exact(s) for s in raw]
        sma3, sma50, sma200 = ref_sma(vals, 3), ref_sma(vals, 50), ref_sma(vals, 200)
        rsi14, rsi2 = ref_rsi(vals, 14), ref_rsi(vals, 2)
        bb20 = ref_bollinger(vals, 20, 2)
        for i, s in enumerate(raw):
            b = bb20[i]
            rows.append({"series": sid, "i": i, "close": s or "", "sma3": fmt(sma3[i]), "sma50": fmt(sma50[i]),
                         "sma200": fmt(sma200[i]), "rsi2": fmt(rsi2[i]), "rsi14": fmt(rsi14[i]),
                         "bb20_mid": fmt(b[0]) if b else "", "bb20_up": fmt(b[1]) if b else "",
                         "bb20_low": fmt(b[2]) if b else ""})
    return rows


def main() -> None:
    rows = build_rows()
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT.name}")


if __name__ == "__main__":
    main()
