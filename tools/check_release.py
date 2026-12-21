"""Smoke-test the installed command and independently reconcile its demo ledgers."""

from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def reconcile(path: Path, summary: dict, book: str, prices) -> None:
    """Rebuild cash, holdings, fees and NAV without calling the trading engine."""
    config = summary["config"]
    symbols = config["symbols"]
    cash = config["initial_cash"]
    units = [0.0] * len(symbols)
    fees = 0.0
    start = config["lookback"]
    with path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != len(prices.dates) - start:
        raise ValueError(f"{book}: wrong ledger length")
    for i, row in enumerate(rows, start):
        day = prices.dates[i].isoformat()
        if row["date"] != day:
            raise ValueError(f"{book}: unexpected session at {day}")
        due = i > start and (i - start - 1) % config["rebalance_every"] == 0
        if row["order_from"] != (prices.dates[i - 1].isoformat() if due else ""):
            raise ValueError(f"{book}: incorrect execution lag at {day}")
        trades = [float(row["trade_" + s]) for s in symbols]
        if not due and any(trades):
            raise ValueError(f"{book}: unscheduled trade at {day}")
        fee = sum(map(abs, trades)) * config["fee_bps"] / 10_000
        fees += fee
        cash -= sum(trades) + fee
        px = prices.close[i].tolist()
        units = [u + amount / p for u, amount, p in zip(units, trades, px)]
        nav = cash + sum(u * p for u, p in zip(units, px))
        for field, value in (("fee", fee), ("cash", cash), ("equity", nav)):
            if not math.isclose(float(row[field]), value, rel_tol=1e-10, abs_tol=1e-8):
                raise ValueError(f"{book}: {field} mismatch at {day}")
    for key, value in (("ending_equity", nav), ("fees_paid", fees)):
        if not math.isclose(summary[book][key], value, rel_tol=1e-10, abs_tol=1e-8):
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
        print("Both demo ledgers reconcile across", len(prices.dates) - 63, "closes each.")


if __name__ == "__main__":
    main()
