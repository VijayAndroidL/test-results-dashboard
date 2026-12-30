"""Check rows before they are saved: types, required values and the lists in config."""

from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from core.config import Config
from core.models import MODELS, business_columns

# column -> name of the config list its values must come from
CHOICES: dict[str, dict[str, str]] = {
    "features": {
        "cluster": "clusters",
        "framework": "frameworks",
        "automation_status": "automation_status",
        "priority": "priorities",
    },
    "vsm_steps": {
        "cluster": "clusters",
        "framework": "frameworks",
        "mode": "vsm_modes",
        "ai_type": "ai_types",
        "priority": "priorities",
    },
    "improvements": {
        "ai_type": "ai_types",
        "effort": "efforts",
        "priority": "priorities",
        "gate": "gates",
        "status": "improvement_status",
    },
    "open_points": {
        "category": "open_point_categories",
        "priority": "priorities",
        "status": "open_point_status",
    },
}
REQUIRED: dict[str, list[str]] = {
    "features": ["name"],
    "vsm_steps": ["step_no", "process_step"],
    "improvements": ["title"],
    "open_points": ["title", "raised_date"],
    "sprints": ["name", "start_date", "end_date"],
    "metrics_baseline": ["kpi", "baseline_value", "target_value", "current_value", "measured_on"],
    "gate_checks": ["gate", "criterion"],
    "meeting_notes": ["note_date", "text"],
}
RANGES: dict[str, tuple[float, float]] = {"pct_complete_accurate": (0, 100)}


@dataclass(frozen=True)
class Problem:
    row: int  # 1-based position in the checked rows
    column: str
    message: str

    def __str__(self) -> str:
        return f"Row {self.row}, {self.column}: {self.message}"


def _kind(table: str, column: str) -> str:
    sql_type = MODELS[table].__table__.columns[column].type
    return type(sql_type).__name__.lower()


def _empty(value: Any) -> bool:
    return (
        value is None
        or (isinstance(value, float) and pd.isna(value))
        or (isinstance(value, str) and not value.strip())
        or value is pd.NaT
    )


def clean_rows(table: str, frame: pd.DataFrame, config: Config) -> tuple[pd.DataFrame, list[Problem]]:
    """Coerce types and check values. Returns cleaned rows and every problem found."""
    columns = business_columns(table)
    rows = frame.copy()
    for column in columns:
        if column not in rows.columns:
            rows[column] = None
    keep = [*([c for c in ["id"] if c in rows.columns]), *columns]
    rows = rows[keep].reset_index(drop=True)
    problems: list[Problem] = []

    for column in columns:
        kind = _kind(table, column)
        nullable = MODELS[table].__table__.columns[column].nullable
        for position, value in enumerate(rows[column].tolist()):
            row = position + 1
            if _empty(value):
                if column in REQUIRED.get(table, []):
                    problems.append(Problem(row, column, "is required"))
                rows.at[position, column] = None if (nullable or kind not in {"string", "text"}) else ""
                continue
            try:
                coerced = _coerce(kind, value)
            except ValueError as error:
                problems.append(Problem(row, column, str(error)))
                continue
            rows.at[position, column] = coerced
            if kind not in {"float", "integer"}:
                continue
            low_high = RANGES.get(column)
            if low_high and not low_high[0] <= coerced <= low_high[1]:
                problems.append(Problem(row, column, f"must be between {low_high[0]:g} and {low_high[1]:g}"))
            elif coerced < 0 and column not in RANGES:
                problems.append(Problem(row, column, "must not be negative"))

        allowed_list = CHOICES.get(table, {}).get(column)
        if allowed_list:
            allowed = getattr(config.lists, allowed_list)
            for position, value in enumerate(rows[column].tolist()):
                if not _empty(value) and value not in allowed:
                    problems.append(Problem(position + 1, column, f"{value!r} is not one of {', '.join(allowed)}"))
                elif _empty(value):
                    problems.append(Problem(position + 1, column, "is required"))

    if table == "sprints":
        for position, (start, end) in enumerate(zip(rows["start_date"], rows["end_date"], strict=True)):
            if isinstance(start, date) and isinstance(end, date) and end < start:
                problems.append(Problem(position + 1, "end_date", "is before start_date"))
    return rows, problems


def _coerce(kind: str, value: Any) -> Any:
    if kind in {"string", "text"}:
        return str(value).strip()
    if kind == "integer":
        number = float(value)
        if not number.is_integer():
            raise ValueError(f"{value!r} is not a whole number")
        return int(number)
    if kind == "float":
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{value!r} is not a number") from None
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in {"true", "yes", "y", "1", "x"}:
            return True
        if text in {"false", "no", "n", "0"}:
            return False
        raise ValueError(f"{value!r} is not yes or no")
    if kind == "date":
        parsed = pd.to_datetime(value, errors="coerce", dayfirst=False)
        if pd.isna(parsed):
            raise ValueError(f"{value!r} is not a date")
        return parsed.date()
    if kind == "datetime":
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            raise ValueError(f"{value!r} is not a date and time")
        return parsed.to_pydatetime()
    return value
