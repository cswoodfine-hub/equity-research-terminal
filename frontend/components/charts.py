"""Chart primitives: pure functions from data to SVG strings.

Every builder takes its data plus an explicit width and height and returns a
complete ``<svg>`` element. Nothing here reads Streamlit, the network, or the
database, so each is unit-testable and reusable by the tearsheet export.

The absolute rule carried by every primitive: a null is never plotted as zero.
A line breaks, a bar renders a hatched null band, a heatmap cell stays ground,
a waterfall step hatches. Where a mark exists it is real data.

Colour comes only from tokens; colour is never the only signal, so every coloured
mark also carries a label, a position, or a glyph.
"""

from __future__ import annotations

import itertools
import math
from typing import Callable, Optional, Sequence

from components import tokens as TK

MONO = "IBM Plex Mono, ui-monospace, Menlo, monospace"
UI = "Archivo, system-ui, sans-serif"
NARROW = "Archivo Narrow, Archivo, sans-serif"

MINUS = "−"

_ids = itertools.count(1)


def _uid(prefix: str) -> str:
    """Unique id per SVG instance, so two charts on one page cannot share defs."""
    return f"{prefix}{next(_ids)}"


def _esc(text) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _fmt(value: Optional[float], decimals: int = 1, dash: str = "—") -> str:
    """A figure at fixed precision; missing is a dash, never zero."""
    if value is None or value != value:
        return dash
    text = f"{abs(value):,.{decimals}f}"
    return f"{MINUS}{text}" if value < 0 else text


def _text(x: float, y: float, s, size: float = 10, fill: str = TK.MUTED,
          anchor: str = "start", family: str = UI, weight: str = "",
          extra: str = "") -> str:
    w = f' font-weight="{weight}"' if weight else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}"'
            f' text-anchor="{anchor}" font-family="{family}"{w}{extra}>'
            f"{_esc(s)}</text>")


def _svg_open(width: int, height: int, label: str) -> str:
    return (f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}"'
            f' role="img" aria-label="{_esc(label)}"'
            f' xmlns="http://www.w3.org/2000/svg" style="max-width:100%">')


def _hatch(pattern_id: str, colour: str = TK.MUTED) -> str:
    """Diagonal hatch for a null band: visibly a texture, never a value."""
    return (f'<pattern id="{pattern_id}" patternUnits="userSpaceOnUse" width="6"'
            f' height="6"><path d="M0,6 l6,-6" stroke="{colour}" stroke-width="1"'
            f' opacity="0.55"/></pattern>')


def _polyline_runs(out: list, values: Sequence[Optional[float]],
                   x: Callable[[int], float], y: Callable[[float], float],
                   colour: str, stroke_width: float) -> None:
    """Draw a nullable series as line runs. A null breaks the line; a run of one
    point draws a dot, so a value islanded between nulls is still shown rather
    than silently dropped."""
    run: list[tuple[float, float]] = []

    def flush():
        if len(run) > 1:
            pts = " ".join(f"{px:.1f},{py:.1f}" for px, py in run)
            out.append(f'<polyline points="{pts}" fill="none" stroke="{colour}"'
                       f' stroke-width="{stroke_width}"/>')
        elif len(run) == 1:
            px, py = run[0]
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{stroke_width}"'
                       f' fill="{colour}" class="isolated"/>')
        run.clear()

    for i, v in enumerate(values):
        if v is None or v != v:
            flush()
            continue
        run.append((x(i), y(v)))
    flush()


def _domain(values: Sequence[float], zero: bool = False,
            pad: float = 0.08) -> tuple[float, float]:
    """Padded numeric domain; optionally forced through zero."""
    vals = [v for v in values if v is not None and v == v]
    if not vals:
        return (0.0, 1.0)
    lo, hi = min(vals), max(vals)
    if zero:
        lo, hi = min(lo, 0.0), max(hi, 0.0)
    if hi == lo:
        hi = lo + (abs(lo) * 0.1 or 1.0)
    span = hi - lo
    return (lo - (span * pad if not zero or lo < 0 else 0.0), hi + span * pad)


def _scale(domain: tuple[float, float],
           out: tuple[float, float]) -> Callable[[float], float]:
    (d0, d1), (r0, r1) = domain, out
    span = (d1 - d0) or 1.0
    return lambda v: r0 + (v - d0) / span * (r1 - r0)


# --- 1. sparkline ---------------------------------------------------------
def sparkline(values: Sequence[Optional[float]], width: int = 140,
              height: int = 30, label_last: bool = True,
              colour: Optional[str] = None,
              marks: Sequence[int] = ()) -> str:
    """Inline line, no axes; the last value labelled. A null breaks the line.

    ``marks`` are x indices drawn as faint vertical dashes, used for session
    opens on an intraday spark so overnight gaps stay visible without a time
    axis inventing hours that never traded.
    """
    if not values or all(v is None for v in values):
        return ""
    pad_r = 44 if label_last else 4
    lo, hi = _domain(values)
    y = _scale((lo, hi), (height - 3, 3))
    x = _scale((0, max(len(values) - 1, 1)), (2, width - pad_r))

    first = next((v for v in values if v is not None), None)
    last = next((v for v in reversed(values) if v is not None), None)
    stroke = colour or (TK.DOWN if (first is not None and last is not None
                                    and last < first) else TK.UP)

    out = [_svg_open(width, height, "sparkline")]
    for mark in marks:
        out.append(f'<line x1="{x(mark):.1f}" y1="2" x2="{x(mark):.1f}"'
                   f' y2="{height - 2}" stroke="{TK.RULE_STRONG}"'
                   f' stroke-width="1" stroke-dasharray="2,3" class="mark"/>')
    _polyline_runs(out, values, x, y, stroke, 1.4)
    if last is not None:
        lx = x(len(values) - 1)
        ly = y(last)
        out.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="2" fill="{stroke}"/>')
        if label_last:
            out.append(_text(lx + 5, ly + 3.5, _fmt(last, 1), 9, TK.TEXT,
                             family=MONO))
    out.append("</svg>")
    return "".join(out)


# --- 2. line chart --------------------------------------------------------
def line_chart(series: Sequence[dict], x_labels: Sequence[str], width: int = 900,
               height: int = 300, y_fmt: Callable[[float], str] = None,
               hover: bool = True, y_span=None, markers: Sequence[dict] = (),
               points: Sequence[dict] = (), shade=None, zero: bool = False,
               marker_size: float = 8.5) -> str:
    """Multi-series line. Each series: {name, values, colour, axis: left|right}.

    Series marked axis=right scale on their own zero-free domain; both ends are
    labelled in the series colour so the two scales cannot be confused. A null
    breaks its line rather than bridging. Hover is pure CSS: a slot band per x
    index reveals the values for that index.

    ``y_span`` is a (low, high) the left axis must at least contain, for a caller
    that redraws one line out of a known family: the forecast tab's scenarios share
    one frame, so switching bear to bull moves the line rather than the scale. Data
    outside the span still expands the domain, so nothing is ever clipped.

    Three things a forecast path needs that a line alone does not carry. ``points``
    are series drawn as dots with no line between them, {name, values, colour}: the
    years a product actually reported, beside the years the model draws, which are two
    kinds of number and are not joined. ``markers`` are vertical rules at an x index,
    {index, label, colour?}: the year exclusivity ends. ``shade`` is (from_index,
    to_index), a tint behind the plot for the years after it. All three share the left
    axis, and the dots count toward its domain so a reported year is never clipped.
    ``zero`` holds the left axis to zero: a revenue path has no negative years, and an
    axis that pads below zero prints a figure nothing can take. ``marker_size`` is the
    marker labels' type size.
    """
    y_fmt = y_fmt or (lambda v: _fmt(v, 1))
    pad_l, pad_r, top, bottom = 54, 54, 12, 24
    plot_w, floor = width - pad_l - pad_r, height - bottom
    n = max(len(x_labels), 2)
    x = _scale((0, n - 1), (pad_l, pad_l + plot_w))

    left = [s for s in series if s.get("axis") != "right"]
    right = [s for s in series if s.get("axis") == "right"]
    left_values = [v for s in left for v in s["values"]]
    left_values += [v for pt in points for v in pt["values"]]
    if y_span:
        left_values = left_values + [y_span[0], y_span[1]]
    dom_l = _domain(left_values, zero=zero)
    dom_r = _domain([v for s in right for v in s["values"]])
    y_l = _scale(dom_l, (floor, top))
    y_r = _scale(dom_r, (floor, top))

    out = [_svg_open(width, height, "line chart"),
           # Self-contained hover: the rule ships inside the SVG, so the chart
           # behaves identically in the app, a gallery, or an exported tearsheet.
           "<style>.hoverband .tip{display:none}"
           ".hoverband:hover .tip{display:block}</style>"]
    if shade and len(shade) == 2:
        x0, x1 = sorted((x(max(0, shade[0])), x(min(n - 1, shade[1]))))
        out.append(f'<rect x="{x0:.1f}" y="{top}" width="{max(x1 - x0, 0):.1f}"'
                   f' height="{floor - top}" fill="{TK.RULE}" opacity="0.45"'
                   ' class="shade"/>')
    # gridlines: three, quiet
    for frac in (0.0, 0.5, 1.0):
        gy = top + (floor - top) * frac
        out.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l + plot_w}"'
                   f' y2="{gy:.1f}" stroke="{TK.RULE}" stroke-width="1"/>')
    for m in markers:
        idx = m.get("index")
        if idx is None or not (0 <= idx <= n - 1):
            continue
        mx, colour = x(idx), m.get("colour") or TK.MUTED
        out.append(f'<line x1="{mx:.1f}" y1="{top}" x2="{mx:.1f}" y2="{floor}"'
                   f' stroke="{colour}" stroke-width="1" stroke-dasharray="3,3"'
                   ' class="marker"/>')
        if m.get("label"):
            out.append(_text(mx, top - 3, m["label"], marker_size, colour, "middle", MONO,
                             "600"))
    for pt in points:
        for i, v in enumerate(pt["values"]):
            if v is None or v != v:
                continue
            out.append(f'<circle cx="{x(i):.1f}" cy="{y_l(v):.1f}" r="3"'
                       f' fill="{pt["colour"]}" class="point"><title>'
                       f'{_esc(x_labels[i] if i < len(x_labels) else i)} '
                       f'{_esc(pt["name"])} {_esc(y_fmt(v))}</title></circle>')
    # axis end labels
    out.append(_text(pad_l - 6, y_l(dom_l[1]) + 8, y_fmt(dom_l[1]), 9,
                     left[0]["colour"] if left else TK.MUTED, "end", MONO))
    out.append(_text(pad_l - 6, y_l(dom_l[0]) + 1, y_fmt(dom_l[0]), 9,
                     left[0]["colour"] if left else TK.MUTED, "end", MONO))
    if right:
        out.append(_text(pad_l + plot_w + 6, y_r(dom_r[1]) + 8, y_fmt(dom_r[1]), 9,
                         right[0]["colour"], "start", MONO))
        out.append(_text(pad_l + plot_w + 6, y_r(dom_r[0]) + 1, y_fmt(dom_r[0]), 9,
                         right[0]["colour"], "start", MONO))

    # Direct labels replace a legend; when two series end close together the labels
    # are pushed apart, which is exactly when the panel is most worth reading.
    ends = []
    for s in series:
        scale_y = y_r if s.get("axis") == "right" else y_l
        _polyline_runs(out, s["values"], x, scale_y, s["colour"], 1.6)
        last_i, last_v = next(((i, v) for i, v in reversed(list(enumerate(s["values"])))
                               if v is not None), (None, None))
        if last_v is not None:
            ends.append([scale_y(last_v), x(last_i), s["name"], s["colour"]])
    ends.sort()
    for i in range(1, len(ends)):
        if ends[i][0] - ends[i - 1][0] < 12:
            ends[i][0] = ends[i - 1][0] + 12
    for ly, lx, name, colour in ends:
        out.append(_text(min(lx + 6, width - 4), ly + 3, name, 9.5, colour,
                         family=UI, weight="600"))

    # x labels: first, middle, last
    for i in {0, (n - 1) // 2, n - 1}:
        if i < len(x_labels):
            out.append(_text(x(i), height - 8, x_labels[i], 9, TK.MUTED, "middle",
                             MONO))

    for pt in points:
        first_i, first_v = next(((i, v) for i, v in enumerate(pt["values"])
                                 if v is not None), (None, None))
        if first_v is not None:
            out.append(_text(max(x(first_i) - 6, 2), y_l(first_v) + 3, pt["name"],
                             9.5, pt["colour"], "end", UI, "600"))

    if hover:
        slot = plot_w / max(n - 1, 1)
        for i, lbl in enumerate(x_labels):
            vals = []
            for s in list(series) + list(points):
                v = s["values"][i] if i < len(s["values"]) else None
                if v is not None:
                    vals.append(f"{s['name']} {y_fmt(v)}")
            tip = f"{lbl}  " + "  ".join(vals) if vals else f"{lbl}  no free data"
            band_x = x(i) - slot / 2
            out.append(
                f'<g class="hoverband"><rect x="{band_x:.1f}" y="{top}"'
                f' width="{slot:.1f}" height="{floor - top}" fill="transparent"/>'
                f'<g class="tip"><line x1="{x(i):.1f}" y1="{top}" x2="{x(i):.1f}"'
                f' y2="{floor}" stroke="{TK.MUTED}" stroke-width="1"'
                f' stroke-dasharray="2,2"/>'
                f'<rect x="{min(max(x(i) - 90, pad_l), pad_l + plot_w - 180):.1f}"'
                f' y="{top}" width="180" height="16" fill="{TK.PANEL}"'
                f' stroke="{TK.RULE_STRONG}"/>'
                + _text(min(max(x(i), pad_l + 90), pad_l + plot_w - 90), top + 11.5,
                        tip, 9, TK.TEXT, "middle", MONO)
                + "</g></g>")

    out.append("</svg>")
    return "".join(out)


# --- 3. bar chart ---------------------------------------------------------
def bar_chart(bars: Sequence[dict], width: int = 700, height: int = 220,
              horizontal: bool = False, value_fmt: Callable[[float], str] = None,
              zero: bool = True) -> str:
    """Bars with an explicit null state. Each bar: {label, value, colour?}.

    A null value draws a fixed hatched band with a "no free data" title rather
    than a zero-height bar, so absence can never read as nothing-at-stake.
    """
    value_fmt = value_fmt or (lambda v: _fmt(v, 1))
    values = [b.get("value") for b in bars]
    dom = _domain(values, zero=zero)
    n = max(len(bars), 1)
    hid = _uid("hatch")
    out = [_svg_open(width, height, "bar chart"), f"<defs>{_hatch(hid)}</defs>"]

    if horizontal:
        pad_l, pad_r, row_h = 130, 64, (height - 8) / n
        x = _scale(dom, (pad_l, width - pad_r))
        zero_x = x(max(dom[0], 0.0))
        bar_h = min(row_h * 0.62, 18)
        null_w = 34
        for i, b in enumerate(bars):
            cy = 4 + row_h * i + row_h / 2
            out.append(_text(pad_l - 8, cy + 3.5, b["label"], 10.5, TK.TEXT, "end"))
            v = b.get("value")
            if v is None:
                out.append(f'<rect x="{zero_x:.1f}" y="{cy - bar_h / 2:.1f}"'
                           f' width="{null_w}" height="{bar_h:.1f}"'
                           f' fill="url(#{hid})" stroke="{TK.RULE_STRONG}"'
                           f' stroke-width="0.5" class="nullband">'
                           f"<title>no free data</title></rect>")
                out.append(_text(zero_x + null_w + 6, cy + 3.5, "no free data", 9,
                                 TK.MUTED, family=UI))
                continue
            colour = b.get("colour") or (TK.DOWN if v < 0 else TK.UP)
            x0, x1 = sorted((zero_x, x(v)))
            out.append(f'<rect x="{x0:.1f}" y="{cy - bar_h / 2:.1f}"'
                       f' width="{max(x1 - x0, 1.2):.1f}" height="{bar_h:.1f}"'
                       f' fill="{colour}"/>')
            out.append(_text(x1 + 6 if v >= 0 else x0 - 6, cy + 3.5, value_fmt(v),
                             9.5, TK.TEXT, "start" if v >= 0 else "end", MONO))
    else:
        pad_l, top, bottom = 44, 10, 22
        floor = height - bottom
        y = _scale(dom, (floor, top))
        zero_y = y(max(dom[0], 0.0))
        slot = (width - pad_l - 8) / n
        bar_w = min(slot * 0.6, 34)
        null_h = 22
        out.append(f'<line x1="{pad_l - 4}" y1="{zero_y:.1f}" x2="{width - 6}"'
                   f' y2="{zero_y:.1f}" stroke="{TK.RULE_STRONG}"/>')
        out.append(_text(pad_l - 8, zero_y + 3, "0", 9, TK.MUTED, "end", MONO))
        top_val = dom[1] / (1 + 0.08)
        out.append(_text(pad_l - 8, y(top_val) + 3, value_fmt(top_val), 9, TK.MUTED,
                         "end", MONO))
        for i, b in enumerate(bars):
            cx = pad_l + slot * i + slot / 2
            v = b.get("value")
            if v is None:
                out.append(f'<rect x="{cx - bar_w / 2:.1f}"'
                           f' y="{zero_y - null_h:.1f}" width="{bar_w:.1f}"'
                           f' height="{null_h}" fill="url(#{hid})"'
                           f' stroke="{TK.RULE_STRONG}" stroke-width="0.5"'
                           f' class="nullband"><title>no free data</title></rect>')
            else:
                colour = b.get("colour") or (TK.DOWN if v < 0 else TK.UP)
                y0, y1 = sorted((y(v), zero_y))
                out.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{y0:.1f}"'
                           f' width="{bar_w:.1f}" height="{max(y1 - y0, 1.2):.1f}"'
                           f' fill="{colour}"/>')
                if b.get("show_value"):
                    out.append(_text(cx, y0 - 4, value_fmt(v), 9, TK.TEXT, "middle",
                                     MONO))
            out.append(_text(cx, height - 8, b["label"], 9, TK.MUTED, "middle", MONO))
    out.append("</svg>")
    return "".join(out)


