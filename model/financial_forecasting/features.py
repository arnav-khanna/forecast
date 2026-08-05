"""Leakage-safe series profiling and feature generation."""

from typing import Dict, List, Mapping, Optional

from .schemas import SeriesData, SeriesProfile
from .utils import linear_fit, mean, median, stdev


class SeriesProfiler:
    def profile(self, series: SeriesData) -> SeriesProfile:
        observed = series.observed(); history = len(series.values)
        volatility = stdev(observed); outliers = 0
        if len(observed) >= 4 and volatility > 0:
            center = mean(observed); outliers = sum(abs(value - center) > 3 * volatility for value in observed)
        slope = linear_fit(observed)[1] if observed else 0.0
        strong_trend = False; growth_acceleration = False
        level_shift = False; variance_shift = False
        if len(observed) >= 12:
            window = max(3, len(observed) // 3)
            fitted = [linear_fit(observed)[0] + slope * index for index in range(len(observed))]
            residuals = [value - fit for value, fit in zip(observed, fitted)]
            earlier_residuals, recent_residuals = residuals[:-window], residuals[-window:]
            level = max(abs(mean(observed)), 1e-9)
            strong_trend = abs(slope) * (len(observed) - 1) >= max(0.25 * level, 2.0 * max(stdev(residuals), 1e-9))
            changes = [observed[index] - observed[index - 1] for index in range(1, len(observed))]
            split = max(3, len(changes) // 3)
            early_change, recent_change = mean(changes[:split]), mean(changes[-split:])
            growth_acceleration = abs(recent_change - early_change) >= max(0.25 * max(abs(early_change), 1e-9), 0.10 * max(abs(slope), 1e-9))
            residual_scale = max(stdev(residuals), 1e-9)
            level_shift = bool(earlier_residuals and abs(mean(recent_residuals) - mean(earlier_residuals)) > max(2.5 * residual_scale, 0.10 * level))
            earlier_variance = stdev(earlier_residuals); recent_variance = stdev(recent_residuals)
            variance_shift = max(earlier_variance, recent_variance) > 4.0 * max(min(earlier_variance, recent_variance), residual_scale * 0.10, 1e-9)
        structural_break = level_shift or variance_shift
        return SeriesProfile(
            history, len(observed), sum(value is None for value in series.values) / history if history else 1.0,
            sum(value == 0 for value in observed) / len(observed) if observed else 0.0,
            outliers / len(observed) if observed else 0.0, structural_break, history // 12,
            slope, volatility, strong_trend, growth_acceleration, level_shift,
            variance_shift, structural_break,
        )


class FeatureEngineer:
    def transform(self, series: SeriesData, sales: Optional[SeriesData] = None, related: Mapping[str, SeriesData] = None) -> List[Dict[str, object]]:
        related = related or {}; profile = SeriesProfiler().profile(series); rows = []
        for index, period in enumerate(series.periods):
            year, month = (int(part) for part in period.split("-")); current = series.values[index]
            history = [float(value) for value in series.values[:index] if value is not None]
            row: Dict[str, object] = {
                "period": period, "target": current, "month": month, "quarter": (month - 1) // 3 + 1,
                "financialYearMonth": (month - 4) % 12 + 1, "endOfQuarter": month in {3, 6, 9, 12},
                "endOfYear": month == 3, "historyLength": index, "missingPercentage": profile.missing_percentage,
                "zeroFrequency": profile.zero_frequency, "outlierFrequency": profile.outlier_frequency,
                "structuralBreak": profile.structural_break, "completeAnnualCycles": index // 12,
            }
            for lag in (1, 2, 3, 6, 12): row["lag{}".format(lag)] = series.values[index - lag] if index >= lag else None
            for window in (3, 6, 12):
                values = [float(value) for value in series.values[max(0, index - window):index] if value is not None]
                row["rollingMean{}".format(window)] = mean(values) if values else None
                row["rollingMedian{}".format(window)] = median(values) if values else None
                row["rollingStd{}".format(window)] = stdev(values) if len(values) > 1 else None
            row["monthOverMonthGrowth"] = self._growth(current, series.values[index - 1] if index else None)
            row["yearOverYearGrowth"] = self._growth(current, series.values[index - 12] if index >= 12 else None)
            row["trendSlope"] = linear_fit(history)[1] if len(history) >= 2 else None
            recent, long_term = history[-3:], history[-12:]
            row["trendAcceleration"] = linear_fit(recent)[1] - linear_fit(long_term)[1] if len(recent) >= 2 and len(long_term) >= 4 else None
            row["recentVsLongMean"] = mean(recent) - mean(long_term) if recent and long_term else None
            if sales and index < len(sales.values):
                sales_value = sales.values[index]; row["sales"] = sales_value
                row["salesGrowth"] = self._growth(sales_value, sales.values[index - 1] if index else None)
                row["costToSalesRatio"] = float(current) / float(sales_value) if current is not None and sales_value not in (None, 0) else None
            for name, related_series in related.items(): row[name] = related_series.values[index] if index < len(related_series.values) else None
            rows.append(row)
        return rows

    def _growth(self, current: object, previous: object) -> Optional[float]:
        return None if current is None or previous in (None, 0) else float(current) / float(previous) - 1.0
