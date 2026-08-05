import unittest

from financial_forecasting.eligibility import EligibilityPolicy
from financial_forecasting.models import AdditiveETS, DampedHolt, HistoricalMean, LastValue, LinearTrend, MovingAverage, OccurrenceSeverity, RatioToSales, SalesRegression, SeasonalNaive
from financial_forecasting.schemas import SeriesClass, SeriesData
from tests.common import series


class ModelTests(unittest.TestCase):
    def test_baselines(self):
        data = series([1, 2, 3, 4])
        self.assertEqual(LastValue().fit(data).predict(2), [4.0, 4.0])
        self.assertEqual(HistoricalMean().fit(data).predict(1), [2.5])
        self.assertEqual(MovingAverage(2).fit(data).predict(1), [3.5])

    def test_linear_trend_extends_sequence(self):
        forecast = LinearTrend().fit(series([1, 2, 3, 4, 5])).predict(2)
        self.assertAlmostEqual(forecast[0], 6.0)
        self.assertAlmostEqual(forecast[1], 7.0)

    def test_damped_holt_has_finite_forecast(self):
        forecast = DampedHolt().fit(series(list(range(1, 19)))).predict(12)
        self.assertEqual(len(forecast), 12)
        self.assertTrue(all(abs(value) < 1000 for value in forecast))

    def test_seasonal_models_require_two_cycles(self):
        short = series(list(range(12))); long = series([float(index % 12) for index in range(36)])
        self.assertFalse(SeasonalNaive().supports(short)); self.assertTrue(SeasonalNaive().supports(long)); self.assertTrue(AdditiveETS().supports(long))
        self.assertEqual(SeasonalNaive().fit(long).predict(12), [float(index) for index in range(12)])

    def test_ratio_to_sales(self):
        cost = series([1, 2, 3, 4, 5, 6], category=SeriesClass.VARIABLE_COST)
        sales = series([10, 20, 30, 40, 50, 60], line="sales", category=SeriesClass.REVENUE)
        context = {"driver_history": sales, "driver_future": [70, 80]}
        self.assertEqual(RatioToSales().fit(cost, context).predict(2, context), [7.0, 8.0])

    def test_sales_regression(self):
        cost = series([3, 5, 7, 9, 11, 13], category=SeriesClass.VARIABLE_COST)
        sales = series([1, 2, 3, 4, 5, 6], line="sales", category=SeriesClass.REVENUE)
        context = {"driver_history": sales, "driver_future": [7, 8]}
        forecast = SalesRegression().fit(cost, context).predict(2, context)
        self.assertAlmostEqual(forecast[0], 15.0); self.assertAlmostEqual(forecast[1], 17.0)

    def test_occurrence_severity(self):
        forecast = OccurrenceSeverity().fit(series([0, 0, 10, 0, 0, 10], category=SeriesClass.INTERMITTENT_COST)).predict(1)
        self.assertAlmostEqual(forecast[0], 10 / 3)

    def test_history_eligibility_blocks_annual_seasonality(self):
        policy = EligibilityPolicy(); short = series(list(range(18)), category=SeriesClass.REVENUE); long = series(list(range(24)), category=SeriesClass.REVENUE)
        self.assertNotIn("seasonal_naive", policy.eligible(short))
        self.assertIn("seasonal_naive", policy.eligible(long))


if __name__ == "__main__": unittest.main()