# --- 4. stacked bar -------------------------------------------------------
def stacked_bar(rows: Sequence[dict], width: int = 760, height: int = 260,
                value_fmt: Callable[[float], str] = None,
                legend: Sequence[tuple] = (), pad_l: float = 120,
                pad_r: float = 70, legend_size: float = 14) -> str:
    """Horizontal stacked bars. Each row: {label, segments: [{name, value, colour}]}.

    Segment values must be real; a row with nothing to show renders its label and
    an em-dash rather than an empty bar pretending to be zero.

    ``pad_l``, ``pad_r`` and ``legend_size`` default to what a chart drawn wide and
    scaled down into its column needs. A caller that draws at the width it is shown
    at passes the real figures instead: room for a row label and a total, and a
    legend at a reading size.
    """
    value_fmt = value_fmt or (lambda v: _fmt(v, 1))
    n = max(len(rows), 1)
    legend_h = 26 if legend else 0
    row_h = (height - 8 - legend_h) / n
    total_max = max((sum(s["value"] for s in r["segments"]) for r in rows
                     if r["segments"]), default=1.0)
    x = _scale((0, total_max), (pad_l, width - pad_r))
    bar_h = min(row_h * 0.64, 20)

    out = [_svg_open(width, height, "stacked bars")]
    ly = 15
    lx = pad_l
    # The swatch, the gap and the advance all follow the legend's type size, so a
    # smaller legend packs as the larger one does rather than spreading out. At the
    # default 14 these are the figures the chart always used: 12, 17, 8.2 and 24.
    swatch = round(legend_size * 6 / 7)
    for name, colour in legend:
        out.append(f'<rect x="{lx}" y="{ly - swatch + 1}" width="{swatch}"'
                   f' height="{swatch}" fill="{colour}"/>')
        out.append(_text(lx + swatch + 5, ly, name, legend_size, TK.TEXT, family=UI))
        lx += (swatch + 5 + legend_size * 8.2 / 14 * len(str(name))
               + legend_size * 12 / 7)
    for i, r in enumerate(rows):
        cy = legend_h + 4 + row_h * i + row_h / 2
        out.append(_text(pad_l - 8, cy + 3.5, r["label"], 10.5, TK.TEXT, "end"))
        segs = r.get("segments") or []
        if not segs:
            out.append(_text(pad_l + 4, cy + 3.5, "—", 10, TK.MUTED, family=MONO))
            continue
        run = 0.0
        for s in segs:
            x0, x1 = x(run), x(run + s["value"])
            out.append(f'<rect x="{x0:.1f}" y="{cy - bar_h / 2:.1f}"'
                       f' width="{max(x1 - x0, 0.8):.1f}" height="{bar_h:.1f}"'
                       f' fill="{s["colour"]}"><title>{_esc(s["name"])} '
                       f"{_esc(value_fmt(s['value']))}</title></rect>")
            run += s["value"]
        out.append(_text(x(run) + 6, cy + 3.5, value_fmt(run), 9.5, TK.TEXT,
                         family=MONO))
    out.append("</svg>")
    return "".join(out)


# --- 4b. stacked columns -------------------------------------------------
def stacked_columns(x_labels: Sequence[str], series: Sequence[dict],
                    width: int = 900, height: int = 300,
                    value_fmt: Callable[[float], str] = None,
                    reference: Optional[dict] = None,
                    split_at: Optional[int] = None) -> str:
    """Vertical stacked columns, one per x, with an optional reference line over them.

    The company revenue build: each series is a band, {name, values, colour, hatched?},
    stacked in the order given, and ``reference`` is {name, values, colour} drawn as a
    line with a dot per point, for the history the forecast has to meet. A null in a
    series is a gap in that band, never a zero; a null in the reference breaks the line.
    A hatched band is one the caller wants seen and not believed, which is how an asset
    on a placeholder curve is drawn. ``split_at`` is the first forecast column: a dashed
    rule stands before it, "reported" on its left and "forecast" on its right, so what
    was filed and what is modelled are not read as one series.
    """
    value_fmt = value_fmt or (lambda v: _fmt(v, 0))
    pad_l, pad_r, top, bottom = 58, 16, 12, 24
    floor = height - bottom
    n = max(len(x_labels), 1)
    slot = (width - pad_l - pad_r) / n
    col_w = min(slot * 0.66, 34)
    totals = [sum(s["values"][i] or 0.0 for s in series if i < len(s["values"]))
              for i in range(n)]
    ref_vals = (reference or {}).get("values") or []
    dom = _domain(totals + [v for v in ref_vals if v is not None], zero=True)
    hid = _uid("hatch")
    # Every k-th column carries its year and its total where the columns are narrower than
    # a label. Thirty years in half a page ran the years together into one string and
    # stacked the totals on top of each other; each band still carries its value on hover.
    widest = max([len(str(lab)) * 5.8 for lab in x_labels]
                 + [len(value_fmt(t)) * 5.2 for t in totals if t] + [1])
    every = max(1, math.ceil((widest + 6) / slot))

    # The legend wraps. Laid out first, because the plot starts under it and a legend
    # of nine bands needs two rows at this width, not one row running off the edge.
    entries = list(series) + ([reference] if reference else [])
    placed, lx, row = [], pad_l, 0
    for s in entries:
        w = 15 + 6.6 * len(str(s["name"])) + 18
        if lx + w > width - pad_r and lx > pad_l:
            lx, row = pad_l, row + 1
        placed.append((s, lx, 13 + 17 * row))
        lx += w
    legend_h = 22 + 17 * row
    y = _scale(dom, (floor, top + legend_h))

    out = [_svg_open(width, height, "stacked columns"),
           f"<defs>{_hatch(hid)}</defs>"]
    for s, lx, ly in placed:
        out.append(f'<rect x="{lx}" y="{ly - 9}" width="11" height="11"'
                   f' fill="{s["colour"]}" opacity="{0.9 if s is not reference else 1}"/>')
        out.append(_text(lx + 15, ly, s["name"], 10.5, TK.TEXT, family=UI))
    for frac in (0.0, 0.5, 1.0):
        gy = top + legend_h + (floor - top - legend_h) * frac
        out.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{width - pad_r}"'
                   f' y2="{gy:.1f}" stroke="{TK.RULE}" stroke-width="0.6"/>')
        out.append(_text(pad_l - 6, gy + 3.5, value_fmt(dom[1] - (dom[1] - dom[0]) * frac),
                         9.5, TK.MUTED, "end", MONO))
    for i, label in enumerate(x_labels):
        cx = pad_l + slot * i + slot / 2
        run = 0.0
        for s in series:
            v = s["values"][i] if i < len(s["values"]) else None
            if v is None or v == 0:
                continue
            y0, y1 = y(run), y(run + v)
            fill = f"url(#{hid})" if s.get("hatched") else s["colour"]
            out.append(f'<rect x="{cx - col_w / 2:.1f}" y="{min(y0, y1):.1f}"'
                       f' width="{col_w:.1f}" height="{abs(y0 - y1):.1f}" fill="{fill}"'
                       + (f' stroke="{s["colour"]}" stroke-width="0.8"'
                          if s.get("hatched") else "")
                       + f'><title>{_esc(label)} {_esc(s["name"])} '
                         f'{_esc(value_fmt(v))}</title></rect>')
            run += v
        shown = i % every == 0
        if run and shown:
            out.append(_text(cx, y(run) - 4, value_fmt(run), 8.5, TK.MUTED, "middle",
                             MONO))
        if shown:
            out.append(_text(cx, floor + 15, label, 9.5, TK.MUTED, "middle", MONO))
    if split_at and 0 < split_at < n:
        sx = pad_l + slot * split_at
        out.append(f'<line x1="{sx:.1f}" y1="{top + legend_h - 2:.1f}" x2="{sx:.1f}"'
                   f' y2="{floor}" stroke="{TK.MUTED}" stroke-width="1.2"'
                   f' stroke-dasharray="4,3" class="split"/>')
        out.append(_text(sx - 5, top + legend_h + 8, "reported", 9, TK.MUTED, "end", MONO))
        out.append(_text(sx + 5, top + legend_h + 8, "forecast", 9, TK.MUTED, "start", MONO))
    if reference:
        xs = lambda i: pad_l + slot * i + slot / 2
        _polyline_runs(out, ref_vals, xs, y, reference["colour"], 1.8)
        for i, v in enumerate(ref_vals):
            if v is not None:
                out.append(f'<circle cx="{xs(i):.1f}" cy="{y(v):.1f}" r="3"'
                           f' fill="{reference["colour"]}"><title>{_esc(x_labels[i])} '
                           f'{_esc(reference["name"])} {_esc(value_fmt(v))}</title>'
                           f'</circle>')
    out.append("</svg>")
    return "".join(out)


