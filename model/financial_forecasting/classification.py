"""Business-behavior classification for forecastable inputs."""

import re
from typing import Dict, Mapping, Optional, Sequence, Tuple

from .schemas import FormulaNode, GraphData, RowRole, SeriesClass, SeriesProfile


DEFAULT_RULES = (
    (SeriesClass.REVENUE, r"sales|revenue|other income|discount|rate difference"),
    (SeriesClass.VARIABLE_COST, r"cogs|commission|shipping|packaging|freight|performance|marketing"),
    (SeriesClass.SEMI_VARIABLE_COST, r"labour|travel"),
    (SeriesClass.FIXED_COST, r"salary|software|interest|finance cost|miscellaneous"),
    (SeriesClass.EVENT_DRIVEN_COST, r"certification|event|one[- ]?off"),
)


class RowClassifier:
    def __init__(self, rules: Sequence[Tuple[SeriesClass, str]] = DEFAULT_RULES) -> None:
        self.rules = [(category, re.compile(pattern, re.I)) for category, pattern in rules]

    def classify(self, node: FormulaNode, profile: Optional[SeriesProfile] = None) -> SeriesClass:
        if node.role == RowRole.CALCULATED_PERCENTAGE: return SeriesClass.RATIO_DRIVER
        if node.role != RowRole.REPORTED_INPUT: return SeriesClass.UNKNOWN
        matched = next((category for category, pattern in self.rules if pattern.search(node.label or "")), None)
        if matched == SeriesClass.REVENUE:
            return matched
        if profile and profile.zero_frequency >= 0.6:
            return SeriesClass.INTERMITTENT_COST
        if matched:
            return matched
        return SeriesClass.UNKNOWN

    def classify_all(self, graph: GraphData, profiles: Mapping[str, SeriesProfile] = None) -> Dict[str, SeriesClass]:
        profiles = profiles or {}
        return {line_item_id: self.classify(node, profiles.get(line_item_id)) for line_item_id, node in graph.nodes.items()}
