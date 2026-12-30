"""An st.data_editor with typed columns and an explicit "Save changes" button.

Saving writes the difference to the database and the audit log, clears the read cache and
starts a fresh editor (a new key), so edits are never applied twice.
"""

from collections.abc import Callable
from typing import Any

import pandas as pd
import streamlit as st

from components import state
from core.config import Config
from core.models import MODELS, business_columns
from core.repository import save_changes
from core.validation import CHOICES

LABELS = {"id": "ID", "updated_at": "Updated", "updated_by": "By"}


def column_config(table: str, config: Config, extra_options: dict[str, list[str]] | None = None) -> dict[str, Any]:
    columns: dict[str, Any] = {
        "id": st.column_config.NumberColumn("ID", disabled=True, width="small"),
        "updated_at": st.column_config.DatetimeColumn("Updated", disabled=True, format="YYYY-MM-DD HH:mm"),
        "updated_by": st.column_config.TextColumn("By", disabled=True, width="small"),
    }
    model = MODELS[table].__table__
    for name, list_name in CHOICES.get(table, {}).items():
        columns[name] = st.column_config.SelectboxColumn(name, options=getattr(config.lists, list_name), required=True)
    for name in business_columns(table):
        if name in columns:
            continue
        kind = type(model.columns[name].type).__name__.lower()
        if kind == "date":
            columns[name] = st.column_config.DateColumn(name, format="YYYY-MM-DD")
        elif kind == "float":
            columns[name] = st.column_config.NumberColumn(name, min_value=0, format="%g")
        elif kind == "integer":
            columns[name] = st.column_config.NumberColumn(name, min_value=0, step=1, format="%d")
        elif kind == "boolean":
            columns[name] = st.column_config.CheckboxColumn(name)
    if table == "vsm_steps":
        columns["pct_complete_accurate"] = st.column_config.NumberColumn(
            "pct_complete_accurate", min_value=0, max_value=100, format="%g"
        )
    for name, options in (extra_options or {}).items():
        columns[name] = st.column_config.SelectboxColumn(name, options=options)
    return columns


def editor(
    table: str,
    view: pd.DataFrame,
    config: Config,
    key: str,
    *,
    extra_options: dict[str, list[str]] | None = None,
    before_save: Callable[[pd.DataFrame], pd.DataFrame] | None = None,
    allow_add: bool = True,
    extra_columns: dict[str, Any] | None = None,
    height: int | None = None,
) -> None:
    """Show `view` (a filtered slice of `table`) for editing. Only rows in it are touched."""
    version = st.session_state.get(f"{key}-version", 0)
    editor_key = f"{key}-{version}"
    order = ["id", *business_columns(table), "updated_at", "updated_by"]
    shown = view[[c for c in order if c in view.columns]]
    columns = column_config(table, config, extra_options)
    if extra_columns:
        columns.update(extra_columns)
    edited = st.data_editor(
        shown,
        key=editor_key,
        column_config=columns,
        hide_index=True,
        num_rows="dynamic" if allow_add else "fixed",
        width="stretch",
        height=height or "auto",
    )
    changes = st.session_state.get(editor_key, {})
    pending = any(changes.get(part) for part in ("edited_rows", "added_rows", "deleted_rows"))
    left, right = st.columns([1, 4], vertical_alignment="center")
    clicked = left.button(
        "Save changes", key=f"{key}-save", type="primary", disabled=not pending, icon=":material/save:"
    )
    right.caption(
        "Unsaved changes. They are kept only after Save."
        if pending
        else "Edit cells, add rows at the bottom or select rows to delete, then save."
    )
    if clicked:
        to_save = before_save(edited) if before_save else edited
        result = save_changes(state.engine(), table, view, to_save, state.user(), config)
        if result.problems:
            st.error("Nothing was saved. Fix these first:\n\n" + "\n".join(f"- {p}" for p in result.problems))
            return
        state.invalidate()
        st.session_state[f"{key}-version"] = version + 1
        st.toast(f"Saved: {result.inserted} added, {result.updated} changed, {result.deleted} deleted.")
        st.rerun()
