"""CLI for importing a forecast workbook into the Business Plan API."""

import argparse
import json
from pathlib import Path

from .ingestion import ingest_workbook, save_direct, submit_to_api


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest every populated forecast-workbook cell into a business-plan intake.")
    parser.add_argument("workbook", type=Path, help="Forecast XLSX exported by financial_forecasting")
    parser.add_argument("--entity-id", help="Override the entity ID detected from Summary!A1")
    parser.add_argument("--legal-name", help="Legal name; defaults to the detected entity label")
    parser.add_argument("--api-url", help="Running API base URL, for example http://127.0.0.1:8080")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Direct local storage when --api-url is omitted")
    parser.add_argument("--report", type=Path, help="Coverage report path (default: data/<workbook>-ingestion-report.json)")
    args = parser.parse_args()
    if not args.workbook.is_file() or args.workbook.suffix.lower() != ".xlsx":
        parser.error("workbook must be an existing .xlsx file")
    intake, report = ingest_workbook(args.workbook, entity_id=args.entity_id, legal_name=args.legal_name)
    record = submit_to_api(args.api_url, intake) if args.api_url else save_direct(args.data_dir, intake)
    report_path = args.report or args.data_dir / (args.workbook.stem + "-ingestion-report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Created intake {}".format(record["id"]))
    print("Coverage report: {}".format(report_path.resolve()))


if __name__ == "__main__":
    main()
