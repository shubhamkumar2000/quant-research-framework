from unittest import TestCase

import numpy as np

from qrf import drawdown, equal_weight, min_variance, momentum, simulate, summarize
from qrf import synthetic, vol_target
from tests.test_engine import panel


class AllocationTests(TestCase):
    def test_known_diagonal_solution(self):
        # Orthogonal zero-mean returns with variances in the ratio 1:4.
        returns = np.array([[1, 0], [-1, 0], [0, 2], [0, -2]]) / 100.0
        window = np.vstack([np.ones(2), (1 + returns).cumprod(axis=0)])
        # A 20% shrink towards the average gives diagonal [1.3, 3.7].
        np.testing.assert_allclose(min_variance(window, shrinkage=0.2), [0.74, 0.26])
        np.testing.assert_allclose(min_variance(window, cap=0.60), [0.60, 0.40])

    def test_single_and_constant_assets(self):
        np.testing.assert_allclose(min_variance(np.ones((4, 3))), [1 / 3] * 3)
        np.testing.assert_allclose(min_variance(np.array([[1], [2], [3]])), [1])

    def test_identical_columns_and_binding_cap(self):
        window = np.column_stack(([1, 2, 1, 2], [1, 2, 1, 2], [1, 1, 1, 1]))
        np.testing.assert_allclose(min_variance(window, cap=0.50), [0.25, 0.25, 0.50])

    def test_constrained_frontier_beats_equal_weight_on_its_objective(self):
        prices = synthetic().close
        for i in range(0, 500, 25):
            window = prices[i : i + 30]
            cov = np.cov((window[1:] / window[:-1] - 1).T)
            cov = 0.85 * cov + 0.15 * np.eye(5) * np.trace(cov) / 5
            w, naive = min_variance(window, cap=0.3), equal_weight(window)
            self.assertTrue(np.all((w >= 0) & (w <= 0.3)))
            self.assertAlmostEqual(w.sum(), 1.0)
            self.assertLessEqual(w @ cov @ w, naive @ cov @ naive + 1e-12)

    def test_reject_bad_constraints(self):
        for settings in (dict(cap=0.3), dict(cap=2), dict(shrinkage=0), dict(shrinkage=1.1)):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                min_variance(np.ones((5, 3)), **settings)
        with self.assertRaises(ValueError):
            min_variance(np.ones((2, 3)))

    def test_momentum_ties_and_all_negative(self):
        window = np.array([[1, 1, 1], [2, 2, 0.5]])
        np.testing.assert_allclose(momentum(window), [0.5, 0.5, 0])
        np.testing.assert_allclose(momentum(np.array([[2, 2], [1, 2]])), [0, 0])

    def test_vol_target_cuts_risk_and_never_levers(self):
        window = synthetic().close[:64]
        portfolio_returns = (window[1:] / window[:-1] - 1) @ equal_weight(window)
        risk = np.std(portfolio_returns, ddof=1) * np.sqrt(252)
        self.assertAlmostEqual(vol_target(equal_weight, risk / 2)(window).sum(), 0.5)
        self.assertAlmostEqual(vol_target(equal_weight, risk * 2)(window).sum(), 1)
        self.assertAlmostEqual(vol_target(equal_weight, 0.1)(np.ones((4, 2))).sum(), 1)

    def test_vol_target_rejects_bad_inputs(self):
        for limit in (0, -1, np.inf, np.nan):
            with self.assertRaises(ValueError):
                vol_target(equal_weight, limit)
        with self.assertRaises(ValueError):
            vol_target(lambda _: [2.0], 0.1)(np.ones((5, 1)))


class MetricTests(TestCase):
    def test_hand_computed_returns_and_drawdown(self):
        run = simulate(panel([[5], [5], [5], [10], [8]]), equal_weight, lookback=1, fee_bps=0)
        metrics = summarize(run, periods=3)
        self.assertEqual(metrics["intervals"], 3)
        self.assertAlmostEqual(metrics["total_return"], 0.6)
        self.assertAlmostEqual(metrics["annualized_return"], 0.6)
        self.assertAlmostEqual(metrics["max_drawdown"], -0.2)
        np.testing.assert_allclose(drawdown(run), [0, 0, 0, -0.2])
        vol = np.std([0, 1, -0.2], ddof=1) * np.sqrt(3)
        self.assertAlmostEqual(metrics["annualized_volatility"], vol)
        self.assertAlmostEqual(metrics["sharpe"], 0.8 / vol)

    def test_flat_path_has_undefined_sharpe(self):
        run = simulate(panel([[1]] * 5), equal_weight, lookback=1, fee_bps=0)
        self.assertIsNone(summarize(run)["sharpe"])
        with self.assertRaises(ValueError):
            summarize(run, periods=0)
