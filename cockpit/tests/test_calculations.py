from datetime import date, timedelta

import pandas as pd
import pytest

from core import calculations as calc
from core import demo
from core.config import Config
from tests.conftest import step, steps_frame

# Value stream: hand calculation ----------------------------------------------------------
#   step  process  wait  %C&A  future process  future wait
#   1     2        4     90    1               (same: 4)
#   2     1        2     80    (same: 1)       1
#   3     3        0     100   2               (same: 0)
# Current: process 6, wait 6, lead 12, PCE 6/12 = 0.5, rolled %C&A 0.9*0.8*1.0 = 72 %
# Future:  process 1+1+2 = 4, wait 4+1+0 = 5, lead 9, PCE 4/9


@pytest.fixture
def three_steps() -> pd.DataFrame:
    return steps_frame(
        step(1, 2, 4, 90, future_process=1),
        step(2, 1, 2, 80, mode="Automated", future_wait=1),
        step(3, 3, 0, 100, future_process=2),
    )


def test_current_totals_match_hand_calculation(three_steps: pd.DataFrame) -> None:
    totals = calc.vsm_totals(three_steps, "current")
    assert totals.process_h == 6
    assert totals.wait_h == 6
    assert totals.lead_h == 12
    assert totals.pce == pytest.approx(0.5)
    assert totals.rolled_ca_pct == pytest.approx(72.0)
    assert totals.manual_steps == 2


def test_future_uses_current_value_when_future_is_empty(three_steps: pd.DataFrame) -> None:
    totals = calc.vsm_totals(three_steps, "future")
    assert totals.process_h == 4
    assert totals.wait_h == 5
    assert totals.lead_h == 9
    assert totals.pce == pytest.approx(4 / 9)


def test_demo_stream_matches_hand_sum(config: Config) -> None:
    steps = demo.generate(config, date(2026, 1, 15))["vsm_steps"]
    totals = calc.vsm_totals(steps)
    # process 0.5+1.5+3+2+6+12+5+3 = 33, wait 6+8+4+2+3+6+10+12 = 51
    assert (totals.process_h, totals.wait_h, totals.lead_h) == (33, 51, 84)
    assert totals.pce == pytest.approx(33 / 84)


def test_empty_stream_has_no_pce() -> None:
    totals = calc.vsm_totals(steps_frame(step(1, 0, 0)).iloc[0:0])
    assert totals.lead_h == 0
    assert totals.pce is None


def test_unknown_state_is_rejected(three_steps: pd.DataFrame) -> None:
    with pytest.raises(ValueError):
        calc.vsm_totals(three_steps, "ideal")


# Coverage and effort ---------------------------------------------------------------------


def features(*rows: tuple[str, str, str, float, str]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "name": f"F{i}",
                "cluster": cluster,
                "framework": framework,
                "automation_status": status,
                "manual_effort_h_per_sprint": effort,
                "priority": priority,
                "automation_effort_h": 10.0,
                "target_sprint": "S1",
            }
            for i, (cluster, framework, status, effort, priority) in enumerate(rows)
        ]
    )


def test_coverage_counts_only_fully_automated() -> None:
    frame = features(
        ("Android", "QA", "Automated", 0, "High"),
        ("Android", "QA", "Partly automated", 4, "High"),
        ("QNX", "API", "Not automated", 6, "Low"),
        ("QNX", "API", "Automated", 0, "Low"),
    )
    result = calc.coverage(frame)
    assert (result.automated, result.partly, result.total) == (2, 1, 4)
    assert result.pct == 50
    assert calc.coverage(frame.iloc[0:0]).pct is None
    heat = calc.heatmap(frame, ["Android", "QNX"], ["API", "QA"])
    assert heat.loc["Android", "QA"] == 50
    assert heat.loc["QNX", "API"] == 50
    assert pd.isna(heat.loc["Android", "API"])
    assert calc.heatmap_counts(frame, ["Android", "QNX"], ["API", "QA"]).loc["QNX", "API"] == "1/2"


def test_manual_effort_excludes_automated() -> None:
    frame = features(
        ("All", "API", "Automated", 5, "High"),
        ("All", "API", "Partly automated", 4, "High"),
        ("All", "API", "Not automated", 6, "Low"),
    )
    assert calc.manual_effort_h(frame) == 10


def test_automate_next_scores_weight_times_hours(config: Config) -> None:
    frame = features(
        ("All", "API", "Not automated", 4, "High"),
        ("All", "API", "Not automated", 10, "Low"),
        ("All", "API", "Automated", 50, "High"),
    )
    ranked = calc.automate_next(frame, config.priority_weights)
    assert ranked["score"].tolist() == [12, 10]  # 3 x 4 and 1 x 10; automated left out


def test_capacity_scales_with_sprint_length() -> None:
    sprints = pd.DataFrame(
        [
            {
                "name": "S1",
                "start_date": date(2026, 1, 1),
                "end_date": date(2026, 1, 14),
                "length_days": 14,
                "is_release_sprint": False,
            },
            {
                "name": "S2",
                "start_date": date(2026, 1, 15),
                "end_date": date(2026, 2, 4),
                "length_days": 21,
                "is_release_sprint": True,
            },
        ]
    )
    frame = features(*[("All", "API", "Not automated", 1, "High")] * 13)  # 13 x 10 h in S1
    plan = calc.capacity(frame, sprints, 120, 14)
    assert plan["capacity_h"].tolist() == [120, 180]
    assert plan["planned_h"].tolist() == [130, 0]
    assert plan["over"].tolist() == [True, False]


# Sprints ---------------------------------------------------------------------------------


