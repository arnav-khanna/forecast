"""Adapter from the existing sibling parser to canonical model observations."""

from __future__ import annotations

import importlib.util
import json
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Optional, Tuple

from .schemas import CanonicalDataset, Observation, ReportingBasis, RowRole, ValueStatus
from .utils import infer_fiscal_year_start_month, parse_month, slugify


class ParserAdapter:
    """Use ``../parser/mis_to_json.py`` as the only XLSX parsing boundary."""

    def __init__(self, parser_path: Optional[Path] = None) -> None:
        self.parser_path = (parser_path or Path(__file__).resolve().parents[2] / "parser" / "mis_to_json.py").resolve()

    def load(self, source: Path) -> Dict[str, Any]:
        source_path = Path(source).expanduser().resolve()
        if not source_path.is_file():
            raise FileNotFoundError(str(source_path))
        if source_path.suffix.lower() == ".json":
            return json.loads(source_path.read_text(encoding="utf-8"))
        if source_path.suffix.lower() != ".xlsx":
            raise ValueError("Input must be an .xlsx workbook or parser-generated .json")
        module = self._load_parser_module()
        with tempfile.TemporaryDirectory(prefix="prediction-model-parser-") as directory:
            output_path = Path(directory) / "parsed.json"
            return module.convert(source_path, output_path)

    def canonicalize(self, source: Path, entity_id: Optional[str] = None) -> CanonicalDataset:
        payload = self.load(source)
        return self.from_payload(payload, entity_id)

    def from_payload(self, payload: Dict[str, Any], entity_id: Optional[str] = None) -> CanonicalDataset:
        self._validate_payload(payload)
        source_file = str(payload["sourceFile"])
        entity = entity_id or slugify(Path(source_file).stem)
        pnl = payload["financialStatements"]["profitAndLoss"]
        statement_metadata = self._normalized_statement_metadata(pnl.get("metadata", {}))
        basis = self._basis(statement_metadata)
        sheet = self._primary_sheet(payload)
        sheet_name = sheet["sheetName"]
        row_index = {row["rowIndex"]: row for row in sheet["rows"]}
        observations: List[Observation] = []
        line_items: Dict[str, Dict[str, Any]] = {}
        warnings: List[str] = []
        seen_ids = set()
        for section in pnl["sections"]:
            for item in section["lineItems"]:
                if item.get("section", section["name"]) == "Memorandum" and not statement_metadata.get("memorandumUnit"):
                    continue
                item = dict(item)
                item.setdefault("observationType", statement_metadata.get("historyObservationType", "genuine_monthly"))
                if item.get("observationType") == "synthetic_allocated" and "disclosureStatus" not in item:
                    monthly_values = list(item.get("monthlyValues", {}).values())
                    if monthly_values and all(isinstance(value, (int, float)) and not isinstance(value, bool) and float(value) == 0.0 for value in monthly_values):
                        item["disclosureStatus"] = "not_separately_disclosed"
                line_item_id = item["id"]
                if line_item_id in seen_ids:
                    raise ValueError("Parser output contains duplicate line-item ID '{}'".format(line_item_id))
                seen_ids.add(line_item_id)
                source_row = int(item["sourceExcelRow"])
                cells = row_index[source_row]["cells"]
                by_header = {str(cell.get("header")): cell for cell in cells if cell.get("header") is not None}
                periods = item.get("monthlyValues", {})
                formulas = [by_header.get(label, {}).get("formula") for label in periods]
                has_monthly_formula = any(formulas)
                role = self._row_role(item, has_monthly_formula)
                line_items[line_item_id] = {
                    "id": line_item_id,
                    "label": item.get("label"),
                    "section": item.get("section", section["name"]),
                    "sourceRow": source_row,
                    "role": role.value,
                    "seriesClass": None,
                    "unit": self._canonical_unit(item, statement_metadata),
                    "annualFormula": item.get("annualFormula"),
                    "observationType": item.get("observationType", pnl.get("metadata", {}).get("historyObservationType", "genuine_monthly")),
                    "forecastEligible": bool(item.get("forecastEligible", True)),
                    "disclosureStatus": item.get("disclosureStatus", "reported"),
                }
                for label, display_value in periods.items():
                    period = parse_month(label)
                    if period is None:
                        warnings.append("Ignored non-monthly period label '{}'".format(label))
                        continue
                    cell = by_header.get(label, {})
                    formula = cell.get("formula")
                    status = self._status(cell.get("valueOrigin"), formula, item)
                    value = self._canonical_value(item, label, display_value)
                    observations.append(
                        Observation(
                            entity_id=entity,
                            period=period,
                            line_item_id=line_item_id,
                            original_label=item.get("label"),
                            section=item.get("section", section["name"]),
                            value=value,
                            unit=self._canonical_unit(item, statement_metadata),
                            value_status=status,
                            formula=formula,
                            source_file=source_file,
                            source_sheet=sheet_name,
                            source_cell="{}{}".format(cell.get("columnLetter", "?"), source_row),
                            source_row=source_row,
                            reporting_basis=basis,
                            row_role=role,
                        )
                    )
        monthly_periods = [parse_month(label) for label in pnl["monthlyPeriods"]]
        fiscal_start_month, fiscal_calendar_evidence = infer_fiscal_year_start_month(statement_metadata, monthly_periods)
        statement_metadata["fiscalYearStartMonth"] = fiscal_start_month
        statement_metadata["fiscalCalendarEvidence"] = fiscal_calendar_evidence
        metadata = {
            "entityId": entity,
            "sourceFile": source_file,
            "parserExportedAt": payload.get("exportedAt"),
            "statement": pnl.get("statementType"),
            "statementMetadata": statement_metadata,
            "monthlyPeriods": monthly_periods,
            "sourceSheet": sheet_name,
            "parserPath": str(self.parser_path),
        }
        return CanonicalDataset(sorted(observations, key=lambda item: (item.entity_id, item.period, item.line_item_id)), metadata, line_items, warnings)

    def _load_parser_module(self) -> ModuleType:
        if not self.parser_path.is_file():
            raise FileNotFoundError("Existing parser not found: {}".format(self.parser_path))
        specification = importlib.util.spec_from_file_location("prediction_model_existing_parser", str(self.parser_path))
        if specification is None or specification.loader is None:
            raise RuntimeError("Could not load parser module: {}".format(self.parser_path))
        module = importlib.util.module_from_spec(specification)
        specification.loader.exec_module(module)
        if not hasattr(module, "convert"):
            raise RuntimeError("Existing parser does not expose convert(input_path, output_path)")
        return module

    def _validate_payload(self, payload: Dict[str, Any]) -> None:
        if not isinstance(payload.get("financialStatements", {}).get("profitAndLoss"), dict):
            raise ValueError("Input is not a supported parser payload: missing profitAndLoss")
        if not payload.get("workbookMap", {}).get("sheets"):
            raise ValueError("Input is not a supported parser payload: missing workbookMap sheets")

    def _primary_sheet(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        sheets = payload["workbookMap"]["sheets"]
        return next((sheet for sheet in sheets if "p&l" in sheet["sheetName"].lower()), sheets[0])

    def _basis(self, metadata: Dict[str, Any]) -> ReportingBasis:
        text = " ".join(str(value).lower() for value in metadata.values() if value is not None)
        if "actual" in text:
            return ReportingBasis.ACTUAL
        if "budget" in text:
            return ReportingBasis.BUDGET
        if "forecast" in text or "estimate" in text:
            return ReportingBasis.FORECAST
        return ReportingBasis.UNKNOWN

    def _row_role(self, item: Dict[str, Any], has_monthly_formula: bool) -> RowRole:
        if item.get("classificationStatus") == "unresolved" or item.get("label") is None:
            return RowRole.UNRESOLVED
        if item.get("section") == "Memorandum":
            return RowRole.CALCULATED_AMOUNT
        if has_monthly_formula:
            return RowRole.CALCULATED_PERCENTAGE if item.get("lineItemType") == "percentage" else RowRole.CALCULATED_AMOUNT
        return RowRole.REPORTED_INPUT

    def _canonical_unit(self, item: Dict[str, Any], statement_metadata: Optional[Dict[str, Any]] = None) -> str:
        if item.get("lineItemType") == "percentage":
            return "ratio"
        statement_metadata = statement_metadata or {}
        if item.get("section") == "Memorandum" and statement_metadata.get("memorandumUnit"):
            return str(statement_metadata["memorandumUnit"])
        return str(statement_metadata.get("primaryUnit") or item.get("unit") or "unknown")

    def _canonical_value(self, item: Dict[str, Any], label: str, display_value: Any) -> Optional[float]:
        if item.get("lineItemType") == "percentage":
            ratio = item.get("rawRatioByPeriod", {}).get(label)
            return float(ratio) if isinstance(ratio, (int, float)) else None
        return float(display_value) if isinstance(display_value, (int, float)) and not isinstance(display_value, bool) else None

    def _status(self, value_origin: Optional[str], formula: Optional[str], item: Dict[str, Any]) -> ValueStatus:
        if item.get("classificationStatus") == "unresolved":
            return ValueStatus.UNRESOLVED
        if formula:
            return ValueStatus.FORMULA_CALCULATED if value_origin == "formula_calculated" else ValueStatus.FORMULA_BLANK
        if item.get("disclosureStatus") == "not_separately_disclosed":
            return ValueStatus.NOT_SEPARATELY_DISCLOSED
        if item.get("observationType") == "synthetic_allocated":
            return ValueStatus.SYNTHETIC_ALLOCATED
        if item.get("observationType") == "synthetic_estimate":
            return ValueStatus.SYNTHETIC_ESTIMATE
        mapping = {
            "reported_value": ValueStatus.REPORTED_VALUE,
            "reported_zero": ValueStatus.REPORTED_ZERO,
            "blank": ValueStatus.BLANK,
        }
        return mapping.get(value_origin, ValueStatus.BLANK)

    def _normalized_statement_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(metadata)
        note = str(result.get("sourceUnitNote") or "").lower()
        synthetic = "proportional allocation" in note or "derived monthly allocation" in note
        if "usd" in note and "million" in note:
            result.update({"currency": "USD", "primaryUnit": "USD_millions", "memorandumUnit": None, "primaryUnitsPerMemorandumUnit": None})
        elif ("rs" in note or "inr" in note) and "lakh" in note:
            result.update({"currency": "INR", "primaryUnit": "INR_lakhs", "memorandumUnit": "INR_crore", "primaryUnitsPerMemorandumUnit": 100})
        elif "recorded sales unit" in note:
            result.update({"currency": "non_currency", "primaryUnit": "recorded_sales_units", "memorandumUnit": None, "primaryUnitsPerMemorandumUnit": None})
        mixed_quality = "other lines: synthetic reconciled estimates" in note
        if mixed_quality:
            result["historyObservationType"] = "mixed_quality_monthly"
            result["sourceDataFrequency"] = "monthly"
            result["monthlyObservationsEligibleForForecasting"] = True
            result["forecastScope"] = "sales_only"
        if not result.get("historyObservationType"):
            result["historyObservationType"] = "synthetic_allocated" if synthetic else "genuine_monthly"
        if not result.get("sourceDataFrequency"):
            result["sourceDataFrequency"] = "annual" if synthetic else "monthly"
        if result.get("monthlyObservationsEligibleForForecasting") is None:
            result["monthlyObservationsEligibleForForecasting"] = not synthetic
        return result
