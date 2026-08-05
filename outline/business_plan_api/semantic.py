"""Create a decision-readable layer from labelled forecast workbook tables."""

import re
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Set, Tuple


CELL = re.compile(r"^([A-Z]+)([0-9]+)$")
PERIOD = re.compile(r"^\d{4}-\d{2}$")


def build_forecast_insights(workbook: Mapping[str, Any], currency: str, unit: str) -> Tuple[Dict[str, Any], List[Dict[str, str]], Set[str]]:
    """Translate labelled workbook tables into a compact, meaningful API view.

    This function never guesses a business category from an unlabelled cell.
    It maps only explicitly labelled output tables and leaves the complete
    workbook archive as the source of record.
    """
    sheets = {sheet["name"]: _sheet_index(sheet) for sheet in workbook["sheets"]}
    used: Set[str] = set()
    summary = sheets.get("Summary", {})
    forecast = sheets.get("Forecast", {})
    scenarios = sheets.get("Scenarios", {})
    diagnostics = sheets.get("Diagnostics", {})
    intervals = sheets.get("Intervals", {})
    assumptions = sheets.get("Assumptions", {})
    checks = sheets.get("Checks", {})
    insights = {
        "executive_status": _status_rows(summary, 5, 7, used),
        "next_12_month_scenarios": _summary_scenarios(summary, currency, unit, used),
        "limitations_and_actions": _limitations(summary, used),
        "base_case_line_items": _base_case_lines(forecast, used),
        "scenario_line_items": _scenario_lines(scenarios, used),
        "methodology_diagnostics": _diagnostics(diagnostics, used),
        "confidence_intervals": _intervals(intervals, used),
        "assumptions_and_guardrails": _assumptions(assumptions, used),
        "control_status": _status_rows(checks, 1, 4, used),
        "review_items": _review_items(checks, used),
    }
    insights = _omit_none(insights)
    mappings = [
        _mapping("Summary!A5:C7", "forecast_insights.executive_status", "Explicit labelled control, validation, and plausibility statuses."),
        _mapping("Summary!A11:G13", "forecast_insights.next_12_month_scenarios", "Explicit next-twelve-month scenario comparison."),
        _mapping("Summary!A17:C22", "forecast_insights.limitations_and_actions", "Explicit limitations and decision-use notes."),
        _mapping("Forecast!A3:AH41", "forecast_insights.base_case_line_items", "Labelled base-case monthly forecast and totals."),
        _mapping("Scenarios!A4:G156", "forecast_insights.scenario_line_items", "Labelled scenario values by forecast window and line item."),
        _mapping("Diagnostics!A3:R82", "forecast_insights.methodology_diagnostics", "Explicit model-selection and backtest evidence."),
        _mapping("Intervals!A3:J915", "forecast_insights.confidence_intervals", "Uncertainty bands for material forecast line items."),
        _mapping("Assumptions!A4:D39", "forecast_insights.assumptions_and_guardrails", "Explicit source metadata, assumptions, and guardrails."),
        _mapping("Checks!A1:C4; Checks!A6:I511", "forecast_insights.control_status / forecast_insights.review_items", "Model controls and only items requiring review."),
    ]
    return insights, mappings, used


def _sheet_index(sheet: Mapping[str, Any]) -> Dict[str, Any]:
    values = {cell["address"]: cell.get("value") for cell in sheet.get("cells", [])}
    return {"name": sheet.get("name", ""), "values": values}


def _table(sheet: Mapping[str, Any], header_row: int) -> List[Tuple[int, Dict[str, Any], Dict[str, str]]]:
    values = sheet.get("values", {})
    headers = {column: value for address, value in values.items() if (match := CELL.match(address)) and int(match.group(2)) == header_row and value not in (None, "") for column in [match.group(1)]}
    grouped: Dict[int, Dict[str, Any]] = defaultdict(dict)
    addresses: Dict[int, Dict[str, str]] = defaultdict(dict)
    for address, value in values.items():
        match = CELL.match(address)
        if not match:
            continue
        column, row = match.group(1), int(match.group(2))
        if row <= header_row or column not in headers:
            continue
        grouped[row][str(headers[column])] = value
        addresses[row][str(headers[column])] = address
    return [(row, grouped[row], addresses[row]) for row in sorted(grouped)]


