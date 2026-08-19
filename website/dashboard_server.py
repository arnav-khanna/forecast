"""Local API for the Forecast Studio dashboard.

The browser sends source workbooks only to this local process. The process uses
the existing parser, forecast engine, and Business Plan API pipeline; it does
not upload financial files to a third-party service.
"""

import base64
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from copy import deepcopy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from uuid import uuid4
from xml.etree import ElementTree as ET


WEBSITE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = WEBSITE_DIR.parent
OUTLINE_DIR = PROJECT_DIR / "outline"
PARSER_TEMPLATE = PROJECT_DIR / "parser" / "input" / "MIS_Filled_Sample.xlsx"
DATA_DIR = WEBSITE_DIR / "data"
MAX_REQUEST_BYTES = 50 * 1024 * 1024
MAX_AI_RESPONSE_BYTES = 2 * 1024 * 1024
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3-flash-preview")
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"x": MAIN_NS, "r": REL_NS, "pr": PACKAGE_REL_NS}
CELL = re.compile(r"^([A-Z]+)([0-9]+)$")
NUMBER = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?$")

sys.path.insert(0, str(OUTLINE_DIR))
from business_plan_api.ingestion import extract_workbook  # noqa: E402
from business_plan_api.pipeline import run_pipeline  # noqa: E402
from business_plan_api.schemas import intake_schema  # noqa: E402


