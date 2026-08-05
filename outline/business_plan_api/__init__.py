"""Business-plan data acquisition API."""

from .mapping import build_forecast_inputs
from .schemas import intake_schema
from .validation import ValidationError, validate_intake

__version__ = "0.1.0"

__all__ = ["ValidationError", "build_forecast_inputs", "intake_schema", "validate_intake"]