def _status_rows(sheet: Mapping[str, Any], start: int, end: int, used: Set[str]) -> List[Dict[str, Any]]:
    values = sheet.get("values", {})
    output = []
    for row in range(start, end + 1):
        name = values.get("A{}".format(row))
        if name in (None, ""):
            continue
        addresses = ["A{}".format(row), "B{}".format(row), "C{}".format(row)]
        used.update("{}!{}".format(sheet["name"], address) for address in addresses if address in values)
        output.append({"name": str(name), "status": _text(values.get("B{}".format(row))), "interpretation": _text(values.get("C{}".format(row))), "source_range": "{}!A{}:C{}".format(sheet["name"], row, row)})
    return output


def _summary_scenarios(sheet: Mapping[str, Any], currency: str, unit: str, used: Set[str]) -> List[Dict[str, Any]]:
    values = sheet.get("values", {})
    output = []
    for row in range(11, 14):
        scenario = values.get("A{}".format(row))
        if scenario in (None, ""):
            continue
        addresses = ["{}{}".format(column, row) for column in "ABCDEFG"]
        used.update("{}!{}".format(sheet["name"], address) for address in addresses if address in values)
        output.append({
            "scenario": str(scenario),
            "sales_gross": _money(values.get("B{}".format(row)), currency, unit),
            "growth_vs_trailing_actual": _number(values.get("C{}".format(row))),
            "gross_margin_percent": _percent(values.get("D{}".format(row))),
            "ebitda": _money(values.get("E{}".format(row)), currency, unit),
            "ebitda_margin_percent": _percent(values.get("F{}".format(row))),
            "treatment": _text(values.get("G{}".format(row))),
            "source_range": "{}!A{}:G{}".format(sheet["name"], row, row),
        })
    return output


def _limitations(sheet: Mapping[str, Any], used: Set[str]) -> List[Dict[str, Any]]:
    values = sheet.get("values", {})
    output = []
    for row in range(17, 23):
        topic = values.get("A{}".format(row))
        if topic in (None, ""):
            continue
        addresses = ["A{}".format(row), "B{}".format(row), "C{}".format(row)]
        used.update("{}!{}".format(sheet["name"], address) for address in addresses if address in values)
        output.append({"topic": str(topic), "value": _text(values.get("B{}".format(row))), "note": _text(values.get("C{}".format(row))), "source_range": "{}!A{}:C{}".format(sheet["name"], row, row)})
    return output


def _base_case_lines(sheet: Mapping[str, Any], used: Set[str]) -> List[Dict[str, Any]]:
    output = []
    for row, values, addresses in _table(sheet, 3):
        line_item_id = values.get("Line Item ID")
        if line_item_id in (None, ""):
            continue
        used.update("{}!{}".format(sheet["name"], address) for address in addresses.values())
        monthly = [_metric(period, values[period], values.get("Unit")) for period in values if PERIOD.match(period) and _number(values[period]) is not None]
        fiscal = [_metric(period, values[period], values.get("Unit")) for period in values if period.startswith("FY") and _number(values[period]) is not None]
        output.append({
            "line_item_id": str(line_item_id), "label": _text(values.get("Label")), "section": _text(values.get("Section")),
            "unit": _text(values.get("Unit")), "forecast_status": _text(values.get("Forecast Status")), "confidence": _text(values.get("Confidence")),
            "monthly_values": monthly, "next_12_month_total": _number(values.get("Next 12 Months Total")),
            "forecast_horizon_total": _number(values.get("Forecast Horizon Total")), "fiscal_year_totals": fiscal,
            "source_range": "{}!A{}:{}{}".format(sheet["name"], row, _last_column(addresses.values()), row),
        })
    return output


def _scenario_lines(sheet: Mapping[str, Any], used: Set[str]) -> List[Dict[str, Any]]:
    output = []
    for row, values, addresses in _table(sheet, 4):
        if values.get("Line Item ID") in (None, ""):
            continue
        used.update("{}!{}".format(sheet["name"], address) for address in addresses.values())
        output.append({
            "forecast_window": _text(values.get("Period / Forecast Window")), "line_item_id": str(values["Line Item ID"]),
            "label": _text(values.get("Label")), "unit": _text(values.get("Unit")),
            "conservative": _number(values.get("Conservative")), "base": _number(values.get("Base")), "aggressive": _number(values.get("Aggressive")),
            "source_range": "{}!A{}:G{}".format(sheet["name"], row, row),
        })
    return output


