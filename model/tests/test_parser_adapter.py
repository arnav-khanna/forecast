import unittest
from collections import Counter

from financial_forecasting.parser_adapter import ParserAdapter
from financial_forecasting.schemas import RowRole, ValueStatus
from tests.common import BLANK_XLSX, FILLED_XLSX, PARSER_JSON


class ParserAdapterTests(unittest.TestCase):
    def test_json_payload_maps_all_monthly_line_items(self):
        dataset = ParserAdapter().canonicalize(PARSER_JSON, "company_001")
        self.assertEqual(len(dataset.observations), 456)
        self.assertEqual(len(dataset.line_items), 38)
        self.assertEqual({item.period for item in dataset.observations}, {"2025-{:02d}".format(month) for month in range(4, 13)} | {"2026-{:02d}".format(month) for month in range(1, 4)})
        self.assertEqual(dataset.metadata["statementMetadata"]["fiscalYearStartMonth"], 4)
        self.assertEqual(dataset.metadata["statementMetadata"]["fiscalCalendarEvidence"], "inferred_from_declared_fiscal_period_and_monthly_dates")

    def test_annual_total_is_not_a_monthly_observation(self):
        dataset = ParserAdapter().canonicalize(PARSER_JSON, "company_001")
        self.assertNotIn("FY26 Total", {item.period for item in dataset.observations})

    def test_formula_lineage_and_roles_are_preserved(self):
        dataset = ParserAdapter().canonicalize(PARSER_JSON, "company_001")
        total = next(item for item in dataset.observations if item.line_item_id == "total_sales_amount" and item.period == "2025-04")
        sales = next(item for item in dataset.observations if item.line_item_id == "sales_gross_amount" and item.period == "2025-04")
        self.assertEqual(total.formula, "=C7+C8+C9+C10")
        self.assertEqual(total.source_cell, "C11")
        self.assertEqual(total.row_role, RowRole.CALCULATED_AMOUNT)
        self.assertEqual(sales.row_role, RowRole.REPORTED_INPUT)

    def test_percentage_values_use_canonical_ratios(self):
        dataset = ParserAdapter().canonicalize(PARSER_JSON, "company_001")
        gross_margin = next(item for item in dataset.observations if item.line_item_id == "gross_margin_percent" and item.period == "2025-04")
        self.assertAlmostEqual(gross_margin.value, 8.8 / 18.0, places=6)
        self.assertEqual(gross_margin.unit, "ratio")

    def test_blank_workbook_preserves_blank_zero_and_formula_status(self):
        dataset = ParserAdapter().canonicalize(BLANK_XLSX, "blank")
        counts = Counter(item.value_status for item in dataset.observations)
        self.assertGreater(counts[ValueStatus.BLANK], 0)
        self.assertGreater(counts[ValueStatus.REPORTED_ZERO], 0)
        self.assertGreater(counts[ValueStatus.FORMULA_CALCULATED], 0)

    def test_populated_workbook_invokes_existing_parser(self):
        dataset = ParserAdapter().canonicalize(FILLED_XLSX, "filled")
        sales = [item.value for item in dataset.observations if item.line_item_id == "sales_gross_amount"]
        self.assertEqual(sales[0], 18.0)
        self.assertEqual(sales[-1], 68.0)

    def test_unlabelled_populated_row_is_preserved(self):
        dataset = ParserAdapter().canonicalize(FILLED_XLSX, "filled")
        unresolved = [item for item in dataset.observations if item.line_item_id == "unlabelled_row_36"]
        self.assertEqual(len(unresolved), 12)
        self.assertTrue(all(item.value_status == ValueStatus.UNRESOLVED for item in unresolved))


if __name__ == "__main__": unittest.main()
