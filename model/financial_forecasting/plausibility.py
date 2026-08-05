"""Scenario calibration and business-plausibility diagnostics.

The statistical model is deliberately kept separate from this policy layer.
The raw extrapolation remains available as the aggressive case, while the
default base and conservative cases apply visible, configurable guardrails.
"""

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .reconstruction import FinancialReconstructor
from .schemas import Adjustment, GraphData, RowRole, SeriesClass, SeriesData
from .utils import rounded


@dataclass(frozen=True)
class ForecastPolicy:
    """Default management guardrails used when no explicit plan is supplied."""

    short_history_months: int = 24
    base_first_year_sales_growth_cap: float = 1.00
    conservative_first_year_sales_growth_cap: float = 0.75
    base_later_year_sales_growth_cap: float = 0.40
    conservative_later_year_sales_growth_cap: float = 0.20
    base_monthly_sales_growth_cap: float = 0.04
    conservative_monthly_sales_growth_cap: float = 0.025
    base_cost_ratio_efficiency_cap: float = 0.10
    conservative_cost_ratio_efficiency_cap: float = 0.05
    base_fixed_cost_growth_floor: float = 0.05
    conservative_fixed_cost_growth_floor: float = 0.08
    base_gross_margin_expansion_cap: float = 0.025
    conservative_gross_margin_expansion_cap: float = 0.01
    growth_model_prior_months: int = 48
    base_later_year_growth_persistence: float = 0.35
    conservative_later_year_growth_persistence: float = 0.25

    def __post_init__(self) -> None:
        if self.short_history_months <= 0:
            raise ValueError("short_history_months must be positive")
        if self.growth_model_prior_months <= 0:
            raise ValueError("growth_model_prior_months must be positive")
        percentages = {
            "base_first_year_sales_growth_cap": self.base_first_year_sales_growth_cap,
            "conservative_first_year_sales_growth_cap": self.conservative_first_year_sales_growth_cap,
            "base_later_year_sales_growth_cap": self.base_later_year_sales_growth_cap,
            "conservative_later_year_sales_growth_cap": self.conservative_later_year_sales_growth_cap,
            "base_monthly_sales_growth_cap": self.base_monthly_sales_growth_cap,
            "conservative_monthly_sales_growth_cap": self.conservative_monthly_sales_growth_cap,
            "base_fixed_cost_growth_floor": self.base_fixed_cost_growth_floor,
            "conservative_fixed_cost_growth_floor": self.conservative_fixed_cost_growth_floor,
            "base_gross_margin_expansion_cap": self.base_gross_margin_expansion_cap,
            "conservative_gross_margin_expansion_cap": self.conservative_gross_margin_expansion_cap,
            "base_later_year_growth_persistence": self.base_later_year_growth_persistence,
            "conservative_later_year_growth_persistence": self.conservative_later_year_growth_persistence,
        }
        if any(value < 0 for value in percentages.values()):
            raise ValueError("Forecast policy growth and margin guardrails cannot be negative")
        if self.base_later_year_growth_persistence > 1 or self.conservative_later_year_growth_persistence > 1:
            raise ValueError("Growth persistence must be in [0, 1]")
        for name, value in (("base_cost_ratio_efficiency_cap", self.base_cost_ratio_efficiency_cap), ("conservative_cost_ratio_efficiency_cap", self.conservative_cost_ratio_efficiency_cap)):
            if not 0 <= value < 1:
                raise ValueError("{} must be in [0, 1)".format(name))


