import io
from datetime import date

import pandas as pd
from openpyxl import load_workbook
from sqlalchemy import Engine

from core import excel_io
from core.config import Config
from core.db import make_engine
from core.models import business_columns
from core.services import all_tables, apply_import, load_demo

TODAY = date(2026, 1, 15)


def test_export_then_import_gives_the_same_data(engine: Engine, config: Config, tmp_path) -> None:  # type: ignore[no-untyped-def]
    load_demo(engine, config, "t", TODAY)
    before = all_tables(engine)
    workbook = excel_io.export_workbook(before)

    preview = excel_io.read_workbook(io.BytesIO(workbook), config)
    assert preview.ok, preview.report()
    assert {s.sheet for s in preview.sheets} == set(excel_io.SHEETS)

    other = make_engine(tmp_path / "other.db")
    apply_import(other, preview, "replace", "t", config)
    after = all_tables(other)
    for table in excel_io.SHEETS.values():
        columns = business_columns(table)
        left = before[table][columns].reset_index(drop=True)
        right = after[table][columns].reset_index(drop=True)
        pd.testing.assert_frame_equal(left, right, check_dtype=False, obj=table)

    # Same structure back: export of the imported data has the same sheets and headers.
    again = load_workbook(io.BytesIO(excel_io.export_workbook(after)))
    first = load_workbook(io.BytesIO(workbook))
    assert again.sheetnames == first.sheetnames
    for name in excel_io.SHEETS:
        assert [c.value for c in again[name][1]] == [c.value for c in first[name][1]]


def test_template_has_every_sheet_and_column() -> None:
    book = load_workbook(io.BytesIO(excel_io.template()))
    for sheet, table in excel_io.SHEETS.items():
        assert [c.value for c in book[sheet][1]] == business_columns(table)


def _workbook(sheets: dict[str, pd.DataFrame]) -> io.BytesIO:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
    buffer.seek(0)
    return buffer


def _empty(table: str) -> pd.DataFrame:
    return pd.DataFrame(columns=business_columns(table))


def test_missing_sheet_is_reported(config: Config) -> None:
    preview = excel_io.read_workbook(_workbook({"Coverage": _empty("features")}), config)
    assert not preview.ok
    assert "Missing sheet: VSM steps" in preview.report()


def test_bad_values_are_reported_with_excel_row_numbers(config: Config) -> None:
    coverage = pd.DataFrame(
        [{"name": "A", "cluster": "Android", "framework": "QA", "automation_status": "Done", "priority": "High"}]
    )
    sheets = {
        "VSM steps": _empty("vsm_steps"),
        "Coverage": coverage,
        "AI opportunities": _empty("improvements"),
        "Metrics": _empty("metrics_baseline"),
    }
    preview = excel_io.read_workbook(_workbook(sheets), config)
    assert not preview.ok
    sheet = next(s for s in preview.sheets if s.sheet == "Coverage")
    assert [str(p) for p in sheet.problems] == [
        "Row 2, automation_status: 'Done' is not one of Automated, Partly automated, Not automated"
    ]
    assert "manual_effort_h_per_sprint" in sheet.defaulted_columns  # optional, left empty


def test_not_an_excel_file(config: Config) -> None:
    preview = excel_io.read_workbook(io.BytesIO(b"hello"), config)
    assert not preview.ok and preview.errors
