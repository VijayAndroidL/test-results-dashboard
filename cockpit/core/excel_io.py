"""Excel import and export.

Import sheets (column names exactly as the database fields):
  "VSM steps" -> vsm_steps, "Coverage" -> features, "AI opportunities" -> improvements,
  "Metrics" -> metrics_baseline, and optionally "Open points" -> open_points,
  "Sprints" -> sprints.
Export writes the same sheets plus "Audit log", so an export can be imported again.
"""

import io
from dataclasses import dataclass, field, replace
from typing import IO

import pandas as pd

from core.config import Config
from core.models import business_columns
from core.validation import CHOICES, REQUIRED, Problem, clean_rows

SHEETS = {
    "VSM steps": "vsm_steps",
    "Coverage": "features",
    "AI opportunities": "improvements",
    "Metrics": "metrics_baseline",
    "Open points": "open_points",
    "Sprints": "sprints",
}
REQUIRED_SHEETS = ["VSM steps", "Coverage", "AI opportunities", "Metrics"]
EXTRA_EXPORTS = {"Audit log": "audit_log", "Gate checks": "gate_checks", "Meeting notes": "meeting_notes"}


@dataclass
class SheetImport:
    sheet: str
    table: str
    rows: pd.DataFrame
    problems: list[Problem] = field(default_factory=list)
    unknown_columns: list[str] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)  # required: blocks the import
    defaulted_columns: list[str] = field(default_factory=list)  # optional: left empty

    @property
    def ok(self) -> bool:
        return not self.problems and not self.missing_columns


@dataclass
class ImportPreview:
    sheets: list[SheetImport]
    errors: list[str] = field(default_factory=list)  # workbook-level problems

    @property
    def ok(self) -> bool:
        return not self.errors and all(sheet.ok for sheet in self.sheets)

    def report(self) -> list[str]:
        lines = list(self.errors)
        for sheet in self.sheets:
            lines += [f"{sheet.sheet}: missing column {c}" for c in sheet.missing_columns]
            lines += [f"{sheet.sheet}: {problem}" for problem in sheet.problems]
        return lines


def read_workbook(source: IO[bytes], config: Config) -> ImportPreview:
    """Read and check every known sheet. Nothing is saved here."""
    try:
        excel = pd.ExcelFile(source)
    except Exception as error:
        return ImportPreview([], [f"Not a readable Excel file ({error})"])
    with excel:
        names = {str(name).strip().lower(): str(name) for name in excel.sheet_names}
        missing = [sheet for sheet in REQUIRED_SHEETS if sheet.lower() not in names]
        if missing:
            return ImportPreview([], [f"Missing sheet: {sheet}" for sheet in missing])
        sheets = []
        for sheet, table in SHEETS.items():
            if sheet.lower() not in names:
                continue
            # Only blank cells are empty: "None" and "NA" are real values (framework None, AI type None).
            raw = pd.read_excel(
                excel, sheet_name=names[sheet.lower()], dtype=object, keep_default_na=False, na_values=[""]
            )
            raw = raw.rename(columns=lambda c: str(c).strip()).dropna(how="all")
            expected = business_columns(table)
            unknown = [c for c in raw.columns if c not in expected and c != "id"]
            absent = [c for c in expected if c not in raw.columns]
            required = [c for c in absent if c in REQUIRED.get(table, []) or c in CHOICES.get(table, {})]
            optional = [c for c in absent if c not in required]
            rows, problems = clean_rows(table, raw.drop(columns=["id"], errors="ignore"), config)
            problems = [p for p in problems if p.column not in required]  # reported once, below
            # Report Excel row numbers: the header is row 1.
            problems = [replace(problem, row=problem.row + 1) for problem in problems]
            sheets.append(SheetImport(sheet, table, rows, problems, unknown, required, optional))
    return ImportPreview(sheets)


def export_workbook(tables: dict[str, pd.DataFrame]) -> bytes:
    """Write every table. Business sheets keep only importable columns, in field order."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sheet, table in {**SHEETS, **EXTRA_EXPORTS}.items():
            frame = tables.get(table)
            if frame is None:
                continue
            if table in SHEETS.values():
                frame = frame[business_columns(table)]
            frame.to_excel(writer, sheet_name=sheet, index=False)
            writer.sheets[sheet].freeze_panes = "A2"
    return buffer.getvalue()


def template() -> bytes:
    """An empty workbook with every import sheet and its columns."""
    empty = {table: pd.DataFrame(columns=business_columns(table)) for table in SHEETS.values()}
    return export_workbook(empty)
