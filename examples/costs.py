"""Rerun one momentum policy across a fee grid with exactly matched prices."""

from qrf import momentum, simulate, summarize, synthetic


if __name__ == "__main__":
    prices = synthetic()
    print("Synthetic data   |    Net return |    Fees |  Turnover")
    for bps in (0, 5, 10, 25, 50):
        stats = summarize(simulate(prices, momentum, fee_bps=bps))
        print(f"{bps:>3} bps          | {stats['total_return']:>13.2%} |"
              f" {stats['fees_paid']:>7.2f} | {stats['total_turnover']:>8.2f}x")
