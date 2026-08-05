import unittest

from financial_forecasting.backtesting import RollingBacktester, metrics
from financial_forecasting.ensemble import AdaptiveEnsemble
from financial_forecasting.schemas import MetricSet, ModelEvaluation, SeriesClass
from tests.common import series


class BacktestingTests(unittest.TestCase):
    def test_metrics_fixture(self):
        result = metrics([10, 20], [12, 18], [5, 10, 20])
        self.assertEqual(result.mae, 2.0)
        self.assertAlmostEqual(result.rmse, 2.0)
        self.assertAlmostEqual(result.wape, 4 / 30, places=6)
        self.assertAlmostEqual(result.bias, 0.0)

    def test_rolling_origin_evaluates_multiple_folds(self):
        evaluation = RollingBacktester((1, 3), 1).evaluate("last_value", series(list(range(1, 25)), category=SeriesClass.REVENUE))
        self.assertGreater(evaluation.diagnostics["folds"], 1)
        self.assertGreater(evaluation.metrics.observations, 1)
        self.assertEqual(evaluation.diagnostics["minimumTrainingSize"], 2)
        self.assertEqual(evaluation.diagnostics["horizonsTested"], [1, 3])

    def test_complex_model_uses_its_own_training_window(self):
        evaluation = RollingBacktester((1, 3), 1).evaluate("damped_holt", series(list(range(1, 13)), category=SeriesClass.REVENUE))
        self.assertEqual(evaluation.diagnostics["minimumTrainingSize"], 8)
        self.assertEqual(evaluation.diagnostics["folds"], 6)
        self.assertEqual(evaluation.diagnostics["testObservationsCovered"], 10)

    def test_seasonal_naive_uses_one_cycle_to_next_cycle_holdout_only_in_backtesting(self):
        values = [float(index) for index in range(12)] * 2
        evaluation = RollingBacktester((12,), 1).evaluate("seasonal_naive", series(values, category=SeriesClass.REVENUE))
        self.assertEqual(evaluation.diagnostics["minimumTrainingSize"], 12)
        self.assertEqual(evaluation.diagnostics["folds"], 1)
        self.assertEqual(evaluation.diagnostics["horizonsTested"], [12])
        self.assertAlmostEqual(evaluation.metrics.wape, 0.0)

    def test_ensemble_weights_sum_to_one_and_keep_baseline_floor(self):
        good_complex = ModelEvaluation("damped_holt", MetricSet(1, 1, 0.01, 1, 0, 10), {}, {})
        weak_baseline = ModelEvaluation("last_value", MetricSet(10, 10, 1.0, 10, 0, 10), {}, {})
        components = AdaptiveEnsemble(0.1).components([good_complex, weak_baseline])
        for field in ("weight_1_to_3", "weight_4_to_12", "weight_13_to_24"):
            self.assertAlmostEqual(sum(getattr(item, field) for item in components), 1.0)
            self.assertGreaterEqual(getattr(next(item for item in components if item.model_name == "last_value"), field), 0.1)

    def test_ensemble_combination_uses_horizon_bands(self):
        components = AdaptiveEnsemble().components([
            ModelEvaluation("last_value", MetricSet(1, 1, 1, 1, 0, 1), {}, {}),
            ModelEvaluation("damped_holt", MetricSet(1, 1, 1, 1, 0, 1), {}, {}),
        ])
        output = AdaptiveEnsemble().combine({"last_value": [1] * 13, "damped_holt": [3] * 13}, components, 13)
        self.assertEqual(len(output), 13)
        self.assertTrue(all(1 <= value <= 3 for value in output))


if __name__ == "__main__": unittest.main()
