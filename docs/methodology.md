# How to audit a backtest

## Timeline

Let the first row have index zero. A lookback of L means L + 1 closes and L
simple returns. At row L the account is entirely cash. The simulator writes
this opening observation and computes its first target.

| Close | What the account does |
|---|---|
| t | Mark existing positions and settle any order due. Use the trailing window through t to choose a new target on scheduled decision days. |
| t + 1 | Earn the return on the old positions, then trade into the new weights and deduct fees. |
| t + 2 | Earn the first close-to-close return on the new positions. |

Decisions recur every K rows starting at L. A fill on the final close still
incurs fees. The account ends marked to market without forced liquidation.
The opening observation is excluded from the return vector. The first interval
includes the initial fill cost. Both sleeves use the same dates and assumptions.

**Timing check.** With one asset, a one-return lookback, zero fees and closes
10, 10, 20, 22, the first decision is made at 10. The order fills at 20. From
100 starting units the equity observations are 100, 100, 110. The strategy
cannot earn the jump from 10 to 20.

The engine passes an isolated copy of the window. A policy can still leak
future information through external variables or preprocessing. Keep universe
selection, normalization and model fitting point-in-time.

## Execution and fees

At a fill let V be the total account value before fees, p the marked risky
positions in currency units, w the target fractions and c the fee in basis
points divided by 10,000. Solve for post-fee wealth X.

```text
X + c × sum(abs(X × w − p)) = V
```

For nonnegative weights summing to at most one and c below one, the left
side increases strictly with X. Bisection on [0, V] gives a unique solution.
Each trade is X × wᵢ − pᵢ. Positive values are buys. Residual wealth stays in
zero-yield cash. With a 1% fee and 101 cash, a fully invested opening purchase
is 100, leaving 1 for the fee.

Holdings are fractional. Positions drift with prices between rebalances.
Transaction cost is proportional to both buys and sells. Turnover is absolute
traded value divided by pre-fee wealth, so a complete rotation can approach
2.0. Trading cash itself is free. Summed fees are nominal payments. The
difference in ending wealth versus a fee-free run also includes compounding.

## Portfolio construction

- **Equal weight** targets 1/N in every asset on each decision date.
- **Momentum** measures the ratio of last to first price minus one. Hold
  positive performers at or above the cross-sectional median in equal
  amounts. Ties qualify. If no asset qualifies, hold cash.
- **Minimum variance** estimates the sample covariance S of simple returns.
  Use C = (1 − a) S + a × trace(S) / N × I with default a = 0.15.
  Minimize wᵀCw on the capped simplex, with nonnegative weights summing to one.
  Each gradient step for the half-objective divides by the largest eigenvalue
  of C, then projects by thresholding and clipping the weights. Stop when
  the largest weight change falls below 1e-11, or raise after 5,000 steps.
  Flat panels use equal weights. A cap below 1/N is infeasible.
- **Volatility budget** uses the unshrunk sample covariance to estimate
  annual risk as sqrt(P × wᵀSw). If it exceeds the budget, scale all risky
  weights by budget / estimate. Realized volatility may exceed the budget.
  A cap or volatility budget applies at allocation time. Drift may change exposures.

The benchmark uses no volatility overlay. Portfolio and benchmark both pay
the specified fee. A basis point is 0.0001 of traded value.

## Reading the outputs

The ledger has one row per measured close. Blank `order_from` means no target
was due. A filled target can require zero trading. The `trade_*` columns are
signed amounts in account units. The `weight_*` columns are post-trade
fractions. Use the following reconciliation for every row after inception.

```text
cash[t] = cash[t−1] − sum(trades[t]) − fee[t]
units[t] = units[t−1] + trades[t] / prices[t]
equity[t] = cash[t] + sum(units[t] × prices[t])
net_return[t] = gross_return[t] − fee[t] / equity[t−1]
```

For T measured intervals, P observations per year (default 252) and net
simple returns r, the report uses these definitions.

| Statistic | Calculation |
|---|---|
| Total return | ending equity / starting equity − 1 |
| Annualized return | (ending equity / starting equity)^(P/T) − 1 |
| Annualized volatility | sample standard deviation of r × sqrt(P) |
| Sharpe | mean(r) × sqrt(P) / sample standard deviation of r, zero risk-free rate |
| Drawdown | equity / running peak, including initial capital, minus one |
| Maximum drawdown | most negative drawdown |
| Cumulative turnover | sum of per-session turnover, in multiples of wealth |
| Trade days | count of sessions with turnover above 1e-12 |

At a standard deviation of 1e-14 or lower, Sharpe is undefined and exported
as JSON null. Annualization uses observation counts, independent of calendar
gaps. Short series can produce extreme annualized numbers.

## Reproducibility and limits

The demo has 567 weekdays, five artificial assets and a common stress period.
It includes weekdays that an exchange might close for holidays. It generates
log returns and the simulator then measures simple returns. Reproduce the
README with Python 3.12, NumPy 2.3.5, seed 17 and a 35% cap.
Save the code revision alongside the summary and keep the source data private.
The input fingerprint covers ordered symbols, dates and numeric closing prices.

This model assumes fills at the next closing price with fractional holdings and
unlimited liquidity. It omits taxes, spreads beyond the configured fee, market
impact, borrowing, FX, halts and separate corporate-action cash flows. Use
properly adjusted prices when those adjustments match your research question.
The CSV reader cannot resolve survivorship bias, stale marks or delistings.
Validate on independent time periods and multiple assumptions before drawing
conclusions. The included examples use no real investment performance.
