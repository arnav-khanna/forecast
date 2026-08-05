#!/usr/bin/env python3
"""Convert a consistently formatted MIS .xlsx workbook into a complete JSON map.

No third-party packages are required. The program reads the Excel XML directly,
so it can be run with the Python 3 that is included with macOS.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DOC_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"x": MAIN_NS, "r": DOC_REL_NS, "pr": PACKAGE_REL_NS}
CELL_REF = re.compile(r"^\$?([A-Z]+)\$?(\d+)$")
RANGE_REF = re.compile(r"^\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)$")
CELL_TOKEN = re.compile(r"(?<![A-Z0-9_])(\$?)([A-Z]{1,3})(\$?)(\d+)(?![A-Z0-9_])", re.IGNORECASE)


def column_index(letter: str) -> int:
    """Return an Excel column letter as a one-based index (A=1)."""
    total = 0
    for char in letter:
        total = total * 26 + ord(char) - ord("A") + 1
    return total


def column_letter(index: int) -> str:
    """Return a one-based Excel column index as a letter (1=A)."""
    result = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        result = chr(ord("A") + remainder) + result
    return result


def text_content(element: ET.Element) -> str:
    """Extract all text nodes, including rich-text shared strings."""
    return "".join(element.itertext())


def parse_shared_strings(book: zipfile.ZipFile) -> List[str]:
    try:
        root = ET.fromstring(book.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    return [text_content(item) for item in root.findall("x:si", NS)]


def parse_date_styles(book: zipfile.ZipFile) -> set[int]:
    """Find styles that Excel uses to display numeric values as dates/times."""
    try:
        root = ET.fromstring(book.read("xl/styles.xml"))
    except KeyError:
        return set()

    custom_formats = {
        int(item.attrib["numFmtId"]): item.attrib["formatCode"]
        for item in root.findall("x:numFmts/x:numFmt", NS)
    }
    builtin_date_ids = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))
    styles: set[int] = set()
    for index, xf in enumerate(root.findall("x:cellXfs/x:xf", NS)):
        number_format_id = int(xf.attrib.get("numFmtId", "0"))
        format_code = custom_formats.get(number_format_id, "")
        cleaned = re.sub(r'"[^"]*"|\\\\.|\[[^\]]*\]', "", format_code).lower()
        is_custom_date = bool(re.search(r"[yd]|(?:^|[^a-z])m|h|s", cleaned))
        if number_format_id in builtin_date_ids or is_custom_date:
            styles.add(index)
    return styles


def excel_datetime(value: float) -> str:
    """Translate Excel's 1900 date serial into an ISO 8601 value."""
    date_value = datetime(1899, 12, 30) + timedelta(days=value)
    if date_value.time() == datetime.min.time():
        return date_value.date().isoformat()
    return date_value.isoformat(timespec="seconds")


def parse_number(value: str) -> Any:
    """Keep numbers as JSON numbers, falling back to text if Excel stored text."""
    try:
        number = float(value)
        return int(number) if number.is_integer() else number
    except ValueError:
        return value


def normalise_number(value: Any, precision: int = 6) -> Any:
    """Remove binary floating-point artefacts while retaining useful precision."""
    if not isinstance(value, float):
        return value
    rounded = round(value, precision)
    return int(rounded) if rounded.is_integer() else rounded


def translate_shared_formula(formula: str, origin: str, target: str) -> str:
    """Apply Excel's relative-reference rules to a shared formula follower."""
    origin_match = CELL_REF.match(origin.replace("$", ""))
    target_match = CELL_REF.match(target.replace("$", ""))
    if not origin_match or not target_match:
        return formula
    origin_column, origin_row = origin_match.groups()
    target_column, target_row = target_match.groups()
    row_offset = int(target_row) - int(origin_row)
    column_offset = column_index(target_column) - column_index(origin_column)

    def move_reference(match: re.Match[str]) -> str:
        column_absolute, letter, row_absolute, row = match.groups()
        new_column = column_index(letter) if column_absolute else column_index(letter) + column_offset
        new_row = int(row) if row_absolute else int(row) + row_offset
        return f"{column_absolute}{column_letter(new_column)}{row_absolute}{new_row}"

    return CELL_TOKEN.sub(move_reference, formula)


