import unittest
from dataclasses import replace

from financial_forecasting.history import HistoryMerger
from financial_forecasting.schemas import CanonicalDataset, ReportingBasis
from tests.common import observation, populated


def dataset(items):
    return CanonicalDataset(list(items), {}, {"sales": {"sourceRow": 7, "unit": "INR_lakhs", "role": "reported_input"}}, [])


class HistoryTests(unittest.TestCase):
    def test_actual_beats_forecast_overlap(self):
        forecast = observation(value=10, basis=ReportingBasis.FORECAST, source="forecast.xlsx")
        actual = observation(value=12, basis=ReportingBasis.ACTUAL, source="actual.xlsx")
        merged = HistoryMerger().merge([dataset([forecast]), dataset([actual])])
        self.assertEqual(merged.observations[0].value, 12)
        self.assertEqual(len(merged.conflicts), 1)

    def test_conflicting_actuals_are_flagged(self):
        merged = HistoryMerger().merge([dataset([observation(value=10, source="a.xlsx")]), dataset([observation(value=11, source="b.xlsx")])])
        self.assertTrue(any("Conflicting actual" in warning for warning in merged.warnings))
        self.assertEqual(merged.conflicts[0].reason, "conflicting actual values")

    def test_different_entities_remain_separate(self):
        merged = HistoryMerger().merge([dataset([observation(entity="a")]), dataset([observation(entity="b")])])
        self.assertEqual({item.entity_id for item in merged.observations}, {"a", "b"})

    def test_missing_month_is_detected(self):
        merged = HistoryMerger().merge([dataset([observation("2025-01"), observation("2025-03")])])
        self.assertEqual(merged.missing_periods["e"], ["2025-02"])

    def test_parser_history_has_unique_keys(self):
        merged = HistoryMerger().merge([populated()])
        keys = [item.key for item in merged.observations]
        self.assertEqual(len(keys), len(set(keys)))


if __name__ == "__main__": unittest.main()
