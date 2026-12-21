"""Run with python -m examples.custom from the project root."""

import numpy as np

from qrf import simulate, summarize, synthetic, vol_target


def inverse_vol(window):
    """Allocate inversely to volatility with a 5 bp per-session floor."""
    returns = window[1:] / window[:-1] - 1
    risk = np.maximum(returns.std(axis=0, ddof=1), 0.0005)
    scores = 1 / risk
    return scores / scores.sum()


if __name__ == "__main__":
    policy = vol_target(inverse_vol, annual_vol=0.08)
    result = simulate(synthetic(42), policy, lookback=42, rebalance_every=10)
    for name, value in summarize(result).items():
        print(f"{name:24} {value}")