def formula_value(
    cell_values: Dict[Tuple[int, int], Tuple[Any, Optional[str]]],
    row: int,
    column: int,
    calculated: Dict[Tuple[int, int], Any],
    evaluating: set[Tuple[int, int]],
) -> Any:
    """Calculate the simple arithmetic formulas used in the fixed MIS template."""
    key = (row, column)
    if key in calculated:
        return calculated[key]
    if key in evaluating:
        raise ValueError(f"Circular reference at {column_letter(column)}{row}")

    stored_value, formula = cell_values.get(key, (None, None))
    if not formula:
        calculated[key] = stored_value
        return stored_value

    evaluating.add(key)
    try:
        expression = formula[1:].strip()
        if expression.upper().startswith("IFERROR(") and expression.endswith(")"):
            # The MIS template only uses IFERROR(expression, "") for margin ratios.
            inner = expression[8:-1].rsplit(",", 1)[0]
            try:
                result = calculate_expression(cell_values, inner, calculated, evaluating)
            except (ArithmeticError, ValueError):
                result = ""
        else:
            result = calculate_expression(cell_values, expression, calculated, evaluating)
    except (ArithmeticError, SyntaxError, ValueError):
        # Keep an Excel cached value if an unexpected formula is encountered.
        result = stored_value
    finally:
        evaluating.remove(key)
    calculated[key] = result
    return result


def calculate_expression(
    cell_values: Dict[Tuple[int, int], Tuple[Any, Optional[str]]],
    expression: str,
    calculated: Dict[Tuple[int, int], Any],
    evaluating: set[Tuple[int, int]],
) -> Any:
    sum_match = re.fullmatch(r"SUM\(([A-Z]+\d+):([A-Z]+\d+)\)", expression, re.IGNORECASE)
    if sum_match:
        start, end = (CELL_REF.match(reference.upper()) for reference in sum_match.groups())
        assert start and end
        start_column, start_row = start.groups()
        end_column, end_row = end.groups()
        total = 0.0
        for row in range(int(start_row), int(end_row) + 1):
            for column in range(column_index(start_column), column_index(end_column) + 1):
                value = formula_value(cell_values, row, column, calculated, evaluating)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    total += value
        return normalise_number(total)

    def replace_reference(match: re.Match[str]) -> str:
        _, letter, _, row = match.groups()
        return f"cell({int(row)}, {column_index(letter)})"

    parsed = ast.parse(CELL_TOKEN.sub(replace_reference, expression.upper()), mode="eval")

    def evaluate(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            return left / right
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "cell"
            and len(node.args) == 2
        ):
            row, column = (int(evaluate(argument)) for argument in node.args)
            value = formula_value(cell_values, row, column, calculated, evaluating)
            return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0
        raise ValueError("Unsupported formula")

    result = evaluate(parsed)
    return normalise_number(result)


def read_cell(
    cell: ET.Element, shared_strings: List[str], date_styles: set[int], formula_text: Optional[str] = None
) -> Tuple[Any, Optional[str]]:
    cell_type = cell.attrib.get("t")
    style_index = int(cell.attrib.get("s", "0"))
    formula_node = cell.find("x:f", NS)
    formula_body = formula_text if formula_text is not None else (text_content(formula_node) if formula_node is not None else "")
    formula = f"={formula_body}" if formula_body else None
    value_node = cell.find("x:v", NS)

    if cell_type == "inlineStr":
        return text_content(cell.find("x:is", NS)), formula
    if value_node is None:
        return None, formula

    raw_value = value_node.text or ""
    if cell_type == "s":
        return shared_strings[int(raw_value)], formula
    if cell_type == "b":
        return raw_value == "1", formula
    if cell_type == "e":
        return raw_value, formula
    if cell_type in {"str", "inlineStr"}:
        return raw_value, formula

    value = parse_number(raw_value)
    if isinstance(value, (int, float)) and style_index in date_styles:
        return excel_datetime(float(value)), formula
    return value, formula


