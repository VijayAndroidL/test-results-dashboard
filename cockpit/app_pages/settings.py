"""Data & Settings: import, export, backup, restore, sprints, config lists, demo data, audit log."""

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from components import editable_table, state
from core import calculations as calc
from core import excel_io
from core.config import Config, save_config
from core.db import RestoreError, backup_bytes, restore
from core.repository import append_rows
from core.services import all_tables, apply_import, clear_all, load_demo

config = state.config()
today = state.today()

st.title("Data & Settings")
tab_import, tab_export, tab_backup, tab_sprints, tab_config, tab_demo, tab_audit = st.tabs(
    ["Import", "Export", "Backup & restore", "Sprints", "Settings", "Demo data", "Audit log"]
)

with tab_import:
    st.markdown(
        "Upload a workbook with the sheets **VSM steps**, **Coverage**, **AI opportunities** and **Metrics** "
        "(optional: **Open points**, **Sprints**). Column names must match the database fields; the "
        "template has them all. Nothing is saved until you press Import."
    )
    st.download_button(
        "Download empty template", excel_io.template(), "cockpit_template.xlsx", icon=":material/description:"
    )
    upload = st.file_uploader("Workbook", type=["xlsx"], key="import_file")
    if upload is not None:
        preview = excel_io.read_workbook(upload, config)
        for error in preview.errors:
            st.error(error)
        for sheet in preview.sheets:
            with st.expander(
                f"{sheet.sheet} → {sheet.table}: {len(sheet.rows)} rows "
                f"{'✔' if sheet.ok else '✖ ' + str(len(sheet.problems) + len(sheet.missing_columns)) + ' problems'}",
                expanded=not sheet.ok,
            ):
                if sheet.missing_columns:
                    st.error("Missing required columns: " + ", ".join(sheet.missing_columns))
                if sheet.defaulted_columns:
                    st.info("Not in the sheet, left empty: " + ", ".join(sheet.defaulted_columns))
                if sheet.unknown_columns:
                    st.warning("Ignored, not a field: " + ", ".join(sheet.unknown_columns))
                if sheet.problems:
                    st.dataframe(pd.DataFrame([vars(p) for p in sheet.problems]), hide_index=True, width="stretch")
                st.dataframe(sheet.rows.head(50), hide_index=True, width="stretch")
        if preview.sheets:
            mode = st.radio(
                "Mode",
                ["replace", "append"],
                horizontal=True,
                key="import_mode",
                format_func={"replace": "Replace the imported tables", "append": "Append rows"}.get,
            )
            if st.button("Import", type="primary", disabled=not preview.ok, icon=":material/upload:"):
                results = apply_import(state.engine(), preview, mode, state.user(), config)
                state.invalidate()
                st.success("Imported: " + ", ".join(f"{t} {r.inserted} rows" for t, r in results.items()))
            if not preview.ok:
                st.caption("Fix the problems in the workbook and upload it again.")

with tab_export:
    st.markdown(
        "The full workbook has every table, in the import format, plus gate checks, meeting notes and the audit log."
    )
    st.download_button(
        "Export full workbook",
        excel_io.export_workbook(all_tables(state.engine())),
        f"cockpit_export_{today:%Y%m%d}.xlsx",
        type="primary",
        icon=":material/download:",
    )

with tab_backup:
    st.markdown(f"Database file: `{state.database_path().name}` in the app's data folder.")
    if state.database_path().exists():
        st.download_button(
            "Download backup",
            backup_bytes(state.database_path()),
            f"cockpit_backup_{today:%Y%m%d}.db",
            icon=":material/backup:",
        )
    st.markdown("**Restore**")
    st.caption("Replaces every table with the backup. A copy of the current file is kept next to it first.")
    backup = st.file_uploader("Backup file (.db)", type=["db", "sqlite"], key="restore_file")
    sure = st.checkbox("I understand that restoring replaces all current data", key="restore_sure")
    if st.button("Restore", disabled=backup is None or not sure, icon=":material/restore:"):
        try:
            kept = restore(state.database_path(), backup.getvalue(), state.engine())  # type: ignore[union-attr]
        except RestoreError as error:
            st.error(str(error))
        else:
            state.invalidate()
            st.success(f"Restored. The previous database was kept as {kept.name}.")