class ScenarioPlanner:
    """Turn a raw statistical projection into explicit management scenarios."""

    COST_CLASSES = {
        SeriesClass.VARIABLE_COST,
        SeriesClass.SEMI_VARIABLE_COST,
        SeriesClass.FIXED_COST,
        SeriesClass.INTERMITTENT_COST,
        SeriesClass.EVENT_DRIVEN_COST,
    }

    def __init__(self, policy: Optional[ForecastPolicy] = None) -> None:
        self.policy = policy or ForecastPolicy()

    def build(
        self,
        entity_id: str,
        raw_direct: Mapping[str, Sequence[float]],
        classifications: Mapping[str, SeriesClass],
        series_map: Mapping[Tuple[str, str], SeriesData],
        sales_id: Optional[str],
        periods: Sequence[str],
        reconstructor: FinancialReconstructor,
        graph: GraphData,
        user_sales_growth: Optional[float] = None,
        sales_evidence: Optional[Mapping[str, Any]] = None,
        growth_led: bool = False,
    ) -> Tuple[Dict[str, Dict[str, List[float]]], List[Adjustment], Dict[str, Any]]:
        aggressive = {line: [float(value) for value in values] for line, values in raw_direct.items()}
        if not sales_id or sales_id not in aggressive:
            scenarios = {"base": aggressive, "conservative": dict(aggressive), "aggressive": dict(aggressive)}
            return scenarios, [], {"rawProjectionScenario": "aggressive", "guardrails": [], "salesCalibration": {}}

        sales_series = series_map.get((entity_id, sales_id))
        observed_sales = sales_series.observed() if sales_series else []
        if not observed_sales:
            scenarios = {"base": aggressive, "conservative": dict(aggressive), "aggressive": dict(aggressive)}
            return scenarios, [], {"rawProjectionScenario": "aggressive", "guardrails": [], "salesCalibration": {"reason": "No Sales history"}}

        calibration: Dict[str, Any] = {}
        if user_sales_growth is None:
            targets, evidence = self._sales_targets(aggressive[sales_id], observed_sales, sales_evidence or {}, growth_led)
            base_sales, calibration["base"] = self._calibrated_sales(
                aggressive[sales_id], observed_sales, targets["base"], self.policy.base_first_year_sales_growth_cap,
                self.policy.base_later_year_sales_growth_cap, self.policy.base_monthly_sales_growth_cap,
                self.policy.base_later_year_growth_persistence,
            )
            conservative_sales, calibration["conservative"] = self._calibrated_sales(
                aggressive[sales_id], observed_sales, targets["conservative"], self.policy.conservative_first_year_sales_growth_cap,
                self.policy.conservative_later_year_sales_growth_cap, self.policy.conservative_monthly_sales_growth_cap,
                self.policy.conservative_later_year_growth_persistence,
            )
            calibration["aggressive"] = {"method": "raw_statistical_extrapolation", "firstYearTarget": rounded(sum(aggressive[sales_id][:12]))}
            if evidence["oneCycleProjectionWeight"] > 0:
                calibration["base"]["method"] = "growth_led_one_cycle_ensemble_blend"
            calibration["evidence"] = evidence
        else:
            base_sales = list(aggressive[sales_id])
            conservative_sales = [value * 0.90 for value in base_sales]
            aggressive_sales = [value * 1.10 for value in base_sales]
            calibration["base"] = {"method": "user_growth_assumption", "annualGrowth": user_sales_growth}
            calibration["conservative"] = {"method": "90_percent_of_user_case"}
            calibration["aggressive"] = {"method": "110_percent_of_user_case"}

        adjustments: List[Adjustment] = []
        base = self._align_inputs(
            entity_id, aggressive, base_sales, classifications, series_map, sales_id, periods,
            self.policy.base_cost_ratio_efficiency_cap, self.policy.base_fixed_cost_growth_floor,
            "base", adjustments,
        )
        conservative = self._align_inputs(
            entity_id, aggressive, conservative_sales, classifications, series_map, sales_id, periods,
            self.policy.conservative_cost_ratio_efficiency_cap, self.policy.conservative_fixed_cost_growth_floor,
            "conservative", adjustments,
        )
        if user_sales_growth is not None:
            aggressive = self._align_inputs(
                entity_id, aggressive, aggressive_sales, classifications, series_map, sales_id, periods,
                self.policy.base_cost_ratio_efficiency_cap, self.policy.base_fixed_cost_growth_floor,
                "aggressive", adjustments,
            )
        base = self._cap_gross_margin(
            entity_id, base, series_map, sales_id, periods, reconstructor, graph,
            self.policy.base_gross_margin_expansion_cap, "base", adjustments,
        )
        conservative = self._cap_gross_margin(
            entity_id, conservative, series_map, sales_id, periods, reconstructor, graph,
            self.policy.conservative_gross_margin_expansion_cap, "conservative", adjustments,
        )
        guardrails = [
            {"name": "base_first_year_sales_growth_cap", "value": self.policy.base_first_year_sales_growth_cap},
            {"name": "conservative_first_year_sales_growth_cap", "value": self.policy.conservative_first_year_sales_growth_cap},
            {"name": "base_later_year_sales_growth_cap", "value": self.policy.base_later_year_sales_growth_cap},
            {"name": "conservative_later_year_sales_growth_cap", "value": self.policy.conservative_later_year_sales_growth_cap},
            {"name": "base_monthly_sales_growth_cap", "value": self.policy.base_monthly_sales_growth_cap},
            {"name": "conservative_monthly_sales_growth_cap", "value": self.policy.conservative_monthly_sales_growth_cap},
            {"name": "base_cost_ratio_efficiency_cap", "value": self.policy.base_cost_ratio_efficiency_cap},
            {"name": "conservative_cost_ratio_efficiency_cap", "value": self.policy.conservative_cost_ratio_efficiency_cap},
            {"name": "base_fixed_cost_growth_floor", "value": self.policy.base_fixed_cost_growth_floor},
            {"name": "conservative_fixed_cost_growth_floor", "value": self.policy.conservative_fixed_cost_growth_floor},
            {"name": "base_gross_margin_expansion_cap", "value": self.policy.base_gross_margin_expansion_cap},
            {"name": "conservative_gross_margin_expansion_cap", "value": self.policy.conservative_gross_margin_expansion_cap},
            {"name": "growth_model_prior_months", "value": self.policy.growth_model_prior_months},
            {"name": "base_later_year_growth_persistence", "value": self.policy.base_later_year_growth_persistence},
            {"name": "conservative_later_year_growth_persistence", "value": self.policy.conservative_later_year_growth_persistence},
        ]
        return (
            {"base": base, "conservative": conservative, "aggressive": aggressive},
            adjustments,
            {"rawProjectionScenario": "aggressive", "guardrails": guardrails, "salesCalibration": calibration},
        )

    def _calibrated_sales(
        self,
        raw: Sequence[float],
        observed: Sequence[float],
        first_year_target: float,
        first_growth_cap: float,
        later_growth_cap: float,
        monthly_growth_cap: float,
        growth_persistence: float,
    ) -> Tuple[List[float], Dict[str, Any]]:
        output: List[float] = []
        prior_year_sum = sum(observed[-12:])
        start = observed[-1]
        latest_annual_profile = [max(0.0, float(value)) for value in observed[-12:]] if len(observed) >= 12 else []
        blocks: List[Dict[str, Any]] = []
        for block_start in range(0, len(raw), 12):
            raw_block = [float(value) for value in raw[block_start:block_start + 12]]
            months = len(raw_block)
            prior_growth = blocks[-1]["actualGrowth"] if blocks else 0.0
            growth_cap = first_growth_cap if block_start == 0 else min(later_growth_cap, max(0.0, prior_growth) * growth_persistence)
            comparable_sum = prior_year_sum * months / 12.0
            cap_sum = comparable_sum * (1.0 + growth_cap)
            target_sum = min(first_year_target * months / 12.0, cap_sum) if block_start == 0 else min(sum(raw_block), cap_sum)
            if latest_annual_profile and sum(latest_annual_profile[:months]) > 1e-12:
                path = self._seasonal_profile_path(latest_annual_profile, target_sum, months)
                path_method = "seasonal_profile_annual_target"
                monthly_cap_applied = False
            else:
                path = self._geometric_path(start, target_sum, months, monthly_growth_cap)
                path_method = "geometric_run_rate_fallback"
                monthly_cap_applied = True
            output.extend(path)
            blocks.append({
                "months": months,
                "rawTotal": rounded(sum(raw_block)),
                "priorComparableTotal": rounded(comparable_sum),
                "growthCap": growth_cap,
                "targetTotal": rounded(sum(path)),
                "actualGrowth": rounded(sum(path) / comparable_sum - 1.0) if comparable_sum else None,
                "monthlyGrowthCap": monthly_growth_cap,
                "monthlyPathMethod": path_method,
                "monthlyGrowthCapApplied": monthly_cap_applied,
                "growthPersistence": growth_persistence if block_start else None,
            })
            prior_year_sum = sum(path) * 12.0 / months
            start = path[-1]
        return [rounded(value) for value in output], {"method": "evidence_weighted_run_rate_path", "blocks": blocks}

    def _seasonal_profile_path(self, profile: Sequence[float], target_sum: float, months: int) -> List[float]:
        """Allocate a calibrated annual target over the latest observed monthly shape."""
        values = [max(0.0, float(value)) for value in profile[:months]]
        denominator = sum(values)
        if months <= 0 or denominator <= 1e-12:
            return [target_sum / months] * months if months else []
        return [target_sum * value / denominator for value in values]

    def _sales_targets(
        self,
        raw: Sequence[float],
        observed: Sequence[float],
        sales_evidence: Mapping[str, Any],
        growth_led: bool = False,
    ) -> Tuple[Dict[str, float], Dict[str, Any]]:
        """Blend operational run-rate with the model only in proportion to evidence."""
        trailing_12 = sum(observed[-12:])
        trailing_6_values = observed[-6:]
        trailing_3_values = observed[-3:]
        trailing_6 = (sum(trailing_6_values) / len(trailing_6_values) if trailing_6_values else 0.0) * 12.0
        trailing_3 = (sum(trailing_3_values) / len(trailing_3_values) if trailing_3_values else 0.0) * 12.0
        exit_run_rate = observed[-1] * 12.0
        complete_annual_cycles = len(observed) // 12
        if complete_annual_cycles < 3:
            # A short history can contain a seasonally high final month. Its
            # annualized exit run-rate has not been independently validated as
            # a 12+ month driver, so it must not inflate a multi-year plan.
            operational_anchor = trailing_12
            anchor_strategy = "trailing_twelve_month_total_for_short_history"
        else:
            positive_anchors = [value for value in (trailing_3, exit_run_rate, trailing_6) if value > 0]
            operational_anchor = math.sqrt(trailing_3 * exit_run_rate) if trailing_3 > 0 and exit_run_rate > 0 else (positive_anchors[0] if positive_anchors else trailing_12)
            anchor_strategy = "recent_run_rate_geometric_mean"
        raw_target = sum(float(value) for value in raw[:12])
        selected = sales_evidence.get("selectedBacktestMetrics") or {}
        naive = sales_evidence.get("naiveBaselineComparison") or {}
        selected_wape = selected.get("wape")
        naive_wape = naive.get("baselineWape")
        backtest_skill = 0.0
        if isinstance(selected_wape, (int, float)) and isinstance(naive_wape, (int, float)) and naive_wape > 1e-12:
            backtest_skill = max(0.0, min(1.0, 1.0 - float(selected_wape) / float(naive_wape)))
        history_weight = len(observed) / float(len(observed) + self.policy.growth_model_prior_months)
        annual_cycle_evidence_weight = max(0.0, min(1.0, (complete_annual_cycles - 1) / 2.0))
        annual_cycle_model_weight = history_weight * backtest_skill * annual_cycle_evidence_weight
        trend_growth = self._trend_growth_evidence(sales_evidence, len(observed))
        one_cycle_projection_weight = 0.25 if (
            growth_led and complete_annual_cycles == 1 and raw_target > 0
            and not bool(sales_evidence.get("confirmedStructuralBreak"))
        ) else 0.0
        model_weight = min(0.60, annual_cycle_model_weight + trend_growth["weight"] + one_cycle_projection_weight)
        evidence_target = operational_anchor + model_weight * (raw_target - operational_anchor)
        base_ceiling = trailing_12 * (1.0 + self.policy.base_first_year_sales_growth_cap)
        conservative_ceiling = trailing_12 * (1.0 + self.policy.conservative_first_year_sales_growth_cap)
        base_target = min(evidence_target, raw_target, base_ceiling)
        conservative_target = min(trailing_3 or operational_anchor, raw_target, conservative_ceiling, base_target)
        return {"base": base_target, "conservative": conservative_target}, {
            "historyAnnualTotal": rounded(trailing_12),
            "trailingSixMonthAnnualized": rounded(trailing_6),
            "trailingThreeMonthAnnualized": rounded(trailing_3),
            "exitMonthAnnualized": rounded(exit_run_rate),
            "operationalRunRateAnchor": rounded(operational_anchor),
            "anchorStrategy": anchor_strategy,
            "completeAnnualCycles": complete_annual_cycles,
            "rawStatisticalFirstYear": rounded(raw_target),
            "historyWeight": rounded(history_weight),
            "backtestSkill": rounded(backtest_skill),
            "annualCycleEvidenceWeight": rounded(annual_cycle_evidence_weight),
            "annualCycleModelWeight": rounded(annual_cycle_model_weight),
            "growthLedMode": growth_led,
            "oneCycleProjectionWeight": rounded(one_cycle_projection_weight),
            "trendGrowthEvidence": trend_growth,
            "trendGrowthModelWeight": rounded(trend_growth["weight"]),
            "modelWeight": rounded(model_weight),
            "evidenceWeightedTargetBeforeCeiling": rounded(evidence_target),
            "baseFirstYearCeiling": rounded(base_ceiling),
            "conservativeFirstYearCeiling": rounded(conservative_ceiling),
            "baseFirstYearTarget": rounded(base_target),
            "conservativeFirstYearTarget": rounded(conservative_target),
            "annualVsMonthlyExplanation": "Annual growth compares the next 12-month total with the trailing 12-month actual. With fewer than three completed annual cycles, the evidence-first base anchor is the complete trailing-year total; exit-month annualization is not allowed to inflate a multi-year plan. When --growth-led is selected with exactly one complete annual cycle, the base applies a disclosed 25% blend of the raw candidate ensemble. Monthly allocation is a separate seasonal-profile control.",
        }

    def _trend_growth_evidence(self, sales_evidence: Mapping[str, Any], history_months: int) -> Dict[str, Any]:
        """Admit model-led growth only when medium-horizon trend tests beat stable baselines."""
        backtests = sales_evidence.get("backtest") or {}
        stable_names = ("last_value", "historical_mean", "moving_average")
        trend_names = ("linear_trend", "holt_linear", "damped_holt")

        def candidate(name: str):
            result = backtests.get(name) or {}
            metric = (result.get("horizon_metrics") or {}).get("4-12") or result.get("metrics") or {}
            wape, observations = metric.get("wape"), metric.get("observations")
            if not isinstance(wape, (int, float)) or not isinstance(observations, int) or observations <= 0:
                return None
            return float(wape), observations

        stable = [(name, candidate(name)) for name in stable_names if candidate(name) is not None]
        trends = [(name, candidate(name)) for name in trend_names if candidate(name) is not None]
        if not stable or not trends:
            return {"qualified": False, "reason": "Comparable stable and trend backtests are required", "weight": 0.0}
        stable_name, (stable_wape, _) = min(stable, key=lambda item: item[1][0])
        trend_name, (trend_wape, trend_observations) = min(trends, key=lambda item: item[1][0])
        skill = max(0.0, min(1.0, 1.0 - trend_wape / stable_wape)) if stable_wape > 1e-12 else 0.0
        strong_trend = bool(sales_evidence.get("strongTrend"))
        history_depth = min(1.0, history_months / 24.0)
        coverage = min(1.0, trend_observations / 12.0)
        qualified = strong_trend and skill > 0.0
        weight = min(0.50, history_depth * coverage * skill) if qualified else 0.0
        reason = "Trend model outperformed stable baselines on months 4–12" if qualified else "Trend models did not outperform stable baselines on months 4–12 or no strong trend was detected"
        return {
            "qualified": qualified,
            "reason": reason,
            "bestTrendModel": trend_name,
            "trendWapeMonths4To12": rounded(trend_wape),
            "bestStableModel": stable_name,
            "stableWapeMonths4To12": rounded(stable_wape),
            "trendSkill": rounded(skill),
            "trendTestObservations": trend_observations,
            "historyDepthWeight": rounded(history_depth),
            "coverageWeight": rounded(coverage),
            "weight": rounded(weight),
        }

    def _geometric_path(self, start: float, target_sum: float, months: int, max_growth: float) -> List[float]:
        if months <= 0:
            return []
        if start <= 0:
            return [target_sum / months] * months

        def total(rate: float) -> float:
            return sum(start * (1.0 + rate) ** step for step in range(1, months + 1))

        low, high = -0.50, max_growth
        if target_sum <= total(low):
            return [target_sum / months] * months
        if target_sum >= total(high):
            return [start * (1.0 + high) ** step for step in range(1, months + 1)]
        for _ in range(80):
            middle = (low + high) / 2.0
            if total(middle) < target_sum:
                low = middle
            else:
                high = middle
        rate = (low + high) / 2.0
        return [start * (1.0 + rate) ** step for step in range(1, months + 1)]

    def _align_inputs(
        self,
        entity_id: str,
        raw: Mapping[str, Sequence[float]],
        scenario_sales: Sequence[float],
        classifications: Mapping[str, SeriesClass],
        series_map: Mapping[Tuple[str, str], SeriesData],
        sales_id: str,
        periods: Sequence[str],
        efficiency_cap: float,
        fixed_growth_floor: float,
        scenario: str,
        adjustments: List[Adjustment],
    ) -> Dict[str, List[float]]:
        output: Dict[str, List[float]] = {sales_id: list(scenario_sales)}
        raw_sales = raw[sales_id]
        historical_sales = series_map.get((entity_id, sales_id))
        historical_sales_total = sum(historical_sales.observed()[-12:]) if historical_sales else 0.0
        for line, raw_values in raw.items():
            if line == sales_id:
                continue
            category = classifications.get(line, SeriesClass.UNKNOWN)
            history = series_map.get((entity_id, line)); observed = history.observed() if history else []
            values: List[float] = []
            for index, raw_value in enumerate(raw_values):
                sales_scale = scenario_sales[index] / raw_sales[index] if abs(raw_sales[index]) > 1e-12 else 1.0
                if category == SeriesClass.REVENUE:
                    value = float(raw_value) * sales_scale
                elif category in {SeriesClass.VARIABLE_COST, SeriesClass.SEMI_VARIABLE_COST}:
                    variable_share = 1.0 if category == SeriesClass.VARIABLE_COST else 0.5
                    value = float(raw_value) * (variable_share * sales_scale + (1.0 - variable_share))
                else:
                    value = float(raw_value)
                values.append(value)

            if category in {SeriesClass.VARIABLE_COST, SeriesClass.SEMI_VARIABLE_COST} and observed and historical_sales_total > 0:
                historical_ratio = sum(observed[-12:]) / historical_sales_total
                ratio_floor = historical_ratio * (1.0 - efficiency_cap)
                for index, value in enumerate(values):
                    bounded = max(value, scenario_sales[index] * ratio_floor)
                    if bounded > value + 1e-12:
                        adjustments.append(Adjustment(entity_id, line, periods[index], value, bounded, "cost_ratio_efficiency_cap", "{} scenario retains at least {:.1%} of the historical cost-to-Sales ratio".format(scenario, 1.0 - efficiency_cap)))
                        values[index] = bounded

            if category == SeriesClass.FIXED_COST and observed:
                for block_start in range(0, len(values), 12):
                    block_end = min(block_start + 12, len(values)); months = block_end - block_start
                    prior_total = sum(observed[-12:]) if block_start == 0 else sum(values[max(0, block_start - 12):block_start])
                    floor_total = prior_total * months / 12.0 * (1.0 + fixed_growth_floor)
                    current_total = sum(values[block_start:block_end])
                    if current_total + 1e-12 < floor_total:
                        increment = (floor_total - current_total) / months
                        for index in range(block_start, block_end):
                            original = values[index]; values[index] += increment
                            adjustments.append(Adjustment(entity_id, line, periods[index], original, values[index], "fixed_cost_growth_floor", "{} scenario applies a {:.1%} annual fixed-cost floor".format(scenario, fixed_growth_floor)))
            output[line] = [rounded(value) for value in values]
        return output

    def _cap_gross_margin(
        self,
        entity_id: str,
        direct: Dict[str, List[float]],
        series_map: Mapping[Tuple[str, str], SeriesData],
        sales_id: str,
        periods: Sequence[str],
        reconstructor: FinancialReconstructor,
        graph: GraphData,
        expansion_cap: float,
        scenario: str,
        adjustments: List[Adjustment],
    ) -> Dict[str, List[float]]:
        gross_id = next((line for line in graph.nodes if line == "gross_margin_amount"), None)
        cogs_id = next((line for line in direct if "cogs_without_labour" in line), None)
        historical_gross = series_map.get((entity_id, gross_id)) if gross_id else None
        if not gross_id or not cogs_id or not historical_gross:
            return direct
        historical_sales = series_map.get((entity_id, sales_id))
        sales_total = sum(historical_sales.observed()[-12:]) if historical_sales else 0.0
        gross_total = sum(historical_gross.observed()[-12:])
        if sales_total <= 0:
            return direct
        maximum_ratio = gross_total / sales_total + expansion_cap
        for block_start in range(0, len(periods), 12):
            block_end = min(block_start + 12, len(periods))
            reconstructed, _ = reconstructor.reconstruct(direct, len(periods))
            forecast_sales = sum(direct[sales_id][block_start:block_end])
            forecast_gross = sum(value or 0.0 for value in reconstructed[gross_id][block_start:block_end])
            excess = forecast_gross - maximum_ratio * forecast_sales
            if excess <= 1e-9 or forecast_sales <= 0:
                continue
            for index in range(block_start, block_end):
                allocation = excess * direct[sales_id][index] / forecast_sales
                original = direct[cogs_id][index]; direct[cogs_id][index] = rounded(original + allocation)
                adjustments.append(Adjustment(entity_id, cogs_id, periods[index], original, direct[cogs_id][index], "gross_margin_expansion_cap", "{} scenario limits Gross Margin expansion to {:.1f} percentage points over the historical annual ratio".format(scenario, expansion_cap * 100.0)))
        return direct


