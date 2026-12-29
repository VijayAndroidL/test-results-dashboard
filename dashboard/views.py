"""The dashboard pages. Each reads the filtered data that app.py puts in session state."""

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from dashboard import charts, metrics
from dashboard.data import CASE_COLUMNS, Workbook, to_excel


@dataclass(frozen=True)
class Context:
    workbook: Workbook  # everything, unfiltered
    results: pd.DataFrame  # filtered
    previous: pd.DataFrame  # same filters, the period before
    cases: pd.DataFrame | None  # filtered by feature
    filters: metrics.Filters


def context() -> Context:
    value = st.session_state["context"]
    assert isinstance(value, Context)
    return value


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def _header(title: str, subtitle: str) -> None:
    st.title(title)
    st.markdown(f'<p class="subtitle">{subtitle}</p>', unsafe_allow_html=True)


def _no_results() -> bool:
    if context().results.empty:
        st.info("No results match the filters. Widen the date range or clear a filter.")
        return True
    return False


def _no_cases() -> bool:
    if context().cases is None:
        st.info("Add a `test_cases` sheet to the workbook to see automation and scope.")
        return True
    if context().cases is not None and context().cases.empty:  # type: ignore[union-attr]
        st.info("No test cases match the feature filter.")
        return True
    return False


def overview() -> None:
    _header("Overview", "Test health for the selected period, compared with the period before.")
    if _no_results():
        return
    ctx = context()
    now, before = metrics.summarise(ctx.results), metrics.summarise(ctx.previous)
    days = (ctx.filters.end - ctx.filters.start).days + 1
    had_before = before.executions > 0

    tiles = st.columns(4)
    delta = None
    if now.pass_rate is not None and before.pass_rate is not None:
        delta = f"{(now.pass_rate - before.pass_rate) * 100:+.1f} pts"
    tiles[0].metric(
        "Pass rate",
        _percent(now.pass_rate),
        delta,
        help=f"Passed / (passed + failed), against the {days} days before.",
    )
    tiles[1].metric(
        "Executions",
        f"{now.executions:,}",
        f"{now.executions - before.executions:+,}" if had_before else None,
        delta_color="off",
    )
    tiles[2].metric(
        "Failures",
        f"{now.failed:,}",
        f"{now.failed - before.failed:+,}" if had_before else None,
        delta_color="inverse",
    )
    if ctx.cases is not None and not ctx.cases.empty:
        automation = metrics.automation_summary(ctx.cases)
        tiles[3].metric(
            "Automation coverage",
            _percent(automation.coverage),
            f"{automation.counts['automated']} of {automation.total} test cases",
            delta_color="off",
        )
    else:
        tiles[3].metric("Linked defects", f"{now.defects:,}")

    with st.container(border=True):
        st.subheader("Pass rate by day")
        daily = metrics.daily_pass_rate(ctx.results)
        if daily.empty:
            st.caption("Only skipped runs in this selection.")
        else:
            st.altair_chart(charts.pass_rate(daily, ctx.workbook.milestones), width="stretch")

    with st.container(border=True):
        st.subheader("Results by feature")
        st.caption("Features with the most failures first.")
        st.altair_chart(charts.results_by_feature(metrics.by_feature(ctx.results)), width="stretch")


def automation() -> None:
    _header(
        "Automation", "How much of each feature runs without a person, and how fast that grows."
    )
    if _no_cases():
        return
    ctx = context()
    assert ctx.cases is not None
    summary = metrics.automation_summary(ctx.cases)

    tiles = st.columns(5)
    tiles[0].metric("Coverage", _percent(summary.coverage), help="Automated / all test cases.")
    tiles[1].metric(
        "Of automatable",
        _percent(summary.automatable_coverage),
        help="Automated / test cases that are not marked manual.",
    )
    for tile, status in zip(tiles[2:], ["in progress", "planned", "manual"], strict=True):
        tile.metric(status.capitalize(), f"{summary.counts[status]:,}")

    with st.container(border=True):
        st.subheader("Automation status by feature")
        st.caption("Most automated features first.")
        st.altair_chart(
            charts.automation_by_feature(metrics.automation_by_feature(ctx.cases)),
            width="stretch",
        )

    with st.container(border=True):
        st.subheader("Automation burn-up")
        st.caption(
            "Automated test cases against the automatable scope, which grows as cases are added."
        )
        burn = metrics.automation_burnup(ctx.cases, ctx.filters.start, ctx.filters.end)
        st.altair_chart(
            charts.burn_up(
                burn,
                "automated",
                "scope",
                ("Automated", "Automatable scope"),
                ctx.workbook.milestones,
            ),
            width="stretch",
        )

    with st.expander("Test cases"):
        st.dataframe(
            ctx.cases[CASE_COLUMNS],
            hide_index=True,
            width="stretch",
            column_config=_DATE_COLUMNS,
        )


