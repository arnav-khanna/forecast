"""Command-line interface."""

import argparse
import logging
from pathlib import Path
from typing import Dict, List, Optional

from .engine import ForecastEngine
from .reporting import ExcelExporter, JsonExporter


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Forecast monthly P&L inputs and reconstruct formula-derived rows.")
    parser.add_argument("inputs", nargs="+", type=Path, help="XLSX workbooks or parser-generated JSON files")
    parser.add_argument("--entity-id", action="append", help="One shared entity ID or one per input")
    parser.add_argument("--horizon", type=int, default=12, help="Forecast months (default: 12; maximum: 60)")
    parser.add_argument("--sales-growth", type=float, help="Optional annual Sales growth assumption, e.g. 0.10")
    growth_mode = parser.add_mutually_exclusive_group()
    growth_mode.add_argument("--growth-led", dest="growth_led", action="store_true", default=True, help="Use the default cautious ensemble-led Base-case blend for a one-cycle history")
    growth_mode.add_argument("--evidence-first", dest="growth_led", action="store_false", help="Use the prior level-led Base case when only one complete annual cycle is available")
    parser.add_argument("--annual-assumption", action="append", default=[], metavar="LINE_ITEM=AMOUNT", help="Annual amount for a blank direct input; repeat for multiple rows")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"), help="Destination directory")
    parser.add_argument("--verbose", action="store_true")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv); logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        annual_assumptions = _parse_annual_assumptions(args.annual_assumption)
        payload = ForecastEngine().run(args.inputs, args.horizon, args.entity_id, args.sales_growth, annual_assumptions=annual_assumptions, growth_led=args.growth_led)
        output_dir = args.output_dir.expanduser().resolve(); output_dir.mkdir(parents=True, exist_ok=True)
        json_path = JsonExporter().export(payload, output_dir / "forecast.json")
        excel_paths = [ExcelExporter().export(payload, output_dir / "forecast_{}.xlsx".format(entity), entity) for entity in payload["entities"]]
    except (FileNotFoundError, ValueError, KeyError, RuntimeError) as error:
        print("Forecast failed: {}".format(error)); return 1
    print("Created {}".format(json_path))
    for path in excel_paths: print("Created {}".format(path))
    return 0


def _parse_annual_assumptions(values: List[str]) -> Dict[str, float]:
    assumptions: Dict[str, float] = {}
    for value in values:
        if "=" not in value:
            raise ValueError("Annual assumption must use LINE_ITEM=AMOUNT format")
        line_item_id, raw_amount = (part.strip() for part in value.split("=", 1))
        if not line_item_id:
            raise ValueError("Annual assumption line item cannot be blank")
        try:
            amount = float(raw_amount)
        except ValueError as error:
            raise ValueError("Annual assumption for '{}' is not numeric".format(line_item_id)) from error
        assumptions[line_item_id] = amount
    return assumptions
