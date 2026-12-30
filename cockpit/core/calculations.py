"""All figures shown in the cockpit. Pure functions on DataFrames; no database, no Streamlit.

Definitions (also shown in the app next to each number):
- Lead time = sum of process time + wait time over all VSM steps (hours, one item through
  the stream). Process cycle efficiency (PCE) = process time / lead time.
- Rolled %C&A = product of every step's % complete and accurate.
- Automation coverage = features with status "Automated" / all features. "Partly automated"
  is reported separately and never counted as automated.
- Manual effort = manual_effort_h_per_sprint summed over features that are not "Automated".
"""

from dataclasses import dataclass
from datetime import date, timedelta
from math import prod

import pandas as pd

from core.frames import iter_rows

AUTOMATED = "Automated"
CLOSED = "Closed"
DONE = "Done"
AGE_BUCKETS = ["0-7", "8-14", "15-30", "30+"]


# Value stream ----------------------------------------------------------------------------


@dataclass(frozen=True)
class VsmTotals:
    steps: int
    process_h: float
    wait_h: float
    rolled_ca_pct: float
    manual_steps: int

    @property
    def lead_h(self) -> float:
        return self.process_h + self.wait_h

    @property
    def pce(self) -> float | None:
        return self.process_h / self.lead_h if self.lead_h else None


def state_times(steps: pd.DataFrame, state: str) -> pd.DataFrame:
    """process_h and wait_h per step for `current` or `future` state.

    A future value left empty means "no change", so the current value is used.
    """
    times = pd.DataFrame(index=steps.index)
    times["process_h"] = steps["process_time_h"].astype(float)
    times["wait_h"] = steps["wait_time_h"].astype(float)
    if state == "future":
        times["process_h"] = steps["future_process_time_h"].astype(float).fillna(times["process_h"])
        times["wait_h"] = steps["future_wait_time_h"].astype(float).fillna(times["wait_h"])
    elif state != "current":
        raise ValueError(f"state must be 'current' or 'future', not {state!r}")
    return times


def vsm_totals(steps: pd.DataFrame, state: str = "current") -> VsmTotals:
    if steps.empty:
        return VsmTotals(0, 0.0, 0.0, 100.0, 0)
    times = state_times(steps, state)
    ca = steps["pct_complete_accurate"].astype(float).fillna(100) / 100
    return VsmTotals(
        steps=len(steps),
        process_h=float(times["process_h"].sum()),
        wait_h=float(times["wait_h"].sum()),
        rolled_ca_pct=float(prod(ca)) * 100,
        manual_steps=int((steps["mode"] == "Manual").sum()),
    )


# Automation ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Coverage:
    automated: int
    partly: int
    total: int

    @property
    def pct(self) -> float | None:
        return self.automated / self.total * 100 if self.total else None


def coverage(features: pd.DataFrame) -> Coverage:
    status = features["automation_status"]
    return Coverage(
        automated=int((status == AUTOMATED).sum()),
        partly=int((status == "Partly automated").sum()),
        total=len(features),
    )


def coverage_by(features: pd.DataFrame, column: str, statuses: list[str]) -> pd.DataFrame:
    """Counts per value of `column` and status, plus pct_automated. Long format."""
    counts = (
        features.groupby([column, "automation_status"]).size().rename("count").reset_index()
        if not features.empty
        else pd.DataFrame(columns=[column, "automation_status", "count"])
    )
    totals = counts.groupby(column)["count"].transform("sum")
    counts["share_pct"] = counts["count"] / totals * 100
    counts["automation_status"] = pd.Categorical(counts["automation_status"], statuses, ordered=True)
    return counts.sort_values([column, "automation_status"]).reset_index(drop=True)


def heatmap(features: pd.DataFrame, clusters: list[str], frameworks: list[str]) -> pd.DataFrame:
    """Rows = clusters, columns = frameworks. Cells: % automated, or NaN with no features."""
    table = pd.DataFrame(index=clusters, columns=frameworks, dtype=float)
    for (cluster, framework), group in features.groupby(["cluster", "framework"]):
        if cluster in table.index and framework in table.columns:
            table.loc[cluster, framework] = (group["automation_status"] == AUTOMATED).mean() * 100
    return table


