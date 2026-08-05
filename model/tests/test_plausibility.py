import unittest

from financial_forecasting.engine import ForecastEngine
from financial_forecasting.plausibility import ForecastPolicy, ScenarioPlanner
from tests.common import PARSER_JSON


class PlausibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = ForecastEngine().run([PARSER_JSON], 24, ["company_001"])
        cls.entity = cls.payload["entities"]["company_001"]

    def test_raw_projection_is_aggressive_and_base_is_guardrailed(self):
        annual = self.entity["annualSummaries"]
        conservative = annual["conservative"]["FY27"]["sales_gross_amount"]
        base = annual["base"]["FY27"]["sales_gross_amount"]
        aggressive = annual["aggressive"]["FY27"]["sales_gross_amount"]
        evidence = self.entity["scenarioMethodology"]["salesCalibration"]["evidence"]
        self.assertLessEqual(conservative, base)
        self.assertEqual(evidence["anchorStrategy"], "trailing_twelve_month_total_for_short_history")
        self.assertEqual(evidence["completeAnnualCycles"], 1)
        self.assertEqual(evidence["annualCycleEvidenceWeight"], 0.0)
        self.assertTrue(evidence["trendGrowthEvidence"]["qualified"])
        self.assertGreater(evidence["trendGrowthModelWeight"], 0.0)
        self.assertGreater(base, evidence["operationalRunRateAnchor"])
        self.assertLessEqual(base, evidence["baseFirstYearCeiling"])
        self.assertAlmostEqual(base, evidence["baseFirstYearTarget"], places=2)
        self.assertAlmostEqual(aggressive, evidence["rawStatisticalFirstYear"], places=2)
        self.assertEqual(self.entity["scenarioMethodology"]["rawProjectionScenario"], "aggressive")

    def test_base_monthly_sales_preserves_latest_annual_profile(self):
        historical = [
            float(item["value"])
            for item in sorted(self.payload["sourceLineage"], key=lambda item: item["period"])
            if item["entity_id"] == "company_001" and item["line_item_id"] == "sales_gross_amount" and item["value"] is not None
        ]
        latest_year = historical[-12:]
        values = [point["value"] for point in self.entity["forecast"]["base"]["sales_gross_amount"][:12]]
        self.assertEqual(self.entity["scenarioMethodology"]["salesCalibration"]["base"]["blocks"][0]["monthlyPathMethod"], "seasonal_profile_annual_target")
        for actual, forecast in zip(latest_year, values):
            self.assertAlmostEqual(actual / sum(latest_year), forecast / sum(values), places=5)

    def test_base_margin_expansion_is_guardrailed(self):
        check = next(item for item in self.entity["plausibility"]["checks"] if item["name"] == "gross_margin_expansion_plausibility" and item["scenario"] == "base")
        self.assertEqual(check["status"], "OK")
        self.assertLessEqual(check["actual"], check["threshold"] + 1e-6)
        aggressive = next(item for item in self.entity["plausibility"]["checks"] if item["name"] == "gross_margin_expansion_plausibility" and item["scenario"] == "aggressive")
        self.assertEqual(aggressive["status"], "REVIEW")

    def test_blank_rows_are_explicit_low_confidence_assumptions(self):
        for line in ("miscellaneous_expenses_amount", "interest_finance_cost_amount", "certification_charges_amount"):
            self.assertEqual(self.entity["forecastStatusByLineItem"][line], "assumed_zero_due_to_no_history")
            point = self.entity["forecast"]["base"][line][0]
            self.assertEqual(point["value"], 0.0)
            self.assertEqual(point["forecastStatus"], "assumed_zero_due_to_no_history")
            self.assertEqual(point["confidence"], "low")

    def test_unlabelled_row_is_preserved_but_excluded(self):
        points = self.entity["forecast"]["base"]["unlabelled_row_36"]
        self.assertTrue(all(point["value"] == 2.0 for point in points))
        self.assertEqual(self.entity["annualSummaries"]["base"]["FY27"]["unlabelled_row_36"], 24.0)
        diagnostic = self.entity["lineItemModels"]["unlabelled_row_36"]
        self.assertEqual(diagnostic["selectedMethod"], "last_value_preservation")
        self.assertIn("excluded", diagnostic["forecastStatus"])

    def test_predictive_and_accounting_statuses_are_separate(self):
        self.assertTrue(self.entity["validation"]["passed"])
        self.assertEqual(self.entity["validation"]["scope"], "accounting_spreadsheet_and_source_semantics")
        self.assertEqual(self.entity["predictiveValidation"]["status"], "not_established")
        self.assertFalse(self.entity["predictiveValidation"]["futureAccuracyGuaranteed"])

    def test_model_diagnostics_expose_backtest_and_naive_comparison(self):
        diagnostic = self.entity["lineItemModels"]["sales_gross_amount"]
        self.assertEqual(diagnostic["trainingHistoryMonths"], 12)
        self.assertIsNotNone(diagnostic["backtestPeriods"])
        self.assertEqual(diagnostic["backtestPeriods"]["minimumTrainingSize"], 8)
        self.assertLess(diagnostic["backtestPeriods"]["folds"], 11)
        self.assertGreater(diagnostic["backtestPeriods"]["testObservationsCovered"], 0)
        self.assertIn("wape", diagnostic["selectedBacktestMetrics"])
        self.assertEqual(diagnostic["naiveBaselineComparison"]["baselineModel"], "last_value")

    def test_trend_and_structural_break_are_separated(self):
        profile = self.entity["historyProfile"]["series"]["sales_gross_amount"]
        self.assertTrue(profile["strong_trend"])
        self.assertTrue(profile["growth_acceleration"])
        self.assertFalse(profile["confirmed_structural_break"])

    def test_pre_and_post_guardrail_totals_are_visible(self):
        diagnostic = self.entity["lineItemModels"]["sales_gross_amount"]
        self.assertGreater(diagnostic["preGuardrailForecastTotal"], diagnostic["postGuardrailForecastTotal"])
        self.assertAlmostEqual(
            diagnostic["postGuardrailForecastTotal"] - diagnostic["preGuardrailForecastTotal"],
            diagnostic["guardrailAdjustmentAmount"], places=5,
        )

    def test_manual_blank_cost_assumption_flows_to_pbt(self):
        entity = ForecastEngine().run(
            [PARSER_JSON], 12, ["company_001"],
            annual_assumptions={"interest_finance_cost_amount": 24.0},
        )["entities"]["company_001"]
        annual = entity["annualSummaries"]["base"]["FY27"]
        self.assertAlmostEqual(annual["interest_finance_cost_amount"], 24.0, places=4)
        self.assertLess(annual["profit_before_tax_pbt_amount"], annual["ebitda_amount"])
        self.assertEqual(entity["forecastStatusByLineItem"]["interest_finance_cost_amount"], "manual_annual_assumption")

    def test_user_sales_growth_controls_base_and_scenarios_remain_ordered(self):
        entity = ForecastEngine().run([PARSER_JSON], 12, ["company_001"], sales_growth=0.20)["entities"]["company_001"]
        annual = entity["annualSummaries"]
        conservative = annual["conservative"]["FY27"]["sales_gross_amount"]
        base = annual["base"]["FY27"]["sales_gross_amount"]
        aggressive = annual["aggressive"]["FY27"]["sales_gross_amount"]
        self.assertLess(conservative, base)
        self.assertLess(base, aggressive)
        self.assertEqual(entity["scenarioMethodology"]["salesCalibration"]["base"]["method"], "user_growth_assumption")

    def test_growth_led_weight_increases_with_history_when_trend_skill_holds(self):
        evidence = {
            "strongTrend": True,
            "backtest": {
                "last_value": {"horizon_metrics": {"4-12": {"wape": 0.25, "observations": 12}}},
                "historical_mean": {"horizon_metrics": {"4-12": {"wape": 0.30, "observations": 12}}},
                "moving_average": {"horizon_metrics": {"4-12": {"wape": 0.28, "observations": 12}}},
                "linear_trend": {"horizon_metrics": {"4-12": {"wape": 0.10, "observations": 12}}},
                "holt_linear": {"horizon_metrics": {"4-12": {"wape": 0.12, "observations": 12}}},
                "damped_holt": {"horizon_metrics": {"4-12": {"wape": 0.11, "observations": 12}}},
            },
        }
        planner = ScenarioPlanner()
        one_year = planner._trend_growth_evidence(evidence, 12)
        two_year = planner._trend_growth_evidence(evidence, 24)
        self.assertTrue(one_year["qualified"])
        self.assertGreater(two_year["weight"], one_year["weight"])
        self.assertLessEqual(two_year["weight"], 0.50)

    def test_policy_rejects_invalid_efficiency_cap(self):
        with self.assertRaises(ValueError):
            ForecastPolicy(base_cost_ratio_efficiency_cap=1.0)

    def test_negative_manual_assumption_is_rejected(self):
        with self.assertRaises(ValueError):
            ForecastEngine().run([PARSER_JSON], 12, ["company_001"], annual_assumptions={"interest_finance_cost_amount": -1.0})

    def test_manual_growth_overrides_default_growth_led_mode(self):
        entity = ForecastEngine().run([PARSER_JSON], 12, ["company_001"], sales_growth=0.05)["entities"]["company_001"]
        self.assertEqual(entity["scenarioMethodology"]["salesCalibration"]["base"]["method"], "user_growth_assumption")


if __name__ == "__main__": unittest.main()
