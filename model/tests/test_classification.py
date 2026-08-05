import unittest

from financial_forecasting.classification import RowClassifier
from financial_forecasting.schemas import FormulaNode, RowRole, SeriesClass, SeriesProfile


class ClassificationTests(unittest.TestCase):
    def test_zero_revenue_row_remains_revenue(self):
        node = FormulaNode("add_rate_difference_amount", "Add: Rate Difference", RowRole.REPORTED_INPUT, None, (), 10)
        profile = SeriesProfile(12, 12, 0.0, 1.0, 0.0, False, 1, 0.0, 0.0)
        self.assertEqual(RowClassifier().classify(node, profile), SeriesClass.REVENUE)

    def test_sparse_cost_row_is_intermittent(self):
        node = FormulaNode("certification_charges_amount", "Certification Charges", RowRole.REPORTED_INPUT, None, (), 45)
        profile = SeriesProfile(12, 12, 0.0, 0.75, 0.0, False, 1, 0.0, 0.0)
        self.assertEqual(RowClassifier().classify(node, profile), SeriesClass.INTERMITTENT_COST)


if __name__ == "__main__": unittest.main()
