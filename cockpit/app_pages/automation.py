"""Automation Planning: features, coverage, sprint capacity and what to automate next."""

import io

import pandas as pd
import streamlit as st

from components import charts, editable_table, state
from core import calculations as calc
from core import filters as flt
from core.frames import iter_rows
from core.models import business_columns

config = state.config()
sprints = state.table("sprints")
all_features = state.table("features")
features = flt.features(all_features, state.filters(), sprints)
sprint_names = sprints.sort_values("start_date")["name"].tolist() if not sprints.empty else []

st.title("Automation Planning")
st.caption("One row per feature. Coverage counts only status Automated; Partly automated is shown apart.")


def _pick(column: st.delta_generator.DeltaGenerator, label: str, options: list[str], key: str) -> list[str]:
    return column.multiselect(label, options, key=key, placeholder="All")


with st.container(border=True):
    row = st.columns(7)
    picked = {
        "cluster": _pick(row[0], "Cluster", config.lists.clusters, "ap_cluster"),
        "framework": _pick(row[1], "Framework", config.lists.frameworks, "ap_framework"),
        "automation_status": _pick(row[2], "Status", config.lists.automation_status, "ap_status"),
        "priority": _pick(row[3], "Priority", config.lists.priorities, "ap_priority"),
        "owner": _pick(row[4], "Owner", sorted({o for o in all_features["owner"] if o}), "ap_owner"),
        "target_sprint": _pick(row[5], "Sprint", sprint_names, "ap_sprint"),
    }
    search = row[6].text_input("Search", key="ap_search", placeholder="name, notes, build")

view = features
for field, wanted in picked.items():
    if wanted:
        view = view[view[field].isin(wanted)]
if search:
    needle = search.lower()
    text = view[["name", "notes", "image_build", "ai_approach"]].astype(str).agg(" ".join, axis=1).str.lower()
    view = view[text.str.contains(needle, regex=False)]

tab_table, tab_heat, tab_plan, tab_next = st.tabs(["Features", "Coverage heat map", "Sprint planning", "Automate next"])

with tab_table:
    if all_features.empty:
        state.empty_state("features")
    st.caption(f"{len(view)} of {len(all_features)} features shown.")
    editable_table.editor(
        "features", view, config, "features-editor", extra_options={"target_sprint": ["", *sprint_names]}
    )
    export = view[business_columns("features")]
    excel = io.BytesIO()
    export.to_excel(excel, index=False, sheet_name="Coverage")
    left, right, _ = st.columns([1, 1, 4])
    left.download_button("Export Excel", excel.getvalue(), "features.xlsx", icon=":material/download:")
    right.download_button(
        "Export CSV",
        export.to_csv(index=False).encode("utf-8"),
        "features.csv",
        mime="text/csv",
        icon=":material/download:",
    )

with tab_heat:
    st.caption("Cell = % of features in that cluster and framework with status Automated; text = automated/total.")
    if view.empty:
        st.caption("No features in this view.")
    else:
        heat = calc.heatmap(view, config.lists.clusters, config.lists.frameworks)
        labels = calc.heatmap_counts(view, config.lists.clusters, config.lists.frameworks)
        st.plotly_chart(charts.heatmap(heat, labels), theme="streamlit", width="stretch")
        counts = calc.coverage_by(view, "framework", config.lists.automation_status)
        st.markdown("**By framework**")
        st.plotly_chart(charts.coverage_bars(counts, "framework", config), theme="streamlit", width="stretch")

with tab_plan:
    st.caption(
        f"Capacity is {config.sprints.team_capacity_h:g} h per {config.sprints.length_days}-day sprint and scales with "
        "sprint length, so a release sprint has more. Planned = automation_effort_h of features not yet automated."
    )
    if sprints.empty:
        st.info("Add sprints on **Data & Settings** to plan against them.", icon=":material/lightbulb:")
    else:
        plan = calc.capacity(view, sprints, config.sprints.team_capacity_h, config.sprints.length_days)
        st.plotly_chart(charts.capacity(plan, config), theme="streamlit", width="stretch")
        over = plan[plan["over"]]
        if not over.empty:
            st.warning(
                "Over capacity: "
                + ", ".join(f"{r.sprint} ({r.planned_h:g} of {r.capacity_h:g} h)" for r in iter_rows(over)),
                icon=":material/warning:",
            )
        todo = view[view["automation_status"] != calc.AUTOMATED]
        st.markdown("**Assign features to sprints**")
        editable_table.editor(
            "features",
            todo,
            config,
            "plan-editor",
            allow_add=False,
            extra_options={"target_sprint": ["", *sprint_names]},
            extra_columns={
                name: None
                for name in business_columns("features")
                if name
                not in {
                    "name",
                    "priority",
                    "automation_status",
                    "automation_effort_h",
                    "manual_effort_h_per_sprint",
                    "target_sprint",
                    "owner",
                }
            },
        )

with tab_next:
    st.caption(
        "Score = priority weight × manual hours saved per sprint. Weights: "
        + ", ".join(f"{k} {v:g}" for k, v in config.priority_weights.items())
        + "."
    )
    ranked = calc.automate_next(view, config.priority_weights)
    if ranked.empty:
        st.caption("Everything in this view is automated.")
    else:
        shown = ranked[
            [
                "score",
                "name",
                "priority",
                "manual_effort_h_per_sprint",
                "automation_effort_h",
                "cluster",
                "framework",
                "automation_status",
                "owner",
                "target_sprint",
            ]
        ]
        st.dataframe(
            shown,
            hide_index=True,
            width="stretch",
            column_config={
                "score": st.column_config.ProgressColumn(
                    "score", format="%g", min_value=0, max_value=float(max(1.0, shown["score"].max()))
                )
            },
        )
        st.download_button(
            "Export CSV",
            pd.DataFrame(shown).to_csv(index=False).encode("utf-8"),
            "automate_next.csv",
            mime="text/csv",
            icon=":material/download:",
        )
