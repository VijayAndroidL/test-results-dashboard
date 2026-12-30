"""Plotly chart builders. Pure functions: data in, figure out."""

import pandas as pd
import plotly.graph_objects as go

from components.theme import SEQUENTIAL, SERIES, style
from core.calculations import AGE_BUCKETS
from core.config import Config


def coverage_bars(counts: pd.DataFrame, column: str, config: Config) -> go.Figure:
    """Stacked horizontal bars: share of features per automation status, per `column`."""
    figure = go.Figure()
    colours = config.status_colours()
    for status in config.lists.automation_status:
        part = counts[counts["automation_status"] == status]
        figure.add_bar(
            y=part[column],
            x=part["share_pct"],
            name=status,
            orientation="h",
            marker_color=colours.get(status, config.colour("neutral")),
            customdata=part["count"],
            hovertemplate="%{y}: %{customdata} features (%{x:.0f} %)<extra>" + status + "</extra>",
        )
    figure.update_layout(barmode="stack", bargap=0.45, legend_traceorder="normal")
    figure.update_xaxes(range=[0, 100], ticksuffix=" %")
    figure.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
    return style(figure, height=60 + 44 * max(1, counts[column].nunique()))


def heatmap(percent: pd.DataFrame, labels: pd.DataFrame) -> go.Figure:
    figure = go.Figure(
        go.Heatmap(
            z=percent.values,
            x=list(percent.columns),
            y=list(percent.index),
            zmin=0,
            zmax=100,
            colorscale=[[i / (len(SEQUENTIAL) - 1), c] for i, c in enumerate(SEQUENTIAL)],
            text=labels.values,
            texttemplate="%{text}",
            hovertemplate="%{y} / %{x}: %{z:.0f} % automated (%{text})<extra></extra>",
            xgap=2,
            ygap=2,
            colorbar={"title": "% automated", "ticksuffix": " %"},
        )
    )
    figure.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
    return style(figure, height=80 + 60 * len(percent.index), legend=False)


def capacity(plan: pd.DataFrame, config: Config) -> go.Figure:
    figure = go.Figure()
    figure.add_bar(
        x=plan["sprint"],
        y=plan["planned_h"],
        name="Planned automation effort",
        marker_color=[config.colour("pain") if over else SERIES[0] for over in plan["over"]],
        hovertemplate="%{x}: %{y:.0f} h planned<extra></extra>",
    )
    figure.add_scatter(
        x=plan["sprint"],
        y=plan["capacity_h"],
        name="Capacity",
        mode="markers",
        marker={"symbol": "line-ew-open", "size": 28, "line": {"width": 2, "color": config.colour("neutral")}},
        hovertemplate="%{x}: capacity %{y:.0f} h<extra></extra>",
    )
    figure.update_layout(bargap=0.5)
    figure.update_yaxes(ticksuffix=" h")
    return style(figure)


def open_closed(trend: pd.DataFrame) -> go.Figure:
    figure = go.Figure()
    for column, colour, name in (("open", SERIES[0], "Open"), ("closed", SERIES[1], "Closed")):
        figure.add_scatter(
            x=trend["date"], y=trend[column], name=name, mode="lines", line={"width": 2, "color": colour}
        )
    figure.update_layout(hovermode="x unified")
    return style(figure)


def ageing(buckets: pd.Series) -> go.Figure:
    figure = go.Figure(
        go.Bar(
            x=[f"{bucket} days" for bucket in AGE_BUCKETS],
            y=buckets.reindex(AGE_BUCKETS).values,
            marker_color=SEQUENTIAL[1:],
            hovertemplate="%{x}: %{y} open points<extra></extra>",
        )
    )
    figure.update_layout(bargap=0.45)
    return style(figure, legend=False)


def stacked_by(frame: pd.DataFrame, column: str, by: str, order: list[str], config: Config) -> go.Figure:
    """Counts of rows per `column`, stacked by status `by` in status colours."""
    counts = frame.groupby([column, by]).size().unstack(fill_value=0) if not frame.empty else pd.DataFrame()
    figure = go.Figure()
    colours = config.status_colours()
    for status in order:
        if status in counts.columns:
            figure.add_bar(
                y=counts.index,
                x=counts[status],
                name=status,
                orientation="h",
                marker_color=colours.get(status, config.colour("neutral")),
                hovertemplate="%{y}: %{x}<extra>" + status + "</extra>",
            )
    figure.update_layout(barmode="stack", bargap=0.45)
    figure.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
    return style(figure, height=80 + 36 * max(1, len(counts.index)))


