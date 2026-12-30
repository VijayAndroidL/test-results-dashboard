"""Continuous Improvement: Kanban, gates, benefits and PDCA."""

import pandas as pd
import streamlit as st

from components import charts, editable_table, kanban, state
from components.theme import badge
from core import calculations as calc
from core import filters as flt
from core.frames import iter_rows
from core.repository import update_fields
from core.services import set_gate_check

config = state.config()
sprints = state.table("sprints")
steps = state.table("vsm_steps")
improvements = flt.improvements(state.table("improvements"), state.filters(), sprints, steps)
step_options = sorted(int(n) for n in steps["step_no"])

st.title("Continuous Improvement")
st.caption("Kaizen ideas, from idea to measured saving. Gates, not dates: a phase passes when its criteria are met.")

with st.container(border=True):
    a, b, c = st.columns(3)
    gates = a.multiselect("Gate", config.lists.gates, key="ci_gate", placeholder="All")
    ai_types = b.multiselect("AI type", config.lists.ai_types, key="ci_ai", placeholder="All")
    priorities = c.multiselect("Priority", config.lists.priorities, key="ci_priority", placeholder="All")
view = improvements
for field, wanted in (("gate", gates), ("ai_type", ai_types), ("priority", priorities)):
    if wanted:
        view = view[view[field].isin(wanted)]

tab_board, tab_gates, tab_benefits, tab_pdca, tab_table = st.tabs(["Kanban", "Gates", "Benefits", "PDCA", "Table"])


def _move(record_id: int, status: str) -> None:
    result = update_fields(state.engine(), "improvements", record_id, {"status": status}, state.user(), config)
    state.invalidate()
    if result.problems:
        st.session_state["ci_error"] = "; ".join(str(p) for p in result.problems)


with tab_board:
    if improvements.empty:
        state.empty_state("improvements")
    if error := st.session_state.pop("ci_error", None):
        st.error(error)
    columns = [s for s in config.lists.improvement_status if s != "Rejected"]
    kanban.board(view, columns, config.lists.improvement_status, _move)
    rejected = int((view["status"] == "Rejected").sum())
    if rejected:
        st.caption(f"{rejected} rejected improvement(s) not shown on the board; see the Table tab.")

with tab_gates:
    checks = state.table("gate_checks")
    statuses = calc.gate_status(config.lists.gates, config.gate_criteria, checks)
    ticked = {(r.gate, r.criterion) for r in iter_rows(checks) if bool(r.done)} if not checks.empty else set()
    for column, status in zip(st.columns(len(statuses)), statuses, strict=True):
        with column, st.container(border=True):
            label = "Passed" if status.passed else ("Locked" if status.locked else f"{status.done} of {status.total}")
            st.markdown(f"**{status.gate}**  \n{badge(label, 'blue' if label[0].isdigit() else None)}")
            if status.locked:
                st.caption("Cannot pass until the previous phase has passed.")
            for criterion in config.gate_criteria.get(status.gate, []):
                key = f"gate-{status.gate}-{criterion}"
                done = st.checkbox(criterion, value=(status.gate, criterion) in ticked, key=key)
                if done != ((status.gate, criterion) in ticked):
                    set_gate_check(state.engine(), status.gate, criterion, done, state.user(), config)
                    state.invalidate()
                    st.rerun()
            in_gate = view[view["gate"] == status.gate]
            st.caption(f"{len(in_gate)} improvements · {int((in_gate['status'] == 'Done').sum())} done")
    st.caption("Criteria are set in config.yaml. Ticking is done by a person; AI assist can never pass a gate.")

with tab_benefits:
    st.caption(
        "Expected = expected_saving_h_per_sprint. Measured = measured_result (hours saved per sprint). "
        "Cumulative: each Done improvement saves its hours in every sprint after its due sprint; "
        "measured hours where known, expected otherwise."
    )
    rows = view[view["status"] != "Rejected"]
    if rows.empty or sprints.empty:
        st.caption("Needs improvements and sprints.")
    else:
        per_item, total = charts.savings(rows, calc.cumulative_savings(rows, sprints))
        left, right = st.columns(2)
        left.markdown("**Expected vs measured, h/sprint**")
        left.plotly_chart(per_item, theme="streamlit", width="stretch")
        right.markdown("**Cumulative hours saved**")
        right.plotly_chart(total, theme="streamlit", width="stretch")

with tab_pdca:
    if view.empty:
        st.caption("No improvements in this view.")
    else:
        titles = {int(r.id): r.title for r in iter_rows(view)}
        chosen = int(st.selectbox("Improvement", list(titles), format_func=lambda i: titles[i], key="pdca_pick") or 0)
        item = view[view["id"] == chosen].iloc[0]
        st.markdown(
            f"{badge(item['status'])} {badge(item['priority'])} · {item['gate']}  \n"
            f"**Problem:** {item['problem'] or '—'}"
        )
        with st.form(f"pdca-{chosen}"):
            plan_col, do_col = st.columns(2)
            check_col, act_col = st.columns(2)
            values = {
                "pdca_plan": plan_col.text_area("Plan: what will we change and what do we expect?", item["pdca_plan"]),
                "pdca_do": do_col.text_area("Do: what was done, by whom, when?", item["pdca_do"]),
                "pdca_check": check_col.text_area("Check: what did we measure?", item["pdca_check"]),
                "pdca_act": act_col.text_area("Act: adopt, adapt or drop?", item["pdca_act"]),
            }
            measured = st.number_input(
                "Measured result, h saved per sprint (empty = not measured yet)",
                0.0,
                value=None if pd.isna(item["measured_result"]) else float(item["measured_result"]),
            )
            if st.form_submit_button("Save changes", type="primary", icon=":material/save:"):
                values["measured_result"] = measured
                result = update_fields(state.engine(), "improvements", chosen, values, state.user(), config)
                if result.problems:
                    st.error("; ".join(str(p) for p in result.problems))
                else:
                    state.invalidate()
                    st.toast("Saved.")
                    st.rerun()

with tab_table:
    editable_table.editor(
        "improvements",
        view,
        config,
        "improvements-editor",
        extra_options={"due_sprint": ["", *sprints.sort_values("start_date")["name"].tolist()]}
        if not sprints.empty
        else None,
        extra_columns={"linked_vsm_step": st.column_config.SelectboxColumn("linked_vsm_step", options=step_options)},
    )
