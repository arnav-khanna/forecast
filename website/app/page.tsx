"use client";

import { ChangeEvent, useEffect, useMemo, useRef, useState } from "react";

// Keep API calls same-origin. During development Vite proxies `/api` to the
// local Python service, so a public dashboard tunnel never exposes port 8090
// or asks a visitor's browser to connect to its own localhost.
const API = "";
type FormField = { key: string; label: string; type?: "text" | "textarea" | "number" | "date" | "url" | "list" | "select"; placeholder?: string; options?: string[] };
type SectionConfig = { id: string; title: string; hint: string; fields: FormField[] };
const SECTION_CONFIGS: SectionConfig[] = [
  { id: "executive_summary", title: "Executive Summary", hint: "The clearest high-level description of the business.", fields: [{ key: "mission", label: "Mission", type: "textarea" }, { key: "vision", label: "Long-term vision", type: "textarea" }, { key: "investment_thesis", label: "Why this opportunity matters now", type: "textarea" }, { key: "customer_problem", label: "Main customer problem", type: "textarea" }, { key: "solution_summary", label: "Your solution", type: "textarea" }, { key: "key_ask", label: "Primary ask", type: "textarea" }] },
  { id: "company_overview", title: "Company Overview", hint: "Legal identity, operating stage, and company history.", fields: [{ key: "incorporation_date", label: "Incorporation date", type: "date" }, { key: "legal_structure", label: "Legal structure", placeholder: "Private limited company" }, { key: "registered_location", label: "Registered location" }, { key: "operating_locations", label: "Operating locations", type: "list" }, { key: "business_stage", label: "Business stage", type: "select", options: ["idea", "pre_revenue", "early_revenue", "growth", "mature", "turnaround"] }, { key: "ownership_structure", label: "Ownership structure", type: "textarea" }, { key: "corporate_history", label: "Company history", type: "textarea" }, { key: "regulatory_status", label: "Regulatory status", type: "textarea" }] },
  { id: "problem_and_opportunity", title: "Problem & Opportunity", hint: "Customer pain points and the evidence behind the opportunity.", fields: [{ key: "problem_statement", label: "Problem statement", type: "textarea" }, { key: "target_customer_segments", label: "Target customer segments", type: "list", placeholder: "One segment per line" }, { key: "opportunity_trigger", label: "Opportunity trigger", type: "textarea" }, { key: "cost_of_inaction", label: "Cost of inaction", type: "textarea" }] },
  { id: "product_or_service", title: "Product or Service", hint: "What customers receive and how it is delivered.", fields: [{ key: "offerings", label: "Products or services", type: "list", placeholder: "One offering per line" }, { key: "technology_stack", label: "Technology or platforms", type: "list" }, { key: "quality_and_compliance", label: "Quality and compliance", type: "textarea" }] },
  { id: "business_model", title: "Business Model", hint: "Revenue mechanics, unit economics, and partners.", fields: [{ key: "revenue_streams", label: "Revenue streams", type: "list", placeholder: "One revenue stream per line" }, { key: "key_partnerships", label: "Key partnerships", type: "list" }, { key: "unit_economics_gross_margin_percent", label: "Blended gross margin (%)", type: "number" }, { key: "unit_economics_payback_months", label: "CAC payback (months)", type: "number" }, { key: "unit_economics_retention_rate_percent", label: "Retention rate (%)", type: "number" }] },
  { id: "market_analysis", title: "Market Analysis", hint: "Market definition, competitive landscape, and external trends.", fields: [{ key: "market_definition", label: "Market definition", type: "textarea" }, { key: "geographies", label: "Target geographies", type: "list" }, { key: "market_growth_percent", label: "Expected annual market growth (%)", type: "number" }, { key: "customer_trends", label: "Customer trends", type: "list" }, { key: "competitors", label: "Competitors", type: "list" }, { key: "barriers_to_entry", label: "Barriers to entry", type: "list" }] },
  { id: "sales_and_marketing_strategy", title: "Sales & Marketing Strategy", hint: "Positioning, commercial process, and customer success.", fields: [{ key: "positioning", label: "Positioning", type: "textarea" }, { key: "channels", label: "Sales and marketing channels", type: "list" }, { key: "sales_process", label: "Sales process", type: "textarea" }, { key: "sales_cycle_days", label: "Typical sales cycle (days)", type: "number" }, { key: "customer_success_strategy", label: "Customer success strategy", type: "textarea" }, { key: "brand_strategy", label: "Brand strategy", type: "textarea" }] },
  { id: "operations_plan", title: "Operations Plan", hint: "Delivery model, suppliers, quality, and operating controls.", fields: [{ key: "operating_model", label: "Operating model", type: "textarea" }, { key: "suppliers", label: "Critical suppliers", type: "list" }, { key: "inventory_policy", label: "Inventory policy", type: "textarea" }, { key: "quality_controls", label: "Quality controls", type: "textarea" }, { key: "data_and_security_controls", label: "Data and security controls", type: "textarea" }, { key: "regulatory_requirements", label: "Operational regulations", type: "list" }] },
  { id: "team_and_organisation", title: "Team & Organisation", hint: "People, structure, governance, and key dependencies.", fields: [{ key: "organisation_structure", label: "Organisation structure", type: "textarea" }, { key: "leadership_team", label: "Leadership team", type: "list", placeholder: "Name — role (one person per line)" }, { key: "hiring_plan", label: "Planned hiring roles", type: "list" }, { key: "governance", label: "Governance and decision rights", type: "textarea" }, { key: "key_person_dependencies", label: "Key-person dependencies", type: "list" }] },
  { id: "financial_performance", title: "Financial Performance", hint: "Reporting quality, close process, and comparability notes.", fields: [{ key: "reporting_basis", label: "Reporting basis", type: "select", options: ["actual", "management_accounts", "audited", "estimated"] }, { key: "audit_and_controls", label: "Audit and financial controls", type: "textarea" }, { key: "material_accounting_policies", label: "Material accounting policies", type: "textarea" }] },
  { id: "forecast_and_scenarios", title: "Forecast & Scenarios", hint: "The model supplies forecast figures; add management review context here.", fields: [{ key: "approval_status", label: "Management approval status", type: "select", options: ["draft", "reviewed", "approved", "superseded"] }, { key: "base_case_assumption_notes", label: "Base-case assumption notes", type: "textarea" }, { key: "conservative_downside", label: "Conservative-case downside assumptions", type: "list" }, { key: "aggressive_upside", label: "Aggressive-case upside assumptions", type: "list" }] },
  { id: "funding_requirement_and_use_of_funds", title: "Funding Requirement & Use of Funds", hint: "Capital need, use of funds, and capital-efficiency plan.", fields: [{ key: "funding_required_amount", label: "Funding required", type: "number" }, { key: "funding_currency", label: "Funding currency", type: "select", options: ["INR", "USD", "EUR", "GBP"] }, { key: "funding_unit_scale", label: "Funding unit", type: "select", options: ["ones", "thousands", "lakhs", "millions", "crores", "billions"] }, { key: "funding_type", label: "Funding type", placeholder: "Equity, debt, grant…" }, { key: "target_close_date", label: "Target close date", type: "date" }, { key: "runway_months", label: "Current runway (months)", type: "number" }, { key: "capital_efficiency_plan", label: "Capital-efficiency plan", type: "textarea" }] },
  { id: "risks_and_mitigations", title: "Risks & Mitigations", hint: "The most important risk and the plan to manage it.", fields: [{ key: "risk_category", label: "Main risk category", type: "select", options: ["market", "customer", "product", "technology", "operations", "financial", "legal", "regulatory", "team", "security", "reputation"] }, { key: "risk_description", label: "Risk description", type: "textarea" }, { key: "risk_likelihood", label: "Likelihood", type: "select", options: ["low", "medium", "high"] }, { key: "risk_impact", label: "Impact", type: "select", options: ["low", "medium", "high", "critical"] }, { key: "risk_mitigation", label: "Mitigation", type: "textarea" }, { key: "risk_contingency", label: "Contingency plan", type: "textarea" }] },
  { id: "milestones_and_implementation_plan", title: "Milestones & Implementation Plan", hint: "A key upcoming milestone and execution cadence.", fields: [{ key: "milestone_name", label: "Next key milestone" }, { key: "milestone_target_date", label: "Target date", type: "date" }, { key: "milestone_description", label: "Milestone description", type: "textarea" }, { key: "milestone_owner", label: "Accountable owner" }, { key: "review_cadence", label: "Review cadence", placeholder: "Weekly operating review" }, { key: "implementation_dependencies", label: "Implementation dependencies", type: "list" }] },
];