def heatmap_counts(features: pd.DataFrame, clusters: list[str], frameworks: list[str]) -> pd.DataFrame:
    """Same shape as `heatmap`: 'automated/total' text per cell."""
    table = pd.DataFrame("", index=clusters, columns=frameworks)
    for (cluster, framework), group in features.groupby(["cluster", "framework"]):
        if cluster in table.index and framework in table.columns:
            done = int((group["automation_status"] == AUTOMATED).sum())
            table.loc[cluster, framework] = f"{done}/{len(group)}"
    return table


def manual_effort_h(features: pd.DataFrame) -> float:
    remaining = features[features["automation_status"] != AUTOMATED]
    return float(remaining["manual_effort_h_per_sprint"].astype(float).sum())


def automate_next(features: pd.DataFrame, weights: dict[str, float]) -> pd.DataFrame:
    """Features not yet automated, scored by priority weight x manual hours saved per sprint."""
    todo = features[features["automation_status"] != AUTOMATED].copy()
    weight = todo["priority"].map(weights).astype(float).fillna(0)
    todo["score"] = weight * todo["manual_effort_h_per_sprint"].astype(float)
    return todo.sort_values(["score", "name"], ascending=[False, True]).reset_index(drop=True)


def capacity(features: pd.DataFrame, sprints: pd.DataFrame, capacity_h: float, normal_length_days: int) -> pd.DataFrame:
    """Planned automation effort per sprint against capacity.

    Capacity scales with sprint length, so a 21-day release sprint has 1.5x a 14-day one.
    Columns: sprint, planned_h, capacity_h, load_pct, over.
    """
    todo = features[features["automation_status"] != AUTOMATED]
    planned = todo.groupby("target_sprint")["automation_effort_h"].sum()
    rows = []
    for sprint in iter_rows(sprints.sort_values("start_date")):
        sprint_capacity = capacity_h * int(sprint.length_days) / normal_length_days
        load = float(planned.get(sprint.name, 0.0))
        rows.append(
            {
                "sprint": sprint.name,
                "planned_h": load,
                "capacity_h": sprint_capacity,
                "load_pct": load / sprint_capacity * 100 if sprint_capacity else None,
                "over": load > sprint_capacity,
            }
        )
    return pd.DataFrame(rows, columns=["sprint", "planned_h", "capacity_h", "load_pct", "over"])


# Sprints and releases --------------------------------------------------------------------


def releases(sprints: pd.DataFrame) -> dict[str, str]:
    """Sprint name -> release label. A release ends with (and includes) a release sprint."""
    labels: dict[str, str] = {}
    number = 1
    for sprint in iter_rows(sprints.sort_values("start_date")):
        labels[sprint.name] = f"Release {number}"
        if bool(sprint.is_release_sprint):
            number += 1
    return labels


def current_sprint(sprints: pd.DataFrame, today: date) -> tuple[str, int] | None:
    """(name, days left including today) of the sprint running on `today`."""
    running = sprints[(sprints["start_date"] <= today) & (sprints["end_date"] >= today)]
    if running.empty:
        return None
    sprint = running.sort_values("start_date").iloc[0]
    return str(sprint["name"]), (sprint["end_date"] - today).days + 1


def plan_sprints(first_start: date, count: int, length: int, release_length: int, per_release: int) -> pd.DataFrame:
    """Generate sprints: every `per_release`-th sprint is a longer release sprint."""
    rows = []
    start = first_start
    for index in range(count):
        is_release = (index + 1) % per_release == 0
        days = release_length if is_release else length
        rows.append(
            {
                "name": f"Sprint {index + 1}",
                "start_date": start,
                "end_date": start + timedelta(days=days - 1),
                "length_days": days,
                "is_release_sprint": is_release,
                "goal": "",
            }
        )
        start += timedelta(days=days)
    return pd.DataFrame(rows)