def used_bounds(sheet: ET.Element) -> Tuple[int, int, int, int]:
    """Get inclusive worksheet bounds from its dimension, with a cell-based fallback."""
    dimension = sheet.find("x:dimension", NS)
    if dimension is not None and dimension.attrib.get("ref"):
        reference = dimension.attrib["ref"].replace("$", "")
        if ":" not in reference:
            reference = f"{reference}:{reference}"
        match = RANGE_REF.match(reference)
        if match:
            left_col, top_row, right_col, bottom_row = match.groups()
            return int(top_row), column_index(left_col), int(bottom_row), column_index(right_col)

    coordinates = []
    for cell in sheet.findall(".//x:c", NS):
        match = CELL_REF.match(cell.attrib.get("r", ""))
        if match:
            column, row = match.groups()
            coordinates.append((int(row), column_index(column)))
    if not coordinates:
        return 1, 1, 1, 1
    rows, columns = zip(*coordinates)
    return min(rows), min(columns), max(rows), max(columns)


def find_header_row(matrix: List[List[Any]]) -> int:
    """Choose the first dense row; MIS headers contain the period labels."""
    column_count = len(matrix[0]) if matrix else 0
    required = max(2, (column_count * 6 + 9) // 10)  # ceil(60%)
    for row_index, row in enumerate(matrix):
        if sum(value is not None and value != "" for value in row) >= required:
            return row_index
    return 0


def workbook_sheets(book: zipfile.ZipFile) -> List[Tuple[str, str]]:
    workbook = ET.fromstring(book.read("xl/workbook.xml"))
    relationships = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
    targets = {
        relationship.attrib["Id"]: relationship.attrib["Target"]
        for relationship in relationships.findall("pr:Relationship", NS)
    }
    sheets = []
    for item in workbook.findall("x:sheets/x:sheet", NS):
        relationship_id = item.attrib[f"{{{DOC_REL_NS}}}id"]
        target = targets[relationship_id].lstrip("/")
        path = target if target.startswith("xl/") else f"xl/{target}"
        sheets.append((item.attrib["name"], path))
    return sheets


def slugify(label: str) -> str:
    """Produce a predictable key for a financial line item."""
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", label.lower())).strip("_")


def pnl_section(row_index: int) -> str:
    """Map fixed-template P&L rows to standard finance sections."""
    ranges = (
        (7, 11, "Revenue"),
        (12, 21, "Cost of Goods Sold and Gross Margin"),
        (23, 27, "Contribution Margin 1"),
        (29, 31, "Contribution Margin 2"),
        (33, 35, "Contribution Margin 3"),
        (37, 42, "Operating Expenses and EBITDA"),
        (44, 47, "Finance Costs and Profit Before Tax"),
        (49, 51, "Memorandum"),
    )
    for first_row, last_row, name in ranges:
        if first_row <= row_index <= last_row:
            return name
    return "Other"


def pnl_metadata(sheet: Dict[str, Any], source_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Promote P&L title, actuals status, and unit conventions from the sheet."""
    header_row = sheet["headerRowIndex"]
    title = next(
        (
            cell["value"]
            for row in source_rows
            if row["rowIndex"] < header_row
            for cell in row["cells"]
            if isinstance(cell["value"], str) and "profit" in cell["value"].lower()
        ),
        None,
    )
    unit_note = next(
        (
            cell["value"]
            for row in source_rows
            if row["rowIndex"] < header_row
            for cell in row["cells"]
            if isinstance(cell["value"], str) and ("figures in" in cell["value"].lower() or "unit:" in cell["value"].lower())
        ),
        None,
    )
    fiscal_period = next(
        (
            cell["value"]
            for row in source_rows
            if row["rowIndex"] < header_row
            for cell in row["cells"]
            if isinstance(cell["value"], str) and re.match(r"^FY\d+", cell["value"].strip(), re.IGNORECASE)
        ),
        next(
            (
                cell["value"]
                for row in source_rows
                if row["rowIndex"] < header_row
                for cell in row["cells"]
                if isinstance(cell["value"], str) and re.search(r"FY\d+", cell["value"], re.IGNORECASE)
            ),
            None,
        ),
    )
    note_text = unit_note.lower() if isinstance(unit_note, str) else ""
    if "usd" in note_text and "million" in note_text:
        currency, primary_unit, memorandum_unit, primary_per_memorandum = "USD", "USD_millions", None, None
    elif ("rs" in note_text or "inr" in note_text) and "lakh" in note_text:
        currency, primary_unit, memorandum_unit, primary_per_memorandum = "INR", "INR_lakhs", "INR_crore", 100
    elif "recorded sales unit" in note_text:
        currency, primary_unit, memorandum_unit, primary_per_memorandum = "non_currency", "recorded_sales_units", None, None
    else:
        currency, primary_unit, memorandum_unit, primary_per_memorandum = None, None, None, None
    synthetic_allocated = "proportional allocation" in note_text or "derived monthly allocation" in note_text
    mixed_quality_monthly = "other lines: synthetic reconciled estimates" in note_text
    source_match = re.search(r"source:\s*(\S+)", unit_note, re.IGNORECASE) if isinstance(unit_note, str) else None
    return {
        "reportTitle": title,
        "fiscalPeriod": fiscal_period,
        "reportingBasis": "actuals" if isinstance(fiscal_period, str) and "actual" in fiscal_period.lower() else None,
        "currency": currency,
        "primaryUnit": primary_unit,
        "memorandumUnit": memorandum_unit,
        "primaryUnitsPerMemorandumUnit": primary_per_memorandum,
        "lakhsPerCrore": 100 if currency == "INR" else None,
        "historyObservationType": "synthetic_allocated" if synthetic_allocated else ("mixed_quality_monthly" if mixed_quality_monthly else "genuine_monthly"),
        "sourceDataFrequency": "annual" if synthetic_allocated else "monthly",
        "monthlyObservationsEligibleForForecasting": not synthetic_allocated,
        "forecastScope": "sales_only" if mixed_quality_monthly else "full_pnl",
        "sourceReference": source_match.group(1) if source_match else None,
        "sourceUnitNote": unit_note,
    }


def line_item_id(label: Optional[str], row_index: int, is_percentage: bool, is_memo: bool) -> str:
    """Generate unique, semantic IDs even when labels repeat or are missing."""
    if not label:
        return f"unlabelled_row_{row_index}"
    base = slugify(label.replace("%", ""))
    if is_memo:
        base = f"memo_{base}"
    suffix = "percent" if is_percentage else "amount"
    return f"{base}_{suffix}"


def create_pnl_view(sheet: Dict[str, Any], source_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Create the concise finance-focused view from the complete cell map."""
    columns = sheet["columns"]
    label_column = columns[0]["header"] or "Particulars"
    period_headers = [column["header"] for column in columns[1:] if column["header"]]
    annual_period = next((period for period in period_headers if "total" in period.lower()), period_headers[-1])
    monthly_periods = [period for period in period_headers if period != annual_period]

    metadata = pnl_metadata(sheet, source_rows)
    primary_unit = metadata.get("primaryUnit")
    memorandum_unit = metadata.get("memorandumUnit")
    observation_type = metadata.get("historyObservationType", "genuine_monthly")
    sales_only_scope = metadata.get("forecastScope") == "sales_only"
    line_items = []
    for row in source_rows:
        if row["rowIndex"] <= sheet["headerRowIndex"]:
            continue
        label = row["cells"][0]["value"]
        monthly_cells = [cell for cell in row["cells"][1:] if cell["header"] in monthly_periods]
        annual_cell = next((cell for cell in row["cells"][1:] if cell["header"] == annual_period), None)
        has_meaningful_values = any(
            cell["value"] not in (None, "") or cell["formula"] for cell in monthly_cells + ([annual_cell] if annual_cell else [])
        )
        if not isinstance(label, str) or not label.strip():
            if not has_meaningful_values:
                continue
            cleaned_label = None
            classification_status = "unresolved"
        else:
            cleaned_label = label.strip()
            classification_status = "classified"
        if cleaned_label and cleaned_label.lower().startswith("memo"):
            continue

        is_memo = pnl_section(row["rowIndex"]) == "Memorandum"
        is_percentage = bool(cleaned_label and "%" in cleaned_label)
        if is_memo and not memorandum_unit:
            continue
        if not is_percentage and not is_memo and not primary_unit:
            raise ValueError("Could not determine currency/unit from the source unit note")
        all_reported_zero = bool(monthly_cells) and all(
            isinstance(cell["value"], (int, float)) and not isinstance(cell["value"], bool) and float(cell["value"]) == 0.0 and not cell["formula"]
            for cell in monthly_cells
        )
        item_observation_type = observation_type
        forecast_eligible = True
        if sales_only_scope:
            forecast_eligible = cleaned_label == "Sales (Gross)"
            item_observation_type = "genuine_monthly" if forecast_eligible else "synthetic_estimate"
        item = {
            "id": line_item_id(cleaned_label, row["rowIndex"], is_percentage, is_memo),
            "label": cleaned_label,
            "section": pnl_section(row["rowIndex"]),
            "classificationStatus": classification_status,
            "lineItemType": "percentage" if is_percentage else "amount",
            "unit": "percent" if is_percentage else (memorandum_unit if is_memo else primary_unit),
            "observationType": item_observation_type,
            "forecastEligible": forecast_eligible,
            "disclosureStatus": "not_separately_disclosed" if item_observation_type == "synthetic_allocated" and all_reported_zero else "reported",
            "sourceExcelRow": row["rowIndex"],
            "inputStatusByPeriod": {cell["header"]: cell["valueOrigin"] for cell in monthly_cells},
            "allMonthlyInputsBlank": bool(monthly_cells) and all(
                cell["valueOrigin"] == "blank" for cell in monthly_cells
            ),
            "annualFormula": annual_cell["formula"] if annual_cell else None,
            "calculated": any(cell["formula"] for cell in monthly_cells + ([annual_cell] if annual_cell else [])),
        }
        if is_percentage:
            item["monthlyValues"] = {
                cell["header"]: normalise_number(cell["value"] * 100) if isinstance(cell["value"], (int, float)) else cell["value"]
                for cell in monthly_cells
            }
            item["annualValue"] = (
                normalise_number(annual_cell["value"] * 100)
                if annual_cell and isinstance(annual_cell["value"], (int, float))
                else (annual_cell["value"] if annual_cell else None)
            )
            item["rawRatioByPeriod"] = {cell["header"]: cell["value"] for cell in monthly_cells}
            item["annualRawRatio"] = annual_cell["value"] if annual_cell else None
        else:
            item["monthlyValues"] = {cell["header"]: cell["value"] for cell in monthly_cells}
            item["annualValue"] = annual_cell["value"] if annual_cell else None
        line_items.append(item)

    sections = []
    for section_name in dict.fromkeys(item["section"] for item in line_items):
        sections.append(
            {
                "name": section_name,
                "lineItems": [item for item in line_items if item["section"] == section_name],
            }
        )

    key_metrics = ("Sales (Gross)", "Total Sales", "Gross Margin", "Contribution Margin 1 (CM1)", "Contribution Margin 2 (CM2)", "Contribution Margin 3 (CM3)", "EBITDA", "Profit Before Tax (PBT)")
    by_label = {
        item["label"]: item
        for item in line_items
        if item["section"] != "Memorandum" and item["lineItemType"] == "amount"
    }
    summary = {
        slugify(label): {
            "label": label,
            "annualValue": by_label[label]["annualValue"],
            "unit": by_label[label]["unit"],
            "sourceExcelRow": by_label[label]["sourceExcelRow"],
        }
        for label in key_metrics
        if label in by_label
    }

    return {
        "statementType": "profit_and_loss",
        "metadata": metadata,
        "labelColumn": label_column,
        "unit": primary_unit,
        "monthlyPeriods": monthly_periods,
        "annualPeriod": annual_period,
        "keyMetrics": summary,
        "sections": sections,
    }


def convert(input_path: Path, output_path: Path) -> Dict[str, Any]:
    with zipfile.ZipFile(input_path) as book:
        shared_strings = parse_shared_strings(book)
        date_styles = parse_date_styles(book)
        output_sheets = []

        for sheet_index, (sheet_name, sheet_path) in enumerate(workbook_sheets(book), start=1):
            sheet = ET.fromstring(book.read(sheet_path))
            start_row, start_column, end_row, end_column = used_bounds(sheet)
            cell_values: Dict[Tuple[int, int], Tuple[Any, Optional[str]]] = {}
            shared_formula_masters: Dict[str, Tuple[str, str]] = {}
            for cell in sheet.findall(".//x:c", NS):
                formula_node = cell.find("x:f", NS)
                if (
                    formula_node is not None
                    and formula_node.attrib.get("t") == "shared"
                    and formula_node.attrib.get("si")
                    and text_content(formula_node)
                ):
                    shared_formula_masters[formula_node.attrib["si"]] = (
                        cell.attrib["r"],
                        text_content(formula_node),
                    )
            for cell in sheet.findall(".//x:c", NS):
                match = CELL_REF.match(cell.attrib.get("r", ""))
                if not match:
                    continue
                letter, row = match.groups()
                formula_node = cell.find("x:f", NS)
                resolved_formula = None
                if (
                    formula_node is not None
                    and formula_node.attrib.get("t") == "shared"
                    and not text_content(formula_node)
                ):
                    master = shared_formula_masters.get(formula_node.attrib.get("si", ""))
                    if master:
                        resolved_formula = translate_shared_formula(master[1], master[0], cell.attrib["r"])
                cell_values[(int(row), column_index(letter))] = read_cell(
                    cell, shared_strings, date_styles, resolved_formula
                )

            calculated_values: Dict[Tuple[int, int], Any] = {}
            for row in range(start_row, end_row + 1):
                for column in range(start_column, end_column + 1):
                    formula_value(cell_values, row, column, calculated_values, set())

            matrix = [
                [calculated_values.get((row, column)) for column in range(start_column, end_column + 1)]
                for row in range(start_row, end_row + 1)
            ]
            header_offset = find_header_row(matrix)
            headers = matrix[header_offset]
            columns = [
                {
                    "columnIndex": column,
                    "columnLetter": column_letter(column),
                    "header": headers[column - start_column],
                }
                for column in range(start_column, end_column + 1)
            ]
            rows = []
            for row in range(start_row, end_row + 1):
                cells = []
                for column in range(start_column, end_column + 1):
                    cached_value, formula = cell_values.get((row, column), (None, None))
                    value = normalise_number(calculated_values.get((row, column)))
                    if formula:
                        value_origin = "formula_calculated"
                    elif cached_value is None or cached_value == "":
                        value_origin = "blank"
                    elif cached_value == 0:
                        value_origin = "reported_zero"
                    else:
                        value_origin = "reported_value"
                    cells.append(
                        {
                            "columnIndex": column,
                            "columnLetter": column_letter(column),
                            "header": headers[column - start_column],
                            "value": value,
                            "formula": formula,
                            "cachedValue": normalise_number(cached_value),
                            "valueOrigin": value_origin,
                        }
                    )
                rows.append({"rowIndex": row, "cells": cells})

            merged_ranges = [item.attrib["ref"] for item in sheet.findall("x:mergeCells/x:mergeCell", NS)]
            output_sheets.append(
                {
                    "sheetIndex": sheet_index,
                    "sheetName": sheet_name,
                    "usedRange": {
                        "startRow": start_row,
                        "startColumn": start_column,
                        "endRow": end_row,
                        "endColumn": end_column,
                    },
                    "headerRowIndex": start_row + header_offset,
                    "mergedRanges": merged_ranges,
                    "columns": columns,
                    "rows": rows,
                }
            )

    primary_pnl_sheet = next(
        (sheet for sheet in output_sheets if "p&l" in sheet["sheetName"].lower()),
        output_sheets[0] if output_sheets else None,
    )
    result = {
        "sourceFile": input_path.name,
        "exportedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sheetCount": len(output_sheets),
        "financialStatements": {
            "profitAndLoss": create_pnl_view(primary_pnl_sheet, primary_pnl_sheet["rows"])
            if primary_pnl_sheet
            else None
        },
        "workbookMap": {
            "description": "Complete Excel coordinate map retained for traceability.",
            "sheets": output_sheets,
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert the fixed MIS P&L workbook into finance-ready, auditable JSON."
    )
    parser.add_argument("input_file", type=Path, help="Path to an MIS .xlsx workbook")
    parser.add_argument(
        "-o", "--output", type=Path, help="Destination JSON file (default: beside the input workbook)"
    )
    args = parser.parse_args()

    input_path = args.input_file.expanduser().resolve()
    if not input_path.is_file():
        parser.error(f"Input file was not found: {input_path}")
    if input_path.suffix.lower() != ".xlsx":
        parser.error("Input file must be an .xlsx workbook")
    output_path = (args.output or input_path.with_suffix(".json")).expanduser().resolve()

    try:
        result = convert(input_path, output_path)
    except (ET.ParseError, KeyError, zipfile.BadZipFile) as error:
        print(f"Could not read the workbook: {error}", file=sys.stderr)
        return 1

    print(f"Created {output_path}")
    for sheet in result["workbookMap"]["sheets"]:
        print(f"  - {sheet['sheetName']}: {len(sheet['rows'])} rows × {len(sheet['columns'])} columns")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
