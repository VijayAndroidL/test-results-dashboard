from datetime import date

import pandas as pd

from dashboard import metrics
from dashboard.data import clean_results, clean_test_cases
from dashboard.sample import generate

DAY1, DAY2, DAY3 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)


def results(rows: list[tuple[date, str, str, str]]) -> pd.DataFrame:
    """rows: (date, target, test_id, result); feature is the test's first letter."""
    return clean_results(
        pd.DataFrame(
            [
                {
                    "date": d,
                    "image": "1",
                    "target": t,
                    "feature": i[0],
                    "test_id": i,
                    "result": r,
                    "defect": "D1" if r == "failed" and i == "A1" else "",
                }
                for d, t, i, r in rows
            ]
        )
    )


def cases(rows: list[tuple[str, str, date | None, date | None]]) -> pd.DataFrame:
    """rows: (test_id, status, added, automated_on)."""
    return clean_test_cases(
        pd.DataFrame(
            [
                {
                    "test_id": i,
                    "feature": i[0],
                    "automation_status": s,
                    "added": a,
                    "automated_on": o,
                }
                for i, s, a, o in rows
            ]
        )
    )


SAMPLE = results(
    [
        (DAY1, "virtual", "A1", "failed"),
        (DAY1, "virtual", "B1", "passed"),
        (DAY2, "virtual", "A1", "passed"),
        (DAY2, "real", "B1", "skipped"),
        (DAY3, "real", "A1", "failed"),
    ]
)


def test_summary_ignores_skipped_runs_in_the_pass_rate() -> None:
    summary = metrics.summarise(SAMPLE)
    assert (summary.executions, summary.passed, summary.failed, summary.skipped) == (5, 2, 2, 1)
    assert summary.pass_rate == 0.5
    assert (summary.defects, summary.untriaged) == (1, 0)
    assert metrics.summarise(SAMPLE.iloc[0:0]).pass_rate is None


def test_filters_and_previous_period() -> None:
    chosen = metrics.Filters(DAY2, DAY3, targets=("real",))
    assert len(metrics.apply(SAMPLE, chosen)) == 2
    assert metrics.previous_period(SAMPLE, metrics.Filters(DAY2, DAY2))[
        "date"
    ].dt.date.tolist() == [
        DAY1,
        DAY1,
    ]


def test_daily_pass_rate_and_feature_order() -> None:
    daily = metrics.daily_pass_rate(SAMPLE)
    assert daily[(daily["target"] == "virtual")]["pass_rate"].tolist() == [0.5, 1.0]
    assert metrics.by_feature(SAMPLE)["feature"].iloc[0] == "A"  # most failures first


def test_top_failing_and_flaky() -> None:
    top = metrics.top_failing(SAMPLE)
    assert top.loc[0, "test_id"] == "A1" and top.loc[0, "failures"] == 2
    assert top.loc[0, "defects"] == "D1"
    flaky = metrics.flaky(SAMPLE)
    assert flaky[["test_id", "target"]].values.tolist() == [["A1", "virtual"]]
    assert metrics.top_failing(SAMPLE[SAMPLE["result"] != "failed"]).empty


def test_automation_summary_and_order() -> None:
    table = cases(
        [
            ("A1", "automated", None, None),
            ("A2", "manual", None, None),
            ("B1", "planned", None, None),
            ("B2", "in progress", None, None),
        ]
    )
    summary = metrics.automation_summary(table)
    assert summary.coverage == 0.25
    assert summary.automatable_coverage == 1 / 3
    assert metrics.automation_by_feature(table)["feature"].iloc[0] == "A"


def test_automation_burnup_counts_by_date() -> None:
    table = cases(
        [
            ("A1", "automated", DAY1, DAY2),
            ("A2", "automated", None, None),  # no dates: counted from the start
            ("A3", "planned", DAY3, None),
            ("A4", "manual", DAY1, None),  # not automatable
        ]
    )
    burn = metrics.automation_burnup(table, DAY1, DAY3)
    assert burn["automated"].tolist() == [1, 2, 2]
    assert burn["scope"].tolist() == [2, 2, 3]


def test_execution_burn_counts_first_pass_and_draws_the_ideal_line() -> None:
    table = cases([("A1", "automated", None, None), ("B1", "planned", None, None)])
    burn = metrics.execution_burn(SAMPLE, table, DAY1, DAY2, deadline=DAY3)
    assert burn["done"].tolist()[:2] == [1, 2]  # B1 on day 1, A1 on day 2
    assert burn["remaining"].tolist()[:2] == [1, 0]
    assert burn["ideal"].tolist() == [2, 1, 0]
    assert pd.isna(burn["done"].iloc[2])  # after the period, only the ideal line

    without_cases = metrics.execution_burn(SAMPLE, None, DAY1, DAY3)
    assert without_cases["scope"].tolist() == [2, 2, 2]


def test_deadline_prefers_a_release_milestone() -> None:
    workbook = generate()
    assert metrics.deadline_from(workbook.milestones, date(2026, 12, 28)) == date(2027, 1, 8)
    assert metrics.deadline_from(workbook.milestones, date(2027, 2, 1)) is None
    assert metrics.deadline_from(None, DAY1) is None
