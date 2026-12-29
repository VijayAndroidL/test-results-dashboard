"""Figures shown on the dashboard, computed from the cleaned sheets."""

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from dashboard.data import AUTOMATION


@dataclass(frozen=True)
class Filters:
    start: date
    end: date
    targets: tuple[str, ...] = ()
    features: tuple[str, ...] = ()
    images: tuple[str, ...] = ()


def apply(results: pd.DataFrame, filters: Filters) -> pd.DataFrame:
    """Keep the results in the date range; an empty choice means all values."""
    days = results["date"].dt.date
    keep = (days >= filters.start) & (days <= filters.end)
    for column, chosen in (
        ("target", filters.targets),
        ("feature", filters.features),
        ("image", filters.images),
    ):
        if chosen:
            keep &= results[column].isin(chosen)
    return results[keep]


def apply_to_cases(cases: pd.DataFrame, filters: Filters) -> pd.DataFrame:
    """Test cases have no date, target or image; only the feature filter applies."""
    return cases[cases["feature"].isin(filters.features)] if filters.features else cases


def previous_period(results: pd.DataFrame, filters: Filters) -> pd.DataFrame:
    """The same filters over the equally long period just before the selected one."""
    length = filters.end - filters.start
    end = filters.start - timedelta(days=1)
    return apply(
        results, Filters(end - length, end, filters.targets, filters.features, filters.images)
    )


@dataclass(frozen=True)
class Summary:
    executions: int
    passed: int
    failed: int
    skipped: int
    defects: int  # distinct defects linked to failures
    untriaged: int  # failures with no defect

    @property
    def pass_rate(self) -> float | None:
        """Passed out of passed + failed; skipped runs do not count. None if nothing ran."""
        decided = self.passed + self.failed
        return self.passed / decided if decided else None


def summarise(results: pd.DataFrame) -> Summary:
    counts = results["result"].value_counts()
    failures = results[results["result"] == "failed"]
    return Summary(
        executions=len(results),
        passed=int(counts.get("passed", 0)),
        failed=int(counts.get("failed", 0)),
        skipped=int(counts.get("skipped", 0)),
        defects=int(failures.loc[failures["defect"] != "", "defect"].nunique()),
        untriaged=int((failures["defect"] == "").sum()),
    )


def daily_pass_rate(results: pd.DataFrame) -> pd.DataFrame:
    """Columns: date, target, passed, failed, pass_rate (0-1). Skipped runs are left out."""
    decided = results[results["result"] != "skipped"]
    grouped = (
        decided.assign(passed=decided["result"] == "passed", failed=decided["result"] == "failed")
        .groupby(["date", "target"], as_index=False)[["passed", "failed"]]
        .sum()
    )
    grouped["pass_rate"] = grouped["passed"] / (grouped["passed"] + grouped["failed"])
    return grouped


def _ranked(counts: pd.DataFrame, by: pd.Series) -> pd.DataFrame:
    """Order `counts` rows by feature, using the per-feature score `by` (highest first)."""
    order = by.reindex(counts["feature"].unique(), fill_value=0).sort_values(
        ascending=False, kind="stable"
    )
    rank = {name: position for position, name in enumerate(order.index)}
    return counts.assign(rank=counts["feature"].map(rank)).sort_values("rank").drop(columns="rank")


def by_feature(results: pd.DataFrame) -> pd.DataFrame:
    """Columns: feature, result, count; features with the most failures first."""
    counts = results.groupby(["feature", "result"], as_index=False).size()
    counts = counts.rename(columns={"size": "count"})
    failed = counts[counts["result"] == "failed"].set_index("feature")["count"]
    return _ranked(counts, failed).reset_index(drop=True)


def top_failing(results: pd.DataFrame, limit: int = 10) -> pd.DataFrame:
    """The tests that failed most often, with their defects and last failure."""
    failures = results[results["result"] == "failed"]
    columns = ["test_id", "feature", "failures", "last_failed", "defects"]
    if failures.empty:
        return pd.DataFrame(columns=columns)
    table = failures.groupby(["test_id", "feature"], as_index=False).agg(
        failures=("result", "size"),
        last_failed=("date", "max"),
        defects=("defect", lambda values: ", ".join(sorted({v for v in values if v})) or "none"),
    )
    table = table.sort_values(
        ["failures", "last_failed", "test_id"], ascending=[False, False, True]
    )
    return table.head(limit).reset_index(drop=True)[columns]


def flaky(results: pd.DataFrame) -> pd.DataFrame:
    """Tests that both passed and failed on the same image and target."""
    decided = results[results["result"] != "skipped"]
    table = decided.groupby(["test_id", "feature", "image", "target"], as_index=False).agg(
        passed=("result", lambda values: int((values == "passed").sum())),
        failed=("result", lambda values: int((values == "failed").sum())),
    )
    table = table[(table["passed"] > 0) & (table["failed"] > 0)]
    return table.sort_values(["failed", "test_id"], ascending=[False, True]).reset_index(drop=True)


