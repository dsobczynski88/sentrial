"""QTL / KRI statistics for the synthetic RBQM dataset (SYNTHETIC DATA ONLY).

Needs numpy + scipy only.

- Study QTLs: ``fit`` freezes a Phase I beta-binomial baseline; ``tail``, ``limit_count``, ``status`` and ``ewma``
  judge each month against it.
- ``direction``: most RBQM metrics flag a *high* rate (screen failures, deviations), and some flag a low one (AE
  under-reporting). Tails, limits, status and EWMA take ``direction="up" | "down"``.
- Site KRIs: ``site_proportion`` / ``site_rate`` compare one site with the other sites (leave-one-out
  beta-binomial or negative-binomial funnel); ``bh`` gives the q-values across sites.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np
from scipy import stats

OK, WARNING, ACTION, INSUFFICIENT = "OK", "Warning", "Action", "Insufficient"
GREEN, AMBER, RED = "Green", "Amber", "Red"
UP, DOWN = "up", "down"


@dataclass(frozen=True)
class Profile:
    warning_tail: float = 0.05   # one-sided, ~1.645 SD
    action_tail: float = 0.005   # one-sided, ~2.576 SD
    ewma_lambda: float = 0.2


# -- Phase I fit ---------------------------------------------------------------------------------

def fit(x: Sequence[int], n: Sequence[int]) -> dict[str, Any]:
    """Pooled share, Pearson over-dispersion (with chi-square CI and test), rho / kappa and the SE of the mean."""
    x_arr, n_arr = np.asarray(x, float), np.asarray(n, float)
    k = len(x_arr)
    m = float(x_arr.sum() / n_arr.sum())
    df = k - 1
    chi2 = float(np.sum((x_arr - n_arr * m) ** 2 / (n_arr * m * (1 - m)))) if 0 < m < 1 else 0.0
    phi = chi2 / df if df > 0 else 1.0
    n_bar = float(n_arr.mean())
    rho = max(0.0, (phi - 1) / (n_bar - 1)) if n_bar > 1 else 0.0
    ci = (chi2 / stats.chi2.ppf(0.975, df), chi2 / stats.chi2.ppf(0.025, df)) if df > 0 else (None, None)
    phi_used = max(phi, 1.0)
    return {
        "months": k, "m": m, "chi2": chi2, "df": df, "phi": phi,
        "p_overdispersion": float(stats.chi2.sf(chi2, df)) if df > 0 else None,
        "phi_ci95": list(ci), "n_bar": n_bar, "rho": rho, "kappa": (1 / rho - 1) if rho > 0 else None,
        "se_m": math.sqrt(m * (1 - m) * phi_used / n_arr.sum()),
        "sd_month_at_n_bar": math.sqrt(m * (1 - m) * phi_used / n_bar),
    }


def trend_p(x: Sequence[int], n: Sequence[int], m: float, phi: float) -> float | None:
    """Weighted least-squares drift test of the shares on the point index (p-value only)."""
    x_arr, n_arr = np.asarray(x, float), np.asarray(n, float)
    k = len(x_arr)
    if k < 3 or not 0 < m < 1:
        return None
    p, t = x_arr / n_arr, np.arange(k, dtype=float)
    w = n_arr / (m * (1 - m) * max(phi, 1.0))
    t_bar = np.sum(w * t) / w.sum()
    p_bar = np.sum(w * p) / w.sum()
    sxx = np.sum(w * (t - t_bar) ** 2)
    slope = np.sum(w * (t - t_bar) * (p - p_bar)) / sxx
    se = math.sqrt(1 / sxx)
    return float(2 * stats.t.sf(abs(slope / se), k - 2))


# -- tails and limits ----------------------------------------------------------------------------

def _ab(m: float, rho: float) -> tuple[float, float]:
    kappa = 1 / rho - 1
    return m * kappa, (1 - m) * kappa


def _dist(n: int, m: float, rho: float):
    return stats.binom(n, m) if rho <= 0 else stats.betabinom(n, *_ab(m, rho))


def lower_tail(x: int, n: int, m: float, rho: float) -> float:
    """``P(X <= x)`` (binomial when there is no over-dispersion)."""
    return float(_dist(n, m, rho).cdf(x))


def upper_tail(x: int, n: int, m: float, rho: float) -> float:
    """``P(X >= x)``."""
    return float(_dist(n, m, rho).sf(x - 1))


def tail(x: int, n: int, m: float, rho: float, direction: str) -> float:
    return upper_tail(x, n, m, rho) if direction == UP else lower_tail(x, n, m, rho)


def limit_count(n: int, m: float, rho: float, tail_p: float, direction: str = DOWN) -> int | None:
    """Flag boundary: ``down`` = largest count whose lower tail is below ``tail_p``;
    ``up`` = smallest count whose upper tail is below ``tail_p``. ``None`` when no count is extreme enough."""
    dist = _dist(n, m, rho)
    if direction == DOWN:
        x = int(dist.ppf(tail_p))
        while x >= 0 and dist.cdf(x) >= tail_p:
            x -= 1
        return x if x >= 0 else None
    x = int(dist.isf(tail_p))
    while x <= n and dist.sf(x - 1) >= tail_p:
        x += 1
    while x - 1 >= 0 and dist.sf(x - 2) < tail_p:
        x -= 1
    return x if x <= n else None


def status(x: int, n: int, m: float, rho: float, profile: Profile, direction: str, min_n: int,
           previous: str | None = None) -> dict[str, Any]:
    """Level of one point: Action below the action tail or on a second Warning in a row."""
    if n < min_n:
        return {"level": INSUFFICIENT, "rule": f"n < {min_n}", "tail": None}
    p = tail(x, n, m, rho, direction)
    level = ACTION if p < profile.action_tail else WARNING if p < profile.warning_tail else OK
    if level == WARNING and previous in (WARNING, ACTION):
        level, rule = ACTION, "two consecutive warnings"
    else:
        rule = {ACTION: "action tail", WARNING: "warning tail", OK: ""}[level]
    return {"level": level, "rule": rule, "tail": p}


def ewma(points: Sequence[tuple[int, int]], m: float, phi: float, lam: float) -> list[dict[str, Any]]:
    """EWMA of the shares with per-point variance weights (both control limits)."""
    z, var, out = m, 0.0, []
    for x, n in points:
        if n <= 0:
            out.append({"z": None, "lcl2": None, "lcl3": None, "ucl2": None, "ucl3": None})
            continue
        z = lam * (x / n) + (1 - lam) * z
        var = lam ** 2 * m * (1 - m) * max(phi, 1.0) / n + (1 - lam) ** 2 * var
        sd = math.sqrt(var)
        out.append({"z": z, "lcl2": m - 2 * sd, "lcl3": m - 3 * sd, "ucl2": m + 2 * sd, "ucl3": m + 3 * sd})
    return out


def bh(p_values: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg q-values."""
    k = len(p_values)
    if not k:
        return []
    order = sorted(range(k), key=lambda i: p_values[i])
    q = [0.0] * k
    running = 1.0
    for rank in range(k, 0, -1):
        i = order[rank - 1]
        running = min(running, p_values[i] * k / rank)
        q[i] = running
    return q


