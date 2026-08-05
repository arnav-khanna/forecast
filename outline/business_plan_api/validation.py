"""Dependency-free validation for the published intake contract."""

import re
from datetime import date
from typing import Any, Dict, List, Mapping, Sequence

from .schemas import intake_schema


DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ValidationError(ValueError):
    """Raised when an intake does not satisfy the API contract."""

    def __init__(self, errors: Sequence[Dict[str, str]]) -> None:
        self.errors = list(errors)
        super().__init__("Intake validation failed")


def validate_intake(value: Any) -> Dict[str, Any]:
    """Validate a complete intake and return it unchanged when valid."""
    errors: List[Dict[str, str]] = []
    _validate(value, intake_schema(), "$", errors)
    if errors:
        raise ValidationError(errors)
    return value


def validate_section(name: str, value: Any) -> Dict[str, Any]:
    """Validate one named section for incremental API updates."""
    schema = intake_schema()["properties"]["sections"]["properties"].get(name)
    if schema is None:
        raise ValidationError([{"path": "$.sections", "message": "Unknown section '{}'".format(name)}])
    errors: List[Dict[str, str]] = []
    _validate(value, schema, "$.sections.{}".format(name), errors)
    if errors:
        raise ValidationError(errors)
    return value


def _validate(value: Any, schema: Mapping[str, Any], path: str, errors: List[Dict[str, str]]) -> None:
    expected = schema.get("type")
    if expected == "any":
        return
    if expected == "object":
        if not isinstance(value, dict):
            _error(errors, path, "Expected object")
            return
        properties = schema.get("properties", {})
        for key, child in properties.items():
            if child.get("required") and key not in value:
                _error(errors, "{}.{}".format(path, key), "Required property is missing")
        additional = schema.get("additionalProperties", False)
        for key, child_value in value.items():
            child_schema = properties.get(key)
            if child_schema is None:
                if additional is False:
                    _error(errors, "{}.{}".format(path, key), "Unknown property")
                    continue
                if isinstance(additional, dict):
                    _validate(child_value, additional, "{}.{}".format(path, key), errors)
                continue
            _validate(child_value, child_schema, "{}.{}".format(path, key), errors)
        return
    if expected == "array":
        if not isinstance(value, list):
            _error(errors, path, "Expected array")
            return
        minimum = schema.get("minItems")
        if minimum is not None and len(value) < minimum:
            _error(errors, path, "Expected at least {} item(s)".format(minimum))
        for index, child_value in enumerate(value):
            _validate(child_value, schema["items"], "{}[{}]".format(path, index), errors)
        return
    if expected == "string":
        if not isinstance(value, str):
            _error(errors, path, "Expected string")
            return
        if schema.get("format") == "date":
            _validate_date(value, path, errors)
        _validate_enum(value, schema, path, errors)
        return
    if expected == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            _error(errors, path, "Expected number")
            return
        _validate_bounds(float(value), schema, path, errors)
        return
    if expected == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            _error(errors, path, "Expected integer")
            return
        _validate_bounds(value, schema, path, errors)
        return
    if expected == "boolean":
        if not isinstance(value, bool):
            _error(errors, path, "Expected boolean")
        return
    _error(errors, path, "Unsupported schema type '{}'".format(expected))


def _validate_date(value: str, path: str, errors: List[Dict[str, str]]) -> None:
    if not DATE_PATTERN.match(value):
        _error(errors, path, "Expected YYYY-MM-DD date")
        return
    try:
        date.fromisoformat(value)
    except ValueError:
        _error(errors, path, "Invalid calendar date")


def _validate_enum(value: Any, schema: Mapping[str, Any], path: str, errors: List[Dict[str, str]]) -> None:
    choices = schema.get("enum")
    if choices is not None and value not in choices:
        _error(errors, path, "Expected one of {}".format(", ".join(map(str, choices))))


def _validate_bounds(value: float, schema: Mapping[str, Any], path: str, errors: List[Dict[str, str]]) -> None:
    if schema.get("minimum") is not None and value < schema["minimum"]:
        _error(errors, path, "Must be greater than or equal to {}".format(schema["minimum"]))
    if schema.get("maximum") is not None and value > schema["maximum"]:
        _error(errors, path, "Must be less than or equal to {}".format(schema["maximum"]))


def _error(errors: List[Dict[str, str]], path: str, message: str) -> None:
    errors.append({"path": path, "message": message})
