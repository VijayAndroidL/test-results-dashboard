import io
from typing import Any

import pandas as pd
import pytest

from dashboard.data import (
    RESULT_COLUMNS,
    DataError,
    clean_results,
    load_workbook,
    template,
    to_excel,
    workbook_sheets,
)
from dashboard.sample import generate


def results(**changes: Any) -> pd.DataFrame:
    row = dict(
        zip(
            RESULT_COLUMNS,
            ["2026-12-01", "2026.12.0", "virtual", "media", "T1", "passed", 10, None],
            strict=True,
        )
    )
    row.update(changes)
    return pd.DataFrame([row])


def excel(sheets: dict[str, pd.DataFrame]) -> io.BytesIO:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
    buffer.seek(0)
    return buffer


def test_names_and_values_are_normalised() -> None:
    raw = results(result=" PASS ").rename(columns={"test_id": "Test ID", "date": " Date"})
    clean = clean_results(raw)
    assert clean.loc[0, "result"] == "passed"
    assert clean.loc[0, "test_id"] == "T1"
    assert clean.loc[0, "defect"] == ""


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"result": "maybe"}, "row 2: result 'maybe' is not one of passed"),
        ({"date": "soon"}, "row 2: date is missing or not a date"),
        ({"feature": "  "}, "row 2: feature is empty"),
        ({"duration_s": -1}, "row 2: duration_s is negative"),
    ],
)
def test_bad_values_name_the_row(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(DataError) as error:
        clean_results(results(**changes))
    assert any(message in problem for problem in error.value.problems)


def test_missing_column_and_long_problem_lists() -> None:
    with pytest.raises(DataError, match="missing column result"):
        clean_results(results().drop(columns="result"))
    many = pd.concat([results(result="?")] * 15, ignore_index=True)
    with pytest.raises(DataError) as error:
        clean_results(many)
    assert error.value.problems[-1] == "... and 5 more"


def test_single_unnamed_sheet_is_read_as_results() -> None:
    workbook = load_workbook(excel({"Sheet1": results()}))
    assert len(workbook.results) == 1
    assert workbook.test_cases is None


def test_problems_from_all_sheets_are_reported_together() -> None:
    cases = pd.DataFrame([{"test_id": "T1", "feature": "media", "automation_status": "soon"}])
    milestones = pd.DataFrame([{"date": "bad", "label": "RC1"}])
    source = excel({"results": results(result="?"), "test_cases": cases, "milestones": milestones})
    with pytest.raises(DataError) as error:
        load_workbook(source)
    text = " ".join(error.value.problems)
    assert "results row 2" in text
    assert "test_cases row 2: automation_status 'soon'" in text
    assert "milestones row 2: date" in text


def test_unreadable_file_and_missing_results_sheet() -> None:
    with pytest.raises(DataError, match="Not a readable Excel file"):
        load_workbook(io.BytesIO(b"not excel"))
    with pytest.raises(DataError, match="sheet named 'results'"):
        load_workbook(excel({"a": results(), "b": results()}))


def test_template_and_sample_round_trip() -> None:
    assert load_workbook(io.BytesIO(template())).milestones is not None
    original = generate()
    again = load_workbook(io.BytesIO(to_excel(workbook_sheets(original))))
    pd.testing.assert_frame_equal(again.results, original.results, check_dtype=False)
    assert again.test_cases is not None and original.test_cases is not None
    assert len(again.test_cases) == len(original.test_cases)
    assert again.milestones is not None and original.milestones is not None
    assert again.milestones["highlight"].tolist() == original.milestones["highlight"].tolist()