# --- 5. heatmap grid ------------------------------------------------------
def _blend(low: str, high: str, t: float) -> str:
    """Linear sRGB blend; adequate for a two-stop density ramp."""
    lo = tuple(int(low.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    hi = tuple(int(high.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return "#" + "".join(f"{round(a + (b - a) * t):02X}" for a, b in zip(lo, hi))


def heatmap_grid(row_labels: Sequence[str], col_labels: Sequence[str],
                 cells: dict, width: int = 980, height: int = 460,
                 flag_note: str = "uncurated", highlight: str | None = None,
                 zero_is_figure: bool = False, label: str = "catalyst grid") -> str:
    """Universe grid. cells[(row, col)] = {count, weight 0..1, flagged bool}.

    A missing cell stays ground with no figure: absence of data is not a zero.
    Weight drives the fill from panel toward the data colour; the count is printed
    in the cell, so colour is never the only signal. A flagged cell carries an
    amber corner tick.

    ``zero_is_figure`` prints a nought on the ground where a count of nought is an answer
    (no condition holds) rather than an absence; a missing cell still draws nothing.
    """
    pad_l, pad_t = 64, 30
    cw = (width - pad_l - 6) / max(len(col_labels), 1)
    ch = (height - pad_t - 6) / max(len(row_labels), 1)
    out = [_svg_open(width, height, label)]
    for j, col in enumerate(col_labels):
        out.append(_text(pad_l + cw * j + cw / 2, pad_t - 10, col, 9, TK.TEXT,
                         "middle", MONO))
    for i, row in enumerate(row_labels):
        cy = pad_t + ch * i
        # The open company's row is marked, so it can be found among eighteen.
        mine = highlight is not None and row == highlight
        if mine:
            out.append(f'<rect x="2" y="{cy + 1:.1f}" width="{width - 4:.1f}"'
                       f' height="{ch - 2:.1f}" fill="none" stroke="{TK.FLAG}"'
                       f' stroke-width="1.4"/>')
        out.append(_text(pad_l - 8, cy + ch / 2 + 3.5, row, 10,
                         TK.FLAG if mine else TK.TEXT, "end", MONO, "700" if mine else "600"))
        for j, col in enumerate(col_labels):
            cx = pad_l + cw * j
            cell = cells.get((row, col))
            if not cell or not cell.get("count"):
                out.append(f'<rect x="{cx + 1:.1f}" y="{cy + 1:.1f}"'
                           f' width="{cw - 2:.1f}" height="{ch - 2:.1f}"'
                           f' fill="{TK.GROUND}" stroke="{TK.RULE}"'
                           f' stroke-width="0.5"/>')
                if zero_is_figure and cell and cell.get("count") == 0:
                    out.append(_text(cx + cw / 2, cy + ch / 2 + 3.5, 0, 9.5,
                                     TK.MUTED, "middle", MONO))
                continue
            weight = max(0.0, min(1.0, cell.get("weight", 0.5)))
            fill = _blend(TK.PANEL, TK.UP, 0.15 + 0.85 * weight)
            out.append(f'<rect x="{cx + 1:.1f}" y="{cy + 1:.1f}"'
                       f' width="{cw - 2:.1f}" height="{ch - 2:.1f}" fill="{fill}"'
                       f'><title>{_esc(row)} {_esc(col)}: {cell["count"]}</title>'
                       "</rect>")
            # One ink for every figure in the grid. The count used to flip to the
            # ground colour on the darkest fills, which read as two kinds of number
            # rather than one scale; the density is already carried by the fill.
            out.append(_text(cx + cw / 2, cy + ch / 2 + 3.5, cell["count"], 9.5,
                             TK.TEXT, "middle", MONO, "600"))
            if cell.get("flagged"):
                out.append(f'<path d="M{cx + cw - 9:.1f},{cy + 1:.1f}'
                           f' h8 v8 z" fill="{TK.FLAG}">'
                           f"<title>{_esc(flag_note)}</title></path>")
    out.append("</svg>")
    return "".join(out)


# --- 6. dumbbell ----------------------------------------------------------
def dumbbell(rows: Sequence[dict], width: int = 900, height: int = 400,
             domain: tuple[float, float] = None,
             tick_fmt: Callable[[float], str] = None) -> str:
    """Original-to-current pairs. Each row: {label, start, end, note?}.

    Start is an open circle, end a filled one, the connector carries direction:
    later (a slip) in the down colour, earlier in the up colour. The signed move
    is printed at the right, so the geometry is never the only signal.
    """
    tick_fmt = tick_fmt or (lambda v: _fmt(v, 0))
    pad_l, pad_r, pad_t = 190, 96, 24
    usable = [r for r in rows if r.get("start") is not None
              and r.get("end") is not None]
    if not usable:
        return ""
    values = [r["start"] for r in usable] + [r["end"] for r in usable]
    dom = domain or _domain(values, pad=0.05)
    x = _scale(dom, (pad_l, width - pad_r))
    n = len(usable)
    row_h = (height - pad_t - 8) / n

    out = [_svg_open(width, height, "date slippage")]
    for frac in (0.0, 0.5, 1.0):
        gx = dom[0] + (dom[1] - dom[0]) * frac
        out.append(f'<line x1="{x(gx):.1f}" y1="{pad_t - 6}" x2="{x(gx):.1f}"'
                   f' y2="{height - 6}" stroke="{TK.RULE}"/>')
        out.append(_text(x(gx), pad_t - 12, tick_fmt(gx), 9, TK.MUTED, "middle",
                         MONO))
    for i, r in enumerate(usable):
        cy = pad_t + row_h * i + row_h / 2
        moved = r["end"] - r["start"]
        colour = TK.DOWN if moved > 0 else TK.UP if moved < 0 else TK.MUTED
        out.append(_text(pad_l - 10, cy + 3.5, r["label"], 10, TK.TEXT, "end"))
        x0, x1 = x(r["start"]), x(r["end"])
        out.append(f'<line x1="{x0:.1f}" y1="{cy:.1f}" x2="{x1:.1f}" y2="{cy:.1f}"'
                   f' stroke="{colour}" stroke-width="2"/>')
        out.append(f'<circle cx="{x0:.1f}" cy="{cy:.1f}" r="3.4" fill="{TK.GROUND}"'
                   f' stroke="{TK.MUTED}" stroke-width="1.4"/>')
        out.append(f'<circle cx="{x1:.1f}" cy="{cy:.1f}" r="3.6" fill="{colour}"/>')
        sign = "+" if moved > 0 else MINUS if moved < 0 else ""
        out.append(_text(width - pad_r + 12, cy + 3.5,
                         f"{sign}{abs(moved):.0f}d", 9.5, colour, "start", MONO,
                         "600"))
    out.append("</svg>")
    return "".join(out)



# Mechanism colours, all from the tokens. Red is left out: on this chart it would read as
# a warning about a drug rather than as a name for its mechanism.
BR_PALETTE = (TK.UP, TK.FLAG, TK.PURPLE_BOOK, TK.ORANGE_BOOK, TK.TEXT, TK.MUTED)


def benefit_risk(points: Sequence[dict], width: int = 760, height: int = 440,
                 x_label: str = "benefit against comparator",
                 highlight: str | None = None) -> str:
    """One point per drug: benefit across, tolerability up, so top right is best.

    Each point: {name, ticker, x, y (or None), group, tip}. x is the benefit over the
    comparator in the measure's own units, oriented so right is always better; y is the
    tolerability gap in percentage points, oriented so up means fewer people stopping for
    side effects than on control. A drug with no tolerability figure sits on a strip under
    the plot rather than being guessed onto it. Colour marks the ``group`` (mechanism),
    with a legend; the quadrants are named in words, so colour is never the only signal.
    """
    usable = [p for p in points if p.get("x") is not None]
    if not usable:
        return ""
    groups = []
    for p in usable:
        g = p.get("group") or "mechanism not known"
        if g not in groups:
            groups.append(g)
    shown = groups[:len(BR_PALETTE) - 1]
    colour = {g: BR_PALETTE[i] for i, g in enumerate(shown)}
    other = TK.MUTED

    pad_l, pad_r, pad_t = 54, 24, 22
    legend_h = 18 * ((min(len(groups), len(shown) + 1) + 1) // 2) + 8
    strip_h = 34 if any(p.get("y") is None for p in usable) else 0
    plot_b = height - 40 - strip_h - legend_h
    xs = [p["x"] for p in usable] + [0.0]
    ys = [p["y"] for p in usable if p.get("y") is not None] + [0.0]
    xd = _domain(xs, pad=0.12)
    yd = _domain(ys, pad=0.18)
    x = _scale(xd, (pad_l, width - pad_r))
    y = _scale((yd[1], yd[0]), (pad_t, plot_b))
    out = [_svg_open(width, height, "benefit against tolerability, one point per drug")]
    # Quadrant names, faint, in the corners.
    for tx, ty, anchor, text in (
            (width - pad_r - 4, pad_t + 12, "end", "more benefit, easier to tolerate"),
            (width - pad_r - 4, plot_b - 6, "end", "more benefit, harder to tolerate"),
            (pad_l + 4, pad_t + 12, "start", "less benefit, easier to tolerate"),
            (pad_l + 4, plot_b - 6, "start", "less benefit, harder to tolerate")):
        out.append(_text(tx, ty, text, 9.5, TK.MUTED, anchor))
    # Zero lines: no difference from the comparator, the same dropouts as control.
    out.append(f'<line x1="{x(0):.1f}" y1="{pad_t}" x2="{x(0):.1f}" y2="{plot_b}"'
               f' stroke="{TK.RULE_STRONG}" stroke-dasharray="3 3"/>')
    if yd[0] <= 0 <= yd[1]:
        out.append(f'<line x1="{pad_l}" y1="{y(0):.1f}" x2="{width - pad_r}" y2="{y(0):.1f}"'
                   f' stroke="{TK.RULE_STRONG}" stroke-dasharray="3 3"/>')
    out.append(f'<rect x="{pad_l}" y="{pad_t}" width="{width - pad_l - pad_r}"'
               f' height="{plot_b - pad_t}" fill="none" stroke="{TK.RULE}"/>')
    out.append(_text((pad_l + width - pad_r) / 2, plot_b + 26, x_label + "  →  better",
                     10, TK.MUTED, "middle"))
    out.append(f'<text x="14" y="{(pad_t + plot_b) / 2:.1f}" font-size="10" fill="{TK.MUTED}"'
               f' text-anchor="middle" transform="rotate(-90 14 {(pad_t + plot_b) / 2:.1f})">'
               f'easier to tolerate  →</text>')
    for v in (xd[0], (xd[0] + xd[1]) / 2, xd[1]):
        out.append(_text(x(v), plot_b + 12, _fmt(v, 1), 9, TK.MUTED, "middle", MONO))
    placed: list = []
    def put(label, px_, py_):
        w = len(label) * 6.2
        for dy in (0, -12, 12, -24, 24):
            for side in (1, -1):
                lx = px_ + 7 if side == 1 else px_ - 7 - w
                box = (lx, py_ + dy - 9, lx + w, py_ + dy + 3)
                if all(box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]
                       for b in placed):
                    placed.append(box)
                    return lx, py_ + dy
        return px_ + 7, py_
    strip_y = plot_b + 44
    if strip_h:
        out.append(_text(pad_l, strip_y - 12, "no tolerability figure posted:", 9,
                         TK.MUTED, "start"))
    for p in sorted(usable, key=lambda p: -(p["x"])):
        fill = colour.get(p.get("group") or "mechanism not known", other)
        px_ = x(p["x"])
        py_ = y(p["y"]) if p.get("y") is not None else strip_y
        tip = f"<title>{_esc(p.get('tip') or p['name'])}</title>"
        mine = highlight and p.get("ticker") == highlight
        r = 5.5 if mine else 4.5
        if p.get("y") is None:
            out.append(f'<rect x="{px_ - 3.5:.1f}" y="{py_ - 3.5:.1f}" width="7" height="7"'
                       f' fill="none" stroke="{fill}" stroke-width="1.6">{tip}</rect>')
        else:
            out.append(f'<circle cx="{px_:.1f}" cy="{py_:.1f}" r="{r}" fill="{fill}"'
                       f' stroke="{TK.GROUND}" stroke-width="1">{tip}</circle>')
        lx, ly = put(p["name"], px_, py_)
        out.append(_text(lx, ly + 3, p["name"], 10, TK.FLAG if mine else TK.TEXT, "start",
                         weight="700" if mine else "400"))
    # Legend, two columns.
    ly0 = height - legend_h + 6
    items = [(g, colour[g]) for g in shown] + (
        [("other mechanisms", other)] if len(groups) > len(shown) else [])
    for i, (g, c) in enumerate(items):
        lx = pad_l + (i % 2) * (width - pad_l) / 2
        ly = ly0 + (i // 2) * 18
        out.append(f'<circle cx="{lx + 4:.1f}" cy="{ly:.1f}" r="4" fill="{c}"/>')
        out.append(_text(lx + 12, ly + 3.5, _short_label(g, 58), 9.5, TK.TEXT, "start"))
    out.append("</svg>")
    return "".join(out)


def score_map(points: Sequence[dict], width: int = 760, height: int = 500,
              highlight: str | None = None, max_labels: int = 10,
              x_caption: str = "efficacy score") -> str:
    """Every scored drug on two axes from 0 to 100: efficacy across, safety and
    tolerability up, so top right is where a drug wants to be.

    Each point: {name, ticker, x, y, evidence (0 to 100, or None), stage, boxed, rank,
    tip, nosize, id}. A point with an ``id`` is drawn as a hit area: its bubble and
    label carry ``data-drug``, which the page's click listener reads. Bubble size is the
    weight of evidence, so a position resting on one small trial looks small, and each
    bubble carries its rank in the table, so the two read together without a label. The
    focal company's drugs (``highlight`` ticker) are drawn in the accent with a gap
    ringed round each, so two that overlap stay two. The
    top five by rank are labelled first, then the focal company's drugs, then peers best
    first as far as there is room; a label that cannot sit beside its bubble is drawn in
    free space with a thin leader line to it, or left off. Stage is the fill: solid for a
    marketed drug, half for Phase 3, hollow earlier, so colour is never the only signal.
    An amber ring marks an FDA boxed warning; a dotted outline and a dagger mark a drug
    whose size of effect could not be compared with its peers (``nosize``).
    """
    def draw(p, px_, py_, r, mine):
        colour = TK.UP if mine else TK.MUTED
        stage = p.get("stage") or ""
        if stage == "Marketed":
            fill, opacity = colour, "0.9"
        elif "Phase 3" in stage or "Phase 2/3" in stage or stage.startswith("Marketed"):
            fill, opacity = colour, "0.45"
        else:
            fill, opacity = "none", "1"
        tip = f"<title>{_esc(p.get('tip') or p['name'])}</title>"
        out = []
        # A point with an id is a hit area: grouped under data-drug, with a ring the page's
        # stylesheet shows on hover and focus (theme.py, the drug card block).
        if p.get("id") is not None:
            out.append(f'<g class="sc-pt" data-drug="{_esc(str(p["id"]))}" tabindex="0"'
                       f' role="button" aria-label="{_esc(p["name"])}: open its card">')
            out.append(f'<circle class="sc-ring" cx="{px_:.1f}" cy="{py_:.1f}"'
                       f' r="{r + 4:.1f}" fill="none" stroke="{TK.TEXT}"'
                       f' stroke-width="1.4" opacity="0"/>')
        if p.get("boxed"):
            out.append(f'<circle cx="{px_:.1f}" cy="{py_:.1f}" r="{r + 3:.1f}" fill="none"'
                       f' stroke="{TK.FLAG}" stroke-width="1" stroke-dasharray="2 2"/>')
        if mine:
            out.append(f'<circle cx="{px_:.1f}" cy="{py_:.1f}" r="{r + 1.6:.1f}" fill="none"'
                       f' stroke="{TK.GROUND}" stroke-width="2.4"/>')
        dots = ' stroke-dasharray="1.5 2"' if p.get("nosize") else ""
        out.append(f'<circle cx="{px_:.1f}" cy="{py_:.1f}" r="{r:.1f}" fill="{fill}"'
                   f' fill-opacity="{opacity}" stroke="{colour}" stroke-width="1.4"{dots}>'
                   f'{tip}</circle>')
        if p.get("rank") is not None:
            out.append(_bubble_rank(p["rank"], px_, py_, opacity, mine))
        if p.get("id") is not None:
            out.append("</g>")
        return out

    keys = [
        ("marketed", lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="4" fill="{TK.MUTED}"'
                                    f' fill-opacity="0.9" stroke="{TK.MUTED}"/>'),
        ("Phase 3", lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="4" fill="{TK.MUTED}"'
                                   f' fill-opacity="0.45" stroke="{TK.MUTED}"/>'),
        ("Phase 2", lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="4" fill="none"'
                                   f' stroke="{TK.MUTED}" stroke-width="1.4"/>'),
        ("boxed warning", lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="5" fill="none"'
                                         f' stroke="{TK.FLAG}" stroke-dasharray="2 2"/>'),
        ("bigger: more evidence", _key_bigger)]
    if any(p.get("nosize") for p in points
           if p.get("x") is not None and p.get("y") is not None):
        keys.append(("† size not compared",
                     lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="4"'
                                    f' fill="none" stroke="{TK.MUTED}"'
                                    f' stroke-width="1.4"'
                                    f' stroke-dasharray="1.5 2"/>'))
    return _bubble_map(
        points, width, height, highlight=highlight, max_labels=max_labels,
        label=("efficacy score against safety and tolerability score, "
               "one bubble per drug, sized by weight of evidence"),
        corners=("stronger and safer", "stronger, harder to tolerate",
                 "weaker, easier to tolerate", "weaker and harder to tolerate"),
        x_title=f"{x_caption}  →  better",
        y_title="safety and tolerability score  →  better",
        draw=draw, keys=keys,
        label_of=lambda p: p["name"] + (" †" if p.get("nosize") else ""),
        reach=lambda p, r: r + (3 if p.get("boxed") else 0),
        label_attr=lambda p: (f' class="sc-label" data-drug="{_esc(str(p["id"]))}"'
                              if p.get("id") is not None else ""))


def _bubble_rank(rank, px_: float, py_: float, opacity: str, mine: bool) -> str:
    """The rank printed inside a bubble: ground on a solid fill, text on a light one."""
    ink = TK.GROUND if opacity == "0.9" else TK.TEXT
    return (f'<text x="{px_:.1f}" y="{py_ + 3:.1f}" font-size="8"'
            f' fill="{ink}" text-anchor="middle" font-family="{MONO}"'
            f' font-weight="{"700" if mine else "400"}"'
            f' pointer-events="none">{int(rank)}</text>')


def _key_bigger(cx, ky) -> str:
    """The key's size glyph: a small circle beside a larger one."""
    return (f'<circle cx="{cx - 3}" cy="{ky - 2}" r="2.5"'
            f' fill="none" stroke="{TK.MUTED}"/>'
            f'<circle cx="{cx + 5}" cy="{ky - 4}" r="5"'
            f' fill="none" stroke="{TK.MUTED}"/>')


def _bubble_map(points: Sequence[dict], width: int, height: int, *, highlight, max_labels,
                label: str, corners: tuple, x_title: str, y_title: str,
                draw: Callable, keys: list, label_of: Callable, reach: Callable,
                label_attr: Callable = None, leader_attr: str = "") -> str:
    """The drawing ``score_map`` and ``company_map`` share: two scores from 0 to 100,
    the better quarter tinted, a bubble per point sized by ``evidence`` (radius 6 to 15),
    the highlighted company's bubbles last so they sit on top, labels placed beside
    their bubbles or out in free space with a leader, and a one-line key.

    ``corners`` are the captions top right, bottom right, top left and bottom left.
    ``draw(p, px, py, r, mine)`` returns the marks of one bubble; ``keys`` is a list of
    ``(label, draw(cx, ky))``; ``label_of(p)`` is a bubble's label and ``reach(p, r)``
    how far it must clear the centre. ``label_attr(p)`` adds attributes to a label's
    text and ``leader_attr`` to every leader line. ``max_labels`` counts the peers
    labelled beyond the top five by rank and the highlighted company.
    """
    usable = [p for p in points if p.get("x") is not None and p.get("y") is not None]
    if not usable:
        return ""
    # The corner captions sit in the margins, above the plot and on the axis title's row,
    # so a drug scored 0 or 100 never lands on one.
    pad_l, pad_r, pad_t, pad_b = 46, 18, 24, 58
    plot_r, plot_b = width - pad_r, height - pad_b
    # The scales run a little past 0 and 100, so a bubble at either end is drawn whole.
    x = _scale((-6.0, 106.0), (pad_l, plot_r))
    y = _scale((106.0, -6.0), (pad_t, plot_b))
    out = [_svg_open(width, height, label)]
    # The better half on each axis, tinted once where both meet.
    out.append(f'<rect x="{x(50):.1f}" y="{y(100):.1f}" width="{x(100) - x(50):.1f}"'
               f' height="{y(50) - y(100):.1f}" fill="{TK.PANEL}"/>')
    for v in (0, 25, 50, 75, 100):
        strong = v == 50
        out.append(f'<line x1="{x(v):.1f}" y1="{y(100):.1f}" x2="{x(v):.1f}" y2="{y(0):.1f}"'
                   f' stroke="{TK.RULE_STRONG if strong else TK.RULE}"'
                   + (' stroke-dasharray="3 3"' if strong else "") + "/>")
        out.append(f'<line x1="{x(0):.1f}" y1="{y(v):.1f}" x2="{x(100):.1f}" y2="{y(v):.1f}"'
                   f' stroke="{TK.RULE_STRONG if strong else TK.RULE}"'
                   + (' stroke-dasharray="3 3"' if strong else "") + "/>")
        if v not in (0, 100):
            out.append(_text(x(v), plot_b + 13, str(v), 9, TK.MUTED, "middle", MONO))
        out.append(_text(pad_l - 6, y(v) + 3, str(v), 9, TK.MUTED, "end", MONO))
    placed: list = []
    for tx, ty, anchor_, text in (
            (x(100), pad_t - 8, "end", corners[0]),
            (x(100), plot_b + 28, "end", corners[1]),
            (x(0), pad_t - 8, "start", corners[2]),
            (x(0), plot_b + 28, "start", corners[3])):
        out.append(_text(tx, ty, text, 9.5, TK.MUTED, anchor_))
        w = len(text) * 5.4
        left_ = tx - w if anchor_ == "end" else tx
        placed.append((left_, ty - 9, left_ + w, ty + 3))
    out.append(_text(x(0), plot_b + 13, "0", 9, TK.MUTED, "middle", MONO))
    out.append(_text(x(100), plot_b + 13, "100", 9, TK.MUTED, "middle", MONO))
    out.append(_text((pad_l + plot_r) / 2, plot_b + 28, x_title, 10,
                     TK.MUTED, "middle"))
    mid_y = (pad_t + plot_b) / 2
    out.append(f'<text x="12" y="{mid_y:.1f}" font-size="10" fill="{TK.MUTED}"'
               f' text-anchor="middle" font-family="{UI}"'
               f' transform="rotate(-90 12 {mid_y:.1f})">{_esc(y_title)}</text>')

    def radius(p):
        ev = p.get("evidence")
        return 6.0 + 9.0 * ((ev if ev is not None else 0.0) / 100.0)

    def mine(p):
        return bool(highlight) and p.get("ticker") == highlight

    def free(box):
        return all(box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]
                   for b in placed)

    def put(label, px_, py_, r):
        """Where a label goes: beside its bubble where there is room, else further out in
        free space; (x, y, far) or None. The text is drawn on a baseline 3 below the spot,
        so its glyphs run from about 5 above the spot to 6 below; the box is that, plus a
        pixel."""
        w = len(label) * 5.9
        for gap, dys in ((4, (0,)), (4, (-12, 12)), (14, (-18, 18, -30, 30, 0)),
                         (30, (-24, 24, -42, 42, 0, -60, 60))):
            for dy in dys:
                for side in (1, -1):
                    lx = px_ + r + gap if side == 1 else px_ - r - gap - w
                    if lx < pad_l or lx + w > plot_r or py_ + dy - 6 < pad_t \
                            or py_ + dy + 7 > plot_b:
                        continue
                    box = (lx, py_ + dy - 6, lx + w, py_ + dy + 7)
                    if free(box):
                        placed.append(box)
                        return lx, py_ + dy, (gap > 4 or abs(dy) > r)
        return None

    # Large bubbles first, so a small one is never hidden under a large one; the focal
    # company last, on top.
    order = sorted(usable, key=lambda p: (mine(p), -radius(p)))
    for p in order:
        px_, py_, r = x(p["x"]), y(p["y"]), radius(p)
        out.extend(draw(p, px_, py_, r, mine(p)))
        placed.append((px_ - r, py_ - r, px_ + r, py_ + r))
    # Labels: the top five by rank, then the focal company's drugs, then peers best first
    # while room lasts.
    ranked = sorted(usable, key=lambda p: ((p.get("rank") or 999) > 5, not mine(p),
                                           p.get("rank") or 999))
    peers_labelled = 0
    for p in ranked:
        top = (p.get("rank") or 999) <= 5
        if not mine(p) and not top and peers_labelled >= max_labels:
            continue
        # A label clears any ring drawn round the bubble as well as the bubble.
        reach_ = reach(p, radius(p))
        name = label_of(p)
        px_, py_ = x(p["x"]), y(p["y"])
        spot = put(name, px_, py_, reach_)
        if spot is None:
            continue
        if not mine(p) and not top:
            peers_labelled += 1
        lx, ly, far = spot
        if far:
            # A thin leader from the bubble's edge to the label's near end.
            tx_ = lx if lx > px_ else lx + len(name) * 5.9
            dx, dy = tx_ - px_, ly - py_
            dist = math.hypot(dx, dy) or 1.0
            out.append(f'<line{leader_attr} x1="{px_ + dx / dist * reach_:.1f}"'
                       f' y1="{py_ + dy / dist * reach_:.1f}" x2="{tx_:.1f}" y2="{ly:.1f}"'
                       f' stroke="{TK.MUTED}" stroke-width="0.6"/>')
        out.append(_text(lx, ly + 3, name, 10,
                         TK.TEXT if mine(p) else TK.MUTED, "start",
                         weight="700" if mine(p) else "400",
                         extra=label_attr(p) if label_attr else ""))
    # Key, one line.
    ky = height - 10
    kx = pad_l
    for key_label, draw_key in keys:
        out.append(draw_key(kx + 5, ky))
        lead = 22 if key_label.startswith("bigger") else 14
        out.append(_text(kx + lead, ky, key_label, 9.5, TK.MUTED, "start"))
        kx += lead + len(key_label) * 5.4 + 16
    if highlight:
        out.append(f'<circle cx="{kx + 5}" cy="{ky - 3}" r="4" fill="{TK.UP}"'
                   f' stroke="{TK.UP}"/>')
        out.append(_text(kx + 14, ky, highlight, 9.5, TK.TEXT, "start", weight="700"))
    out.append("</svg>")
    return "".join(out)


def company_map(points: Sequence[dict], width: int = 760, height: int = 480,
                open_ticker: str | None = None, max_labels: int | None = None) -> str:
    """The company scorecard's chart (design company-scorecard.md 3.1): one bubble per
    company of a cohort, company score across and value score up, so top right is a
    stronger business at lower multiples than its cohort.

    Each point: {ticker, x, y, size (0 to 100: market cap against the cohort's largest),
    rank, complete, tip, aria}. The open company is drawn in the accent with a gap ring,
    every other company muted; a bubble is solid when every business pillar is scored and
    hollow when one is missing, and carries its rank in the table. Each bubble is a
    ``<g class="cm-pt">`` with ``data-ticker`` and a hidden ``cm-ring`` the frame shows
    for a company open in the panel or picked for Compare, so the frame binds clicks and
    never rebuilds the drawing. ``max_labels`` is the most labels drawn: every company
    in a cohort of 20 or fewer, else 12 (the top five, the open company, then peers best
    first while room lasts). No trend line and no error bars: a rank range is not a
    score interval.
    """
    usable = [p for p in points if p.get("x") is not None and p.get("y") is not None]
    if not usable:
        return ""
    if max_labels is None:
        max_labels = len(usable) if len(usable) <= 20 else 12
    fixed = sum(1 for p in usable if p.get("ticker") == open_ticker
                or (p.get("rank") or 999) <= 5)
    peer_cap = max(0, max_labels - fixed)
    shaped = [{**p, "name": p.get("ticker") or "", "evidence": p.get("size")} for p in usable]

    def draw(p, px_, py_, r, mine):
        colour = TK.UP if mine else TK.MUTED
        fill, opacity = (colour, "0.9") if p.get("complete") else ("none", "1")
        ticker = _esc(p.get("ticker") or "")
        aria = _esc(p.get("aria") or p.get("ticker") or "")
        out = [f'<g class="cm-pt" data-ticker="{ticker}" tabindex="0" role="button"'
               f' aria-label="{aria}">',
               f'<circle class="cm-ring" cx="{px_:.1f}" cy="{py_:.1f}" r="{r + 4:.1f}"'
               f' fill="none" stroke="{TK.TEXT}" stroke-width="1.4" opacity="0"/>']
        if mine:
            out.append(f'<circle cx="{px_:.1f}" cy="{py_:.1f}" r="{r + 1.6:.1f}" fill="none"'
                       f' stroke="{TK.GROUND}" stroke-width="2.4"/>')
        out.append(f'<circle class="cm-dot" cx="{px_:.1f}" cy="{py_:.1f}" r="{r:.1f}"'
                   f' fill="{fill}" fill-opacity="{opacity}" stroke="{colour}"'
                   f' stroke-width="1.4"><title>{_esc(p.get("tip") or p["name"])}</title>'
                   f'</circle>')
        if p.get("rank") is not None:
            out.append(_bubble_rank(p["rank"], px_, py_, opacity, mine)
                       .replace("<text ", '<text class="cm-rank" ', 1))
        out.append("</g>")
        return out

    keys = [
        ("every pillar scored", lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="4"'
                                               f' fill="{TK.MUTED}" fill-opacity="0.9"'
                                               f' stroke="{TK.MUTED}"/>'),
        ("some pillars missing", lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="4"'
                                                f' fill="none" stroke="{TK.MUTED}"'
                                                f' stroke-width="1.4"/>'),
        ("bigger: larger market cap", _key_bigger)]
    return _bubble_map(
        shaped, width, height, highlight=open_ticker, max_labels=peer_cap,
        label=("company score against value score, one bubble per company, "
               "sized by market cap"),
        corners=("stronger, lower multiples", "stronger, higher multiples",
                 "weaker, lower multiples", "weaker, higher multiples"),
        x_title="company score  →  stronger",
        y_title="value score  →  lower multiples",
        draw=draw, keys=keys, label_of=lambda p: p["name"],
        # The label clears the ring the frame draws for an open or picked company.
        reach=lambda p, r: r + 5,
        label_attr=lambda p: f' class="cm-label" data-ticker="{_esc(p["name"])}"',
        leader_attr=' class="cm-leader"')


def area_map(points: Sequence[dict], width: int = 720, height: int = 480,
             highlight: str | None = None) -> str:
    """A disease area's scorecard chart: one bubble per company present, its value today
    score across and its pipeline score up, so top right holds the most value now and
    the most to come.

    Each point: {ticker, x, y, size (the clinical quality score, or None), rank,
    complete, tip}. Bubble size is clinical quality, the smallest where no drug is
    scored; a bubble is solid when all four pillars are scored and hollow when one is
    missing, and carries its rank in the table. The highlighted company is drawn in the
    accent with a gap ring. Every bubble is labelled with its ticker.
    """
    usable = [p for p in points if p.get("x") is not None and p.get("y") is not None]
    if not usable:
        return ""
    shaped = [{**p, "name": p.get("ticker") or "", "evidence": p.get("size")} for p in usable]

    def draw(p, px_, py_, r, mine):
        colour = TK.UP if mine else TK.MUTED
        fill, opacity = (colour, "0.9") if p.get("complete") else ("none", "1")
        out = []
        if mine:
            out.append(f'<circle cx="{px_:.1f}" cy="{py_:.1f}" r="{r + 1.6:.1f}" fill="none"'
                       f' stroke="{TK.GROUND}" stroke-width="2.4"/>')
        out.append(f'<circle cx="{px_:.1f}" cy="{py_:.1f}" r="{r:.1f}" fill="{fill}"'
                   f' fill-opacity="{opacity}" stroke="{colour}" stroke-width="1.4">'
                   f'<title>{_esc(p.get("tip") or p["name"])}</title></circle>')
        if p.get("rank") is not None:
            out.append(_bubble_rank(p["rank"], px_, py_, opacity, mine))
        return out

    keys = [
        ("all four pillars scored", lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="4"'
                                                   f' fill="{TK.MUTED}" fill-opacity="0.9"'
                                                   f' stroke="{TK.MUTED}"/>'),
        ("a pillar missing", lambda cx, ky: f'<circle cx="{cx}" cy="{ky - 3}" r="4"'
                                            f' fill="none" stroke="{TK.MUTED}"'
                                            f' stroke-width="1.4"/>'),
        ("bigger: higher clinical quality", _key_bigger)]
    return _bubble_map(
        shaped, width, height, highlight=highlight, max_labels=len(shaped),
        label=("value today score against pipeline score, one bubble per company, "
               "sized by clinical quality"),
        corners=("more value today, deeper pipeline", "more value today, thinner pipeline",
                 "less value today, deeper pipeline", "less value today, thinner pipeline"),
        x_title="value today score  →  more",
        y_title="pipeline score  →  deeper",
        draw=draw, keys=keys, label_of=lambda p: p["name"], reach=lambda p, r: r + 2)


def _short_label(text: str, limit: int) -> str:
    text = text or ""
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def against_reference(rows: Sequence[dict], width: int = 900, height: int = None,
                      value_fmt: Callable[[float], str] = None,
                      delta_fmt: Callable[[float], str] = None,
                      label_width: int = 230, ref_label: str = "placebo",
                      drug_colour: str = None) -> str:
    """Each row a drug's value beside its own reference, on one shared axis.

    Each row: {label, value, reference?, group?}. The reference (a placebo arm, or a
    placebo rate) is an open circle and the value a filled one; the difference is printed
    at the right. Neither direction is coloured good or bad: a fall is the goal for body
    weight and a harm for bone density, and the chart does not know which it is showing.
    Rows sharing a ``group`` are banded together, so one trial's arms read as one block.
    """
    value_fmt = value_fmt or (lambda v: _fmt(v, 1))
    delta_fmt = delta_fmt or (lambda v: ("+" if v > 0 else MINUS if v < 0 else "")
                              + _fmt(abs(v), 1))
    usable = [r for r in rows if r.get("value") is not None]
    if not usable:
        return ""
    colour = drug_colour or TK.UP
    row_h = 20
    pad_t, pad_r = 26, 84
    height = height or int(pad_t + row_h * len(usable) + 12)
    values = [r["value"] for r in usable] + [r["reference"] for r in usable
                                             if r.get("reference") is not None]
    dom = _domain(values, zero=True, pad=0.06)
    x = _scale(dom, (label_width, width - pad_r))
    out = [_svg_open(width, height, "values against a reference")]
    for frac in (0.0, 0.5, 1.0):
        gx = dom[0] + (dom[1] - dom[0]) * frac
        out.append(f'<line x1="{x(gx):.1f}" y1="{pad_t - 6}" x2="{x(gx):.1f}"'
                   f' y2="{height - 6}" stroke="{TK.RULE}"/>')
        out.append(_text(x(gx), pad_t - 12, value_fmt(gx), 9, TK.MUTED, "middle", MONO))
    if dom[0] < 0 < dom[1]:
        out.append(f'<line x1="{x(0):.1f}" y1="{pad_t - 6}" x2="{x(0):.1f}"'
                   f' y2="{height - 6}" stroke="{TK.MUTED}" stroke-dasharray="2 3"/>')
    last_group = object()
    for i, r in enumerate(usable):
        cy = pad_t + row_h * i + row_h / 2
        if r.get("group") != last_group and i:
            out.append(f'<line x1="8" y1="{cy - row_h / 2:.1f}" x2="{width - 8}"'
                       f' y2="{cy - row_h / 2:.1f}" stroke="{TK.RULE}"/>')
        last_group = r.get("group")
        out.append(_text(label_width - 10, cy + 3.5, r["label"], 10, TK.TEXT, "end"))
        xv = x(r["value"])
        if r.get("reference") is not None:
            xr = x(r["reference"])
            out.append(f'<line x1="{xr:.1f}" y1="{cy:.1f}" x2="{xv:.1f}" y2="{cy:.1f}"'
                       f' stroke="{TK.MUTED}" stroke-width="1.5"/>')
            out.append(f'<circle cx="{xr:.1f}" cy="{cy:.1f}" r="3.4" fill="{TK.GROUND}"'
                       f' stroke="{TK.MUTED}" stroke-width="1.4"><title>{_esc(ref_label)}'
                       f' {_esc(value_fmt(r["reference"]))}</title></circle>')
            out.append(_text(width - pad_r + 10, cy + 3.5,
                             delta_fmt(r["value"] - r["reference"]), 9.5, TK.TEXT,
                             "start", MONO, "600"))
        out.append(f'<circle cx="{xv:.1f}" cy="{cy:.1f}" r="3.8" fill="{colour}">'
                   f'<title>{_esc(r["label"])} {_esc(value_fmt(r["value"]))}</title></circle>')
    out.append("</svg>")
    return "".join(out)


def tornado(rows: Sequence[dict], width: int = 520, height: int = 160,
            centre: float = 0.0, value_fmt: Callable[[float], str] = None,
            label_width: int = 150) -> str:
    """Spans either side of a reference, ranked. Each row: {label, low, high}.

    What an analyst is actually asked, which is not "how do two variables cross" but
    "what would have to be wrong for this to be wrong". Each bar runs from the downside
    to the upside through a marked centre, so an asymmetric lever looks asymmetric: a
    discount rate helps more falling than it hurts rising, and that shows as a longer
    right arm rather than as two numbers to compare in your head.

    Colour is by side rather than by direction, because both ends of every row are real.
    """
    value_fmt = value_fmt or (lambda v: _fmt(v, 0))
    usable = [r for r in rows if r.get("low") is not None and r.get("high") is not None]
    if not usable:
        return ""
    pad_r, pad_t = 96, 22
    span = [r["low"] for r in usable] + [r["high"] for r in usable] + [centre]
    dom = _domain(span, pad=0.12)
    x = _scale(dom, (label_width, width - pad_r))
    n = len(usable)
    row_h = (height - pad_t - 8) / n
    cx = x(centre)

    out = [_svg_open(width, height, "tornado chart")]
    out.append(f'<line x1="{cx:.1f}" y1="{pad_t - 8}" x2="{cx:.1f}"'
               f' y2="{height - 6}" stroke="{TK.RULE}"/>')
    out.append(_text(cx, pad_t - 12, value_fmt(centre), 9, TK.MUTED, "middle", MONO))
    for i, r in enumerate(usable):
        cy = pad_t + row_h * i + row_h / 2
        bar = max(6.0, row_h * 0.42)
        out.append(_text(label_width - 10, cy + 3.5, r["label"], 10, TK.TEXT, "end"))
        for value, colour in ((r["low"], TK.DOWN), (r["high"], TK.UP)):
            x0, x1 = sorted((cx, x(value)))
            out.append(f'<rect x="{x0:.1f}" y="{cy - bar / 2:.1f}"'
                       f' width="{max(x1 - x0, 1):.1f}" height="{bar:.1f}"'
                       f' fill="{colour}" opacity="0.82"/>')
        out.append(_text(width - pad_r + 10, cy + 3.5,
                         f"{value_fmt(r['low'])} / {value_fmt(r['high'])}",
                         9.5, TK.MUTED, "start", MONO))
    out.append("</svg>")
    return "".join(out)


def football_field(rows: Sequence[dict], width: int = 760, height: int = 220,
                   marker: Optional[float] = None, marker_label: str = "price",
                   value_fmt: Callable[[float], str] = None,
                   label_width: int = 250) -> str:
    """Ranges of value from different lenses, on one axis, against the price.

    Each row: {label, low, high, mid?, emphasis?}. A bar runs low to high with a tick at
    the mid, so a lens that is a range reads as one and its central figure is still
    visible. The price is one rule down the whole chart, since every lens is read against
    it and it is not one of them. The row carrying ``emphasis`` is the model's own and is
    drawn in the measured-series colour; the rest are muted, because they are checks.
    """
    value_fmt = value_fmt or (lambda v: _fmt(v, 0))
    usable = [r for r in rows if r.get("low") is not None and r.get("high") is not None]
    if not usable:
        return ""
    pad_r, pad_t = 110, 24
    span = [r["low"] for r in usable] + [r["high"] for r in usable]
    if marker is not None:
        span.append(marker)
    dom = _domain(span, pad=0.08)
    x = _scale(dom, (label_width, width - pad_r))
    n = len(usable)
    row_h = (height - pad_t - 8) / n

    out = [_svg_open(width, height, "football field chart")]
    for i, r in enumerate(usable):
        cy = pad_t + row_h * i + row_h / 2
        bar = max(6.0, row_h * 0.46)
        lo, hi = sorted((r["low"], r["high"]))
        colour = TK.UP if r.get("emphasis") else TK.MUTED
        out.append(_text(label_width - 10, cy + 3.5, r["label"], 10, TK.TEXT, "end"))
        out.append(f'<rect x="{x(lo):.1f}" y="{cy - bar / 2:.1f}"'
                   f' width="{max(x(hi) - x(lo), 2):.1f}" height="{bar:.1f}"'
                   f' fill="{colour}" opacity="0.55"/>')
        if r.get("mid") is not None:
            mx = x(r["mid"])
            out.append(f'<line x1="{mx:.1f}" y1="{cy - bar / 2 - 2:.1f}" x2="{mx:.1f}"'
                       f' y2="{cy + bar / 2 + 2:.1f}" stroke="{TK.TEXT}" stroke-width="2"/>')
        out.append(_text(width - pad_r + 10, cy + 3.5,
                         f"{value_fmt(lo)} to {value_fmt(hi)}", 9.5, TK.MUTED, "start", MONO))
    if marker is not None:
        mx = x(marker)
        out.append(f'<line x1="{mx:.1f}" y1="{pad_t - 8}" x2="{mx:.1f}" y2="{height - 6}"'
                   f' stroke="{TK.FLAG}" stroke-dasharray="4 3"/>')
        out.append(_text(mx, pad_t - 12, f"{marker_label} {value_fmt(marker)}", 9, TK.FLAG,
                         "middle", MONO))
    out.append("</svg>")
    return "".join(out)


# --- 7. waterfall ---------------------------------------------------------
def _tip(step: dict) -> str:
    """The close of a bar's rect: its own hover where the step carries one."""
    tip = step.get("tip")
    return f"><title>{_esc(tip)}</title></rect>" if tip else "/>"


def waterfall(steps: Sequence[dict], width: int = 760, height: int = 280,
              value_fmt: Callable[[float], str] = None,
              reference: Optional[dict] = None, pad_l: int = 52) -> str:
    """Running decomposition. Each step: {label, value, kind: start|step|end|null}.

    A null step hatches at the running level with no height, saying "something
    belongs here whose size is unknown" without inventing the size. ``reference`` is
    {label, value, colour?}, a dashed rule across the plot: the share price a
    per-share bridge is read against, which the bars have to be compared with and
    which is not one of them. It is drawn under the bars and their figures, and each
    figure sits on a patch of the ground, so the rule never strikes through a value:
    on Amgen it ran through the dividend's minus sign and -9.45 read as 9.45. With
    no label the rule is drawn alone and the caller names the price in the section
    chip, because a label at the right end sits on the last bar. ``pad_l`` is the left
    margin, which a bridge drawn with no y axis does not need.
    """
    value_fmt = value_fmt or (lambda v: _fmt(v, 1))
    top, bottom = 16, 34
    floor = height - bottom
    running = 0.0
    peaks = [0.0]
    for s in steps:
        if s.get("kind") == "start":
            running = s.get("value") or 0.0
        elif s.get("kind") == "step" and s.get("value") is not None:
            running += s["value"]
        peaks.append(running)
    if reference and reference.get("value") is not None:
        peaks.append(reference["value"])
    dom = _domain(peaks, zero=True)
    y = _scale(dom, (floor, top))
    n = max(len(steps), 1)
    slot = (width - pad_l - 10) / n
    bar_w = min(slot * 0.62, 46)
    hid = _uid("hatch")

    out = [_svg_open(width, height, "waterfall"), f"<defs>{_hatch(hid)}</defs>"]
    zero_y = y(0)
    out.append(f'<line x1="{pad_l - 4}" y1="{zero_y:.1f}" x2="{width - 8}"'
               f' y2="{zero_y:.1f}" stroke="{TK.RULE_STRONG}"/>')
    if reference and reference.get("value") is not None:
        ry = y(reference["value"])
        colour = reference.get("colour") or TK.FLAG
        out.append(f'<line x1="{pad_l - 4}" y1="{ry:.1f}" x2="{width - 8}"'
                   f' y2="{ry:.1f}" stroke="{colour}" stroke-width="1"'
                   ' stroke-dasharray="4,3" class="reference"/>')
    def figure(cx: float, base: float, text: str, colour: str, weight: str = "") -> str:
        # A patch of the ground the width of the figure, in the mono face's 0.6em
        # advance, so a rule behind it stops at its edges rather than between digits.
        w = len(text) * 5.4 + 4
        return (f'<rect class="figure-ground" x="{cx - w / 2:.1f}" y="{base - 8.5:.1f}"'
                f' width="{w:.1f}" height="11" fill="{TK.GROUND}"/>'
                + _text(cx, base, text, 9, colour, "middle", MONO, weight))

    running = 0.0
    prev_edge = None
    for i, s in enumerate(steps):
        cx = pad_l + slot * i + slot / 2
        kind = s.get("kind", "step")
        v = s.get("value")
        if kind == "start" or kind == "end":
            level = v if kind == "start" else running
            if kind == "start":
                running = v or 0.0
            y0, y1 = sorted((y(level or 0.0), zero_y))
            out.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{y0:.1f}"'
                       f' width="{bar_w:.1f}" height="{max(y1 - y0, 1):.1f}"'
                       f' fill="{TK.PANEL}" stroke="{TK.RULE_STRONG}"{_tip(s)}')
            out.append(figure(cx, y0 - 5, value_fmt(level or 0.0), TK.TEXT, "600"))
            edge = y(level or 0.0)
        elif v is None:
            out.append(f'<rect x="{cx - bar_w / 2:.1f}"'
                       f' y="{y(running) - 9:.1f}" width="{bar_w:.1f}" height="18"'
                       f' fill="url(#{hid})" stroke="{TK.RULE_STRONG}"'
                       f' stroke-width="0.5" class="nullband">'
                       f"<title>{_esc(' · '.join(t for t in ('no free data', s.get('tip')) if t))}"
                       f"</title></rect>")
            edge = y(running)
        else:
            start_level = running
            running += v
            y0, y1 = sorted((y(start_level), y(running)))
            colour = TK.DOWN if v < 0 else TK.UP
            out.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{y0:.1f}"'
                       f' width="{bar_w:.1f}" height="{max(y1 - y0, 1.2):.1f}"'
                       f' fill="{colour}"{_tip(s)}')
            out.append(figure(cx, y0 - 5, value_fmt(v), colour))
            edge = y(running)
        if prev_edge is not None:
            out.append(f'<line x1="{cx - slot / 2 + bar_w * 0.19:.1f}"'
                       f' y1="{prev_edge:.1f}" x2="{cx - bar_w / 2:.1f}"'
                       f' y2="{prev_edge:.1f}" stroke="{TK.MUTED}"'
                       f' stroke-width="0.8" stroke-dasharray="2,2"/>')
        prev_edge = edge
        label = str(s["label"])
        # A label wider than its slot takes two lines: at fourteen steps "growth
        # capital" ran into "launches" and "FY25 EV" as one phrase.
        if len(label) * 4.9 > slot - 6 and " " in label:
            first, _, second = label.rpartition(" ")
            out.append(f'<text x="{cx:.1f}" font-size="9" fill="{TK.MUTED}"'
                       f' text-anchor="middle" font-family="{UI}">'
                       f'<tspan x="{cx:.1f}" y="{height - 19}">{_esc(first)}</tspan>'
                       f'<tspan x="{cx:.1f}" y="{height - 9}">{_esc(second)}</tspan>'
                       "</text>")
        else:
            # One word wider than its slot is set smaller to fit it: with the deal bars a
            # company sum runs to twelve steps, and "marketed", "pipeline" and "acquired"
            # read as one word at 9px in the Key insights column.
            size = 9.0
            if len(label) * 4.9 > slot - 4:
                size = max(6.5, round((slot - 4) / (len(label) * 0.545), 1))
            out.append(_text(cx, height - 10, label, size, TK.MUTED, "middle", UI))
    if reference and reference.get("value") is not None and reference.get("label"):
        out.append(_text(width - 8, y(reference["value"]) - 4,
                         f"{reference['label']} {value_fmt(reference['value'])}", 9,
                         reference.get("colour") or TK.FLAG, "end", MONO, "600"))
    out.append("</svg>")
    return "".join(out)


# --- 8. small multiples ---------------------------------------------------
def small_multiples(panels: Sequence[dict], width: int = 1080, height: int = 420,
                    cols: int = 6, shared_scale: bool = True,
                    link_base: str = None) -> str:
    """A grid of mini line panels, one per company, on one shared y-scale.

    Shared scale is the point: a flat line means flat, not autoscaled noise. Each
    panel: {label, values, sub}. Panels with no data say so instead of drawing.

    When ``link_base`` is set each panel becomes an SVG anchor to ``link_base + label``,
    so a click navigates there (used to jump to the clicked company), with no script.
    """
    if not panels:
        return ""
    from urllib.parse import quote as _quote
    rows = math.ceil(len(panels) / cols)
    pw, ph = width / cols, height / rows
    all_values = [v for p in panels for v in (p.get("values") or [])
                  if v is not None]
    dom = _domain(all_values) if (shared_scale and all_values) else None

    out = [_svg_open(width, height, "small multiples")]
    for idx, p in enumerate(panels):
        gx, gy = (idx % cols) * pw, (idx // cols) * ph
        cell = [f'<rect x="{gx + 1:.1f}" y="{gy + 1:.1f}" width="{pw - 2:.1f}"'
                f' height="{ph - 2:.1f}" fill="{TK.PANEL}"/>',
                _text(gx + 8, gy + 16, p["label"], 10.5, TK.TEXT, family=MONO,
                      weight="700")]
        if p.get("sub") is not None:
            sub_colour = (TK.DOWN if str(p["sub"]).startswith(MINUS)
                          else TK.UP if str(p["sub"]).strip() else TK.MUTED)
            cell.append(_text(gx + pw - 8, gy + 16, p["sub"], 9.5, sub_colour, "end",
                              MONO, "600"))
        values = p.get("values") or []
        real = [v for v in values if v is not None]
        if len(real) < 2:
            cell.append(_text(gx + 8, gy + ph / 2 + 6, "no free data", 9, TK.MUTED))
        else:
            local_dom = dom or _domain(values)
            y = _scale(local_dom, (gy + ph - 8, gy + 24))
            x = _scale((0, max(len(values) - 1, 1)), (gx + 8, gx + pw - 8))
            # A zero reference when the shared scale crosses it, so a series indexed to
            # its start reads against a common baseline: above the line is up.
            if local_dom[0] < 0 < local_dom[1]:
                zy = y(0)
                cell.append(f'<line x1="{gx + 8:.1f}" y1="{zy:.1f}"'
                            f' x2="{gx + pw - 8:.1f}" y2="{zy:.1f}" stroke="{TK.RULE}"/>')
            stroke = TK.DOWN if real[-1] < real[0] else TK.UP
            _polyline_runs(cell, values, x, y, stroke, 1.2)
        if link_base and p.get("label") is not None:
            out.append(f'<a href="{_esc(link_base + _quote(str(p["label"])))}">')
            out.extend(cell)
            out.append("</a>")
        else:
            out.extend(cell)
    out.append("</svg>")
    return "".join(out)


# --- 9. timeline spine ----------------------------------------------------
def timeline_spine(items: Sequence[dict], today, width: int = 200,
                   height: int = 720, cliff_years: dict = None,
                   selected_key: str = None, link_base: str = None) -> str:
    """The signature element: one continuous vertical time axis at three
    compressed scales, stacked without a break.

    0 to 90 days at day resolution, 3 to 24 months at month resolution, then the
    cliff beyond 24 months at year resolution as count bars. Ticks sit at real
    item dates. Items: {key, date (ISO), label, kind, colour, flagged}. The
    selected item, when given, carries a hairline from the panel edge to its
    tick and renders emphasised.

    When ``link_base`` is set each item becomes an SVG anchor to
    ``link_base + key``, so a click pins that item and draws its hairline with no
    script: the navigation carries the selection back through the URL.
    """
    import datetime as _dt
    from itertools import groupby as _groupby
    from urllib.parse import quote as _quote

    spine_x = 46
    seg_top = 26
    near_end = today + _dt.timedelta(days=90)
    mid_end = _dt.date(today.year + 2, today.month, 1)
    cliff_years = cliff_years or {}

    def _parse(value):
        """ISO date, or a month-only date placed at its first day for grouping.
        The label keeps month precision; only the position needs a day."""
        s = str(value or "").strip()[:10]
        for candidate in (s, s[:7] + "-01"):
            try:
                return _dt.date.fromisoformat(candidate)
            except ValueError:
                continue
        return None

    # Forward-dated items inside 24 months, grouped by calendar month. Each month is its
    # own block: a green dash marks it on the spine, its items stack below at a fixed row
    # height, and a gap separates it from the next, so months in the busy mid-range never
    # crowd into one another.
    dated = []
    for item in items:
        when = _parse(item.get("date"))
        if when is None or when < today or when > mid_end:
            continue
        dated.append((when, item))
    dated.sort(key=lambda p: (p[0], str(p[1].get("label") or "")))

    top_y = seg_top + 14
    body, y = [], top_y + 6
    row_h, month_gap = 16.0, 11.0
    for (year, month), group in _groupby(dated, key=lambda p: (p[0].year, p[0].month)):
        body.append(f'<line x1="{spine_x - 6}" y1="{y:.1f}" x2="{spine_x + 6}"'
                    f' y2="{y:.1f}" stroke="{TK.UP}" stroke-width="2"/>')
        body.append(_text(spine_x + 14, y + 3,
                          _dt.date(year, month, 1).strftime("%b %Y"), 10.5, TK.UP,
                          family=UI, weight="700"))
        y += 19
        for when, item in group:
            colour = item.get("colour") or TK.UP
            selected = selected_key is not None and item.get("key") == selected_key
            # A trial tick is a small mark; the green month dash above it is the wider
            # marker, so the two read as group and member rather than competing.
            tick_w = 4 if selected else 3
            # A hover previews the item through the rect's title; a click opens the study
            # page when the item carries a URL, and otherwise pins it (exclusivity) when a
            # link base is given. The full-width transparent rect is the hover and click
            # target across the whole row.
            url = item.get("url")
            href = (url if url
                    else (link_base + _quote(str(item["key"]))
                          if link_base and item.get("key") else None))
            tooltip = item.get("full") or item.get("label") or ""
            if href:
                target = ' target="_blank" rel="noopener"' if url else ""
                body.append(f'<a href="{_esc(href)}"{target}>')
            body.append(f'<rect x="0" y="{y - 8:.1f}" width="{width}" height="16"'
                        f' fill="transparent"><title>{_esc(tooltip)}</title></rect>')
            body.append(f'<line x1="{spine_x - tick_w}" y1="{y:.1f}"'
                        f' x2="{spine_x + tick_w}" y2="{y:.1f}" stroke="{colour}"'
                        f' stroke-width="{2.4 if selected else 1.6}"/>')
            if selected:
                body.append(f'<line x1="0" y1="{y:.1f}" x2="{spine_x - tick_w:.1f}"'
                            f' y2="{y:.1f}" stroke="{colour}" stroke-width="1"'
                            f' stroke-dasharray="3,2"/>')
            if item.get("flagged"):
                body.append(f'<circle cx="{spine_x - 13}" cy="{y:.1f}" r="2.4"'
                            f' fill="{TK.FLAG}"><title>uncurated, review</title>'
                            "</circle>")
            # A month-only source date never grows a day it does not have.
            raw = str(item.get("date") or "").strip()
            if len(raw) == 7:
                date_s = when.strftime("%Y-%m")
            elif when <= near_end:
                date_s = when.strftime("%m-%d")
            else:
                date_s = when.strftime("%Y-%m")
            weight = "700" if selected else "600"
            body.append(_text(spine_x + 16, y + 4, date_s, 10,
                              TK.TEXT if selected else TK.MUTED, family=MONO,
                              weight=weight))
            body.append(_text(spine_x + 66, y + 4, str(item.get("label") or "")[:26],
                              10.5, TK.TEXT if selected else TK.MUTED, family=UI))
            if href:
                body.append("</a>")
            y += row_h
        y += month_gap

    if not dated:
        body.append(_text(spine_x + 14, top_y + 22, "nothing inside 24 months", 10.5,
                          TK.MUTED, family=UI))
        y = top_y + 38

    cliff_y0 = y + 6
    # the SVG grows to fit the flowed months and the cliff, since a busy pipeline runs
    # longer than a fixed height.
    svg_height = max(height, int(cliff_y0 + (28 if cliff_years else 40)
                                 + 20 * min(len(cliff_years), 8)))

    out = [_svg_open(width, svg_height, "time spine")]
    out.append(_text(8, 16, "HORIZON", 12, TK.TEXT, family=UI, weight="700",
                     extra=' letter-spacing="0.09em"'))
    # the spine: one line from today down to the cliff
    out.append(f'<line x1="{spine_x}" y1="{top_y - 8}" x2="{spine_x}"'
               f' y2="{cliff_y0 - 6:.1f}" stroke="{TK.RULE_STRONG}"'
               f' stroke-width="1.5"/>')
    out.append(f'<line x1="{spine_x - 5}" y1="{top_y - 8}" x2="{spine_x + 5}"'
               f' y2="{top_y - 8}" stroke="{TK.TEXT}" stroke-width="1.5"/>')
    out.append(_text(spine_x + 9, top_y - 5, f"today {today.isoformat()}", 10,
                     TK.MUTED, family=MONO))
    out += body

    # the cliff: per-year counts beyond 24 months
    out.append(_text(8, cliff_y0 + 12, "CLIFF 24M+", 10.5, TK.MUTED, family=UI,
                     weight="700", extra=' letter-spacing="0.08em"'))
    if cliff_years:
        peak = max(cliff_years.values())
        bar_x = spine_x + 16
        bar_max = width - bar_x - 30
        for i, year in enumerate(sorted(cliff_years)[:8]):
            by = cliff_y0 + 24 + i * 20
            w = max(2, cliff_years[year] / peak * bar_max)
            out.append(_text(spine_x + 12, by + 8, year, 10, TK.MUTED, "end", MONO))
            out.append(f'<rect x="{bar_x}" y="{by}" width="{w:.1f}" height="10"'
                       f' fill="{TK.RULE_STRONG}"/>')
            out.append(_text(bar_x + w + 5, by + 8, cliff_years[year], 10,
                             TK.MUTED, family=MONO))
    else:
        out.append(_text(8, cliff_y0 + 30, "nothing on file", 10.5, TK.MUTED))
    out.append("</svg>")
    return "".join(out)


# --- 11. approvals timeline ----------------------------------------------
def approvals_timeline(approvals: Sequence[dict], width: int = 1040,
                       height: int = 150, today=None) -> str:
    """Recent FDA approvals across coverage on one date axis, in place of a jargon feed.

    Each approval is a dot at its date on a baseline, labelled with the ticker and drug
    above or below in turn so the two rows do not collide, with the full name and date on
    hover. Month gridlines and a dashed today line give the reader the timeframe. It reads
    as a glance of what cleared and when. Each approval: {ticker, label, date, full}.
    """
    import datetime as _dt
    today = today or _dt.date.today()

    def _d(value):
        try:
            return _dt.date.fromisoformat(str(value)[:10])
        except (ValueError, TypeError):
            return None

    items = sorted(((d, a) for a in approvals if (d := _d(a.get("date")))),
                   key=lambda pair: pair[0])
    if not items:
        return ""
    # The axis opens on the first mark, not on the first day of whatever window the
    # caller filtered to. An empty January is empty space that says nothing, and the
    # months with approvals in them get the width instead.
    start = min(items[0][0], today - _dt.timedelta(days=14))
    end = max(items[-1][0], today)
    span = max((end - start).days, 1)
    pad_l, pad_r, mid = 16, 16, height / 2
    plot_w = width - pad_l - pad_r
    # How far the month and today gridlines run either side of the baseline. Capped by the
    # canvas so a short timeline draws inside its own box: at the old fixed reach the month
    # labels fell past the viewBox and arrived half cut off.
    reach = min(mid - 1, 46)

    def xpos(when):
        return pad_l + (when - start).days / span * plot_w

    out = [_svg_open(width, height, "approvals timeline")]
    month = _dt.date(start.year, start.month, 1)
    while month <= end:
        if month >= start:
            mx = xpos(month)
            out.append(f'<line x1="{mx:.1f}" y1="{mid - reach:.1f}" x2="{mx:.1f}"'
                       f' y2="{mid + reach:.1f}" stroke="{TK.RULE}"/>')
            out.append(_text(mx + 3, mid + reach - 2, month.strftime("%b %y"), 8, TK.MUTED,
                             family=UI))
        month = _dt.date(month.year + month.month // 12, month.month % 12 + 1, 1)
    tx = xpos(today)
    out.append(f'<line x1="{tx:.1f}" y1="{mid - reach:.1f}" x2="{tx:.1f}"'
               f' y2="{mid + reach:.1f}"'
               f' stroke="{TK.TEXT}" stroke-width="1" stroke-dasharray="2,2"/>')
    out.append(f'<line x1="{pad_l}" y1="{mid:.1f}" x2="{width - pad_r}" y2="{mid:.1f}"'
               f' stroke="{TK.RULE_STRONG}" stroke-width="1.2"/>')

    above_x, below_x = [], []
    for i, (when, appr) in enumerate(items):
        px = xpos(when)
        above = i % 2 == 0
        lane = above_x if above else below_x
        lx = px
        while any(abs(lx - placed) < 58 for placed in lane):   # keep same-side labels apart
            lx += 58
        lane.append(lx)
        ticker = appr.get("ticker") or ""
        drug = str(appr.get("label") or "")[:15]
        full = appr.get("full") or f"{ticker} {appr.get('label', '')} ({when.isoformat()})"
        stem_y = mid - 7 if above else mid + 7
        tick_y = mid - 26 if above else mid + 18
        drug_y = mid - 16 if above else mid + 28
        # An approval carrying a key becomes one anchor over its dot, stem and both
        # labels, so the whole mark is the target rather than a three-pixel circle.
        key = appr.get("key")
        if key:
            out.append(f'<a data-nav="{_esc(key)}" style="cursor:pointer">')
            out.append(f'<rect x="{min(px, lx) - 30:.1f}"'
                       f' y="{(tick_y - 10) if above else (mid - 2):.1f}"'
                       f' width="{abs(lx - px) + 60:.1f}" height="40"'
                       f' fill="transparent"/>')
        out.append(f'<circle cx="{px:.1f}" cy="{mid:.1f}" r="3.2" fill="{TK.UP}">'
                   f'<title>{_esc(full)}</title></circle>')
        out.append(f'<line x1="{px:.1f}" y1="{stem_y:.1f}" x2="{lx:.1f}"'
                   f' y2="{(tick_y + 3) if above else (tick_y - 8):.1f}"'
                   f' stroke="{TK.RULE}"/>')
        out.append(_text(lx, tick_y, ticker, 9, TK.TEXT, "middle", MONO, "700"))
        out.append(_text(lx, drug_y, drug, 8, TK.MUTED, "middle", UI))
        if key:
            out.append("</a>")
    out.append("</svg>")
    return "".join(out)


# --- 12. scatter ----------------------------------------------------------
def scatter(points: Sequence[dict], width: int = 760, height: int = 280,
            x_label: str = "", y_label: str = "",
            fmt: Callable[[float], str] = None) -> str:
    """Labelled scatter. Each point: {label, x, y, selected?}.

    Every point carries its own label, so nothing depends on hover; the selected
    point takes the down colour and a heavier dot, the rest stay muted. A point
    missing either coordinate is left out; it has no honest place on the plane.
    """
    fmt = fmt or (lambda v: _fmt(v, 1))
    usable = [p for p in points if p.get("x") is not None and p.get("y") is not None]
    if not usable:
        return ""
    pad_l, pad_r, top, bottom = 56, 24, 14, 40
    dom_x = _domain([p["x"] for p in usable], pad=0.1)
    dom_y = _domain([p["y"] for p in usable], pad=0.12)
    x = _scale(dom_x, (pad_l, width - pad_r))
    y = _scale(dom_y, (height - bottom, top))

    out = [_svg_open(width, height, "scatter")]
    for frac in (0.0, 0.5, 1.0):
        gy = top + (height - bottom - top) * frac
        out.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{width - pad_r}"'
                   f' y2="{gy:.1f}" stroke="{TK.RULE}"/>')
        vy = dom_y[1] + (dom_y[0] - dom_y[1]) * frac
        out.append(_text(pad_l - 6, gy + 3, fmt(vy), 9, TK.MUTED, "end", MONO))
    for frac in (0.0, 0.5, 1.0):
        vx = dom_x[0] + (dom_x[1] - dom_x[0]) * frac
        out.append(_text(x(vx), height - 24, fmt(vx), 9, TK.MUTED, "middle", MONO))
    if x_label:
        out.append(_text((pad_l + width - pad_r) / 2, height - 8, x_label, 9.5,
                         TK.MUTED, "middle", UI))
    if y_label:
        out.append(_text(12, top + 2, y_label, 9.5, TK.MUTED, "start", UI))
    for p in usable:
        selected = bool(p.get("selected"))
        colour = TK.DOWN if selected else TK.MUTED
        out.append(f'<circle cx="{x(p["x"]):.1f}" cy="{y(p["y"]):.1f}"'
                   f' r="{4.2 if selected else 3}" fill="{colour}"/>')
        out.append(_text(x(p["x"]) + 6, y(p["y"]) + 3, p["label"], 8.5,
                         TK.TEXT if selected else TK.MUTED, family=MONO,
                         weight="700" if selected else ""))
    out.append("</svg>")
    return "".join(out)


# --- 10. donut ------------------------------------------------------------
# Two lines of label need this much vertical room before they touch.
_DONUT_LABEL_GAP = 21


def donut(slices: Sequence[dict], width: int = 760, height: int = 300,
          centre_label: str = "", centre_sub: str = "",
          value_fmt: Callable[[float], str] = None) -> str:
    """Share-of-total ring with labels outside on leader lines.

    Each slice: {label, value, colour, muted?, href?}. Labels alternate sides by
    mid-angle, each with a leader from arc to text, so nothing is printed inside
    a thin segment.

    A slice carrying ``href`` becomes an anchor over both the wedge and its label, so
    the ring is a way into the thing it measures rather than only a picture of it. A
    plain SVG anchor, no script: the same device the timeline spine already uses.
    """
    value_fmt = value_fmt or (lambda v: _fmt(v, 1))
    total = sum(s["value"] for s in slices if s.get("value"))
    if total <= 0:
        return ""
    cx, cy = width / 2, height / 2
    r_out, r_in = min(height / 2 - 34, 108), min(height / 2 - 34, 108) * 0.62

    def _pt(radius, angle):
        return (cx + radius * math.cos(angle), cy + radius * math.sin(angle))

    out = [_svg_open(width, height, "revenue mix")]
    angle = -math.pi / 2
    labels: list[dict] = []
    for s in slices:
        frac = (s.get("value") or 0) / total
        if frac <= 0:
            continue
        sweep = frac * math.tau
        a0, a1 = angle, angle + sweep
        large = 1 if sweep > math.pi else 0
        x0o, y0o = _pt(r_out, a0)
        x1o, y1o = _pt(r_out, a1)
        x0i, y0i = _pt(r_in, a1)
        x1i, y1i = _pt(r_in, a0)
        href = s.get("href")
        if href:
            out.append(f'<a href="{_esc(href)}" class="slice">')
        out.append(
            f'<path d="M{x0o:.1f},{y0o:.1f} A{r_out:.1f},{r_out:.1f} 0 {large} 1 '
            f"{x1o:.1f},{y1o:.1f} L{x0i:.1f},{y0i:.1f} "
            f"A{r_in:.1f},{r_in:.1f} 0 {large} 0 {x1i:.1f},{y1i:.1f} Z\" "
            f'fill="{s["colour"]}" stroke="{TK.GROUND}" stroke-width="1">'
            f"<title>{_esc(s['label'])} {_esc(value_fmt(s['value']))}"
            f"{' — open its fact sheet' if href else ''}</title></path>")
        if href:
            out.append("</a>")
        # The label's anchor on the arc. Where it is finally printed is decided after
        # every slice is known, because two thin slices next to each other put their
        # mid-angles within a degree of one another and their labels on top of each
        # other. A disease area with 2% of revenue is exactly the case: it is small
        # because it is small, not because it does not matter.
        mid = (a0 + a1) / 2
        labels.append({
            "anchor": _pt(r_out + 6, mid), "elbow": _pt(r_out + 16, mid),
            "right": math.cos(mid) >= 0, "label": s["label"],
            "value": f"{value_fmt(s['value'])}  {frac * 100:.1f}%",
            "colour": TK.MUTED if s.get("muted") else TK.TEXT,
            "href": href,
        })
        angle = a1

    # Push the labels apart down each side, keeping their order round the ring, then
    # bring the column back inside the box if the shoving ran it off the bottom. Two
    # lines of text need about twenty pixels; less and they touch.
    for right in (True, False):
        side = [entry for entry in labels if entry["right"] is right]
        side.sort(key=lambda entry: entry["elbow"][1])
        for i in range(1, len(side)):
            gap = side[i]["elbow"][1] - side[i - 1]["elbow"][1]
            if gap < _DONUT_LABEL_GAP:
                x, _y = side[i]["elbow"]
                side[i]["elbow"] = (x, side[i - 1]["elbow"][1] + _DONUT_LABEL_GAP)
        if side:
            overflow = side[-1]["elbow"][1] - (height - 6)
            if overflow > 0:
                for entry in side:
                    x, y = entry["elbow"]
                    entry["elbow"] = (x, y - overflow)

    for entry in labels:
        (ex, ey), (kx, ky) = entry["anchor"], entry["elbow"]
        right = entry["right"]
        tx = kx + (10 if right else -10)
        # The label is part of the target. A 2% wedge is a hard thing to hit and its
        # name beside it is not, so both carry the link where there is one.
        if entry.get("href"):
            out.append(f'<a href="{_esc(entry["href"])}" class="slice">')
        out.append(f'<polyline points="{ex:.1f},{ey:.1f} {kx:.1f},{ky:.1f}'
                   f' {tx:.1f},{ky:.1f}" fill="none" stroke="{TK.MUTED}"'
                   f' stroke-width="0.8"/>')
        out.append(_text(tx + (4 if right else -4), ky + 3, entry["label"], 9.5,
                         entry["colour"], "start" if right else "end", UI))
        out.append(_text(tx + (4 if right else -4), ky + 13, entry["value"], 8.5,
                         TK.MUTED, "start" if right else "end", MONO))
        if entry.get("href"):
            out.append("</a>")
    if centre_label:
        out.append(_text(cx, cy - 1, centre_label, 15, TK.TEXT, "middle", MONO,
                         "700"))
    if centre_sub:
        out.append(_text(cx, cy + 13, centre_sub, 9, TK.MUTED, "middle", UI))
    out.append("</svg>")
    return "".join(out)


# --- pillar bars (Key insights, company-scorecard.md 1.3 and 5.3) -------------
_PB_ROW = 24          # a bar row
_PB_NOTE = 12         # what a note line adds under its label
_PB_SEP = 26          # the separator row between the business and the price
_PB_LABEL = 150       # the label column, wide enough for a note under the label
_PB_NUM = 36          # the number column at the right
_PB_BAR = 8           # bar thickness
_PB_UP_AT = 75        # a score this high or higher is drawn in UP
_PB_DOWN_AT = 25      # a score this low or lower is drawn in DOWN


def _pb_tone(score) -> Optional[str]:
    """UP at 75 or more, DOWN at 25 or less, otherwise None (the caller's neutral)."""
    if score is None:
        return None
    if score >= _PB_UP_AT:
        return TK.UP
    if score <= _PB_DOWN_AT:
        return TK.DOWN
    return None


def _pb_fit(text, width_px: float, size: float) -> str:
    """Cut a string to roughly what fits in ``width_px`` at ``size``, with an ellipsis.
    Archivo runs about half its size a character."""
    text = str(text or "")
    room = max(4, int(width_px / (size * 0.5)))
    return text if len(text) <= room else text[:room - 1].rstrip() + "…"


def pillar_bars(rows: Sequence[dict], width: int = 520,
                label: str = "Pillar scores against the cohort") -> str:
    """One horizontal bar a pillar, scores from 0 to 100, the cohort median as a tick.

    ``rows`` holds ``{id, label, score, median, note, reason}`` dicts and, where the
    business ends and the price begins, one ``{separator: "Price, not in the score"}``.
    The label is in TEXT on the left; under it, in MUTED, a note where the row has one.
    The track is RULE, the bar MUTED, and both the bar and the number at the right turn
    UP at 75 or more and DOWN at 25 or less. The cohort median is a 1 px TEXT tick. A
    pillar with no score draws no bar and no number: its reason sits in MUTED where the
    bar would be, so a gap reads as a gap and never as a zero.
    """
    if not rows:
        return ""
    x0 = _PB_LABEL
    x1 = width - _PB_NUM
    track = max(1.0, x1 - x0)
    height = 0
    for row in rows:
        if "separator" in row:
            height += _PB_SEP
        else:
            height += _PB_ROW + (_PB_NOTE if row.get("note") else 0)
    height += 2
    out = [_svg_open(width, height, label)]
    y = 0.0
    for row in rows:
        if "separator" in row:
            mid = y + _PB_SEP / 2 + 1
            out.append(_text(0, mid + 3.5, row["separator"], 10, TK.MUTED, "start", UI,
                             extra=' class="pb-sep"'))
            out.append(f'<line x1="{x0:.1f}" y1="{mid:.1f}" x2="{x1:.1f}" y2="{mid:.1f}"'
                       f' stroke="{TK.RULE_STRONG}" stroke-width="1"'
                       f' stroke-dasharray="3 3"/>')
            y += _PB_SEP
            continue
        note = row.get("note")
        score = row.get("score")
        median = row.get("median")
        name = row.get("label") or ""
        cy = y + _PB_ROW / 2
        tip = name if score is None else f"{name} {score:.0f}"
        if score is None and row.get("reason"):
            tip += f": {row['reason']}"
        if median is not None:
            tip += f"; cohort median {median:.0f}"
        pid = _esc(row.get("id") or name)
        out.append(f'<g class="pb-row" data-pillar="{pid}"><title>{_esc(tip)}</title>')
        out.append(_text(0, cy + 4, name, 11.5, TK.TEXT, "start", UI,
                         extra=' class="pb-label"'))
        if note:
            out.append(_text(0, cy + 4 + _PB_NOTE, _pb_fit(note, x0 - 6, 9.5), 9.5,
                             TK.MUTED, "start", UI, extra=' class="pb-note"'))
        if score is None:
            reason = row.get("reason") or "no score"
            out.append(_text(x0, cy + 3.5, _pb_fit(reason, x1 - x0 + _PB_NUM, 10), 10,
                             TK.MUTED, "start", UI, extra=' class="pb-reason"'))
        else:
            s = min(100.0, max(0.0, float(score)))
            tone = _pb_tone(score)
            out.append(f'<rect class="pb-track" x="{x0:.1f}" y="{cy - _PB_BAR / 2:.1f}"'
                       f' width="{track:.1f}" height="{_PB_BAR}" fill="{TK.RULE}"/>')
            out.append(f'<rect class="pb-bar" x="{x0:.1f}" y="{cy - _PB_BAR / 2:.1f}"'
                       f' width="{track * s / 100:.1f}" height="{_PB_BAR}"'
                       f' fill="{tone or TK.MUTED}"/>')
            if median is not None:
                mx = x0 + track * min(100.0, max(0.0, float(median))) / 100
                out.append(f'<line class="pb-med" x1="{mx:.1f}" y1="{cy - 7:.1f}"'
                           f' x2="{mx:.1f}" y2="{cy + 7:.1f}" stroke="{TK.TEXT}"'
                           f' stroke-width="1"/>')
            out.append(_text(width - 2, cy + 4, f"{score:.0f}", 11.5, tone or TK.TEXT,
                             "end", MONO, "600", extra=' class="pb-num"'))
        out.append("</g>")
        y += _PB_ROW + (_PB_NOTE if note else 0)
    out.append("</svg>")
    return "".join(out)


# --- key insights ----------------------------------------------------------
# The four pictures the Key insights tab draws (docs/design/key-insights.md 4.1). Each is
# pure, returns "" when there is nothing to draw, takes its colours from the tokens or a
# blend of two, never draws a null as a zero, and puts a <title> on every mark.

_TONES = {"up": TK.UP, "down": TK.DOWN}
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
           "Dec")


def _iso(value):
    import datetime as _dt
    try:
        return _dt.date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def _nice_ticks(lo: float, hi: float, count: int = 3) -> list:
    """About ``count`` round values inside [lo, hi]."""
    span = hi - lo
    if span <= 0:
        return [lo]
    raw = span / max(count, 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    first = math.ceil(lo / step) * step
    return [first + i * step for i in range(count + 1) if first + i * step <= hi]


def price_call(closes: Sequence[Optional[float]], dates: Sequence[str],
               close: Optional[float], model: Optional[dict] = None,
               street: Optional[dict] = None, width: int = 800, height: int = 168,
               value_fmt: Callable[[float], str] = None) -> str:
    """A year of closes with the call beside it: a gutter at the right holds the model's
    twelve-month value (a dot on its range) and the street target (a ring).

    The close runs on as a dashed rule into the gutter, so the reader sees at once which
    side of today's price each mark sits. No line joins today to a mark, because neither is
    a path. ``model`` is {mid, low, high, tone, tip}; ``street`` is {value, tip}.
    """
    pts = [(i, v) for i, v in enumerate(closes) if v is not None and v == v]
    if not pts:
        return ""
    value_fmt = value_fmt or (lambda v: f"{v:,.0f}")
    has_model = bool(model and model.get("mid") is not None)
    has_street = bool(street and street.get("value") is not None)
    gutter = 150 if (has_model or has_street) else 0
    pad_l, pad_r, top, bottom = 40, 6, 16, 18
    plot_r = width - pad_r - gutter
    span_vals = [v for _, v in pts] + ([close] if close is not None else [])
    if has_model:
        span_vals += [v for v in (model.get("low"), model.get("high"), model["mid"])
                      if v is not None]
    if has_street:
        span_vals.append(street["value"])
    dom = _domain(span_vals, pad=0.08)
    y = _scale(dom, (height - bottom, top))
    n = max(len(closes) - 1, 1)
    x = lambda i: pad_l + (plot_r - pad_l) * i / n
    out = [_svg_open(width, height, "price against the call")]
    ticks = _nice_ticks(dom[0], dom[1], 3)
    if len(ticks) < 2:
        # One tick is no scale: AZN's 150 to 226 gave only 200 at a step of 50.
        ticks = _nice_ticks(dom[0], dom[1], 5)
    for t in ticks:
        gy = y(t)
        out.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{plot_r}" y2="{gy:.1f}"'
                   f' stroke="{TK.RULE}" stroke-width="0.6"/>')
        out.append(_text(pad_l - 6, gy + 3, value_fmt(t), 9, TK.MUTED, "end", MONO))
    seen = set()
    for i, d in enumerate(dates):
        day = _iso(d)
        if day is None or day.month not in (1, 4, 7, 10) or (day.year, day.month) in seen:
            continue
        seen.add((day.year, day.month))
        if 0 < i < len(dates) - 1:
            # A label near the plot's right edge ends there rather than centring on its
            # tick, or with no gutter beside it "Oct 26" is clipped to "Oct 2".
            anchor = "end" if x(i) > plot_r - 16 else "middle"
            out.append(_text(min(x(i), plot_r), height - 5,
                             f"{_MONTHS[day.month - 1]} {day.year % 100:02d}",
                             9, TK.MUTED, anchor, MONO))
    _polyline_runs(out, [v if v is not None and v == v else None for v in closes], x, y,
                   TK.TEXT, 1.4)
    last_i, last_v = pts[-1]
    end_date = dates[last_i] if last_i < len(dates) else ""
    out.append(f'<circle cx="{x(last_i):.1f}" cy="{y(last_v):.1f}" r="3" fill="{TK.TEXT}">'
               f"<title>{_esc(value_fmt(last_v))} {_esc(end_date)}</title></circle>")
    if close is not None:
        cy = y(close)
        out.append(f'<line x1="{x(last_i):.1f}" y1="{cy:.1f}" x2="{width - pad_r}" y2="{cy:.1f}"'
                   f' stroke="{TK.FLAG}" stroke-width="1" stroke-dasharray="4,3"'
                   ' class="reference"/>')
    if gutter:
        gx = plot_r + 14
        out.append(_text(gx + (gutter - 14) / 2, top - 6, "in 12 months", 9, TK.MUTED,
                         "middle", UI))
    if has_model:
        tone = _TONES.get(model.get("tone"), TK.TEXT)
        mx = gx + 10
        lo, hi = model.get("low"), model.get("high")
        if lo is not None and hi is not None:
            y0, y1 = sorted((y(lo), y(hi)))
            out.append(f'<rect x="{mx - 3}" y="{y0:.1f}" width="6" height="{max(y1 - y0, 2):.1f}"'
                       f' fill="{_blend(tone, TK.GROUND, 0.45)}"/>')
        my = y(model["mid"])
        out.append(f'<circle cx="{mx}" cy="{my:.1f}" r="4.5" fill="{tone}"'
                   f' stroke="{TK.GROUND}" stroke-width="1.2">'
                   f"<title>{_esc(model.get('tip') or '')}</title></circle>")
        out.append(_text(mx + 9, my + 3, f"model {value_fmt(model['mid'])}", 9, tone, "start",
                         UI))
    if has_street:
        sx = gx + 78
        sy = y(street["value"])
        out.append(f'<circle cx="{sx}" cy="{sy:.1f}" r="4" fill="none" stroke="{TK.MUTED}"'
                   f' stroke-width="1.4"><title>{_esc(street.get("tip") or "")}</title>'
                   "</circle>")
        out.append(_text(sx + 8, sy + 3, f"street {value_fmt(street['value'])}", 9, TK.MUTED,
                         "start", UI))
    out.append("</svg>")
    return "".join(out)


def peer_dots(peers: Sequence[dict], focal: dict, better: str = "higher",
              width: int = 150, height: int = 18, median: Optional[float] = None,
              tone: Optional[str] = None, label: str = "") -> str:
    """One measure across a cohort: every peer a small dot, the cohort median a tick, the
    company a larger dot in its tone. The axis runs so that right is always better: it is
    reversed for a measure where lower is better. Ties are offset so none hides another.
    Each dot: {ticker, value, text}."""
    fv = (focal or {}).get("value")
    vals = [p.get("value") for p in peers if p.get("value") is not None]
    if fv is None or not vals:
        return ""
    lo, hi = min(vals + [fv]), max(vals + [fv])
    if hi == lo:
        hi = lo + (abs(lo) * 0.1 or 1.0)
    padv = (hi - lo) * 0.06
    lo, hi = lo - padv, hi + padv
    r0, r1 = (6, width - 6) if better != "lower" else (width - 6, 6)
    x = _scale((lo, hi), (r0, r1))
    mid = height / 2
    out = [_svg_open(width, height, label or "peers")]
    out.append(f'<line x1="4" y1="{mid}" x2="{width - 4}" y2="{mid}" stroke="{TK.RULE}"/>')
    if median is not None:
        mx = x(median)
        out.append(f'<line x1="{mx:.1f}" y1="{mid - 7}" x2="{mx:.1f}" y2="{mid + 7}"'
                   f' stroke="{TK.TEXT}" stroke-width="1"><title>median</title></line>')
    # The company is drawn once, as itself; a peer moves off the line only where it would
    # cover another, by a step that keeps both whole.
    drawn: list = []
    me = (focal or {}).get("ticker")
    for p in peers:
        if p.get("value") is None or p is focal or (me and p.get("ticker") == me):
            continue
        px = x(p["value"])
        near = sum(1 for qx in drawn if abs(qx - px) < 4.4)
        drawn.append(px)
        dy = 0 if near == 0 else (5 if near % 2 else -5)
        out.append(f'<circle cx="{px:.1f}" cy="{mid + dy}" r="2.2" fill="{TK.MUTED}"'
                   f' opacity="0.7"><title>{_esc(p.get("ticker") or "")} '
                   f'{_esc(p.get("text") or "")}</title></circle>')
    colour = _TONES.get(tone, TK.TEXT)
    out.append(f'<circle cx="{x(fv):.1f}" cy="{mid}" r="4.5" fill="{colour}" stroke="{TK.GROUND}"'
               f' stroke-width="1.5"><title>{_esc(focal.get("ticker") or "")} '
               f'{_esc(focal.get("text") or "")}</title></circle>')
    out.append("</svg>")
    return "".join(out)


# --- Medicare growth split ------------------------------------------------------------
# The three factors of the split, in a fixed order that never cycles: patients, use per
# patient, cost per claim, from the token palette (purple, the phase ramp's teal,
# orange), which keeps every pair apart for a reader with any colour vision. A step CMS
# gave no patient count for splits into claims and price, and claims take the muted
# tone, since they stand in for patients and use together.
SPLIT_COLOURS = {"patients": TK.PURPLE_BOOK, "intensity": TK.PHASE_RAMP["Phase 1"],
                 "price": TK.ORANGE_BOOK, "claims": TK.MUTED}
SPLIT_ORDER = ("patients", "intensity", "claims", "price")
_SPLIT_NAMES = {"patients": "Patients", "intensity": "Use per patient",
                "price": "Cost per claim", "claims": "Claims"}


def growth_split(steps: Sequence[dict], width: int = 760, height: int = 240,
                 baseline: Optional[Sequence[dict]] = None,
                 value_fmt: Callable[[float], str] = None,
                 factor_labels: Optional[dict] = None) -> str:
    """Medicare spend growth per year, split into its factors as diverging columns.

    Each step is {from, to, spend, <factor>: growth, points: {factor: fraction},
    like_for_like, provisional}. A column stacks the factors' points of spend growth,
    rises above zero and falls below it by sign, and a dot marks the spend growth the
    points add up to. ``baseline`` is [{from, to, spend, n}], the tracked median for the
    same years, drawn as a short tick. A step whose containers changed hatches its
    patient segments, a provisional one is drawn hollow, and a step with no split draws
    its dot over a hatched band: a gap, never a zero.
    """
    shown = [s for s in steps or [] if s.get("spend") is not None]
    if not shown:
        return ""
    names = {**_SPLIT_NAMES, **(factor_labels or {})}
    value_fmt = value_fmt or (lambda v: f"{v:+.1f}")
    base_by = {(b.get("from"), b.get("to")): b for b in (baseline or [])
               if b and b.get("spend") is not None}

    def pts(s):
        return {k: v * 100 for k, v in (s.get("points") or {}).items() if v is not None}

    reach = [0.0]
    for s in shown:
        p = pts(s)
        reach += [sum(v for v in p.values() if v > 0), sum(v for v in p.values() if v < 0),
                  s["spend"] * 100]
        b = base_by.get((s.get("from"), s.get("to")))
        if b:
            reach.append(b["spend"] * 100)
    dom = _domain(reach, zero=True)
    top, bottom, pad_l, pad_r = 40, 24, 44, 10
    y = _scale(dom, (height - bottom, top))
    n = len(shown)
    slot = (width - pad_l - pad_r) / n
    bar_w = min(slot * 0.5, 24)
    hid, over = _uid("hatch"), _uid("hatch")
    # The not-like-for-like hatch is drawn over a coloured segment, so its stripes are
    # the ground's colour rather than the null band's grey, which vanishes on purple.
    out = [_svg_open(width, height, "Medicare spend growth split"),
           f"<defs>{_hatch(hid)}{_hatch(over, TK.GROUND)}</defs>"]

    for tick in _nice_ticks(dom[0], dom[1], 4):
        ty = y(tick)
        out.append(f'<line x1="{pad_l}" y1="{ty:.1f}" x2="{width - pad_r}" y2="{ty:.1f}"'
                   f' stroke="{TK.RULE_FAINT}" stroke-width="1"/>')
        out.append(_text(pad_l - 6, ty + 3, f"{_fmt(tick, 0)}", 9, TK.MUTED, "end", MONO))
    out.append(_text(4, top - 10, "points of spend growth", 9, TK.MUTED, "start", UI))
    zero_y = y(0)
    out.append(f'<line x1="{pad_l}" y1="{zero_y:.1f}" x2="{width - pad_r}"'
               f' y2="{zero_y:.1f}" stroke="{TK.RULE_STRONG}" class="zero"/>')

    used = set()
    for i, s in enumerate(shown):
        cx = pad_l + slot * i + slot / 2
        p = pts(s)
        hollow = bool(s.get("provisional"))
        hatched = s.get("like_for_like") is False
        out.append(f'<g class="split-step" data-to="{_esc(s.get("to"))}">')
        if not p:
            out.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{zero_y - 8:.1f}"'
                       f' width="{bar_w:.1f}" height="16" fill="url(#{hid})"'
                       f' stroke="{TK.RULE_STRONG}" stroke-width="0.5" class="nullband">'
                       f"<title>not split: CMS gives too little for this year</title></rect>")
        up, down = 0.0, 0.0
        for key in SPLIT_ORDER:
            if key not in p:
                continue
            v = p[key]
            used.add(key)
            if v >= 0:
                y0, y1 = y(up + v), y(up)
                up += v
            else:
                y0, y1 = y(down), y(down + v)
                down += v
            h = max(y1 - y0, 0.8)
            # A surface gap between touching segments, taken out of the segment itself.
            if h > 3:
                y0, h = y0 + 1, h - 2
            colour = SPLIT_COLOURS[key]
            growth = s.get(key)
            tip = (f"{names.get(key, key)} "
                   + (f"{growth * 100:+.1f}% " if growth is not None else "")
                   + f"({_fmt(v, 1)} pts)")
            fill = (f'fill="none" stroke="{colour}" stroke-width="1.2"' if hollow
                    else f'fill="{colour}"')
            out.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{y0:.1f}" width="{bar_w:.1f}"'
                       f' height="{h:.1f}" {fill} class="seg seg-{key}">'
                       f"<title>{_esc(tip)}</title></rect>")
            if hatched and key in ("patients", "intensity"):
                out.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{y0:.1f}"'
                           f' width="{bar_w:.1f}" height="{h:.1f}" fill="url(#{over})"'
                           f' class="nlfl"><title>containers changed: not like for like'
                           f"</title></rect>")
        b = base_by.get((s.get("from"), s.get("to")))
        if b:
            by = y(b["spend"] * 100)
            n_txt = f", {b['n']} brands" if b.get("n") else ""
            out.append(f'<line x1="{cx - bar_w * 0.95:.1f}" y1="{by:.1f}"'
                       f' x2="{cx + bar_w * 0.95:.1f}" y2="{by:.1f}" stroke="{TK.MUTED}"'
                       f' stroke-width="2" class="baseline"><title>'
                       f"{_esc('Tracked median spend ' + format(b['spend'] * 100, '+.1f') + '%' + n_txt)}"
                       f"</title></line>")
        sy = y(s["spend"] * 100)
        out.append(f'<circle cx="{cx:.1f}" cy="{sy:.1f}" r="4"'
                   f' fill="{"none" if hollow else TK.TEXT}" stroke="'
                   f'{TK.TEXT if hollow else TK.GROUND}" stroke-width="2" class="spend">'
                   f"<title>{_esc('Spend ' + format(s['spend'] * 100, '+.1f') + '%')}"
                   f"</title></circle>")
        out.append(_text(cx + bar_w / 2 + 4, sy + 3, value_fmt(s["spend"] * 100), 9,
                         TK.TEXT, "start", MONO))
        span_years = (s.get("to") or 0) - (s.get("from") or 0)
        label = (str(s.get("to")) if span_years == 1
                 else f"{s.get('from')} to {s.get('to')}")
        out.append(_text(cx, height - 8, label, 9, TK.MUTED, "middle", UI))
        out.append("</g>")

    # The legend: every factor drawn, then the dot and the tick, in text tokens.
    lx = pad_l
    for key in SPLIT_ORDER:
        if key not in used:
            continue
        out.append(f'<rect x="{lx:.1f}" y="6" width="9" height="9"'
                   f' fill="{SPLIT_COLOURS[key]}" class="key"/>')
        word = names.get(key, key)
        out.append(_text(lx + 13, 14, word, 9.5, TK.MUTED, "start", UI))
        lx += 13 + len(word) * 4.9 + 14
    out.append(f'<circle cx="{lx + 4:.1f}" cy="10.5" r="3.5" fill="{TK.TEXT}"/>')
    out.append(_text(lx + 12, 14, "spend", 9.5, TK.MUTED, "start", UI))
    lx += 12 + 5 * 5.4 + 14
    if base_by:
        out.append(f'<line x1="{lx:.1f}" y1="10.5" x2="{lx + 12:.1f}" y2="10.5"'
                   f' stroke="{TK.MUTED}" stroke-width="2"/>')
        out.append(_text(lx + 16, 14, "tracked median", 9.5, TK.MUTED, "start", UI))
    out.append("</svg>")
    return "".join(out)


