import io
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

from financial_forecasting.cli import main
from financial_forecasting.engine import ForecastEngine
from financial_forecasting.parser_adapter import ParserAdapter
from financial_forecasting.reporting import ExcelExporter
from financial_forecasting.schemas import CanonicalDataset, ValueStatus
from tests.common import BEST_BUY_XLSX, CORPORACION_XLSX, FILLED_XLSX, ROSSMANN_2013_XLSX, ROSSMANN_2014_XLSX, TARGET_XLSX, WALMART_XLSX

ONE_C_FILES = [Path("../parser/input/1C_FY13.xlsx"), Path("../parser/input/1C_FY14.xlsx"), Path("../parser/input/1C_FY15.xlsx")]


class StaticAdapter:
    def __init__(self, dataset):
        self.dataset = dataset

    def canonicalize(self, source, entity_id=None):
        return self.dataset


class SourceSemanticsTests(unittest.TestCase):
    @unittest.skipUnless(BEST_BUY_XLSX.is_file(), "Best Buy fixture is not present in parser/input")
    def test_public_company_units_and_synthetic_status_are_preserved(self):
        dataset = ParserAdapter().canonicalize(BEST_BUY_XLSX, "Best_Buy")
        metadata = dataset.metadata["statementMetadata"]
        self.assertEqual(metadata["currency"], "USD")
        self.assertEqual(metadata["primaryUnit"], "USD_millions")
        self.assertIsNone(metadata["memorandumUnit"])
        self.assertEqual(metadata["historyObservationType"], "synthetic_allocated")
        self.assertFalse(any(line.startswith("memo_") for line in dataset.line_items))
        sales = [item for item in dataset.observations if item.line_item_id == "sales_gross_amount"]
        labour = [item for item in dataset.observations if item.line_item_id == "labour_cost_amount"]
        self.assertTrue(all(item.unit == "USD_millions" and item.value_status == ValueStatus.SYNTHETIC_ALLOCATED for item in sales))
        self.assertTrue(all(item.value_status == ValueStatus.NOT_SEPARATELY_DISCLOSED for item in labour))

    def test_all_synthetic_retailer_inputs_fail_closed(self):
        original = ParserAdapter().canonicalize(FILLED_XLSX, "synthetic")
        statement = dict(original.metadata["statementMetadata"])
        statement.update({
            "currency": "USD", "primaryUnit": "USD_millions", "memorandumUnit": None,
            "historyObservationType": "synthetic_allocated", "monthlyObservationsEligibleForForecasting": False,
        })
        for entity in ("Best_Buy", "Target", "Walmart"):
            metadata = dict(original.metadata); metadata["entityId"] = entity; metadata["statementMetadata"] = statement
            dataset = CanonicalDataset(
                [replace(item, entity_id=entity, unit="USD_millions", value_status=ValueStatus.SYNTHETIC_ALLOCATED) for item in original.observations if item.unit != "INR_crore"],
                metadata,
                {line: {**details, "unit": "USD_millions"} for line, details in original.line_items.items() if details.get("unit") != "INR_crore"},
                original.warnings,
            )
            with self.subTest(entity=entity), self.assertRaisesRegex(ValueError, "synthetic monthly allocations"):
                ForecastEngine(parser_adapter=StaticAdapter(dataset)).run([Path("synthetic.xlsx")], 12, [entity])

    @unittest.skipUnless(BEST_BUY_XLSX.is_file(), "Best Buy fixture is not present in parser/input")
    def test_cli_rejects_synthetic_retailer_without_writing_outputs(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()) as output:
            code = main([str(BEST_BUY_XLSX), "--entity-id", "Best_Buy", "--output-dir", directory])
            generated = list(Path(directory).iterdir())
        self.assertEqual(code, 1)
        self.assertEqual(generated, [])
        self.assertIn("synthetic monthly allocations", output.getvalue())

    @unittest.skipUnless(all(path.is_file() for path in CORPORACION_XLSX), "Corporación fixtures are not present in parser/input")
    def test_mixed_quality_operational_units_are_sales_only(self):
        dataset = ParserAdapter().canonicalize(CORPORACION_XLSX[0], "Corporacion")
        metadata = dataset.metadata["statementMetadata"]
        self.assertEqual(metadata["currency"], "non_currency")
        self.assertEqual(metadata["primaryUnit"], "recorded_sales_units")
        self.assertEqual(metadata["historyObservationType"], "mixed_quality_monthly")
        self.assertEqual(metadata["forecastScope"], "sales_only")
        self.assertTrue(dataset.line_items["sales_gross_amount"]["forecastEligible"])
        self.assertFalse(dataset.line_items["cogs_without_labour_amount"]["forecastEligible"])
        synthetic_costs = [item for item in dataset.observations if item.line_item_id == "cogs_without_labour_amount"]
        self.assertTrue(all(item.value_status == ValueStatus.SYNTHETIC_ESTIMATE for item in synthetic_costs))

        payload = ForecastEngine().run(CORPORACION_XLSX, 12, ["Corporacion"])
        entity = payload["entities"]["Corporacion"]
        self.assertTrue(entity["validation"]["passed"])
        self.assertEqual(entity["sourceMetadata"]["forecastScope"], "sales_only")
        self.assertEqual(entity["sourceMetadata"]["primaryUnit"], "recorded_sales_units")
        self.assertEqual(entity["historyProfile"]["historyMonths"], 36)
        self.assertEqual(set(entity["forecast"]["base"]), {"sales_gross_amount"})
        self.assertEqual(len(payload["sourceLineage"]), 36)
        self.assertTrue(any("Sales-only forecast scope" in warning for warning in payload["warnings"]))

        with tempfile.TemporaryDirectory() as directory:
            workbook_path = ExcelExporter().export(payload, Path(directory) / "corporacion.xlsx", "Corporacion")
            with zipfile.ZipFile(workbook_path) as archive:
                summary = archive.read("xl/worksheets/sheet1.xml").decode()
                scenarios = archive.read("xl/worksheets/sheet4.xml").decode()
        self.assertIn("Sales Forecast Review", summary)
        self.assertIn("recorded sales units", summary)
        self.assertNotIn("EBITDA", summary)
        self.assertIn("Sales Scenario Comparison", scenarios)

    @unittest.skipUnless(ROSSMANN_2013_XLSX.is_file() and ROSSMANN_2014_XLSX.is_file(), "Rossmann fixtures are not present in parser/input")
    def test_one_cycle_uses_the_candidate_model_ensemble(self):
        history = ParserAdapter().canonicalize(ROSSMANN_2013_XLSX, "Rossmann")
        historical_sales = [item.value for item in history.observations if item.line_item_id == "sales_gross_amount"]
        holdout = ParserAdapter().canonicalize(ROSSMANN_2014_XLSX, "Rossmann")
        held_out_sales = sum(item.value for item in holdout.observations if item.line_item_id == "sales_gross_amount")
        payload = ForecastEngine().run([ROSSMANN_2013_XLSX], 12, ["Rossmann"])
        entity = payload["entities"]["Rossmann"]
        base = entity["nextTwelveMonthsSummaries"]["base"]["sales_gross_amount"]
        self.assertEqual(entity["sourceMetadata"]["fiscalYearStartMonth"], 1)
        self.assertEqual(entity["sourceMetadata"]["fiscalCalendarEvidence"], "inferred_from_declared_fiscal_period_and_monthly_dates")
        diagnostic = entity["lineItemModels"]["sales_gross_amount"]
        self.assertEqual(diagnostic["selectedMethod"], "ensemble")
        self.assertGreaterEqual(len(diagnostic["components"]), 2)
        self.assertGreater(base, sum(historical_sales))
        self.assertLess(base, diagnostic["preGuardrailForecastTotal"])
        self.assertTrue(all(component["weight_13_to_24"] > 0 for component in diagnostic["components"]))
        evidence = entity["scenarioMethodology"]["salesCalibration"]["evidence"]
        self.assertEqual(evidence["anchorStrategy"], "trailing_twelve_month_total_for_short_history")
        self.assertEqual(evidence["annualCycleEvidenceWeight"], 0.0)
        self.assertTrue(evidence["growthLedMode"])
        self.assertEqual(evidence["oneCycleProjectionWeight"], 0.25)
        self.assertEqual(evidence["trendGrowthModelWeight"], 0.0)
        with tempfile.TemporaryDirectory() as directory:
            path = ExcelExporter().export(payload, Path(directory) / "rossmann.xlsx", "Rossmann")
            with zipfile.ZipFile(path) as archive:
                forecast = archive.read("xl/worksheets/sheet3.xml").decode()
                scenarios = archive.read("xl/worksheets/sheet4.xml").decode()
        self.assertIn("Next 12 Months Total", forecast)
        self.assertNotIn("FY14", forecast)
        self.assertNotIn("FY14", scenarios)
        self.assertIn("Next 12 Months Scenario Comparison", scenarios)

    @unittest.skipUnless(ROSSMANN_2013_XLSX.is_file(), "Rossmann 2013 fixture is not present in parser/input")
    def test_long_horizon_uses_source_fiscal_calendar_and_excludes_partial_years(self):
        payload = ForecastEngine().run([ROSSMANN_2013_XLSX], 30, ["Rossmann"])
        entity = payload["entities"]["Rossmann"]
        annual_sales = {year: values["sales_gross_amount"] for year, values in entity["annualSummaries"]["base"].items()}
        expected_periods = (["2014-{:02d}".format(month) for month in range(1, 13)] +
                            ["2015-{:02d}".format(month) for month in range(1, 13)] +
                            ["2016-{:02d}".format(month) for month in range(1, 7)])
        self.assertEqual(entity["forecastPeriods"], expected_periods)
        self.assertEqual(list(annual_sales), ["FY14", "FY15", "FY16"])
        self.assertGreater(annual_sales["FY15"], annual_sales["FY14"])
        self.assertLess(annual_sales["FY16"], annual_sales["FY15"])
        self.assertEqual(entity["scenarioMethodology"]["salesCalibration"]["base"]["method"], "growth_led_one_cycle_ensemble_blend")
        with tempfile.TemporaryDirectory() as directory:
            path = ExcelExporter().export(payload, Path(directory) / "rossmann-30.xlsx", "Rossmann")
            with zipfile.ZipFile(path) as archive:
                forecast = archive.read("xl/worksheets/sheet3.xml").decode()
                scenarios = archive.read("xl/worksheets/sheet4.xml").decode()
        for worksheet in (forecast, scenarios):
            self.assertIn("FY14", worksheet)
            self.assertIn("FY15", worksheet)
            self.assertNotIn("FY16", worksheet)
            self.assertNotIn("FY17", worksheet)
            self.assertIn("complete 12-month", worksheet)

    @unittest.skipUnless(ROSSMANN_2014_XLSX.is_file(), "Rossmann 2014 fixture is not present in parser/input")
    def test_growth_led_mode_uses_a_cautious_one_cycle_ensemble_blend(self):
        history = ParserAdapter().canonicalize(ROSSMANN_2014_XLSX, "Rossmann")
        actual = [item.value for item in history.observations if item.line_item_id == "sales_gross_amount"]
        payload = ForecastEngine().run([ROSSMANN_2014_XLSX], 24, ["Rossmann"], growth_led=True)
        entity = payload["entities"]["Rossmann"]
        evidence = entity["scenarioMethodology"]["salesCalibration"]["evidence"]
        annual = entity["annualSummaries"]["base"]
        forecast = [point["value"] for point in entity["forecast"]["base"]["sales_gross_amount"][:12]]
        self.assertTrue(payload["forecastConfiguration"]["growthLed"])
        self.assertTrue(evidence["growthLedMode"])
        self.assertEqual(evidence["oneCycleProjectionWeight"], 0.25)
        self.assertEqual(entity["scenarioMethodology"]["salesCalibration"]["base"]["method"], "growth_led_one_cycle_ensemble_blend")
        self.assertGreater(annual["FY15"]["sales_gross_amount"], sum(actual))
        self.assertLess(annual["FY15"]["sales_gross_amount"], evidence["rawStatisticalFirstYear"])
        self.assertGreater(annual["FY16"]["sales_gross_amount"], annual["FY15"]["sales_gross_amount"])
        for actual_value, forecast_value in zip(actual, forecast):
            self.assertAlmostEqual(actual_value / sum(actual), forecast_value / sum(forecast), places=5)

    @unittest.skipUnless(ROSSMANN_2013_XLSX.is_file() and ROSSMANN_2014_XLSX.is_file(), "Rossmann fixtures are not present in parser/input")
    def test_two_cycles_use_a_model_selected_long_horizon_path(self):
        entity = ForecastEngine().run([ROSSMANN_2013_XLSX, ROSSMANN_2014_XLSX], 60, ["Rossmann"])["entities"]["Rossmann"]
        annual_sales = [summary["sales_gross_amount"] for summary in entity["annualSummaries"]["base"].values()]
        self.assertTrue(all(right > left for left, right in zip(annual_sales, annual_sales[1:])))
        blocks = entity["scenarioMethodology"]["salesCalibration"]["base"]["blocks"]
        diagnostic = entity["lineItemModels"]["sales_gross_amount"]
        self.assertEqual(diagnostic["selectedMethod"], "ensemble")
        self.assertIn("seasonal_naive", [component["model_name"] for component in diagnostic["components"]])
        self.assertEqual(entity["scenarioMethodology"]["salesCalibration"]["base"]["method"], "evidence_weighted_run_rate_path")
        self.assertTrue(all(block["rawTotal"] > 0 for block in blocks))
        self.assertTrue(all(block["monthlyPathMethod"] == "seasonal_profile_annual_target" for block in blocks))
        self.assertNotIn("longHorizonGrowthPrior", blocks[1])
        actual_2014 = [item.value for item in ParserAdapter().canonicalize(ROSSMANN_2014_XLSX, "Rossmann").observations if item.line_item_id == "sales_gross_amount"]
        forecast_2015 = [point["value"] for point in entity["forecast"]["base"]["sales_gross_amount"][:12]]
        for actual, forecast in zip(actual_2014, forecast_2015):
            self.assertAlmostEqual(actual / sum(actual_2014), forecast / sum(forecast_2015), places=5)
        self.assertFalse(all(right < left for left, right in zip(forecast_2015, forecast_2015[1:])))

    def test_source_unit_mismatch_fails_before_forecasting(self):
        dataset = ParserAdapter().canonicalize(FILLED_XLSX, "mismatch")
        metadata = dict(dataset.metadata)
        statement = dict(metadata["statementMetadata"])
        statement.update({"currency": "USD", "primaryUnit": "USD_millions", "memorandumUnit": None})
        metadata["statementMetadata"] = statement
        bad = CanonicalDataset(dataset.observations, metadata, dataset.line_items, dataset.warnings)
        with self.assertRaisesRegex(ValueError, "source unit mismatch"):
            ForecastEngine(parser_adapter=StaticAdapter(bad)).run([Path("ignored.xlsx")], 12, ["mismatch"])

    @unittest.skipUnless(all(path.is_file() for path in ONE_C_FILES), "1C fiscal-transition fixtures are not present in parser/input")
    def test_fiscal_calendar_transition_uses_latest_source_calendar(self):
        entity = ForecastEngine().run(ONE_C_FILES, 24, ["1C_2013_2014_2015"])["entities"]["1C_2013_2014_2015"]
        metadata = entity["sourceMetadata"]
        self.assertTrue(entity["validation"]["passed"])
        self.assertEqual(metadata["currency"], "INR")
        self.assertEqual(metadata["primaryUnit"], "INR_lakhs")
        self.assertEqual(metadata["fiscalYearStartMonth"], 11)
        self.assertEqual(metadata["fiscalCalendarEvidence"], "transition_uses_latest_source_fiscal_calendar")
        self.assertTrue(metadata["fiscalCalendarTransition"])
        self.assertEqual({item["fiscalYearStartMonth"] for item in metadata["sourceFiscalCalendars"]}, {1, 11})

    def test_cross_fiscal_summary_uses_complete_next_twelve_months(self):
        dataset = ParserAdapter().canonicalize(FILLED_XLSX, "cross_fiscal")
        original_periods = sorted({item.period for item in dataset.observations})
        shifted_periods = ["2024-{:02d}".format(month) for month in range(2, 13)] + ["2025-01"]
        mapping = dict(zip(original_periods, shifted_periods))
        observations = [replace(item, entity_id="cross_fiscal", period=mapping[item.period]) for item in dataset.observations]
        metadata = dict(dataset.metadata); metadata["entityId"] = "cross_fiscal"; metadata["monthlyPeriods"] = shifted_periods
        shifted = CanonicalDataset(observations, metadata, dataset.line_items, dataset.warnings)
        payload = ForecastEngine(parser_adapter=StaticAdapter(shifted)).run([Path("ignored.xlsx")], 12, ["cross_fiscal"])
        entity = payload["entities"]["cross_fiscal"]
        base = entity["nextTwelveMonthsSummaries"]["base"]["sales_gross_amount"]
        partials = entity["annualSummaries"]["base"]
        self.assertEqual(list(partials), ["FY25", "FY26"])
        self.assertAlmostEqual(base, sum(period["sales_gross_amount"] for period in partials.values()), places=5)
        self.assertTrue(next(check for check in entity["validation"]["checks"] if check["name"] == "scenario_ordering_full_horizon")["passed"])
        with tempfile.TemporaryDirectory() as directory:
            workbook_path = ExcelExporter().export(payload, Path(directory) / "cross_fiscal.xlsx", "cross_fiscal")
            with zipfile.ZipFile(workbook_path) as archive:
                summary = archive.read("xl/worksheets/sheet1.xml").decode()
                forecast = archive.read("xl/worksheets/sheet3.xml").decode()
                scenarios = archive.read("xl/worksheets/sheet4.xml").decode()
        self.assertIn("Next 12 Months Scenario Comparison", summary)
        self.assertIn(str(base), summary)
        self.assertIn("Next 12 Months Total", forecast)
        self.assertIn("Next 12 Months", scenarios)
        self.assertNotIn("FY25", scenarios)


if __name__ == "__main__": unittest.main()
