"""Occurrence × severity model for intermittent costs."""

from ..utils import mean
from .base import ForecastModel


class OccurrenceSeverity(ForecastModel):
    name = "occurrence_severity"
    def supports(self, series, context=None): return len(self.observed(series)) >= 6
    def fit(self, series, context=None):
        values = self.observed(series)
        if len(values) < 6: raise ValueError("OccurrenceSeverity needs six observations")
        nonzero = [value for value in values if value != 0]; self.probability = len(nonzero) / len(values); self.severity = mean(nonzero[-6:]) if nonzero else 0.0
        self._diagnostics = {"occurrenceProbability": self.probability, "severity": self.severity}; self._fitted = True; return self
    def predict(self, horizon, context=None): self.check_predict(horizon); return [self.probability * self.severity] * horizon
