"""Colours and styling, from a colour-blind-checked reference palette.

Categorical slots are used in a fixed order that was validated for neighbouring colours,
and a colour follows its entity, so filtering never repaints a series.
"""

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]  # slots 1 to 4
OTHER = "#9c9c9c"

TARGET_COLOURS = {"virtual": SERIES[0], "real": SERIES[1]}
AUTOMATION_COLOURS = {
    "automated": SERIES[0],
    "in progress": SERIES[1],
    "planned": SERIES[2],
    "manual": SERIES[3],
}

# Status colours mean good or bad, and are always shown with a text label.
RESULT_COLOURS = {"passed": "#0aac23", "failed": "#dc3c3d", "skipped": "#c2c2c2"}
HIGHLIGHT = "#dc3c3d"

ACTUAL = SERIES[0]  # the measured line in burn charts
REFERENCE = "#8a8a8a"  # scope and ideal lines

INK = "#191919"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'


def target_colours(targets: list[str]) -> dict[str, str]:
    """Known targets keep their colour; unknown ones take the next free slots, then grey."""
    colours = {name: TARGET_COLOURS[name] for name in targets if name in TARGET_COLOURS}
    spare = iter(SERIES[len(TARGET_COLOURS) :])
    for name in sorted(name for name in targets if name not in TARGET_COLOURS):
        colours[name] = next(spare, OTHER)
    return colours


CSS = """
<style>
  .block-container { padding-top: 2.2rem; max-width: 1320px; }
  h1 { font-weight: 650; letter-spacing: -0.02em; margin-bottom: 0.1rem; }
  h3 { font-weight: 600; margin-top: 0.6rem; }
  [data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid rgba(11, 11, 11, 0.10);
    border-radius: 12px;
    padding: 14px 18px;
    box-shadow: 0 1px 2px rgba(11, 11, 11, 0.04);
  }
  [data-testid="stMetricLabel"] p { color: #666666; font-size: 0.85rem; }
  [data-testid="stMetricValue"] { font-weight: 600; }
  [data-testid="stVerticalBlockBorderWrapper"] { border-radius: 12px; }
  .subtitle { color: #666666; margin: 0 0 1.2rem 0; }
  .sample-banner {
    border-left: 4px solid #fbb315;
    background: #fff8e6;
    padding: 10px 14px;
    border-radius: 6px;
    color: #191919;
    margin-bottom: 1rem;
  }
</style>
"""
