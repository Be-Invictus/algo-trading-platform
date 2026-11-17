"""M4 T4 (start): stationary date-block bootstrap index sampling and panel resampling (PLANNING §6.6.7, D24).

Implements only the resampling mechanics fixed in §6.6.7; no statistic, bound or decision rule is computed here:

- **stationary bootstrap** (Politis & Romano, 1994): block lengths are geometric with mean ``L`` (a new block starts
  at each position with probability ``p = 1 / L``; a new block starts at a uniformly drawn session index);
- **identical blocks across stocks**: one index sequence per replicate, drawn on the common session calendar of the
  evaluation window and applied unchanged to every stock and to both strategies of a comparison;
- **circular wrap-around**: a block that runs past the last session continues at the first, so every block is complete;
- **truncation**: each replicate has exactly ``T`` indices (only the final block is cut short);
- **missing observations**: resampling only reindexes; ``NaN`` stays ``NaN`` (never filled, never forward-filled).

Mean block length, number of replicates and seed are required arguments (no defaults): their values (L = 20 with
10 / 40 sensitivity, B = 10,000, a recorded seed) belong to the experiment configuration and the preregistration.

Draw order (fixes reproducibility for a given seed): replicates are generated in order 0..B-1 from one
``numpy.random.Generator(PCG64(seed))``; per replicate, first ``T`` uniforms (block-start flags; position 0 always
starts a block), then ``T`` integers in ``[0, T)`` (candidate start indices).
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np


class BootstrapError(ValueError):
    """Invalid bootstrap input. Never repaired silently."""


def _positive_int(v: object, name: str) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or int(v) < 1:
        raise BootstrapError(f"{name} must be a positive integer, got {v!r}")
    return int(v)


def _one_replicate(rng: np.random.Generator, n_sessions: int, p: float) -> np.ndarray:
    new_block = rng.random(n_sessions) < p
    new_block[0] = True
    starts = rng.integers(0, n_sessions, size=n_sessions)
    pos = np.arange(n_sessions)
    block_first = np.maximum.accumulate(np.where(new_block, pos, 0))     # position where the current block began
    return (starts[block_first] + (pos - block_first)) % n_sessions


def stationary_bootstrap_indices(n_sessions: int, mean_block_length: float, n_replicates: int,
                                 seed: int) -> np.ndarray:
    """(n_replicates, n_sessions) array of session indices; row b is replicate b's resampled date sequence."""
    t = _positive_int(n_sessions, "n_sessions")
    b = _positive_int(n_replicates, "n_replicates")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or int(seed) < 0:
        raise BootstrapError(f"seed must be a non-negative integer, got {seed!r}")
    if isinstance(mean_block_length, bool) or not isinstance(mean_block_length, (int, float)) \
            or not math.isfinite(mean_block_length) or mean_block_length < 1:
        raise BootstrapError(f"mean_block_length must be a finite number >= 1, got {mean_block_length!r}")
    rng = np.random.Generator(np.random.PCG64(int(seed)))
    p = 1.0 / float(mean_block_length)
    out = np.empty((b, t), dtype=np.int64)
    for i in range(b):
        out[i] = _one_replicate(rng, t, p)
    return out


def resample(panels: Sequence[np.ndarray], indices: np.ndarray) -> list[np.ndarray]:
    """Apply ONE replicate's index sequence (length T) to every panel (each T x stocks, or length T).

    The same sequence is used for every stock and every panel (e.g. both strategies of a comparison), which keeps
    the pairing and the cross-sectional correlation. Values are only reindexed: NaN stays NaN.
    """
    idx = np.asarray(indices)
    if idx.ndim != 1 or not np.issubdtype(idx.dtype, np.integer):
        raise BootstrapError("indices must be a 1-D integer array (one replicate)")
    out = []
    for k, panel in enumerate(panels):
        a = np.asarray(panel, dtype="float64")
        if a.ndim not in (1, 2) or a.shape[0] != idx.size:
            raise BootstrapError(f"panel {k}: first dimension must equal the replicate length {idx.size}")
        if idx.size and (idx.min() < 0 or idx.max() >= a.shape[0]):
            raise BootstrapError("indices out of range for the panel")
        out.append(a[idx])
    return out
