"""Linear, Holt, and damped-Holt trend models."""

from typing import List, Tuple

from ..utils import linear_fit
from .base import ForecastModel


class LinearTrend(ForecastModel):
    name = "linear_trend"
    def supports(self, series, context=None): return len(self.observed(series)) >= 3
    def fit(self, series, context=None):
        values = self.observed(series)
        if len(values) < 3: raise ValueError("LinearTrend needs three observations")
        self.intercept, self.slope = linear_fit(values); self.length = len(values)
        self._diagnostics = {"intercept": self.intercept, "slope": self.slope, "historyUsed": self.length}; self._fitted = True; return self
    def predict(self, horizon, context=None):
        self.check_predict(horizon); return [self.intercept + self.slope * (self.length + step) for step in range(horizon)]


class HoltLinear(ForecastModel):
    name = "holt_linear"
    def supports(self, series, context=None): return len(self.observed(series)) >= 6
    def _grid(self, values: List[float], phi: float) -> Tuple[float, float, float, float, float]:
        best = None
        for alpha in (0.2, 0.4, 0.6, 0.8):
            for beta in (0.1, 0.2, 0.4, 0.6):
                level, trend, error = values[0], values[1] - values[0], 0.0
                for actual in values[1:]:
                    forecast = level + phi * trend; error += (actual - forecast) ** 2; previous = level
                    level = alpha * actual + (1 - alpha) * (level + phi * trend)
                    trend = beta * (level - previous) + (1 - beta) * phi * trend
                candidate = (error, alpha, beta, level, trend)
                if best is None or candidate[0] < best[0]: best = candidate
        return best[1], best[2], best[3], best[4], best[0]
    def fit(self, series, context=None):
        values = self.observed(series)
        if len(values) < 6: raise ValueError("HoltLinear needs six observations")
        self.alpha, self.beta, self.level, self.trend, error = self._grid(values, 1.0)
        self._diagnostics = {"alpha": self.alpha, "beta": self.beta, "sse": error}; self._fitted = True; return self
    def predict(self, horizon, context=None): self.check_predict(horizon); return [self.level + (step + 1) * self.trend for step in range(horizon)]


class DampedHolt(HoltLinear):
    name = "damped_holt"
    def fit(self, series, context=None):
        values = self.observed(series)
        if len(values) < 6: raise ValueError("DampedHolt needs six observations")
        candidates = []
        for phi in (0.8, 0.9, 0.95, 0.98):
            alpha, beta, level, trend, error = self._grid(values, phi); candidates.append((error, phi, alpha, beta, level, trend))
        error, self.phi, self.alpha, self.beta, self.level, self.trend = min(candidates)
        self._diagnostics = {"alpha": self.alpha, "beta": self.beta, "phi": self.phi, "sse": error}; self._fitted = True; return self
    def predict(self, horizon, context=None):
        self.check_predict(horizon); output, accumulated = [], 0.0
        for step in range(1, horizon + 1): accumulated += self.phi ** step; output.append(self.level + accumulated * self.trend)
        return output