class DashboardState:
    """Ephemeral local session metadata; workbook files live below data/ only."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.sessions: Dict[str, List[Path]] = {}
        self.runs: Dict[str, Dict[str, Any]] = {}
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def save_uploads(self, files: Iterable[Mapping[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
        session_id = str(uuid4())
        directory = self.data_dir / "uploads" / session_id
        directory.mkdir(parents=True, exist_ok=False)
        saved = []
        for index, item in enumerate(files):
            name = _safe_filename(str(item.get("name", "")))
            if not name.lower().endswith(".xlsx"):
                raise ValueError("Only .xlsx workbooks are supported")
            raw = base64.b64decode(str(item.get("content_base64", "")), validate=True)
            if not raw:
                raise ValueError("Uploaded workbook is empty")
            path = directory / "{:02d}_{}".format(index + 1, name)
            path.write_bytes(raw)
            saved.append(path)
        if not saved:
            raise ValueError("Upload at least one .xlsx workbook")
        self.sessions[session_id] = saved
        return session_id, [_workbook_view(path) for path in saved]


def create_server(host: str = "127.0.0.1", port: int = 8090, data_dir: Path = DATA_DIR) -> ThreadingHTTPServer:
    state = DashboardState(data_dir)

    class Handler(DashboardHandler):
        dashboard_state = state

    return ThreadingHTTPServer((host, port), Handler)


class DashboardHandler(BaseHTTPRequestHandler):
    dashboard_state: DashboardState
    server_version = "ForecastStudio/0.1"

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/health":
            self._json(HTTPStatus.OK, {"status": "ok", "template_available": PARSER_TEMPLATE.is_file()})
        elif path == "/api/schema":
            self._json(HTTPStatus.OK, intake_schema())
        elif path == "/api/ai-status":
            self._json(HTTPStatus.OK, {
                "available": bool(os.environ.get("GEMINI_API_KEY")),
                "provider": "Gemini",
                "model": GEMINI_MODEL,
                "data_policy": "Forecast review and submitted company context are sent only when Generate AI business plan is selected.",
            })
        elif path == "/api/template":
            self._download(PARSER_TEMPLATE, "MIS_Filled_Sample.xlsx")
        elif path.startswith("/api/runs/") and path.endswith("/workbook"):
            run = self.dashboard_state.runs.get(path.split("/")[3])
            if run is None:
                self._not_found()
            else:
                self._json(HTTPStatus.OK, _workbook_view(run["forecast_workbook"]))
        elif path.startswith("/api/runs/") and path.endswith("/download"):
            run = self.dashboard_state.runs.get(path.split("/")[3])
            if run is None:
                self._not_found()
            else:
                self._download(run["forecast_workbook"], "forecast_{}.xlsx".format(run["entity_id"]))
        else:
            self._not_found()

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        payload = self._read_json()
        if payload is None:
            return
        try:
            if path == "/api/workbooks":
                session_id, workbooks = self.dashboard_state.save_uploads(payload.get("files", []))
                self._json(HTTPStatus.CREATED, {"session_id": session_id, "workbooks": workbooks})
            elif path == "/api/run":
                self._run(payload)
            elif path.startswith("/api/runs/") and path.endswith("/ai-business-plan"):
                self._generate_ai_business_plan(path, payload)
            else:
                self._not_found()
        except (ValueError, KeyError, RuntimeError, OSError, base64.binascii.Error) as error:
            self._json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(error)})

    def _run(self, payload: Mapping[str, Any]) -> None:
        session_id = str(payload.get("session_id", ""))
        files = self.dashboard_state.sessions.get(session_id)
        if not files:
            raise ValueError("Upload workbooks again; the local upload session was not found")
        company_name = str(payload.get("company_name", "")).strip()
        if not company_name:
            raise ValueError("Company name is required")
        horizon = payload.get("horizon")
        if not isinstance(horizon, int) or not 12 <= horizon <= 36:
            raise ValueError("Select a forecast horizon from 12 to 36 months")
        patches = payload.get("patches", [])
        if not isinstance(patches, list):
            raise ValueError("Workbook edits must be a list")
        source_dir = self.dashboard_state.data_dir / "prepared" / str(uuid4())
        source_dir.mkdir(parents=True, exist_ok=False)
        prepared = []
        for original in files:
            destination = source_dir / original.name.split("_", 1)[-1]
            _patch_workbook(original, destination, [patch for patch in patches if patch.get("file") == original.name])
            prepared.append(destination)
        details = payload.get("company_details") or {}
        if not isinstance(details, dict):
            raise ValueError("Business-plan details must be an object")
        result = run_pipeline(
            prepared, company_name=company_name, entity_id=_optional_text(payload.get("entity_id")), horizon=horizon,
            company_details=details, output_dir=self.dashboard_state.data_dir / "runs", evidence_first=bool(payload.get("evidence_first", False)),
        )
        run_id = str(uuid4())
        record = result["record"]
        self.dashboard_state.runs[run_id] = {
            "forecast_workbook": result["forecast_workbook"], "entity_id": record["intake"]["company"]["entity_id"],
            "company_name": company_name,
            "company_details": details,
            "horizon": horizon,
            "forecast_insights": record["intake"]["forecast_insights"],
        }
        data_review = build_data_review(record["intake"]["forecast_insights"])
        self._json(HTTPStatus.CREATED, {
            "run_id": run_id,
            "record_id": record["id"],
            "download_url": "/api/runs/{}/download".format(run_id),
            "workbook_url": "/api/runs/{}/workbook".format(run_id),
            "forecast_insights": record["intake"]["forecast_insights"],
            "coverage": record["intake"]["model_output_import"]["coverage"],
            "forecast_configuration": record["intake"]["sections"]["forecast_and_scenarios"],
            "data_review": data_review,
        })

    def _generate_ai_business_plan(self, path: str, payload: Mapping[str, Any]) -> None:
        run_id = path.split("/")[3]
        run = self.dashboard_state.runs.get(run_id)
        if run is None:
            self._not_found()
            return
        if payload.get("confirm_data_sharing") is not True:
            raise ValueError("Confirm that the forecast review and business context may be sent to Gemini before generating the AI business plan")
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise ValueError("Gemini is not configured. Set GEMINI_API_KEY in the terminal that starts dashboard_server.py, then restart it.")
        data_review = build_data_review(run["forecast_insights"])
        plan = generate_gemini_business_plan(
            api_key=api_key,
            company_name=run["company_name"],
            company_details=run["company_details"],
            forecast_review=data_review,
            horizon=run["horizon"],
        )
        run["ai_business_plan"] = plan
        self._json(HTTPStatus.OK, {"provider": "Gemini", "model": GEMINI_MODEL, "business_plan": plan})

    def _read_json(self) -> Any:
        if "application/json" not in self.headers.get("Content-Type", "").lower():
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/json"})
            return None
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length"})
            return None
        if not 0 < length <= MAX_REQUEST_BYTES:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Request body must be between 1 and {} bytes".format(MAX_REQUEST_BYTES)})
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "Malformed JSON body"})
            return None

    def _download(self, path: Path, name: str) -> None:
        if not path.is_file():
            self._not_found()
            return
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.send_header("Content-Disposition", 'attachment; filename="{}"'.format(name))
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: HTTPStatus, payload: Mapping[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _cors(self) -> None:
        # The dashboard may be opened using either common local address. Echo
        # only an approved origin so arbitrary web pages cannot use this API.
        origin = self.headers.get("Origin")
        allowed_origins = {
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        }
        if origin in allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors()
        self.end_headers()

    def _not_found(self) -> None:
        self._json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    def log_message(self, format: str, *args: Any) -> None:
        super().log_message(format, *args)


def _workbook_view(path: Path) -> Dict[str, Any]:
    workbook = extract_workbook(path)
    return {"file_name": path.name, "sheets": [_sheet_view(sheet) for sheet in workbook["sheets"]]}


def _sheet_view(sheet: Mapping[str, Any]) -> Dict[str, Any]:
    cells = {cell["address"]: {"value": cell.get("value"), "formula": cell.get("formula")} for cell in sheet["cells"]}
    return {"name": sheet["name"], "used_range": sheet["used_range"], "cells": cells}


def _patch_workbook(source: Path, destination: Path, patches: List[Mapping[str, Any]]) -> None:
    """Copy an XLSX, applying explicit browser edits while retaining styles/other sheets."""
    grouped: Dict[str, List[Mapping[str, Any]]] = {}
    for patch in patches:
        sheet = str(patch.get("sheet", ""))
        cell = str(patch.get("cell", "")).upper()
        if not sheet or not CELL.match(cell):
            raise ValueError("Each workbook edit requires a sheet and A1-style cell address")
        grouped.setdefault(sheet, []).append({"cell": cell, "value": patch.get("value")})
    with zipfile.ZipFile(source) as source_zip:
        relationships = ET.fromstring(source_zip.read("xl/_rels/workbook.xml.rels"))
        targets = {item.attrib["Id"]: "xl/" + item.attrib["Target"].lstrip("/").replace("xl/", "") for item in relationships.findall("pr:Relationship", NS)}
        workbook = ET.fromstring(source_zip.read("xl/workbook.xml"))
        sheet_paths = {item.attrib["name"]: targets[item.attrib["{%s}id" % REL_NS]] for item in workbook.findall("x:sheets/x:sheet", NS)}
        unknown = set(grouped) - set(sheet_paths)
        if unknown:
            raise ValueError("Unknown worksheet(s): {}".format(", ".join(sorted(unknown))))
        updated = {}
        for sheet_name, edits in grouped.items():
            root = ET.fromstring(source_zip.read(sheet_paths[sheet_name]))
            for edit in edits:
                _set_cell(root, edit["cell"], edit["value"])
            updated[sheet_paths[sheet_name]] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as destination_zip:
            for info in source_zip.infolist():
                destination_zip.writestr(info, updated.get(info.filename, source_zip.read(info.filename)))


def _set_cell(root: ET.Element, address: str, value: Any) -> None:
    match = CELL.match(address)
    assert match is not None
    row_number = match.group(2)
    sheet_data = root.find("x:sheetData", NS)
    if sheet_data is None:
        sheet_data = ET.SubElement(root, "{%s}sheetData" % MAIN_NS)
    row = next((item for item in sheet_data.findall("x:row", NS) if item.attrib.get("r") == row_number), None)
    if row is None:
        row = ET.SubElement(sheet_data, "{%s}row" % MAIN_NS, {"r": row_number})
    cell = next((item for item in row.findall("x:c", NS) if item.attrib.get("r") == address), None)
    if cell is None:
        cell = ET.SubElement(row, "{%s}c" % MAIN_NS, {"r": address})
    for child in list(cell):
        cell.remove(child)
    if value is None or value == "":
        cell.attrib.pop("t", None)
        return
    text = str(value)
    if text.startswith("="):
        cell.attrib.pop("t", None)
        ET.SubElement(cell, "{%s}f" % MAIN_NS).text = text[1:]
    elif text.lower() in {"true", "false"}:
        cell.attrib["t"] = "b"
        ET.SubElement(cell, "{%s}v" % MAIN_NS).text = "1" if text.lower() == "true" else "0"
    elif NUMBER.match(text):
        cell.attrib.pop("t", None)
        ET.SubElement(cell, "{%s}v" % MAIN_NS).text = text
    else:
        cell.attrib["t"] = "inlineStr"
        inline = ET.SubElement(cell, "{%s}is" % MAIN_NS)
        ET.SubElement(inline, "{%s}t" % MAIN_NS).text = text


def _safe_filename(value: str) -> str:
    name = os.path.basename(value).replace("\x00", "")
    if not name or name in {".", ".."}:
        raise ValueError("Invalid workbook filename")
    return name


def _optional_text(value: Any) -> Any:
    text = str(value or "").strip()
    return text or None


REVIEW_METRICS = (
    ("sales_gross_amount", "Sales", "amount"),
    ("gross_margin_percent", "Gross margin", "margin"),
    ("cm1_percent", "Contribution margin 1 (CM1)", "margin"),
    ("cm2_percent", "Contribution margin 2 (CM2)", "margin"),
    ("cm3_percent", "Contribution margin 3 (CM3)", "margin"),
    ("ebitda_margin_percent", "EBITDA margin", "margin"),
    ("pbt_percent", "PBT margin", "margin"),
)


def build_data_review(insights: Mapping[str, Any]) -> Dict[str, Any]:
    """Create a transparent review layer from labelled forecast-insight rows.

    The values are not an AI interpretation. They are calculated locally from
    the existing, labelled base-case forecast rows and are safe to show even
    when no optional Gemini key is configured.
    """
    lines = {
        str(line.get("line_item_id")): line
        for line in insights.get("base_case_line_items", [])
        if isinstance(line, Mapping) and line.get("line_item_id")
    }
    sales = lines.get("sales_gross_amount") or lines.get("total_sales_amount")
    unit = str((sales or {}).get("unit") or "reporting units")
    metrics: List[Dict[str, Any]] = []
    margin_charts: List[Dict[str, Any]] = []
    for identifier, label, kind in REVIEW_METRICS:
        line = lines.get(identifier)
        if not line:
            continue
        annual = _review_series(line.get("fiscal_year_totals"), ratio=kind == "margin")
        monthly = _review_series(line.get("monthly_values"), ratio=kind == "margin")
        if not annual and not monthly:
            continue
        metrics.append({
            "id": identifier,
            "label": label,
            "kind": kind,
            "unit": "percent" if kind == "margin" else unit,
            "annual": annual,
            "monthly": monthly,
            "change": _review_change(annual or monthly, percent_points=kind == "margin"),
        })
        if kind == "margin":
            margin_charts.append({"id": identifier, "label": label, "annual": annual, "monthly": monthly})
    return {
        "methodology": "Local calculations from labelled Base-case forecast rows. Amount changes are percentage changes; margin changes are percentage-point changes.",
        "currency_unit": unit,
        "metrics": metrics,
        "margin_trends": margin_charts,
        "observations": _review_observations(metrics),
    }


def _review_series(values: Any, ratio: bool) -> List[Dict[str, Any]]:
    output = []
    for item in values if isinstance(values, list) else []:
        if not isinstance(item, Mapping) or not isinstance(item.get("value"), (int, float)):
            continue
        output.append({"period": str(item.get("period", "")), "value": round(float(item["value"]) * (100 if ratio else 1), 4)})
    return output


def _review_change(series: List[Mapping[str, Any]], percent_points: bool) -> Dict[str, Any]:
    if len(series) < 2:
        return {"available": False}
    previous, current = float(series[-2]["value"]), float(series[-1]["value"])
    if percent_points:
        change = current - previous
        return {"available": True, "type": "percentage_points", "value": round(change, 2), "direction": _direction(change), "from_period": series[-2]["period"], "to_period": series[-1]["period"]}
    if previous == 0:
        return {"available": False}
    change = (current / previous - 1) * 100
    return {"available": True, "type": "percent_change", "value": round(change, 2), "direction": _direction(change), "from_period": series[-2]["period"], "to_period": series[-1]["period"]}


def _direction(value: float) -> str:
    return "increase" if value > 0 else "decrease" if value < 0 else "flat"


def _review_observations(metrics: List[Mapping[str, Any]]) -> List[Dict[str, str]]:
    observations: List[Dict[str, str]] = []
    for metric in metrics:
        change = metric.get("change", {})
        if not isinstance(change, Mapping) or not change.get("available"):
            continue
        value = float(change["value"])
        unit = " percentage points" if change.get("type") == "percentage_points" else "%"
        observations.append({
            "metric": str(metric["label"]),
            "direction": str(change["direction"]),
            "text": "{} {} by {}{} from {} to {}.".format(metric["label"], change["direction"], abs(value), unit, change["from_period"], change["to_period"]),
        })
    return observations


AI_PLAN_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "executive_assessment": {"type": "string"},
        "forecast_explanation": {"type": "string"},
        "current_trajectory": {"type": "string"},
        "three_year_outlook": {"type": "array", "items": {"type": "object", "properties": {"period": {"type": "string"}, "outlook": {"type": "string"}, "revenue_direction": {"type": "string"}, "margin_direction": {"type": "string"}, "assumptions": {"type": "array", "items": {"type": "string"}}, "confidence": {"type": "string", "enum": ["low", "medium", "high"]}}, "required": ["period", "outlook", "revenue_direction", "margin_direction", "assumptions", "confidence"]}},
        "strengths": {"type": "array", "items": {"type": "object", "properties": {"headline": {"type": "string"}, "evidence": {"type": "string"}}, "required": ["headline", "evidence"]}},
        "red_flags": {"type": "array", "items": {"type": "object", "properties": {"headline": {"type": "string"}, "evidence": {"type": "string"}, "severity": {"type": "string", "enum": ["low", "medium", "high"]}}, "required": ["headline", "evidence", "severity"]}},
        "action_plan": {"type": "array", "items": {"type": "object", "properties": {"priority": {"type": "string", "enum": ["low", "medium", "high"]}, "timing": {"type": "string"}, "title": {"type": "string"}, "description": {"type": "string"}}, "required": ["priority", "timing", "title", "description"]}},
        "risk_register": {"type": "array", "items": {"type": "object", "properties": {"risk": {"type": "string"}, "level": {"type": "string", "enum": ["low", "medium", "high"]}, "mitigation": {"type": "string"}}, "required": ["risk", "level", "mitigation"]}},
        "targets_to_achieve": {"type": "array", "items": {"type": "object", "properties": {"target": {"type": "string"}, "measure": {"type": "string"}, "timeframe": {"type": "string"}, "rationale": {"type": "string"}}, "required": ["target", "measure", "timeframe", "rationale"]}},
        "limitations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["executive_assessment", "forecast_explanation", "current_trajectory", "three_year_outlook", "strengths", "red_flags", "action_plan", "risk_register", "targets_to_achieve", "limitations"],
}


def generate_gemini_business_plan(*, api_key: str, company_name: str, company_details: Mapping[str, Any], forecast_review: Mapping[str, Any], horizon: int) -> Dict[str, Any]:
    """Generate a structured, bounded management plan from review facts only."""
    prompt = """You are a cautious business-planning analyst. Use only the supplied facts. Do not invent competitors, customers, market data, operational facts, or financial values. State missing information as a limitation. Forecast values are estimates, not actual performance, investment advice, or a guarantee. Keep the action plan to at most five concrete actions. Build a three-period outlook: call periods beyond the supplied forecast horizon scenario outlooks, not model forecasts. Every strength and red flag must cite an exact supplied figure or explicitly supplied business-context fact.\n\nINPUT:\n{}""".format(json.dumps({
        "company_name": company_name,
        "forecast_horizon_months": horizon,
        "company_context": company_details,
        "local_forecast_review": forecast_review,
    }, ensure_ascii=False, separators=(",", ":")))
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json", "responseJsonSchema": AI_PLAN_SCHEMA},
    }
    request = Request(
        GEMINI_ENDPOINT.format(GEMINI_MODEL), data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
    )
    try:
        with urlopen(request, timeout=60) as response:
            raw = response.read(MAX_AI_RESPONSE_BYTES + 1)
    except HTTPError as error:
        detail = error.read(8192).decode("utf-8", "replace")
        raise RuntimeError("Gemini request failed (HTTP {}): {}".format(error.code, _gemini_error_message(detail))) from error
    except URLError as error:
        raise RuntimeError("Could not reach Gemini: {}".format(error.reason)) from error
    if len(raw) > MAX_AI_RESPONSE_BYTES:
        raise RuntimeError("Gemini response was too large")
    try:
        response = json.loads(raw.decode("utf-8"))
        text = response["candidates"][0]["content"]["parts"][0]["text"]
        plan = json.loads(text)
    except (KeyError, IndexError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError("Gemini returned an unreadable structured business plan") from error
    _validate_ai_plan(plan)
    return plan


def _gemini_error_message(detail: str) -> str:
    try:
        return str(json.loads(detail).get("error", {}).get("message") or "Request rejected")
    except json.JSONDecodeError:
        return "Request rejected"


def _validate_ai_plan(plan: Any) -> None:
    required = AI_PLAN_SCHEMA["required"]
    if not isinstance(plan, dict) or any(key not in plan for key in required):
        raise RuntimeError("Gemini returned a business plan with required sections missing")
    for key in ("three_year_outlook", "strengths", "red_flags", "action_plan", "risk_register", "targets_to_achieve", "limitations"):
        if not isinstance(plan.get(key), list):
            raise RuntimeError("Gemini returned an invalid {} section".format(key))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run the local Forecast Studio processing API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    server = create_server(args.host, args.port, args.data_dir)
    print("Forecast Studio processing API listening on http://{}:{}".format(args.host, args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
