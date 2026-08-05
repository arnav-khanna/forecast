"""One-command MIS-to-forecast-to-business-plan ingestion workflow."""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .ingestion import ingest_workbook, save_direct, submit_to_api


ENTITY = re.compile(r"[^a-z0-9]+")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIRECTORY = PROJECT_ROOT / "model"


def run_pipeline(
    mis_files: List[Path], *, company_name: str, horizon: int, entity_id: Optional[str] = None,
    company_details: Optional[Mapping[str, Any]] = None, output_dir: Path = Path("data/runs"),
    api_url: Optional[str] = None, evidence_first: bool = False,
) -> Dict[str, Any]:
    """Forecast the supplied MIS files then ingest its complete, readable output.

    The model is invoked as a separate process from its own project directory,
    keeping the existing parser boundary and forecast engine unchanged.
    """
    if not 12 <= horizon <= 36:
        raise ValueError("Forecast horizon must be between 12 and 36 months")
    sources = [Path(path).expanduser().resolve() for path in mis_files]
    if not sources:
        raise ValueError("Provide at least one MIS workbook")
    missing = [str(path) for path in sources if not path.is_file()]
    if missing:
        raise FileNotFoundError("MIS workbook(s) not found: {}".format(", ".join(missing)))
    if not MODEL_DIRECTORY.is_dir():
        raise RuntimeError("Sibling forecasting model directory not found: {}".format(MODEL_DIRECTORY))
    entity_id = entity_id or _slugify(company_name)
    if not entity_id:
        raise ValueError("Company name or entity ID must contain letters or numbers")
    run_dir = Path(output_dir).expanduser().resolve() / _run_name(entity_id)
    forecast_dir = run_dir / "forecast"
    forecast_dir.mkdir(parents=True, exist_ok=False)
    command = [sys.executable, "-m", "financial_forecasting", *map(str, sources), "--entity-id", entity_id, "--horizon", str(horizon), "--output-dir", str(forecast_dir)]
    if evidence_first:
        command.append("--evidence-first")
    completed = subprocess.run(command, cwd=str(MODEL_DIRECTORY), text=True, capture_output=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError("Forecast model failed:\n{}".format((completed.stdout + completed.stderr).strip()))
    forecast_workbook = forecast_dir / "forecast_{}.xlsx".format(entity_id)
    if not forecast_workbook.is_file():
        raise RuntimeError("Forecast model completed but did not create expected workbook: {}".format(forecast_workbook))
    intake, coverage = ingest_workbook(forecast_workbook, entity_id=entity_id, legal_name=company_name, company_details=company_details)
    record = submit_to_api(api_url, intake) if api_url else save_direct(run_dir / "business_plan_api", intake)
    report_path = run_dir / "ingestion-coverage.json"
    _write_json(report_path, coverage)
    manifest_path = run_dir / "run-manifest.json"
    manifest = {
        "entity_id": entity_id,
        "company_name": company_name,
        "forecast_horizon_months": horizon,
        "mis_files": [path.name for path in sources],
        "forecast_workbook": str(forecast_workbook),
        "forecast_json": str(forecast_dir / "forecast.json"),
        "ingestion_record_id": record["id"],
        "coverage_report": str(report_path),
        "storage_mode": "api" if api_url else "local",
        "api_url": api_url,
        "model_command": command,
        "model_stdout": completed.stdout.strip(),
        "created_at": _timestamp(),
    }
    _write_json(manifest_path, manifest)
    return {"record": record, "manifest": manifest, "manifest_path": manifest_path, "coverage_path": report_path, "forecast_workbook": forecast_workbook}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MIS files through financial_forecasting and ingest the readable forecast into the Business Plan API.")
    parser.add_argument("--company-name", required=True, help="Legal or trading name displayed in the Business Plan API")
    parser.add_argument("--entity-id", help="Stable forecast entity ID; defaults to a slug of --company-name")
    parser.add_argument("--mis", action="append", type=Path, required=True, help="MIS .xlsx file; repeat once per historical workbook")
    parser.add_argument("--horizon", type=int, required=True, choices=range(12, 37), metavar="12-36", help="Requested forecast horizon in months")
    parser.add_argument("--company-data", type=Path, help="Optional JSON with company, sections, sources, and/or submission_notes")
    parser.add_argument("--output-dir", type=Path, default=Path("data/runs"), help="Directory receiving an isolated run folder")
    parser.add_argument("--api-url", help="Running Business Plan API base URL; omit for local JSON storage")
    parser.add_argument("--evidence-first", action="store_true", help="Use the forecasting engine's level-led short-history mode")
    args = parser.parse_args()
    details = _load_details(args.company_data) if args.company_data else None
    try:
        result = run_pipeline(args.mis, company_name=args.company_name, entity_id=args.entity_id, horizon=args.horizon, company_details=details, output_dir=args.output_dir, api_url=args.api_url, evidence_first=args.evidence_first)
    except (FileNotFoundError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        parser.error(str(error))
    print("Created intake {}".format(result["record"]["id"]))
    print("Forecast workbook: {}".format(result["forecast_workbook"]))
    print("Readable/API record: {}".format(result["manifest"]["storage_mode"]))
    print("Coverage report: {}".format(result["coverage_path"]))
    print("Run manifest: {}".format(result["manifest_path"]))


def _load_details(path: Path) -> Dict[str, Any]:
    value = json.loads(path.expanduser().read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("--company-data must contain a JSON object")
    return value


def _slugify(value: str) -> str:
    return ENTITY.sub("_", value.strip().lower()).strip("_")


def _run_name(entity_id: str) -> str:
    return "{}-{}".format(entity_id, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


if __name__ == "__main__":
    main()
