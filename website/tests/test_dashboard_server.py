"""Focused tests for the local data review and optional Gemini boundary."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


WEBSITE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBSITE_DIR))
import dashboard_server as server  # noqa: E402


def metric(period, value):
    return {"period": period, "value": value, "unit": "INR_lakhs"}


class DataReviewTests(unittest.TestCase):
    def test_margin_review_calculates_percent_and_percentage_point_changes(self):
        insights = {
            "base_case_line_items": [
                {"line_item_id": "sales_gross_amount", "unit": "INR_lakhs", "fiscal_year_totals": [metric("FY27", 100), metric("FY28", 120)], "monthly_values": []},
                {"line_item_id": "gross_margin_percent", "unit": "ratio", "fiscal_year_totals": [metric("FY27", 0.40), metric("FY28", 0.45)], "monthly_values": []},
                {"line_item_id": "cm1_percent", "unit": "ratio", "fiscal_year_totals": [metric("FY27", 0.30), metric("FY28", 0.33)], "monthly_values": []},
                {"line_item_id": "ebitda_margin_percent", "unit": "ratio", "fiscal_year_totals": [metric("FY27", 0.10), metric("FY28", 0.12)], "monthly_values": []},
            ]
        }
        review = server.build_data_review(insights)
        sales = next(item for item in review["metrics"] if item["id"] == "sales_gross_amount")
        gross_margin = next(item for item in review["metrics"] if item["id"] == "gross_margin_percent")
        self.assertEqual(sales["change"]["value"], 20.0)
        self.assertEqual(sales["change"]["type"], "percent_change")
        self.assertEqual(gross_margin["change"]["value"], 5.0)
        self.assertEqual(gross_margin["change"]["type"], "percentage_points")
        self.assertEqual(gross_margin["annual"][-1]["value"], 45.0)
        self.assertEqual(len(review["margin_trends"]), 3)

    def test_uploaded_actual_review_uses_parser_values_in_percentage_points(self):
        exports = [{
            "sourceFile": "FY25.xlsx",
            "financialStatements": {"profitAndLoss": {
                "metadata": {"fiscalPeriod": "FY25 (Actual)", "currency": "INR", "primaryUnit": "INR_lakhs"},
                "sections": [{"lineItems": [
                    {"id": "sales_gross_amount", "label": "Sales", "unit": "INR_lakhs", "monthlyValues": {"Jan-25": 100, "Feb-25": 120}, "annualValue": 220},
                    {"id": "gross_margin_percent", "label": "Gross margin %", "unit": "percent", "monthlyValues": {"Jan-25": 50, "Feb-25": 55}, "annualValue": 55},
                    {"id": "ebitda_margin_percent", "label": "EBITDA margin %", "unit": "percent", "monthlyValues": {"Jan-25": 10, "Feb-25": 12}, "annualValue": 12},
                ]}],
            }},
        }, {
            "sourceFile": "FY26.xlsx",
            "financialStatements": {"profitAndLoss": {
                "metadata": {"fiscalPeriod": "FY26 (Actual)", "currency": "INR", "primaryUnit": "INR_lakhs"},
                "sections": [{"lineItems": [
                    {"id": "sales_gross_amount", "label": "Sales", "unit": "INR_lakhs", "monthlyValues": {"Jan-26": 150, "Feb-26": 180}, "annualValue": 330},
                    {"id": "gross_margin_percent", "label": "Gross margin %", "unit": "percent", "monthlyValues": {"Jan-26": 58, "Feb-26": 60}, "annualValue": 60},
                    {"id": "ebitda_margin_percent", "label": "EBITDA margin %", "unit": "percent", "monthlyValues": {"Jan-26": 14, "Feb-26": 15}, "annualValue": 15},
                ]}],
            }},
        }]
        review = server.build_actual_review_from_exports(exports)
        sales = next(item for item in review["metrics"] if item["id"] == "sales_gross_amount")
        margin = next(item for item in review["metrics"] if item["id"] == "gross_margin_percent")
        self.assertEqual(review["source"], "uploaded_actuals")
        self.assertEqual(sales["change"]["value"], 50.0)
        self.assertEqual(margin["annual"][-1]["value"], 60.0)
        self.assertEqual(margin["change"]["value"], 5.0)
        self.assertEqual(margin["change"]["type"], "percentage_points")


class GeminiPlanTests(unittest.TestCase):
    def test_gemini_request_uses_structured_json_and_returns_valid_plan(self):
        plan = {
            "executive_assessment": "A cautious assessment.", "forecast_explanation": "Based on supplied values.", "current_trajectory": "Improving.",
            "ai_financial_forecast": {"basis": "Model-aligned where possible.", "unit": "INR_lakhs", "periods": [
                {"period": "FY27", "revenue_amount": 100, "revenue_growth_percent": 10, "gross_margin_percent": 50, "ebitda_margin_percent": 10, "scenario": "model-aligned scenario", "rationale": "Model output.", "confidence": "medium"},
                {"period": "FY28", "revenue_amount": 110, "revenue_growth_percent": 10, "gross_margin_percent": 51, "ebitda_margin_percent": 11, "scenario": "AI extension", "rationale": "Stated assumption.", "confidence": "low"},
                {"period": "FY29", "revenue_amount": 121, "revenue_growth_percent": 10, "gross_margin_percent": 51, "ebitda_margin_percent": 11, "scenario": "AI extension", "rationale": "Stated assumption.", "confidence": "low"},
            ], "limitations": ["Short history."]},
            "three_year_outlook": [], "strengths": [], "red_flags": [], "action_plan": [], "risk_register": [], "targets_to_achieve": [], "limitations": ["Short history."],
        }

        class Response:
            def __init__(self, payload):
                self.payload = payload

            def read(self, maximum):
                self.maximum = maximum
                return json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(self.payload)}]}}]}).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        calls = []

        def fake_urlopen(request, timeout):
            self.assertEqual(timeout, 60)
            self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
            body = json.loads(request.data.decode("utf-8"))
            self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
            self.assertEqual(body["generationConfig"]["responseJsonSchema"]["type"], "object")
            calls.append(body)
            is_source_request = "financial_facts" in body["generationConfig"]["responseJsonSchema"]["properties"]
            if is_source_request:
                evidence = {"source_files": ["actual.xlsx"], "financial_facts": [], "trends_and_changes": [], "data_quality_notes": []}
                return Response(evidence)
            self.assertIn("uploaded_actual_data_review", body["contents"][0]["parts"][0]["text"])
            self.assertIn("source_evidence_from_complete_parser_exports", body["contents"][0]["parts"][0]["text"])
            return Response(plan)

        with patch.object(server, "urlopen", fake_urlopen):
            result = server.generate_gemini_business_plan(
                api_key="test-key", company_name="Example Co", company_details={"company": {"industry": "Retail"}},
                actual_review={"methodology": "Actuals"}, source_exports=[{"sourceFile": "actual.xlsx", "workbookMap": {"Sheet1": {}}}],
                forecast_insights={"base_case_line_items": []}, horizon=24,
            )
        self.assertEqual(result["executive_assessment"], plan["executive_assessment"])
        self.assertEqual(result["data_transmission"]["mode"], "chunked_complete")
        self.assertEqual(len(calls), 2)

    def test_source_chunks_split_large_workbook_map_without_dropping_values(self):
        old_limit = server.MAX_GEMINI_SOURCE_CHUNK_BYTES
        try:
            server.MAX_GEMINI_SOURCE_CHUNK_BYTES = 150
            chunks = server._source_chunks([{"sourceFile": "actual.xlsx", "workbookMap": {"A": "x" * 100, "B": "y" * 100}}])
        finally:
            server.MAX_GEMINI_SOURCE_CHUNK_BYTES = old_limit
        reconstructed = {}
        for chunk in chunks:
            for segment in chunk["source_segments"]:
                reconstructed[segment["field"]] = reconstructed.get(segment["field"], "") + str(segment["value"])
        self.assertEqual(reconstructed["workbookMap.A"], "x" * 100)
        self.assertEqual(reconstructed["workbookMap.B"], "y" * 100)
        self.assertGreater(len(chunks), 1)


if __name__ == "__main__":
    unittest.main()
