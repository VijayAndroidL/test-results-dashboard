"""Read and write tables. Every change is written to audit_log in the same transaction."""

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, cast

import pandas as pd
from sqlalchemy import Engine, Table, delete, insert, select, update

from core.config import Config
from core.models import MODELS, AuditLog, business_columns
from core.validation import Problem, clean_rows


def read_table(engine: Engine, table: str) -> pd.DataFrame:
    model = MODELS[table]
    columns = [column.name for column in model.__table__.columns]
    with engine.connect() as connection:
        rows = connection.execute(select(model.__table__).order_by(model.__table__.c.id)).all()
    frame = pd.DataFrame([tuple(row) for row in rows], columns=columns)
    for column in columns:
        sql_column = model.__table__.columns[column]
        kind = type(sql_column.type).__name__.lower()
        if kind in {"string", "text"} and sql_column.nullable:
            frame[column] = frame[column].astype(object).where(frame[column].notna(), None)
        elif kind in {"string", "text"}:
            frame[column] = frame[column].fillna("").astype(str)
        elif kind == "float":
            frame[column] = pd.to_numeric(frame[column]).astype(float)
        elif kind == "integer":
            numbers = pd.to_numeric(frame[column])
            frame[column] = numbers.astype(int) if numbers.notna().all() else numbers
        elif kind == "boolean":
            frame[column] = frame[column].astype(object).map(lambda v: None if v is None else bool(v))
        elif kind == "date":
            frame[column] = pd.to_datetime(frame[column]).dt.date
            frame[column] = frame[column].where(frame[column].notna(), None)
    return frame


@dataclass
class SaveResult:
    inserted: int = 0
    updated: int = 0
    deleted: int = 0
    problems: list[Problem] = field(default_factory=list)

    @property
    def changed(self) -> int:
        return self.inserted + self.updated + self.deleted


def _text(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _same(old: Any, new: Any) -> bool:
    return _text(old) == _text(new) or (
        isinstance(old, (int, float)) and isinstance(new, (int, float)) and float(old) == float(new)
    )


def save_changes(
    engine: Engine,
    table: str,
    original: pd.DataFrame,
    edited: pd.DataFrame,
    user: str,
    config: Config,
    *,
    allow_delete: bool = True,
) -> SaveResult:
    """Apply the difference between `original` and `edited` (both may be filtered views).

    Rows with an id that are missing from `edited` are deleted; rows without an id are new.
    Nothing is written if any row has a problem.
    """
    clean, problems = clean_rows(table, edited, config)
    if problems:
        return SaveResult(problems=problems)
    model = cast(Table, MODELS[table].__table__)
    columns = business_columns(table)
    before = {int(row["id"]): row for row in original.to_dict("records") if pd.notna(row.get("id"))}
    now = datetime.now().replace(microsecond=0)
    result = SaveResult()
    audit: list[dict[str, Any]] = []

    with engine.begin() as connection:
        kept: set[int] = set()
        for row in clean.to_dict("records"):
            record_id = row.get("id")
            values = {column: row[column] for column in columns}
            if record_id is None or pd.isna(record_id):
                key = connection.execute(
                    insert(model).values(**values, updated_by=user, created_at=now, updated_at=now)
                ).inserted_primary_key
                assert key is not None
                new_id = key[0]
                audit.append(_entry(table, int(new_id), "*", None, json.dumps(values, default=str), user, now))
                result.inserted += 1
                continue
            record_id = int(record_id)
            kept.add(record_id)
            old = before.get(record_id)
            if old is None:
                continue  # not in the view the person edited; leave it alone
            changes = {c: values[c] for c in columns if not _same(old.get(c), values[c])}
            if changes:
                connection.execute(
                    update(model).where(model.c.id == record_id).values(**changes, updated_by=user, updated_at=now)
                )
                audit.extend(
                    _entry(table, record_id, c, _text(old.get(c)), _text(v), user, now) for c, v in changes.items()
                )
                result.updated += 1
        if allow_delete:
            for record_id in sorted(set(before) - kept):
                connection.execute(delete(model).where(model.c.id == record_id))
                snapshot = {c: before[record_id].get(c) for c in columns}
                audit.append(_entry(table, record_id, "*", json.dumps(snapshot, default=str), None, user, now))
                result.deleted += 1
        if audit:
            connection.execute(insert(cast(Table, AuditLog.__table__)), audit)
    return result


def update_fields(
    engine: Engine, table: str, record_id: int, values: dict[str, Any], user: str, config: Config
) -> SaveResult:
    """Change some fields of one record, with the same checks and audit as a table save."""
    current = read_table(engine, table)
    row = current[current["id"] == record_id]
    if row.empty:
        raise KeyError(f"{table} has no record {record_id}")
    edited = row.copy()
    for column, value in values.items():
        edited[column] = [value]
    return save_changes(engine, table, row, edited, user, config, allow_delete=False)


def replace_all(engine: Engine, table: str, rows: pd.DataFrame, user: str, config: Config) -> SaveResult:
    """Import: delete every record and insert `rows` (which must not carry ids)."""
    return save_changes(
        engine, table, read_table(engine, table), rows.drop(columns="id", errors="ignore"), user, config
    )


def append_rows(engine: Engine, table: str, rows: pd.DataFrame, user: str, config: Config) -> SaveResult:
    empty = read_table(engine, table).iloc[0:0]
    return save_changes(engine, table, empty, rows.drop(columns="id", errors="ignore"), user, config)


def _entry(
    table: str, record_id: int, column: str, old: str | None, new: str | None, user: str, now: datetime
) -> dict[str, Any]:
    return {
        "table": table,
        "record_id": record_id,
        "field": column,
        "old_value": old,
        "new_value": new,
        "changed_by": user,
        "changed_at": now,
    }