# Automation -----------------------------------------------------------------------------


@dataclass(frozen=True)
class AutomationSummary:
    counts: dict[str, int]  # per status, in AUTOMATION order

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    @property
    def coverage(self) -> float | None:
        """Automated out of all test cases."""
        return self.counts["automated"] / self.total if self.total else None

    @property
    def automatable_coverage(self) -> float | None:
        """Automated out of the cases meant to be automated (all except manual)."""
        automatable = self.total - self.counts["manual"]
        return self.counts["automated"] / automatable if automatable else None


def automation_summary(cases: pd.DataFrame) -> AutomationSummary:
    counts = cases["automation_status"].value_counts()
    return AutomationSummary({status: int(counts.get(status, 0)) for status in AUTOMATION})


def automation_by_feature(cases: pd.DataFrame) -> pd.DataFrame:
    """Columns: feature, automation_status, count, share; most automated features first."""
    counts = cases.groupby(["feature", "automation_status"], as_index=False).size()
    counts = counts.rename(columns={"size": "count"})
    counts["share"] = counts["count"] / counts.groupby("feature")["count"].transform("sum")
    automated = counts[counts["automation_status"] == "automated"].set_index("feature")["share"]
    return _ranked(counts, automated).reset_index(drop=True)


def _days(start: date, end: date) -> pd.DatetimeIndex:
    return pd.date_range(start, end, freq="D")


def _count_by_day(dates: pd.Series, days: pd.DatetimeIndex) -> pd.Series:
    """How many of `dates` fall on or before each day. Missing dates count from the start."""
    filled = dates.fillna(days[0])
    filled = filled.where(filled >= days[0], days[0])
    per_day = filled.value_counts().reindex(days, fill_value=0)
    return per_day.cumsum().astype(int)


def automation_burnup(cases: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Columns: date, automated, scope (cases meant to be automated), by day.

    A case counts as automated from its automated_on date; with no date, from the start.
    """
    days = _days(start, end)
    automatable = cases[cases["automation_status"] != "manual"]
    done = automatable[automatable["automation_status"] == "automated"]
    return pd.DataFrame(
        {
            "date": days,
            "automated": _count_by_day(done["automated_on"], days).to_numpy(),
            "scope": _count_by_day(automatable["added"], days).to_numpy(),
        }
    )


def execution_burn(
    results: pd.DataFrame,
    cases: pd.DataFrame | None,
    start: date,
    end: date,
    deadline: date | None = None,
) -> pd.DataFrame:
    """Test cycle progress by day. A case is done the first day it passes in the cycle.

    Columns: date, scope, done, remaining, ideal. Scope is the test cases sheet (by its
    added date) or, without one, every test that appears in the results. `ideal` falls in
    a straight line from the starting scope to zero on the deadline; rows after `end` carry
    only the ideal line.
    """
    finish = max(end, deadline or end)
    days = _days(start, finish)
    passed = results[results["result"] == "passed"]
    first_pass = passed.groupby("test_id")["date"].min()
    if cases is None:
        scope_dates = results.groupby("test_id")["date"].min().rename("added")
        scope_dates[:] = pd.NaT  # results alone cannot say when a case was added
    else:
        scope_dates = cases.set_index("test_id")["added"]
    first_pass = first_pass[first_pass.index.isin(scope_dates.index)]

    frame = pd.DataFrame(
        {
            "date": days,
            "scope": _count_by_day(scope_dates, days).to_numpy(),
            "done": _count_by_day(first_pass, days).to_numpy(),
        }
    )
    frame["remaining"] = frame["scope"] - frame["done"]
    span = max((pd.Timestamp(finish) - pd.Timestamp(start)).days, 1)
    elapsed = (frame["date"] - pd.Timestamp(start)).dt.days
    frame["ideal"] = (frame["scope"].iloc[0] * (1 - elapsed / span)).clip(lower=0)
    future = frame["date"] > pd.Timestamp(end)
    frame.loc[future, ["scope", "done", "remaining"]] = None
    return frame


def deadline_from(milestones: pd.DataFrame | None, after: date) -> date | None:
    """The first milestone named like a release on or after `after`, else the last one."""
    if milestones is None:
        return None
    later = milestones[milestones["date"].dt.date >= after]
    if later.empty:
        return None
    releases = later[later["label"].str.contains("release", case=False)]
    chosen = releases.iloc[0] if not releases.empty else later.iloc[-1]
    return pd.Timestamp(chosen["date"]).date()
