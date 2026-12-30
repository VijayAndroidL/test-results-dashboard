"""KPI cards. Every card says what it counts (help text) so different counts never mix."""

from dataclasses import dataclass

import streamlit as st


@dataclass(frozen=True)
class Kpi:
    label: str
    value: str
    help: str
    delta: str | None = None
    delta_color: str = "normal"  # "inverse" when lower is better


def number(value: float | None, unit: str = "", digits: int = 1) -> str:
    if value is None:
        return "—"
    text = f"{value:,.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:,.0f}"
    return f"{text} {unit}".strip()


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.0f} %"


def cards(kpis: list[Kpi], per_row: int = 4) -> None:
    for start in range(0, len(kpis), per_row):
        row = kpis[start : start + per_row]
        for column, kpi in zip(st.columns(per_row), row, strict=False):
            with column:
                st.metric(
                    kpi.label,
                    kpi.value,
                    delta=kpi.delta,
                    delta_color=kpi.delta_color,  # type: ignore[arg-type]
                    help=kpi.help,
                    border=True,
                )
