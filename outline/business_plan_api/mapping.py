"""Map reviewed intake values to an explicit forecasting-engine hand-off."""

from typing import Any, Dict, List, Mapping


def build_forecast_inputs(intake: Mapping[str, Any]) -> Dict[str, Any]:
    """Create a non-executing, reviewable hand-off for financial_forecasting.

    The current forecasting engine accepts a Sales growth override and annual
    direct-input assumptions. This mapper exposes only those supported inputs,
    while preserving scenario context and source references for reviewer signoff.
    """
    company = intake["company"]
    sections = intake.get("sections", {})
    forecast = sections.get("forecast_and_scenarios", {})
    base_case = forecast.get("base_case", {})
    financials = sections.get("financial_performance", {})
    sources: List[Dict[str, Any]] = list(intake.get("sources", []))
    sources.extend(base_case.get("assumption_sources", []))
    return {
        "entity_id": company["entity_id"],
        "reporting_currency": company["reporting_currency"],
        "reporting_unit": company["reporting_unit"],
        "fiscal_year_start_month": company["fiscal_year_start_month"],
        "as_of_date": company["as_of_date"],
        "forecast_horizon_months": forecast.get("forecast_horizon_months", 12),
        "forecast_frequency": forecast.get("forecast_frequency", "monthly"),
        "supported_model_overrides": {
            "sales_growth": base_case.get("annual_revenue_growth_rate"),
            "annual_assumptions": base_case.get("annual_line_item_assumptions", {}),
        },
        "scenario_context": {
            "base_case": base_case,
            "conservative_case": forecast.get("conservative_case", {}),
            "aggressive_case": forecast.get("aggressive_case", {}),
            "sensitivity_variables": forecast.get("sensitivity_variables", []),
        },
        "historical_financial_context": financials.get("historical_periods", []),
        "assumption_sources": sources,
        "requires_human_review": True,
        "review_note": (
            "This is a reviewed-input hand-off, not an automatic forecast run. "
            "Validate units, source lineage, and the appropriateness of any "
            "management override before passing values to financial_forecasting."
        ),
    }
