"""Open Point Tracker: issues, decisions and risks, with a meeting mode."""

from datetime import timedelta

import pandas as pd
import streamlit as st

from components import charts, editable_table, state
from components.theme import ICON
from core import calculations as calc
from core import filters as flt
from core.frames import iter_rows
from core.repository import append_rows, update_fields
from core.services import add_meeting_note, fill_closed_dates, link_options

config = state.config()
today = state.today()
sprints = state.table("sprints")
all_points = state.table("open_points")
points = flt.open_points(all_points, state.filters(), sprints)
links = link_options(state.table("features"), state.table("vsm_steps"), state.table("improvements"))
owners = state.owners()

st.title("Open Point Tracker")
st.caption("Overdue = not closed and due date before today. Ageing counts days since raised, for points not closed.")

tab_list, tab_add, tab_bulk, tab_charts, tab_meeting = st.tabs(
    ["Open points", "Quick add", "Bulk update", "Charts", "Meeting mode"]
)


def _flag(frame: pd.DataFrame) -> pd.Series:
    late = set(calc.overdue(frame, today).index)
    return pd.Series(
        [
            f"{ICON['Overdue']} Overdue" if i in late else ("⛔ Blocked" if s == "Blocked" else "")
            for i, s in zip(frame.index, frame["status"], strict=True)
        ],
        index=frame.index,
    )


STATUS_STYLE = {
    "Open": "#257de0",
    "In progress": "#f2a600",
    "Blocked": "#dc3c3d",
    "Closed": "#8a8a8a",
    "High": "#dc3c3d",
    "Medium": "#f2a600",
    "Low": "#8a8a8a",
}


def _badge_css(value: object) -> str:
    colour = STATUS_STYLE.get(str(value))
    return f"color:{colour};font-weight:600" if colour else ""


with tab_list:
    if all_points.empty:
        state.empty_state("open points")
    with st.container(border=True):
        a, b, c, d, e = st.columns([1, 1, 1, 1, 0.8], vertical_alignment="bottom")
        statuses = a.multiselect("Status", config.lists.open_point_status, key="op_status", placeholder="All")
        priorities = b.multiselect("Priority", config.lists.priorities, key="op_priority", placeholder="All")
        categories = c.multiselect("Category", config.lists.open_point_categories, key="op_cat", placeholder="All")
        who = d.multiselect("Owner", owners, key="op_owner", placeholder="All")
        overdue_only = e.toggle("Overdue only", key="op_overdue")
    view = points
    for field, wanted in (("status", statuses), ("priority", priorities), ("category", categories), ("owner", who)):
        if wanted:
            view = view[view[field].isin(wanted)]
    if overdue_only:
        view = calc.overdue(view, today)
    mode = st.segmented_control("Mode", ["View", "Edit"], default="View", key="op_mode") or "View"
    st.caption(f"{len(view)} of {len(all_points)} open points · {len(calc.overdue(view, today))} overdue in this view.")
    if mode == "View":
        shown = view.assign(flag=_flag(view))[
            [
                "id",
                "flag",
                "title",
                "status",
                "priority",
                "category",
                "owner",
                "due_date",
                "raised_date",
                "linked_item",
                "description",
                "resolution",
            ]
        ].sort_values(["due_date", "id"], na_position="last")
        late_rows = set(calc.overdue(view, today)["id"])
        styled = shown.style.map(_badge_css, subset=["status", "priority"]).apply(
            lambda row: ["background-color: rgba(220,60,61,0.12)" if row["id"] in late_rows else ""] * len(row), axis=1
        )
        st.dataframe(
            styled,
            hide_index=True,
            width="stretch",
            column_config={"flag": st.column_config.TextColumn("", width="small")},
        )
    else:
        editable_table.editor(
            "open_points",
            view,
            config,
            "op-editor",
            extra_options={"linked_item": links, "owner": ["", *owners]},
            before_save=lambda frame: fill_closed_dates(frame, today),
        )
        st.caption("Closing a point without a closed date sets it to today.")