def test_plan_sprints_and_releases() -> None:
    sprints = calc.plan_sprints(date(2026, 1, 5), 5, 14, 21, per_release=2)
    assert sprints["length_days"].tolist() == [14, 21, 14, 21, 14]
    assert sprints.iloc[1]["end_date"] == date(2026, 1, 5) + timedelta(days=34)
    assert sprints.iloc[2]["start_date"] == sprints.iloc[1]["end_date"] + timedelta(days=1)
    labels = calc.releases(sprints)
    assert list(labels.values()) == ["Release 1", "Release 1", "Release 2", "Release 2", "Release 3"]
    assert calc.current_sprint(sprints, date(2026, 1, 18)) == ("Sprint 1", 1)
    assert calc.current_sprint(sprints, date(2025, 1, 1)) is None


# Open points -----------------------------------------------------------------------------

TODAY = date(2026, 6, 30)


def points(*rows: tuple[int, int | None, str]) -> pd.DataFrame:
    """(days since raised, days until due or None, status)."""
    return pd.DataFrame(
        [
            {
                "raised_date": TODAY - timedelta(days=age),
                "due_date": None if due is None else TODAY + timedelta(days=due),
                "status": status,
                "closed_date": TODAY if status == "Closed" else None,
            }
            for age, due, status in rows
        ]
    )


@pytest.mark.parametrize(
    ("days", "bucket"),
    [(0, "0-7"), (7, "0-7"), (8, "8-14"), (14, "8-14"), (15, "15-30"), (30, "15-30"), (31, "30+")],
)
def test_age_bucket_edges(days: int, bucket: str) -> None:
    assert calc.age_bucket(days) == bucket


def test_ageing_counts_points_not_closed() -> None:
    frame = points((1, 5, "Open"), (10, 5, "Blocked"), (20, 5, "In progress"), (40, 5, "Open"), (40, 5, "Closed"))
    assert calc.ageing(frame, TODAY).tolist() == [1, 1, 1, 1]


def test_overdue_needs_past_due_date_and_not_closed() -> None:
    frame = points((10, -1, "Open"), (10, -1, "Closed"), (10, 0, "Open"), (10, None, "Open"), (10, -5, "Blocked"))
    assert calc.overdue(frame, TODAY).index.tolist() == [0, 4]


def test_open_closed_trend() -> None:
    frame = points((2, 5, "Open"), (1, 5, "Closed"))
    trend = calc.open_closed_trend(frame, TODAY - timedelta(days=2), TODAY)
    assert trend["open"].tolist() == [1, 2, 1]
    assert trend["closed"].tolist() == [0, 0, 1]


# Gates and benefits ----------------------------------------------------------------------

GATES = ["P1", "P2", "P3"]
CRITERIA = {"P1": ["a", "b"], "P2": ["c"], "P3": ["d"]}


def checks(*ticked: tuple[str, str]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"gate": g, "criterion": c, "done": True} for g, c in ticked], columns=["gate", "criterion", "done"]
    )


def test_gate_passes_only_when_every_criterion_is_ticked() -> None:
    result = calc.gate_status(GATES, CRITERIA, checks(("P1", "a")))
    assert [(s.done, s.total, s.passed) for s in result] == [(1, 2, False), (0, 1, False), (0, 1, False)]
    result = calc.gate_status(GATES, CRITERIA, checks(("P1", "a"), ("P1", "b"), ("P2", "c")))
    assert [s.passed for s in result] == [True, True, False]


def test_gate_is_locked_until_the_previous_one_passes() -> None:
    result = calc.gate_status(GATES, CRITERIA, checks(("P2", "c"), ("P3", "d")))
    assert [(s.passed, s.locked) for s in result] == [(False, False), (False, True), (False, True)]


def test_gate_without_criteria_never_passes() -> None:
    assert not calc.gate_status(["P1"], {}, checks())[0].passed


def test_unticked_rows_do_not_count() -> None:
    frame = pd.DataFrame([{"gate": "P2", "criterion": "c", "done": False}])
    assert calc.gate_status(["P2"], CRITERIA, frame)[0].done == 0


def test_cumulative_savings() -> None:
    sprints = calc.plan_sprints(date(2026, 1, 5), 3, 14, 21, per_release=3)
    improvements = pd.DataFrame(
        [
            {"status": "Done", "due_sprint": "Sprint 1", "expected_saving_h_per_sprint": 5.0, "measured_result": 3.0},
            {"status": "Done", "due_sprint": "Sprint 2", "expected_saving_h_per_sprint": 2.0, "measured_result": None},
            {"status": "Idea", "due_sprint": "Sprint 1", "expected_saving_h_per_sprint": 9.0, "measured_result": None},
        ]
    )
    result = calc.cumulative_savings(improvements, sprints)
    assert result["measured_h"].tolist() == [0, 3, 3 + 3 + 2]
    assert result["expected_h"].tolist() == [0, 5, 5 + 5 + 2]


# Metrics ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("baseline", "target", "current", "expected"),
    [
        (20, 60, 60, "Green"),
        (20, 60, 70, "Green"),
        (20, 60, 40, "Amber"),
        (20, 60, 20, "Red"),
        (20, 60, 10, "Red"),
        (100, 50, 40, "Green"),
        (100, 50, 80, "Amber"),
        (100, 50, 120, "Red"),  # lower is better
        (5, 5, 5, "Green"),
        (5, 5, 6, "Red"),
    ],
)
def test_rag(baseline: float, target: float, current: float, expected: str) -> None:
    assert calc.rag(baseline, target, current) == expected
