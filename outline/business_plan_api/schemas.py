"""Declarative API contract for detailed business-plan intake data."""

from typing import Any, Dict, Iterable, Mapping, Optional


def string(description: str, *, required: bool = False, enum: Optional[Iterable[str]] = None, format: Optional[str] = None) -> Dict[str, Any]:
    item: Dict[str, Any] = {"type": "string", "description": description}
    if required:
        item["required"] = True
    if enum:
        item["enum"] = list(enum)
    if format:
        item["format"] = format
    return item


def number(description: str, *, required: bool = False, minimum: Optional[float] = None, maximum: Optional[float] = None) -> Dict[str, Any]:
    item: Dict[str, Any] = {"type": "number", "description": description}
    if required:
        item["required"] = True
    if minimum is not None:
        item["minimum"] = minimum
    if maximum is not None:
        item["maximum"] = maximum
    return item


def integer(description: str, *, required: bool = False, minimum: Optional[int] = None, maximum: Optional[int] = None) -> Dict[str, Any]:
    item: Dict[str, Any] = {"type": "integer", "description": description}
    if required:
        item["required"] = True
    if minimum is not None:
        item["minimum"] = minimum
    if maximum is not None:
        item["maximum"] = maximum
    return item


def boolean(description: str, *, required: bool = False) -> Dict[str, Any]:
    return {"type": "boolean", "description": description, **({"required": True} if required else {})}


def any_value(description: str, *, required: bool = False) -> Dict[str, Any]:
    return {"type": "any", "description": description, **({"required": True} if required else {})}


def array(description: str, items: Dict[str, Any], *, required: bool = False, min_items: Optional[int] = None) -> Dict[str, Any]:
    item: Dict[str, Any] = {"type": "array", "description": description, "items": items}
    if required:
        item["required"] = True
    if min_items is not None:
        item["minItems"] = min_items
    return item


def object_schema(description: str, properties: Mapping[str, Dict[str, Any]], *, required: bool = False, additional_properties: Any = False) -> Dict[str, Any]:
    item: Dict[str, Any] = {
        "type": "object",
        "description": description,
        "properties": dict(properties),
        "additionalProperties": additional_properties,
    }
    if required:
        item["required"] = True
    return item


SOURCE = object_schema("A source supporting a claim or input.", {
    "name": string("Source name or document title.", required=True),
    "url": string("Accessible source URL, if available."),
    "published_on": string("Publication or observation date in YYYY-MM-DD.", format="date"),
    "notes": string("Scope, caveats, or extraction note."),
})

MONEY = object_schema("A monetary amount with explicit currency and scale.", {
    "amount": number("Numeric amount in the stated unit.", required=True),
    "currency": string("ISO 4217 currency code.", required=True),
    "unit_scale": string("Amount scale.", required=True, enum=("ones", "thousands", "lakhs", "millions", "crores", "billions")),
    "as_of_date": string("As-of date in YYYY-MM-DD.", format="date"),
    "source": SOURCE,
}, additional_properties=False)

METRIC = object_schema("A named operating or financial metric.", {
    "name": string("Metric name.", required=True),
    "value": number("Metric value.", required=True),
    "unit": string("Metric unit, such as customers, INR_lakhs, or percent.", required=True),
    "period": string("Period represented, such as FY25 or 2025-01."),
    "source": SOURCE,
})

PERSON = object_schema("A founder, executive, employee, advisor, or board member.", {
    "name": string("Name or anonymised identifier.", required=True),
    "role": string("Role and functional responsibility.", required=True),
    "employment_type": string("Employment relationship.", enum=("full_time", "part_time", "contractor", "advisor", "board")),
    "start_date": string("Start date in YYYY-MM-DD.", format="date"),
    "experience_summary": string("Relevant experience and credentials."),
    "equity_percent": number("Fully diluted equity ownership percentage.", minimum=0, maximum=100),
    "compensation": MONEY,
})

