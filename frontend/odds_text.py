"""Probabilities as the pages print them, and the line a stake is shown with.

The API sends every probability as a float and, beside it, the string
``backend/odds_display.py`` makes of it: two significant figures, and the 95% sampling
interval where the published table's counts make one ("46% (40-52%)"), or the figure and
why it has none ("65% (judgement, no sampling interval)"). A page prints that string. A
figure that arrives without one (a slider's own value, a payload cached before the field
existed) is formatted here by the same rule, so no page prints 0.4604 as 46.04%.

Beside every stake goes the calibration line the API builds from its report
(``backend/odds_calibration.py``): until the book's gate odds are shown to beat a
constant on the gates resolved, a stake is the model's arithmetic and never an edge.
Pure: no Streamlit, no network, no clock.
"""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

NO_DATA = "no free data"
# Where a payload carries no calibration record: still not an edge, and said why.
NO_RECORD = ("Not an edge: the record of the book's gate odds did not come with this page, "
             "so a stake here is the model's arithmetic.")


def _digits(exact: Decimal) -> str:
    if exact == 0:
        return "0"
    magnitude = exact.adjusted()
    places = 1 - magnitude
    rounded = exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    if rounded.adjusted() > magnitude:
        places -= 1
        rounded = exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return f"{rounded:.{max(places, 0)}f}"


def sig2(p, missing: str = NO_DATA, unit: str = "%") -> str:
    """A probability as a percent to two significant figures: "46%", "5.3%", "0.71%",
    "100%", "0%"; ``missing`` where there is no figure. The rule odds_display.sig2 keeps."""
    if p is None or isinstance(p, bool):
        return missing
    try:
        value = float(p)
    except (TypeError, ValueError):
        return missing
    if math.isnan(value) or math.isinf(value):
        return missing
    percent = Decimal(repr(value)) * 100
    text = _digits(abs(percent))
    if text == "0" or not text.strip("0."):
        return "0" + unit
    return ("−" if percent < 0 else "") + text + unit


def interval_text(interval) -> str | None:
    """"40-52%" for an interval of two floats, or None."""
    if not isinstance(interval, (list, tuple)) or len(interval) != 2 or None in interval:
        return None
    return f"{sig2(interval[0], unit='')}-{sig2(interval[1], unit='')}%"


def shown(display, p, missing: str = NO_DATA) -> str:
    """The API's display string where it sent one, else the float to two figures."""
    return display if isinstance(display, str) and display else sig2(p, missing)


def short(odds, p, missing: str = NO_DATA) -> str:
    """The figure with its interval and without the words: "46% (40-52%)", "65%"."""
    if isinstance(odds, dict) and odds.get("short"):
        return odds["short"]
    return sig2(p, missing)


def note(odds) -> str:
    """Why a figure has the interval it has, or has none: the description's note."""
    return (odds or {}).get("note") or "" if isinstance(odds, dict) else ""


def caveat(calibration) -> str:
    """The line a stake is shown with, from a payload's ``calibration``."""
    if isinstance(calibration, dict) and calibration.get("line"):
        return str(calibration["line"])
    return NO_RECORD


def edge_shown(calibration) -> bool:
    return bool(isinstance(calibration, dict) and calibration.get("edge_shown"))