def pce_compare(current: float | None, future: float | None) -> go.Figure:
    figure = go.Figure(
        go.Bar(
            x=["Current", "Future"],
            y=[(current or 0) * 100, (future or 0) * 100],
            marker_color=[SERIES[0], SERIES[2]],
            hovertemplate="%{x}: PCE %{y:.1f} %<extra></extra>",
            text=[f"{(current or 0) * 100:.1f} %", f"{(future or 0) * 100:.1f} %"],
            textposition="outside",
        )
    )
    figure.update_layout(bargap=0.55)
    figure.update_yaxes(ticksuffix=" %", rangemode="tozero")
    return style(figure, legend=False)


def lead_time_compare(current: tuple[float, float], future: tuple[float, float], config: Config) -> go.Figure:
    """Process vs wait hours for the current and future state, stacked."""
    figure = go.Figure()
    states = ["Current", "Future"]
    for index, (name, key) in enumerate((("Process time", "process"), ("Wait time", "wait"))):
        figure.add_bar(
            y=states,
            x=[current[index], future[index]],
            name=name,
            orientation="h",
            marker_color=config.colour(key),
            hovertemplate="%{y}: %{x:.1f} h<extra>" + name + "</extra>",
        )
    figure.update_layout(barmode="stack", bargap=0.45, legend_traceorder="normal")
    figure.update_xaxes(ticksuffix=" h")
    figure.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
    return style(figure, height=200)


def savings(rows: pd.DataFrame, cumulative: pd.DataFrame) -> tuple[go.Figure, go.Figure]:
    """Expected vs measured hours per improvement, and cumulative hours saved over sprints."""
    per_item = go.Figure()
    for column, colour, name in (
        ("expected_saving_h_per_sprint", SERIES[0], "Expected"),
        ("measured_result", SERIES[1], "Measured"),
    ):
        per_item.add_bar(
            y=rows["title"],
            x=rows[column],
            name=name,
            orientation="h",
            marker_color=colour,
            hovertemplate="%{y}: %{x:.1f} h/sprint<extra>" + name + "</extra>",
        )
    per_item.update_layout(barmode="group", bargap=0.35, bargroupgap=0.1)
    per_item.update_xaxes(ticksuffix=" h")
    per_item.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
    style(per_item, height=80 + 46 * max(1, len(rows)))

    total = go.Figure()
    for column, colour, name in (("expected_h", SERIES[0], "Expected"), ("measured_h", SERIES[1], "Measured")):
        total.add_scatter(
            x=cumulative["sprint"],
            y=cumulative[column],
            name=name,
            mode="lines+markers",
            line={"width": 2, "color": colour},
            marker={"size": 8},
        )
    total.update_layout(hovermode="x unified")
    total.update_yaxes(ticksuffix=" h", rangemode="tozero")
    return per_item, style(total)


def kpi_trend(history: pd.DataFrame, unit: str) -> go.Figure:
    """One KPI over time, with its baseline and target as reference lines (same unit)."""
    history = history.sort_values("measured_on")
    figure = go.Figure()
    figure.add_scatter(
        x=history["measured_on"],
        y=history["current_value"],
        name="Measured",
        mode="lines+markers",
        line={"width": 2, "color": SERIES[0]},
        marker={"size": 8},
        hovertemplate="%{x}: %{y} " + unit + "<extra></extra>",
    )
    latest = history.iloc[-1]
    for value, name, dash in (
        (latest["baseline_value"], "Baseline", "dot"),
        (latest["target_value"], "Target", "dash"),
    ):
        figure.add_hline(
            y=value,
            line={"dash": dash, "width": 1, "color": "rgba(128,128,128,0.9)"},
            annotation_text=f"{name} {value:g}",
            annotation_position="top left",
        )
    figure.update_yaxes(ticksuffix=f" {unit}" if unit and unit != "count" else "")
    return style(figure, legend=False)