def _diagnostics(sheet: Mapping[str, Any], used: Set[str]) -> List[Dict[str, Any]]:
    output = []
    for row, values, addresses in _table(sheet, 3):
        if values.get("Line Item ID") in (None, ""):
            continue
        used.update("{}!{}".format(sheet["name"], address) for address in addresses.values())
        output.append({
            "line_item_id": str(values["Line Item ID"]), "label": _text(values.get("Label")), "selected_method": _text(values.get("Selected Method")),
            "confidence": _text(values.get("Confidence")), "history_months": _number(values.get("History")),
            "best_model": _text(values.get("Best Model")), "wape": _number(values.get("WAPE")),
            "wape_improvement": _number(values.get("WAPE Improvement")),
            "source_range": "{}!A{}:{}{}".format(sheet["name"], row, _last_column(addresses.values()), row),
        })
    return output


def _intervals(sheet: Mapping[str, Any], used: Set[str]) -> List[Dict[str, Any]]:
    material = {"sales_gross_amount", "total_sales_amount", "gross_margin_amount", "ebitda_amount"}
    output = []
    for row, values, addresses in _table(sheet, 3):
        if values.get("Line Item ID") not in material:
            continue
        used.update("{}!{}".format(sheet["name"], address) for address in addresses.values())
        output.append({
            "line_item_id": str(values["Line Item ID"]), "label": _text(values.get("Label")), "period": _text(values.get("Period")),
            "base": _number(values.get("Base")), "lower_80": _number(values.get("Lower 80%")), "upper_80": _number(values.get("Upper 80%")),
            "lower_95": _number(values.get("Lower 95%")), "upper_95": _number(values.get("Upper 95%")),
            "status": _text(values.get("Status")), "confidence": _text(values.get("Confidence")),
            "source_range": "{}!A{}:J{}".format(sheet["name"], row, row),
        })
    return output


def _assumptions(sheet: Mapping[str, Any], used: Set[str]) -> List[Dict[str, Any]]:
    output = []
    for row, values, addresses in _table(sheet, 4):
        if values.get("Name / Line Item") in (None, ""):
            continue
        used.update("{}!{}".format(sheet["name"], address) for address in addresses.values())
        output.append({"type": _text(values.get("Type")), "name": str(values["Name / Line Item"]), "value": values.get("Value / Status"), "rationale": _text(values.get("Rationale")), "source_range": "{}!A{}:D{}".format(sheet["name"], row, row)})
    return output


def _review_items(sheet: Mapping[str, Any], used: Set[str]) -> List[Dict[str, Any]]:
    output = []
    for row, values, addresses in _table(sheet, 6):
        status = _text(values.get("Status"))
        if not status or status.upper() == "OK":
            continue
        used.update("{}!{}".format(sheet["name"], address) for address in addresses.values())
        output.append({
            "scope": _text(values.get("Scope")), "check": _text(values.get("Check")), "scenario": _text(values.get("Scenario")), "status": status,
            "actual": values.get("Actual"), "expected": values.get("Expected / Threshold"), "location": _text(values.get("Location")),
            "notes": _text(values.get("Notes")), "source_range": "{}!A{}:I{}".format(sheet["name"], row, row),
        })
    return output


def _mapping(source: str, destination: str, reason: str) -> Dict[str, str]:
    return {"source": source, "destination": destination, "reason": reason}


def _money(value: Any, currency: str, unit: str) -> Dict[str, Any]:
    return {"amount": _number(value), "currency": currency, "unit_scale": unit}


def _metric(period: str, value: Any, unit: Any) -> Dict[str, Any]:
    return {"name": "Forecast value", "value": _number(value), "unit": _text(unit), "period": period}


def _number(value: Any) -> Any:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _percent(value: Any) -> Any:
    number = _number(value)
    return None if number is None else number * 100


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _last_column(addresses: Iterable[str]) -> str:
    columns = [CELL.match(address).group(1) for address in addresses if CELL.match(address)]
    return max(columns, key=_column_number) if columns else "A"


def _column_number(column: str) -> int:
    result = 0
    for character in column:
        result = result * 26 + ord(character) - 64
    return result


def _omit_none(value: Any) -> Any:
    """Omit unavailable optional fields so the public typed contract stays valid."""
    if isinstance(value, dict):
        return {key: _omit_none(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [_omit_none(item) for item in value]
    return value
