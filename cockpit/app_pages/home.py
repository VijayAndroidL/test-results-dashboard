"""Home: the state of testing at a glance."""

from datetime import timedelta

import streamlit as st

from components import charts, state
from components.kpi_cards import Kpi, cards, number, percent
from components.theme import badge
from core import calculations as calc
from core import filters as flt
from core.frames import iter_rows
from core.services import blocked_improvements

config = state.config()
today = state.today()
chosen = state.filters()
sprints = state.table("sprints")
features = flt.features(state.table("features"), chosen, sprints)
steps = flt.vsm_steps(state.table("vsm_steps"), chosen)
improvements = flt.improvements(state.table("improvements"), chosen, sprints, state.table("vsm_steps"))
points = flt.open_points(state.table("open_points"), chosen, sprints)

st.title(config.app.title)
st.caption(
    f"Data as of {today:%d %b %Y}. " + ("Filters: " + " · ".join(chosen.active()) if chosen.active() else "No filters.")
)

if all(frame.empty for frame in (features, steps, improvements, points, sprints)):
    state.empty_state("data")

# Value stream ----------------------------------------------------------------------------
current = calc.vsm_totals(steps, "current")
future = calc.vsm_totals(steps, "future")
st.subheader("Value stream", divider="gray")
cards(
    [
        Kpi(
            "Total lead time",
            number(current.lead_h, "h"),
            "Sum of process + wait time over all value stream steps, for one build through the stream.",
            delta=f"{future.lead_h - current.lead_h:+.1f} h future" if steps.size else None,
            delta_color="inverse",
        ),
        Kpi("Process time", number(current.process_h, "h"), "Sum of hands-on process time over all steps."),
        Kpi("Wait time", number(current.wait_h, "h"), "Sum of queue / wait time in front of every step."),
        Kpi(
            "Process cycle efficiency",
            percent(current.pce * 100 if current.pce is not None else None),
            "PCE = process time / lead time, current state.",
            delta=f"{((future.pce or 0) - (current.pce or 0)) * 100:+.1f} pts future" if steps.size else None,
        ),
    ]
)

# Automation, effort, sprint ---------------------------------------------------------------
st.subheader("Automation and work", divider="gray")
coverage_all = calc.coverage(features)
running = calc.current_sprint(sprints, today)
by_cluster = (
    [
        Kpi(
            f"Coverage {cluster}",
            percent(calc.coverage(group).pct),
            f"Features with status Automated / all {cluster} features ({len(group)}). Partly automated is not counted.",
        )
        for cluster, group in features.groupby("cluster")
    ]
    if not features.empty
    else []
)
cards(
    [
        Kpi(
            "Automation coverage",
            percent(coverage_all.pct),
            f"Automated features / all features ({coverage_all.automated} of {coverage_all.total}). "
            f"{coverage_all.partly} more are partly automated.",
        ),
        Kpi(
            "Manual effort",
            number(calc.manual_effort_h(features), "h/sprint"),
            "Sum of manual_effort_h_per_sprint over features that are not fully automated.",
        ),
        Kpi(
            "Improvements in progress",
            str(int((improvements["status"] == "In progress").sum())),
            "Improvements with status In progress.",
        ),
        Kpi(
            "Current sprint",
            running[0] if running else "—",
            "The sprint whose dates include today.",
            delta=f"{running[1]} days left" if running else None,
            delta_color="off",
        ),
        *by_cluster,
    ]
)

# Open points -----------------------------------------------------------------------------
st.subheader("Open points", divider="gray")
late = calc.overdue(points, today)
cards(
    [
        *[
            Kpi(status, str(int((points["status"] == status).sum())), f"Open points with status {status}.")
            for status in config.lists.open_point_status
        ],
        Kpi(
            "Overdue",
            str(len(late)),
            "Not closed and due date before today.",
            delta="needs action" if len(late) else None,
            delta_color="inverse",
        ),
    ],
    per_row=5,
)

# Mini charts -----------------------------------------------------------------------------
left, middle, right = st.columns(3)
with left, st.container(border=True):
    st.markdown("**Coverage by cluster**")
    if features.empty:
        st.caption("No features.")
    else:
        counts = calc.coverage_by(features, "cluster", config.lists.automation_status)
        st.plotly_chart(charts.coverage_bars(counts, "cluster", config), theme="streamlit", width="stretch")
    st.caption("Share of features per automation status.")
with middle, st.container(border=True):
    st.markdown("**Open points, last 60 days**")
    if points.empty:
        st.caption("No open points.")
    else:
        trend = calc.open_closed_trend(points, today - timedelta(days=60), today)
        st.plotly_chart(charts.open_closed(trend), theme="streamlit", width="stretch")
    st.caption("Open = raised and not yet closed on that day. Closed = closed by that day.")
with right, st.container(border=True):
    st.markdown("**PCE current vs future**")
    st.plotly_chart(charts.pce_compare(current.pce, future.pce), theme="streamlit", width="stretch")
    st.caption("Future uses future times where set, else current times.")

# Needs attention -------------------------------------------------------------------------
st.subheader("Needs attention", divider="gray")
blocked = blocked_improvements(improvements, state.table("open_points"), sprints, today)
not_automated = features[(features["priority"] == "High") & (features["automation_status"] == "Not automated")]
one, two, three = st.columns(3)
with one, st.container(border=True):
    st.markdown(f"**Overdue open points** · {len(late)}")
    for row in iter_rows(late.sort_values("due_date")):
        st.markdown(f"{badge('Overdue')} {row.title}  \n:gray[{row.owner or 'no owner'} · due {row.due_date}]")
    if late.empty:
        st.caption("None.")
with two, st.container(border=True):
    st.markdown(f"**High priority, not automated** · {len(not_automated)}")
    for row in iter_rows(not_automated):
        st.markdown(
            f"{badge('High')} {row.name}  \n:gray[{row.cluster} · {row.manual_effort_h_per_sprint:g} h/sprint manual]"
        )
    if not_automated.empty:
        st.caption("None.")
with three, st.container(border=True):
    st.markdown(f"**Blocked or late improvements** · {len(blocked)}")
    for row in iter_rows(blocked):
        st.markdown(f"{badge('Blocked')} {row.title}  \n:gray[{row.reason}]")
    if blocked.empty:
        st.caption("None.")
