"""Read and check the Excel workbook.

Sheets (names and column names are matched without regard to case or spaces):

- `results` (required): one row per test execution.
- `test_cases` (optional): one row per test case, with its automation status.
- `milestones` (optional): dated events, drawn as markers on the time charts.

A workbook with a single sheet is read as `results`.
"""

import io
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO

import pandas as pd

RESULT_COLUMNS = ["date", "image", "target", "feature", "test_id", "result", "duration_s", "defect"]
RESULT_REQUIRED = RESULT_COLUMNS[:6]
CASE_COLUMNS = [
    "test_id",
    "feature",
    "title",
    "priority",
    "automation_status",
    "added",
    "automated_on",
]
CASE_REQUIRED = ["test_id", "feature", "automation_status"]
MILESTONE_COLUMNS = ["date", "label", "highlight"]  # highlight: yes/no, optional

RESULTS = ["passed", "failed", "skipped"]
AUTOMATION = ["automated", "in progress", "planned", "manual"]
MAX_PROBLEMS = 10

_RESULT_NAMES = {
    "pass": "passed",
    "passed": "passed",
    "ok": "passed",
    "fail": "failed",
    "failed": "failed",
    "error": "failed",
    "skip": "skipped",
    "skipped": "skipped",
}
_YES_NO = {
    "yes": "yes",
    "y": "yes",
    "true": "yes",
    "1": "yes",
    "x": "yes",
    "no": "no",
    "n": "no",
    "false": "no",
    "0": "no",
    "": "no",
    "nan": "no",
    "none": "no",
}
_AUTOMATION_NAMES = {
    "automated": "automated",
    "done": "automated",
    "in progress": "in progress",
    "in_progress": "in progress",
    "in-progress": "in progress",
    "wip": "in progress",
    "planned": "planned",
    "to do": "planned",
    "todo": "planned",
    "manual": "manual",
    "not automatable": "manual",
}


@dataclass(frozen=True)
class Workbook:
    results: pd.DataFrame
    test_cases: pd.DataFrame | None = None
    milestones: pd.DataFrame | None = None


class DataError(ValueError):
    """The workbook cannot be used. `problems` lists what to fix, by sheet and row."""

    def __init__(self, problems: list[str]) -> None:
        extra = len(problems) - MAX_PROBLEMS
        self.problems = problems[:MAX_PROBLEMS] + ([f"... and {extra} more"] if extra > 0 else [])
        super().__init__("; ".join(self.problems))


def load_workbook(source: str | IO[bytes]) -> Workbook:
    try:
        excel = pd.ExcelFile(source)
    except Exception as error:
        raise DataError([f"Not a readable Excel file ({error})"]) from error
    with excel:
        sheets = {_key(str(name)): str(name) for name in excel.sheet_names}
        if "results" not in sheets and len(sheets) == 1:
            sheets = {"results": next(iter(sheets.values()))}
        if "results" not in sheets:
            raise DataError(["The workbook needs a sheet named 'results'"])
        frames = {
            key: pd.read_excel(excel, sheet_name=name, dtype=object) for key, name in sheets.items()
        }

    problems: list[str] = []
    results = _collect(problems, clean_results, frames["results"])
    cases = _collect(problems, clean_test_cases, frames.get("test_cases"))
    milestones = _collect(problems, clean_milestones, frames.get("milestones"))
    if problems:
        raise DataError(problems)
    assert results is not None
    return Workbook(results, cases, milestones)


def _collect(
    problems: list[str],
    cleaner: Callable[[pd.DataFrame], pd.DataFrame],
    raw: pd.DataFrame | None,
) -> pd.DataFrame | None:
    if raw is None:
        return None
    try:
        return cleaner(raw)
    except DataError as error:
        problems.extend(error.problems)
        return None


def _key(name: str) -> str:
    return name.strip().lower().replace(" ", "_")