# --- share strip ----------------------------------------------------------------------
def share_strip(segments: Sequence[dict], width: int = 300, height: int = 26,
                label: str = "share strip") -> str:
    """One bar the full width, split in proportion to each segment's count.

    Each segment is {label, value, colour}. Built for a mix that has an order and a
    whole, such as the tiers a brand sits on across a release's formularies, where a
    label column would take a third of a narrow panel. A segment's label is printed in
    it where it fits and always in its tooltip. A segment with no value is left out, not
    drawn as a sliver, and nothing to draw returns an empty string.
    """
    shown = [s for s in segments or [] if s.get("value")]
    total = sum(s["value"] for s in shown)
    if not total:
        return ""
    out = [_svg_open(width, height, label)]
    x = 0.0
    for s in shown:
        w = width * s["value"] / total
        out.append(f'<rect x="{x:.1f}" y="0" width="{max(w, 0.8):.1f}" height="{height}"'
                   f' fill="{s["colour"]}" class="seg"><title>{_esc(s["label"])}: '
                   f'{_esc(_fmt(s["value"], 0))}</title></rect>')
        text = str(s["label"])
        if w >= 9 + 6 * len(text):
            out.append(_text(x + w / 2, height / 2 + 3.5, text, 9.5, TK.GROUND, "middle",
                             MONO, extra=' class="seg-label"'))
        x += w
    out.append("</svg>")
    return "".join(out)


