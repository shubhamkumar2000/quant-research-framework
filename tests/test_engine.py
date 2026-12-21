from datetime import date, timedelta
from unittest import TestCase

import numpy as np

from qrf import Prices, equal_weight, momentum, simulate, summarize, synthetic


def panel(rows):
    days = tuple(date(2024, 1, 1) + timedelta(days=i) for i in range(len(rows)))
    return Prices(days, tuple(f"A{j}" for j in range(len(rows[0]))), rows)


class ExecutionTests(TestCase):
    def test_signal_cannot_capture_the_fill_day_jump(self):
        prices = panel([[10], [10], [20], [22]])
        result = simulate(prices, equal_weight, lookback=1, initial_cash=100, fee_bps=0)
        np.testing.assert_allclose(result.equity, [100, 100, 110])
        self.assertEqual(result.sessions[1].order_from, prices.dates[1])
        self.assertIsNone(result.sessions[0].order_from)

    def test_window_is_bounded_and_read_only(self):
        windows = []

        def observe(history):
            self.assertIsNone(history.base)
            self.assertFalse(history.flags.writeable)
            windows.append(history.ravel().tolist())
            return [0]

        simulate(panel([[1], [2], [3], [4], [5], [6]]), observe, lookback=2, rebalance_every=2)
        self.assertEqual(windows, [[1, 2, 3], [3, 4, 5]])

    def test_later_price_changes_do_not_rewrite_earlier_results(self):
        data = synthetic()
        altered = data.close.copy()
        altered[200:, 0] *= 100
        other = Prices(data.dates, data.symbols, altered)
        left = simulate(data, momentum, lookback=10, rebalance_every=3)
        right = simulate(other, momentum, lookback=10, rebalance_every=3)
        self.assertEqual(left.sessions[:190], right.sessions[:190])
        self.assertNotEqual(left.sessions[-1], right.sessions[-1])

    def test_price_units_do_not_matter(self):
        data = synthetic()
        scaled = Prices(data.dates, data.symbols, data.close * [5, 10, 0.1, 42, 1])
        np.testing.assert_allclose(
            simulate(data, momentum).equity, simulate(scaled, momentum).equity
        )

    def test_holding_weights_drift_without_free_rebalancing(self):
        prices = panel([[1, 1], [1, 1], [1, 1], [2, 1], [3, 1]])
        run = simulate(prices, equal_weight, lookback=1, initial_cash=100, fee_bps=0)
        np.testing.assert_allclose(run.equity, [100, 100, 150, 200])
        np.testing.assert_allclose(run.sessions[2].weights, [2 / 3, 1 / 3])
        self.assertEqual(run.sessions[-1].turnover, 0)

    def test_partial_exposure(self):
        run = simulate(panel([[1], [1], [1], [2]]), lambda _: [0.25],
                       initial_cash=100, lookback=1, fee_bps=0)
        self.assertAlmostEqual(run.sessions[-1].cash, 75)
        self.assertAlmostEqual(run.sessions[-1].equity, 125)

    def test_fee_is_on_actual_amount_purchased(self):
        prices = panel([[1], [1], [1], [1]])
        run = simulate(prices, equal_weight, lookback=1, fee_bps=100, initial_cash=101)
        self.assertAlmostEqual(run.sessions[1].equity, 100)
        self.assertAlmostEqual(run.sessions[1].fee, 1)
        self.assertAlmostEqual(run.sessions[1].trades[0], 100)
        self.assertAlmostEqual(run.sessions[1].cash, 0)

    def test_exit_to_cash_at_last_close(self):
        orders = iter([[1], [0]])
        run = simulate(panel([[1]] * 4), lambda _: next(orders), fee_bps=100,
                       initial_cash=101, lookback=1, rebalance_every=1)
        end = run.sessions[-1]
        self.assertAlmostEqual(end.cash, 99)
        self.assertAlmostEqual(end.trades[0], -100)
        self.assertAlmostEqual(end.turnover, 1)
        self.assertAlmostEqual(end.fee, 1)

    def test_both_legs_of_a_rotation_cost_money(self):
        orders = iter([[1, 0], [0, 1]])
        run = simulate(panel([[1, 1]] * 4), lambda _: next(orders), fee_bps=100,
                       lookback=1, rebalance_every=1, initial_cash=101)
        end = run.sessions[-1]
        self.assertAlmostEqual(end.equity, 99 / 1.01)
        self.assertAlmostEqual(end.fee, 0.01 * (100 + 99 / 1.01))
        self.assertAlmostEqual(end.turnover, 1 + 0.99 / 1.01)

    def test_unchanged_holdings_have_no_material_fees(self):
        run = simulate(panel([[1, 1]] * 10), equal_weight, lookback=1, rebalance_every=1)
        self.assertEqual(summarize(run)["trade_days"], 1)
        self.assertAlmostEqual(sum(row.fee for row in run.sessions[2:]), 0)

    def test_reconstruct_balances_by_independent_bookkeeping(self):
        prices = synthetic(79)
        run = simulate(prices, momentum, fee_bps=23, lookback=10, rebalance_every=2)
        cash, units = 10_000, np.zeros(5)
        for row, px in zip(run.sessions, prices.close[10:]):
            trades = np.asarray(row.trades)
            units += trades / px
            cash -= trades.sum() + row.fee
            self.assertAlmostEqual(row.fee, np.abs(trades).sum() * 0.0023)
            self.assertAlmostEqual(row.cash, cash)
            self.assertAlmostEqual(row.equity, cash + units @ px)
            self.assertGreaterEqual(row.cash, 0)
            self.assertAlmostEqual(sum(row.weights) + row.cash / row.equity, 1)

    def test_reject_bad_policy_output(self):
        for target in ([-0.01], [1.01], [np.nan], [np.inf], [1, 0], 1.0, [[1]]):
            with self.subTest(target=target), self.assertRaises(ValueError):
                simulate(panel([[1]] * 5), lambda _: target, lookback=1)

    def test_reject_invalid_settings(self):
        for kwargs in (dict(lookback=0), dict(lookback=2.5), dict(lookback=566),
                       dict(rebalance_every=0), dict(fee_bps=-1), dict(fee_bps=10_000),
                       dict(fee_bps=np.nan), dict(initial_cash=0), dict(initial_cash=np.inf)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                simulate(synthetic(), equal_weight, **kwargs)