with tab_add, st.form("quick-add", clear_on_submit=True):
    title = st.text_input("Title *")
    a, b, c, d = st.columns(4)
    category = a.selectbox("Category", config.lists.open_point_categories)
    priority = b.selectbox("Priority", config.lists.priorities, index=min(1, len(config.lists.priorities) - 1))
    owner = c.text_input("Owner")
    due = d.date_input("Due date", today + timedelta(days=7))
    linked = st.selectbox("Linked item", links)
    description = st.text_area("Description")
    if st.form_submit_button("Add open point", type="primary", icon=":material/add:"):
        if not title.strip():
            st.error("A title is required.")
        else:
            row = pd.DataFrame(
                [
                    {
                        "title": title,
                        "description": description,
                        "category": category,
                        "priority": priority,
                        "owner": owner,
                        "raised_by": state.user(),
                        "raised_date": today,
                        "due_date": due,
                        "status": config.lists.open_point_status[0],
                        "linked_item": linked,
                        "resolution": "",
                        "closed_date": None,
                    }
                ]
            )
            result = append_rows(state.engine(), "open_points", row, state.user(), config)
            if result.problems:
                st.error("; ".join(str(p) for p in result.problems))
            else:
                state.invalidate()
                st.toast(f"Added: {title}")

with tab_bulk:
    choices = {int(r.id): f"#{r.id} {r.title} ({r.status})" for r in iter_rows(points)}
    picked = st.multiselect("Open points", list(choices), format_func=lambda i: choices[i], key="bulk_pick")
    a, b = st.columns([1, 3], vertical_alignment="bottom")
    new_status = a.selectbox("New status", config.lists.open_point_status, key="bulk_status")
    if b.button("Apply to selected", disabled=not picked, icon=":material/done_all:"):
        for record_id in picked:
            values: dict[str, object] = {"status": new_status}
            current = points[points["id"] == record_id].iloc[0]
            if new_status == "Closed" and current["closed_date"] is None:
                values["closed_date"] = today
            update_fields(state.engine(), "open_points", record_id, values, state.user(), config)
        state.invalidate()
        st.toast(f"{len(picked)} open points set to {new_status}.")
        st.rerun()

with tab_charts:
    if points.empty:
        st.caption("No open points.")
    else:
        start = min(points["raised_date"].min(), today - timedelta(days=30))
        left, right = st.columns(2)
        with left, st.container(border=True):
            st.markdown("**Open vs closed over time**")
            st.plotly_chart(
                charts.open_closed(calc.open_closed_trend(points, start, today)), theme="streamlit", width="stretch"
            )
        with right, st.container(border=True):
            st.markdown("**Ageing of points not closed**")
            st.plotly_chart(charts.ageing(calc.ageing(points, today)), theme="streamlit", width="stretch")
        with st.container(border=True):
            st.markdown("**By owner**")
            st.plotly_chart(
                charts.stacked_by(
                    points.assign(owner=points["owner"].replace("", "(none)")),
                    "owner",
                    "status",
                    config.lists.open_point_status,
                    config,
                ),
                theme="streamlit",
                width="stretch",
            )

with tab_meeting:
    agenda = points[points["status"].isin(["Open", "Blocked"])].sort_values("due_date", na_position="last")
    st.markdown(f"**Agenda: {len(agenda)} open or blocked points, by due date**")
    for row in iter_rows(agenda):
        late = row.due_date is not None and row.due_date < today
        with st.container(border=True):
            a, b = st.columns([4, 1])
            a.markdown(
                f"**#{row.id} {row.title}**  \n:gray[{row.category} · {row.owner or 'no owner'} · "
                f"due {row.due_date or '—'}{' · ⚠ overdue' if late else ''}]"
            )
            if b.button("Close", key=f"close-{row.id}", icon=":material/check:"):
                update_fields(
                    state.engine(),
                    "open_points",
                    int(row.id),
                    {"status": "Closed", "closed_date": today},
                    state.user(),
                    config,
                )
                state.invalidate()
                st.rerun()
    st.markdown("**Minutes**")
    with st.form("minutes", clear_on_submit=True):
        text = st.text_area("Add to today's minutes", placeholder="Decisions, actions, owners")
        if st.form_submit_button("Append dated note", icon=":material/edit_note:") and text.strip():
            add_meeting_note(state.engine(), text, today, state.user(), config)
            state.invalidate()
            st.toast("Note added.")
    notes = state.table("meeting_notes").sort_values(["note_date", "id"], ascending=False)
    for row in iter_rows(notes.head(20)):
        st.markdown(f"**{row.note_date}** · :gray[{row.updated_by}]  \n{row.text}")
