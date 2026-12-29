"""Altair charts: thin marks, hairline grid, a tooltip on every mark, milestone markers.

Every function returns an unconfigured chart; `finish` applies the shared styling.
"""

from typing import Any

import altair as alt
import pandas as pd

from dashboard import theme
from dashboard.data import AUTOMATION, RESULTS

Chart = alt.Chart | alt.LayerChart | alt.FacetChart


def _ms(moment: pd.Timestamp) -> float:
    """A date as Vega-Lite expects it in a scale domain: milliseconds since 1970."""
    return pd.Timestamp(moment).timestamp() * 1000


DATE_AXIS = alt.Axis(format="%d %b", grid=False, tickCount=8, labelAngle=0)


def finish(chart: Chart, height: int) -> Any:
    return (
        chart.properties(height=height)
        .configure(font=theme.FONT, background=theme.SURFACE, padding={"top": 18, "right": 8})
        .configure_view(stroke=None)
        .configure_axis(
            gridColor=theme.GRID,
            domainColor=theme.AXIS,
            tickColor=theme.AXIS,
            labelColor=theme.INK_SECONDARY,
            titleColor=theme.INK_SECONDARY,
            labelFontSize=12,
            titleFontSize=12,
            titleFontWeight="normal",
        )
        .configure_legend(
            labelColor=theme.INK_SECONDARY,
            labelFontSize=12,
            orient="top",
            title=None,
            symbolStrokeWidth=2,
        )
    )


def markers(milestones: pd.DataFrame | None, start: pd.Timestamp, end: pd.Timestamp) -> list[Chart]:
    """Vertical marker lines with labels; highlighted milestones are red and bold."""
    if milestones is None:
        return []
    shown = milestones[(milestones["date"] >= start) & (milestones["date"] <= end)].copy()
    if shown.empty:
        return []
    colour = alt.condition(
        "datum.highlight", alt.value(theme.HIGHLIGHT), alt.value(theme.INK_SECONDARY)
    )
    base = alt.Chart(shown).encode(x=alt.X("date:T"))
    tooltip = [alt.Tooltip("label:N", title="Milestone"), alt.Tooltip("date:T", format="%d %b %Y")]
    rules = base.mark_rule(strokeWidth=1, opacity=0.8).encode(color=colour, tooltip=tooltip)
    # Labels run up along their line, so milestones a day apart do not overlap.
    labels = [
        base.transform_filter(f"{'' if highlighted else '!'}datum.highlight")
        .mark_text(
            angle=270,
            align="right",
            baseline="bottom",
            dx=-4,
            dy=-3,
            fontSize=11,
            fontWeight="bold" if highlighted else "normal",
        )
        .encode(y=alt.value(0), text="label:N", color=colour, tooltip=tooltip)
        for highlighted in (False, True)
    ]
    return [rules, *labels]


def lines(
    frame: pd.DataFrame,
    *,
    series: str,
    value: str,
    colours: dict[str, str],
    y_title: str,
    value_format: str,
    dashed: tuple[str, ...] = (),
    milestones: pd.DataFrame | None = None,
    extra_tooltip: list[alt.Tooltip] | None = None,
    zero: bool = True,
    until: pd.Timestamp | None = None,
) -> Chart:
    """Lines over time, a crosshair with every series' value on hover, and markers.

    `frame` is long: one row per date and series.
    """
    domain = [name for name in colours if name in set(frame[series])]
    colour = alt.Color(
        f"{series}:N",
        scale=alt.Scale(domain=domain, range=[colours[name] for name in domain]),
        legend=alt.Legend(symbolType="stroke") if len(domain) > 1 else None,
    )
    dash = alt.StrokeDash(
        f"{series}:N",
        scale=alt.Scale(domain=domain, range=[[4, 4] if n in dashed else [1, 0] for n in domain]),
        legend=None,
    )
    start = frame["date"].min()
    end = max(frame["date"].max(), until) if until is not None else frame["date"].max()
    x = alt.X("date:T", title=None, axis=DATE_AXIS, scale=alt.Scale(domain=[_ms(start), _ms(end)]))
    y = alt.Y(
        f"{value}:Q",
        title=y_title,
        axis=alt.Axis(format=value_format, tickCount=5),
        scale=alt.Scale(zero=zero, nice=True),
    )
    hover = alt.selection_point(fields=["date"], nearest=True, on="pointerover", empty=False)
    base = alt.Chart(frame).encode(x=x)
    drawn = base.mark_line(strokeWidth=2).encode(y=y, color=colour, strokeDash=dash)
    tooltip = [
        alt.Tooltip("date:T", title="Date", format="%d %b %Y"),
        alt.Tooltip(f"{series}:N", title=series.replace("_", " ").capitalize()),
        alt.Tooltip(f"{value}:Q", title=y_title, format=value_format),
        *(extra_tooltip or []),
    ]
    points = (
        base.mark_point(filled=True, size=70, stroke=theme.SURFACE, strokeWidth=2)
        .encode(
            y=y,
            color=colour,
            opacity=alt.condition(hover, alt.value(1), alt.value(0)),
            tooltip=tooltip,
        )
        .add_params(hover)
    )
    crosshair = (
        base.mark_rule(color=theme.AXIS, strokeWidth=1)
        .encode(opacity=alt.condition(hover, alt.value(1), alt.value(0)))
        .transform_filter(hover)
    )
    return alt.layer(drawn, *markers(milestones, start, end), crosshair, points)


