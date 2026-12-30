"""Value Stream Map: the test stream from image build to release, current and future."""

import pandas as pd
import streamlit as st

from components import charts, editable_table, state, vsm_diagram
from components.kpi_cards import Kpi, cards, number, percent
from components.theme import legend
from core import calculations as calc
from core import filters as flt
from core.ai import get_assistant
from core.frames import iter_rows
from core.repository import update_fields


def _optional(value: object) -> float | None:
    return None if value is None or pd.isna(value) else float(value)  # type: ignore[arg-type]


config = state.config()
steps = flt.vsm_steps(state.table("vsm_steps"), state.filters()).sort_values("step_no")

st.title("Value Stream Map")
st.markdown(legend(config), unsafe_allow_html=True)

if steps.empty:
    state.empty_state("value stream steps")
else:
    view = (
        st.segmented_control(
            "State",
            ["Current", "Future", "Both"],
            default="Current",
            key="vsm_view",
            help="Both shows the current state above the future state.",
        )
        or "Current"
    )
    current = calc.vsm_totals(steps, "current")
    future = calc.vsm_totals(steps, "future")

    def _totals(label: str, totals: calc.VsmTotals, other: calc.VsmTotals | None = None) -> None:
        def delta(a: float, b: float, unit: str) -> str | None:
            return f"{a - b:+.1f} {unit} vs current" if other is not None else None

        cards(
            [
                Kpi(
                    f"Lead time ({label})",
                    number(totals.lead_h, "h"),
                    "Process + wait time over all steps.",
                    delta(totals.lead_h, other.lead_h, "h") if other else None,
                    "inverse",
                ),
                Kpi(
                    "Process time",
                    number(totals.process_h, "h"),
                    "Hands-on time over all steps.",
                    delta(totals.process_h, other.process_h, "h") if other else None,
                    "inverse",
                ),
                Kpi(
                    "PCE",
                    percent((totals.pce or 0) * 100),
                    "Process time / lead time.",
                    f"{((totals.pce or 0) - (other.pce or 0)) * 100:+.1f} pts vs current" if other else None,
                ),
                Kpi(
                    "Rolled %C&A",
                    percent(totals.rolled_ca_pct),
                    "Product of every step's % complete and accurate: the share that passes the whole "
                    "stream without rework. Future uses the current values.",
                ),
                Kpi("Manual steps", f"{totals.manual_steps} of {totals.steps}", "Steps with mode Manual."),
            ],
            per_row=5,
        )

    numbers = steps["step_no"].astype(int).tolist()
    if st.session_state.get("vsm_pick") not in numbers:
        st.session_state["vsm_pick"] = numbers[0]
    selected = int(st.session_state["vsm_pick"])
    states = {"Current": ["current"], "Future": ["future"], "Both": ["current", "future"]}[view]
    for name in states:
        if len(states) > 1:
            st.markdown(f"**{name.title()} state**")
        _totals(name, current if name == "current" else future, current if name == "future" else None)
        event = st.plotly_chart(
            vsm_diagram.figure(steps, config, name, selected),
            theme="streamlit",
            width="stretch",
            on_select="rerun",
            selection_mode="points",
            key=f"vsm-{name}",
            config={"displayModeBar": False},
        )
        clicked = vsm_diagram.selected_step(event)
        # React to a new click only, so that choosing a step in the list below also works.
        if clicked is not None and clicked != st.session_state.get(f"vsm-last-{name}"):
            st.session_state[f"vsm-last-{name}"] = clicked
            if clicked in numbers and clicked != selected:
                st.session_state["vsm_pick"] = clicked
                st.rerun()

    st.markdown("**Lead time, current vs future**")
    st.plotly_chart(
        charts.lead_time_compare((current.process_h, current.wait_h), (future.process_h, future.wait_h), config),
        theme="streamlit",
        width="stretch",
    )

    # Step details --------------------------------------------------------------------
    st.subheader("Step details", divider="gray")
    labels = {int(r.step_no): f"{int(r.step_no)}. {r.process_step}" for r in iter_rows(steps)}
    chosen = st.selectbox("Step (or click a box in the map)", numbers, format_func=lambda n: labels[n], key="vsm_pick")
    step = steps[steps["step_no"] == chosen].iloc[0]
    with st.form(f"step-{int(step['id'])}"):
        a, b, c, d = st.columns(4)
        values = {
            "process_time_h": a.number_input("Process time h", 0.0, value=float(step["process_time_h"]), step=0.5),
            "wait_time_h": b.number_input("Wait time h", 0.0, value=float(step["wait_time_h"]), step=0.5),
            "pct_complete_accurate": c.number_input("%C&A", 0.0, 100.0, value=float(step["pct_complete_accurate"])),
            "mode": d.selectbox(
                "Mode",
                config.lists.vsm_modes,
                index=config.lists.vsm_modes.index(step["mode"]) if step["mode"] in config.lists.vsm_modes else 0,
            ),
        }
        a, b, c, d = st.columns(4)
        future_p = a.number_input(
            "Future process time h (empty = no change)", 0.0, value=_optional(step["future_process_time_h"]), step=0.5
        )
        future_w = b.number_input(
            "Future wait time h (empty = no change)", 0.0, value=_optional(step["future_wait_time_h"]), step=0.5
        )
        values["owner"] = c.text_input("Owner", step["owner"])
        values["ai_type"] = d.selectbox(
            "AI type",
            config.lists.ai_types,
            index=config.lists.ai_types.index(step["ai_type"]) if step["ai_type"] in config.lists.ai_types else 0,
        )
        values["future_process_time_h"] = future_p
        values["future_wait_time_h"] = future_w
        left, right = st.columns(2)
        values["pain_point"] = left.text_area("Pain point", step["pain_point"])
        values["ai_opportunity"] = right.text_area("AI opportunity", step["ai_opportunity"])
        values["notes"] = st.text_area("Notes", step["notes"])
        if st.form_submit_button("Save changes", type="primary", icon=":material/save:"):
            result = update_fields(state.engine(), "vsm_steps", int(step["id"]), values, state.user(), config)
            if result.problems:
                st.error("Nothing was saved: " + "; ".join(str(p) for p in result.problems))
            else:
                state.invalidate()
                st.toast(f"Saved step {chosen}.")
                st.rerun()
    assistant = get_assistant()
    st.button(
        "Suggest improvements (AI assist)",
        disabled=not assistant.enabled,
        icon=":material/auto_awesome:",
        help="Disabled in this version: no AI model is connected. When an approved model is plugged in, "
        "it may only suggest; a person reviews and applies every change.",
    )

st.subheader("All steps", divider="gray")
editable_table.editor("vsm_steps", steps, config, "vsm-editor")
