"""End-to-end parser-integrated financial forecasting orchestration."""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .backtesting import RollingBacktester
from .classification import RowClassifier
from .constraints import ConstraintEngine, Reconciler
from .eligibility import EligibilityPolicy
from .ensemble import AdaptiveEnsemble
from .features import SeriesProfiler
from .graph import DependencyGraph, FormulaEvaluator
from .history import HistoryMerger, build_series
from .parser_adapter import ParserAdapter
from .plausibility import ForecastPolicy, ScenarioPlanner, plausibility_checks, predictive_status
from .reconstruction import FinancialReconstructor
from .schemas import CheckResult, EnsembleComponent, GraphData, MetricSet, ModelEvaluation, RowRole, SeriesClass, SeriesData
from .utils import future_months, jsonable, mean, rounded, stdev


LOGGER = logging.getLogger(__name__)


class ForecastEngine:
    """Forecast direct inputs, reconstruct accounting rows, and verify output."""

    def __init__(self, parser_adapter: Optional[ParserAdapter] = None, policy: Optional[ForecastPolicy] = None) -> None:
        self.parser_adapter = parser_adapter or ParserAdapter()
        self.policy = policy or ForecastPolicy()

    def run(
        self,
        sources: Sequence[Path],
        horizon: int = 12,
        entity_ids: Optional[Sequence[str]] = None,
        sales_growth: Optional[float] = None,
        ratio_bounds: Optional[Mapping[str, Tuple[float, float]]] = None,
        annual_assumptions: Optional[Mapping[str, float]] = None,
        growth_led: bool = True,
    ) -> Dict[str, Any]:
        if horizon <= 0 or horizon > 60: raise ValueError("Forecast horizon must be between 1 and 60 months")
        if sales_growth is not None and sales_growth <= -1.0: raise ValueError("Sales growth must be greater than -100%")
        if sales_growth is not None:
            growth_led = False
        if not sources: raise ValueError("At least one parser JSON or XLSX source is required")
        annual_assumptions = dict(annual_assumptions or {})
        for line_item_id, amount in annual_assumptions.items():
            if not isinstance(amount, (int, float)) or not math.isfinite(float(amount)) or float(amount) < 0:
                raise ValueError("Annual assumption for '{}' must be a finite non-negative number".format(line_item_id))
        entity_ids = list(entity_ids or [])
        if entity_ids and len(entity_ids) not in {1, len(sources)}: raise ValueError("Provide one entity ID or one per input source")
        datasets = []
        for index, source in enumerate(sources):
            entity_id = entity_ids[index] if len(entity_ids) == len(sources) else (entity_ids[0] if entity_ids else None)
            datasets.append(self.parser_adapter.canonicalize(Path(source), entity_id))
        source_metadata = self._validate_source_datasets(datasets)
        datasets = self._eligible_datasets(datasets)
        history = HistoryMerger().merge(datasets); graph = DependencyGraph().build(history); reconstructor = FinancialReconstructor(graph)
        entities = sorted({observation.entity_id for observation in history.observations}); entity_results = {}
        for entity_id in entities:
            entity_results[entity_id] = self._forecast_entity(entity_id, history, graph, reconstructor, horizon, sales_growth, ratio_bounds or {}, annual_assumptions, source_metadata[entity_id], growth_led)
        payload = {
            "forecastConfiguration": {"forecastHorizonMonths": horizon, "frequency": "monthly", "entities": entities, "inputFiles": [str(Path(source)) for source in sources], "annualAssumptions": annual_assumptions, "growthLed": growth_led, "sourceMetadataByEntity": source_metadata},
            "dataQuality": {"missingPeriods": history.missing_periods, "conflicts": jsonable(history.conflicts), "warnings": history.warnings},
            "dependencyGraph": {"topologicalOrder": graph.topological_order, "nodes": jsonable(graph.nodes)},
            "entities": entity_results,
            "sourceLineage": jsonable(history.observations),
            "validation": {
                "allEntitiesPassed": all(result["validation"]["passed"] for result in entity_results.values()),
                "allEntitiesAccountingPassed": all(result["validation"]["passed"] for result in entity_results.values()),
                "predictiveStatuses": {entity: result["predictiveValidation"]["status"] for entity, result in entity_results.items()},
                "checksRun": sum(result["validation"]["checksRun"] for result in entity_results.values()),
            },
            "warnings": sorted(set(history.warnings + [warning for result in entity_results.values() for warning in result["warnings"]])),
            "assumptions": [
                "Reported inputs are forecast directly; formula-derived rows are reconstructed.",
                "The raw statistical extrapolation is reported as the aggressive scenario unless an explicit Sales growth assumption is supplied.",
                "Blank inputs remain explicit low-confidence assumed-zero cases; they are not represented as reported zeroes.",
                "Seasonal models require at least 24 observed months.",
            ] + (["Growth-led short-history mode: Base Sales uses a cautious 25% blend of the raw ensemble only when exactly one complete annual cycle is available."] if growth_led else [])
              + (["Sales annual growth override: {:.4f}".format(sales_growth)] if sales_growth is not None else [])
              + (["Manual annual line-item assumptions are spread evenly across forecast months: {}".format(annual_assumptions)] if annual_assumptions else []),
        }
        return payload

    def _forecast_entity(self, entity_id, history, graph, reconstructor, horizon, sales_growth, ratio_bounds, annual_assumptions, source_metadata, growth_led):
        entity_observations = [item for item in history.observations if item.entity_id == entity_id]
        entity_history = replace(history, observations=entity_observations)
        preliminary = build_series(entity_history); profiles = {line: SeriesProfiler().profile(series) for (_, line), series in preliminary.items()}
        classifications = RowClassifier().classify_all(graph, profiles)
        series_map = build_series(entity_history, classifications)
        sales_id = self._sales_id(graph, classifications); sales_series = series_map.get((entity_id, sales_id)) if sales_id else None
        if not series_map: raise ValueError("No series for entity '{}'".format(entity_id))
        last_period = max(period for series in series_map.values() for period in series.periods); periods = future_months(last_period, horizon)
        direct_forecasts: Dict[str, List[float]] = {}; model_diagnostics: Dict[str, Any] = {}; residual_scales: Dict[str, float] = {}; warnings: List[str] = []
        forecast_statuses: Dict[str, str] = {}
        direct_nodes = [node for node in graph.nodes.values() if node.role == RowRole.REPORTED_INPUT]
        direct_nodes.sort(key=lambda node: (0 if node.line_item_id == sales_id else 1, graph.topological_order.index(node.line_item_id)))
        for node in direct_nodes:
            series = series_map.get((entity_id, node.line_item_id))
            observed = series.observed() if series else []
            if not observed and node.line_item_id in annual_assumptions:
                annual_amount = float(annual_assumptions[node.line_item_id])
                direct_forecasts[node.line_item_id] = [rounded(annual_amount / 12.0)] * horizon
                residual_scales[node.line_item_id] = 0.0
                forecast_statuses[node.line_item_id] = "manual_annual_assumption"
                model_diagnostics[node.line_item_id] = self._manual_assumption_diagnostic(node.line_item_id, annual_amount, len(series.values) if series else 0)
                continue
            if series is None:
                warnings.append("Missing history for '{}'; explicit assumed-zero policy used".format(node.line_item_id))
                direct_forecasts[node.line_item_id] = [0.0] * horizon
                forecast_statuses[node.line_item_id] = "assumed_zero_due_to_no_history"
                model_diagnostics[node.line_item_id] = self._no_history_diagnostic(node.line_item_id)
                continue
            if node.line_item_id == sales_id and sales_growth is not None:
                observed = series.observed(); last = observed[-1] if observed else 0.0
                forecast = [last * (1 + sales_growth) ** ((step + 1) / 12.0) for step in range(horizon)]
                direct_forecasts[node.line_item_id] = forecast; residual_scales[node.line_item_id] = stdev(observed[-12:])
                forecast_statuses[node.line_item_id] = "user_assumption"
                model_diagnostics[node.line_item_id] = {
                    "selectedMethod": "user_growth_assumption", "annualGrowth": sales_growth,
                    "components": [], "confidence": self._confidence(profiles[node.line_item_id]),
                    "forecastStatus": "user_assumption", "trainingHistoryMonths": len(series.values),
                    "observedHistoryMonths": len(observed), "backtestPeriods": None,
                    "structuralBreakWarning": profiles[node.line_item_id].structural_break,
                    "assumptions": ["User-supplied annual Sales growth controls the base case."],
                }
                continue
            context = {}
            if node.line_item_id != sales_id and sales_series and sales_id in direct_forecasts:
                context = {"driver_history": sales_series, "driver_future": direct_forecasts[sales_id]}
            forecast, diagnostic, scale, model_warnings = self._forecast_series(series, horizon, context)
            direct_forecasts[node.line_item_id] = forecast; model_diagnostics[node.line_item_id] = diagnostic; residual_scales[node.line_item_id] = scale; warnings.extend(model_warnings)
            forecast_statuses[node.line_item_id] = diagnostic["forecastStatus"]

        for node in graph.nodes.values():
            if node.role != RowRole.UNRESOLVED:
                continue
            series = series_map.get((entity_id, node.line_item_id)); observed = series.observed() if series else []
            if observed:
                direct_forecasts[node.line_item_id] = [observed[-1]] * horizon
                residual_scales[node.line_item_id] = stdev(observed[-12:])
                forecast_statuses[node.line_item_id] = "preserved_unresolved_excluded_from_financial_formulas"
                model_diagnostics[node.line_item_id] = {
                    "selectedMethod": "last_value_preservation", "components": [], "confidence": "low",
                    "forecastStatus": forecast_statuses[node.line_item_id],
                    "trainingHistoryMonths": len(series.values), "observedHistoryMonths": len(observed),
                    "backtestPeriods": None, "structuralBreakWarning": profiles[node.line_item_id].structural_break,
                    "assumptions": ["Source row is unlabeled and excluded from accounting formulas; the last reported value is preserved pending classification."],
                }
                warnings.append("{} is unlabeled; value preserved but excluded from financial formulas".format(node.line_item_id))
            else:
                forecast_statuses[node.line_item_id] = "unresolved_no_history"

        scenario_inputs, policy_adjustments, scenario_methodology = ScenarioPlanner(self.policy).build(
            entity_id, direct_forecasts, classifications, series_map, sales_id, periods,
            reconstructor, graph, sales_growth, model_diagnostics.get(sales_id, {}) if sales_id else {}, growth_led,
        )
        line_adjustments = {}
        for line_item_id, raw_values in direct_forecasts.items():
            before = sum(raw_values[:12]); after = sum(scenario_inputs["base"].get(line_item_id, [])[:12])
            line_adjustments[line_item_id] = {
                "period": "first_12_forecast_months",
                "preGuardrailForecastTotal": rounded(before),
                "postGuardrailForecastTotal": rounded(after),
                "guardrailAdjustmentAmount": rounded(after - before),
                "guardrailAdjustmentPercentage": rounded(after / before - 1.0) if abs(before) > 1e-12 else None,
            }
            if line_item_id in model_diagnostics:
                model_diagnostics[line_item_id].update(line_adjustments[line_item_id])
        scenario_methodology["lineItemAdjustments"] = line_adjustments
        adjustments = list(policy_adjustments); scenarios = {}
        for scenario_name, scenario_direct in scenario_inputs.items():
            adjusted, scenario_adjustments = ConstraintEngine().apply(entity_id, scenario_direct, periods, classifications, ratio_bounds, sales_id)
            adjustments.extend(scenario_adjustments)
            scenarios[scenario_name], scenario_warnings = reconstructor.reconstruct(adjusted, horizon)
            warnings.extend(scenario_warnings)
        base = scenarios["base"]
        fiscal_year_start_month = int(source_metadata.get("fiscalYearStartMonth", 4))
        annual = {name: reconstructor.annual_summaries(values, periods, fiscal_year_start_month) for name, values in scenarios.items()}
        horizon_summaries = {name: reconstructor.horizon_summary(values) for name, values in scenarios.items()}
        next_twelve_summaries = {name: reconstructor.horizon_summary(values, 12) for name, values in scenarios.items()}
        checks = Reconciler(graph).check(base, periods, annual["base"], fiscal_year_start_month)
        checks.extend(self._horizon_checks(graph, scenarios, horizon_summaries, next_twelve_summaries, sales_id, horizon))
        checks.append(CheckResult("source_currency_unit_match", True, source_metadata["primaryUnit"], source_metadata["primaryUnit"], 0.0, "sourceMetadata.primaryUnit", "Source currency and all amount units were validated before forecasting."))
        intervals = self._intervals(base, periods, residual_scales, profiles, series_map, entity_id, forecast_statuses)
        for line_item_id, node in graph.nodes.items():
            if line_item_id in model_diagnostics:
                model_diagnostics[line_item_id]["driverConstraints"] = self._constraints_for_line(line_item_id, classifications, scenario_methodology)
                continue
            if node.role in {RowRole.CALCULATED_AMOUNT, RowRole.CALCULATED_PERCENTAGE}:
                model_diagnostics[line_item_id] = {
                    "selectedMethod": "formula_reconstruction", "formula": node.formula,
                    "components": [], "confidence": "derived", "forecastStatus": "formula_derived",
                    "trainingHistoryMonths": len(series_map.get((entity_id, line_item_id)).values) if series_map.get((entity_id, line_item_id)) else 0,
                    "observedHistoryMonths": len(series_map.get((entity_id, line_item_id)).observed()) if series_map.get((entity_id, line_item_id)) else 0,
                    "backtestPeriods": None, "structuralBreakWarning": False,
                    "assumptions": ["Reconstructed from parser-preserved accounting formula."],
                    "driverConstraints": [],
                }
                forecast_statuses[line_item_id] = "formula_derived"
        plausibility = plausibility_checks(entity_id, scenarios, series_map, sales_id, graph, self.policy)
        for check in plausibility:
            if check["status"] == "REVIEW":
                warnings.append("{} {} requires review: actual {}, threshold {}".format(check["scenario"], check["name"], check["actual"], check["threshold"]))
        history_months = max(profile.history_months for profile in profiles.values())
        evidence = predictive_status(history_months, sum(profile.confirmed_structural_break for profile in profiles.values()), sum(bool(item.get("backtest")) for item in model_diagnostics.values()), self.policy.short_history_months)
        profile_payload = {line: jsonable(profile) for line, profile in profiles.items()}
        return {
            "historyProfile": {"historyMonths": history_months, "series": profile_payload},
            "seriesClassifications": {line: category.value for line, category in classifications.items()},
            "lineItemModels": model_diagnostics,
            "forecastStatusByLineItem": forecast_statuses,
            "forecastPeriods": periods,
            "forecast": {"base": intervals, "conservative": self._scenario_payload(scenarios["conservative"], periods), "aggressive": self._scenario_payload(scenarios["aggressive"], periods)},
            "annualSummaries": annual,
            "forecastHorizonSummaries": horizon_summaries,
            "nextTwelveMonthsSummaries": next_twelve_summaries,
            "sourceMetadata": source_metadata,
            "scenarioMethodology": scenario_methodology,
            "plausibility": {"checks": plausibility, "requiresReview": any(check["status"] == "REVIEW" for check in plausibility)},
            "predictiveValidation": evidence,
            "adjustments": jsonable(adjustments),
            "validation": {"scope": "accounting_spreadsheet_and_source_semantics", "passed": all(check.passed for check in checks), "checksRun": len(checks), "checks": jsonable(checks)},
            "warnings": sorted(set(warnings)),
        }

    def _forecast_series(self, series: SeriesData, horizon: int, context: Mapping[str, Any]):
        observed = series.observed(); warnings = []
        if not observed:
            return [0.0] * horizon, self._no_history_diagnostic(series.line_item_id, len(series.values)), 0.0, ["{} has no observed history; explicit assumed-zero policy used".format(series.line_item_id)]
        policy = EligibilityPolicy(); names = policy.eligible(series, context); evaluations, forecasts = [], {}
        backtester = RollingBacktester(horizons=tuple(h for h in (1, 3, 6, 12, 24) if h < len(series.values)))
        for name in names:
            try:
                evaluation = backtester.evaluate(name, series, context); model = policy.create(name).fit(series, context); forecasts[name] = model.predict(horizon, context); evaluation.diagnostics.update(model.diagnostics()); evaluations.append(evaluation)
            except (ValueError, ArithmeticError) as error:
                warnings.append("{}:{} excluded: {}".format(series.line_item_id, name, error))
        if not evaluations:
            model = policy.create("last_value").fit(series, context); forecast = model.predict(horizon, context)
            diagnostic = {
                "selectedMethod": "last_value_fallback",
                "components": [{"model": "last_value", "weightMonths1To3": 1.0, "weightMonths4To12": 1.0, "weightMonths13To24": 1.0}],
                "confidence": "low", "forecastStatus": "model_forecast_low_evidence", "backtest": None,
                "trainingHistoryMonths": len(series.values), "observedHistoryMonths": len(observed),
                "backtestPeriods": None, "naiveBaselineComparison": None,
                "structuralBreakWarning": SeriesProfiler().profile(series).structural_break,
                "smoothForecastWarning": len(set(rounded(value) for value in forecast)) <= 2,
                "assumptions": ["No eligible candidate produced rolling-origin evidence; last reported value used."],
            }
            return forecast, diagnostic, stdev(observed[-12:]), warnings
        components = AdaptiveEnsemble().components(evaluations); forecast = AdaptiveEnsemble().combine(forecasts, components, horizon); best = min(evaluations, key=lambda item: item.metrics.wape)
        profile = SeriesProfiler().profile(series)
        baseline = next((item for item in evaluations if item.model_name == "last_value"), None)
        diagnostic = {
            "selectedMethod": "ensemble" if len(components) > 1 else components[0].model_name,
            "components": jsonable(components), "bestBacktestModel": best.model_name,
            "backtest": jsonable({item.model_name: item for item in evaluations}),
            "selectedBacktestMetrics": jsonable(best.metrics),
            "confidence": self._confidence(profile), "forecastStatus": "model_forecast",
            "trainingHistoryMonths": len(series.values), "observedHistoryMonths": len(observed),
            "backtestPeriods": {
                "start": best.diagnostics.get("firstTestPeriod"), "end": best.diagnostics.get("lastTestPeriod"),
                "folds": best.diagnostics.get("folds", 0), "minimumTrainingSize": best.diagnostics.get("minimumTrainingSize"),
                "testObservationsCovered": best.diagnostics.get("testObservationsCovered"), "horizonsTested": best.diagnostics.get("horizonsTested", []),
            },
            "naiveBaselineComparison": {
                "baselineModel": "last_value", "baselineWape": baseline.metrics.wape,
                "selectedWape": best.metrics.wape, "wapeImprovement": rounded(baseline.metrics.wape - best.metrics.wape),
            } if baseline else None,
            "structuralBreakWarning": profile.structural_break,
            "strongTrend": profile.strong_trend, "growthAcceleration": profile.growth_acceleration,
            "levelShift": profile.level_shift, "varianceShift": profile.variance_shift,
            "confirmedStructuralBreak": profile.confirmed_structural_break,
            "smoothForecastWarning": self._smooth(forecast),
            "assumptions": ["Candidate weights are based on rolling-origin WAPE with a naïve-baseline floor."],
        }
        return [rounded(value) for value in forecast], diagnostic, max(best.metrics.rmse, stdev(observed[-12:]) * 0.25), warnings

    def _sales_id(self, graph: GraphData, classifications: Mapping[str, SeriesClass]) -> Optional[str]:
        candidates = [line for line, node in graph.nodes.items() if node.role == RowRole.REPORTED_INPUT and classifications.get(line) == SeriesClass.REVENUE]
        return next((line for line in candidates if "sales_gross" in line), candidates[0] if candidates else None)

    def _intervals(self, base, periods, residual_scales, profiles, series_map, entity_id, forecast_statuses):
        output = {}
        for line, values in base.items():
            historical = series_map.get((entity_id, line)); fallback = stdev(historical.observed()[-12:]) if historical else 0.0
            scale = max(residual_scales.get(line, fallback), mean([abs(float(value)) for value in values if value is not None]) * 0.02 if any(value is not None for value in values) else 0.0)
            missing = profiles.get(line).missing_percentage if line in profiles else 0.0; points = []
            for index, (period, value) in enumerate(zip(periods, values), 1):
                status = forecast_statuses.get(line, "formula_derived")
                confidence = "derived" if status == "formula_derived" else ("management" if status == "manual_annual_assumption" else ("low" if "assumed_zero" in status or "unresolved" in status else self._confidence(profiles[line]) if line in profiles else "low"))
                if value is None: points.append({"period": period, "value": None, "lower80": None, "upper80": None, "lower95": None, "upper95": None, "forecastStatus": status, "confidence": confidence}); continue
                sigma = scale * math.sqrt(index) * (1 + missing)
                points.append({"period": period, "value": rounded(value), "lower80": rounded(value - 1.281552 * sigma), "upper80": rounded(value + 1.281552 * sigma), "lower95": rounded(value - 1.959964 * sigma), "upper95": rounded(value + 1.959964 * sigma), "forecastStatus": status, "confidence": confidence})
            output[line] = points
        return output

    def _scenario_payload(self, forecast, periods): return {line: [{"period": period, "value": value} for period, value in zip(periods, values)] for line, values in forecast.items()}
    def _confidence(self, profile):
        if profile.history_months >= 36 and profile.missing_percentage < 0.05 and not profile.structural_break: return "high"
        if profile.history_months >= 12 and profile.missing_percentage < 0.20: return "medium"
        return "low"

    def _no_history_diagnostic(self, line_item_id: str, history_months: int = 0) -> Dict[str, Any]:
        return {
            "selectedMethod": "assumed_zero_due_to_no_history", "components": [], "confidence": "low",
            "forecastStatus": "assumed_zero_due_to_no_history", "reason": "No reported values are available; blanks are not evidence of reported zero.",
            "trainingHistoryMonths": history_months, "observedHistoryMonths": 0,
            "backtestPeriods": None, "naiveBaselineComparison": None, "structuralBreakWarning": False,
            "smoothForecastWarning": True,
            "assumptions": ["Forecast is numerically zero only to keep accounting formulas computable; management input is required."],
        }

    def _manual_assumption_diagnostic(self, line_item_id: str, annual_amount: float, history_months: int = 0) -> Dict[str, Any]:
        return {
            "selectedMethod": "manual_annual_assumption", "components": [], "confidence": "management",
            "forecastStatus": "manual_annual_assumption", "annualAmount": rounded(annual_amount),
            "reason": "Management-supplied annual amount replaces an otherwise blank input row.",
            "trainingHistoryMonths": history_months, "observedHistoryMonths": 0,
            "backtestPeriods": None, "naiveBaselineComparison": None, "structuralBreakWarning": False,
            "strongTrend": False, "growthAcceleration": False, "levelShift": False,
            "varianceShift": False, "confirmedStructuralBreak": False, "smoothForecastWarning": True,
            "assumptions": ["Annual amount {:.2f} is spread evenly at {:.2f} per month; replace with a monthly plan when available.".format(annual_amount, annual_amount / 12.0)],
        }

    def _constraints_for_line(self, line_item_id, classifications, methodology):
        category = classifications.get(line_item_id, SeriesClass.UNKNOWN)
        names = []
        for guardrail in methodology.get("guardrails", []):
            name = guardrail["name"]
            if line_item_id == self._constraint_sales_id(classifications) and "sales" in name:
                names.append(guardrail)
            elif category in {SeriesClass.VARIABLE_COST, SeriesClass.SEMI_VARIABLE_COST} and "cost_ratio" in name:
                names.append(guardrail)
            elif category == SeriesClass.FIXED_COST and "fixed_cost" in name:
                names.append(guardrail)
        return names

    def _constraint_sales_id(self, classifications):
        return next((line for line, category in classifications.items() if category == SeriesClass.REVENUE and "sales_gross" in line), None)

    def _smooth(self, values):
        if len(values) < 4:
            return True
        changes = [float(values[index]) - float(values[index - 1]) for index in range(1, len(values))]
        return all(change >= 0 for change in changes) or all(change <= 0 for change in changes)

    def _validate_source_datasets(self, datasets):
        by_entity: Dict[str, Dict[str, Any]] = {}
        for dataset in datasets:
            entity_id = str(dataset.metadata.get("entityId"))
            metadata = dict(dataset.metadata.get("statementMetadata") or {})
            observation_type = metadata.get("historyObservationType", "genuine_monthly")
            if observation_type == "synthetic_allocated" or metadata.get("monthlyObservationsEligibleForForecasting") is False:
                raise ValueError(
                    "Entity '{}' uses synthetic monthly allocations derived from annual totals. Monthly models, backtests, structural-break tests, and confidence intervals are prohibited. Provide genuine quarterly filings (preferably 12–20 quarters), 5–10 annual periods, or genuine monthly operating data.".format(entity_id)
                )
            currency, primary_unit = metadata.get("currency"), metadata.get("primaryUnit")
            if not currency or not primary_unit:
                raise ValueError("Entity '{}' is missing source currency or primary-unit metadata".format(entity_id))
            allowed_units = {str(primary_unit), "ratio"}
            if metadata.get("memorandumUnit"):
                allowed_units.add(str(metadata["memorandumUnit"]))
            actual_units = {observation.unit for observation in dataset.observations}
            if not actual_units.issubset(allowed_units):
                raise ValueError("Entity '{}' source unit mismatch: metadata allows {}, observations contain {}".format(entity_id, sorted(allowed_units), sorted(actual_units)))
            entity_metadata = {
                "currency": str(currency), "primaryUnit": str(primary_unit),
                "memorandumUnit": metadata.get("memorandumUnit"),
                "historyObservationType": str(observation_type),
                "sourceDataFrequency": metadata.get("sourceDataFrequency", "monthly"),
                "sourceUnitNote": metadata.get("sourceUnitNote"),
                "sourceReference": metadata.get("sourceReference"),
                "forecastScope": metadata.get("forecastScope", "full_pnl"),
                "fiscalYearStartMonth": int(metadata.get("fiscalYearStartMonth", 4)),
                "fiscalCalendarEvidence": metadata.get("fiscalCalendarEvidence", "default_apr_mar_no_declared_fiscal_period"),
                "sourceFiles": [str(dataset.metadata.get("sourceFile"))],
                "sourceFiscalCalendars": [{
                    "sourceFile": str(dataset.metadata.get("sourceFile")),
                    "fiscalYearStartMonth": int(metadata.get("fiscalYearStartMonth", 4)),
                    "latestPeriod": max(dataset.metadata.get("monthlyPeriods") or [""]),
                }],
            }
            existing = by_entity.get(entity_id)
            if existing:
                if (existing["currency"], existing["primaryUnit"], existing.get("memorandumUnit"), existing.get("forecastScope")) != (entity_metadata["currency"], entity_metadata["primaryUnit"], entity_metadata.get("memorandumUnit"), entity_metadata.get("forecastScope")):
                    raise ValueError("Entity '{}' has inconsistent currency, unit, or scope metadata across source files".format(entity_id))
                existing["sourceFiles"].extend(entity_metadata["sourceFiles"])
                existing["sourceFiscalCalendars"].extend(entity_metadata["sourceFiscalCalendars"])
                latest_calendar = max(existing["sourceFiscalCalendars"], key=lambda item: (item["latestPeriod"], item["sourceFile"]))
                fiscal_starts = {item["fiscalYearStartMonth"] for item in existing["sourceFiscalCalendars"]}
                existing["fiscalYearStartMonth"] = latest_calendar["fiscalYearStartMonth"]
                if len(fiscal_starts) > 1:
                    existing["fiscalCalendarEvidence"] = "transition_uses_latest_source_fiscal_calendar"
                    existing["fiscalCalendarTransition"] = True
            else:
                by_entity[entity_id] = entity_metadata
        return by_entity

    def _eligible_datasets(self, datasets):
        """Exclude explicitly synthetic line items from a documented partial-scope forecast."""
        filtered = []
        for dataset in datasets:
            scope = dataset.metadata.get("statementMetadata", {}).get("forecastScope", "full_pnl")
            if scope != "sales_only":
                filtered.append(dataset)
                continue
            eligible = {line for line, metadata in dataset.line_items.items() if metadata.get("forecastEligible")}
            if not eligible:
                raise ValueError("Entity '{}' has no genuine monthly line item eligible for Sales-only forecasting".format(dataset.metadata.get("entityId")))
            excluded = sorted(set(dataset.line_items) - eligible)
            metadata = dict(dataset.metadata)
            warnings = list(dataset.warnings) + [
                "Sales-only forecast scope: excluded {} synthetic reconciled P&L line items; only genuine Sales history is modeled.".format(len(excluded))
            ]
            filtered.append(type(dataset)(
                [item for item in dataset.observations if item.line_item_id in eligible],
                metadata,
                {line: details for line, details in dataset.line_items.items() if line in eligible},
                warnings,
            ))
        return filtered

    def _horizon_checks(self, graph, scenarios, horizon_summaries, next_twelve_summaries, sales_id, horizon):
        checks: List[CheckResult] = []
        evaluator = FormulaEvaluator(graph)
        key_lines = [line for line in (sales_id, "total_sales_amount", "gross_margin_amount", "gross_margin_percent", "ebitda_amount", "ebitda_margin_percent", "profit_before_tax_pbt_amount", "pbt_percent") if line and line in graph.nodes]
        for scenario, forecast in scenarios.items():
            for line in key_lines:
                actual_horizon = horizon_summaries[scenario].get(line)
                actual_next_twelve = next_twelve_summaries[scenario].get(line)
                if graph.nodes[line].role == RowRole.CALCULATED_PERCENTAGE and graph.nodes[line].formula:
                    try:
                        horizon_value = evaluator.evaluate(graph.nodes[line].formula, {key: float(value) for key, value in horizon_summaries[scenario].items() if value is not None})
                        next_twelve_value = evaluator.evaluate(graph.nodes[line].formula, {key: float(value) for key, value in next_twelve_summaries[scenario].items() if value is not None})
                        expected_horizon = rounded(horizon_value) if horizon_value is not None else None
                        expected_next_twelve = rounded(next_twelve_value) if next_twelve_value is not None else None
                    except (ArithmeticError, ValueError, ZeroDivisionError):
                        expected_horizon = expected_next_twelve = None
                else:
                    expected_horizon = rounded(sum(float(value) for value in forecast.get(line, []) if value is not None))
                    expected_next_twelve = rounded(sum(float(value) for value in forecast.get(line, [])[:12] if value is not None))
                checks.append(CheckResult("forecast_horizon_total", actual_horizon is not None and expected_horizon is not None and abs(float(actual_horizon) - float(expected_horizon)) <= 1e-6, actual_horizon, expected_horizon, 1e-6, "{}.forecastHorizonSummaries.{}".format(scenario, line), "Complete {}-month amount total or ratio reconstructed from complete-horizon amounts.".format(horizon)))
                checks.append(CheckResult("next_twelve_months_total", actual_next_twelve is not None and expected_next_twelve is not None and abs(float(actual_next_twelve) - float(expected_next_twelve)) <= 1e-6, actual_next_twelve, expected_next_twelve, 1e-6, "{}.nextTwelveMonthsSummaries.{}".format(scenario, line), "Decision-use amount total or reconstructed margin; never a partial fiscal-year bucket."))
        if sales_id:
            totals = [next_twelve_summaries[name].get(sales_id) for name in ("conservative", "base", "aggressive")]
            ordered = all(value is not None for value in totals) and float(totals[0]) <= float(totals[1]) + 1e-6 and float(totals[1]) <= float(totals[2]) + 1e-6
            checks.append(CheckResult("scenario_ordering_full_horizon", ordered, totals, "conservative <= base <= aggressive", 0.0, "nextTwelveMonthsSummaries.{}.{}".format("allScenarios", sales_id), "Ordering is evaluated on complete next-12-month totals."))
        return checks
