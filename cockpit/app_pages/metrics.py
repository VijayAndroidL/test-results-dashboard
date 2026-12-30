"""Metrics: baseline, target and current value per KPI, with trend and RAG."""

import streamlit as st

from components import charts, editable_table, state
from components.theme import badge
from core.calculations import rag
from core.frames import iter_rows

config = state.config()
metrics = state.table("metrics_baseline")

st.title("Metrics")
st.caption(
    "Each KPI is one count with one definition and unit. A row is one measurement on a date; the latest "
    "row per KPI is its current value. RAG: Green = target reached, Amber = better than baseline, "
    "Red = no better than baseline."
)

if metrics.empty:
    state.empty_state("metrics")
else:
    latest = metrics.sort_values(["measured_on", "id"]).groupby("kpi").tail(1).sort_values("kpi")
    columns = st.columns(min(4, len(latest)))
    for index, row in enumerate(iter_rows(latest)):
        status = rag(row.baseline_value, row.target_value, row.current_value)
        with columns[index % len(columns)], st.container(border=True):
            st.markdown(f"**{row.kpi}** {badge(status)}")
            st.metric(
                "Current",
                f"{row.current_value:g} {row.unit}",
                delta=f"{row.current_value - row.baseline_value:+g} vs baseline",
                delta_color="normal" if row.target_value >= row.baseline_value else "inverse",
                label_visibility="collapsed",
            )
            st.caption(
                f"Baseline {row.baseline_value:g} · target {row.target_value:g} {row.unit}  \n"
                f"Counts: {row.definition or '—'}  \nSource: {row.source or '—'} · measured {row.measured_on}"
            )

    st.subheader("Trend", divider="gray")
    kpi = st.selectbox("KPI", latest["kpi"].tolist(), key="metric_pick")
    history = metrics[metrics["kpi"] == kpi]
    units = set(history["unit"])
    if len(units) > 1:
        st.warning(f"{kpi} has rows in different units ({', '.join(sorted(units))}). Fix them so one count is plotted.")
    else:
        st.plotly_chart(charts.kpi_trend(history, next(iter(units))), theme="streamlit", width="stretch")
        st.caption(f"Data date: last measured {history['measured_on'].max()}. Baseline and target from the latest row.")

st.subheader("All measurements", divider="gray")
editable_table.editor("metrics_baseline", metrics, config, "metrics-editor")
