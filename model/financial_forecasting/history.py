"""Entity-safe history merging, unit normalization, and validation."""

from collections import defaultdict
from dataclasses import replace
from typing import Dict, List, Sequence, Tuple

from .schemas import CanonicalDataset, MergeConflict, MergedHistory, Observation, ReportingBasis
from .utils import month_range


BASIS_PRIORITY = {
    ReportingBasis.ACTUAL: 3,
    ReportingBasis.BUDGET: 2,
    ReportingBasis.FORECAST: 1,
    ReportingBasis.UNKNOWN: 0,
}
TO_LAKHS = {"INR_lakhs": 1.0, "INR_crore": 100.0, "INR_units": 0.00001}


class HistoryMerger:
    def __init__(self, tolerance: float = 1e-9) -> None:
        self.tolerance = tolerance

    def merge(self, datasets: Sequence[CanonicalDataset]) -> MergedHistory:
        line_items: Dict[str, Dict[str, object]] = {}
        warnings: List[str] = []
        candidates: List[Observation] = []
        target_units: Dict[str, str] = {}
        for dataset in datasets:
            warnings.extend(dataset.warnings)
            for line_item_id, metadata in dataset.line_items.items():
                if line_item_id in line_items and line_items[line_item_id].get("sourceRow") != metadata.get("sourceRow"):
                    warnings.append("Line-item '{}' moved between source rows".format(line_item_id))
                line_items.setdefault(line_item_id, dict(metadata))
                target_units.setdefault(line_item_id, str(metadata.get("unit", "INR_lakhs")))
            candidates.extend(dataset.observations)

        selected: Dict[Tuple[str, str, str], Observation] = {}
        conflicts: List[MergeConflict] = []
        for candidate in sorted(candidates, key=lambda item: (item.key, -BASIS_PRIORITY[item.reporting_basis], item.source_file)):
            candidate = self._normalize(candidate, target_units.get(candidate.line_item_id, candidate.unit))
            existing = selected.get(candidate.key)
            if existing is None:
                selected[candidate.key] = candidate
                continue
            if self._same(existing.value, candidate.value):
                if BASIS_PRIORITY[candidate.reporting_basis] > BASIS_PRIORITY[existing.reporting_basis]:
                    selected[candidate.key] = candidate
                continue
            candidate_priority = BASIS_PRIORITY[candidate.reporting_basis]
            existing_priority = BASIS_PRIORITY[existing.reporting_basis]
            keep, reject = (candidate, existing) if candidate_priority > existing_priority else (existing, candidate)
            if candidate_priority > existing_priority:
                selected[candidate.key] = candidate
            reason = "higher reporting-basis priority"
            if candidate.reporting_basis == existing.reporting_basis == ReportingBasis.ACTUAL:
                reason = "conflicting actual values"
                warnings.append("Conflicting actual values for {}".format(candidate.key))
            conflicts.append(MergeConflict(candidate.key, keep.source_file, reject.source_file, keep.value, reject.value, reason))

        observations = sorted(selected.values(), key=lambda item: (item.entity_id, item.period, item.line_item_id))
        missing_periods = self._missing_periods(observations)
        for entity_id, missing in missing_periods.items():
            if missing:
                warnings.append("Entity '{}' is missing months: {}".format(entity_id, ", ".join(missing)))
        self._validate(observations)
        return MergedHistory(observations, line_items, conflicts, missing_periods, sorted(set(warnings)))

    def _normalize(self, observation: Observation, target_unit: str) -> Observation:
        if observation.value is None or observation.unit == target_unit or observation.unit == "ratio":
            return observation
        if observation.unit not in TO_LAKHS or target_unit not in TO_LAKHS:
            raise ValueError("Cannot normalize {} to {}".format(observation.unit, target_unit))
        value = observation.value * TO_LAKHS[observation.unit] / TO_LAKHS[target_unit]
        return replace(observation, value=value, unit=target_unit)

    def _same(self, left: object, right: object) -> bool:
        if left is None or right is None:
            return left is right
        return abs(float(left) - float(right)) <= self.tolerance

    def _missing_periods(self, observations: Sequence[Observation]) -> Dict[str, List[str]]:
        entities: Dict[str, set] = defaultdict(set)
        for observation in observations:
            entities[observation.entity_id].add(observation.period)
        output = {}
        for entity_id, periods in entities.items():
            ordered = sorted(periods)
            output[entity_id] = sorted(set(month_range(ordered[0], ordered[-1])) - periods) if ordered else []
        return output

    def _validate(self, observations: Sequence[Observation]) -> None:
        seen = set()
        for observation in observations:
            if observation.key in seen:
                raise ValueError("Duplicate merged observation key: {}".format(observation.key))
            seen.add(observation.key)
            if len(observation.period) != 7 or observation.period[4] != "-":
                raise ValueError("Invalid canonical period: {}".format(observation.period))


def build_series(history: MergedHistory, classifications: Dict[str, object] = None) -> Dict[Tuple[str, str], object]:
    from .schemas import SeriesClass, SeriesData

    classifications = classifications or {}
    grouped: Dict[Tuple[str, str], List[Observation]] = defaultdict(list)
    for observation in history.observations:
        grouped[(observation.entity_id, observation.line_item_id)].append(observation)
    output = {}
    for key, items in grouped.items():
        items.sort(key=lambda item: item.period)
        output[key] = SeriesData(
            entity_id=key[0], line_item_id=key[1],
            periods=tuple(item.period for item in items),
            values=tuple(item.value for item in items),
            unit=items[0].unit,
            series_class=classifications.get(key[1], SeriesClass.UNKNOWN),
        )
    return output
