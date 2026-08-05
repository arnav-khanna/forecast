"""Reconstruct derived financial rows in dependency order."""

from collections import defaultdict
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .graph import FormulaEvaluator
from .schemas import GraphData, RowRole
from .utils import fiscal_year_label, rounded


class FinancialReconstructor:
    def __init__(self, graph: GraphData) -> None:
        self.graph = graph; self.evaluator = FormulaEvaluator(graph)

    def reconstruct(self, direct: Mapping[str, Sequence[float]], horizon: int) -> Tuple[Dict[str, List[Optional[float]]], List[str]]:
        output: Dict[str, List[Optional[float]]] = {line: [rounded(value) for value in values[:horizon]] for line, values in direct.items()}
        warnings: List[str] = []
        for line_item_id in self.graph.topological_order:
            node = self.graph.nodes[line_item_id]
            if node.role in {RowRole.REPORTED_INPUT, RowRole.UNRESOLVED, RowRole.METADATA}: continue
            if not node.formula:
                output[line_item_id] = [None] * horizon; warnings.append("No reconstructable formula for '{}'".format(line_item_id)); continue
            values = []
            for index in range(horizon):
                period_values = {line: float(series[index]) for line, series in output.items() if index < len(series) and series[index] is not None}
                try:
                    result = self.evaluator.evaluate(node.formula, period_values)
                except (ArithmeticError, ValueError, ZeroDivisionError) as error:
                    result = None; warnings.append("{} at {}: {}".format(line_item_id, index + 1, error))
                values.append(rounded(result) if result is not None else None)
            output[line_item_id] = values
        return output, sorted(set(warnings))

    def annual_summaries(self, forecast: Mapping[str, Sequence[Optional[float]]], periods: Sequence[str], fiscal_year_start_month: int = 4) -> Dict[str, Dict[str, Optional[float]]]:
        groups: Dict[str, List[int]] = defaultdict(list)
        for index, period in enumerate(periods):
            groups[fiscal_year_label(period, fiscal_year_start_month)].append(index)
        summaries: Dict[str, Dict[str, Optional[float]]] = {}
        for fiscal_year, indexes in groups.items():
            summaries[fiscal_year] = self.period_summary(forecast, indexes)
        return summaries

    def horizon_summary(self, forecast: Mapping[str, Sequence[Optional[float]]], months: Optional[int] = None) -> Dict[str, Optional[float]]:
        available = max((len(values) for values in forecast.values()), default=0)
        count = available if months is None else min(max(months, 0), available)
        return self.period_summary(forecast, list(range(count)))

    def period_summary(self, forecast: Mapping[str, Sequence[Optional[float]]], indexes: Sequence[int]) -> Dict[str, Optional[float]]:
        direct_totals = {}
        for line_item_id, node in self.graph.nodes.items():
            if node.role in {RowRole.REPORTED_INPUT, RowRole.UNRESOLVED}:
                values = [forecast.get(line_item_id, [])[index] for index in indexes if index < len(forecast.get(line_item_id, []))]
                direct_totals[line_item_id] = rounded(sum(float(value) for value in values if value is not None))
        reconstructed, _ = self.reconstruct({line: [value] for line, value in direct_totals.items()}, 1)
        return {line: values[0] for line, values in reconstructed.items()}
