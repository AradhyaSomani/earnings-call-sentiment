"""The demo's charts. Colours are those of the charts in docs/."""

import altair as alt
import pandas as pd

BLUE, RED, GREEN = "#257de0", "#ec4647", "#3a9465"
GREY = "#8c8c8c"
_POLAR = alt.condition("datum.value >= 0", alt.value(BLUE), alt.value(RED))


def _zero() -> alt.Chart:
    return alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=GREY).encode(y="y:Q")


def _by_call(rows: pd.DataFrame) -> alt.Chart:
    """`rows` has quarter, tone and value, the return over the two days of the call."""
    axis = alt.Axis(labelAngle=-45, grid=False)
    return alt.Chart(rows).encode(
        x=alt.X("quarter:N", sort=None, title=None, axis=axis, scale=alt.Scale(padding=0.5)),
        tooltip=[
            alt.Tooltip("quarter:N", title="Call"),
            alt.Tooltip("tone:Q", title="Net tone", format="+.2f"),
            alt.Tooltip("value:Q", title="Return against the market", format="+.1%"),
        ],
    )


def tone_by_call(rows: pd.DataFrame) -> alt.Chart:
    dots = alt.OverlayMarkDef(size=70, color=BLUE)
    line = _by_call(rows).mark_line(color=BLUE, strokeWidth=2, point=dots)
    return line.encode(
        y=alt.Y("tone:Q", title="Net tone", axis=alt.Axis(format="+.2f", minExtent=45))
    ).properties(height=220)


def return_by_call(rows: pd.DataFrame) -> alt.LayerChart:
    bars = (
        _by_call(rows)
        .mark_bar(size=16, cornerRadiusEnd=4)
        .encode(
            y=alt.Y("value:Q", title="Return", axis=alt.Axis(format="+.0%", minExtent=45)),
            color=_POLAR,
        )
    )
    return (bars + _zero()).properties(height=200)


def path(days: pd.DataFrame) -> alt.LayerChart:
    line = (
        alt.Chart(days)
        .mark_line(color=BLUE, strokeWidth=2)
        .encode(
            x=alt.X("rel_day:Q", title="Trading days from the call", axis=alt.Axis(grid=False)),
            y=alt.Y("car:Q", title="Return against the market", axis=alt.Axis(format="+.0%")),
            tooltip=[
                alt.Tooltip("rel_day:Q", title="Day"),
                alt.Tooltip("car:Q", title="Return so far", format="+.1%"),
            ],
        )
    )
    call = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=GREY, strokeDash=[3, 3])
    return (_zero() + call.encode(x="x:Q") + line).properties(height=240)


def lines(rows: pd.DataFrame, x: str, y: str, names: list[str], y_title: str, y_format: str):
    """A line per name. `rows` has the columns x, y and name."""
    colors = alt.Scale(domain=names, range=[BLUE, RED, GREEN][: len(names)])
    dated = pd.api.types.is_datetime64_any_dtype(rows[x])
    if dated:
        axis = alt.Axis(grid=False, title=None, format="%b %Y")
    else:
        axis = alt.Axis(grid=False, title="Trading days from the call")
    return (
        alt.Chart(rows)
        .mark_line(strokeWidth=2)
        .encode(
            x=alt.X(f"{x}:{'T' if dated else 'Q'}", axis=axis),
            y=alt.Y(
                f"{y}:Q", title=y_title, axis=alt.Axis(format=y_format), scale=alt.Scale(zero=False)
            ),
            color=alt.Color(
                "name:N", scale=colors, legend=alt.Legend(title=None, orient="top"), sort=names
            ),
            tooltip=[
                "name:N",
                f"{x}:{'T' if dated else 'Q'}",
                alt.Tooltip(f"{y}:Q", format=y_format),
            ],
        )
        .properties(height=300)
    )
