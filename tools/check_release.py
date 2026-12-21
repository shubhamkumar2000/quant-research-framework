"""Reconcile installed demo exports independently of the simulator and metrics."""

from __future__ import annotations

import csv
import json
import math
import statistics
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def _matches(value: object, expected: float | None, *, abs_tol: float = 1e-10) -> bool:
    if expected is None:
        return value is None
    if value is None or isinstance(value, bool):
        return False
    try:
        number = float(value)
        return math.isfinite(number) and math.isclose(
            number, expected, rel_tol=1e-10, abs_tol=abs_tol
        )
    except (ValueError, TypeError, OverflowError):
        return False


def reconcile(path: Path, summary: dict, book: str, prices) -> None:
    """Check exported measurements using only prices, the schedule and signed fills."""
    config = summary["config"]
    symbols = config["symbols"]
    if tuple(symbols) != prices.symbols:
        raise ValueError(f"{book}: symbols differ from the price columns")
    cash = previous = peak = config["initial_cash"]
    units = [0.0] * len(symbols)
    fees = turnover_sum = worst_drawdown = 0.0
    trade_days = 0
    returns = []
    start = config["lookback"]
    if config["execution_lag"] != 1:
        raise ValueError(f"{book}: expected one session of execution lag")
    if (summary["start"], summary["end"]) != (
        prices.dates[start].isoformat(), prices.dates[-1].isoformat()
    ):
        raise ValueError(f"{book}: incorrect summary date range")
    with path.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        header = reader.fieldnames or []
        if len(set(header)) != len(header):
            raise ValueError(f"{book}: duplicate ledger column")
        rows = list(reader)
    if len(rows) < 3 or len(rows) != len(prices.dates) - start:
        raise ValueError(f"{book}: wrong ledger length")

    for i, row in enumerate(rows, start):
        day = prices.dates[i].isoformat()
        if None in row:
            raise ValueError(f"{book}: extra ledger field at {day}")
        if row.get("date") != day:
            raise ValueError(f"{book}: unexpected session at {day}")
        due = i > start and (i - start - 1) % config["rebalance_every"] == 0
        if row.get("order_from") != (prices.dates[i - 1].isoformat() if due else ""):
            raise ValueError(f"{book}: incorrect execution lag at {day}")
        try:
            trades = [float(row["trade_" + s]) for s in symbols]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{book}: missing or invalid trade at {day}") from exc
        if not all(map(math.isfinite, trades)):
            raise ValueError(f"{book}: nonfinite trade at {day}")
        if not due and any(trades):
            raise ValueError(f"{book}: unscheduled trade at {day}")

        # Mark yesterday's units before today's trades. Reported equity, returns
        # and weights never enter the reconstruction.
        px = prices.close[i].tolist()
        marked = cash + math.fsum(u * p for u, p in zip(units, px))
        volume = math.fsum(map(abs, trades))
        fee = volume * config["fee_bps"] / 10_000
        cash -= math.fsum(trades) + fee
        units = [u + amount / p for u, amount, p in zip(units, trades, px)]
        holdings = [u * p for u, p in zip(units, px)]
        nav = cash + math.fsum(holdings)
        if marked <= 0 or nav <= 0 or not math.isfinite(nav):
            raise ValueError(f"{book}: invalid wealth at {day}")
        peak = max(peak, nav)
        drawdown = nav / peak - 1
        turnover = volume / marked
        net = nav / previous - 1
        expected = {
            "fee": fee, "cash": cash, "equity": nav, "gross_return": marked / previous - 1,
            "net_return": net, "turnover": turnover, "drawdown": drawdown,
            **{"weight_" + s: h / nav for s, h in zip(symbols, holdings)},
        }
        for key, value in expected.items():
            # Repeated fills can accumulate sub-cent rounding when cash is near zero.
            tolerance = 1e-8 if key == "cash" else 1e-10
            if not _matches(row.get(key), value, abs_tol=tolerance):
                raise ValueError(f"{book}: {key} mismatch at {day}")
        if i > start:
            returns.append(net)
        previous = nav
        fees += fee
        turnover_sum += turnover
        trade_days += int(turnover > 1e-12)
        worst_drawdown = min(worst_drawdown, drawdown)

    periods = config["periods"]
    multiple = previous / config["initial_cash"]
    sd = statistics.stdev(returns)
    sharpe = statistics.fmean(returns) * math.sqrt(periods) / sd if sd > 1e-14 else None
    metrics = {
        "intervals": len(returns),
        "ending_equity": previous,
        "total_return": multiple - 1,
        "annualized_return": multiple ** (periods / len(returns)) - 1,
        "annualized_volatility": sd * math.sqrt(periods),
        "sharpe": sharpe,
        "max_drawdown": worst_drawdown,
        "total_turnover": turnover_sum,
        "fees_paid": fees,
        "trade_days": trade_days,
    }
    for key, value in metrics.items():
        if key not in summary[book] or not _matches(summary[book][key], value):
            raise ValueError(f"{book}: summary mismatch in {key}")


def main() -> None:
    from importlib.metadata import version
    from qrf import synthetic

    with TemporaryDirectory() as folder:
        dest = Path(folder) / "run"
        command = [sys.executable, "-I", "-m", "qrf", "--seed", "17", "--cap", "0.35",
                   "--out", str(dest)]
        run = subprocess.run(command, cwd=folder, check=True, capture_output=True)
        summary = json.loads((dest / "summary.json").read_text(encoding="utf-8"))
        if json.loads(run.stdout) != summary or summary["config"]["seed"] != 17:
            raise ValueError("CLI and exported settings disagree")
        for name in ("chart.svg", "report.html"):
            if not (dest / name).stat().st_size:
                raise ValueError(f"Empty report file {name}")
        prices = synthetic(17)
        for file, key in (("ledger.csv", "portfolio"), ("benchmark.csv", "benchmark")):
            reconcile(dest / file, summary, key, prices)
        print("Verified quant-research-framework", version("quant-research-framework"))
        count = len(prices.dates) - summary["config"]["lookback"]
        print("Both demo ledgers reconcile across", count, "closes each.")


if __name__ == "__main__":
    main()
