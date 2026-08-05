"""History- and class-aware model eligibility."""

from typing import Any, Dict, List, Mapping, Optional, Type

from .models import AdditiveETS, DampedHolt, HistoricalMean, HoltLinear, LastValue, LinearTrend, MovingAverage, OccurrenceSeverity, RatioToSales, SalesRegression, SeasonalNaive
from .schemas import SeriesClass, SeriesData


MODEL_FACTORIES = {
    "last_value": LastValue,
    "historical_mean": HistoricalMean,
    "moving_average": MovingAverage,
    "linear_trend": LinearTrend,
    "holt_linear": HoltLinear,
    "damped_holt": DampedHolt,
    "seasonal_naive": SeasonalNaive,
    "ets_additive": AdditiveETS,
    "ratio_to_sales": RatioToSales,
    "sales_regression": SalesRegression,
    "occurrence_severity": OccurrenceSeverity,
}


# A model may be able to run on less data than it needs for a meaningful
# rolling-origin evaluation. These thresholds deliberately govern both final
# eligibility and backtest origins so that a model is never credited for folds
# trained on an implausibly small sample.
MINIMUM_TRAINING_MONTHS = {
    "last_value": 2,
    "historical_mean": 3,
    "moving_average": 4,
    "linear_trend": 6,
    "holt_linear": 8,
    "damped_holt": 8,
    "seasonal_naive": 24,
    "ets_additive": 24,
    "ratio_to_sales": 8,
    "sales_regression": 8,
    "occurrence_severity": 6,
}

# Final model eligibility and backtest eligibility are deliberately distinct
# for seasonal-naive. A final forecast needs two completed cycles, while a
# leakage-safe one-cycle-to-next-cycle holdout is valid evidence for deciding
# whether that two-cycle final model should enter the ensemble.
MINIMUM_BACKTEST_TRAINING_MONTHS = {
    **MINIMUM_TRAINING_MONTHS,
    "seasonal_naive": 12,
}


class EligibilityPolicy:
    def eligible(self, series: SeriesData, context: Optional[Mapping[str, Any]] = None) -> List[str]:
        history = len(series.observed()); category = series.series_class
        names = ["last_value", "historical_mean", "moving_average", "linear_trend", "holt_linear", "damped_holt"]
        if history >= 24: names.extend(["seasonal_naive", "ets_additive"])
        if category in {SeriesClass.VARIABLE_COST, SeriesClass.SEMI_VARIABLE_COST, SeriesClass.FIXED_COST, SeriesClass.EVENT_DRIVEN_COST} and context and context.get("driver_history"):
            names.append("ratio_to_sales")
            if history >= 12: names.append("sales_regression")
        if category == SeriesClass.INTERMITTENT_COST and history >= 6: names.append("occurrence_severity")
        supported = []
        for name in dict.fromkeys(names):
            if history >= self.minimum_training(name) and MODEL_FACTORIES[name]().supports(series, context): supported.append(name)
        if "last_value" not in supported and series.observed(): supported.insert(0, "last_value")
        return supported

    def create(self, name: str):
        if name not in MODEL_FACTORIES: raise KeyError("Unknown model '{}'".format(name))
        return MODEL_FACTORIES[name]()

    def minimum_training(self, name: str, for_backtest: bool = False) -> int:
        minimums = MINIMUM_BACKTEST_TRAINING_MONTHS if for_backtest else MINIMUM_TRAINING_MONTHS
        if name not in minimums:
            raise KeyError("Unknown model '{}'".format(name))
        return minimums[name]