# --- forest ---------------------------------------------------------------------------
def forest(rows: Sequence[dict], width: int = 760, ratio: bool = False,
           value_fmt: Callable[[float], str] = None, label_width: int = 300,
           caption: str = "") -> str:
    """Each row an effect against its comparator with its interval, on one shared axis.

    Each row: {label, value, lo, hi, note?}. ``ratio`` draws a hazard or odds ratio on a
    log axis with its reference rule at 1; otherwise a difference on a linear axis with
    the rule at 0. A row with no value is left off, and a row with no interval is drawn
    as its point alone, never with an invented spread. The estimate and its interval are
    printed at the right, so the geometry is never the only signal. ``caption`` says
    which side favours the drug.
    """
    usable = [r for r in rows if r.get("value") is not None
              and (not ratio or r["value"] > 0)]
    if not usable:
        return ""
    value_fmt = value_fmt or (lambda v: _fmt(v, 2))
    row_h, pad_t, pad_r, pad_b = 22, 22, 150, 24 if caption else 10
    height = int(pad_t + row_h * len(usable) + pad_b)
    t = (lambda v: math.log(v)) if ratio else (lambda v: v)
    ends = [r["value"] for r in usable] + [x for r in usable for x in (r.get("lo"), r.get("hi"))
                                           if x is not None and (not ratio or x > 0)]
    ends.append(1.0 if ratio else 0.0)
    lo_d, hi_d = _domain([t(v) for v in ends], pad=0.08)
    x = _scale((lo_d, hi_d), (label_width, width - pad_r))
    out = [_svg_open(width, height, "effects against their comparators, with intervals")]
    ref = x(t(1.0 if ratio else 0.0))
    if ratio:
        ticks = [v for v in (0.1, 0.2, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 4.0)
                 if lo_d <= math.log(v) <= hi_d]
    else:
        # Round steps of 1, 2 or 5 a power of ten, about four of them across the axis.
        raw = (hi_d - lo_d) / 5 or 1.0
        mag = 10 ** math.floor(math.log10(raw))
        step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
        ticks = [step * k for k in range(math.ceil(lo_d / step), math.floor(hi_d / step) + 1)]
    for tv in ticks:
        gx = x(t(tv)) if ratio else x(tv)
        out.append(f'<line x1="{gx:.1f}" y1="{pad_t - 4}" x2="{gx:.1f}"'
                   f' y2="{height - pad_b}" stroke="{TK.RULE}"/>')
        out.append(_text(gx, pad_t - 9, value_fmt(tv) if ratio else _fmt(tv, 0 if step >= 1
                                                                       else 1), 9,
                         TK.MUTED, "middle", MONO))
    out.append(f'<line x1="{ref:.1f}" y1="{pad_t - 4}" x2="{ref:.1f}" y2="{height - pad_b}"'
               f' stroke="{TK.MUTED}" stroke-dasharray="2 3"/>')
    for i, r in enumerate(usable):
        cy = pad_t + row_h * i + row_h / 2
        out.append(_text(label_width - 10, cy + 3.5, r["label"], 10, TK.TEXT, "end"))
        lo, hi = r.get("lo"), r.get("hi")
        if lo is not None and hi is not None and (not ratio or (lo > 0 and hi > 0)):
            out.append(f'<line x1="{x(t(lo)):.1f}" y1="{cy:.1f}" x2="{x(t(hi)):.1f}"'
                       f' y2="{cy:.1f}" stroke="{TK.TEXT}" stroke-width="1.4"/>')
            for e in (lo, hi):
                out.append(f'<line x1="{x(t(e)):.1f}" y1="{cy - 4:.1f}" x2="{x(t(e)):.1f}"'
                           f' y2="{cy + 4:.1f}" stroke="{TK.TEXT}" stroke-width="1.2"/>')
            span = f" ({value_fmt(lo)} to {value_fmt(hi)})"
        else:
            span = ""
        tip = f'{r["label"]}: {value_fmt(r["value"])}{span}' + (
            f'. {r["note"]}' if r.get("note") else "")
        out.append(f'<rect x="{x(t(r["value"])) - 4:.1f}" y="{cy - 4:.1f}" width="8"'
                   f' height="8" fill="{TK.UP}"><title>{_esc(tip)}</title></rect>')
        out.append(_text(width - pad_r + 10, cy + 3.5, value_fmt(r["value"]) + span, 9.5,
                         TK.TEXT, "start", MONO))
    if caption:
        out.append(_text(label_width, height - 6, caption, 9.5, TK.MUTED, "start"))
    out.append("</svg>")
    return "".join(out)


