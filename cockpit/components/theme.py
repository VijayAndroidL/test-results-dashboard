"""Colours, badges and the legend. Works in light and dark mode: text keeps theme colours,
colour sits on marks, swatches and badges only."""

import plotly.graph_objects as go

from core.config import Config

# Fixed categorical order for series that are identities, not states.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
# One hue, light to dark, for magnitudes (heat map, ageing).
SEQUENTIAL = ["#d6e6fa", "#9cc3f2", "#5b9be8", "#257de0", "#1659a8"]

BADGE = {
    "High": "red",
    "Medium": "orange",
    "Low": "gray",
    "Automated": "green",
    "Partly automated": "orange",
    "Not automated": "red",
    "Open": "blue",
    "In progress": "orange",
    "Blocked": "red",
    "Closed": "gray",
    "Idea": "gray",
    "Approved": "blue",
    "Done": "green",
    "Rejected": "gray",
    "Agent": "violet",
    "Assist": "violet",
    "Green": "green",
    "Amber": "orange",
    "Red": "red",
    "Passed": "green",
    "Locked": "gray",
}
ICON = {"Green": "✔", "Amber": "◐", "Red": "✖", "Overdue": "⚠", "Blocked": "⛔"}


def badge(value: str, colour: str | None = None) -> str:
    """Markdown badge; status badges carry an icon so colour is never the only signal."""
    if not value:
        return ""
    label = f"{ICON[value]} {value}" if value in ICON else value
    return f":{colour or BADGE.get(value, 'gray')}-badge[{label}]"


def legend(config: Config) -> str:
    """The value stream colour legend, shared by every VSM view."""
    items = [
        ("process", "Process time"),
        ("wait", "Wait time / queue"),
        ("pain", "Pain point"),
        ("ai_highlight", "AI idea (kaizen burst)"),
        ("ai", "AI type Assist / Agent"),
    ]
    spans = [
        f'<span style="display:inline-flex;align-items:center;gap:6px;margin-right:18px">'
        f'<span style="width:12px;height:12px;border-radius:3px;background:{config.colour(key)}">'
        f"</span>{label}</span>"
        for key, label in items
    ]
    return f'<div style="font-size:0.85rem">{"".join(spans)}</div>'


def style(figure: go.Figure, height: int = 300, legend: bool = True) -> go.Figure:
    """Shared chart layout. Background and text come from the Streamlit theme."""
    figure.update_layout(
        height=height,
        margin={"l": 8, "r": 8, "t": 36 if legend else 12, "b": 8},
        showlegend=legend,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0, "title": None},
        barcornerradius=4,
        hoverlabel={"namelength": -1},
    )
    figure.update_xaxes(showgrid=False, title=None)
    figure.update_yaxes(gridcolor="rgba(128,128,128,0.2)", zeroline=False, title=None)
    return figure