class _Sheet:
    """Shared checks; every problem is recorded with its sheet name and Excel row."""

    def __init__(self, name: str, raw: pd.DataFrame, required: list[str], columns: list[str]):
        self.name = name
        frame = raw.rename(columns=lambda column: _key(str(column))).dropna(how="all")
        missing = [column for column in required if column not in frame.columns]
        if missing:
            raise DataError([f"{name}: missing column {column}" for column in missing])
        for column in columns:
            if column not in frame.columns:
                frame[column] = None
        self.frame = frame[columns].copy()
        self.row = self.frame.index.to_series() + 2  # the header is row 1
        self.problems: list[str] = []

    def report(self, bad: pd.Series, message: str) -> None:
        self.problems.extend(f"{self.name} row {row}: {message}" for row in self.row[bad])

    def text(self, column: str, *, required: bool = True) -> None:
        self.frame[column] = self.frame[column].map(
            lambda value: "" if pd.isna(value) else str(value).strip()
        )
        if required:
            self.report(self.frame[column] == "", f"{column} is empty")

    def dates(self, column: str, *, required: bool = True) -> None:
        given = self.frame[column].notna()
        self.frame[column] = pd.to_datetime(self.frame[column], errors="coerce").dt.normalize()
        bad = self.frame[column].isna() & (given | required)
        self.report(bad, f"{column} is {'missing or ' if required else ''}not a date")

    def choice(self, column: str, names: dict[str, str], allowed: list[str]) -> None:
        original = self.frame[column]
        self.frame[column] = original.map(lambda value: names.get(str(value).strip().lower(), ""))
        bad = self.frame[column] == ""
        for row, value in zip(self.row[bad], original[bad], strict=True):
            self.problems.append(
                f"{self.name} row {row}: {column} {value!r} is not one of {', '.join(allowed)}"
            )

    def done(self, sort: list[str]) -> pd.DataFrame:
        if self.problems:
            raise DataError(self.problems)
        if self.frame.empty:
            raise DataError([f"{self.name}: the sheet has no data rows"])
        return self.frame.sort_values(sort).reset_index(drop=True)


def clean_results(raw: pd.DataFrame) -> pd.DataFrame:
    sheet = _Sheet("results", raw, RESULT_REQUIRED, RESULT_COLUMNS)
    for column in ["image", "target", "feature", "test_id"]:
        sheet.text(column)
    sheet.text("defect", required=False)
    sheet.dates("date")
    sheet.choice("result", _RESULT_NAMES, RESULTS)
    sheet.frame["duration_s"] = pd.to_numeric(sheet.frame["duration_s"], errors="coerce")
    sheet.report(sheet.frame["duration_s"] < 0, "duration_s is negative")
    return sheet.done(["date", "target", "test_id"])


def clean_test_cases(raw: pd.DataFrame) -> pd.DataFrame:
    sheet = _Sheet("test_cases", raw, CASE_REQUIRED, CASE_COLUMNS)
    for column in ["test_id", "feature"]:
        sheet.text(column)
    for column in ["title", "priority"]:
        sheet.text(column, required=False)
    sheet.choice("automation_status", _AUTOMATION_NAMES, AUTOMATION)
    sheet.dates("added", required=False)
    sheet.dates("automated_on", required=False)
    sheet.report(sheet.frame["test_id"].duplicated(keep="first"), "test_id appears twice")
    return sheet.done(["feature", "test_id"])


def clean_milestones(raw: pd.DataFrame) -> pd.DataFrame:
    sheet = _Sheet("milestones", raw, MILESTONE_COLUMNS[:2], MILESTONE_COLUMNS)
    sheet.dates("date")
    sheet.text("label")
    sheet.choice("highlight", _YES_NO, ["yes", "no"])
    sheet.frame["highlight"] = sheet.frame["highlight"] == "yes"
    return sheet.done(["date"])


def to_excel(sheets: dict[str, pd.DataFrame]) -> bytes:
    """Write sheets in the input format, so a download can be uploaded again."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            output = frame.copy()
            for column in output.columns:
                if pd.api.types.is_datetime64_any_dtype(output[column]):
                    output[column] = output[column].dt.date
            output.to_excel(writer, sheet_name=name, index=False)
    return buffer.getvalue()


def workbook_sheets(workbook: Workbook) -> dict[str, pd.DataFrame]:
    sheets = {"results": workbook.results}
    if workbook.test_cases is not None:
        sheets["test_cases"] = workbook.test_cases
    if workbook.milestones is not None:
        sheets["milestones"] = workbook.milestones
    return sheets


def template() -> bytes:
    """An Excel file with every sheet, its columns and one example row each."""
    day = pd.Timestamp("2026-12-01")
    return to_excel(
        {
            "results": pd.DataFrame(
                [[day, "2026.12.0", "virtual", "media", "IVI-MED-001", "passed", 42.5, ""]],
                columns=RESULT_COLUMNS,
            ),
            "test_cases": pd.DataFrame(
                [["IVI-MED-001", "media", "Play a USB playlist", "P1", "automated", day, day]],
                columns=CASE_COLUMNS,
            ),
            "milestones": pd.DataFrame([[day, "RC1", "no"]], columns=MILESTONE_COLUMNS),
        }
    )
