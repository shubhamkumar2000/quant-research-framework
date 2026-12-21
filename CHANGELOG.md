# Change log

## 0.1.0 — 2026-12-21

The first release lets you compare a long-only portfolio with an equal-weight
benchmark on synthetic prices or your own CSV.

- Simulate next-close fills with fractional holdings and proportional fees.
- Compare momentum and capped minimum variance, optionally targeting volatility.
- Export an offline HTML report, SVG chart, two CSV ledgers and JSON summaries.
- Reconstruct both accounts from prices and trades. The release check now catches
  inconsistent returns, weights, turnover, drawdowns and summary metrics
  ([#1](https://github.com/shubhamkumar2000/quant-research-framework/issues/1)).
  The fix leaves portfolio results unchanged.

The simulator supports long-only, fractional positions in one currency.
See [assumptions and limits](docs/methodology.md) before comparing results.
