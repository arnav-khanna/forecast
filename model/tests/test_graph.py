import unittest

from financial_forecasting.graph import DependencyGraph, FormulaEvaluator
from financial_forecasting.history import HistoryMerger
from financial_forecasting.schemas import FormulaNode, GraphData, RowRole
from tests.common import populated


class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = HistoryMerger().merge([populated()]); cls.graph = DependencyGraph().build(cls.history)

    def test_total_sales_dependencies(self):
        dependencies = set(self.graph.nodes["total_sales_amount"].dependencies)
        self.assertEqual(dependencies, {"sales_gross_amount", "add_other_income_amount", "add_discount_amount", "add_rate_difference_amount"})

    def test_dependencies_precede_derived_node(self):
        order = self.graph.topological_order; total_index = order.index("total_sales_amount")
        self.assertTrue(all(order.index(item) < total_index for item in self.graph.nodes["total_sales_amount"].dependencies))

    def test_formula_evaluator(self):
        result = FormulaEvaluator(self.graph).evaluate("=C7+C8+C9+C10", {"sales_gross_amount": 10, "add_other_income_amount": 1, "add_discount_amount": 2, "add_rate_difference_amount": 3})
        self.assertEqual(result, 16)

    def test_percentage_formula(self):
        result = FormulaEvaluator(self.graph).evaluate("=IFERROR(C20/C7,\"\")", {"gross_margin_amount": 5, "sales_gross_amount": 10})
        self.assertEqual(result, 0.5)

    def test_cycle_is_rejected(self):
        nodes = {"a": FormulaNode("a", "A", RowRole.CALCULATED_AMOUNT, "=C2", ("b",), 1), "b": FormulaNode("b", "B", RowRole.CALCULATED_AMOUNT, "=C1", ("a",), 2)}
        with self.assertRaises(ValueError): DependencyGraph()._topological_order(nodes)

    def test_memorandum_is_derived(self):
        self.assertEqual(self.graph.nodes["memo_ebitda_amount"].role, RowRole.CALCULATED_AMOUNT)
        self.assertIn("ebitda_amount", self.graph.nodes["memo_ebitda_amount"].dependencies)


if __name__ == "__main__": unittest.main()
