import unittest

from financial_forecasting.classification import RowClassifier
from financial_forecasting.constraints import ConstraintEngine, Reconciler
from financial_forecasting.graph import DependencyGraph
from financial_forecasting.history import HistoryMerger
from financial_forecasting.reconstruction import FinancialReconstructor
from financial_forecasting.schemas import SeriesClass
from tests.common import populated


class ReconstructionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = HistoryMerger().merge([populated()]); cls.graph = DependencyGraph().build(cls.history); cls.reconstructor = FinancialReconstructor(cls.graph)

    def direct_fixture(self):
        direct = {}
        for line, node in self.graph.nodes.items():
            if node.role.value == "reported_input": direct[line] = [10.0]
        direct["sales_gross_amount"] = [100.0]
        return direct

    def test_exact_ebitda_and_pbt_reconstruction(self):
        output, warnings = self.reconstructor.reconstruct(self.direct_fixture(), 1)
        self.assertEqual(warnings, [])
        expected_ebitda = output["contribution_margin_3_cm3_amount"][0] - sum(output[line][0] for line in ["salary_of_office_staff_incl_founders_amount", "software_it_setup_amount", "travel_expenses_amount", "miscellaneous_expenses_amount"])
        self.assertAlmostEqual(output["ebitda_amount"][0], expected_ebitda)
        self.assertAlmostEqual(output["profit_before_tax_pbt_amount"][0], output["ebitda_amount"][0] - output["interest_finance_cost_amount"][0] - output["certification_charges_amount"][0])

    def test_percentage_and_crore_reconciliation(self):
        output, _ = self.reconstructor.reconstruct(self.direct_fixture(), 1)
        self.assertAlmostEqual(output["gross_margin_percent"][0], output["gross_margin_amount"][0] / output["sales_gross_amount"][0])
        self.assertAlmostEqual(output["memo_ebitda_amount"][0], output["ebitda_amount"][0] / 100)

    def test_negative_input_is_clipped_and_logged(self):
        adjusted, changes = ConstraintEngine().apply("e", {"sales_gross_amount": [-1.0]}, ["2026-04"], {"sales_gross_amount": SeriesClass.REVENUE})
        self.assertEqual(adjusted["sales_gross_amount"], [0.0]); self.assertEqual(changes[0].rule, "non_negative")

    def test_reconciler_detects_tampering(self):
        output, _ = self.reconstructor.reconstruct(self.direct_fixture(), 1); output["ebitda_amount"][0] += 1
        checks = Reconciler(self.graph).check(output, ["2026-04"])
        self.assertTrue(any(not check.passed and check.location.startswith("2026-04:ebitda_amount") for check in checks))

    def test_annual_direct_totals_equal_monthly_sum(self):
        direct = {line: values * 12 for line, values in self.direct_fixture().items()}; output, _ = self.reconstructor.reconstruct(direct, 12)
        annual = self.reconstructor.annual_summaries(output, ["2026-{:02d}".format(month) for month in range(4, 13)] + ["2027-{:02d}".format(month) for month in range(1, 4)])
        self.assertEqual(annual["FY27"]["sales_gross_amount"], 1200.0)

    def test_horizon_total_does_not_depend_on_fiscal_year_boundaries(self):
        direct = {line: values * 12 for line, values in self.direct_fixture().items()}; output, _ = self.reconstructor.reconstruct(direct, 12)
        periods = ["2025-02", "2025-03"] + ["2025-{:02d}".format(month) for month in range(4, 13)] + ["2026-01"]
        annual = self.reconstructor.annual_summaries(output, periods)
        horizon = self.reconstructor.horizon_summary(output)
        self.assertEqual(annual["FY25"]["sales_gross_amount"], 200.0)
        self.assertEqual(annual["FY26"]["sales_gross_amount"], 1000.0)
        self.assertEqual(horizon["sales_gross_amount"], 1200.0)

    def test_calendar_year_fiscal_labels_use_source_start_month(self):
        direct = {line: values * 18 for line, values in self.direct_fixture().items()}; output, _ = self.reconstructor.reconstruct(direct, 18)
        periods = ["2014-{:02d}".format(month) for month in range(1, 13)] + ["2015-{:02d}".format(month) for month in range(1, 7)]
        annual = self.reconstructor.annual_summaries(output, periods, fiscal_year_start_month=1)
        self.assertEqual(list(annual), ["FY14", "FY15"])
        self.assertEqual(annual["FY14"]["sales_gross_amount"], 1200.0)
        self.assertEqual(annual["FY15"]["sales_gross_amount"], 600.0)


if __name__ == "__main__": unittest.main()
