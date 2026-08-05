import json
import shutil
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from business_plan_api.app import create_server
from business_plan_api.ingestion import ingest_workbook
from business_plan_api.mapping import build_forecast_inputs
from business_plan_api.pipeline import run_pipeline
from business_plan_api.schemas import SECTIONS, intake_template
from business_plan_api.store import IntakeStore
from business_plan_api.validation import ValidationError, validate_intake


class IntakeContractTests(unittest.TestCase):
    def test_template_has_every_requested_section_and_is_valid(self):
        intake = intake_template()
        self.assertEqual(set(intake["sections"]), set(SECTIONS))
        self.assertEqual(validate_intake(intake), intake)

    def test_unknown_fields_and_invalid_dates_are_rejected(self):
        intake = intake_template()
        intake["company"]["typo_currency"] = "INR"
        intake["company"]["as_of_date"] = "2026-02-30"
        with self.assertRaises(ValidationError) as raised:
            validate_intake(intake)
        paths = {item["path"] for item in raised.exception.errors}
        self.assertIn("$.company.typo_currency", paths)
        self.assertIn("$.company.as_of_date", paths)

    def test_forecast_mapping_retains_review_boundary(self):
        intake = intake_template()
        intake["sections"]["forecast_and_scenarios"] = {
            "forecast_horizon_months": 24,
            "base_case": {
                "annual_revenue_growth_rate": 0.12,
                "annual_line_item_assumptions": {"interest_finance_cost_amount": 24.0},
            },
        }
        handoff = build_forecast_inputs(validate_intake(intake))
        self.assertEqual(handoff["forecast_horizon_months"], 24)
        self.assertEqual(handoff["supported_model_overrides"]["sales_growth"], 0.12)
        self.assertEqual(handoff["supported_model_overrides"]["annual_assumptions"], {"interest_finance_cost_amount": 24.0})
        self.assertTrue(handoff["requires_human_review"])


class StoreAndHttpTests(unittest.TestCase):
    def test_store_creates_and_replaces_record(self):
        with tempfile.TemporaryDirectory() as directory:
            store = IntakeStore(Path(directory))
            intake = validate_intake(intake_template())
            created = store.create(intake, build_forecast_inputs(intake))
            self.assertEqual(store.list()[0]["id"], created["id"])
            intake["submission_notes"] = "Updated after review."
            updated = store.replace(created["id"], intake, build_forecast_inputs(intake))
            self.assertEqual(updated["intake"]["submission_notes"], "Updated after review.")

    def test_http_create_and_forecast_input_routes(self):
        with tempfile.TemporaryDirectory() as directory:
            server = create_server("127.0.0.1", 0, Path(directory))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                body = json.dumps(intake_template())
                connection.request("POST", "/v1/intakes", body=body, headers={"Content-Type": "application/json"})
                response = connection.getresponse()
                created = json.loads(response.read())
                self.assertEqual(response.status, 201)
                connection.request("GET", "/v1/intakes/{}/forecast-inputs".format(created["id"]))
                response = connection.getresponse()
                handoff = json.loads(response.read())
                self.assertEqual(response.status, 200)
                self.assertTrue(handoff["requires_human_review"])
                risk_body = json.dumps({
                    "risks": [{
                        "id": "R-01", "category": "market",
                        "description": "Demand may be slower than planned.",
                        "likelihood": "medium", "impact": "high",
                    }]
                })
                connection.request(
                    "PUT", "/v1/intakes/{}/sections/risks_and_mitigations".format(created["id"]),
                    body=risk_body, headers={"Content-Type": "application/json"},
                )
                response = connection.getresponse()
                updated = json.loads(response.read())
                self.assertEqual(response.status, 200)
                self.assertEqual(updated["intake"]["sections"]["risks_and_mitigations"]["risks"][0]["id"], "R-01")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


class WorkbookIngestionTests(unittest.TestCase):
    WORKBOOK = Path(__file__).resolve().parents[2] / "model" / "outputs" / "forecast_1C_2013_2014_2015.xlsx"

    @unittest.skipUnless(WORKBOOK.is_file(), "Forecast workbook fixture is not present")
    def test_every_populated_workbook_cell_is_retained_and_reported(self):
        intake, report = ingest_workbook(self.WORKBOOK, entity_id="1C_2013_2014_2015", legal_name="1C")
        archive = intake["model_output_import"]
        self.assertEqual(archive["coverage"]["source_parameter_count"], archive["coverage"]["sent_parameter_count"])
        self.assertEqual(archive["coverage"]["not_sent_parameter_count"], 0)
        self.assertEqual(len(report["sent"]), archive["coverage"]["source_parameter_count"])
        self.assertEqual(report["not_sent"], [])
        self.assertEqual([sheet["name"] for sheet in archive["sheets"]], ["Summary", "Growth Design", "Forecast", "Scenarios", "Diagnostics", "Intervals", "Assumptions", "Checks"])

    @unittest.skipUnless(WORKBOOK.is_file(), "Forecast workbook fixture is not present")
    def test_ingestion_creates_readable_forecast_insights_and_preserves_company_details(self):
        intake, report = ingest_workbook(
            self.WORKBOOK, entity_id="1C_2013_2014_2015", legal_name="1C",
            company_details={"company": {"industry": "Retail"}, "sections": {"executive_summary": {"mission": "Serve customers better."}}},
        )
        insights = intake["forecast_insights"]
        self.assertEqual(intake["company"]["industry"], "Retail")
        self.assertEqual(intake["sections"]["executive_summary"]["mission"], "Serve customers better.")
        self.assertEqual(insights["next_12_month_scenarios"][1]["scenario"], "Base")
        self.assertEqual(insights["next_12_month_scenarios"][1]["gross_margin_percent"], 30.7471)
        self.assertEqual(len(insights["base_case_line_items"]), 38)
        self.assertGreater(len(insights["methodology_diagnostics"]), 0)
        self.assertGreater(len(insights["confidence_intervals"]), 0)
        self.assertGreater(sum(item["status"] == "sent_and_semantically_mapped" for item in report["sent"]), 0)


class PipelineTests(unittest.TestCase):
    WORKBOOK = WorkbookIngestionTests.WORKBOOK

    @unittest.skipUnless(WORKBOOK.is_file(), "Forecast workbook fixture is not present")
    def test_pipeline_runs_model_contract_then_ingests_returned_workbook(self):
        def fake_model(command, **_kwargs):
            destination = Path(command[command.index("--output-dir") + 1])
            shutil.copy2(self.WORKBOOK, destination / "forecast_acme_retail.xlsx")
            (destination / "forecast.json").write_text("{}\n", encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="Created forecast", stderr="")

        with tempfile.TemporaryDirectory() as directory, patch("business_plan_api.pipeline.subprocess.run", side_effect=fake_model) as runner:
            result = run_pipeline(
                [self.WORKBOOK], company_name="Acme Retail", entity_id="acme_retail", horizon=24,
                company_details={"company": {"industry": "Retail"}}, output_dir=Path(directory),
            )
            command = runner.call_args.args[0]
            self.assertIn("--horizon", command)
            self.assertEqual(command[command.index("--horizon") + 1], "24")
            self.assertEqual(result["record"]["intake"]["company"]["legal_name"], "Acme Retail")
            self.assertEqual(result["record"]["intake"]["company"]["industry"], "Retail")
            self.assertTrue(result["forecast_workbook"].is_file())
            self.assertTrue(result["coverage_path"].is_file())
            self.assertTrue(result["manifest_path"].is_file())


if __name__ == "__main__":
    unittest.main()