MILESTONE = object_schema("A measurable delivery milestone.", {
    "name": string("Milestone name.", required=True),
    "description": string("Scope and acceptance criteria."),
    "owner": string("Accountable owner."),
    "target_date": string("Target date in YYYY-MM-DD.", required=True, format="date"),
    "dependencies": array("Required predecessor milestones.", string("Milestone name or identifier.")),
    "budget": MONEY,
    "success_metric": METRIC,
    "status": string("Current status.", enum=("not_started", "in_progress", "at_risk", "complete", "blocked")),
})

SECTIONS: Dict[str, Dict[str, Any]] = {
    "executive_summary": object_schema("Concise investment and operating summary.", {
        "mission": string("Company mission and intended impact."),
        "vision": string("Long-term strategic ambition."),
        "investment_thesis": string("Why the opportunity is compelling now."),
        "customer_problem": string("Primary customer problem."),
        "solution_summary": string("High-level solution."),
        "traction_highlights": array("Most material validated traction points.", METRIC),
        "key_ask": string("Primary decision or support requested."),
        "key_sources": array("Evidence supporting the summary.", SOURCE),
    }),
    "company_overview": object_schema("Legal, strategic, and operating identity.", {
        "incorporation_date": string("Incorporation date.", format="date"),
        "legal_structure": string("Legal form, such as private limited company or LLC."),
        "registered_location": string("Registered city, state, and country."),
        "operating_locations": array("Material operating locations.", string("Location.")),
        "industry": string("Primary industry classification."),
        "business_stage": string("Current maturity.", enum=("idea", "pre_revenue", "early_revenue", "growth", "mature", "turnaround")),
        "ownership_structure": string("Cap table and ownership summary."),
        "corporate_history": string("Founding, pivots, acquisitions, or restructurings."),
        "regulatory_status": string("Licenses, registrations, and regulatory posture."),
    }),
    "problem_and_opportunity": object_schema("Customer pain points and opportunity evidence.", {
        "problem_statement": string("Specific customer problem and affected workflow."),
        "target_customer_segments": array("Prioritised customer segments.", object_schema("Target segment.", {
            "name": string("Segment name.", required=True),
            "pain_points": array("Observed pain points.", string("Pain point.")),
            "current_alternatives": array("Current workarounds or competitors.", string("Alternative.")),
            "willingness_to_pay": string("Evidence of budget or purchase intent."),
            "evidence": array("Supporting evidence.", SOURCE),
        })),
        "opportunity_trigger": string("Market, technology, regulatory, or behaviour change enabling the opportunity."),
        "unmet_need_evidence": array("Research, interviews, pilots, or data.", SOURCE),
        "cost_of_inaction": string("Customer or market consequence of not solving the problem."),
    }),
    "product_or_service": object_schema("Offering, delivery, and product economics.", {
        "offerings": array("Products or services offered.", object_schema("Offering detail.", {
            "name": string("Offering name.", required=True),
            "description": string("What the customer receives."),
            "customer_segment": string("Primary buyer or user."),
            "pricing_model": string("Subscription, usage, one-time, services, or hybrid."),
            "price_points": array("Published or expected price points.", MONEY),
            "delivery_method": string("How the offering is delivered."),
            "lifecycle_stage": string("Offering maturity.", enum=("concept", "prototype", "beta", "launched", "scaling", "retired")),
            "intellectual_property": string("Patents, trade secrets, licences, or ownership."),
            "service_level": string("Support, uptime, or implementation commitment."),
        })),
        "technology_stack": array("Material technologies or platforms.", string("Technology.")),
        "roadmap": array("Product delivery milestones.", MILESTONE),
        "quality_and_compliance": string("Testing, quality, safety, and compliance controls."),
    }),
    "business_model": object_schema("Revenue mechanics, costs, and unit economics.", {
        "revenue_streams": array("Independent revenue streams.", object_schema("Revenue stream.", {
            "name": string("Revenue stream name.", required=True),
            "pricing_basis": string("Unit charged and billing cadence."),
            "buyer": string("Economic buyer."),
            "recurring": boolean("Whether revenue is recurring."),
            "payment_terms_days": integer("Typical payment terms in days.", minimum=0),
            "gross_margin_percent": number("Expected gross margin percentage.", minimum=-100, maximum=100),
            "revenue_driver": string("Volume, price, utilisation, or other driver."),
        })),
        "unit_economics": object_schema("Customer and transaction-level economics.", {
            "customer_acquisition_cost": MONEY,
            "average_revenue_per_customer": MONEY,
            "customer_lifetime_value": MONEY,
            "gross_margin_percent": number("Blended gross margin percentage.", minimum=-100, maximum=100),
            "payback_months": number("CAC payback period in months.", minimum=0),
            "retention_rate_percent": number("Customer retention percentage.", minimum=0, maximum=100),
        }),
        "key_partnerships": array("Strategic suppliers, channels, and partners.", string("Partner and role.")),
        "cost_structure": array("Material variable and fixed cost categories.", METRIC),
    }),
    "market_analysis": object_schema("Market size, competition, and external conditions.", {
        "market_definition": string("Market definition and inclusion criteria."),
        "geographies": array("Target geographies.", string("Geography.")),
        "tam": MONEY,
        "sam": MONEY,
        "som": MONEY,
        "market_growth_percent": number("Expected annual market growth percentage.", minimum=-100, maximum=100),
        "customer_trends": array("Demand, buying, or usage trends.", string("Trend.")),
        "competitors": array("Competitor analysis.", object_schema("Competitor.", {
            "name": string("Competitor name.", required=True),
            "segment": string("Target segment."),
            "strengths": array("Competitor strengths.", string("Strength.")),
            "weaknesses": array("Competitor weaknesses.", string("Weakness.")),
            "pricing_position": string("Relative pricing position."),
            "differentiation": string("Our differentiation against this competitor."),
        })),
        "barriers_to_entry": array("Structural barriers and how they are addressed.", string("Barrier.")),
        "sources": array("Market sources.", SOURCE),
    }),
    "sales_and_marketing_strategy": object_schema("Go-to-market motions and sales execution.", {
        "positioning": string("Core value proposition and positioning."),
        "channels": array("Sales and marketing channels.", object_schema("Channel.", {
            "name": string("Channel name.", required=True),
            "owner": string("Responsible team or role."),
            "target_segment": string("Segment served."),
            "funnel_stage": string("Primary funnel stage."),
            "expected_conversion_rate_percent": number("Expected conversion percentage.", minimum=0, maximum=100),
            "monthly_budget": MONEY,
            "measurement_metric": METRIC,
        })),
        "sales_process": string("Lead-to-close process and handoffs."),
        "sales_cycle_days": integer("Typical sales cycle in days.", minimum=0),
        "pipeline_metrics": array("Current pipeline metrics.", METRIC),
        "customer_success_strategy": string("Onboarding, adoption, renewal, and expansion plan."),
        "brand_strategy": string("Messaging, brand, and communications approach."),
    }),
    "operations_plan": object_schema("Delivery capacity, suppliers, and operating controls.", {
        "operating_model": string("End-to-end delivery model."),
        "capacity_metrics": array("Current and planned capacity indicators.", METRIC),
        "suppliers": array("Critical suppliers.", object_schema("Supplier.", {
            "name": string("Supplier name.", required=True),
            "category": string("Supply category."),
            "single_source": boolean("Whether this is a single-source dependency."),
            "lead_time_days": integer("Typical lead time in days.", minimum=0),
            "payment_terms_days": integer("Payment terms in days.", minimum=0),
            "contingency": string("Fallback or mitigation."),
        })),
        "inventory_policy": string("Inventory, reorder, and obsolescence policy."),
        "quality_controls": string("Quality assurance and defect management."),
        "data_and_security_controls": string("Data governance and information-security controls."),
        "regulatory_requirements": array("Operational licences or regulations.", string("Requirement.")),
    }),
    "team_and_organisation": object_schema("Leadership, workforce, governance, and hiring plan.", {
        "leadership_team": array("Founders and executives.", PERSON),
        "organisation_structure": string("Functional structure and reporting lines."),
        "headcount_by_function": array("Current headcount by function.", METRIC),
        "hiring_plan": array("Planned hires.", object_schema("Hiring plan item.", {
            "role": string("Role title.", required=True),
            "function": string("Function."),
            "start_period": string("Expected start period."),
            "annual_cost": MONEY,
            "business_rationale": string("Demand driver or operating need."),
        })),
        "advisors_and_board": array("Advisors and board members.", PERSON),
        "governance": string("Decision rights, board cadence, and controls."),
        "key_person_dependencies": array("Key-person risks and mitigation.", string("Dependency.")),
    }),
    "financial_performance": object_schema("Historical performance and financial quality.", {
        "reporting_basis": string("Actual, management accounts, audited, or estimated.", enum=("actual", "management_accounts", "audited", "estimated")),
        "historical_periods": array("Historical P&L and cash periods.", object_schema("Historical period.", {
            "period": string("Month, quarter, or fiscal year.", required=True),
            "revenue": MONEY,
            "cogs": MONEY,
            "gross_profit": MONEY,
            "ebitda": MONEY,
            "operating_cash_flow": MONEY,
            "closing_cash": MONEY,
            "customer_count": number("Closing active customers.", minimum=0),
            "source": SOURCE,
        })),
        "key_financial_metrics": array("Historical financial metrics.", METRIC),
        "working_capital": object_schema("Working-capital assumptions and balances.", {
            "accounts_receivable_days": number("Days sales outstanding.", minimum=0),
            "accounts_payable_days": number("Days payable outstanding.", minimum=0),
            "inventory_days": number("Days inventory on hand.", minimum=0),
            "debt": MONEY,
            "cash": MONEY,
        }),
        "audit_and_controls": string("Audit status, close process, and controls."),
        "material_accounting_policies": string("Policies affecting comparability."),
    }),
    "forecast_and_scenarios": object_schema("Forecast drivers, scenarios, and sensitivity assumptions.", {
        "forecast_horizon_months": integer("Forecast horizon in months.", minimum=1, maximum=60),
        "forecast_frequency": string("Forecast frequency.", enum=("monthly", "quarterly", "annual")),
        "base_case": object_schema("Primary planning scenario.", {
            "annual_revenue_growth_rate": number("Annual revenue growth as a decimal, e.g. 0.10 for 10%.", minimum=-0.99, maximum=10),
            "revenue_drivers": array("Volume, price, utilisation, or retention drivers.", METRIC),
            "gross_margin_percent": number("Expected gross margin percentage.", minimum=-100, maximum=100),
            "operating_expense_growth_rate": number("Annual OPEX growth as a decimal.", minimum=-0.99, maximum=10),
            "annual_line_item_assumptions": object_schema("Approved annual direct-input assumptions keyed by financial_forecasting line-item ID.", {}, additional_properties=number("Annual amount in the company reporting unit.")),
            "assumption_sources": array("Sources and rationale for assumptions.", SOURCE),
        }),
        "conservative_case": object_schema("Downside scenario assumptions.", {
            "annual_revenue_growth_rate": number("Annual revenue growth as a decimal.", minimum=-0.99, maximum=10),
            "gross_margin_percent": number("Expected gross margin percentage.", minimum=-100, maximum=100),
            "key_downside_assumptions": array("Downside drivers.", string("Assumption.")),
        }),
        "aggressive_case": object_schema("Upside scenario assumptions.", {
            "annual_revenue_growth_rate": number("Annual revenue growth as a decimal.", minimum=-0.99, maximum=10),
            "gross_margin_percent": number("Expected gross margin percentage.", minimum=-100, maximum=100),
            "key_upside_assumptions": array("Upside drivers.", string("Assumption.")),
        }),
        "sensitivity_variables": array("Variables to stress-test.", object_schema("Sensitivity variable.", {
            "name": string("Variable name.", required=True),
            "base_value": number("Base value."),
            "low_value": number("Downside value."),
            "high_value": number("Upside value."),
            "unit": string("Unit or percentage convention."),
        })),
        "approval_status": string("Management review status.", enum=("draft", "reviewed", "approved", "superseded")),
    }),
    "funding_requirement_and_use_of_funds": object_schema("Capital requirement, allocation, and runway.", {
        "funding_required": MONEY,
        "funding_type": string("Equity, debt, grant, venture debt, or other."),
        "target_close_date": string("Target funding close date.", format="date"),
        "current_cash": MONEY,
        "monthly_burn": MONEY,
        "runway_months": number("Estimated months of runway.", minimum=0),
        "use_of_funds": array("Planned funding allocation.", object_schema("Use of funds item.", {
            "category": string("Use category.", required=True),
            "amount": MONEY,
            "percent_of_raise": number("Share of raise percentage.", minimum=0, maximum=100),
            "milestones_enabled": array("Milestones funded.", string("Milestone name.")),
        })),
        "financing_history": array("Prior funding events.", object_schema("Funding event.", {
            "date": string("Funding date.", format="date"),
            "type": string("Instrument type."),
            "amount": MONEY,
            "investors": array("Investor names or anonymised identifiers.", string("Investor.")),
        })),
        "capital_efficiency_plan": string("Plan to manage burn and capital efficiency."),
    }),
    "risks_and_mitigations": object_schema("Risk register and response plan.", {
        "risks": array("Material risks.", object_schema("Risk register entry.", {
            "id": string("Stable risk identifier.", required=True),
            "category": string("Risk category.", required=True, enum=("market", "customer", "product", "technology", "operations", "financial", "legal", "regulatory", "team", "security", "reputation")),
            "description": string("Risk event and exposure.", required=True),
            "likelihood": string("Likelihood rating.", enum=("low", "medium", "high")),
            "impact": string("Impact rating.", enum=("low", "medium", "high", "critical")),
            "early_indicators": array("Observable warning signals.", string("Indicator.")),
            "mitigation": string("Preventive or reducing action."),
            "contingency": string("Response if risk occurs."),
            "owner": string("Accountable owner."),
            "review_date": string("Next risk review date.", format="date"),
        })),
        "insurance_and_coverage": string("Applicable insurance and coverage gaps."),
        "legal_disputes": string("Material disputes or claims, where legally disclosable."),
    }),
    "milestones_and_implementation_plan": object_schema("Execution roadmap and dependencies.", {
        "implementation_phases": array("Phased implementation plan.", object_schema("Implementation phase.", {
            "name": string("Phase name.", required=True),
            "start_date": string("Phase start date.", format="date"),
            "end_date": string("Phase end date.", format="date"),
            "objective": string("Phase objective."),
            "deliverables": array("Phase deliverables.", string("Deliverable.")),
            "budget": MONEY,
            "owner": string("Accountable owner."),
        })),
        "milestones": array("Measurable milestones.", MILESTONE),
        "critical_path": array("Critical dependency sequence.", string("Milestone name.")),
        "implementation_dependencies": array("External or internal dependencies.", string("Dependency.")),
        "review_cadence": string("Operating-review cadence and escalation process."),
    }),
}


