"""Rolling-origin backtesting and robust financial metrics."""

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .eligibility import EligibilityPolicy
from .schemas import MetricSet, ModelEvaluation, SeriesData
from .utils import mean, rounded


def metrics(actual: Sequence[float], predicted: Sequence[float], insample: Sequence[float]) -> MetricSet:
    if len(actual) != len(predicted) or not actual: raise ValueError("Metrics require equal non-empty actual/predicted values")
    errors = [forecast - value for value, forecast in zip(actual, predicted)]; absolute = [abs(error) for error in errors]
    mae = mean(absolute); rmse = math.sqrt(mean([error ** 2 for error in errors])); denominator = sum(abs(value) for value in actual)
    wape = sum(absolute) / denominator if denominator > 1e-12 else mae
    naive_errors = [abs(insample[index] - insample[index - 1]) for index in range(1, len(insample))]
    scale = mean(naive_errors) if naive_errors else 0.0; mase = mae / scale if scale > 1e-12 else mae
    return MetricSet(rounded(mae), rounded(rmse), rounded(wape), rounded(mase), rounded(mean(errors)), len(actual))


class RollingBacktester:
    def __init__(self, horizons: Sequence[int] = (1, 3, 6, 12), step: int = 1) -> None:
        self.horizons = tuple(sorted(set(horizon for horizon in horizons if horizon > 0))); self.step = step

    def evaluate(self, model_name: str, series: SeriesData, context: Optional[Mapping[str, Any]] = None) -> ModelEvaluation:
        all_actual: List[float] = []; all_predicted: List[float] = []; band_values: Dict[str, Tuple[List[float], List[float]]] = {"1-3": ([], []), "4-12": ([], []), "13-24": ([], []), "25-36": ([], [])}
        folds = 0; policy = EligibilityPolicy(); observed_count = len(series.values); min_train = policy.minimum_training(model_name, for_backtest=True)
        test_periods: List[str] = []; horizons_tested: List[int] = []
        for horizon in self.horizons:
            if horizon >= observed_count: continue
            horizon_used = False
            for origin in range(min_train, observed_count - horizon + 1, self.step):
                training = SeriesData(series.entity_id, series.line_item_id, series.periods[:origin], series.values[:origin], series.unit, series.series_class)
                fold_context = self._fold_context(context, origin, horizon)
                if model_name == "seasonal_naive":
                    fold_context["seasonal_naive_backtest"] = True
                model = policy.create(model_name)
                if not model.supports(training, fold_context): continue
                try:
                    forecasts = model.fit(training, fold_context).predict(horizon, fold_context)
                except (ValueError, ArithmeticError):
                    continue
                fold_used = False
                for step_index, (actual, forecast) in enumerate(zip(series.values[origin:origin + horizon], forecasts), 1):
                    if actual is None: continue
                    actual_value, forecast_value = float(actual), float(forecast); all_actual.append(actual_value); all_predicted.append(forecast_value); fold_used = True; horizon_used = True
                    test_periods.append(series.periods[origin + step_index - 1])
                    band = "1-3" if step_index <= 3 else ("4-12" if step_index <= 12 else ("13-24" if step_index <= 24 else "25-36"))
                    band_values[band][0].append(actual_value); band_values[band][1].append(forecast_value)
                folds += int(fold_used)
            if horizon_used: horizons_tested.append(horizon)
        if not all_actual: raise ValueError("No valid backtest folds for '{}'".format(model_name))
        insample = [float(value) for value in series.values if value is not None]
        horizon_metrics = {band: metrics(values[0], values[1], insample) for band, values in band_values.items() if values[0]}
        return ModelEvaluation(model_name, metrics(all_actual, all_predicted, insample), horizon_metrics, {
            "minimumTrainingSize": min_train,
            "folds": folds,
            "testObservationsCovered": len(all_actual),
            "horizonsTested": horizons_tested,
            "firstTestPeriod": min(test_periods),
            "lastTestPeriod": max(test_periods),
        })

    def _fold_context(self, context: Optional[Mapping[str, Any]], origin: int, horizon: int) -> Dict[str, Any]:
        result = dict(context or {}); driver = result.get("driver_history")
        if isinstance(driver, SeriesData):
            result["driver_history"] = SeriesData(driver.entity_id, driver.line_item_id, driver.periods[:origin], driver.values[:origin], driver.unit, driver.series_class)
            result["driver_future"] = [value if value is not None else 0.0 for value in driver.values[origin:origin + horizon]]
        return result
