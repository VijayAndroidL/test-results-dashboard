"""Value stream map drawn with Plotly shapes.

Layout, left to right: supplier, one box per process step, customer. Between boxes a queue
marker shows the wait time. An information-flow band runs along the top, and a timeline
ladder along the bottom (wait = high orange segments, process = low green segments).
A kaizen burst marks steps with an AI idea; a red marker flags a pain point. Each box has an
invisible point at its centre, so clicking a box selects the step.
"""

import textwrap

import pandas as pd
import plotly.graph_objects as go

from core.calculations import state_times
from core.config import Config

INFO_FLOW = ["Jira", "Sprint planning", "TMS", "CI", "Reports"]
GAP = 3.2  # distance between box centres
HALF_W = 1.35
BOX_TOP, BOX_BOTTOM = 4.2, 1.4
LADDER_HIGH, LADDER_LOW = 0.6, -0.2


def _wrap(text: str, width: int = 15, lines: int = 3) -> str:
    parts = textwrap.wrap(text.replace("[DEMO] ", ""), width) or [""]
    if len(parts) > lines:
        parts = parts[:lines]
        parts[-1] = parts[-1][: width - 1] + "…"
    return "<br>".join(parts)


def _hours(value: float) -> str:
    return f"{value:g} h"


def figure(steps: pd.DataFrame, config: Config, state: str = "current", selected: int | None = None) -> go.Figure:
    """Draw the map for `state` ('current' or 'future'). `selected` is a step_no to outline."""
    steps = steps.sort_values("step_no").reset_index(drop=True)
    times = state_times(steps, state)
    count = len(steps)
    end_x = (count + 1) * GAP
    fig = go.Figure()
    shapes: list[dict[str, object]] = []
    notes: list[dict[str, object]] = []
    line_colour = config.colour("primary")
    soft = "rgba(37,125,224,0.07)"

    def box(
        x: float, top: float, bottom: float, dashed: bool = False, outline: str = line_colour, width: float = 1.5
    ) -> None:
        shapes.append(
            {
                "type": "rect",
                "x0": x - HALF_W,
                "x1": x + HALF_W,
                "y0": bottom,
                "y1": top,
                "line": {"color": outline, "width": width, "dash": "dot" if dashed else "solid"},
                "fillcolor": soft,
                "layer": "below",
            }
        )

    def arrow(x0: float, y0: float, x1: float, y1: float, dashed: bool = False) -> None:
        notes.append(
            {
                "x": x1,
                "y": y1,
                "ax": x0,
                "ay": y0,
                "xref": "x",
                "yref": "y",
                "axref": "x",
                "ayref": "y",
                "showarrow": True,
                "arrowhead": 3,
                "arrowsize": 1,
                "arrowwidth": 1.5,
                "arrowcolor": config.colour("neutral"),
                "text": "",
                "standoff": 2,
                "startstandoff": 2,
            }
        )
        if dashed:
            shapes.append(
                {
                    "type": "line",
                    "x0": x0,
                    "y0": y0,
                    "x1": x1,
                    "y1": y1,
                    "line": {"color": config.colour("neutral"), "width": 1, "dash": "dot"},
                }
            )

    def text(x: float, y: float, value: str, size: int = 11, anchor: str = "middle") -> None:
        notes.append({"x": x, "y": y, "text": value, "showarrow": False, "font": {"size": size}, "yanchor": anchor})

    # Supplier and customer.
    for x, title, detail in ((0.0, "Supplier", "Dev / CI images"), (end_x, "Customer", "PO / OEM release")):
        box(x, BOX_TOP - 0.4, BOX_BOTTOM + 0.4, dashed=True)
        text(x, (BOX_TOP + BOX_BOTTOM) / 2, f"<b>{title}</b><br>{detail}")

    # Information flow band.
    band_y = 6.0
    span = end_x / max(1, len(INFO_FLOW) - 1)
    shapes.append(
        {
            "type": "rect",
            "x0": -HALF_W,
            "x1": end_x + HALF_W,
            "y0": band_y - 0.6,
            "y1": band_y + 0.6,
            "line": {"width": 0},
            "fillcolor": "rgba(128,128,128,0.08)",
            "layer": "below",
        }
    )
    notes.append(
        {
            "x": -HALF_W,
            "y": band_y + 0.85,
            "text": "<i>Information flow</i>",
            "showarrow": False,
            "font": {"size": 10},
            "xanchor": "left",
        }
    )
    for index, name in enumerate(INFO_FLOW):
        x = index * span
        text(x, band_y, f"<b>{name}</b>", size=11)
        if index:
            arrow(x - span + 1.4, band_y, x - 1.4, band_y)  # clear of the labels
    arrow(end_x / 2, band_y - 0.6, end_x / 2, BOX_TOP + 0.75, dashed=True)

    # Process boxes, queues, ladder.
    hover_x, hover_y, hover_text, custom = [], [], [], []
    burst_x, burst_y, burst_text = [], [], []
    pain_x, pain_y, pain_text = [], [], []
    queue_x, queue_text = [], []
    previous_right = 0.0 + HALF_W
    process_hours = times["process_h"].tolist()
    wait_hours = times["wait_h"].tolist()
    for index, row in enumerate(steps.to_dict("records")):
        x = (index + 1) * GAP
        process_h = float(process_hours[index])
        wait_h = float(wait_hours[index])
        is_selected = selected is not None and int(row["step_no"]) == selected
        box(
            x,
            BOX_TOP,
            BOX_BOTTOM,
            outline=config.colour("ai_highlight") if is_selected else line_colour,
            width=3 if is_selected else 1.5,
        )
        changed = state == "future" and (pd.notna(row["future_process_time_h"]) or pd.notna(row["future_wait_time_h"]))
        text(
            x,
            (BOX_TOP + BOX_BOTTOM) / 2,
            f"<b>{int(row['step_no'])}. {_wrap(str(row['process_step']))}</b><br>"
            f"P {_hours(process_h)} · %C&A {row['pct_complete_accurate']:g}<br>"
            f"{row['mode']}<br>"
            f"<span style='font-size:10px'>{row['owner'] or '—'} · {row['framework']} / {row['cluster']}</span>"
            + ("<br><i>future values</i>" if changed else ""),
            size=11,
        )
        # Queue in front of the step: its wait time.
        queue_at = (previous_right + x - HALF_W) / 2
        queue_x.append(queue_at)
        queue_text.append(f"Wait before step {int(row['step_no'])}: {_hours(wait_h)}")
        arrow(previous_right, (BOX_TOP + BOX_BOTTOM) / 2 + 0.9, x - HALF_W, (BOX_TOP + BOX_BOTTOM) / 2 + 0.9)
        # Ladder: wait high (orange) in the gap, process low (green) under the box.
        shapes.append(
            {
                "type": "line",
                "x0": previous_right,
                "x1": x - HALF_W,
                "y0": LADDER_HIGH,
                "y1": LADDER_HIGH,
                "line": {"color": config.colour("wait"), "width": 3},
            }
        )
        shapes.append(
            {
                "type": "line",
                "x0": x - HALF_W,
                "x1": x - HALF_W,
                "y0": LADDER_HIGH,
                "y1": LADDER_LOW,
                "line": {"color": config.colour("neutral"), "width": 1},
            }
        )
        shapes.append(
            {
                "type": "line",
                "x0": x - HALF_W,
                "x1": x + HALF_W,
                "y0": LADDER_LOW,
                "y1": LADDER_LOW,
                "line": {"color": config.colour("process"), "width": 3},
            }
        )
        shapes.append(
            {
                "type": "line",
                "x0": x + HALF_W,
                "x1": x + HALF_W,
                "y0": LADDER_LOW,
                "y1": LADDER_HIGH,
                "line": {"color": config.colour("neutral"), "width": 1},
            }
        )
        text(queue_at, LADDER_HIGH + 0.3, _hours(wait_h), size=10)
        text(x, LADDER_LOW - 0.35, _hours(process_h), size=10)
        previous_right = x + HALF_W

        hover_x.append(x)
        hover_y.append((BOX_TOP + BOX_BOTTOM) / 2)
        custom.append(int(row["step_no"]))
        hover_text.append(
            f"<b>{int(row['step_no'])}. {row['process_step']}</b><br>"
            f"Process {_hours(process_h)} · wait {_hours(wait_h)}<br>"
            f"%C&A {row['pct_complete_accurate']:g} · {row['mode']}<br>"
            f"Owner {row['owner'] or '—'} · {row['framework']} / {row['cluster']}<br>"
            "<i>Click to select</i>"
        )
        if str(row["ai_opportunity"]).strip():
            burst_x.append(x + HALF_W - 0.15)
            burst_y.append(BOX_TOP)
            burst_text.append(f"AI idea ({row['ai_type']}): {row['ai_opportunity']}")
        if str(row["pain_point"]).strip():
            pain_x.append(x - HALF_W + 0.15)
            pain_y.append(BOX_TOP)
            pain_text.append(f"Pain point: {row['pain_point']}")

    # Arrow into the customer, and the closing ladder step.
    arrow(previous_right, (BOX_TOP + BOX_BOTTOM) / 2 + 0.9, end_x - HALF_W, (BOX_TOP + BOX_BOTTOM) / 2 + 0.9)

    fig.add_scatter(
        x=hover_x,
        y=hover_y,
        customdata=custom,
        mode="markers",
        name="Steps",
        marker={"size": 70, "symbol": "square", "opacity": 0.01, "color": line_colour},
        hovertext=hover_text,
        hoverinfo="text",
        showlegend=False,
    )
    fig.add_scatter(
        x=queue_x,
        y=[BOX_BOTTOM + 0.75] * len(queue_x),
        mode="markers",
        name="Queue",
        marker={
            "symbol": "triangle-up",
            "size": 16,
            "color": config.colour("wait"),
            "line": {"width": 1, "color": config.colour("wait")},
        },
        hovertext=queue_text,
        hoverinfo="text",
        showlegend=False,
    )
    if burst_x:
        fig.add_scatter(
            x=burst_x,
            y=burst_y,
            mode="markers",
            name="AI idea",
            marker={
                "symbol": "star",
                "size": 22,
                "color": config.colour("ai_highlight"),
                "line": {"width": 1.5, "color": config.colour("ai")},
            },
            hovertext=burst_text,
            hoverinfo="text",
            showlegend=False,
        )
    if pain_x:
        fig.add_scatter(
            x=pain_x,
            y=pain_y,
            mode="markers",
            name="Pain point",
            marker={"symbol": "diamond", "size": 13, "color": config.colour("pain")},
            hovertext=pain_text,
            hoverinfo="text",
            showlegend=False,
        )

    fig.update_layout(
        shapes=shapes,
        annotations=notes,
        height=560,
        margin={"l": 4, "r": 4, "t": 8, "b": 4},
        xaxis={"visible": False, "range": [-HALF_W - 0.3, end_x + HALF_W + 0.3], "fixedrange": True},
        yaxis={"visible": False, "range": [LADDER_LOW - 0.8, band_y + 1.2], "fixedrange": True},
        dragmode=False,
        clickmode="event+select",
        hoverlabel={"align": "left"},
    )
    return fig


def selected_step(event: object) -> int | None:
    """step_no of the clicked box, from st.plotly_chart's selection event."""
    try:
        points = event["selection"]["points"]  # type: ignore[index]
    except (KeyError, TypeError):
        return None
    for point in points:
        if point.get("curve_number") == 0 and "customdata" in point:
            value = point["customdata"]
            return int(value[0] if isinstance(value, list) else value)
    return None
