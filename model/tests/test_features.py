import unittest

from financial_forecasting.features import FeatureEngineer, SeriesProfiler
from financial_forecasting.schemas import SeriesClass, SeriesData


class FeatureTests(unittest.TestCase):
    def setUp(self):
        periods = tuple("2024-{:02d}".format(month) for month in range(1, 13))
        self.series = SeriesData("e", "cost", periods, tuple(float(value) for value in range(1, 13)), "INR_lakhs", SeriesClass.VARIABLE_COST)
        self.sales = SeriesData("e", "sales", periods, tuple(float(value * 10) for value in range(1, 13)), "INR_lakhs", SeriesClass.REVENUE)

    def test_lags_do_not_use_current_or_future_value(self):
        features = FeatureEngineer().transform(self.series)
        self.assertIsNone(features[0]["lag1"])
        self.assertEqual(features[4]["lag1"], 4.0)
        self.assertEqual(features[4]["rollingMean3"], 3.0)

    def test_calendar_and_driver_features(self):
        row = FeatureEngineer().transform(self.series, self.sales)[11]
        self.assertEqual(row["month"], 12)
        self.assertTrue(row["endOfQuarter"])
        self.assertAlmostEqual(row["costToSalesRatio"], 0.1)

    def test_profile_counts_cycles_and_zeroes(self):
        values = tuple([0.0] * 18 + [2.0] * 6)
        series = SeriesData("e", "sparse", tuple("2023-{:02d}".format((index % 12) + 1) for index in range(24)), values, "INR_lakhs", SeriesClass.UNKNOWN)
        profile = SeriesProfiler().profile(series)
        self.assertEqual(profile.complete_annual_cycles, 2)
        self.assertEqual(profile.zero_frequency, 0.75)


if __name__ == "__main__": unittest.main()
