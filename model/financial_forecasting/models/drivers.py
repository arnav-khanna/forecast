"""Sales-driver ratio and regression models."""

from ..schemas import SeriesData
from ..utils import mean, median
from .base import ForecastModel


class RatioToSales(ForecastModel):
    name = "ratio_to_sales"
    def _ratios(self, series, driver): return [float(value) / float(sales) for value, sales in zip(series.values, driver.values) if value is not None and sales not in (None, 0)]
    def supports(self, series, context=None): return isinstance((context or {}).get("driver_history"), SeriesData) and len(self._ratios(series, context["driver_history"])) >= 3
    def fit(self, series, context=None):
        driver = (context or {}).get("driver_history")
        if not isinstance(driver, SeriesData): raise ValueError("RatioToSales requires driver_history")
        ratios = self._ratios(series, driver)
        if len(ratios) < 3: raise ValueError("RatioToSales needs three ratios")
        self.ratio = median(ratios[-6:]); self._diagnostics = {"ratio": self.ratio, "observations": len(ratios)}; self._fitted = True; return self
    def predict(self, horizon, context=None):
        self.check_predict(horizon); future = list((context or {}).get("driver_future") or [])
        if len(future) < horizon: raise ValueError("RatioToSales requires complete driver_future")
        return [float(value) * self.ratio for value in future[:horizon]]


class SalesRegression(ForecastModel):
    name = "sales_regression"
    def _pairs(self, series, driver): return [(float(sales), float(value)) for value, sales in zip(series.values, driver.values) if value is not None and sales is not None]
    def supports(self, series, context=None): return isinstance((context or {}).get("driver_history"), SeriesData) and len(self._pairs(series, context["driver_history"])) >= 6
    def fit(self, series, context=None):
        driver = (context or {}).get("driver_history")
        if not isinstance(driver, SeriesData): raise ValueError("SalesRegression requires driver_history")
        pairs = self._pairs(series, driver)
        if len(pairs) < 6: raise ValueError("SalesRegression needs six pairs")
        xs, ys = [pair[0] for pair in pairs], [pair[1] for pair in pairs]; x_mean, y_mean = mean(xs), mean(ys)
        denominator = sum((x - x_mean) ** 2 for x in xs); self.slope = sum((x - x_mean) * (y - y_mean) for x, y in pairs) / denominator if denominator else 0.0
        self.intercept = y_mean - self.slope * x_mean; self._diagnostics = {"intercept": self.intercept, "slope": self.slope, "observations": len(pairs)}; self._fitted = True; return self
    def predict(self, horizon, context=None):
        self.check_predict(horizon); future = list((context or {}).get("driver_future") or [])
        if len(future) < horizon: raise ValueError("SalesRegression requires complete driver_future")
        return [self.intercept + self.slope * float(value) for value in future[:horizon]]
