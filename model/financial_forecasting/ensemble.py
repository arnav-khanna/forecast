"""Horizon-specific performance-weighted ensembles with a baseline floor."""

from typing import Dict, List, Mapping, Sequence

from .schemas import EnsembleComponent, ModelEvaluation


BASELINES = {"last_value", "historical_mean", "moving_average"}


class AdaptiveEnsemble:
    def __init__(self, baseline_floor: float = 0.10) -> None:
        if not 0 <= baseline_floor < 1: raise ValueError("baseline_floor must be in [0, 1)")
        self.baseline_floor = baseline_floor

    def components(self, evaluations: Sequence[ModelEvaluation]) -> List[EnsembleComponent]:
        if not evaluations: raise ValueError("At least one evaluation is required")
        bands = {}
        for band in ("1-3", "4-12", "13-24"):
            raw = {}
            for evaluation in evaluations:
                metric = evaluation.horizon_metrics.get(band, evaluation.metrics); score = 1.0 / max(metric.wape, 1e-4)
                score *= self._modifier(evaluation.model_name, band); raw[evaluation.model_name] = score
            bands[band] = self._normalize_with_floor(raw)
        return [EnsembleComponent(evaluation.model_name, bands["1-3"][evaluation.model_name], bands["4-12"][evaluation.model_name], bands["13-24"][evaluation.model_name]) for evaluation in evaluations]

    def combine(self, forecasts: Mapping[str, Sequence[float]], components: Sequence[EnsembleComponent], horizon: int) -> List[float]:
        if not components: raise ValueError("No ensemble components")
        output = []
        for index in range(horizon):
            value = 0.0
            for component in components:
                weight = component.weight_1_to_3 if index < 3 else (component.weight_4_to_12 if index < 12 else component.weight_13_to_24)
                value += weight * float(forecasts[component.model_name][index])
            output.append(value)
        return output

    def _modifier(self, model: str, band: str) -> float:
        if band == "1-3" and model in {"last_value", "moving_average", "linear_trend"}: return 1.2
        if band == "13-24" and model in {"damped_holt", "ets_additive", "ratio_to_sales", "sales_regression"}: return 1.25
        return 1.0

    def _normalize_with_floor(self, raw: Dict[str, float]) -> Dict[str, float]:
        total = sum(raw.values()); normalized = {name: score / total for name, score in raw.items()}
        baseline_names = [name for name in raw if name in BASELINES]
        baseline_weight = sum(normalized[name] for name in baseline_names)
        if baseline_names and baseline_weight < self.baseline_floor:
            remaining = 1.0 - self.baseline_floor; nonbaseline_total = 1.0 - baseline_weight
            for name in normalized:
                if name in baseline_names: normalized[name] = self.baseline_floor / len(baseline_names)
                else: normalized[name] = normalized[name] / nonbaseline_total * remaining if nonbaseline_total else 0.0
        correction = sum(normalized.values()); return {name: value / correction for name, value in normalized.items()}