def progress() -> None:
    _header(
        "Progress",
        "Test cycle progress: a test case is done the first day it passes in the selected period.",
    )
    if _no_results():
        return
    ctx = context()
    deadline = metrics.deadline_from(ctx.workbook.milestones, ctx.filters.end)
    burn = metrics.execution_burn(
        ctx.results, ctx.cases, ctx.filters.start, ctx.filters.end, deadline
    )
    today = burn.dropna(subset=["done"]).iloc[-1]

    tiles = st.columns(4)
    tiles[0].metric("Scope", f"{int(today['scope']):,}", help="Test cases in the cycle.")
    tiles[1].metric(
        "Done",
        f"{int(today['done']):,}",
        _percent(today["done"] / today["scope"] if today["scope"] else None),
        delta_color="off",
    )
    tiles[2].metric("Remaining", f"{int(today['remaining']):,}")
    behind = today["remaining"] - today["ideal"]
    tiles[3].metric(
        "Against ideal",
        f"{abs(behind):,.0f} {'behind' if behind > 0 else 'ahead'}",
        f"deadline {deadline:%d %b}" if deadline else "deadline: end of period",
        delta_color="off",
        help="Remaining minus the ideal straight line to the deadline. The deadline is the "
        "first milestone named 'release' after the period, else the last milestone.",
    )

    left, right = st.columns(2)
    with left, st.container(border=True):
        st.subheader("Burn-down")
        st.caption("Test cases still to pass, against a straight line to the deadline.")
        st.altair_chart(charts.burn_down(burn, ctx.workbook.milestones), width="stretch")
    with right, st.container(border=True):
        st.subheader("Burn-up")
        st.caption("Test cases passed, against the scope.")
        st.altair_chart(
            charts.burn_up(burn, "done", "scope", ("Done", "Scope"), ctx.workbook.milestones),
            width="stretch",
        )


def failures() -> None:
    _header("Failures", "Where tests fail most, which defects they link to, and what is flaky.")
    if _no_results():
        return
    ctx = context()
    summary = metrics.summarise(ctx.results)
    tiles = st.columns(3)
    tiles[0].metric("Failures", f"{summary.failed:,}")
    tiles[1].metric("Linked defects", f"{summary.defects:,}", help="Distinct defect IDs.")
    tiles[2].metric("Failures without a defect", f"{summary.untriaged:,}")

    top = metrics.top_failing(ctx.results)
    if top.empty:
        st.success("No failures in this selection.")
        return
    with st.container(border=True):
        st.subheader("Most frequent failures")
        st.altair_chart(charts.ranked_bars(top, "test_id", "failures", "Failures"), width="stretch")
        st.dataframe(
            top,
            hide_index=True,
            width="stretch",
            column_config={
                "test_id": "Test",
                "feature": "Feature",
                "failures": "Failures",
                "last_failed": st.column_config.DateColumn("Last failed", format="D MMM YYYY"),
                "defects": "Defects",
            },
        )
    with st.container(border=True):
        st.subheader("Flaky tests")
        st.caption(
            "Passed and failed on the same image and target, so the result is not repeatable."
        )
        flaky = metrics.flaky(ctx.results)
        if flaky.empty:
            st.caption("None in this selection.")
        else:
            st.dataframe(flaky, hide_index=True, width="stretch")


_DATE_COLUMNS = {
    name: st.column_config.DateColumn(name.replace("_", " ").capitalize(), format="D MMM YYYY")
    for name in ["date", "added", "automated_on"]
}


def data() -> None:
    _header("Data", "The filtered rows, ready to download in the same format as the input.")
    ctx = context()
    sheets = {"results": ctx.results}
    if ctx.cases is not None:
        sheets["test_cases"] = ctx.cases
    if ctx.workbook.milestones is not None:
        sheets["milestones"] = ctx.workbook.milestones
    st.download_button(
        "Download as Excel",
        to_excel(sheets),
        file_name="filtered_results.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )
    for tab, frame in zip(
        st.tabs([n.replace("_", " ").capitalize() for n in sheets]), sheets.values(), strict=True
    ):
        with tab:
            st.caption(f"{len(frame):,} rows")
            st.dataframe(frame, hide_index=True, width="stretch", column_config=_DATE_COLUMNS)
