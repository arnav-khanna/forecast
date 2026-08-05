"""Baseline forecasting models."""

from typing import Any, List, Mapping, Optional

from ..schemas import SeriesData
from ..utils import mean
from .base import ForecastModel


class LastValue(ForecastModel):
    name = "last_value"; baseline = True
    def supports(self, series, context=None): return bool(self.observed(series))
    def fit(self, series, context=None):
        values = self.observed(series)
        if not values: raise ValueError("LastValue needs one observation")
        self.value = values[-1]; self._diagnostics = {"historyUsed": len(values)}; self._fitted = True; return self
    def predict(self, horizon, context=None): self.check_predict(horizon); return [self.value] * horizon


class HistoricalMean(ForecastModel):
    name = "historical_mean"; baseline = True
    def supports(self, series, context=None): return bool(self.observed(series))
    def fit(self, series, context=None):
        values = self.observed(series)
        if not values: raise ValueError("HistoricalMean needs one observation")
        self.value = mean(values); self._diagnostics = {"historyUsed": len(values), "mean": self.value}; self._fitted = True; return self
    def predict(self, horizon, context=None): self.check_predict(horizon); return [self.value] * horizon


class MovingAverage(ForecastModel):
    name = "moving_average"; baseline = True
    def __init__(self, window: int = 3):
        super().__init__()
        if window <= 0: raise ValueError("Moving-average window must be positive")
        self.window = window
    def supports(self, series, context=None): return len(self.observed(series)) >= min(2, self.window)
    def fit(self, series, context=None):
        values = self.observed(series)
        if not self.supports(series): raise ValueError("MovingAverage has insufficient history")
        used = values[-self.window:]; self.value = mean(used); self._diagnostics = {"window": self.window, "historyUsed": len(used)}; self._fitted = True; return self
    def predict(self, horizon, context=None): self.check_predict(horizon); return [self.value] * horizon