with tab_sprints:
    sprints = state.table("sprints")
    st.caption(
        f"Normal sprints are {config.sprints.length_days} days; the last sprint of a release is "
        f"{config.sprints.release_length_days} days. A release ends with a sprint marked is_release_sprint."
    )
    editable_table.editor("sprints", sprints.sort_values("start_date"), config, "sprints-editor")
    with st.expander("Generate sprints"), st.form("generate"):
        a, b, c = st.columns(3)
        start = a.date_input("First sprint starts", today)
        count = b.number_input("Number of sprints", 1, 52, 8)
        per_release = c.number_input("Sprints per release", 1, 12, 4)
        if st.form_submit_button("Add sprints"):
            existing = len(sprints)
            plan = calc.plan_sprints(
                start, int(count), config.sprints.length_days, config.sprints.release_length_days, int(per_release)
            )
            plan["name"] = [f"Sprint {existing + i + 1}" for i in range(len(plan))]
            result = append_rows(state.engine(), "sprints", plan, state.user(), config)
            if result.problems:
                st.error("; ".join(str(p) for p in result.problems))
            else:
                state.invalidate()
                st.rerun()

with tab_config:
    st.caption("Saved to config.yaml. One value per line. Values in use by existing rows should not be removed.")
    with st.form("config"):
        a, b, c = st.columns(3)
        length = a.number_input("Sprint length, days", 1, 60, config.sprints.length_days)
        release_length = b.number_input("Release sprint length, days", 1, 60, config.sprints.release_length_days)
        capacity = c.number_input(
            "Team automation capacity, h per normal sprint", 0.0, 10000.0, float(config.sprints.team_capacity_h)
        )
        lists = config.lists.model_dump()
        edited: dict[str, str] = {}
        columns = st.columns(3)
        for index, (name, values) in enumerate(lists.items()):
            edited[name] = columns[index % 3].text_area(
                name.replace("_", " ").capitalize(), "\n".join(values), height=120, key=f"cfg-{name}"
            )
        if st.form_submit_button("Save settings", type="primary", icon=":material/save:"):
            data = config.model_dump()
            data["sprints"].update(
                length_days=int(length), release_length_days=int(release_length), team_capacity_h=float(capacity)
            )
            data["lists"] = {name: [v.strip() for v in text.splitlines() if v.strip()] for name, text in edited.items()}
            try:
                save_config(Config.model_validate(data), state.config_path())
            except ValidationError as error:
                st.error("Not saved: " + "; ".join(e["msg"] for e in error.errors()))
            else:
                st.toast("Settings saved.")
                st.rerun()

with tab_demo:
    st.warning(
        "Demo data is invented and marked [DEMO]. Loading it replaces all current data (the audit log is kept).",
        icon=":material/science:",
    )
    sure = st.checkbox("Replace all data with demo data", key="demo_sure")
    a, b, _ = st.columns([1, 1, 3])
    if a.button("Load demo data", disabled=not sure, type="primary", icon=":material/science:"):
        load_demo(state.engine(), config, state.user(), today)
        state.invalidate()
        st.toast("Demo data loaded.")
        st.rerun()
    if b.button("Clear all data", disabled=not sure, icon=":material/delete:"):
        clear_all(state.engine(), config, state.user())
        state.invalidate()
        st.rerun()

with tab_audit:
    log = state.table("audit_log").sort_values("id", ascending=False)
    a, b = st.columns(2)
    tables = a.multiselect("Table", sorted(set(log["table"])), key="audit_table", placeholder="All")
    who = b.multiselect("Changed by", sorted(set(log["changed_by"])), key="audit_user", placeholder="All")
    if tables:
        log = log[log["table"].isin(tables)]
    if who:
        log = log[log["changed_by"].isin(who)]
    st.caption(f"{len(log)} entries. Field * means the whole record was added (new value) or deleted (old value).")
    st.dataframe(log.head(1000), hide_index=True, width="stretch")
