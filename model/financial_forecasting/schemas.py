"""Typed contracts shared across the forecasting pipeline."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class ValueStatus(str, Enum):
    REPORTED_VALUE = "reported_value"
    REPORTED_ZERO = "reported_zero"
    BLANK = "blank"
    FORMULA_CALCULATED = "formula_calculated"
    FORMULA_BLANK = "formula_blank"
    UNRESOLVED = "unresolved"
    SYNTHETIC_ALLOCATED = "synthetic_allocated"
    SYNTHETIC_ESTIMATE = "synthetic_estimate"
    NOT_SEPARATELY_DISCLOSED = "not_separately_disclosed"


class ReportingBasis(str, Enum):
    ACTUAL = "actual"
    BUDGET = "budget"
    FORECAST = "forecast"
    UNKNOWN = "unknown"


class RowRole(str, Enum):
    REPORTED_INPUT = "reported_input"
    CALCULATED_AMOUNT = "calculated_amount"
    CALCULATED_PERCENTAGE = "calculated_percentage"
    METADATA = "metadata"
    UNRESOLVED = "unresolved"


class SeriesClass(str, Enum):
    REVENUE = "revenue"
    VARIABLE_COST = "variable_cost"
    SEMI_VARIABLE_COST = "semi_variable_cost"
    FIXED_COST = "fixed_cost"
    INTERMITTENT_COST = "intermittent_cost"
    RATIO_DRIVER = "ratio_driver"
    EVENT_DRIVEN_COST = "event_driven_cost"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Observation:
    entity_id: str
    period: str
    line_item_id: str
    original_label: Optional[str]
    section: str
    value: Optional[float]
    unit: str
    value_status: ValueStatus
    formula: Optional[str]
    source_file: str
    source_sheet: str
    source_cell: str
    source_row: int
    reporting_basis: ReportingBasis
    row_role: RowRole

    @property
    def key(self) -> Tuple[str, str, str]:
        return self.entity_id, self.period, self.line_item_id


@dataclass
class CanonicalDataset:
    observations: List[Observation]
    metadata: Dict[str, Any]
    line_items: Dict[str, Dict[str, Any]]
    warnings: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class MergeConflict:
    key: Tuple[str, str, str]
    kept_source: str
    rejected_source: str
    kept_value: Optional[float]
    rejected_value: Optional[float]
    reason: str


@dataclass
class MergedHistory:
    observations: List[Observation]
    line_items: Dict[str, Dict[str, Any]]
    conflicts: List[MergeConflict]
    missing_periods: Dict[str, List[str]]
    warnings: List[str]


@dataclass(frozen=True)
class FormulaNode:
    line_item_id: str
    label: Optional[str]
    role: RowRole
    formula: Optional[str]
    dependencies: Tuple[str, ...]
    source_row: int


@dataclass
class GraphData:
    nodes: Dict[str, FormulaNode]
    topological_order: List[str]


@dataclass(frozen=True)
class SeriesData:
    entity_id: str
    line_item_id: str
    periods: Tuple[str, ...]
    values: Tuple[Optional[float], ...]
    unit: str
    series_class: SeriesClass = SeriesClass.UNKNOWN

    def observed(self) -> List[float]:
        return [float(value) for value in self.values if value is not None]


@dataclass(frozen=True)
class SeriesProfile:
    history_months: int
    observed_months: int
    missing_percentage: float
    zero_frequency: float
    outlier_frequency: float
    structural_break: bool
    complete_annual_cycles: int
    trend_slope: float
    volatility: float
    strong_trend: bool = False
    growth_acceleration: bool = False
    level_shift: bool = False
    variance_shift: bool = False
    confirmed_structural_break: bool = False


@dataclass(frozen=True)
class MetricSet:
    mae: float
    rmse: float
    wape: float
    mase: float
    bias: float
    observations: int


@dataclass
class ModelEvaluation:
    model_name: str
    metrics: MetricSet
    horizon_metrics: Dict[str, MetricSet]
    diagnostics: Dict[str, Any]


@dataclass(frozen=True)
class EnsembleComponent:
    model_name: str
    weight_1_to_3: float
    weight_4_to_12: float
    weight_13_to_24: float


@dataclass(frozen=True)
class ForecastPoint:
    period: str
    value: float
    lower_80: float
    upper_80: float
    lower_95: float
    upper_95: float


@dataclass(frozen=True)
class Adjustment:
    entity_id: str
    line_item_id: str
    period: str
    original_value: float
    adjusted_value: float
    rule: str
    reason: str


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    actual: Any
    expected: Any
    tolerance: float
    location: str
    notes: str = ""