# -- site funnels --------------------------------------------------------------------------------

def rag(p: float | None, profile: Profile) -> str | None:
    if p is None:
        return None
    return RED if p < profile.action_tail else AMBER if p < profile.warning_tail else GREEN


def site_proportion(x: int, n: int, others_x: Sequence[int], others_n: Sequence[int],
                    direction: str) -> dict[str, Any]:
    """Site share vs the other sites: beta-binomial with m and rho fitted on the other sites (leave-one-out)."""
    pairs = [(a, b) for a, b in zip(others_x, others_n) if b > 0]
    if not pairs or sum(b for _, b in pairs) == 0:
        return {"reference": None, "expected": None, "tail": None, "z": None}
    f = fit([a for a, _ in pairs], [b for _, b in pairs]) if len(pairs) > 1 else \
        {"m": pairs[0][0] / pairs[0][1], "rho": 0.0, "phi": 1.0}
    m = min(max(f["m"], 1e-6), 1 - 1e-6)
    sd = math.sqrt(m * (1 - m) * (1 + (n - 1) * f["rho"]) / n)
    return {"reference": f["m"], "expected": n * m, "tail": tail(x, n, m, f["rho"], direction),
            "z": (x / n - m) / sd if sd > 0 else None}


def site_rate(y: int, exposure: float, others_y: Sequence[int], others_e: Sequence[float],
              direction: str) -> dict[str, Any]:
    """Site event rate vs the other sites: Poisson, or negative binomial with variance phi * mean when the other
    sites are over-dispersed (Pearson phi)."""
    pairs = [(a, b) for a, b in zip(others_y, others_e) if b > 0]
    total_e = sum(b for _, b in pairs)
    if not pairs or total_e == 0:
        return {"reference": None, "expected": None, "tail": None, "z": None}
    r = sum(a for a, _ in pairs) / total_e
    chi2 = sum((a - r * b) ** 2 / (r * b) for a, b in pairs) if r > 0 else 0.0
    phi = max(1.0, chi2 / (len(pairs) - 1)) if len(pairs) > 1 else 1.0
    mu = r * exposure
    if mu <= 0:
        return {"reference": r, "expected": 0.0, "tail": None, "z": None}
    if phi > 1.0:
        size = mu / (phi - 1)
        dist = stats.nbinom(size, size / (size + mu))
    else:
        dist = stats.poisson(mu)
    p = float(dist.sf(y - 1)) if direction == UP else float(dist.cdf(y))
    return {"reference": r, "expected": mu, "tail": p, "z": (y - mu) / math.sqrt(phi * mu)}
