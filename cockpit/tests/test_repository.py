from datetime import date
from pathlib import Path

import pandas as pd
from sqlalchemy import Engine

from core.config import Config
from core.db import RestoreError, backup_bytes, check_backup, make_engine, restore
from core.repository import append_rows, read_table, save_changes, update_fields
from core.services import load_demo, set_gate_check

FEATURE = {
    "name": "Media playback",
    "cluster": "Android",
    "framework": "QA",
    "automation_status": "Not automated",
    "priority": "High",
    "manual_effort_h_per_sprint": 6,
    "automation_effort_h": 16,
    "owner": "Alex",
    "target_sprint": "",
    "image_build": "",
    "ai_approach": "",
    "notes": "",
}


def test_edit_persists_after_restart_and_is_audited(tmp_path: Path, config: Config) -> None:
    path = tmp_path / "cockpit.db"
    engine = make_engine(path)
    append_rows(engine, "features", pd.DataFrame([FEATURE]), "alex", config)
    original = read_table(engine, "features")
    edited = original.copy()
    edited.loc[0, "automation_status"] = "Automated"
    result = save_changes(engine, "features", original, edited, "sam", config)
    assert (result.inserted, result.updated, result.deleted) == (0, 1, 0)
    engine.dispose()

    restarted = make_engine(path)  # a new engine, as after an app restart
    row = read_table(restarted, "features").iloc[0]
    assert row["automation_status"] == "Automated"
    assert row["updated_by"] == "sam"
    log = read_table(restarted, "audit_log")
    change = log[log["field"] == "automation_status"].iloc[0]
    assert (change["table"], change["record_id"], change["old_value"], change["new_value"], change["changed_by"]) == (
        "features",
        int(row["id"]),
        "Not automated",
        "Automated",
        "sam",
    )
    assert log.iloc[0]["field"] == "*"  # the insert


def test_delete_is_audited_with_a_snapshot(engine: Engine, config: Config) -> None:
    append_rows(engine, "features", pd.DataFrame([FEATURE, {**FEATURE, "name": "Navigation"}]), "alex", config)
    original = read_table(engine, "features")
    result = save_changes(engine, "features", original, original.iloc[[1]], "alex", config)
    assert result.deleted == 1
    assert read_table(engine, "features")["name"].tolist() == ["Navigation"]
    deleted = read_table(engine, "audit_log").iloc[-1]
    assert deleted["new_value"] is None and "Media playback" in deleted["old_value"]


def test_filtered_view_leaves_other_rows_alone(engine: Engine, config: Config) -> None:
    append_rows(engine, "features", pd.DataFrame([FEATURE, {**FEATURE, "name": "Navigation"}]), "alex", config)
    everything = read_table(engine, "features")
    view = everything.iloc[[0]]
    save_changes(engine, "features", view, view, "alex", config)
    assert len(read_table(engine, "features")) == 2


def test_invalid_rows_save_nothing(engine: Engine, config: Config) -> None:
    bad = [{**FEATURE, "cluster": "Windows"}, {**FEATURE, "name": "", "manual_effort_h_per_sprint": -1}]
    result = append_rows(engine, "features", pd.DataFrame(bad), "alex", config)
    messages = [str(p) for p in result.problems]
    assert any("Row 1, cluster" in m and "Windows" in m for m in messages)
    assert "Row 2, name: is required" in messages
    assert "Row 2, manual_effort_h_per_sprint: must not be negative" in messages
    assert read_table(engine, "features").empty
    assert read_table(engine, "audit_log").empty


def test_percent_must_be_in_range(engine: Engine, config: Config) -> None:
    load_demo(engine, config, "t", date(2026, 1, 15))
    step = read_table(engine, "vsm_steps").iloc[0]
    result = update_fields(engine, "vsm_steps", int(step["id"]), {"pct_complete_accurate": 120}, "t", config)
    assert [str(p) for p in result.problems] == ["Row 1, pct_complete_accurate: must be between 0 and 100"]


def test_gate_checks_are_created_then_updated(engine: Engine, config: Config) -> None:
    set_gate_check(engine, "Phase 1 Consolidate", "X", True, "t", config)
    set_gate_check(engine, "Phase 1 Consolidate", "X", False, "t", config)
    checks = read_table(engine, "gate_checks")
    assert len(checks) == 1 and not checks.iloc[0]["done"]


def test_backup_and_restore(tmp_path: Path, config: Config) -> None:
    path = tmp_path / "cockpit.db"
    engine = make_engine(path)
    append_rows(engine, "features", pd.DataFrame([FEATURE]), "t", config)
    copy = backup_bytes(path)
    assert "features" in check_backup(copy)
    append_rows(engine, "features", pd.DataFrame([{**FEATURE, "name": "Later"}]), "t", config)
    kept = restore(path, copy, engine)
    assert kept.exists()
    assert read_table(engine, "features")["name"].tolist() == ["Media playback"]


def test_restore_rejects_other_files() -> None:
    try:
        check_backup(b"not a database")
    except RestoreError:
        return
    raise AssertionError("expected RestoreError")


def test_empty_tables_keep_number_types(engine: Engine) -> None:
    frame = read_table(engine, "features")
    assert frame.empty
    assert frame["manual_effort_h_per_sprint"].dtype == float
