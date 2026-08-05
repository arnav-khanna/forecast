from dataclasses import replace
from pathlib import Path

from financial_forecasting.parser_adapter import ParserAdapter
from financial_forecasting.schemas import CanonicalDataset, Observation, ReportingBasis, RowRole, SeriesClass, SeriesData, ValueStatus


ROOT = Path(__file__).resolve().parents[2]
PARSER = ROOT / "parser"
FILLED_XLSX = PARSER / "input" / "MIS_Filled_Sample.xlsx"
BEST_BUY_XLSX = PARSER / "input" / "Best_Buy_MIS_Exact_Template.xlsx"
TARGET_XLSX = PARSER / "input" / "Target_MIS_Exact_Template.xlsx"
WALMART_XLSX = PARSER / "input" / "Walmart_MIS_Exact_Template.xlsx"
CORPORACION_XLSX = [
    PARSER / "input" / "Corporacion_2013.xlsx",
    PARSER / "input" / "Corporacion_2014.xlsx",
    PARSER / "input" / "Corporacion_2015.xlsx",
]
ROSSMANN_2013_XLSX = PARSER / "input" / "Rossmann_2013.xlsx"
ROSSMANN_2014_XLSX = PARSER / "input" / "Rossmann_2014.xlsx"
BLANK_XLSX = PARSER / "template" / "MIS.xlsx"
PARSER_JSON = PARSER / "output" / "output.json"


def populated(entity="company_001"):
    return ParserAdapter().canonicalize(PARSER_JSON, entity)


def series(values, line="test", category=SeriesClass.UNKNOWN):
    periods = tuple("2024-{:02d}".format(index + 1) for index in range(len(values)))
    return SeriesData("e", line, periods, tuple(values), "INR_lakhs", category)


def observation(period="2025-01", value=1.0, basis=ReportingBasis.ACTUAL, source="a.xlsx", entity="e", line="sales"):
    return Observation(entity, period, line, "Sales", "Revenue", value, "INR_lakhs", ValueStatus.REPORTED_VALUE, None, source, "P&L", "C7", 7, basis, RowRole.REPORTED_INPUT)
