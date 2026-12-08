"""Design tokens, the Python mirror of assets/tokens.css.

One palette, six core values plus the phase ramp, defined here for the SVG builders
and in tokens.css for the page. A unit test asserts the two files agree, so neither
can drift. No colour or spacing constant may be written anywhere else.
"""

from __future__ import annotations

# --- Palette --------------------------------------------------------------
GROUND = "#0C1417"        # deep petrol, page background
PANEL = "#131E22"         # raised surface
RULE = "#1F2E33"          # hairlines, gridlines, table borders
TEXT = "#E8EDEA"          # warm paper white
MUTED = "#7E9098"         # labels, axis text, secondary
UP = "#4C9A7A"            # positive delta, and the measured-series colour
DOWN = "#C4553B"          # negative delta
FLAG = "#D9B26B"          # material change, needs review, uncurated

# One step lighter than RULE, for hairlines that carry structure (section rules,
# axis domains). Derived, not a seventh palette value.
RULE_STRONG = "#2E4249"

# One step darker than RULE, halfway to the background, for a full grid behind dense
# data. A price chart draws far more gridlines than a table draws borders, so at RULE
# weight the mesh competes with the series it is there to measure. Derived like
# RULE_STRONG, not a new palette value.
RULE_FAINT = "#162125"

# Phase ramp, ordinal, brightness rising toward market so proximity to approval
# reads instantly. Colour is never the only signal: every use carries a label too.
PHASE_RAMP = {
    "preclinical": "#2E4A52",
    "Phase 1": "#3E6B72",
    "Phase 2": "#5A9089",
    "Phase 3": "#93AE77",
    "filed": "#D9B26B",
    "approved": "#E8EDEA",
}
# Seamless phases sit at the phase they reach, matching the app-wide convention.
PHASE_RAMP["Phase 1/2"] = PHASE_RAMP["Phase 2"]
PHASE_RAMP["Phase 2/3"] = PHASE_RAMP["Phase 3"]

# Modality keeps the two FDA book colours, retuned to sit inside this palette.
# Always paired with a label; never gradients.
ORANGE_BOOK = "#C98A4B"
PURPLE_BOOK = "#8B7FC7"
# The biotech engine's identity on the front door. The warm end of the palette was
# already spoken for: the gold is a filed phase, the red is a negative delta. So the
# engine gets its own burnt orange and borrows nothing that means something elsewhere.
ENGINE_BIOTECH = "#D4883F"
# The Investment Portfolio hub at the middle of the dial: a star, its aura a whitey blue
# far paler than the FDA blue below so the two do not read as one. Big pharma keeps the green.
STRATEGY_HUB = "#BCD6FF"
# The FDA on the Universe tab: a clear blue for approvals, PDUFA and decision dates (a
# small molecule's NDA on the FDA row), a teal-cyan for a biologic's BLA, both clear of
# the deals' purple.
FDA = "#5B9BE6"
FDA_BIO = "#4FB3BF"

# --- Spacing and radius ---------------------------------------------------
SPACE = 8                 # px base unit; every gap is a multiple
RADIUS = 0                # border radius is 0 or 2, nothing larger
RADIUS_SMALL = 2

# --- Type roles -----------------------------------------------------------
FONT_UI = "'Archivo', -apple-system, 'Segoe UI', system-ui, sans-serif"
FONT_UI_NARROW = "'Archivo Narrow', 'Archivo', 'Arial Narrow', sans-serif"
FONT_MONO = "'IBM Plex Mono', ui-monospace, 'SF Mono', Menlo, monospace"
FONT_PROSE = "'Newsreader', 'Iowan Old Style', Georgia, serif"
