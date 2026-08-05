"""History-gated annual seasonal models."""

from .base import ForecastModel


class SeasonalNaive(ForecastModel):
    name = "seasonal_naive"
    def __init__(self, season_length=12): super().__init__(); self.season_length = season_length
    def _minimum_cycles(self, context=None):
        return 1 if (context or {}).get("seasonal_naive_backtest") else 2
    def supports(self, series, context=None): return len(self.observed(series)) >= self._minimum_cycles(context) * self.season_length
    def fit(self, series, context=None):
        values = self.observed(series)
        if not self.supports(series, context): raise ValueError("SeasonalNaive needs two annual cycles outside leakage-safe backtests")
        self.season = values[-self.season_length:]; self._diagnostics = {"seasonLength": self.season_length, "backtestSingleCycle": self._minimum_cycles(context) == 1}; self._fitted = True; return self
    def predict(self, horizon, context=None): self.check_predict(horizon); return [self.season[index % self.season_length] for index in range(horizon)]


class AdditiveETS(ForecastModel):
    name = "ets_additive"
    def __init__(self, season_length=12): super().__init__(); self.season_length = season_length
    def supports(self, series, context=None): return len(self.observed(series)) >= 2 * self.season_length
    def fit(self, series, context=None):
        values = self.observed(series); period = self.season_length
        if len(values) < 2 * period: raise ValueError("AdditiveETS needs two annual cycles")
        first, second = sum(values[:period]) / period, sum(values[period:2 * period]) / period
        initial_trend = (second - first) / period; initial_season = [values[index] - first for index in range(period)]; best = None
        for alpha in (0.2, 0.4, 0.6, 0.8):
            for beta in (0.1, 0.2, 0.4):
                for gamma in (0.1, 0.2, 0.4):
                    level, trend, season, error = first, initial_trend, list(initial_season), 0.0
                    for index, actual in enumerate(values):
                        slot = index % period; forecast = level + trend + season[slot]
                        if index: error += (actual - forecast) ** 2
                        previous = level; level = alpha * (actual - season[slot]) + (1 - alpha) * (level + trend)
                        trend = beta * (level - previous) + (1 - beta) * trend
                        season[slot] = gamma * (actual - level) + (1 - gamma) * season[slot]
                    candidate = (error, alpha, beta, gamma, level, trend, season)
                    if best is None or candidate[0] < best[0]: best = candidate
        error, self.alpha, self.beta, self.gamma, self.level, self.trend, self.season = best; self.length = len(values)
        self._diagnostics = {"alpha": self.alpha, "beta": self.beta, "gamma": self.gamma, "sse": error}; self._fitted = True; return self
    def predict(self, horizon, context=None):
        self.check_predict(horizon); return [self.level + (step + 1) * self.trend + self.season[(self.length + step) % self.season_length] for step in range(horizon)]