type Cell = { value?: string | number | boolean | null; formula?: string };
type Sheet = { name: string; used_range: string; cells: Record<string, Cell> };
type Workbook = { file_name: string; sheets: Sheet[] };
type Result = {
  run_id: string; record_id: string; download_url: string; workbook_url: string;
  coverage: Record<string, number>; forecast_insights: Record<string, unknown>;
  forecast_configuration: Record<string, unknown>;
  actual_review: Record<string, unknown>;
};
type AiStatus = { available: boolean; provider: string; model: string; data_policy: string };

export default function Home() {
  const [workbooks, setWorkbooks] = useState<Workbook[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [selectedBook, setSelectedBook] = useState(0);
  const [selectedSheet, setSelectedSheet] = useState(0);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [companyName, setCompanyName] = useState("");
  const [entityId, setEntityId] = useState("");
  const [horizon, setHorizon] = useState(24);
  const [industry, setIndustry] = useState("");
  const [headquarters, setHeadquarters] = useState("");
  const [website, setWebsite] = useState("");
  const [notes, setNotes] = useState("");
  const [business, setBusiness] = useState<Record<string, string>>({});
  const [status, setStatus] = useState("Download the template or upload one or more MIS workbooks to begin.");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [aiPlan, setAiPlan] = useState<Record<string, unknown> | null>(null);
  const [aiRunning, setAiRunning] = useState(false);
  const resultsRef = useRef<HTMLElement>(null);

  const book = workbooks[selectedBook];
  const sheet = book?.sheets[selectedSheet];
  // Keep this actionable so a click can identify missing required inputs.
  // Disable it only while a forecast is already being processed.
  const canSubmit = !running;
  const patches = useMemo(() => Object.entries(edits).map(([key, value]) => {
    const [file, sheet, cell] = key.split("|");
    return { file, sheet, cell, value };
  }), [edits]);

  // The report is placed after the optional business-plan sections. Move the
  // completed run into view so successful submissions are immediately visible.
  useEffect(() => {
    if (result) {
      resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [result]);

  useEffect(() => {
    fetch(`${API}/api/ai-status`).then(async (response) => response.ok ? response.json() : null).then((data) => setAiStatus(data)).catch(() => setAiStatus(null));
  }, []);

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;
    setStatus("Reading your workbooks…");
    try {
      const payload = await Promise.all(files.map(async (file) => ({
        name: file.name,
        content_base64: await toBase64(file),
      })));
      const response = await fetch(`${API}/api/workbooks`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ files: payload }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Unable to read workbook");
      setWorkbooks(data.workbooks);
      setSessionId(data.session_id);
      setSelectedBook(0); setSelectedSheet(0); setEdits({}); setResult(null); setAiPlan(null);
      setStatus(`${data.workbooks.length} workbook${data.workbooks.length === 1 ? "" : "s"} ready. You can edit any displayed cell before forecasting.`);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Unable to upload the workbook.");
    }
  }

  function updateCell(address: string, value: string) {
    if (!book || !sheet) return;
    setEdits((current) => ({ ...current, [`${book.file_name}|${sheet.name}|${address}`]: value }));
  }

  function displayedValue(address: string) {
    if (!book || !sheet) return "";
    const update = edits[`${book.file_name}|${sheet.name}|${address}`];
    if (update !== undefined) return update;
    const cell = sheet.cells[address];
    return cell?.formula || cell?.value?.toString() || "";
  }

  async function submit() {
    if (!sessionId || !companyName.trim()) {
      setStatus("Upload a workbook and enter a company name before submitting.");
      return;
    }
    setRunning(true); setStatus("Running the forecasting model and preparing your decision-ready output…");
    try {
      const response = await fetch(`${API}/api/run`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId, company_name: companyName, entity_id: entityId, horizon, patches,
          company_details: {
            company: compact({ industry, headquarters, website }), sections: buildSections(business),
            submission_notes: notes || undefined,
          },
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Forecasting could not be completed");
      setResult(data);
      setAiPlan(null);
      setStatus("Forecast complete. Review the key numbers below or download the Excel workbook for the full detail.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Forecasting could not be completed.");
    } finally {
      setRunning(false);
    }
  }

  async function generateAiBusinessPlan() {
    if (!result) return;
    if (!aiStatus?.available) {
      setStatus("Gemini is not configured on this server. Set GEMINI_API_KEY and restart dashboard_server.py.");
      return;
    }
    const confirmed = window.confirm("This will send the complete parsed content of every uploaded MIS workbook, the uploaded-actuals review, all local forecast outputs, and the business information you entered to Gemini. The original .xlsx file is not uploaded, but its represented data is sent. Continue?");
    if (!confirmed) return;
    setAiRunning(true); setStatus("Gemini is preparing the evidence-based business plan…");
    try {
      const response = await fetch(`${API}/api/runs/${result.run_id}/ai-business-plan`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm_data_sharing: true }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Gemini could not generate the business plan");
      setAiPlan(data.business_plan); setStatus(`AI business plan generated with ${data.model}. Review the evidence and limitations before acting on it.`);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Gemini could not generate the business plan.");
    } finally {
      setAiRunning(false);
    }
  }

  return (
    <main>
      <header className="hero">
        <div>
          <p className="eyebrow">Forecast Studio</p>
          <h1>From MIS to a decision-ready financial plan.</h1>
          <p className="hero-copy">Upload and edit your financial workbooks, collect optional business-plan context, then generate a 12-, 24-, or 36-month forecast with a downloadable Excel review pack.</p>
        </div>
        <a className="button secondary" href={`${API}/api/template`}>Download MIS template</a>
      </header>

      <section className="notice" aria-live="polite">{status}</section>

      <section className="steps" aria-label="Workflow">
        <span><b>01</b> Source workbooks</span><span><b>02</b> Business context</span><span><b>03</b> Forecast & review</span>
      </section>

      <section className="panel upload-panel">
        <div><p className="eyebrow">1 · Source workbooks</p><h2>Upload MIS files by financial year</h2><p>Each workbook appears as an editable worksheet grid. Changes are used for this forecast run only.</p></div>
        <label className="upload-button">Choose .xlsx files<input type="file" accept=".xlsx" multiple onChange={upload} /></label>
      </section>

      {book && sheet && <section className="panel sheet-panel">
        <div className="sheet-heading"><div><p className="eyebrow">Editable workbook</p><h2>{book.file_name}</h2><p>{sheet.used_range} · {Object.keys(edits).length} unsaved edit{Object.keys(edits).length === 1 ? "" : "s"}</p></div></div>
        <div className="tabs" role="tablist">
          {workbooks.map((item, index) => <button key={item.file_name} className={index === selectedBook ? "active" : ""} onClick={() => { setSelectedBook(index); setSelectedSheet(0); }}>{item.file_name}</button>)}
        </div>
        <div className="tabs sheets" role="tablist">
          {book.sheets.map((item, index) => <button key={item.name} className={index === selectedSheet ? "active" : ""} onClick={() => setSelectedSheet(index)}>{item.name}</button>)}
        </div>
        <SpreadsheetGrid sheet={sheet} getValue={displayedValue} onChange={updateCell} />
      </section>}

      <section className="panel intake-panel">
        <div><p className="eyebrow">2 · Business-plan context</p><h2>Tell the model about the business</h2><p>Only the company name and horizon are required. All other data is optional and stays within the local project.</p></div>
        <div className="form-grid">
          <Field label="Company name *" value={companyName} onChange={setCompanyName} placeholder="Acme Retail Pvt Ltd" />
          <Field label="Entity ID" value={entityId} onChange={setEntityId} placeholder="acme_retail" />
          <Field label="Industry" value={industry} onChange={setIndustry} placeholder="Speciality retail" />
          <Field label="Headquarters" value={headquarters} onChange={setHeadquarters} placeholder="Mumbai, India" />
          <Field label="Website" value={website} onChange={setWebsite} placeholder="https://example.com" />
          <SelectField label="Forecast horizon *" value={String(horizon)} onChange={(value) => setHorizon(Number(value))} options={["12", "24", "36"]} helper="Choose a one-, two-, or three-year forecast." />
        </div>
        <label className="wide-field">Submission notes<textarea value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Optional assumptions, sources, or review context." /></label>
        <div className="detail-grid">
          {SECTION_CONFIGS.map((section) => <BusinessSection key={section.id} section={section} values={business} onChange={(key, value) => setBusiness((current) => ({ ...current, [key]: value }))} />)}
        </div>
      </section>

      <section className="submit-row"><button className="button primary" disabled={!canSubmit} onClick={submit}>{running ? "Preparing forecast…" : `Create ${horizon}-month forecast`}</button><p>{!sessionId ? "Upload at least one MIS workbook to enable forecasting." : !companyName.trim() ? "Enter a company name to enable forecasting." : `Ready to build a ${horizon}-month forecast.`}</p></section>

      {result && <section className="results" ref={resultsRef} tabIndex={-1}>
        <div className="result-header"><div><p className="eyebrow">3 · Forecast complete</p><h2>Forecast review and business insights</h2><p>Key financial measures from the Base case, followed by the first-year scenario range.</p></div><a className="button primary" href={`${API}${result.download_url}`}>Download output Excel</a></div>
        <div className="horizon-confirmation"><span>Forecast horizon verified</span><strong>{String(result.forecast_configuration.forecast_horizon_months || horizon)} months</strong><p>The output workbook contains the complete requested monthly forecast period.</p></div>
        <Insights insights={result.forecast_insights} />
        <DataReview review={result.actual_review} />
        <AiBusinessPlan plan={aiPlan} status={aiStatus} running={aiRunning} onGenerate={generateAiBusinessPlan} />
      </section>}
    </main>
  );
}

function SpreadsheetGrid({ sheet, getValue, onChange, readOnly = false }: { sheet: Sheet; getValue: (address: string) => string; onChange?: (address: string, value: string) => void; readOnly?: boolean }) {
  const { rows, columns } = dimensions(sheet.used_range);
  const columnLabels = Array.from({ length: columns }, (_, index) => columnName(index + 1));
  return <div className="grid-wrap"><table className="spreadsheet"><thead><tr><th></th>{columnLabels.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{Array.from({ length: rows }, (_, rowIndex) => <tr key={rowIndex}><th>{rowIndex + 1}</th>{columnLabels.map((column) => { const address = `${column}${rowIndex + 1}`; return <td key={address}>{readOnly ? <span>{getValue(address)}</span> : <input aria-label={address} value={getValue(address)} onChange={(event) => onChange?.(address, event.target.value)} />}</td>; })}</tr>)}</tbody></table></div>;
}

function Insights({ insights }: { insights: Record<string, unknown> }) {
  const lines = records(insights.base_case_line_items);
  const scenarios = records(insights.next_12_month_scenarios);
  const statuses = records(insights.executive_status);
  const reviewItems = records(insights.review_items);
  const keyLineIds = ["sales_gross_amount", "total_sales_amount", "gross_margin_amount", "ebitda_amount", "profit_before_tax_pbt_amount"];
  const keyLines = keyLineIds.map((id) => lines.find((line) => line.line_item_id === id)).filter((line): line is Record<string, unknown> => Boolean(line));
  const fiscalYears = [...new Set(keyLines.flatMap((line) => records(line.fiscal_year_totals).map((total) => String(total.period))))];
  const salesLine = keyLines.find((line) => line.line_item_id === "sales_gross_amount");
  const unit = String(records(salesLine?.fiscal_year_totals)[0]?.unit || "reporting units");

  return <section className="insight-panel">
    <div><p className="eyebrow">Decision view</p><h3>Base forecast by financial year</h3><p className="insight-copy">Each column is the forecasted portion of that financial year within your selected horizon. Amounts are in {unit.replace(/_/g, " ")}.</p></div>
    {fiscalYears.length ? <div className="forecast-table-wrap"><table className="forecast-table"><thead><tr><th>Key measure</th>{fiscalYears.map((year) => <th key={year}>{year}</th>)}</tr></thead><tbody>{keyLines.map((line) => <tr key={String(line.line_item_id)}><th>{String(line.label || labelize(String(line.line_item_id)))}</th>{fiscalYears.map((year) => { const total = records(line.fiscal_year_totals).find((item) => item.period === year); return <td key={year}>{formatAmount(total?.value, total?.unit)}</td>; })}</tr>)}</tbody></table></div> : <p className="empty-insight">Annual totals are unavailable for this forecast. Download the workbook for the monthly detail.</p>}
    <div className="scenario-heading"><h3>First 12 months: scenario range</h3><p>These are deliberately limited to the first twelve forecast months; the financial-year table above covers the complete selected horizon.</p></div>
    <div className="scenario-grid">{scenarios.map((scenario) => <article key={String(scenario.scenario)}><span>{String(scenario.scenario)}</span><strong>{money(scenario.sales_gross)}</strong><p>{percent(scenario.growth_vs_trailing_actual)} growth vs trailing actual</p><small>{String(scenario.treatment || "")}</small></article>)}</div>
    <div className="decision-notes">
      <div><span>Model status</span><strong>{statuses[0]?.status ? String(statuses[0].status) : "Available in downloaded report"}</strong></div>
      <div><span>Items needing review</span><strong>{reviewItems.length}</strong></div>
      <a href="/FORECAST_METHODOLOGY.md" target="_blank" rel="noreferrer">How forecast figures are calculated</a>
    </div>
    <p className="download-note">For monthly line items, assumptions, model diagnostics, confidence intervals, and control checks, use <strong>Download output Excel</strong>.</p>
  </section>;
}

function DataReview({ review }: { review: Record<string, unknown> }) {
  const metrics = records(review.metrics);
  const trends = records(review.margin_trends);
  const observations = records(review.observations);
  if (!metrics.length) return <section className="insight-panel"><p className="eyebrow">Uploaded actual-data review</p><h3>Margin review unavailable</h3><p className="empty-insight">The uploaded MIS files do not contain labelled actual margin rows to chart.</p></section>;
  return <section className="insight-panel data-review">
    <div><p className="eyebrow">Uploaded actual-data review</p><h3>Actual revenue, margin and contribution trend</h3><p className="insight-copy">{String(review.methodology || "Calculated locally from uploaded MIS actuals.")}</p></div>
    <div className="actual-source-summary">{records(review.source_periods).map((source) => <span key={`${String(source.source_file)}-${String(source.fiscal_period)}`}>{String(source.fiscal_period)} · {String(source.source_file)}</span>)}</div>
    <div className="revenue-chart-wrap"><RevenueChart trend={review.revenue_trend as Record<string, unknown>} unit={String(review.currency_unit || "")}/></div>
    <div className="margin-chart-wrap"><MarginChart trends={trends} /></div>
    <div className="forecast-table-wrap"><table className="forecast-table review-table"><thead><tr><th>Measure</th><th>Latest value</th><th>Change vs prior period</th><th>Trend window</th></tr></thead><tbody>{metrics.map((metric) => {
      const annual = records(metric.annual); const monthly = records(metric.monthly); const currentSeries = monthly.length ? monthly : annual; const latest = currentSeries[currentSeries.length - 1]; const change = metric.change as Record<string, unknown> | undefined;
      return <tr key={String(metric.id)}><th>{String(metric.label)}</th><td>{reviewValue(latest?.value, metric.kind === "margin")}</td><td>{formatChange(change)}</td><td>{latest?.period ? `${change?.from_period || "—"} → ${latest.period}` : "—"}</td></tr>;
    })}</tbody></table></div>
    {observations.length > 0 && <div className="observation-list">{observations.map((item) => <p key={`${item.metric}-${item.text}`} className={String(item.direction) === "decrease" ? "down" : "up"}>{String(item.direction) === "decrease" ? "↓" : "↑"} {String(item.text)}</p>)}</div>}
  </section>;
}

function RevenueChart({ trend, unit }: { trend: Record<string, unknown>; unit: string }) {
  const points = records(trend.monthly).length ? records(trend.monthly) : records(trend.annual);
  if (points.length < 1) return <p className="empty-insight">At least one uploaded actual period is needed to draw a revenue trend.</p>;
  const width = 760; const height = 270; const padding = { left: 54, right: 18, top: 22, bottom: 44 }; const values = points.map((point) => Number(point.value)); const max = Math.max(...values, 1); const innerHeight = height - padding.top - padding.bottom; const barWidth = Math.max(8, Math.min(44, (width - padding.left - padding.right) / points.length - 8));
  const x = (index: number) => padding.left + ((width - padding.left - padding.right) * (index + .5)) / points.length; const y = (value: number) => height - padding.bottom - (value / max) * innerHeight;
  return <div><div className="chart-title"><strong>{String(trend.label || "Sales")} — uploaded actuals</strong><span>{unit.replace(/_/g, " ")}</span></div><svg className="revenue-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Uploaded actual revenue by period">
    {[0, .5, 1].map((ratio) => { const value = max * ratio; const position = y(value); return <g key={ratio}><line x1={padding.left} x2={width - padding.right} y1={position} y2={position} className="gridline" /><text x="0" y={position + 4}>{value.toLocaleString(undefined, { maximumFractionDigits: 1 })}</text></g>; })}
    {points.map((point, index) => <g key={String(point.period)}><rect x={x(index) - barWidth / 2} y={y(Number(point.value))} width={barWidth} height={Math.max(0, height - padding.bottom - y(Number(point.value)))} rx="3" fill="#076b63"><title>{`${String(point.period)}: ${Number(point.value).toLocaleString(undefined, { maximumFractionDigits: 2 })}`}</title></rect><text x={x(index)} y={height - 16} textAnchor="middle">{String(point.period)}</text></g>)}
  </svg>
  <div className="revenue-data-table" style={{ marginTop: "1rem", overflowX: "auto" }}>
    <table className="forecast-table review-table" style={{ width: "100%", fontSize: "0.85rem" }}>
      <thead>
        <tr>
          <th style={{ textAlign: "left" }}>Period</th>
          <th style={{ textAlign: "right" }}>{String(trend.label || "Sales")}</th>
        </tr>
      </thead>
      <tbody>
        {points.map((point) => (
          <tr key={String(point.period)}>
            <th style={{ textAlign: "left" }}>{String(point.period)}</th>
            <td style={{ textAlign: "right" }}>{Number(point.value).toLocaleString(undefined, { maximumFractionDigits: 1 })}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
  </div>;
}

function MarginChart({ trends }: { trends: Array<Record<string, unknown>> }) {
  const usable = trends.map((trend, index) => ({ ...trend, values: records(trend.monthly).length ? records(trend.monthly) : records(trend.annual), color: ["#076b63", "#ef9d4b", "#143b4a", "#5d7b69", "#a84d45", "#665191"][index % 6] })).filter((trend) => trend.values.length > 0);
  if (!usable.length) return <p className="empty-insight">At least one uploaded actual period is needed to draw a margin trend.</p>;
  const values = usable.flatMap((trend) => trend.values.map((point) => Number(point.value))).filter(Number.isFinite);
  // Margin values are percentage points. Anchoring the familiar 0–100 range
  // makes actual margins interpretable, while still preserving negative data.
  const min = Math.min(...values, 0); const max = Math.max(...values, 100); const span = max - min || 1;
  const width = 760; const height = 270; const padding = { left: 48, right: 18, top: 18, bottom: 42 };
  const periods = usable[0].values.map((point) => String(point.period));
  const x = (index: number) => padding.left + ((width - padding.left - padding.right) * index) / Math.max(periods.length - 1, 1);
  const y = (value: number) => height - padding.bottom - ((value - min) / span) * (height - padding.top - padding.bottom);
  return <div><div className="chart-title"><strong>Margins and contribution — uploaded actuals</strong><span>percentage</span></div><div className="chart-legend">{usable.map((trend) => <span key={String(trend.id)}><i style={{ background: String(trend.color) }} />{String(trend.label)}</span>)}</div><svg className="margin-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Uploaded actual margin percentage trend">
    {[0, .5, 1].map((ratio) => { const value = min + span * ratio; const position = y(value); return <g key={ratio}><line x1={padding.left} x2={width - padding.right} y1={position} y2={position} className="gridline" /><text x="0" y={position + 4}>{value.toFixed(1)}%</text></g>; })}
    {usable.map((trend) => <g key={String(trend.id)}><polyline fill="none" stroke={String(trend.color)} strokeWidth="3" points={trend.values.map((point, index) => `${x(index)},${y(Number(point.value))}`).join(" ")} />{trend.values.map((point, index) => <circle key={`${String(trend.id)}-${index}`} cx={x(index)} cy={y(Number(point.value))} r="6" fill={String(trend.color)}><title>{`${trend.label}: ${Number(point.value).toFixed(2)}% (${String(point.period)})`}</title></circle>)}</g>)}
    {periods.map((period, index) => <text key={period} x={x(index)} y={height - 16} textAnchor="middle">{period}</text>)}
  </svg>
  <div className="margin-data-table" style={{ marginTop: "1rem", overflowX: "auto" }}>
    <table className="forecast-table review-table" style={{ width: "100%", fontSize: "0.85rem" }}>
      <thead>
        <tr>
          <th style={{ textAlign: "left" }}>Metric</th>
          {periods.map((period) => <th key={period}>{period}</th>)}
        </tr>
      </thead>
      <tbody>
        {usable.map((trend) => (
          <tr key={String(trend.id)}>
            <th style={{ textAlign: "left" }}>
              <span style={{ display: "inline-block", width: "8px", height: "8px", background: String(trend.color), marginRight: "6px", borderRadius: "50%" }}></span>
              {String(trend.label)}
            </th>
            {periods.map((period) => {
              const point = trend.values.find((p) => String(p.period) === period);
              return <td key={period} style={{ textAlign: "right" }}>{point ? `${Number(point.value).toFixed(2)}%` : "—"}</td>;
            })}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
  </div>;
}

function AiBusinessPlan({ plan, status, running, onGenerate }: { plan: Record<string, unknown> | null; status: AiStatus | null; running: boolean; onGenerate: () => void }) {
  const available = Boolean(status?.available);
  const actionPlan = records(plan?.action_plan); const risks = records(plan?.risk_register); const outlook = records(plan?.three_year_outlook); const strengths = records(plan?.strengths); const flags = records(plan?.red_flags); const targets = records(plan?.targets_to_achieve); const limitations = Array.isArray(plan?.limitations) ? plan.limitations : [];
  const aiForecast = plan?.ai_financial_forecast as Record<string, unknown> | undefined;
  const aiForecastPeriods = records(aiForecast?.periods);
  const sent = plan?.data_transmission as Record<string, unknown> | undefined;
  return <section className="insight-panel ai-plan">
    <div className="ai-plan-heading"><div><p className="eyebrow">AI business plan</p><h3>Strategy built from actuals, forecast and company context</h3><p className="insight-copy">After confirmation, Gemini receives the complete parsed MIS export, actual-data review, all model outputs, and every business field you entered.</p></div><button className="button primary" disabled={!available || running} onClick={onGenerate}>{running ? "Generating plan…" : plan ? "Regenerate AI plan" : "Generate AI business plan"}</button></div>
    {!available && <p className="ai-setup">Gemini is not configured. Start the server with <code>GEMINI_API_KEY</code> to enable the free-tier Gemini 3 Flash plan generator.</p>}
    {plan && <div className="ai-plan-output">
      <p className="ai-disclaimer">Generated by {status?.provider || "Gemini"} {status?.model ? `(${status.model})` : ""}. Validate this planning support against source data before making decisions.</p>
      {sent && <p className="data-sent-note">Data sent: {Array.isArray(sent.included) ? sent.included.join("; ") : "context recorded"}. {sent.mode === "chunked_complete" ? `Complete source parser exports were processed in ${String(sent.source_chunk_count || "bounded")} request chunk(s).` : "Transmission context recorded."}</p>}
      <div className="narrative-grid"><article><h4>Executive assessment</h4><p>{String(plan.executive_assessment || "")}</p></article><article><h4>Forecast and trajectory</h4><p>{String(plan.forecast_explanation || "")}</p><p>{String(plan.current_trajectory || "")}</p></article></div>
      <h4>AI financial scenario forecast</h4><p className="insight-copy">{String(aiForecast?.basis || "AI scenario built from uploaded actuals, the existing model forecast, and submitted company/market context. This is not the existing model forecast.")}</p><div className="forecast-table-wrap"><table className="forecast-table ai-forecast-table"><thead><tr><th>Period</th><th>Revenue ({String(aiForecast?.unit || "reporting units").replace(/_/g, " ")})</th><th>Revenue growth</th><th>Gross margin</th><th>EBITDA margin</th><th>Scenario</th><th>Confidence</th></tr></thead><tbody>{aiForecastPeriods.map((item) => <tr key={String(item.period)}><th>{String(item.period)}</th><td>{formatAmount(item.revenue_amount, "")}</td><td>{nullablePercent(item.revenue_growth_percent)}</td><td>{nullablePercent(item.gross_margin_percent)}</td><td>{nullablePercent(item.ebitda_margin_percent)}</td><td>{String(item.scenario)}</td><td>{String(item.confidence)}</td></tr>)}</tbody></table></div>{Array.isArray(aiForecast?.limitations) && aiForecast.limitations.length > 0 && <p className="ai-scenario-note">Scenario limits: {strings(aiForecast.limitations).join(" ")}</p>}
      <h4>Next three years</h4><div className="outlook-grid">{outlook.map((item) => <article key={String(item.period)}><span>{String(item.period)}</span><strong>{String(item.confidence)} confidence</strong><p>{String(item.outlook)}</p><small>Revenue: {String(item.revenue_direction)} · Margin: {String(item.margin_direction)}</small><ul>{strings(item.assumptions).map((assumption) => <li key={assumption}>{assumption}</li>)}</ul></article>)}</div>
      <div className="insight-columns"><PlanList title="Strengths" items={strengths} symbol="✓" /><PlanList title="Red flags" items={flags} symbol="⚠" /></div>
      <h4>Action plan</h4><div className="action-grid">{actionPlan.map((item, index) => <article key={`${String(item.title)}-${index}`}><span>{index + 1}</span><h5>{String(item.title)}</h5><p><b className={`priority ${String(item.priority)}`}>{String(item.priority)}</b> · {String(item.timing)}</p><p>{String(item.description)}</p></article>)}</div>
      <div className="insight-columns"><section><h4>Risk register</h4><table className="risk-table"><thead><tr><th>Risk</th><th>Level</th><th>Mitigation</th></tr></thead><tbody>{risks.map((item) => <tr key={String(item.risk)}><td>{String(item.risk)}</td><td><b className={`priority ${String(item.level)}`}>{String(item.level)}</b></td><td>{String(item.mitigation)}</td></tr>)}</tbody></table></section><section><h4>Targets to achieve</h4><div className="target-list">{targets.map((item) => <article key={String(item.target)}><strong>{String(item.target)}</strong><span>{String(item.timeframe)}</span><p>{String(item.measure)}</p><small>{String(item.rationale)}</small></article>)}</div></section></div>
      {limitations.length > 0 && <details className="ai-limitations"><summary>AI planning limitations <span>{limitations.length} items</span></summary><ul>{limitations.map((item) => <li key={String(item)}>{String(item)}</li>)}</ul></details>}
    </div>}
  </section>;
}

function PlanList({ title, items, symbol }: { title: string; items: Array<Record<string, unknown>>; symbol: string }) { return <section><h4>{title}</h4><div className={`plan-list ${title === "Red flags" ? "flags" : ""}`}>{items.map((item, index) => <article key={`${String(item.headline)}-${index}`}><span>{symbol}</span><div><strong>{String(item.headline)}</strong><p>{String(item.evidence)}</p>{item.severity && <small className={`priority ${String(item.severity)}`}>{String(item.severity)}</small>}</div></article>)}</div></section>; }

function records(value: unknown): Array<Record<string, unknown>> { return Array.isArray(value) ? value.filter((item): item is Record<string, unknown> => typeof item === "object" && item !== null) : []; }
function strings(value: unknown): string[] { return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []; }
function formatAmount(value: unknown, unit: unknown) { return typeof value === "number" ? `${value.toLocaleString(undefined, { maximumFractionDigits: 1 })} ${typeof unit === "string" ? unit.replace(/_/g, " ") : ""}`.trim() : "—"; }
function reviewValue(value: unknown, isPercent: boolean) { return typeof value === "number" ? isPercent ? `${value.toFixed(2)}%` : value.toLocaleString(undefined, { maximumFractionDigits: 1 }) : "—"; }
function nullablePercent(value: unknown) { return typeof value === "number" ? `${value.toFixed(1)}%` : "—"; }
function formatChange(change: Record<string, unknown> | undefined) { if (!change?.available || typeof change.value !== "number") return "—"; const sign = change.value > 0 ? "+" : ""; return `${sign}${change.value.toFixed(2)}${change.type === "percentage_points" ? " pp" : "%"} (${String(change.direction)})`; }

function Field({ label, value, onChange, placeholder }: { label: string; value: string; onChange: (value: string) => void; placeholder: string }) { return <label>{label}<input value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} /></label>; }
function BusinessSection({ section, values, onChange }: { section: SectionConfig; values: Record<string, string>; onChange: (key: string, value: string) => void }) {
  return <details><summary>{section.title} <span>optional</span></summary><p>{section.hint}</p><div className="section-fields">{section.fields.map((field) => <PlanField key={field.key} field={field} value={values[field.key] || ""} onChange={(value) => onChange(field.key, value)} />)}</div></details>;
}
function PlanField({ field, value, onChange }: { field: FormField; value: string; onChange: (value: string) => void }) {
  const type = field.type || "text";
  const helper = type === "list" ? "Add one item per line." : "";
  return <label className="plan-field">{field.label}{type === "select" ? <SelectBox value={value} onChange={onChange} options={field.options || []} /> : type === "textarea" || type === "list" ? <textarea value={value} onChange={(event) => onChange(event.target.value)} placeholder={field.placeholder} /> : <input type={type} value={value} onChange={(event) => onChange(event.target.value)} placeholder={field.placeholder} />}{helper && <small>{helper}</small>}</label>;
}
function SelectField({ label, value, onChange, options, helper }: { label: string; value: string; onChange: (value: string) => void; options: string[]; helper?: string }) { return <label className="select-field">{label}<SelectBox value={value} onChange={onChange} options={options} format={(option) => `${option} months`} />{helper && <small>{helper}</small>}</label>; }
function SelectBox({ value, onChange, options, format = labelize }: { value: string; onChange: (value: string) => void; options: string[]; format?: (option: string) => string }) { return <span className="select-box"><select value={value} onChange={(event) => onChange(event.target.value)}><option value="">Select an option…</option>{options.map((option) => <option key={option} value={option}>{format(option)}</option>)}</select></span>; }
function compact(value: Record<string, string | undefined | null>) {
  // Optional intake fields are intentionally absent until the user supplies
  // them. Filter those values safely before constructing the API payload.
  return Object.fromEntries(
    Object.entries(value).filter(([, item]) => typeof item === "string" && item.trim()),
  ) as Record<string, string>;
}
function buildSections(values: Record<string, string>) {
  const text = (key: string) => values[key]?.trim() || undefined;
  const number = (key: string) => text(key) ? Number(values[key]) : undefined;
  const list = (key: string) => (text(key) || "").split("\n").map((item) => item.trim()).filter(Boolean);
  const plain = (keys: string[]) => compact(Object.fromEntries(keys.map((key) => [key, text(key)])) as Record<string, string>);
  const add = (id: string, value: Record<string, unknown>, output: Record<string, unknown>) => { if (Object.keys(value).length) output[id] = value; };
  const sections: Record<string, unknown> = {};
  add("executive_summary", plain(["mission", "vision", "investment_thesis", "customer_problem", "solution_summary", "key_ask"]), sections);
  add("company_overview", { ...plain(["incorporation_date", "legal_structure", "registered_location", "business_stage", "ownership_structure", "corporate_history", "regulatory_status"]), ...(list("operating_locations").length ? { operating_locations: list("operating_locations") } : {}) }, sections);
  add("problem_and_opportunity", { ...plain(["problem_statement", "opportunity_trigger", "cost_of_inaction"]), ...(list("target_customer_segments").length ? { target_customer_segments: list("target_customer_segments").map((name) => ({ name })) } : {}) }, sections);
  add("product_or_service", { ...plain(["quality_and_compliance"]), ...(list("offerings").length ? { offerings: list("offerings").map((name) => ({ name })) } : {}), ...(list("technology_stack").length ? { technology_stack: list("technology_stack") } : {}) }, sections);
  const unitEconomics = compact({ gross_margin_percent: number("unit_economics_gross_margin_percent")?.toString() || "", payback_months: number("unit_economics_payback_months")?.toString() || "", retention_rate_percent: number("unit_economics_retention_rate_percent")?.toString() || "" });
  add("business_model", { ...(list("revenue_streams").length ? { revenue_streams: list("revenue_streams").map((name) => ({ name })) } : {}), ...(list("key_partnerships").length ? { key_partnerships: list("key_partnerships") } : {}), ...(Object.keys(unitEconomics).length ? { unit_economics: Object.fromEntries(Object.entries(unitEconomics).map(([key, value]) => [key, Number(value)])) } : {}) }, sections);
  add("market_analysis", { ...plain(["market_definition"]), ...(number("market_growth_percent") !== undefined ? { market_growth_percent: number("market_growth_percent") } : {}), ...(list("geographies").length ? { geographies: list("geographies") } : {}), ...(list("customer_trends").length ? { customer_trends: list("customer_trends") } : {}), ...(list("competitors").length ? { competitors: list("competitors").map((name) => ({ name })) } : {}), ...(list("barriers_to_entry").length ? { barriers_to_entry: list("barriers_to_entry") } : {}) }, sections);
  add("sales_and_marketing_strategy", { ...plain(["positioning", "sales_process", "customer_success_strategy", "brand_strategy"]), ...(number("sales_cycle_days") !== undefined ? { sales_cycle_days: number("sales_cycle_days") } : {}), ...(list("channels").length ? { channels: list("channels").map((name) => ({ name })) } : {}) }, sections);
  add("operations_plan", { ...plain(["operating_model", "inventory_policy", "quality_controls", "data_and_security_controls"]), ...(list("suppliers").length ? { suppliers: list("suppliers").map((name) => ({ name })) } : {}), ...(list("regulatory_requirements").length ? { regulatory_requirements: list("regulatory_requirements") } : {}) }, sections);
  add("team_and_organisation", { ...plain(["organisation_structure", "governance"]), ...(list("leadership_team").length ? { leadership_team: list("leadership_team").map((item) => { const [name, role] = item.split("—").map((part) => part.trim()); return { name, role: role || "Leadership" }; }) } : {}), ...(list("hiring_plan").length ? { hiring_plan: list("hiring_plan").map((role) => ({ role })) } : {}), ...(list("key_person_dependencies").length ? { key_person_dependencies: list("key_person_dependencies") } : {}) }, sections);
  add("financial_performance", plain(["reporting_basis", "audit_and_controls", "material_accounting_policies"]), sections);
  add("forecast_and_scenarios", { ...(text("approval_status") ? { approval_status: text("approval_status") } : {}), ...(text("base_case_assumption_notes") ? { base_case: { assumption_sources: [{ name: "Management input", notes: text("base_case_assumption_notes") }] } } : {}), ...(list("conservative_downside").length ? { conservative_case: { key_downside_assumptions: list("conservative_downside") } } : {}), ...(list("aggressive_upside").length ? { aggressive_case: { key_upside_assumptions: list("aggressive_upside") } } : {}) }, sections);
  add("funding_requirement_and_use_of_funds", { ...plain(["funding_type", "target_close_date", "capital_efficiency_plan"]), ...(number("funding_required_amount") !== undefined && text("funding_currency") && text("funding_unit_scale") ? { funding_required: { amount: number("funding_required_amount"), currency: text("funding_currency"), unit_scale: text("funding_unit_scale") } } : {}), ...(number("runway_months") !== undefined ? { runway_months: number("runway_months") } : {}) }, sections);
  if (text("risk_description")) add("risks_and_mitigations", { risks: [{ id: "R-01", category: text("risk_category") || "market", description: text("risk_description"), ...(text("risk_likelihood") ? { likelihood: text("risk_likelihood") } : {}), ...(text("risk_impact") ? { impact: text("risk_impact") } : {}), ...(text("risk_mitigation") ? { mitigation: text("risk_mitigation") } : {}), ...(text("risk_contingency") ? { contingency: text("risk_contingency") } : {}) }] }, sections);
  add("milestones_and_implementation_plan", { ...(text("milestone_name") && text("milestone_target_date") ? { milestones: [{ name: text("milestone_name"), target_date: text("milestone_target_date"), ...(text("milestone_description") ? { description: text("milestone_description") } : {}), ...(text("milestone_owner") ? { owner: text("milestone_owner") } : {}) }] } : {}), ...plain(["review_cadence"]), ...(list("implementation_dependencies").length ? { implementation_dependencies: list("implementation_dependencies") } : {}) }, sections);
  return sections;
}
function labelize(value: string) { return value.replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase()); }
function money(value: unknown) { const item = value as { amount?: number; currency?: string; unit_scale?: string }; return item?.amount !== undefined ? `${item.amount.toLocaleString(undefined, { maximumFractionDigits: 1 })} ${item.currency || ""} ${item.unit_scale || ""}` : "—"; }
function percent(value: unknown) { return typeof value === "number" ? `${(value * 100).toFixed(1)}%` : "—"; }
function columnName(number: number) { let result = ""; while (number) { const remainder = (number - 1) % 26; result = String.fromCharCode(65 + remainder) + result; number = Math.floor((number - 1) / 26); } return result; }
function dimensions(range: string) { const end = range.split(":").pop() || "A1"; const match = end.match(/^([A-Z]+)(\d+)$/); if (!match) return { rows: 1, columns: 1 }; let columns = 0; for (const letter of match[1]) columns = columns * 26 + letter.charCodeAt(0) - 64; return { rows: Number(match[2]), columns }; }
async function toBase64(file: File) { const buffer = await file.arrayBuffer(); let binary = ""; new Uint8Array(buffer).forEach((byte) => { binary += String.fromCharCode(byte); }); return btoa(binary); }
