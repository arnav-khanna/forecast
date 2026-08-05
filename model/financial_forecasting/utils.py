"""Monthly-period, numeric, and serialization helpers."""

import math
import re
from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any, List, Mapping, Optional, Sequence, Tuple


MONTHS = {name.lower(): index for index, name in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
MONTH_PATTERN = re.compile(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[- ]?(\d{2}|\d{4})$", re.I)
FISCAL_YEAR_PATTERN = re.compile(r"\bFY\s*'?([0-9]{2}|[0-9]{4})\b", re.I)


def parse_month(value: str) -> Optional[str]:
    text = str(value).strip()
    match = MONTH_PATTERN.match(text)
    if match:
        month_name, year_text = match.groups()
        year = int(year_text) + (2000 if len(year_text) == 2 else 0)
        return "{:04d}-{:02d}".format(year, MONTHS[month_name.lower()])
    if re.match(r"^\d{4}-\d{2}$", text) and 1 <= int(text[-2:]) <= 12:
        return text
    return None


def month_add(period: str, count: int) -> str:
    year, month = (int(part) for part in period.split("-"))
    index = year * 12 + month - 1 + count
    return "{:04d}-{:02d}".format(index // 12, index % 12 + 1)


def month_range(start: str, end: str) -> List[str]:
    output, current = [], start
    while current <= end:
        output.append(current)
        current = month_add(current, 1)
    return output


def future_months(last: str, horizon: int) -> List[str]:
    if horizon <= 0:
        raise ValueError("Forecast horizon must be positive")
    return [month_add(last, step) for step in range(1, horizon + 1)]


def fiscal_year_label(period: str, fiscal_year_start_month: int = 4) -> str:
    """Return the source-style FY label for a monthly period.

    ``fiscal_year_start_month=1`` produces calendar years (Jan–Dec FY14);
    ``4`` produces the common Apr–Mar convention (Apr 2025–Mar 2026 FY26).
    """
    if not 1 <= fiscal_year_start_month <= 12:
        raise ValueError("Fiscal-year start month must be between 1 and 12")
    year, month = (int(part) for part in period.split("-"))
    fiscal_year = year + (1 if fiscal_year_start_month > 1 and month >= fiscal_year_start_month else 0)
    return "FY{:02d}".format(fiscal_year % 100)


def infer_fiscal_year_start_month(metadata: Mapping[str, Any], periods: Sequence[Optional[str]], default: int = 4) -> Tuple[int, str]:
    """Infer a fiscal-year start month from one source's FY declaration.

    A declared FY paired with all twelve monthly source periods identifies the
    source calendar unambiguously. Ambiguous or absent metadata preserves the
    documented Apr–Mar default rather than guessing a non-standard calendar.
    """
    if not 1 <= default <= 12:
        raise ValueError("Default fiscal-year start month must be between 1 and 12")
    declared_year = None
    for field in ("fiscalPeriod", "reportTitle", "sourceUnitNote"):
        match = FISCAL_YEAR_PATTERN.search(str(metadata.get(field) or ""))
        if match:
            declared_year = int(match.group(1)) % 100
            break
    source_periods = sorted({period for period in periods if period})
    if not declared_year or not source_periods:
        return default, "default_apr_mar_no_declared_fiscal_period"
    expected = "FY{:02d}".format(declared_year)
    candidates = [
        start_month for start_month in range(1, 13)
        if all(fiscal_year_label(period, start_month) == expected for period in source_periods)
    ]
    if len(candidates) == 1:
        return candidates[0], "inferred_from_declared_fiscal_period_and_monthly_dates"
    if default in candidates:
        return default, "default_apr_mar_ambiguous_source_period_coverage"
    return default, "default_apr_mar_no_unambiguous_calendar_match"


def slugify(value: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", value.lower())).strip("_")


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def median(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values); middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2.0


def stdev(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    average = mean(values)
    return math.sqrt(sum((value - average) ** 2 for value in values) / (len(values) - 1))


def linear_fit(values: Sequence[float]) -> Tuple[float, float]:
    if not values:
        return 0.0, 0.0
    if len(values) == 1:
        return float(values[0]), 0.0
    x_mean, y_mean = (len(values) - 1) / 2.0, mean(values)
    denominator = sum((index - x_mean) ** 2 for index in range(len(values)))
    slope = sum((index - x_mean) * (value - y_mean) for index, value in enumerate(values)) / denominator
    return y_mean - slope * x_mean, slope


def rounded(value: float, digits: int = 6) -> float:
    result = round(float(value), digits)
    return 0.0 if abs(result) < 10 ** (-digits) else result


def jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {key: jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    return value