COMPANY = object_schema("Core entity information required for every intake.", {
    "entity_id": string("Stable identifier used by the forecasting engine.", required=True),
    "legal_name": string("Legal company name.", required=True),
    "trading_name": string("Trading or brand name."),
    "reporting_currency": string("ISO 4217 reporting currency.", required=True),
    "reporting_unit": string("Primary reporting unit.", required=True, enum=("ones", "thousands", "lakhs", "millions", "crores", "billions")),
    "fiscal_year_start_month": integer("Fiscal-year start month, where January is 1.", required=True, minimum=1, maximum=12),
    "as_of_date": string("Date at which the intake is current.", required=True, format="date"),
    "website": string("Company website."),
    "headquarters": string("Headquarters location."),
    "industry": string("Primary industry."),
}, required=True)

WORKBOOK_CELL = object_schema("A populated workbook cell retained for complete model-output traceability.", {
    "address": string("Excel address.", required=True),
    "value": any_value("Cached Excel value, retaining its JSON type."),
    "formula": string("Excel formula, if the cell is formula-driven."),
    "value_type": string("Extracted cell type.", required=True),
})

MODEL_OUTPUT_IMPORT = object_schema("Complete imported forecast-workbook archive and parameter coverage summary.", {
    "source_workbook": object_schema("Workbook identity without the local absolute path.", {
        "file_name": string("Source file name.", required=True),
        "sha256": string("SHA-256 digest.", required=True),
        "size_bytes": integer("Workbook byte size.", required=True, minimum=0),
        "imported_at": string("UTC import timestamp.", required=True),
    }, required=True),
    "sheets": array("Every worksheet and each populated cell.", object_schema("Workbook sheet.", {
        "name": string("Worksheet name.", required=True),
        "used_range": string("Observed used range."),
        "cells": array("Every populated or formula cell.", WORKBOOK_CELL, required=True),
    }), required=True),
    "coverage": object_schema("Import coverage counts.", {
        "source_parameter_count": integer("Populated/formula source cell count.", required=True, minimum=0),
        "sent_parameter_count": integer("Cells retained in the archive.", required=True, minimum=0),
        "semantically_mapped_count": integer("Cells additionally mapped to business-plan fields.", required=True, minimum=0),
        "not_sent_parameter_count": integer("Source cells not retained; must be zero for a complete import.", required=True, minimum=0),
    }, required=True),
    "semantic_mappings": array("Safe business-plan mappings derived from labelled workbook values.", object_schema("Semantic mapping.", {
        "source": string("Workbook sheet and cell.", required=True),
        "destination": string("Business-plan field path.", required=True),
        "reason": string("Why this mapping is safe."),
    })),
    "not_sent": array("Explicitly documented source parameters omitted from the archive.", object_schema("Omission.", {
        "source": string("Workbook sheet and cell."),
        "reason": string("Reason for omission."),
    })),
})

