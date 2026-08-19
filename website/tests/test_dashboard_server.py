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


class GeminiPlanTests(unittest.TestCase):
    def test_gemini_request_uses_structured_json_and_returns_valid_plan(self):
        plan = {
            "executive_assessment": "A cautious assessment.", "forecast_explanation": "Based on supplied values.", "current_trajectory": "Improving.",
            "three_year_outlook": [], "strengths": [], "red_flags": [], "action_plan": [], "risk_register": [], "targets_to_achieve": [], "limitations": ["Short history."],
        }

        class Response:
            def read(self, maximum):
                self.maximum = maximum
                return json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(plan)}]}}]}).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(request, timeout):
            self.assertEqual(timeout, 60)
            self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
            body = json.loads(request.data.decode("utf-8"))
            self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
            self.assertEqual(body["generationConfig"]["responseJsonSchema"]["type"], "object")
            self.assertIn("Local forecast review", body["contents"][0]["parts"][0]["text"])
            return Response()

        with patch.object(server, "urlopen", fake_urlopen):
            result = server.generate_gemini_business_plan(
                api_key="test-key", company_name="Example Co", company_details={"company": {"industry": "Retail"}},
                forecast_review={"methodology": "Local forecast review"}, horizon=24,
            )
        self.assertEqual(result, plan)


if __name__ == "__main__":
    unittest.main()
