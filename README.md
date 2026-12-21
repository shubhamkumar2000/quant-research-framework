# Quant Research Framework

A Python backtester for comparing long-only portfolios with a common trading
calendar, a one-close execution delay and explicit costs. Follow a signal from
its input window through its fill, then reconstruct the account from the ledger.

**Python 3.10+** · **NumPy** · [MIT](LICENSE) · [Accounting conventions](docs/methodology.md)

## Run a first experiment

Download and extract the source ZIP from [GitHub Releases](https://github.com/shubhamkumar2000/quant-research-framework/releases)
or clone this repository. In a virtual environment, run these commands from
the project root.

```bash
python -m pip install .
python -m qrf --cap 0.35 --out runs/demo
```

Open **`runs/demo/report.html`** in a browser. All data for this example is
generated locally. No API key or market data subscription is needed. Choose a
fresh output directory for each run, or omit `--out` to print JSON only.

### How did minimum variance behave during a simulated sell-off?

The example compares a minimum-variance allocation capped at 35% per asset
with an equal-weight allocation across five fictional assets. Both use the
same trading dates and pay 5 basis points on each buy and sell.

![Synthetic wealth and drawdown paths for minimum variance and equal weight](docs/demo.svg)

| Seed 17 · 503 return intervals | Minimum variance | Equal weight |
|---|---:|---:|
| Total net return | 8.94% | 10.72% |
| Annualized volatility | 6.59% | 11.21% |
| Maximum drawdown | −14.79% | −24.65% |
| Sharpe ratio | 0.68 | 0.51 |
| Fees on 10,000 starting units | 13.82 | 9.71 |

The optimized portfolio lost less from its peak and finished with less wealth.
The generator deliberately includes a common shock. One synthetic path shows
how the accounting works and cannot establish an investment edge.

## Bring your own data

Save a UTF-8 CSV with a `date` column and one column per asset. Use a common
currency and consistently adjusted, positive close prices. Here is a minimal
input for a two-return lookback.

```csv
date,AAA,BBB
2025-01-06,100,100
2025-01-07,101,99
2025-01-08,103,101
2025-01-09,104,102
2025-01-10,105,100
```

```bash
python -m qrf --prices prices.csv --lookback 2 --strategy momentum --out runs/tiny
```

Use longer histories for analysis. Supply at least `lookback + 3` rows, oldest
first, with no missing cells or duplicate dates. Every row counts as a session.
The loader cannot detect a missing trading day. Set `--periods` to match your
sampling frequency, for example 52 for weekly observations.

## Change the policy

```python
from qrf import momentum, simulate, summarize, synthetic, vol_target

prices = synthetic(seed=42)
policy = vol_target(momentum, annual_vol=0.10)
run = simulate(prices, policy, lookback=63, rebalance_every=21, fee_bps=5)
print(summarize(run))
print(run.sessions[1])  # First fill, with its decision date and signed trades
```

A custom policy takes a read-only array of recent closes, oldest row first,
and returns one long-only target weight per column. Weights can sum to less
than one. The remainder stays in cash.

| Experiment | Command |
|---|---|
| Compare momentum with equal weight | `python -m qrf --strategy momentum --vol-target 0.10` |
| Vary execution costs on a fixed path | `python -m examples.costs` |
| Write an inverse-volatility policy | `python -m examples.custom` |
| List all CLI options | `python -m qrf --help` |
| Run the tests | `python -m unittest discover -v` |

## Inspect a run

- `ledger.csv` and `benchmark.csv` record decisions that filled, signed trade
  values, ending weights, cash, fees, returns and drawdown.
- `summary.json` records metrics, input fingerprint, seed, parameters and NumPy version.
- `report.html` and `chart.svg` work offline.

[Read the formulas and limitations](docs/methodology.md) or
[contribute a test or strategy](CONTRIBUTING.md). This is a research simulator.
It has no brokerage integration or live order execution.

## Maintenance and review

Use the [maintainer guide](docs/maintenance.md) to investigate differences
between runs. After installing the package, run `python -I tools/check_release.py`
to reconstruct both demo portfolios from prices and signed trades. The checker
compares each session's cash, equity, fees, returns, weights, turnover and
drawdown with the CSV and verifies all ten metrics in each JSON summary.
This checks accounting consistency. It does not verify that a strategy chose
the right trades. Use the [security policy](SECURITY.md) for sensitive reports.

This project is in initial development. Its examples use fictional prices.
They let researchers and students reproduce timing and cost calculations
without sharing restricted datasets.
