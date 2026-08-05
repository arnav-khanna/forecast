"""Business constraints, adjustment logging, and reconciliation checks."""

from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .graph import FormulaEvaluator
from .schemas import Adjustment, CheckResult, GraphData, SeriesClass
from .utils import fiscal_year_label, month_add, rounded


NONNEGATIVE_CLASSES = {SeriesClass.REVENUE, SeriesClass.VARIABLE_COST, SeriesClass.SEMI_VARIABLE_COST, SeriesClass.FIXED_COST, SeriesClass.INTERMITTENT_COST, SeriesClass.EVENT_DRIVEN_COST}


class ConstraintEngine:
    def apply(self, entity_id: str, forecast: Mapping[str, Sequence[float]], periods: Sequence[str], classifications: Mapping[str, SeriesClass], ratio_bounds: Mapping[str, Tuple[float, float]] = None, sales_id: Optional[str] = None) -> Tuple[Dict[str, List[float]], List[Adjustment]]:
        ratio_bounds = ratio_bounds or {}; output = {line: [float(value) for value in values] for line, values in forecast.items()}; adjustments: List[Adjustment] = []
        for line_item_id, values in output.items():
            if classifications.get(line_item_id) in NONNEGATIVE_CLASSES:
                for index, value in enumerate(values):
                    if value < 0:
                        adjustments.append(Adjustment(entity_id, line_item_id, periods[index], value, 0.0, "non_negative", "Ordinary revenue/cost input cannot be negative")); values[index] = 0.0
            if line_item_id in ratio_bounds and sales_id and sales_id in output:
                lower, upper = ratio_bounds[line_item_id]
                for index, value in enumerate(values):
                    sales = output[sales_id][index]
                    if sales <= 0: continue
                    ratio = value / sales; bounded = min(max(ratio, lower), upper)
                    if abs(bounded - ratio) > 1e-12:
                        adjusted = sales * bounded; adjustments.append(Adjustment(entity_id, line_item_id, periods[index], value, adjusted, "ratio_bound", "Cost-to-Sales ratio clipped to configured bounds")); values[index] = adjusted
        return output, adjustments


class Reconciler:
    def __init__(self, graph: GraphData, tolerance: float = 1e-6) -> None:
        self.graph = graph; self.tolerance = tolerance; self.evaluator = FormulaEvaluator(graph)

    def check(self, forecast: Mapping[str, Sequence[Optional[float]]], periods: Sequence[str], annual: Mapping[str, Mapping[str, Optional[float]]] = None, fiscal_year_start_month: int = 4) -> List[CheckResult]:
        checks: List[CheckResult] = []
        contiguous = all(periods[index] == month_add(periods[index - 1], 1) for index in range(1, len(periods)))
        checks.append(CheckResult("forecast_periods_contiguous", contiguous, list(periods), "contiguous monthly periods", 0.0, "forecastConfiguration"))
        for line_item_id, node in self.graph.nodes.items():
            if not node.formula: continue
            for index, period in enumerate(periods):
                values = {line: float(series[index]) for line, series in forecast.items() if index < len(series) and series[index] is not None}
                try: expected = self.evaluator.evaluate(node.formula, values)
                except (ArithmeticError, ValueError, ZeroDivisionError): expected = None
                actual = forecast.get(line_item_id, [None] * len(periods))[index]
                passed = (actual is None and expected is None) or (actual is not None and expected is not None and abs(float(actual) - float(expected)) <= self.tolerance)
                checks.append(CheckResult("formula_reconciliation", passed, actual, expected, self.tolerance, "{}:{}.{}".format(period, line_item_id, node.source_row)))
        if annual:
            for fiscal_year, summary in annual.items():
                for line_item_id, node in self.graph.nodes.items():
                    if node.role.value != "reported_input": continue
                    month_indexes = [index for index, period in enumerate(periods) if fiscal_year_label(period, fiscal_year_start_month) == fiscal_year]
                    expected = rounded(sum(float(forecast[line_item_id][index]) for index in month_indexes if forecast.get(line_item_id, [])[index] is not None))
                    actual = summary.get(line_item_id); passed = actual is not None and abs(float(actual) - expected) <= self.tolerance
                    checks.append(CheckResult("annual_total", passed, actual, expected, self.tolerance, "{}.{}".format(fiscal_year, line_item_id)))
        return checks