FORECAST_INSIGHTS = object_schema("Human-readable interpretation extracted from labelled forecast-workbook tables. The full source remains in model_output_import.", {
    "executive_status": array("High-level model, validation, and plausibility status.", object_schema("Status item.", {
        "name": string("Status label.", required=True),
        "status": string("Reported status.", required=True),
        "interpretation": string("Workbook-provided interpretation."),
        "source_range": string("Source worksheet and cells.", required=True),
    })),
    "next_12_month_scenarios": array("Decision-use scenario comparison for the next twelve months.", object_schema("Scenario summary.", {
        "scenario": string("Scenario name.", required=True),
        "sales_gross": MONEY,
        "growth_vs_trailing_actual": number("Growth as a decimal."),
        "gross_margin_percent": number("Gross margin expressed on a 0–100 scale."),
        "ebitda": MONEY,
        "ebitda_margin_percent": number("EBITDA margin expressed on a 0–100 scale."),
        "treatment": string("Scenario construction or treatment."),
        "source_range": string("Source worksheet and cells.", required=True),
    })),
    "limitations_and_actions": array("Labelled data limitations and decision-use notes.", object_schema("Limitation or action.", {
        "topic": string("Workbook label.", required=True),
        "value": string("Reported value or status."),
        "note": string("Workbook-provided detail."),
        "source_range": string("Source worksheet and cells.", required=True),
    })),
    "base_case_line_items": array("Base forecast, with monthly and roll-up values by labelled line item.", object_schema("Base-case line item.", {
        "line_item_id": string("Forecast line-item ID.", required=True),
        "label": string("Human-readable line-item label.", required=True),
        "section": string("Financial statement section."),
        "unit": string("Reporting unit."),
        "forecast_status": string("Forecast/reconstruction status."),
        "confidence": string("Model confidence label."),
        "monthly_values": array("Monthly forecast values.", METRIC),
        "next_12_month_total": number("Complete next-twelve-month total."),
        "forecast_horizon_total": number("Complete requested-horizon total."),
        "fiscal_year_totals": array("Complete fiscal-year roll-ups.", METRIC),
        "source_range": string("Source worksheet and row.", required=True),
    })),
    "scenario_line_items": array("Scenario comparison by financial line item and forecast window.", object_schema("Scenario financial line item.", {
        "forecast_window": string("Forecast period or fiscal year.", required=True),
        "line_item_id": string("Forecast line-item ID.", required=True),
        "label": string("Human-readable line-item label.", required=True),
        "unit": string("Reporting unit."),
        "conservative": number("Conservative scenario value."),
        "base": number("Base scenario value."),
        "aggressive": number("Aggressive scenario value."),
        "source_range": string("Source worksheet and row.", required=True),
    })),
    "methodology_diagnostics": array("Model selection and backtest diagnostics by line item.", object_schema("Diagnostic row.", {
        "line_item_id": string("Forecast line-item ID.", required=True),
        "label": string("Human-readable line-item label.", required=True),
        "selected_method": string("Chosen model method."),
        "confidence": string("Model confidence label."),
        "history_months": number("Observed-history months."),
        "best_model": string("Best backtested model."),
        "wape": number("Weighted absolute percentage error."),
        "wape_improvement": number("Improvement against naïve WAPE."),
        "source_range": string("Source worksheet and row.", required=True),
    })),
    "confidence_intervals": array("Forecast uncertainty bands for material line items.", object_schema("Interval point.", {
        "line_item_id": string("Forecast line-item ID.", required=True),
        "label": string("Human-readable line-item label."),
        "period": string("Forecast month."),
        "base": number("Base forecast."),
        "lower_80": number("Lower 80% interval."),
        "upper_80": number("Upper 80% interval."),
        "lower_95": number("Lower 95% interval."),
        "upper_95": number("Upper 95% interval."),
        "status": string("Forecast status."),
        "confidence": string("Model confidence."),
        "source_range": string("Source worksheet and row.", required=True),
    })),
    "assumptions_and_guardrails": array("Explicit source metadata, assumptions, and model guardrails.", object_schema("Assumption row.", {
        "type": string("Assumption category."),
        "name": string("Assumption or line-item name.", required=True),
        "value": any_value("Reported value."),
        "rationale": string("Workbook-provided rationale."),
        "source_range": string("Source worksheet and row.", required=True),
    })),
    "control_status": array("Model-control results reported by the workbook.", object_schema("Control result.", {
        "name": string("Control label.", required=True),
        "status": string("Control status."),
        "interpretation": string("Control explanation."),
        "source_range": string("Source worksheet and cells.", required=True),
    })),
    "review_items": array("Checks requiring review or not marked OK.", object_schema("Review item.", {
        "scope": string("Control scope."),
        "check": string("Check name."),
        "scenario": string("Affected scenario."),
        "status": string("Reported status."),
        "actual": any_value("Observed value."),
        "expected": any_value("Expected value or threshold."),
        "location": string("Workbook/model location."),
        "notes": string("Review note."),
        "source_range": string("Source worksheet and row.", required=True),
    })),
})


def intake_schema() -> Dict[str, Any]:
    """Return the JSON-schema-like contract exposed by the API."""
    return {
        "title": "Business Plan Data Acquisition Intake",
        "version": "1.0",
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "company": COMPANY,
            "sections": object_schema("Detailed business-plan sections.", SECTIONS, required=True),
            "submission_notes": string("Context for reviewers, exclusions, and follow-up questions."),
            "sources": array("Cross-cutting documents supporting the overall intake.", SOURCE),
            "model_output_import": MODEL_OUTPUT_IMPORT,
            "forecast_insights": FORECAST_INSIGHTS,
        },
    }


def intake_template() -> Dict[str, Any]:
    """Return a minimal valid starting payload with every named section."""
    return {
        "company": {
            "entity_id": "company_001",
            "legal_name": "Example Company Pvt Ltd",
            "reporting_currency": "INR",
            "reporting_unit": "lakhs",
            "fiscal_year_start_month": 4,
            "as_of_date": "2026-08-05",
        },
        "sections": {name: {} for name in SECTIONS},
        "submission_notes": "Populate only evidence-backed values. Keep confidential source files outside the repository.",
    }