def pass_rate(daily: pd.DataFrame, milestones: pd.DataFrame | None) -> Any:
    colours = theme.target_colours(sorted(daily["target"].unique()))
    chart = lines(
        daily,
        series="target",
        value="pass_rate",
        colours=colours,
        y_title="Pass rate",
        value_format=".0%",
        milestones=milestones,
        zero=False,  # the interesting range is near the top
        extra_tooltip=[
            alt.Tooltip("passed:Q", title="Passed"),
            alt.Tooltip("failed:Q", title="Failed"),
        ],
    )
    return finish(chart, height=300)


def burn_down(burn: pd.DataFrame, milestones: pd.DataFrame | None) -> Any:
    long = burn.melt(id_vars="date", value_vars=["remaining", "ideal"], var_name="line")
    long["line"] = long["line"].map({"remaining": "Remaining", "ideal": "Ideal"})
    chart = lines(
        long.dropna(subset=["value"]),
        series="line",
        value="value",
        colours={"Remaining": theme.ACTUAL, "Ideal": theme.REFERENCE},
        dashed=("Ideal",),
        y_title="Test cases",
        value_format=",.0f",
        milestones=milestones,
    )
    return finish(chart, height=300)


def burn_up(
    burn: pd.DataFrame,
    done: str,
    scope: str,
    labels: tuple[str, str],
    milestones: pd.DataFrame | None,
) -> Any:
    long = burn.melt(id_vars="date", value_vars=[done, scope], var_name="line")
    long["line"] = long["line"].map({done: labels[0], scope: labels[1]})
    chart = lines(
        long.dropna(subset=["value"]),
        series="line",
        value="value",
        colours={labels[0]: theme.ACTUAL, labels[1]: theme.REFERENCE},
        y_title="Test cases",
        value_format=",.0f",
        milestones=milestones,
        until=burn["date"].max(),
    )
    return finish(chart, height=300)


def _stacked(
    frame: pd.DataFrame,
    *,
    category: str,
    value: str,
    x_title: str,
    colours: dict[str, str],
    x_format: str,
    tooltip: list[alt.Tooltip],
) -> Any:
    order = list(dict.fromkeys(frame["feature"]))
    names = list(colours)
    chart = (
        alt.Chart(frame)
        .transform_calculate(position=f"indexof({names}, datum['{category}'])".replace("'", '"'))
        .mark_bar(height={"band": 0.62}, stroke=theme.SURFACE, strokeWidth=2)
        .encode(
            y=alt.Y("feature:N", sort=order, title=None, axis=alt.Axis(labelLimit=220)),
            x=alt.X(
                f"{value}:Q",
                title=x_title,
                stack="zero",
                axis=alt.Axis(tickCount=5, format=x_format),
            ),
            color=alt.Color(
                f"{category}:N",
                scale=alt.Scale(domain=names, range=list(colours.values())),
                legend=alt.Legend(symbolType="square"),
            ),
            order=alt.Order("position:Q"),
            tooltip=tooltip,
        )
    )
    return finish(chart, height=max(170, 40 * len(order)))


def results_by_feature(counts: pd.DataFrame) -> Any:
    return _stacked(
        counts,
        category="result",
        value="count",
        x_title="Executions",
        colours={name: theme.RESULT_COLOURS[name] for name in RESULTS},
        x_format=",.0f",
        tooltip=[
            alt.Tooltip("feature:N", title="Feature"),
            alt.Tooltip("result:N", title="Result"),
            alt.Tooltip("count:Q", title="Executions", format=","),
        ],
    )


def automation_by_feature(counts: pd.DataFrame) -> Any:
    return _stacked(
        counts,
        category="automation_status",
        value="share",
        x_title="Share of test cases",
        colours={name: theme.AUTOMATION_COLOURS[name] for name in AUTOMATION},
        x_format=".0%",
        tooltip=[
            alt.Tooltip("feature:N", title="Feature"),
            alt.Tooltip("automation_status:N", title="Status"),
            alt.Tooltip("count:Q", title="Test cases"),
            alt.Tooltip("share:Q", title="Share", format=".0%"),
        ],
    )


def ranked_bars(table: pd.DataFrame, category: str, value: str, title: str) -> Any:
    """One series, ranked: every bar the same colour, value labelled at the bar end."""
    order = list(table[category])
    base = alt.Chart(table).encode(
        y=alt.Y(f"{category}:N", sort=order, title=None, axis=alt.Axis(labelLimit=220)),
        x=alt.X(f"{value}:Q", title=title, axis=alt.Axis(tickMinStep=1, tickCount=5)),
        tooltip=[
            alt.Tooltip(f"{category}:N", title="Test"),
            alt.Tooltip(f"{value}:Q", title=title),
        ],
    )
    bars = base.mark_bar(height={"band": 0.6}, color=theme.ACTUAL, cornerRadiusEnd=4)
    labels = base.mark_text(align="left", dx=6, color=theme.INK_SECONDARY).encode(text=f"{value}:Q")
    return finish(alt.layer(bars, labels), height=max(150, 32 * len(order)))
