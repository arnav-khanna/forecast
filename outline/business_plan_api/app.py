"""HTTP API for collection and retrieval of validated business-plan intakes."""

import json
from copy import deepcopy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Tuple
from urllib.parse import urlparse

from .mapping import build_forecast_inputs
from .schemas import SECTIONS, intake_schema, intake_template
from .store import IntakeStore
from .validation import ValidationError, validate_intake, validate_section


MAX_REQUEST_BYTES = 50 * 1024 * 1024


def create_server(host: str, port: int, data_dir: Path) -> ThreadingHTTPServer:
    """Create a configured HTTP server without starting it."""
    store = IntakeStore(data_dir)

    class RequestHandler(ApiHandler):
        intake_store = store

    return ThreadingHTTPServer((host, port), RequestHandler)


class ApiHandler(BaseHTTPRequestHandler):
    """Small JSON-only REST handler. Authentication is intentionally external."""

    intake_store: IntakeStore
    server_version = "BusinessPlanAPI/0.1"

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            self._reply(HTTPStatus.OK, {"status": "ok"})
            return
        if path == "/v1/schema":
            self._reply(HTTPStatus.OK, intake_schema())
            return
        if path == "/v1/templates/intake":
            self._reply(HTTPStatus.OK, intake_template())
            return
        if path == "/v1/intakes":
            self._reply(HTTPStatus.OK, {"items": self.intake_store.list()})
            return
        record_id, action = self._record_route(path)
        if record_id is None:
            self._not_found()
            return
        try:
            record = self.intake_store.get(record_id)
        except ValueError as error:
            self._reply(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        if record is None:
            self._not_found()
            return
        if action is None:
            self._reply(HTTPStatus.OK, record)
        elif action == "forecast-inputs":
            self._reply(HTTPStatus.OK, record["forecast_inputs"])
        else:
            self._not_found()

    def do_POST(self) -> None:  # noqa: N802
        if urlparse(self.path).path != "/v1/intakes":
            self._not_found()
            return
        payload = self._read_json()
        if payload is None:
            return
        try:
            intake = validate_intake(payload)
            record = self.intake_store.create(intake, build_forecast_inputs(intake))
        except ValidationError as error:
            self._reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "Validation failed", "details": error.errors})
            return
        self._reply(HTTPStatus.CREATED, record, headers={"Location": "/v1/intakes/{}".format(record["id"])})

    def do_PUT(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        record_id, action = self._record_route(path)
        if record_id is None:
            self._not_found()
            return
        payload = self._read_json()
        if payload is None:
            return
        try:
            existing = self.intake_store.get(record_id)
        except ValueError as error:
            self._reply(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        if existing is None:
            self._not_found()
            return
        try:
            if action is None:
                intake = validate_intake(payload)
            elif action.startswith("sections/"):
                section_name = action.split("/", 1)[1]
                section = validate_section(section_name, payload)
                intake = deepcopy(existing["intake"])
                intake["sections"][section_name] = section
                validate_intake(intake)
            else:
                self._not_found()
                return
            record = self.intake_store.replace(record_id, intake, build_forecast_inputs(intake))
        except ValidationError as error:
            self._reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "Validation failed", "details": error.errors})
            return
        self._reply(HTTPStatus.OK, record)

    def _record_route(self, path: str) -> Tuple[Any, Any]:
        prefix = "/v1/intakes/"
        if not path.startswith(prefix):
            return None, None
        parts = path[len(prefix):].split("/")
        if not parts or not parts[0]:
            return None, None
        return parts[0], "/".join(parts[1:]) or None

    def _read_json(self) -> Any:
        content_type = self.headers.get("Content-Type", "")
        if "application/json" not in content_type.lower():
            self._reply(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/json"})
            return None
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._reply(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length"})
            return None
        if length <= 0 or length > MAX_REQUEST_BYTES:
            self._reply(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Request body must be between 1 and {} bytes".format(MAX_REQUEST_BYTES)})
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._reply(HTTPStatus.BAD_REQUEST, {"error": "Malformed JSON body"})
            return None

    def _reply(self, status: HTTPStatus, payload: Dict[str, Any], headers: Dict[str, str] = None) -> None:
        encoded = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(encoded)

    def _not_found(self) -> None:
        self._reply(HTTPStatus.NOT_FOUND, {"error": "Endpoint or record not found"})

    def log_message(self, format: str, *args: Any) -> None:
        """Avoid logging request bodies; retain conventional request metadata."""
        super().log_message(format, *args)
