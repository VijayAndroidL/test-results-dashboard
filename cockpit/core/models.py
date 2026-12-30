"""SQLAlchemy tables. Every business table has id, created_at, updated_at, updated_by.

Additions to the brief, documented in the README:
- features.automation_effort_h (estimate used by the sprint capacity check)
- improvements.pdca_* (PDCA panel); measured_result is hours saved per sprint
- gate_checks (ticked gate criteria) and meeting_notes (meeting-mode minutes)
"""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Tracked:
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    updated_by: Mapped[str] = mapped_column(String(80), default="")


class Feature(Tracked, Base):
    __tablename__ = "features"
    name: Mapped[str] = mapped_column(String(200))
    cluster: Mapped[str] = mapped_column(String(40))
    framework: Mapped[str] = mapped_column(String(40))
    automation_status: Mapped[str] = mapped_column(String(40))
    priority: Mapped[str] = mapped_column(String(20))
    manual_effort_h_per_sprint: Mapped[float] = mapped_column(Float, default=0)
    automation_effort_h: Mapped[float] = mapped_column(Float, default=0)
    owner: Mapped[str] = mapped_column(String(80), default="")
    target_sprint: Mapped[str] = mapped_column(String(80), default="")
    image_build: Mapped[str] = mapped_column(String(80), default="")
    ai_approach: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")


class VsmStep(Tracked, Base):
    __tablename__ = "vsm_steps"
    step_no: Mapped[int] = mapped_column(Integer)
    process_step: Mapped[str] = mapped_column(String(200))
    stage: Mapped[str] = mapped_column(String(80), default="")
    owner: Mapped[str] = mapped_column(String(80), default="")
    cluster: Mapped[str] = mapped_column(String(40))
    framework: Mapped[str] = mapped_column(String(40))
    process_time_h: Mapped[float] = mapped_column(Float, default=0)
    wait_time_h: Mapped[float] = mapped_column(Float, default=0)
    pct_complete_accurate: Mapped[float] = mapped_column(Float, default=100)
    mode: Mapped[str] = mapped_column(String(40))
    frequency_per_sprint: Mapped[float] = mapped_column(Float, default=1)
    people_involved: Mapped[int] = mapped_column(Integer, default=1)
    pain_point: Mapped[str] = mapped_column(Text, default="")
    ai_opportunity: Mapped[str] = mapped_column(Text, default="")
    ai_type: Mapped[str] = mapped_column(String(20))
    priority: Mapped[str] = mapped_column(String(20))
    future_process_time_h: Mapped[float | None] = mapped_column(Float, nullable=True)
    future_wait_time_h: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class Improvement(Tracked, Base):
    __tablename__ = "improvements"
    title: Mapped[str] = mapped_column(String(200))
    linked_vsm_step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    problem: Mapped[str] = mapped_column(Text, default="")
    ai_type: Mapped[str] = mapped_column(String(20))
    data_needed: Mapped[str] = mapped_column(Text, default="")
    guardrail: Mapped[str] = mapped_column(Text, default="")
    expected_saving_h_per_sprint: Mapped[float] = mapped_column(Float, default=0)
    effort: Mapped[str] = mapped_column(String(4))
    priority: Mapped[str] = mapped_column(String(20))
    gate: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(30))
    owner: Mapped[str] = mapped_column(String(80), default="")
    due_sprint: Mapped[str] = mapped_column(String(80), default="")
    measured_result: Mapped[float | None] = mapped_column(Float, nullable=True)
    pdca_plan: Mapped[str] = mapped_column(Text, default="")
    pdca_do: Mapped[str] = mapped_column(Text, default="")
    pdca_check: Mapped[str] = mapped_column(Text, default="")
    pdca_act: Mapped[str] = mapped_column(Text, default="")


class OpenPoint(Tracked, Base):
    __tablename__ = "open_points"
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(40))
    priority: Mapped[str] = mapped_column(String(20))
    owner: Mapped[str] = mapped_column(String(80), default="")
    raised_by: Mapped[str] = mapped_column(String(80), default="")
    raised_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30))
    linked_item: Mapped[str] = mapped_column(String(80), default="")
    resolution: Mapped[str] = mapped_column(Text, default="")
    closed_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class Sprint(Tracked, Base):
    __tablename__ = "sprints"
    name: Mapped[str] = mapped_column(String(80), unique=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    length_days: Mapped[int] = mapped_column(Integer)
    is_release_sprint: Mapped[bool] = mapped_column(Boolean, default=False)
    goal: Mapped[str] = mapped_column(Text, default="")


class MetricBaseline(Tracked, Base):
    __tablename__ = "metrics_baseline"
    kpi: Mapped[str] = mapped_column(String(120))
    definition: Mapped[str] = mapped_column(Text, default="")
    baseline_value: Mapped[float] = mapped_column(Float)
    target_value: Mapped[float] = mapped_column(Float)
    current_value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(30), default="")
    source: Mapped[str] = mapped_column(String(200), default="")
    owner: Mapped[str] = mapped_column(String(80), default="")
    measured_on: Mapped[date] = mapped_column(Date)


class GateCheck(Tracked, Base):
    __tablename__ = "gate_checks"
    gate: Mapped[str] = mapped_column(String(60))
    criterion: Mapped[str] = mapped_column(String(300))
    done: Mapped[bool] = mapped_column(Boolean, default=False)


class MeetingNote(Tracked, Base):
    __tablename__ = "meeting_notes"
    note_date: Mapped[date] = mapped_column(Date)
    text: Mapped[str] = mapped_column(Text)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    table: Mapped[str] = mapped_column("table", String(40))
    record_id: Mapped[int] = mapped_column(Integer)
    field: Mapped[str] = mapped_column(String(60))
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_by: Mapped[str] = mapped_column(String(80))
    changed_at: Mapped[datetime] = mapped_column(DateTime)


MODELS: dict[str, type[Base]] = {
    model.__tablename__: model
    for model in (
        Feature,
        VsmStep,
        Improvement,
        OpenPoint,
        Sprint,
        MetricBaseline,
        GateCheck,
        MeetingNote,
        AuditLog,
    )
}
SYSTEM_COLUMNS = ["id", "created_at", "updated_at", "updated_by"]


def business_columns(table: str) -> list[str]:
    """Columns a person edits: everything except the system-maintained ones."""
    columns = [column.name for column in MODELS[table].__table__.columns]
    return [name for name in columns if name not in SYSTEM_COLUMNS]
