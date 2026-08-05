import json
import io
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

from financial_forecasting.cli import main
from financial_forecasting.engine import ForecastEngine
from financial_forecasting.reporting import ExcelExporter, JsonExporter
from tests.common import BLANK_XLSX, PARSER_JSON


class EngineReportingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = ForecastEngine().run([PARSER_JSON], 12, ["company_001"])

    def test_end_to_end_validation_passes(self):
        entity = self.payload["entities"]["company_001"]
        self.assertTrue(entity["validation"]["passed"])
        self.assertEqual(entity["lineItemModels"]["sales_gross_amount"]["selectedMethod"], "ensemble")

    def test_intervals_widen_with_horizon(self):
        points = self.payload["entities"]["company_001"]["forecast"]["base"]["sales_gross_amount"]
        widths = [point["upper95"] - point["lower95"] for point in points]
        self.assertTrue(all(right >= left for left, right in zip(widths, widths[1:])))

    def test_scenarios_and_annual_summary_exist(self):
        entity = self.payload["entities"]["company_001"]
        self.assertIn("conservative", entity["forecast"]); self.assertIn("aggressive", entity["forecast"]); self.assertIn("FY27", entity["annualSummaries"]["base"])

    def test_blank_workbook_runs_with_explicit_fallback_warnings(self):
        payload = ForecastEngine().run([BLANK_XLSX], 12, ["blank"])
        self.assertTrue(any("explicit assumed-zero policy" in warning for warning in payload["warnings"]))

    def test_json_and_excel_export(self):
        with tempfile.TemporaryDirectory() as directory:
            json_path = JsonExporter().export(self.payload, Path(directory) / "forecast.json")
            xlsx_path = ExcelExporter().export(self.payload, Path(directory) / "forecast.xlsx", "company_001")
            loaded = json.loads(json_path.read_text()); self.assertTrue(loaded["validation"]["allEntitiesPassed"])
            self.assertTrue(zipfile.is_zipfile(xlsx_path))
            with zipfile.ZipFile(xlsx_path) as archive:
                self.assertIn("xl/worksheets/sheet8.xml", archive.namelist())
                workbook = archive.read("xl/workbook.xml").decode()
                self.assertIn('name="Summary"', workbook); self.assertIn('name="Growth Design"', workbook); self.assertIn('name="Diagnostics"', workbook); self.assertIn('name="Intervals"', workbook)
                styles = archive.read("xl/styles.xml").decode()
                self.assertIn('formatCode="#,##0.0;[Red](#,##0.0);-"', styles)
                self.assertNotIn("#\\,##0.0", styles)
                summary = archive.read("xl/worksheets/sheet1.xml").decode()
                self.assertIn("NOT ESTABLISHED", summary); self.assertIn("Raw statistical ensemble projection", summary)
                growth = archive.read("xl/worksheets/sheet2.xml").decode()
                self.assertIn("Operational run-rate anchor", growth); self.assertIn("Final model weight", growth)
                assumptions = archive.read("xl/worksheets/sheet7.xml").decode()
                self.assertIn("assumed_zero_due_to_no_history", assumptions); self.assertIn("unlabelled_row_36", assumptions)
                self.assertIn("--annual-assumption", assumptions)
                checks = archive.read("xl/worksheets/sheet8.xml").decode()
                self.assertIn("MODEL CONTROL STATUS", checks); self.assertIn("SOURCE / HORIZON CONTROLS", checks)
                self.assertIn("next_twelve_months_total", checks)
                sheet = archive.read("xl/worksheets/sheet3.xml").decode()
                self.assertIn("ebitda_amount", sheet); self.assertIn("<f>", sheet)
                self.assertIn('<mergeCell ref="A1:F1"/>', sheet)
                self.assertLess(sheet.index("sales_gross_amount"), sheet.index("total_sales_amount"))
                self.assertLess(sheet.index("total_sales_amount"), sheet.index("cogs_without_labour_amount"))

    def test_cli_writes_both_formats(self):
        with tempfile.TemporaryDirectory() as directory:
            with redirect_stdout(io.StringIO()):
                code = main([str(PARSER_JSON), "--entity-id", "company_001", "--horizon", "12", "--output-dir", directory])
            self.assertEqual(code, 0); self.assertTrue((Path(directory) / "forecast.json").is_file()); self.assertTrue((Path(directory) / "forecast_company_001.xlsx").is_file())

    def test_cli_accepts_manual_annual_assumption(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            code = main([str(PARSER_JSON), "--entity-id", "company_001", "--horizon", "12", "--annual-assumption", "interest_finance_cost_amount=24", "--output-dir", directory])
            loaded = json.loads((Path(directory) / "forecast.json").read_text())
        self.assertEqual(code, 0)
        self.assertEqual(loaded["forecastConfiguration"]["annualAssumptions"]["interest_finance_cost_amount"], 24.0)

    def test_cli_returns_nonzero_for_missing_input(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            code = main([str(Path(directory) / "missing.xlsx"), "--output-dir", directory])
        self.assertEqual(code, 1)


if __name__ == "__main__": unittest.main()