# Open points -----------------------------------------------------------------------------


def overdue(points: pd.DataFrame, today: date) -> pd.DataFrame:
    due = points["due_date"]
    late = due.notna() & (points["status"] != CLOSED)
    late &= due.map(lambda value: value is not None and value < today)
    return points[late]


def age_bucket(days: int) -> str:
    if days <= 7:
        return "0-7"
    if days <= 14:
        return "8-14"
    if days <= 30:
        return "15-30"
    return "30+"


def ageing(points: pd.DataFrame, today: date) -> pd.Series:
    """Open (not closed) points per age bucket, in days since raised."""
    still_open = points[points["status"] != CLOSED]
    buckets = still_open["raised_date"].map(lambda raised: age_bucket((today - raised).days))
    return buckets.value_counts().reindex(AGE_BUCKETS, fill_value=0)


def open_closed_trend(points: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Per day: points open at the end of the day, and points closed so far."""
    days = pd.date_range(start, end, freq="D").date
    rows = []
    for day in days:
        raised = points["raised_date"].map(lambda value, d=day: value <= d)
        closed = points["closed_date"].map(lambda value, d=day: value is not None and value <= d)
        rows.append({"date": day, "open": int((raised & ~closed).sum()), "closed": int(closed.sum())})
    return pd.DataFrame(rows, columns=["date", "open", "closed"])


# Improvements ----------------------------------------------------------------------------


@dataclass(frozen=True)
class GateStatus:
    gate: str
    done: int
    total: int
    locked: bool  # an earlier gate has not passed

    @property
    def passed(self) -> bool:
        return self.total > 0 and self.done == self.total and not self.locked


def gate_status(gates: list[str], criteria: dict[str, list[str]], checks: pd.DataFrame) -> list[GateStatus]:
    """A gate passes only when every one of its criteria is ticked and all earlier gates passed."""
    ticked = {(row.gate, row.criterion) for row in iter_rows(checks) if bool(row.done)} if not checks.empty else set()
    result: list[GateStatus] = []
    earlier_passed = True
    for gate in gates:
        items = criteria.get(gate, [])
        done = sum((gate, item) in ticked for item in items)
        status = GateStatus(gate, done, len(items), locked=not earlier_passed)
        result.append(status)
        earlier_passed = status.passed
    return result


def cumulative_savings(improvements: pd.DataFrame, sprints: pd.DataFrame) -> pd.DataFrame:
    """Hours saved, summed over sprints. A Done improvement saves its measured hours in every
    sprint after its due sprint (its expected hours if nothing was measured).

    Columns: sprint, measured_h, expected_h (both cumulative).
    """
    ordered = sprints.sort_values("start_date")["name"].tolist()
    position = {name: index for index, name in enumerate(ordered)}
    done = improvements[(improvements["status"] == DONE) & improvements["due_sprint"].isin(position)]
    rows = []
    measured_total = expected_total = 0.0
    for index, name in enumerate(ordered):
        active = done[done["due_sprint"].map(position) < index]
        measured = active["measured_result"].astype(float)
        measured_total += float(measured.fillna(active["expected_saving_h_per_sprint"]).sum())
        expected_total += float(active["expected_saving_h_per_sprint"].astype(float).sum())
        rows.append({"sprint": name, "measured_h": measured_total, "expected_h": expected_total})
    return pd.DataFrame(rows, columns=["sprint", "measured_h", "expected_h"])


# Metrics ---------------------------------------------------------------------------------


def rag(baseline: float, target: float, current: float) -> str:
    """Green: target reached. Amber: better than baseline. Red: no better than baseline.

    The direction comes from the target: above the baseline means higher is better.
    """
    if target == baseline:
        return "Green" if current == target else "Red"
    progress = (current - baseline) / (target - baseline)
    if progress >= 1:
        return "Green"
    if progress > 0:
        return "Amber"
    return "Red"
