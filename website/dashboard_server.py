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
from urllib.parse import urlparse
from uuid import uuid4
from xml.etree import ElementTree as ET


WEBSITE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = WEBSITE_DIR.parent
OUTLINE_DIR = PROJECT_DIR / "outline"
PARSER_TEMPLATE = PROJECT_DIR / "parser" / "input" / "MIS_Filled_Sample.xlsx"
DATA_DIR = WEBSITE_DIR / "data"
MAX_REQUEST_BYTES = 50 * 1024 * 1024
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
        }
        self._json(HTTPStatus.CREATED, {
            "run_id": run_id,
            "record_id": record["id"],
            "download_url": "/api/runs/{}/download".format(run_id),
            "workbook_url": "/api/runs/{}/workbook".format(run_id),
            "forecast_insights": record["intake"]["forecast_insights"],
            "coverage": record["intake"]["model_output_import"]["coverage"],
            "forecast_configuration": record["intake"]["sections"]["forecast_and_scenarios"],
        })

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
