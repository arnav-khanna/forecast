"""Common model interface."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Mapping, Optional

from ..schemas import SeriesData


class ForecastModel(ABC):
    name = "base"
    baseline = False

    def __init__(self) -> None:
        self._fitted = False; self._diagnostics: Dict[str, Any] = {}

    @abstractmethod
    def supports(self, series: SeriesData, context: Optional[Mapping[str, Any]] = None) -> bool:
        raise NotImplementedError

    @abstractmethod
    def fit(self, series: SeriesData, context: Optional[Mapping[str, Any]] = None) -> "ForecastModel":
        raise NotImplementedError

    @abstractmethod
    def predict(self, horizon: int, context: Optional[Mapping[str, Any]] = None) -> List[float]:
        raise NotImplementedError

    def diagnostics(self) -> Dict[str, Any]: return dict(self._diagnostics)

    def observed(self, series: SeriesData) -> List[float]: return series.observed()

    def check_predict(self, horizon: int) -> None:
        if not self._fitted: raise RuntimeError("Model '{}' is not fitted".format(self.name))
        if horizon <= 0: raise ValueError("Forecast horizon must be positive")
