"""Long-only allocation rules and a volatility overlay."""

from __future__ import annotations

import numpy as np

from .engine import Policy


def equal_weight(window: np.ndarray) -> np.ndarray:
    n = window.shape[1]
    return np.full(n, 1 / n)


def momentum(window: np.ndarray) -> np.ndarray:
    """Share capital among positive leaders. Include ties at the median."""
    returns = window[-1] / window[0] - 1
    chosen = (returns > 0) & (returns >= np.median(returns))
    return chosen.astype(float) / max(1, int(chosen.sum()))


def _sample_covariance(window: np.ndarray) -> np.ndarray:
    if len(window) < 3:
        raise ValueError("Covariance estimation requires at least two returns")
    returns = window[1:] / window[:-1] - 1
    centered = returns - returns.mean(axis=0)
    return centered.T @ centered / (len(returns) - 1)


def _project(vector: np.ndarray, cap: float) -> np.ndarray:
    """Euclidean projection onto sum(w)=1, 0<=w<=cap.

    The mass of clip(vector - threshold, 0, cap) is piecewise linear.
    A coordinate enters at vector[i] and saturates at vector[i] - cap.
    """
    n = len(vector)
    if n * cap == 1:
        return np.full(n, 1 / n)
    knots = np.concatenate([vector, vector - cap])
    order = np.argsort(knots)[::-1]
    knots = knots[order]
    active = np.cumsum(np.where(order < n, 1, -1))
    mass = np.cumsum(-np.diff(knots) * active[:-1])
    j = int(np.searchsorted(mass, 1.0))
    if j == len(mass):
        return np.full(n, 1 / n)  # only possible at a roundoff-sized slack
    threshold = knots[j] - (1.0 - (mass[j - 1] if j else 0.0)) / active[j]
    return np.clip(vector - threshold, 0.0, cap)


def min_variance(
    window: np.ndarray, *, cap: float = 1.0, shrinkage: float = 0.15
) -> np.ndarray:
    """Minimize estimated variance with shrinkage and a per-asset ceiling."""
    n = window.shape[1]
    if not 0 < cap <= 1 or cap * n < 1 - 1e-12:
        raise ValueError("Infeasible cap. Use 1 / asset_count <= cap <= 1")
    if not 0 < shrinkage <= 1:
        raise ValueError("shrinkage must be in (0, 1]")
    cov = _sample_covariance(window)
    avg = np.trace(cov) / n
    if avg == 0 or cap * n <= 1:
        return equal_weight(window)
    cov = (1 - shrinkage) * cov + shrinkage * avg * np.eye(n)
    normalized = cov / np.linalg.eigvalsh(cov)[-1]
    weights = equal_weight(window)
    for _ in range(5000):
        updated = _project(weights - normalized @ weights, cap)
        if np.max(np.abs(weights - updated)) < 1e-11:
            return updated
        weights = updated
    raise ArithmeticError("Optimizer did not converge. Try stronger shrinkage.")


def vol_target(policy: Policy, annual_vol: float, periods: int = 252) -> Policy:
    """Scale exposure down when trailing portfolio volatility exceeds a budget."""
    if not np.isfinite(annual_vol) or annual_vol <= 0 or type(periods) is not int or periods < 1:
        raise ValueError("Expected a positive annual volatility and periods per year")

    def scaled(window: np.ndarray) -> np.ndarray:
        weights = np.asarray(policy(window), dtype=float)
        if weights.shape != (window.shape[1],) or not np.isfinite(weights).all():
            raise ValueError("Expected one finite weight per asset")
        if (weights < 0).any() or weights.sum() > 1 + 1e-12:
            raise ValueError("Base weights must be long-only and unlevered")
        variance = weights @ _sample_covariance(window) @ weights
        estimate = np.sqrt(max(0.0, variance) * periods)
        return weights * (annual_vol / estimate) if estimate > annual_vol else weights

    return scaled
