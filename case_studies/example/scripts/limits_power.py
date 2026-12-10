"""Detection limits and power curves for any n, m and rho (SYNTHETIC DATA project).

Thin wrappers over ``rbqm_stats`` so the numbers match the limits the project computes:

    from limits_power import limit_count, limit_pct, power, power_curve, min_n_for_power

    limit_count(12, 0.313, 0.0066, 0.05)          # smallest x that gives an Amber / Warning
    power(12, 0.313, 0.0066, true_rate=0.73)      # chance that a true 73 % site is flagged

Run ``python case_studies/example/scripts/limits_power.py`` for a printed example table.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import rbqm_stats as st  # noqa: E402

WARNING_TAIL = 0.05
ACTION_TAIL = 0.005


def kappa_alpha_beta(m: float, rho: float) -> tuple[float, float, float] | None:
    """Beta-binomial parameters (kappa, alpha, beta), or None when rho <= 0 (plain binomial)."""
    if rho <= 0:
        return None
    kappa = 1 / rho - 1
    return kappa, m * kappa, (1 - m) * kappa


def limit_count(n: int, m: float, rho: float, tail_p: float = WARNING_TAIL) -> int | None:
    """Smallest failure count x with P(X >= x) < tail_p. None when even x = n is not extreme enough."""
    return st.limit_count(n, m, rho, tail_p, direction=st.UP)


def limit_pct(n: int, m: float, rho: float, tail_p: float = WARNING_TAIL) -> float | None:
    """The same limit expressed as a percentage of n."""
    x = limit_count(n, m, rho, tail_p)
    return None if x is None else 100 * x / n


def power(n: int, m: float, rho: float, true_rate: float, tail_p: float = WARNING_TAIL,
          true_rho: float = 0.0) -> float:
    """P(flag): chance the observed count reaches the limit when the site's true failure rate is ``true_rate``.

    The limit comes from the reference (m, rho). The site's own counts are drawn from a binomial by default
    (``true_rho = 0``); pass ``true_rho = rho`` for a more conservative, over-dispersed site.
    """
    x = limit_count(n, m, rho, tail_p)
    if x is None:
        return 0.0
    return float(st._dist(n, true_rate, true_rho).sf(x - 1))


def limits_table(ns, m: float, rho: float) -> pd.DataFrame:
    rows = []
    for n in ns:
        w, a = limit_count(n, m, rho, WARNING_TAIL), limit_count(n, m, rho, ACTION_TAIL)
        rows.append({"n": n, "warning_x": w, "warning_pct": None if w is None else round(100 * w / n, 1),
                     "action_x": a, "action_pct": None if a is None else round(100 * a / n, 1)})
    return pd.DataFrame(rows)


def power_curve(ns, m: float, rho: float, true_rate: float, tail_p: float = WARNING_TAIL,
                true_rho: float = 0.0) -> pd.DataFrame:
    return pd.DataFrame({"n": list(ns), "power": [power(n, m, rho, true_rate, tail_p, true_rho) for n in ns]})


def min_n_for_power(m: float, rho: float, true_rate: float, target: float = 0.8, tail_p: float = WARNING_TAIL,
                    n_min: int = 1, n_max: int = 500, true_rho: float = 0.0) -> int | None:
    """Smallest n at which power reaches ``target`` and stays there for every larger n up to ``n_max``.

    Power is not strictly increasing in n (counts are discrete, so it follows a saw-tooth), which is why a
    first-crossing rule would be misleading.
    """
    pw = [power(n, m, rho, true_rate, tail_p, true_rho) for n in range(n_min, n_max + 1)]
    answer = None
    for i in range(len(pw) - 1, -1, -1):
        if pw[i] >= target:
            answer = n_min + i
        else:
            break
    return answer


if __name__ == "__main__":
    M, RHO = 0.313, 0.0066
    print(limits_table([5, 8, 10, 12, 15, 20, 30, 50, 100], M, RHO).to_string(index=False))
    for p1 in (0.5, 0.73):
        print(f"true rate {p1:.0%}: min n for 80% power =", min_n_for_power(M, RHO, p1))
