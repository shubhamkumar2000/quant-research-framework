"""Measurement conventions are specified in docs/methodology.md."""

from __future__ import annotations

import numpy as np

from .engine import Result


def drawdown(result: Result) -> np.ndarray:
    equity = result.equity
    return equity / np.maximum.accumulate(equity) - 1


def summarize(result: Result, periods: int = 252) -> dict[str, float | int | None]:
    """Annualize over return intervals, excluding only the opening observation."""
    if type(periods) is not int or periods < 1:
        raise ValueError("periods must be a positive integer")
    equity = result.equity
    returns = equity[1:] / equity[:-1] - 1
    if len(returns) < 2:
        raise ValueError("Need at least two return intervals")
    multiple = float(equity[-1] / equity[0])
    sd = float(np.std(returns, ddof=1))
    return {
        "intervals": len(returns),
        "ending_equity": float(equity[-1]),
        "total_return": multiple - 1,
        "annualized_return": multiple ** (periods / len(returns)) - 1,
        "annualized_volatility": float(sd * np.sqrt(periods)),
        "sharpe": float(np.sqrt(periods) * returns.mean() / sd) if sd > 1e-14 else None,
        "max_drawdown": float(drawdown(result).min()),
        "total_turnover": sum(row.turnover for row in result.sessions),
        "fees_paid": sum(row.fee for row in result.sessions),
        "trade_days": sum(row.turnover > 1e-12 for row in result.sessions),
    }
