"""JSON and dependency-free, formula-backed Excel forecast exports."""

import json
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from xml.sax.saxutils import escape

from .utils import fiscal_year_label
from .utils import jsonable, rounded


CELL_REFERENCE = re.compile(r"(?:(?:'[^']+'|[A-Za-z0-9_ &()\-]+)!)?\$?[A-Z]{1,3}\$?(\d+)")


class JsonExporter:
    def export(self, payload: Mapping[str, Any], path: Path) -> Path:
        output = Path(path).expanduser().resolve(); output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(jsonable(payload), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return output


class ExcelExporter:
    """Write an auditable management forecast workbook without runtime dependencies."""

    SHEET_NAMES = ("Summary", "Growth Design", "Forecast", "Scenarios", "Diagnostics", "Intervals", "Assumptions", "Checks")

    def export(self, payload: Mapping[str, Any], path: Path, entity_id: Optional[str] = None) -> Path:
        entities = payload["entities"]
        entity = entity_id or next(iter(entities))
        if entity not in entities:
            raise KeyError("Unknown entity '{}'".format(entity))
        output = Path(path).expanduser().resolve(); output.parent.mkdir(parents=True, exist_ok=True)
        sheets = [
            self._summary_sheet(payload, entity), self._growth_design_sheet(payload, entity), self._forecast_sheet(payload, entity),
            self._scenarios_sheet(payload, entity), self._diagnostics_sheet(payload, entity),
            self._intervals_sheet(payload, entity), self._assumptions_sheet(payload, entity),
            self._checks_sheet(payload, entity),
        ]
        with zipfile.ZipFile(str(output), "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", self._content_types(len(sheets)))
            archive.writestr("_rels/.rels", self._root_relationships())
            archive.writestr("xl/workbook.xml", self._workbook())
            archive.writestr("xl/_rels/workbook.xml.rels", self._workbook_relationships(len(sheets)))
            archive.writestr("xl/styles.xml", self._styles().replace("\\,", ","))
            for index, sheet in enumerate(sheets, 1):
                archive.writestr("xl/worksheets/sheet{}.xml".format(index), sheet)
            archive.writestr("docProps/core.xml", self._core())
            archive.writestr("docProps/app.xml", self._app())
        return output

    def _summary_sheet(self, payload: Mapping[str, Any], entity_id: str) -> str:
        entity = payload["entities"][entity_id]
        source_metadata = entity.get("sourceMetadata", {})
        unit_label = self._unit_label(source_metadata.get("primaryUnit"))
        fiscal_calendar = self._fiscal_calendar_label(int(source_metadata.get("fiscalYearStartMonth", 4)))
        sales_only = source_metadata.get("forecastScope") == "sales_only"
        controls = "PASS" if entity["validation"]["passed"] else "FAIL"
        predictive = entity["predictiveValidation"]["status"].upper().replace("_", " ")
        plausibility = "REVIEW REQUIRED" if entity["plausibility"]["requiresReview"] else "WITHIN GUARDRAILS"
        sales_history = sorted(
            (item for item in payload["sourceLineage"] if item["entity_id"] == entity_id and item["line_item_id"] == "sales_gross_amount" and item["value"] is not None),
            key=lambda item: item["period"],
        )
        history_sales = sum(float(item["value"]) for item in sales_history[-12:])
        horizon_label = "Next 12 Months" if len(entity["forecastPeriods"]) >= 12 else "Forecast Horizon ({} months)".format(len(entity["forecastPeriods"]))
        rows = [
            self._row(1, [(1, "{} Forecast Review — {}".format("Sales" if sales_only else "Financial", entity_id), 1, None)]),
            self._row(2, [(1, "{} Unit: {}.".format("Sales-only scope: synthetic reconciled P&L rows are excluded." if sales_only else "Accounting reconciliation, source semantics, and predictive evidence are reported separately.", unit_label), 9, None)]),
            self._row(4, [(1, "Status", 8, None), (2, "Result", 8, None), (3, "Interpretation", 8, None)]),
            self._row(5, [(1, "Workbook control checks", 0, None), (2, controls, 4 if controls == "PASS" else 6, None), (3, "Confirms equations, totals, ratios, source units, and complete horizons—not future accuracy.", 5, None)]),
            self._row(6, [(1, "Predictive validation", 0, None), (2, predictive, 6, None), (3, entity["predictiveValidation"]["reason"], 5, None)]),
            self._row(7, [(1, "Business plausibility", 0, None), (2, plausibility, 6 if entity["plausibility"]["requiresReview"] else 4, None), (3, "Warnings are scenario-specific and do not invalidate accounting reconciliation.", 5, None)]),
            self._row(9, [(1, "{} Scenario Comparison".format(horizon_label), 8, None)]),
            self._row(10, [(1, "Scenario", 1, None), (2, "Sales Gross ({})".format(unit_label), 1, None), (3, "Growth vs trailing actual", 1, None), (4, "Gross Margin", 1, None), (5, "EBITDA ({})".format(unit_label), 1, None), (6, "EBITDA Margin", 1, None), (7, "Treatment", 1, None)]),
        ]
        for row_number, scenario in enumerate(("conservative", "base", "aggressive"), 11):
            summary = entity["nextTwelveMonthsSummaries"][scenario]
            sales = summary.get("sales_gross_amount")
            growth = float(sales) / history_sales - 1.0 if sales is not None and history_sales else None
            treatment = "Recent-quarter run-rate downside" if scenario == "conservative" else ("Evidence-weighted model-selection base" if scenario == "base" else "Raw statistical ensemble projection; review required")
            style = 6 if scenario == "aggressive" else 0
            cells = [(1, scenario.title(), style, None), (2, sales, 2, None), (3, growth, 3, None)]
            if sales_only:
                cells.append((4, treatment, 5, None))
            else:
                cells.extend([(4, summary.get("gross_margin_percent"), 3, None), (5, summary.get("ebitda_amount"), 2, None), (6, summary.get("ebitda_margin_percent"), 3, None), (7, treatment, 5, None)])
            rows.append(self._row(row_number, cells))
        blank_lines = [line for line, status in entity["forecastStatusByLineItem"].items() if status == "assumed_zero_due_to_no_history"]
        unresolved_lines = [line for line, status in entity["forecastStatusByLineItem"].items() if "unresolved" in status]
        history_months = entity["historyProfile"]["historyMonths"]
        history_note = "Multiple annual cycles support seasonal backtests; future accuracy is still not guaranteed." if history_months >= 36 else "Annual seasonality and long-cycle accuracy are not established."
        blank_note = "Numerically assumed zero with low confidence; management input is required." if blank_lines else "No blank direct-input rows are included in this forecast scope."
        unresolved_note = "Preserved but excluded from financial formulas until classified." if unresolved_lines else "No unresolved source rows are included in this forecast scope."
        rows.extend([
            self._row(16, [(1, "Key Limitations and Actions", 8, None)]),
            self._row(17, [(1, "Source units", 0, None), (2, unit_label, 0, None), (3, source_metadata.get("sourceUnitNote") or "Validated against source metadata.", 5, None)]),
            self._row(18, [(1, "Fiscal calendar", 0, None), (2, fiscal_calendar, 0, None), (3, "{}; {}.".format("FY label follows the source year-end convention", source_metadata.get("fiscalCalendarEvidence", "source calendar recorded")), 5, None)]),
            self._row(19, [(1, "History", 0, None), (2, "{} genuine months".format(history_months), 0, None), (3, history_note, 5, None)]),
            self._row(20, [(1, "Blank source rows", 0, None), (2, ", ".join(blank_lines) or "None", 5, None), (3, blank_note, 5, None)]),
            self._row(21, [(1, "Unlabelled source row", 0, None), (2, ", ".join(unresolved_lines) or "None", 0, None), (3, unresolved_note, 5, None)]),
            self._row(22, [(1, "Decision use", 0, None), (2, "Scenario planning", 0, None), (3, "Do not interpret validation PASS as demonstrated predictive accuracy.", 5, None)]),
        ])
        if sales_only:
            rows[7] = self._row(10, [(1, "Scenario", 1, None), (2, "Sales Gross ({})".format(unit_label), 1, None), (3, "Growth vs trailing actual", 1, None), (4, "Treatment", 1, None)])
            return self._worksheet("A1:D22", rows, freeze_row=3, widths=[30, 32, 68, 52], merges=("A1:D1", "A2:D2", "A9:D9", "A16:D16"))
        return self._worksheet("A1:G22", rows, freeze_row=3, widths=[30, 32, 68, 18, 20, 18, 44], merges=("A1:G1", "A2:G2", "A9:G9", "A16:G16"))

    def _growth_design_sheet(self, payload: Mapping[str, Any], entity_id: str) -> str:
        entity = payload["entities"][entity_id]
        calibration = entity["scenarioMethodology"].get("salesCalibration", {})
        evidence = calibration.get("evidence", {})
        anchor_rows = [
            ("Trailing 12-month actual", evidence.get("historyAnnualTotal"), "Full-year comparison base"),
            ("Trailing 6-month annualized", evidence.get("trailingSixMonthAnnualized"), "Recent half-year operating level"),
            ("Trailing 3-month annualized", evidence.get("trailingThreeMonthAnnualized"), "Recent-quarter operating level and conservative target"),
            ("Exit month annualized", evidence.get("exitMonthAnnualized"), "Latest reported month × 12; a momentum indicator, not a forecast"),
            ("Operational run-rate anchor", evidence.get("operationalRunRateAnchor"), evidence.get("anchorStrategy", "Documented operational anchor")),
            ("Raw statistical first year", evidence.get("rawStatisticalFirstYear"), "Horizon-weighted ensemble output retained as the aggressive case"),
            ("History weight", evidence.get("historyWeight"), "12 months divided by history plus 48-month prior"),
            ("Backtest skill", evidence.get("backtestSkill"), "Positive WAPE improvement relative to last-value baseline"),
            ("Annual-cycle evidence weight", evidence.get("annualCycleEvidenceWeight"), "Zero with one completed annual cycle; increases only with independent year-over-year evidence"),
            ("Growth-led one-cycle blend", evidence.get("oneCycleProjectionWeight"), "Opt-in 25% raw-ensemble blend; zero in evidence-first mode"),
            ("Trend-growth model weight", evidence.get("trendGrowthModelWeight"), (evidence.get("trendGrowthEvidence") or {}).get("reason", "Requires trend evidence")),
            ("Final model weight", evidence.get("modelWeight"), "Annual-cycle, opt-in one-cycle, and qualified trend-growth weights"),
            ("Evidence target before ceiling", evidence.get("evidenceWeightedTargetBeforeCeiling"), "Run-rate anchor plus credibility-weighted model uplift"),
            ("Conservative target", evidence.get("conservativeFirstYearTarget"), "Recent-quarter run-rate, subject to downside ceiling"),
            ("Base target", evidence.get("baseFirstYearTarget"), "Evidence-weighted target, subject to policy ceiling"),
            ("Aggressive target", evidence.get("rawStatisticalFirstYear"), "Raw statistical ensemble projection"),
        ]
        rows = [
            self._row(1, [(1, "Sales Growth Design — {}".format(entity_id), 1, None)]),
            self._row(2, [(1, "All amounts in {}. {}".format(self._unit_label(entity.get("sourceMetadata", {}).get("primaryUnit")), evidence.get("annualVsMonthlyExplanation", "Annual growth and monthly path are separate controls.")), 9, None)]),
            self._row(4, [(1, "Anchor / Weight", 1, None), (2, "Value", 1, None), (3, "Interpretation", 1, None)]),
        ]
        for row_number, (name, value, rationale) in enumerate(anchor_rows, 5):
            style = 3 if "weight" in name.lower() or "skill" in name.lower() else 2
            rows.append(self._row(row_number, [(1, name, 0, None), (2, value, style, None), (3, rationale, 5, None)]))
        monthly_start = 5 + len(anchor_rows)
        rows.append(self._row(monthly_start, [(1, "Monthly Sales Path", 8, None)]))
        headers = ["Period", "Conservative", "Base", "Aggressive", "Base MoM growth", "Base vs raw", "Design note"]
        rows.append(self._row(monthly_start + 1, [(index + 1, value, 1, None) for index, value in enumerate(headers)]))
        sales_line = next((line for line in entity["forecast"]["base"] if "sales_gross" in line), None)
        base = entity["forecast"]["base"].get(sales_line, [])[:12] if sales_line else []
        conservative = entity["forecast"]["conservative"].get(sales_line, [])[:12] if sales_line else []
        aggressive = entity["forecast"]["aggressive"].get(sales_line, [])[:12] if sales_line else []
        sales_history = sorted(
            (item for item in payload["sourceLineage"] if item["entity_id"] == entity_id and item["line_item_id"] == sales_line and item["value"] is not None),
            key=lambda item: item["period"],
        )
        previous = float(sales_history[-1]["value"]) if sales_history else None
        base_blocks = calibration.get("base", {}).get("blocks", [])
        first_path_method = base_blocks[0].get("monthlyPathMethod") if base_blocks else None
        if sales_history:
            rows.append(self._row(monthly_start + 2, [
                (1, sales_history[-1]["period"], 0, None), (2, None, 2, None), (3, previous, 2, None),
                (4, None, 2, None), (5, None, 3, None), (6, None, 3, None), (7, "Last reported actual; monthly growth starts from this value", 5, None),
            ]))
        for offset, base_point in enumerate(base):
            base_value = base_point.get("value"); conservative_value = conservative[offset].get("value") if offset < len(conservative) else None; aggressive_value = aggressive[offset].get("value") if offset < len(aggressive) else None
            month_growth = base_value / previous - 1.0 if previous not in (None, 0) else None
            raw_gap = base_value / aggressive_value - 1.0 if aggressive_value not in (None, 0) else None
            if first_path_method == "seasonal_profile_annual_target":
                note = "Latest complete-year monthly profile, scaled to the calibrated annual target"
            else:
                note = "Carryover from the latest actual run-rate" if offset == 0 else "Geometric path; monthly cap is a ceiling, not a target"
            rows.append(self._row(monthly_start + 3 + offset, [
                (1, base_point.get("period"), 0, None), (2, conservative_value, 2, None), (3, base_value, 2, None),
                (4, aggressive_value, 2, None), (5, month_growth, 3, None), (6, raw_gap, 3, None), (7, note, 5, None),
            ]))
            previous = base_value
        last_row = monthly_start + 2 + len(base)
        return self._worksheet("A1:G{}".format(last_row), rows, freeze_row=4, widths=[34, 20, 72, 18, 18, 18, 54], merges=("A1:G1", "A2:G2", "A{}:G{}".format(monthly_start, monthly_start)))

    def _forecast_sheet(self, payload: Mapping[str, Any], entity_id: str) -> str:
        entity = payload["entities"][entity_id]; periods = entity["forecastPeriods"]; annual = entity["annualSummaries"]["base"]
        fiscal_indexes = self._fiscal_period_indexes(periods, entity["sourceMetadata"].get("fiscalYearStartMonth", 4))
        fiscal_years = [year for year in annual if len(fiscal_indexes[year]) == 12]
        partial_fiscal_years = [year for year in annual if len(fiscal_indexes[year]) != 12]
        graph = payload["dependencyGraph"]["nodes"]
        summary_columns = [("Next 12 Months Total", entity["nextTwelveMonthsSummaries"]["base"], list(range(min(12, len(periods)))))]
        if len(periods) > 12:
            summary_columns.append(("Forecast Horizon Total", entity["forecastHorizonSummaries"]["base"], list(range(len(periods)))))
        if len(periods) > 12:
            for fiscal_year in fiscal_years:
                summary_columns.append((fiscal_year, annual[fiscal_year], fiscal_indexes[fiscal_year]))
        order = sorted(graph, key=lambda line_item_id: int(graph[line_item_id]["source_row"]))
        lineage = self._lineage(payload, entity_id)
        forecast_rows = {line: index + 4 for index, line in enumerate(order)}; source_rows = {int(node["source_row"]): line for line, node in graph.items()}
        presentation_note = "Guardrailed base case. Derived rows remain formula-backed; status and confidence expose input assumptions."
        presentation_note += " Source fiscal calendar: {}.".format(self._fiscal_calendar_label(int(entity["sourceMetadata"].get("fiscalYearStartMonth", 4))))
        if partial_fiscal_years:
            presentation_note += " Fiscal-year columns include complete 12-month years only; partial fiscal-period buckets remain in JSON for audit."
        rows = [
            self._row(1, [(1, "Base Financial Forecast — {}".format(entity_id), 1, None)]),
            self._row(2, [(1, presentation_note, 9, None)]),
        ]
        headers = ["Line Item ID", "Label", "Section", "Unit", "Forecast Status", "Confidence"] + list(periods) + [item[0] for item in summary_columns]
        rows.append(self._row(3, [(index + 1, value, 1, None) for index, value in enumerate(headers)]))
        for line_item_id in order:
            row_number = forecast_rows[line_item_id]; node = graph[line_item_id]; source = lineage.get(line_item_id, {})
            unit = source.get("unit", ""); value_style = 3 if unit == "ratio" else 2
            status = entity["forecastStatusByLineItem"].get(line_item_id, "formula_derived")
            confidence = entity["lineItemModels"].get(line_item_id, {}).get("confidence", "derived")
            label = source.get("original_label") or "Unlabelled source row {}".format(node["source_row"])
            status_style = 6 if "assumed_zero" in status or "unresolved" in status else 5
            cells = [(1, line_item_id, 0, None), (2, label, 0, None), (3, source.get("section", ""), 0, None), (4, unit, 0, None), (5, status, status_style, None), (6, confidence, status_style, None)]
            points = entity["forecast"]["base"].get(line_item_id, [])
            for offset, point in enumerate(points):
                column = 7 + offset; value = point["value"]; formula = None
                if node["role"] in {"calculated_amount", "calculated_percentage"} and node.get("formula"):
                    formula = self._translate_formula(node["formula"], column, source_rows, forecast_rows)
                cells.append((column, value, value_style, formula))
            for summary_offset, (_, summary, period_indexes) in enumerate(summary_columns):
                column = 7 + len(periods) + summary_offset; value = summary.get(line_item_id); formula = None
                if node["role"] in {"reported_input", "unresolved"}:
                    period_columns = [7 + index for index in period_indexes]
                    if period_columns:
                        formula = "SUM({}{}:{}{})".format(self._column(period_columns[0]), row_number, self._column(period_columns[-1]), row_number)
                elif node.get("formula"):
                    formula = self._translate_formula(node["formula"], column, source_rows, forecast_rows)
                cells.append((column, value, value_style, formula))
            rows.append(self._row(row_number, cells))
        last_column = 6 + len(periods) + len(summary_columns); dimension = "A1:{}{}".format(self._column(last_column), len(rows))
        return self._worksheet(dimension, rows, freeze_row=3, widths=[34, 42, 42, 18, 42, 14] + [13] * len(periods) + [22] * len(summary_columns), merges=("A1:F1", "A2:F2"))

    def _scenarios_sheet(self, payload: Mapping[str, Any], entity_id: str) -> str:
        entity = payload["entities"][entity_id]; graph = payload["dependencyGraph"]["nodes"]; lineage = self._lineage(payload, entity_id)
        sales_only = entity.get("sourceMetadata", {}).get("forecastScope") == "sales_only"
        annual_view = len(entity["forecastPeriods"]) > 12
        fiscal_indexes = self._fiscal_period_indexes(entity["forecastPeriods"], entity["sourceMetadata"].get("fiscalYearStartMonth", 4))
        all_fiscal_years = list(entity["annualSummaries"]["base"])
        fiscal_years = [year for year in all_fiscal_years if len(fiscal_indexes[year]) == 12]
        partial_fiscal_years = [year for year in all_fiscal_years if len(fiscal_indexes[year]) != 12]
        order = sorted(graph, key=lambda line: int(graph[line]["source_row"]))
        comparison_blocks = [("Next 12 Months", {scenario: entity["nextTwelveMonthsSummaries"][scenario] for scenario in ("conservative", "base", "aggressive")})]
        if annual_view:
            comparison_blocks.append(("Forecast Horizon ({} months)".format(len(entity["forecastPeriods"])), {scenario: entity["forecastHorizonSummaries"][scenario] for scenario in ("conservative", "base", "aggressive")}))
        if annual_view:
            comparison_blocks.extend((fiscal_year, {scenario: entity["annualSummaries"][scenario][fiscal_year] for scenario in ("conservative", "base", "aggressive")}) for fiscal_year in fiscal_years)
        presentation_note = "The first block is the complete decision-use horizon total; fiscal blocks below are complete 12-month presentation roll-ups."
        presentation_note += " Source fiscal calendar: {}.".format(self._fiscal_calendar_label(int(entity["sourceMetadata"].get("fiscalYearStartMonth", 4))))
        if partial_fiscal_years:
            presentation_note += " Partial fiscal-period buckets are excluded from comparison and remain in JSON for audit."
        rows = [
            self._row(1, [(1, "{} Scenario Comparison — {}".format("Sales" if sales_only else ("Annual" if annual_view else "Next 12 Months"), entity_id), 1, None)]),
            self._row(2, [(1, presentation_note if annual_view else "Only the complete decision-use horizon is shown; fiscal-year fragments are intentionally omitted.", 9, None)]),
            self._row(4, [(1, "Period / Forecast Window", 1, None), (2, "Line Item ID", 1, None), (3, "Label", 1, None), (4, "Unit", 1, None), (5, "Conservative", 1, None), (6, "Base", 1, None), (7, "Aggressive", 1, None)]),
        ]
        row_number = 5
        for period_label, summaries in comparison_blocks:
            for line in order:
                source = lineage.get(line, {}); unit = source.get("unit", ""); style = 3 if unit == "ratio" else 2
                label = source.get("original_label") or "Unlabelled source row {}".format(graph[line]["source_row"])
                rows.append(self._row(row_number, [
                    (1, period_label, 0, None), (2, line, 0, None), (3, label, 0, None), (4, unit, 0, None),
                    (5, summaries["conservative"].get(line), style, None),
                    (6, summaries["base"].get(line), style, None),
                    (7, summaries["aggressive"].get(line), style, None),
                ])); row_number += 1
        return self._worksheet("A1:G{}".format(row_number - 1), rows, freeze_row=4, widths=[18, 34, 42, 24, 18, 18, 18], merges=("A1:G1", "A2:G2"))

    def _diagnostics_sheet(self, payload: Mapping[str, Any], entity_id: str) -> str:
        entity = payload["entities"][entity_id]; graph = payload["dependencyGraph"]["nodes"]; lineage = self._lineage(payload, entity_id)
        order = sorted(graph, key=lambda item: int(graph[item]["source_row"]))
        evidence_headers = ["Line Item ID", "Label", "Selected Method", "Confidence", "History", "Observed", "Minimum Training", "Backtest Start", "Backtest End", "Folds", "Test Observations", "Horizons", "Best Model", "MAE", "WAPE", "MASE", "Naive WAPE", "WAPE Improvement"]
        rows = [self._row(1, [(1, "Forecast Methodology Diagnostics — {}".format(entity_id), 1, None)]), self._row(2, [(1, "Backtests are evidence, not proof of future accuracy. Short-history limitations remain explicit.", 9, None)]), self._row(3, [(index + 1, value, 1, None) for index, value in enumerate(evidence_headers)])]
        for row_number, line in enumerate(order, 4):
            diagnostic = entity["lineItemModels"].get(line, {}); source = lineage.get(line, {}); metrics = diagnostic.get("selectedBacktestMetrics") or {}; backtest_periods = diagnostic.get("backtestPeriods") or {}; naive = diagnostic.get("naiveBaselineComparison") or {}
            label = source.get("original_label") or "Unlabelled source row {}".format(graph[line]["source_row"])
            rows.append(self._row(row_number, [
                (1, line, 0, None), (2, label, 0, None), (3, diagnostic.get("selectedMethod", ""), 0, None), (4, diagnostic.get("confidence", ""), 0, None),
                (5, diagnostic.get("trainingHistoryMonths", 0), 0, None), (6, diagnostic.get("observedHistoryMonths", 0), 0, None), (7, backtest_periods.get("minimumTrainingSize"), 0, None),
                (8, backtest_periods.get("start"), 0, None), (9, backtest_periods.get("end"), 0, None), (10, backtest_periods.get("folds"), 0, None), (11, backtest_periods.get("testObservationsCovered"), 0, None),
                (12, ", ".join(str(value) for value in backtest_periods.get("horizonsTested", [])), 0, None), (13, diagnostic.get("bestBacktestModel"), 0, None),
                (14, metrics.get("mae"), 2, None), (15, metrics.get("wape"), 3, None), (16, metrics.get("mase"), 2, None), (17, naive.get("baselineWape"), 3, None), (18, naive.get("wapeImprovement"), 3, None),
            ]))
        signal_title_row = 4 + len(order) + 1
        signal_header_row = signal_title_row + 1
        signal_headers = ["Line Item ID", "Label", "Status", "Strong Trend", "Growth Acceleration", "Level Shift", "Variance Shift", "Confirmed Break", "Smooth Forecast", "Pre-Guardrail Total", "Post-Guardrail Total", "Adjustment", "Notes / Constraints"]
        rows.append(self._row(signal_title_row, [(1, "Business Signals and Guardrail Effects", 8, None)]))
        rows.append(self._row(signal_header_row, [(index + 1, value, 1, None) for index, value in enumerate(signal_headers)]))
        for row_number, line in enumerate(order, signal_header_row + 1):
            diagnostic = entity["lineItemModels"].get(line, {}); source = lineage.get(line, {})
            label = source.get("original_label") or "Unlabelled source row {}".format(graph[line]["source_row"])
            notes = " | ".join(diagnostic.get("assumptions", [])); constraints = " | ".join("{}={}".format(item["name"], item["value"]) for item in diagnostic.get("driverConstraints", []))
            if constraints: notes = "{} | {}".format(notes, constraints) if notes else constraints
            status = diagnostic.get("forecastStatus", ""); warning_style = 6 if "assumed_zero" in status or "unresolved" in status else 5
            rows.append(self._row(row_number, [
                (1, line, 0, None), (2, label, 0, None), (3, status, warning_style, None),
                (4, diagnostic.get("strongTrend", False), 0, None), (5, diagnostic.get("growthAcceleration", False), 0, None),
                (6, diagnostic.get("levelShift", False), 6 if diagnostic.get("levelShift") else 0, None), (7, diagnostic.get("varianceShift", False), 6 if diagnostic.get("varianceShift") else 0, None),
                (8, diagnostic.get("confirmedStructuralBreak", False), 6 if diagnostic.get("confirmedStructuralBreak") else 0, None), (9, diagnostic.get("smoothForecastWarning", False), 6 if diagnostic.get("smoothForecastWarning") else 0, None),
                (10, diagnostic.get("preGuardrailForecastTotal"), 2, None), (11, diagnostic.get("postGuardrailForecastTotal"), 2, None), (12, diagnostic.get("guardrailAdjustmentAmount"), 2, None), (13, notes, 5, None),
            ]))
        last_row = signal_header_row + len(order)
        widths = [34, 38, 28, 14, 18, 14, 14, 16, 16, 20, 20, 16, 64, 14, 14, 14, 16, 18]
        return self._worksheet("A1:R{}".format(last_row), rows, freeze_row=3, widths=widths, merges=("A1:R1", "A2:R2", "A{}:M{}".format(signal_title_row, signal_title_row)))

    def _intervals_sheet(self, payload: Mapping[str, Any], entity_id: str) -> str:
        entity = payload["entities"][entity_id]; graph = payload["dependencyGraph"]["nodes"]; lineage = self._lineage(payload, entity_id)
        headers = ["Line Item ID", "Label", "Period", "Base", "Lower 80%", "Upper 80%", "Lower 95%", "Upper 95%", "Status", "Confidence"]
        rows = [self._row(1, [(1, "Forecast Confidence Intervals — {}".format(entity_id), 1, None)]), self._row(2, [(1, "Intervals widen with horizon and reflect model residual scale; they do not capture every business risk.", 9, None)]), self._row(3, [(index + 1, value, 1, None) for index, value in enumerate(headers)])]
        row_number = 4
        for line in sorted(graph, key=lambda item: int(graph[item]["source_row"])):
            source = lineage.get(line, {}); unit = source.get("unit", ""); style = 3 if unit == "ratio" else 2
            label = source.get("original_label") or "Unlabelled source row {}".format(graph[line]["source_row"])
            for point in entity["forecast"]["base"].get(line, []):
                rows.append(self._row(row_number, [
                    (1, line, 0, None), (2, label, 0, None), (3, point["period"], 0, None), (4, point["value"], style, None),
                    (5, point["lower80"], style, None), (6, point["upper80"], style, None), (7, point["lower95"], style, None), (8, point["upper95"], style, None),
                    (9, point.get("forecastStatus", ""), 5, None), (10, point.get("confidence", ""), 0, None),
                ])); row_number += 1
        return self._worksheet("A1:J{}".format(row_number - 1), rows, freeze_row=3, widths=[34, 38, 14, 16, 16, 16, 16, 16, 42, 14], merges=("A1:J1", "A2:J2"))

    def _assumptions_sheet(self, payload: Mapping[str, Any], entity_id: str) -> str:
        entity = payload["entities"][entity_id]
        rows = [self._row(1, [(1, "Forecast Assumptions and Guardrails — {}".format(entity_id), 1, None)]), self._row(2, [(1, "Blue/yellow cells are policy assumptions requiring management review before decision use.", 9, None)]), self._row(4, [(1, "Type", 1, None), (2, "Name / Line Item", 1, None), (3, "Value / Status", 1, None), (4, "Rationale", 1, None)])]
        row_number = 5
        for name, value in entity.get("sourceMetadata", {}).items():
            if name == "sourceFiles": value = " | ".join(value)
            rows.append(self._row(row_number, [(1, "Source metadata", 0, None), (2, name, 0, None), (3, value, 7, None), (4, "Validated before model execution.", 5, None)])); row_number += 1
        for assumption in payload.get("assumptions", []):
            rows.append(self._row(row_number, [(1, "Global", 0, None), (2, "Model convention", 0, None), (3, assumption, 7, None), (4, "Engine-wide convention", 5, None)])); row_number += 1
        for guardrail in entity["scenarioMethodology"].get("guardrails", []):
            rows.append(self._row(row_number, [(1, "Guardrail", 0, None), (2, guardrail["name"], 0, None), (3, guardrail["value"], 7, None), (4, "Default policy; override through Python configuration after management approval.", 5, None)])); row_number += 1
        for line, diagnostic in entity["lineItemModels"].items():
            if diagnostic.get("forecastStatus") not in {"assumed_zero_due_to_no_history", "manual_annual_assumption", "preserved_unresolved_excluded_from_financial_formulas"}:
                continue
            rows.append(self._row(row_number, [(1, "Line item", 0, None), (2, line, 0, None), (3, diagnostic.get("forecastStatus"), 6, None), (4, " | ".join(diagnostic.get("assumptions", [])), 5, None)])); row_number += 1
        rows.append(self._row(row_number, [(1, "CLI", 0, None), (2, "--annual-assumption", 0, None), (3, "LINE_ITEM=AMOUNT", 7, None), (4, "Repeat the option for each blank finance, certification, or miscellaneous cost row requiring a management plan.", 5, None)])); row_number += 1
        return self._worksheet("A1:D{}".format(row_number - 1), rows, freeze_row=4, widths=[18, 46, 64, 80], merges=("A1:D1", "A2:D2"))

    def _checks_sheet(self, payload: Mapping[str, Any], entity_id: str) -> str:
        entity = payload["entities"][entity_id]; checks = entity["validation"]["checks"]
        predictive = entity["predictiveValidation"]["status"].upper().replace("_", " ")
        plausibility_status = "REVIEW REQUIRED" if entity["plausibility"]["requiresReview"] else "WITHIN GUARDRAILS"
        source_horizon_names = {"source_currency_unit_match", "forecast_horizon_total", "next_twelve_months_total", "scenario_ordering_full_horizon"}
        source_horizon_checks = [check for check in checks if check["name"] in source_horizon_names]
        controls_passed = all(check["passed"] for check in checks)
        source_horizon_passed = bool(source_horizon_checks) and all(check["passed"] for check in source_horizon_checks)
        rows = [
            self._row(1, [(1, "MODEL CONTROL STATUS", 1, None), (2, "PASS" if controls_passed else "FAIL", 4 if controls_passed else 6, None), (3, "Accounting, formula, source-unit, and complete-horizon controls", 5, None)]),
            self._row(2, [(1, "SOURCE / HORIZON CONTROLS", 1, None), (2, "PASS" if source_horizon_passed else "FAIL", 4 if source_horizon_passed else 6, None), (3, "Units, full-horizon totals, next-12-month totals, and scenario ordering", 5, None)]),
            self._row(3, [(1, "PREDICTIVE VALIDATION", 1, None), (2, predictive, 6, None), (3, entity["predictiveValidation"]["reason"], 5, None)]),
            self._row(4, [(1, "BUSINESS PLAUSIBILITY", 1, None), (2, plausibility_status, 6 if entity["plausibility"]["requiresReview"] else 4, None), (3, "Review scenario warnings below.", 5, None)]),
        ]
        headers = ["Scope", "Check", "Scenario", "Status", "Actual", "Expected / Threshold", "Tolerance", "Location", "Notes"]
        rows.append(self._row(6, [(index + 1, value, 1, None) for index, value in enumerate(headers)]))
        row_number = 7
        for check in checks:
            actual_display = self._display(check["actual"])
            if check["name"] == "forecast_periods_contiguous" and isinstance(check["actual"], list) and check["actual"]:
                actual_display = "{} periods: {} to {}".format(len(check["actual"]), check["actual"][0], check["actual"][-1])
            scope = "Source semantics" if check["name"] == "source_currency_unit_match" else ("Complete horizon" if check["name"] in source_horizon_names else "Accounting / formula")
            scenario = check["location"].split(".", 1)[0] if check["name"] in {"forecast_horizon_total", "next_twelve_months_total"} else ("all" if check["name"] == "scenario_ordering_full_horizon" else "base")
            rows.append(self._row(row_number, [(1, scope, 0, None), (2, check["name"], 0, None), (3, scenario, 0, None), (4, "OK" if check["passed"] else "FAIL", 4 if check["passed"] else 6, None), (5, actual_display, 5, None), (6, self._display(check["expected"]), 5, None), (7, check["tolerance"], 2, None), (8, check["location"], 5, None), (9, check.get("notes", ""), 5, None)])); row_number += 1
        for check in entity["plausibility"]["checks"]:
            rows.append(self._row(row_number, [(1, "Plausibility", 0, None), (2, check["name"], 0, None), (3, check["scenario"], 0, None), (4, check["status"], 4 if check["status"] == "OK" else 6, None), (5, check["actual"], 3, None), (6, check["threshold"], 3, None), (7, "", 0, None), (8, "scenarioMethodology", 5, None), (9, check["notes"], 5, None)])); row_number += 1
        return self._worksheet("A1:I{}".format(row_number - 1), rows, freeze_row=6, widths=[28, 34, 16, 18, 26, 28, 14, 40, 56], merges=("C1:I1", "C2:I2", "C3:I3", "C4:I4"))

    def _lineage(self, payload: Mapping[str, Any], entity_id: str) -> Dict[str, Mapping[str, Any]]:
        output: Dict[str, Mapping[str, Any]] = {}
        for item in payload["sourceLineage"]:
            if item["entity_id"] == entity_id:
                output.setdefault(item["line_item_id"], item)
        return output

    def _row(self, row_number: int, cells: Sequence[Tuple[int, Any, int, Optional[str]]]) -> str:
        return '<row r="{}">{}</row>'.format(row_number, "".join(self._cell(row_number, *cell) for cell in cells))

    def _cell(self, row: int, column: int, value: Any, style: int, formula: Optional[str]) -> str:
        reference = "{}{}".format(self._column(column), row); style_attribute = ' s="{}"'.format(style) if style else ""
        if formula:
            cached = "" if value is None else str(value)
            return '<c r="{}"{}><f>{}</f><v>{}</v></c>'.format(reference, style_attribute, escape(formula.lstrip("=")), escape(cached))
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return '<c r="{}"{}><v>{}</v></c>'.format(reference, style_attribute, value)
        text = "" if value is None else str(value)
        return '<c r="{}" t="inlineStr"{}><is><t xml:space="preserve">{}</t></is></c>'.format(reference, style_attribute, escape(text))

    def _translate_formula(self, formula: str, output_column: int, source_rows: Mapping[int, str], forecast_rows: Mapping[str, int]) -> str:
        def replace(match: re.Match) -> str:
            source_row = int(match.group(1)); line = source_rows.get(source_row)
            if line not in forecast_rows:
                raise ValueError("Formula references unmapped source row {}".format(source_row))
            return "{}{}".format(self._column(output_column), forecast_rows[line])
        return CELL_REFERENCE.sub(replace, formula.lstrip("="))

    def _worksheet(self, dimension: str, rows: Sequence[str], freeze_row: int, widths: Sequence[float], merges: Sequence[str] = ()) -> str:
        columns = "".join('<col min="{0}" max="{0}" width="{1}" customWidth="1"/>'.format(index + 1, width) for index, width in enumerate(widths))
        merge_xml = '<mergeCells count="{}">{}</mergeCells>'.format(len(merges), "".join('<mergeCell ref="{}"/>'.format(item) for item in merges)) if merges else ""
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><dimension ref="{}"/><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="{}" topLeftCell="A{}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>{}</cols><sheetData>{}</sheetData>{}</worksheet>'.format(dimension, freeze_row, freeze_row + 1, columns, "".join(rows), merge_xml)

    def _display(self, value: Any) -> str:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return "" if value is None else str(value)

    def _fiscal_period_indexes(self, periods: Sequence[str], fiscal_year_start_month: int) -> Mapping[str, list[int]]:
        indexes: dict[str, list[int]] = {}
        for index, period in enumerate(periods):
            indexes.setdefault(fiscal_year_label(period, fiscal_year_start_month), []).append(index)
        return indexes

    def _fiscal_calendar_label(self, fiscal_year_start_month: int) -> str:
        months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        end_month = months[(fiscal_year_start_month - 2) % 12]
        return "{}–{}".format(months[fiscal_year_start_month - 1], end_month)

    def _unit_label(self, unit: Any) -> str:
        labels = {"INR_lakhs": "INR lakhs", "INR_crore": "INR crore", "USD_millions": "USD millions", "USD_billions": "USD billions", "recorded_sales_units": "recorded sales units"}
        return labels.get(str(unit), str(unit or "unit not established"))

    def _column(self, index: int) -> str:
        output = ""
        while index:
            index, remainder = divmod(index - 1, 26); output = chr(65 + remainder) + output
        return output

    def _content_types(self, sheet_count: int) -> str:
        worksheets = "".join('<Override PartName="/xl/worksheets/sheet{}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'.format(index) for index in range(1, sheet_count + 1))
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>{}<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/><Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>'.format(worksheets)

    def _root_relationships(self) -> str:
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/><Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/></Relationships>'

    def _workbook(self) -> str:
        sheets = "".join('<sheet name="{}" sheetId="{}" r:id="rId{}"/>'.format(name, index, index) for index, name in enumerate(self.SHEET_NAMES, 1))
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{}</sheets><calcPr calcId="191029" fullCalcOnLoad="1" forceFullCalc="1"/></workbook>'.format(sheets)

    def _workbook_relationships(self, sheet_count: int) -> str:
        worksheets = "".join('<Relationship Id="rId{}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{}.xml"/>'.format(index, index) for index in range(1, sheet_count + 1))
        styles = '<Relationship Id="rId{}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'.format(sheet_count + 1)
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{}{}</Relationships>'.format(worksheets, styles)

    def _styles(self) -> str:
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="2"><numFmt numFmtId="164" formatCode="#\,##0.0;[Red](#\,##0.0);-"/><numFmt numFmtId="165" formatCode="0.0%;[Red](0.0%);-"/></numFmts><fonts count="5"><font><sz val="10"/><name val="Arial"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="10"/><name val="Arial"/></font><font><b/><color rgb="FF000000"/><sz val="10"/><name val="Arial"/></font><font><color rgb="FF0000FF"/><sz val="10"/><name val="Arial"/></font><font><i/><color rgb="FF666666"/><sz val="10"/><name val="Arial"/></font></fonts><fills count="7"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF17365D"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFC6EFCE"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFEB9C"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFD9EAF7"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFFF00"/></patternFill></fill></fills><borders count="2"><border/><border><bottom style="thin"><color rgb="FF808080"/></bottom></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="10"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="0" fontId="2" fillId="3" borderId="0" xfId="0" applyFont="1" applyFill="1"/><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1"/></xf><xf numFmtId="0" fontId="2" fillId="4" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment wrapText="1"/></xf><xf numFmtId="0" fontId="3" fillId="6" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment wrapText="1"/></xf><xf numFmtId="0" fontId="2" fillId="5" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/><xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment wrapText="1"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'

    def _core(self) -> str:
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Financial Forecast</dc:title><dc:creator>Financial Forecasting Engine</dc:creator></cp:coreProperties>'

    def _app(self) -> str:
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Financial Forecasting Engine</Application></Properties>'