# --- paired bars ----------------------------------------------------------------------
def paired_bars(rows: Sequence[dict], width: int = 520,
                value_fmt: Callable[[float], str] = None, label_width: int = 170,
                names: tuple = ("drug", "control")) -> str:
    """Each row the drug's figure over its control's, two bars on one axis from zero.

    Each row: {label, value, reference?}. The drug's bar is in the measured colour and
    the control's in the muted one, each with its figure at its end, so colour is never
    the only signal. A row with no drug figure is left off; a missing control draws no
    bar and says so, never a zero.
    """
    usable = [r for r in rows if r.get("value") is not None]
    if not usable:
        return ""
    value_fmt = value_fmt or (lambda v: _fmt(v, 1))
    bar_h, gap, row_h, pad_t, pad_r = 9, 2, 30, 20, 70
    height = int(pad_t + row_h * len(usable) + 4)
    top = max([r["value"] for r in usable]
              + [r["reference"] for r in usable if r.get("reference") is not None])
    x = _scale((0.0, top * 1.05 or 1.0), (label_width, width - pad_r))
    out = [_svg_open(width, height, "the drug's figures against its control's")]
    lx = label_width
    for colour, word in ((TK.UP, names[0]), (TK.MUTED, names[1])):
        out.append(f'<rect x="{lx:.1f}" y="5" width="9" height="9" fill="{colour}"/>')
        out.append(_text(lx + 13, 13, word, 9.5, TK.MUTED))
        lx += 13 + len(word) * 5.4 + 16
    for i, r in enumerate(usable):
        y0 = pad_t + row_h * i + (row_h - 2 * bar_h - gap) / 2
        out.append(_text(label_width - 10, y0 + bar_h + 4, r["label"], 10, TK.TEXT, "end"))
        for j, (v, colour) in enumerate(((r["value"], TK.UP),
                                         (r.get("reference"), TK.MUTED))):
            yy = y0 + j * (bar_h + gap)
            if v is None:
                out.append(_text(label_width + 4, yy + bar_h - 1, f"no {names[1]} figure",
                                 9, TK.MUTED))
                continue
            w = max(x(v) - label_width, 1.2)
            out.append(f'<rect x="{label_width}" y="{yy:.1f}" width="{w:.1f}"'
                       f' height="{bar_h}" fill="{colour}"><title>{_esc(r["label"])},'
                       f' {_esc(names[j])}: {_esc(value_fmt(v))}</title></rect>')
            out.append(_text(label_width + w + 5, yy + bar_h - 1, value_fmt(v), 9,
                             TK.TEXT if j == 0 else TK.MUTED, "start", MONO))
    out.append("</svg>")
    return "".join(out)


