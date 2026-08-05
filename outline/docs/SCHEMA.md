# Section and Parameter Guide

The API contract is intentionally detailed so forecasts can be traced back to
business evidence rather than unsupported growth rates. `GET /v1/schema` is the
definitive machine-readable source; this guide summarises the major groups.

| Section | Key nested parameters |
| --- | --- |
| Executive Summary | mission, investment thesis, customer problem, traction metrics, sources |
| Company Overview | legal structure, locations, stage, ownership, history, regulation |
| Problem and Opportunity | segments, pain points, alternatives, willingness to pay, evidence |
| Product or Service | offerings, prices, delivery, lifecycle, IP, roadmap, quality controls |
| Business Model | revenue streams, terms, gross margin, unit economics, partners, costs |
| Market Analysis | TAM/SAM/SOM, geographies, market growth, competitors, barriers, sources |
| Sales and Marketing Strategy | positioning, channels, conversion, budget, pipeline, retention |
| Operations Plan | delivery model, capacity, suppliers, inventory, quality, data controls |
| Team and Organisation | leadership, ownership, headcount, hiring, advisors, governance |
| Financial Performance | historical P&L/cash periods, working capital, controls, policies |
| Forecast and Scenarios | horizon, scenarios, driver metrics, line-item assumptions, sensitivity |
| Funding Requirement and Use of Funds | raise type, runway, burn, allocations, prior funding |
| Risks and Mitigations | category, likelihood, impact, indicators, mitigation, contingency |
| Milestones and Implementation Plan | phases, deliverables, owners, budgets, dependencies, critical path |

## Reusable nested objects

### Money

Every monetary amount is explicit about currency and scale:

```json
{"amount": 125.0, "currency": "INR", "unit_scale": "lakhs", "as_of_date": "2026-03-31"}
```

### Metric and Source

Metrics carry a name, value, unit, optional period, and optional source. A
source records a title, optional URL, observation date, and caveat. Attach
sources to market size, traction, historical finance, and assumptions.

## Forecast-assumption convention

`forecast_and_scenarios.base_case.annual_revenue_growth_rate` is a decimal:
`0.12` means 12%, while `-0.05` means -5%. Line-item assumptions use stable
IDs from the sibling `financial_forecasting` engine, such as
`interest_finance_cost_amount`, and require human review.
