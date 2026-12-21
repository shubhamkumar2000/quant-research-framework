"""One account, one settlement currency, one close of execution latency."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from math import isfinite

import numpy as np

from .data import Prices

Policy = Callable[[np.ndarray], Sequence[float] | np.ndarray]


@dataclass(frozen=True)
class Session:
    date: date
    order_from: date | None
    equity: float
    cash: float
    gross_return: float
    net_return: float
    turnover: float
    fee: float
    weights: tuple[float, ...]
    trades: tuple[float, ...]


@dataclass(frozen=True)
class Result:
    symbols: tuple[str, ...]
    sessions: tuple[Session, ...]

    @property
    def equity(self) -> np.ndarray:
        return np.array([row.equity for row in self.sessions])


def _target(policy: Policy, prices: np.ndarray) -> np.ndarray:
    # An isolated window also prevents a view's .base from exposing later rows.
    window = prices.copy()
    window.setflags(write=False)
    weights = np.array(policy(window), dtype=float, copy=True)
    if weights.shape != (prices.shape[1],) or not np.isfinite(weights).all():
        raise ValueError("Return one finite weight per asset")
    total = float(weights.sum())
    if np.any(weights < 0) or total > 1 + 1e-12:
        raise ValueError("Weights must be nonnegative and sum to at most one")
    if total > 1:
        weights /= total
    return weights


def _settle(
    wealth: float, positions: np.ndarray, target: np.ndarray, rate: float
) -> tuple[np.ndarray, float]:
    """Solve post_fee_nav + rate * abs(trades).sum() = pre_fee_nav."""
    if rate == 0:
        return wealth * target, 0.0
    low, high = 0.0, wealth
    for _ in range(60):
        nav = (low + high) / 2
        cost = rate * np.abs(nav * target - positions).sum()
        if nav + cost > wealth:
            high = nav
        else:
            low = nav
    holdings = low * target
    return holdings, float(rate * np.abs(holdings - positions).sum())


def simulate(
    prices: Prices,
    policy: Policy,
    *,
    lookback: int = 63,
    rebalance_every: int = 21,
    fee_bps: float = 5.0,
    initial_cash: float = 10_000.0,
) -> Result:
    """Decide at close t, fill at t+1, first receive the t+1 to t+2 return.

    The policy sees exactly lookback + 1 closes. Targets are fractions of
    post-fee wealth. Between fills, positions drift and cash earns zero.
    """
    for name, value in (("lookback", lookback), ("rebalance_every", rebalance_every)):
        if type(value) is not int or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if len(prices.dates) < lookback + 3:
        raise ValueError(f"Need at least {lookback + 3} closes for this lookback")
    if not isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash must be positive and finite")
    if not isfinite(fee_bps) or not 0 <= fee_bps < 10_000:
        raise ValueError("fee_bps must be in [0, 10000)")

    rate = fee_bps / 10_000
    cash = equity = float(initial_cash)
    positions = np.zeros(len(prices.symbols))
    records = []
    pending = None
    for i in range(lookback, len(prices.dates)):
        previous = equity
        if i > lookback:
            positions *= prices.close[i] / prices.close[i - 1]
        wealth = cash + float(positions.sum())
        if not isfinite(wealth) or wealth <= 0:
            raise ArithmeticError("Invalid portfolio value. Check price magnitudes.")
        order_from, fee = None, 0.0
        trades = np.zeros_like(positions)
        if pending is not None:
            order_from, target = pending
            holdings, fee = _settle(wealth, positions, target, rate)
            trades = holdings - positions
            positions = holdings
            cash = max(0.0, wealth - fee - float(positions.sum()))
            pending = None
        equity = wealth - fee
        records.append(
            Session(
                date=prices.dates[i],
                order_from=order_from,
                equity=equity,
                cash=cash,
                gross_return=wealth / previous - 1,
                net_return=equity / previous - 1,
                turnover=float(np.abs(trades).sum()) / wealth,
                fee=fee,
                weights=tuple((positions / equity).tolist()),
                trades=tuple(trades.tolist()),
            )
        )
        if (i - lookback) % rebalance_every == 0 and i + 1 < len(prices.dates):
            pending = (prices.dates[i], _target(policy, prices.close[i - lookback : i + 1]))
    return Result(prices.symbols, tuple(records))