# --- date strip -----------------------------------------------------------------------
def date_strip(items: Sequence[dict], start: str, width: int = 760) -> str:
    """Dated events on one horizontal time axis from ``start`` (an ISO date, the day the
    page reads as today) to the last event, with a tick at each year.

    Each item: {date (ISO), label, filled?, note?}. A filled diamond is an event with a
    figure on it, a hollow one an event without; the label sits above or below its mark,
    on whichever of two rows leaves it clear of its neighbour. An item with no date is
    left off.
    """
    import datetime as _dt

    def day(s):
        try:
            return _dt.date.fromisoformat(str(s)[:10])
        except (TypeError, ValueError):
            return None
    t0 = day(start)
    usable = sorted(((day(i.get("date")), i) for i in items if day(i.get("date"))),
                    key=lambda p: p[0])
    if not usable or t0 is None:
        return ""
    t1 = max(usable[-1][0], t0 + _dt.timedelta(days=180))
    pad_l, pad_r, axis_y, height = 16, 16, 58, 112
    x = _scale((0.0, float((t1 - t0).days) or 1.0), (pad_l, width - pad_r))
    px = lambda d: x(float((d - t0).days))  # noqa: E731
    out = [_svg_open(width, height, "dated events on a time axis")]
    out.append(f'<line x1="{pad_l}" y1="{axis_y}" x2="{width - pad_r}" y2="{axis_y}"'
               f' stroke="{TK.RULE_STRONG}"/>')
    for year in range(t0.year + 1, t1.year + 1):
        gx = px(_dt.date(year, 1, 1))
        out.append(f'<line x1="{gx:.1f}" y1="{axis_y - 4}" x2="{gx:.1f}" y2="{axis_y + 4}"'
                   f' stroke="{TK.MUTED}"/>')
        out.append(_text(gx, height - 4, str(year), 9, TK.MUTED, "middle", MONO))
    out.append(_text(pad_l, height - 4, "today", 9, TK.MUTED, "start"))
    ends = {-1: -1e9, 1: -1e9}          # the right edge of the last label on each row
    for i, (d, it) in enumerate(usable):
        cx = px(d)
        filled = bool(it.get("filled"))
        tip = f'{d.strftime("%-d %b %Y")}: {it.get("label") or ""}' + (
            f'. {it["note"]}' if it.get("note") else "")
        out.append(f'<path d="M{cx:.1f},{axis_y - 5} l5,5 l-5,5 l-5,-5 z"'
                   f' fill="{TK.UP if filled else TK.GROUND}" stroke="{TK.UP if filled else TK.MUTED}"'
                   f' stroke-width="1.3"><title>{_esc(tip)}</title></path>')
        text = f'{d.strftime("%b %Y")} {it.get("label") or ""}'.strip()
        w = len(text) * 5.3
        lx = min(max(cx - w / 2, pad_l), width - pad_r - w)
        side = -1 if ends[-1] <= ends[1] else 1
        if ends[side] > lx - 6:
            side = -side
        ends[side] = lx + w
        ly = axis_y - 14 if side == -1 else axis_y + 22
        out.append(f'<line x1="{cx:.1f}" y1="{axis_y + (-5 if side == -1 else 5)}"'
                   f' x2="{cx:.1f}" y2="{ly + (4 if side == -1 else -10):.1f}"'
                   f' stroke="{TK.RULE_STRONG}"/>')
        out.append(_text(lx, ly, text, 9.5, TK.TEXT if filled else TK.MUTED))
    out.append("</svg>")
    return "".join(out)