def predictive_status(history_months: int, structural_breaks: int, backtested_series: int, short_history_months: int = 24) -> Dict[str, Any]:
    """Describe evidence quality without claiming future accuracy."""

    if history_months < short_history_months:
        status = "not_established"
        reason = "Fewer than {} months are available; rolling tests are short and annual seasonality cannot be validated.".format(short_history_months)
    elif history_months < 36 or structural_breaks:
        status = "limited"
        reason = "Backtests exist, but history length or structural breaks limit confidence."
    else:
        status = "supported_by_backtests"
        reason = "Multiple annual cycles and rolling-origin evidence are available; future accuracy is still not guaranteed."
    return {
        "status": status,
        "reason": reason,
        "historyMonths": history_months,
        "structuralBreakSeries": structural_breaks,
        "backtestedSeries": backtested_series,
        "futureAccuracyGuaranteed": False,
    }


def plausibility_checks(
    entity_id: str,
    scenarios: Mapping[str, Mapping[str, Sequence[Optional[float]]]],
    series_map: Mapping[Tuple[str, str], SeriesData],
    sales_id: Optional[str],
    graph: GraphData,
    policy: ForecastPolicy,
) -> List[Dict[str, Any]]:
    """Create management sanity checks separately from accounting checks."""

    checks: List[Dict[str, Any]] = []
    if not sales_id or (entity_id, sales_id) not in series_map:
        return checks
    history_sales = series_map[(entity_id, sales_id)].observed()[-12:]
    historical_total = sum(history_sales)
    for scenario in ("base", "conservative", "aggressive"):
        values = [float(value or 0.0) for value in scenarios[scenario].get(sales_id, [])[:12]]
        growth = sum(values) / historical_total - 1.0 if historical_total > 0 and values else None
        threshold = policy.base_first_year_sales_growth_cap if scenario == "base" else (policy.conservative_first_year_sales_growth_cap if scenario == "conservative" else policy.base_first_year_sales_growth_cap)
        passed = growth is not None and growth <= threshold + 1e-6
        checks.append({
            "name": "annual_sales_growth_plausibility",
            "scenario": scenario,
            "status": "OK" if passed else "REVIEW",
            "actual": rounded(growth) if growth is not None else None,
            "threshold": threshold,
            "notes": "Aggressive is the unguardrailed statistical projection." if scenario == "aggressive" else "Growth is compared with the visible management guardrail.",
        })
    gross_id = next((line for line in graph.nodes if line == "gross_margin_amount"), None)
    historical_gross = series_map.get((entity_id, gross_id)) if gross_id else None
    if historical_gross and historical_total > 0:
        historical_ratio = sum(historical_gross.observed()[-12:]) / historical_total
        for scenario in ("base", "conservative", "aggressive"):
            gross = sum(float(value or 0.0) for value in scenarios[scenario].get(gross_id, [])[:12])
            sales = sum(float(value or 0.0) for value in scenarios[scenario].get(sales_id, [])[:12])
            ratio = gross / sales if sales > 0 else None
            cap = policy.base_gross_margin_expansion_cap if scenario == "base" else (policy.conservative_gross_margin_expansion_cap if scenario == "conservative" else policy.base_gross_margin_expansion_cap)
            passed = ratio is not None and ratio - historical_ratio <= cap + 1e-6
            checks.append({
                "name": "gross_margin_expansion_plausibility",
                "scenario": scenario,
                "status": "OK" if passed else "REVIEW",
                "actual": rounded(ratio - historical_ratio) if ratio is not None else None,
                "threshold": cap,
                "notes": "Percentage-point change from the trailing twelve-month amount relationship.",
            })
    return checks
