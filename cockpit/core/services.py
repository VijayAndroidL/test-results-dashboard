"""Operations the pages use that go beyond editing one table. No Streamlit here."""

import re
from datetime import date

import pandas as pd
from sqlalchemy import Engine

from core import demo
from core.config import Config
from core.excel_io import ImportPreview
from core.frames import iter_rows
from core.models import MODELS, business_columns
from core.repository import SaveResult, append_rows, read_table, replace_all, update_fields

BUSINESS_TABLES = [
    "sprints",
    "features",
    "vsm_steps",
    "improvements",
    "open_points",
    "metrics_baseline",
    "gate_checks",
    "meeting_notes",
]
LINK = re.compile(r"^([FSI])(\d+)\b")


def all_tables(engine: Engine) -> dict[str, pd.DataFrame]:
    return {table: read_table(engine, table) for table in MODELS}


def load_demo(engine: Engine, config: Config, user: str, today: date) -> dict[str, SaveResult]:
    """Replace every business table with fake demo data."""
    tables = demo.generate(config, today)
    phase_one = config.lists.gates[0]
    tables["gate_checks"] = pd.DataFrame(
        [
            {"gate": gate, "criterion": criterion, "done": gate == phase_one or index < 2}
            for gate, items in config.gate_criteria.items()
            for index, criterion in enumerate(items)
            if gate in config.lists.gates[:2]
        ]
    )
    tables["meeting_notes"] = pd.DataFrame(
        [{"note_date": today, "text": "[DEMO] Agreed to review blocked access points first."}]
    )
    return {table: replace_all(engine, table, tables[table], user, config) for table in BUSINESS_TABLES}


def clear_all(engine: Engine, config: Config, user: str) -> None:
    for table in BUSINESS_TABLES:
        replace_all(engine, table, pd.DataFrame(columns=business_columns(table)), user, config)


def apply_import(engine: Engine, preview: ImportPreview, mode: str, user: str, config: Config) -> dict[str, SaveResult]:
    """Save a checked workbook. mode is 'replace' (each imported table) or 'append'."""
    if not preview.ok:
        raise ValueError("The workbook has problems; fix them before importing.")
    action = replace_all if mode == "replace" else append_rows
    # Sprints first, so that sprint names exist before rows that refer to them.
    ordered = sorted(preview.sheets, key=lambda sheet: sheet.table != "sprints")
    return {sheet.table: action(engine, sheet.table, sheet.rows, user, config) for sheet in ordered}


def set_gate_check(engine: Engine, gate: str, criterion: str, done: bool, user: str, config: Config) -> SaveResult:
    checks = read_table(engine, "gate_checks")
    match = checks[(checks["gate"] == gate) & (checks["criterion"] == criterion)]
    if match.empty:
        row = pd.DataFrame([{"gate": gate, "criterion": criterion, "done": done}])
        return append_rows(engine, "gate_checks", row, user, config)
    return update_fields(engine, "gate_checks", int(match.iloc[0]["id"]), {"done": done}, user, config)


def add_meeting_note(engine: Engine, text: str, today: date, user: str, config: Config) -> SaveResult:
    row = pd.DataFrame([{"note_date": today, "text": text.strip()}])
    return append_rows(engine, "meeting_notes", row, user, config)


def fill_closed_dates(points: pd.DataFrame, today: date) -> pd.DataFrame:
    """Closed points get today's date as closed_date when none was given."""
    points = points.copy()
    missing = (points["status"] == "Closed") & points["closed_date"].isna()
    points.loc[missing, "closed_date"] = today
    return points


def link_options(features: pd.DataFrame, steps: pd.DataFrame, improvements: pd.DataFrame) -> list[str]:
    """Values for open_points.linked_item: 'F<id> name', 'S<step_no> step', 'I<id> title'."""
    options = [""]
    options += [f"F{row.id} {row.name}" for row in iter_rows(features)]
    options += [f"S{row.step_no} {row.process_step}" for row in iter_rows(steps)]
    options += [f"I{row.id} {row.title}" for row in iter_rows(improvements)]
    return options


def blocked_improvements(
    improvements: pd.DataFrame, points: pd.DataFrame, sprints: pd.DataFrame, today: date
) -> pd.DataFrame:
    """Improvements that need attention, with the reason.

    Blocked: a Blocked open point links to it. Overdue: not Done or Rejected and its due
    sprint has ended.
    """
    active = improvements[~improvements["status"].isin(["Done", "Rejected"])].copy()
    blocked_ids = {
        int(match.group(2))
        for item in points.loc[points["status"] == "Blocked", "linked_item"]
        if (match := LINK.match(str(item))) and match.group(1) == "I"
    }
    ends = dict(zip(sprints["name"], sprints["end_date"], strict=True)) if not sprints.empty else {}
    reasons = []
    for row in iter_rows(active):
        reason = []
        if row.id in blocked_ids:
            reason.append("blocked by an open point")
        end = ends.get(row.due_sprint)
        if end is not None and end < today:
            reason.append(f"due sprint {row.due_sprint} has ended")
        reasons.append("; ".join(reason))
    active["reason"] = reasons
    return active[active["reason"] != ""]
