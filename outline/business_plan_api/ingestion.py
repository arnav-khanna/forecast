"""Ingest every populated cell from a forecast XLSX into an API intake."""

import hashlib
import json
import re
import zipfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from .mapping import build_forecast_inputs
from .semantic import build_forecast_insights
from .schemas import intake_template
from .store import IntakeStore
from .validation import validate_intake


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"x": MAIN_NS, "r": REL_NS, "pr": PACKAGE_REL_NS}
PERIOD = re.compile(r"^\d{4}-\d{2}$")
MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}


def ingest_workbook(path: Path, *, entity_id: Optional[str] = None, legal_name: Optional[str] = None, company_details: Optional[Mapping[str, Any]] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Build a validated intake and cell-by-cell coverage report from one XLSX."""
    path = Path(path)
    workbook = extract_workbook(path)
    values = _cell_values(workbook)
    title = str(values.get("Summary!A1", ""))
    detected_entity = title.split("—", 1)[-1].strip() if "—" in title else path.stem
    entity_id = entity_id or detected_entity
    unit_text = " ".join(str(value) for key, value in values.items() if key.startswith("Summary!") and "Unit:" in str(value))
    currency, unit = _unit_metadata(unit_text)
    fiscal_month = _fiscal_start(values)
    periods = sorted({str(value) for key, value in values.items() if key.startswith("Forecast!") and PERIOD.match(str(value))})
    intake = intake_template()
    intake["company"].update({
        "entity_id": entity_id,
        "legal_name": legal_name or detected_entity,
        "reporting_currency": currency,
        "reporting_unit": unit,
        "fiscal_year_start_month": fiscal_month,
        "as_of_date": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat(),
    })
    _merge_company_details(intake, company_details)
    if entity_id:
        intake["company"]["entity_id"] = entity_id
    if legal_name:
        intake["company"]["legal_name"] = legal_name
    insights, insight_mappings, insight_cells = build_forecast_insights(workbook, intake["company"]["reporting_currency"], intake["company"]["reporting_unit"])
    _apply_business_mappings(intake, insights, min(60, len(periods) or 12))
    mappings = [
        {"source": "Summary!A1", "destination": "company.entity_id", "reason": "Forecast workbook title identifies the entity."},
        {"source": "Summary!A2", "destination": "company.reporting_currency/reporting_unit", "reason": "Summary unit disclosure."},
        {"source": "Summary!B18", "destination": "company.fiscal_year_start_month", "reason": "Summary fiscal-calendar disclosure."},
        {"source": "Forecast!period headers", "destination": "sections.forecast_and_scenarios.forecast_horizon_months", "reason": "Unique monthly forecast headers."},
    ] + insight_mappings + [
        {"source": "Summary!A11:G13", "destination": "sections.forecast_and_scenarios.base_case/conservative_case/aggressive_case", "reason": "Explicit labelled scenario metrics."},
        {"source": "Summary!B12:C12", "destination": "sections.financial_performance.key_financial_metrics", "reason": "Labelled base Sales and growth are used to calculate the trailing actual Sales comparison basis."},
    ]
    cells = [cell for sheet in workbook["sheets"] for cell in sheet["cells"]]
    baseline_cells = {"Summary!A1", "Summary!A2", "Summary!B18"}
    baseline_cells.update("Forecast!{}".format(cell["address"]) for sheet in workbook["sheets"] if sheet["name"] == "Forecast" for cell in sheet["cells"] if cell["address"].endswith("3") and PERIOD.match(str(cell["value"])))
    semantic_cells = baseline_cells | insight_cells
    import_block = {
        "source_workbook": workbook["source_workbook"],
        "sheets": workbook["sheets"],
        "coverage": {
            "source_parameter_count": len(cells), "sent_parameter_count": len(cells),
            "semantically_mapped_count": len(mappings), "not_sent_parameter_count": 0,
        },
        "semantic_mappings": mappings,
        "not_sent": [],
    }
    intake["model_output_import"] = import_block
    intake["forecast_insights"] = insights
    validated = validate_intake(intake)
    report = {
        "source_workbook": workbook["source_workbook"],
        "coverage": import_block["coverage"],
        "sent": [
            {"source": "{}!{}".format(sheet["name"], cell["address"]),
             "status": "sent_and_semantically_mapped" if "{}!{}".format(sheet["name"], cell["address"]) in semantic_cells else "sent_raw_archive",
             "destination": _destination_for_cell("{}!{}".format(sheet["name"], cell["address"]), semantic_cells)}
            for sheet in workbook["sheets"] for cell in sheet["cells"]
        ],
        "not_sent": [],
        "semantic_mappings": mappings,
    }
    return validated, report


def _merge_company_details(intake: Dict[str, Any], company_details: Optional[Mapping[str, Any]]) -> None:
    """Merge an optional partial business-plan intake without accepting imports."""
    if company_details is None:
        return
    if not isinstance(company_details, Mapping):
        raise ValueError("Company details must be a JSON object")
    allowed = {"company", "sections", "sources", "submission_notes"}
    unexpected = set(company_details) - allowed
    if unexpected:
        raise ValueError("Company details may only contain: {}".format(", ".join(sorted(allowed))))
    for key, value in company_details.items():
        if key in {"company", "sections"}:
            if not isinstance(value, Mapping):
                raise ValueError("Company details '{}' must be an object".format(key))
            _deep_merge(intake[key], value)
        else:
            intake[key] = deepcopy(value)


def _deep_merge(destination: Dict[str, Any], source: Mapping[str, Any]) -> None:
    for key, value in source.items():
        if isinstance(value, Mapping) and isinstance(destination.get(key), dict):
            _deep_merge(destination[key], value)
        else:
            destination[key] = deepcopy(value)


def _apply_business_mappings(intake: Dict[str, Any], insights: Mapping[str, Any], horizon: int) -> None:
    """Map only labelled, decision-relevant output metrics into plan sections."""
    scenarios = {item["scenario"].lower(): item for item in insights.get("next_12_month_scenarios", [])}
    forecast = intake["sections"]["forecast_and_scenarios"]
    forecast.update({"forecast_horizon_months": horizon, "forecast_frequency": "monthly", "approval_status": "draft"})
    for name, destination in (("base", "base_case"), ("conservative", "conservative_case"), ("aggressive", "aggressive_case")):
        source = scenarios.get(name)
        if source is None:
            continue
        case = forecast.setdefault(destination, {})
        if source.get("growth_vs_trailing_actual") is not None:
            case["annual_revenue_growth_rate"] = source["growth_vs_trailing_actual"]
        if source.get("gross_margin_percent") is not None:
            case["gross_margin_percent"] = source["gross_margin_percent"]
    base = scenarios.get("base")
    if base is not None:
        financials = intake["sections"]["financial_performance"]
        metrics = financials.setdefault("key_financial_metrics", [])
        metrics.extend([
            {"name": "Trailing 12-month Sales (Gross)", "value": _trailing_sales(insights), "unit": "{}_{}".format(intake["company"]["reporting_currency"], intake["company"]["reporting_unit"]), "period": "trailing_12_months"},
            {"name": "Next 12-month Base Sales (Gross)", "value": base["sales_gross"]["amount"], "unit": "{}_{}".format(intake["company"]["reporting_currency"], intake["company"]["reporting_unit"]), "period": "next_12_months"},
            {"name": "Next 12-month Base EBITDA", "value": base["ebitda"]["amount"], "unit": "{}_{}".format(intake["company"]["reporting_currency"], intake["company"]["reporting_unit"]), "period": "next_12_months"},
        ])


def _trailing_sales(insights: Mapping[str, Any]) -> float:
    base = next((item for item in insights.get("next_12_month_scenarios", []) if item.get("scenario", "").lower() == "base"), None)
    if base is None:
        return 0.0
    growth = base.get("growth_vs_trailing_actual")
    sales = (base.get("sales_gross") or {}).get("amount")
    if isinstance(growth, (int, float)) and isinstance(sales, (int, float)) and growth > -1:
        return float(sales) / (1 + float(growth))
    return 0.0


def _destination_for_cell(source: str, semantic_cells: set) -> str:
    return "forecast_insights / mapped business-plan fields" if source in semantic_cells else "model_output_import.sheets"


def extract_workbook(path: Path) -> Dict[str, Any]:
    """Extract every populated XLSX cell without external spreadsheet packages."""
    raw = path.read_bytes()
    with zipfile.ZipFile(path) as book:
        shared = _shared_strings(book)
        relationships = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        targets = {node.attrib["Id"]: "xl/" + node.attrib["Target"].lstrip("/").replace("xl/", "") for node in relationships.findall("pr:Relationship", NS)}
        root = ET.fromstring(book.read("xl/workbook.xml"))
        sheets = []
        for sheet in root.findall("x:sheets/x:sheet", NS):
            target = targets[sheet.attrib["{%s}id" % REL_NS]]
            cells = _sheet_cells(book.read(target), shared)
            sheets.append({"name": sheet.attrib["name"], "used_range": _used_range(cells), "cells": cells})
    return {"source_workbook": {"file_name": path.name, "sha256": hashlib.sha256(raw).hexdigest(), "size_bytes": len(raw), "imported_at": _timestamp()}, "sheets": sheets}


def submit_to_api(api_url: str, intake: Mapping[str, Any]) -> Dict[str, Any]:
    payload = json.dumps(intake).encode("utf-8")
    request = Request(api_url.rstrip("/") + "/v1/intakes", data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def save_direct(data_dir: Path, intake: Mapping[str, Any]) -> Dict[str, Any]:
    return IntakeStore(data_dir).create(intake, build_forecast_inputs(intake))


def _shared_strings(book: zipfile.ZipFile) -> List[str]:
    if "xl/sharedStrings.xml" not in book.namelist():
        return []
    root = ET.fromstring(book.read("xl/sharedStrings.xml"))
    return ["".join(item.itertext()) for item in root.findall("x:si", NS)]


def _sheet_cells(payload: bytes, shared: List[str]) -> List[Dict[str, Any]]:
    cells = []
    root = ET.fromstring(payload)
    for cell in root.findall(".//x:c", NS):
        formula = cell.findtext("x:f", default=None, namespaces=NS)
        value_node = cell.find("x:v", NS)
        inline = cell.find("x:is", NS)
        if value_node is None and formula is None and inline is None:
            continue
        raw = value_node.text if value_node is not None else ("".join(inline.itertext()) if inline is not None else None)
        value = _value(raw, cell.attrib.get("t"), shared)
        entry = {"address": cell.attrib["r"], "value": value, "value_type": _value_type(value)}
        if formula is not None:
            entry["formula"] = "=" + formula
        cells.append(entry)
    return cells


def _value(raw: Optional[str], type_name: Optional[str], shared: List[str]) -> Any:
    if raw is None:
        return None
    if type_name == "s":
        return shared[int(raw)]
    if type_name == "b":
        return raw == "1"
    if type_name in ("str", "inlineStr", "e"):
        return raw
    try:
        number = float(raw)
        return int(number) if number.is_integer() else number
    except ValueError:
        return raw


def _value_type(value: Any) -> str:
    return "boolean" if isinstance(value, bool) else ("number" if isinstance(value, (int, float)) else ("null" if value is None else "string"))


def _used_range(cells: List[Mapping[str, Any]]) -> str:
    if not cells:
        return ""
    return "{}:{}".format(cells[0]["address"], cells[-1]["address"])


def _cell_values(workbook: Mapping[str, Any]) -> Dict[str, Any]:
    return {"{}!{}".format(sheet["name"], cell["address"]): cell["value"] for sheet in workbook["sheets"] for cell in sheet["cells"]}


def _unit_metadata(text: str) -> Tuple[str, str]:
    match = re.search(r"Unit:\s*([A-Z]{3})\s+([A-Za-z]+)", text)
    return (match.group(1), match.group(2).lower()) if match else ("INR", "lakhs")


def _fiscal_start(values: Mapping[str, Any]) -> int:
    for key, value in values.items():
        if key.startswith("Summary!") and str(value) in {"Jan–Dec", "Feb–Jan", "Mar–Feb", "Apr–Mar", "May–Apr", "Jun–May", "Jul–Jun", "Aug–Jul", "Sep–Aug", "Oct–Sep", "Nov–Oct", "Dec–Nov"}:
            return MONTHS[str(value)[:3]]
    return 4


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