# --- unit lanes -----------------------------------------------------------
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
UNIT_STEPS = ("day", "week", "month")


def unit_lanes(items: Sequence[dict], lanes: Sequence[dict], start, end,
               step: str = "month", width: int = 440, cap: int = 6,
               today=None, label: str = "events by period") -> str:
    """Dated events as unit marks on a time grid: a row a lane, a column a period, a
    square an event.

    The question it answers is when, and how much of what, at a glance: a list of
    seventy dated rows says neither until it has been read to the end. Each item is
    {date (ISO), lane (a lane's key), tip?, hollow?}; each lane {key, label, colour}.
    ``start`` and ``end`` are dates and both ends are drawn; ``step`` is the width of a
    column, a day, a week or a month.

    A lane is drawn whether or not anything is in it, because an empty Phase 3 lane is a
    finding. A period holding more than ``cap`` events in one lane draws ``cap - 1`` and
    prints the rest as a count, so nothing is dropped unsaid. An item outside the window,
    undated, or in no lane given is left off, and it is the caller's to say so. Each
    mark's ``tip`` is its hover. ``today`` draws a rule at that date where it falls
    inside the window. Empty when nothing falls inside it.
    """
    import datetime as _dt

    def day(value):
        if isinstance(value, _dt.datetime):
            return value.date()
        if isinstance(value, _dt.date):
            return value
        try:
            return _dt.date.fromisoformat(str(value)[:10])
        except (TypeError, ValueError):
            return None

    t0, t1 = day(start), day(end)
    if step not in UNIT_STEPS or not lanes or t0 is None or t1 is None or t1 < t0:
        return ""

    def position(d) -> float:
        """Where a date falls, in columns from the left edge."""
        if step == "month":
            first = _dt.date(d.year, d.month, 1)
            after = _dt.date(d.year + d.month // 12, d.month % 12 + 1, 1)
            whole = (d.year - t0.year) * 12 + d.month - t0.month
            return whole + (d - first).days / (after - first).days
        return (d - t0).days / (7.0 if step == "week" else 1.0)

    count = int(position(t1)) + 1
    keys = [lane["key"] for lane in lanes]
    cells: dict = {}
    for it in items or []:
        d = day(it.get("date"))
        if d is None or d < t0 or d > t1 or it.get("lane") not in keys:
            continue
        cells.setdefault((it["lane"], int(position(d))), []).append(it)
    if not cells:
        return ""

    cap = max(2, int(cap))
    totals = {key: sum(len(v) for (lane, _), v in cells.items() if lane == key)
              for key in keys}
    tallest = {key: max([min(len(v), cap) for (lane, _), v in cells.items()
                         if lane == key] or [1]) for key in keys}
    gutter = min(110.0, max(len(str(lane["label"])) for lane in lanes) * 5.7 + 30)
    pad_r, top, axis = 8.0, 6.0, 18.0
    plot_w = width - gutter - pad_r
    cell_w = plot_w / count
    size = max(3.0, min(9.0, cell_w - 2.0))
    pitch = size + 2.0                       # a mark and the gap of ground above it
    heights = {key: tallest[key] * pitch + 8.0 for key in keys}
    height = top + sum(heights.values()) + axis

    out = [_svg_open(width, int(round(height)), label)]
    y = top
    for lane in lanes:
        key, base = lane["key"], y + heights[lane["key"]] - 4.0
        out.append(f'<line x1="{gutter:.1f}" y1="{base + 2:.1f}" x2="{width - pad_r:.1f}"'
                   f' y2="{base + 2:.1f}" stroke="{TK.RULE}"/>')
        out.append(_text(0, base - 1, lane["label"], 10, TK.MUTED))
        out.append(_text(gutter - 8, base - 1, totals[key], 10,
                         TK.TEXT if totals[key] else TK.MUTED, "end", MONO))
        for (lane_key, col), held in sorted(cells.items(), key=lambda kv: kv[0][1]):
            if lane_key != key:
                continue
            x = gutter + col * cell_w + (cell_w - size) / 2
            drawn = held if len(held) <= cap else held[:cap - 1]
            for n, it in enumerate(drawn):
                my = base - (n + 1) * pitch + 2.0
                colour = lane["colour"]
                paint = (f'fill="{TK.GROUND}" stroke="{colour}" stroke-width="1.2"'
                         if it.get("hollow") else f'fill="{colour}"')
                inset = 0.6 if it.get("hollow") else 0.0
                # The hover takes the whole cell row, so a 5 px square is not the target.
                out.append(
                    f'<g><title>{_esc(it.get("tip") or "")}</title>'
                    f'<rect x="{gutter + col * cell_w:.1f}" y="{my - 1:.1f}"'
                    f' width="{cell_w:.1f}" height="{pitch:.1f}" fill="transparent"/>'
                    f'<rect class="unit" x="{x + inset:.1f}" y="{my + inset:.1f}"'
                    f' width="{size - 2 * inset:.1f}" height="{size - 2 * inset:.1f}" rx="1"'
                    f' {paint}/></g>')
            if len(held) > cap:
                more = len(held) - (cap - 1)
                tips = "; ".join(str(it.get("tip") or "") for it in held[cap - 1:])
                out.append(
                    f'<g><title>{_esc(tips)}</title>'
                    + _text(gutter + col * cell_w + cell_w / 2, base - (cap - 1) * pitch - 1,
                            f"+{more}", 8.5, TK.TEXT, "middle", MONO, extra=' class="more"')
                    + "</g>")
        y += heights[key]

    # The axis: a label wherever one fits, at the start of its period.
    need = 34.0 if step == "month" else 40.0
    every = max(1, int(math.ceil(need / cell_w)))
    axis_y = height - 5
    for col in range(count):
        if step == "month":
            month = (t0.month - 1 + col) % 12
            year = t0.year + (t0.month - 1 + col) // 12
            text = _MONTHS[month] + (f" {year % 100:02d}" if month == 0 or col == 0 else "")
            first_of_year = month == 0
        else:
            d = t0 + _dt.timedelta(days=col * (7 if step == "week" else 1))
            text, first_of_year = f"{d.day} {_MONTHS[d.month - 1]}", False
        x = gutter + col * cell_w
        if first_of_year and col:
            out.append(f'<line x1="{x:.1f}" y1="{top:.1f}" x2="{x:.1f}"'
                       f' y2="{height - axis:.1f}" stroke="{TK.RULE}"/>')
        if col % every == 0 and x + need <= width:
            out.append(_text(x + 1, axis_y, text, 9, TK.MUTED, "start", MONO))
    now = day(today)
    if now is not None and t0 <= now <= t1:
        x = gutter + position(now) * cell_w
        out.append(f'<line class="today" x1="{x:.1f}" y1="{top:.1f}" x2="{x:.1f}"'
                   f' y2="{height - axis:.1f}" stroke="{TK.MUTED}" stroke-dasharray="2 2">'
                   f'<title>today, {now.isoformat()}</title></line>')
    out.append("</svg>")
    return "".join(out)


def countdown_rows(rows: Sequence[dict], window_days: int, width: int = 520) -> str:
    """Dates ending inside a window, one row each, soonest first. Each row:
    {label, days, date_text, note?}. A bar runs from the label for the days left, on a
    scale of the whole window, so a short bar is an end that is close; the date and the
    days left are printed beside it, so the bar is never the only signal."""
    usable = [r for r in rows if r.get("days") is not None and r["days"] >= 0]
    if not usable or window_days <= 0:
        return ""
    pad_l, pad_r, row_h, top = 150, 132, 22, 6
    height = top + row_h * len(usable) + 4
    x0, x1 = pad_l, width - pad_r
    out = [_svg_open(width, height, "dates ending soon")]
    for i, r in enumerate(usable):
        cy = top + row_h * i + row_h / 2
        tip = f'<title>{_esc(r.get("label"))}: {_esc(r.get("note") or "")}</title>'
        out.append(f'<g>{tip}')
        out.append(_text(pad_l - 8, cy + 3.5, _short_label(str(r.get("label") or ""), 22),
                         10, TK.TEXT, "end"))
        out.append(f'<line x1="{x0}" y1="{cy:.1f}" x2="{x1}" y2="{cy:.1f}"'
                   f' stroke="{TK.RULE}"/>')
        w = (x1 - x0) * min(r["days"], window_days) / window_days
        out.append(f'<rect x="{x0}" y="{cy - 4:.1f}" width="{max(w, 2):.1f}" height="8"'
                   f' rx="2" fill="{TK.ORANGE_BOOK}"/>')
        when = "today" if r["days"] == 0 else f'in {r["days"]}d'
        out.append(_text(x1 + 8, cy + 3.5, f'{r.get("date_text") or ""} · {when}', 9.5,
                         TK.MUTED, "start", MONO))
        out.append("</g>")
    out.append("</svg>")
    return "".join(out)


# --- swing bars -----------------------------------------------------------------------
def swing_bars(rows: Sequence[dict], width: int = 520, label_width: int = 150,
               value_fmt: Callable[[float], str] = None, caption: str = "") -> str:
    """Each row a gate's two legs either side of where the book stands now: the loss if
    it fails to the left in the down colour, the gain if it passes to the right in the up
    colour, on one shared axis through nought.

    Each row: {label, down (nought or below), up (nought or above), note?}. Both figures
    are printed at the right, so the bar is never the only signal. A row missing either
    leg is left off: half a swing drawn is a swing misread.
    """
    usable = [r for r in rows if isinstance(r.get("down"), (int, float))
              and isinstance(r.get("up"), (int, float))]
    if not usable:
        return ""
    value_fmt = value_fmt or (lambda v: _fmt(v, 2))
    row_h, pad_t, pad_r, pad_b = 20, 18, 118, 22 if caption else 8
    height = int(pad_t + row_h * len(usable) + pad_b)
    reach = max(max(abs(r["down"]), abs(r["up"])) for r in usable) or 1.0
    x = _scale((-reach * 1.04, reach * 1.04), (label_width, width - pad_r))
    zero = x(0.0)
    out = [_svg_open(width, height, "the loss if each gate fails and the gain if it passes")]
    out.append(_text(label_width, pad_t - 6, "if it fails", 9, TK.MUTED, "start"))
    out.append(_text(width - pad_r, pad_t - 6, "if it passes", 9, TK.MUTED, "end"))
    out.append(f'<line x1="{zero:.1f}" y1="{pad_t - 2}" x2="{zero:.1f}"'
               f' y2="{height - pad_b}" stroke="{TK.MUTED}" stroke-dasharray="2 3"/>')
    for i, r in enumerate(usable):
        cy = pad_t + row_h * i + row_h / 2
        tip = (f'{r["label"]}: {value_fmt(r["down"])} if it fails, '
               f'{value_fmt(r["up"])} if it passes'
               + (f'. {r["note"]}' if r.get("note") else ""))
        out.append(_text(label_width - 8, cy + 3.5, r["label"], 10, TK.TEXT, "end"))
        lx, rx = x(r["down"]), x(r["up"])
        out.append(f'<rect x="{lx:.1f}" y="{cy - 5:.1f}" width="{max(zero - lx, 0.8):.1f}"'
                   f' height="10" fill="{TK.DOWN}" opacity="0.85"><title>{_esc(tip)}</title></rect>')
        out.append(f'<rect x="{zero:.1f}" y="{cy - 5:.1f}" width="{max(rx - zero, 0.8):.1f}"'
                   f' height="10" fill="{TK.UP}" opacity="0.85"><title>{_esc(tip)}</title></rect>')
        out.append(_text(width - pad_r + 8, cy + 3.5,
                         f'{value_fmt(r["down"])} / {value_fmt(r["up"])}', 9, TK.TEXT,
                         "start", MONO))
    if caption:
        out.append(_text(label_width, height - 6, caption, 9, TK.MUTED, "start"))
    out.append("</svg>")
    return "".join(out)


# --- event path -------------------------------------------------------------------------
def event_path(points: Sequence[dict], width: int = 760, height: int = 240,
               y_fmt: Callable[[float], str] = None, caption: str = "") -> str:
    """What shares did after a rule's events, day by day from entry, against the same
    days' placebo: the figure a test leads with.

    Each point: {day, median, q25, q75, placebo?, n}. The rule's median is the line in the
    measured colour, the middle half of its events a band behind it, and the placebo's
    median a dashed muted line, all on the signal's side (above nought is the side the
    rule claims). The last point's figures are printed at the right, so the lines are
    never the only signal. Fewer than two usable points draws nothing.
    """
    usable = [p for p in points if all(isinstance(p.get(k), (int, float))
                                       for k in ("day", "median", "q25", "q75"))]
    if len(usable) < 2:
        return ""
    y_fmt = y_fmt or (lambda v: f"{v * 100:+.1f}%")
    pad_l, pad_r, top, bottom = 52, 120, 14, 26 if caption else 18
    days = [0] + [p["day"] for p in usable]
    values = [0.0]
    for p in usable:
        values += [p["q25"], p["q75"], p["median"]]
        if isinstance(p.get("placebo"), (int, float)):
            values.append(p["placebo"])
    lo, hi = min(values), max(values)
    span = (hi - lo) or 0.01
    lo, hi = lo - span * 0.08, hi + span * 0.08
    x = _scale((0, max(days)), (pad_l, width - pad_r))
    y = _scale((lo, hi), (height - bottom, top))
    out = [_svg_open(width, height, "excess over XBI after the rule's events, against "
                                    "the placebo")]
    for tick in _nice_ticks(lo, hi, 4):
        ty = y(tick)
        out.append(f'<line x1="{pad_l}" y1="{ty:.1f}" x2="{width - pad_r}" y2="{ty:.1f}"'
                   f' stroke="{TK.RULE}"/>')
        out.append(_text(pad_l - 6, ty + 3.5, y_fmt(tick), 9, TK.MUTED, "end", MONO))
    zy = y(0.0)
    out.append(f'<line x1="{pad_l}" y1="{zy:.1f}" x2="{width - pad_r}" y2="{zy:.1f}"'
               f' stroke="{TK.MUTED}" stroke-dasharray="2 3"/>')
    band = ([(x(0), y(0.0))] + [(x(p["day"]), y(p["q75"])) for p in usable]
            + [(x(p["day"]), y(p["q25"])) for p in reversed(usable)])
    out.append('<polygon points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in band)
               + f'" fill="{TK.UP}" opacity="0.14"/>')
    line = [(x(0), y(0.0))] + [(x(p["day"]), y(p["median"])) for p in usable]
    out.append('<polyline points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in line)
               + f'" fill="none" stroke="{TK.UP}" stroke-width="2"/>')
    placebo = [p for p in usable if isinstance(p.get("placebo"), (int, float))]
    if placebo:
        pl = [(x(0), y(0.0))] + [(x(p["day"]), y(p["placebo"])) for p in placebo]
        out.append('<polyline points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in pl)
                   + f'" fill="none" stroke="{TK.MUTED}" stroke-width="1.5"'
                     f' stroke-dasharray="4 3"/>')
    for p in usable:
        tip = (f'day {p["day"]}: median {y_fmt(p["median"])}, middle half '
               f'{y_fmt(p["q25"])} to {y_fmt(p["q75"])}'
               + (f', placebo {y_fmt(p["placebo"])}'
                  if isinstance(p.get("placebo"), (int, float)) else "")
               + f', {p.get("n", 0)} events')
        out.append(f'<circle cx="{x(p["day"]):.1f}" cy="{y(p["median"]):.1f}" r="5"'
                   f' fill="transparent"><title>{_esc(tip)}</title></circle>')
    last = usable[-1]
    out.append(_text(width - pad_r + 8, y(last["median"]) + 3.5,
                     f'rule {y_fmt(last["median"])}', 9.5, TK.UP, "start", MONO))
    if isinstance(last.get("placebo"), (int, float)):
        py = y(last["placebo"])
        if abs(py - y(last["median"])) < 12:
            py += 12 if py >= y(last["median"]) else -12
        out.append(_text(width - pad_r + 8, py + 3.5, f'placebo {y_fmt(last["placebo"])}',
                         9.5, TK.MUTED, "start", MONO))
    out.append(_text(pad_l, height - (12 if caption else 4), "entry", 9, TK.MUTED, "start"))
    out.append(_text(width - pad_r, height - (12 if caption else 4),
                     f'{max(days)} sessions', 9, TK.MUTED, "end"))
    if caption:
        out.append(_text(pad_l, height - 1, caption, 9, TK.MUTED, "start"))
    out.append("</svg>")
    return "".join(out)


def legs_line(points: Sequence[dict], price: Optional[float], width: int = 760,
              value_fmt: Callable[[float], str] = None, caption: str = "") -> str:
    """One gate's outcomes on one line of value per share, with the price on it.

    Each point: {label, value, tone?} where tone is "down", "up" or "now". The price is a
    marker of its own in the flag colour, so a price outside both outcomes reads at a
    glance as outside them. Labels alternate above and below the line so neighbours do not
    print over each other. Nothing usable draws nothing.
    """
    usable = [p for p in points if isinstance(p.get("value"), (int, float))]
    if not usable:
        return ""
    value_fmt = value_fmt or (lambda v: _fmt(v, 2))
    height = 92 if caption else 80
    pad_l, pad_r = 24, 24
    values = [p["value"] for p in usable] + (
        [price] if isinstance(price, (int, float)) else [])
    lo, hi = min(values), max(values)
    span = (hi - lo) or abs(hi) or 1.0
    x = _scale((lo - span * 0.06, hi + span * 0.06), (pad_l, width - pad_r))
    cy = 40
    out = [_svg_open(width, height, "the price against the book's value if the gate fails, "
                                    "now and if it passes")]
    out.append(f'<line x1="{pad_l}" y1="{cy}" x2="{width - pad_r}" y2="{cy}"'
               f' stroke="{TK.RULE_STRONG}" stroke-width="2"/>')
    tones = {"down": TK.DOWN, "up": TK.UP, "now": TK.TEXT}
    ordered = sorted(usable, key=lambda p: p["value"])
    for i, p in enumerate(ordered):
        px_ = x(p["value"])
        colour = tones.get(p.get("tone"), TK.MUTED)
        out.append(f'<circle cx="{px_:.1f}" cy="{cy}" r="5" fill="{colour}">'
                   f'<title>{_esc(p["label"])}: {_esc(value_fmt(p["value"]))}</title>'
                   f'</circle>')
        above = i % 2 == 0
        ty = cy - 12 if above else cy + 20
        out.append(_text(px_, ty, f'{p["label"]} {value_fmt(p["value"])}', 9.5, colour,
                         "middle", MONO))
    if isinstance(price, (int, float)):
        px_ = x(price)
        out.append(f'<line x1="{px_:.1f}" y1="{cy - 22}" x2="{px_:.1f}" y2="{cy + 22}"'
                   f' stroke="{TK.FLAG}" stroke-width="2"><title>price '
                   f'{_esc(value_fmt(price))}</title></line>')
        out.append(_text(px_, cy - 26, f"price {value_fmt(price)}", 10, TK.FLAG, "middle",
                         MONO))
    if caption:
        out.append(_text(pad_l, height - 4, caption, 9, TK.MUTED, "start"))
    out.append("</svg>")
    return "".join(out)
