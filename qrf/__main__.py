"""Run a matched comparison from the terminal."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from functools import partial
from pathlib import Path

import numpy as np

from . import Prices, equal_weight, min_variance, momentum, read_csv, simulate
from . import summarize, synthetic, vol_target
from .report import export


def fingerprint(prices: Prices) -> str:
    """Digest normalized labels, dates and little-endian float64 prices."""
    labels = [prices.symbols, [d.isoformat() for d in prices.dates]]
    digest = hashlib.sha256(json.dumps(labels).encode("utf-8"))
    digest.update(prices.close.astype("<f8", copy=False).tobytes())
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--prices", type=Path, help="wide CSV with date as its first column")
    inputs.add_argument("--seed", type=int, help="synthetic seed (default 17)")
    parser.add_argument("--strategy", choices=["minvar", "momentum"], default="minvar")
    parser.add_argument("--cap", type=float, help="maximum minvar weight, e.g. 0.35")
    parser.add_argument("--vol-target", type=float, help="annual volatility budget, e.g. 0.10")
    parser.add_argument("--lookback", type=int, default=63, help="trailing return count")
    parser.add_argument("--every", type=int, default=21, help="sessions between decisions")
    parser.add_argument("--fee-bps", type=float, default=5, help="cost per traded amount")
    parser.add_argument("--periods", type=int, default=252, help="sessions per year")
    parser.add_argument("--out", type=Path, help="new directory for report, data and settings")
    args = parser.parse_args(argv)
    if args.strategy != "minvar" and args.cap is not None:
        parser.error("--cap only applies to minvar")
    seed = None if args.prices else (args.seed if args.seed is not None else 17)
    try:
        prices = read_csv(args.prices) if args.prices else synthetic(seed)
        if args.strategy == "minvar":
            policy = partial(min_variance, cap=1.0 if args.cap is None else args.cap)
            title = "Minimum variance"
        else:
            policy, title = momentum, "Momentum"
        if args.vol_target is not None:
            policy = vol_target(policy, args.vol_target, args.periods)
            title += " + vol target"
        settings = dict(lookback=args.lookback, rebalance_every=args.every, fee_bps=args.fee_bps)
        portfolio = simulate(prices, policy, **settings)
        baseline = simulate(prices, equal_weight, **settings)
        summary = {
            "config": {
                **settings, "strategy": title, "cap": args.cap, "vol_target": args.vol_target,
                "seed": seed, "periods": args.periods, "initial_cash": 10_000,
                "symbols": list(prices.symbols), "input_sha256": fingerprint(prices),
                "numpy_version": np.__version__, "execution_lag": 1,
            },
            "start": portfolio.sessions[0].date.isoformat(),
            "end": portfolio.sessions[-1].date.isoformat(),
            "portfolio": summarize(portfolio, args.periods),
            "benchmark": summarize(baseline, args.periods),
        }
        if args.out:
            export(args.out, portfolio, baseline, summary)
        print(json.dumps(summary, indent=2, allow_nan=False))
    except FileExistsError:
        parser.error("Output already exists. Choose a new --out directory.")
    except (ValueError, ArithmeticError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
