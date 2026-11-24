"""The Strategy page's markup: pure builders over the API's ``/strategy`` reads.

No Streamlit, no network, no clock. Every figure printed here is one the API sent; this
module formats it and computes nothing. The page itself is ``strategy_page``.

Words matter more than usual here, because the page sits next to the words trade, size
and exit. So every builder says what a figure is (the book's value, a fit count, a
recorded price) and nothing here says buy, sell, target or edge.
"""

from __future__ import annotations

import html
import re

from components import charts as CH
from components import tokens as TK

# Bumped when a builder the lab calls changes, for a server running from a worktree.
REVISION = 2

THEMES = ("growth", "catalysts", "buyouts")
THEME_LABELS = {"growth": "Growth", "catalysts": "Catalysts and volatility",
                "buyouts": "Buyouts"}
HORIZONS = ("day", "swing", "growth")
HORIZON_LABELS = {"day": "Day", "swing": "Swing", "growth": "Growth"}
RISKS = ("low", "medium", "high")
ENGINE_LABELS = {"pharma": "Big pharma", "biotech": "Biotech", "cellgene": "Cell and gene"}
FIT_LABELS = {"area": "area", "platform": "platform", "bought_there": "bought there",
              "needs": "needs", "affordable": "affordable", "late": "late stage"}
SHOWN = 6                # rows named under a figure; the rest fold
FIGURE_ROWS = 10
NO_DATA = "no free data"


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _num(value) -> bool:
    return isinstance(value, (int, float)) and value == value


def usd(value) -> str:
    """$12.3bn, $450m, $8,200 or $12.30; a missing figure says so."""
    if not _num(value):
        return NO_DATA
    sign, v = ("−" if value < 0 else ""), abs(value)
    if v >= 1e9:
        return f"{sign}${v / 1e9:,.1f}bn"
    if v >= 1e6:
        return f"{sign}${v / 1e6:,.0f}m"
    if v >= 1000:
        return f"{sign}${v:,.0f}"
    return f"{sign}${v:,.2f}"


def signed_usd(value) -> str:
    return usd(value) if not _num(value) or value < 0 else "+" + usd(value)


def pct(value, signed: bool = False, decimals: int = 0) -> str:
    if not _num(value):
        return NO_DATA
    text = f"{abs(value) * 100:,.{decimals}f}%"
    if value < 0:
        return "−" + text
    return ("+" + text) if signed else text


def company_href(ticker: str, engine) -> str:
    """Where a row opens: the company on its own engine, the way a shared link does."""
    safe = ticker if re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,11}", str(ticker or "")) else ""
    return f"?ticker={safe}" + (f"&engine={engine}" if engine in ENGINE_LABELS else "")


def pick_href(ticker: str, horizon: str) -> str:
    """Where a ticker in the lab's leads goes: the Hunt tab, with the company drawn on its
    price chart and the leads kept at the same horizon."""
    safe = ticker if re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,11}", str(ticker or "")) else ""
    tab = horizon if horizon in HORIZONS else "swing"
    return f"?engine=strategy&t=hunt&h={tab}&pick={safe}"


def company_cell(row: dict, horizon: str | None = None) -> str:
    """The ticker as a link: on a horizon's tab it draws the company on that tab's chart,
    elsewhere it opens the company on its own engine."""
    if horizon:
        href, tip = pick_href(row["ticker"], horizon), f'Draw {row["ticker"]} on the chart'
    else:
        href, tip = company_href(row["ticker"], row.get("engine")), row.get("name")
    return (f'<a class="sg-tk" href="{esc(href)}" target="_self" title="{esc(tip)}">'
            f'{esc(row["ticker"])}</a>')


def empty_chart_html(horizon: str, line: str | None = None) -> str:
    """The chart's place before a stock is chosen: the frame and its grid, and what to do.
    ``line`` replaces the closing sentence."""
    words = {"day": "the next five sessions", "swing": "two to twelve weeks",
             "growth": "the long view"}.get(horizon, "")
    closing = line or f"This tab reads {words}."
    return ('<div class="sg-empty" role="img" aria-label="price chart, no stock chosen">'
            '<div class="sg-empty-in"><div class="t">Select a stock</div>'
            f'<div class="d">Pick one above, or a ticker in the lists below, to draw its '
            f'price here. {esc(closing)}</div></div></div>')


def risk_chip(risk: dict | None) -> str:
    """The row's risk level, with the facts behind it on hover and in the text for a
    screen reader. Unknown facts are named, so medium is never read as checked."""
    if not risk:
        return ""
    level = risk.get("level") or "medium"
    facts = list(risk.get("reasons") or [])
    if risk.get("unknown"):
        facts.append("not known: " + ", ".join(risk["unknown"]))
    tip = f"{level} risk" + (": " + "; ".join(facts) if facts else "")
    return f'<span class="sg-risk {esc(level)}" title="{esc(tip)}">{esc(level)}</span>'


def short(text: str, limit: int = 90) -> str:
    """A registry title cut at a word, with the cut shown; the whole title is on hover
    where the row carries it."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "…"


def date_text(value) -> str:
    text = str(value or "")
    return text[:10] if text else NO_DATA


# --- the standing lines ---------------------------------------------------------------

def standing_html(payload: dict) -> str:
    """What the page must say above everything it shows: no signal has passed, the
    model's record against the street's, and that this is research and not advice."""
    if not payload:
        return ""
    signals = payload.get("signals") or {}
    parts = [esc(signals.get("line") or ""), esc(payload.get("edge_line") or "")]
    record = (payload.get("record") or {}).get("horizons") or {}
    one = record.get("1m") or {}
    if _num(one.get("model_ic")):
        street = (f" against the street's {one['street_ic']:+.2f}"
                  if _num(one.get("street_ic")) else "")
        days = one.get("independent_days")
        parts.append(f"The model's calls rank one-month returns at an information "
                     f"coefficient of {one['model_ic']:+.2f}{street}"
                     + (f", on {days} independent day{'s' if days != 1 else ''}"
                        if isinstance(days, int) else "") + ".")
    parts.append(esc(payload.get("advice_line") or ""))
    return '<div class="sg-standing">' + " ".join(p for p in parts if p) + "</div>"


def watch_line(watch: dict | None, as_of) -> str:
    """When the book last looked: the refresh's date and the watch's last pass."""
    bits = [f"Gates and values as of {esc(as_of or NO_DATA)}."]
    if watch:
        last = (watch.get("last") or {}).get("started_at") or ""
        sentence = watch.get("last_sentence") or ""
        if watch.get("on") and sentence:
            bits.append(f"The watch looks every {esc(watch.get('every_minutes'))} minutes; "
                        f"last pass {esc(last[:16].replace('T', ' '))} UTC, {esc(sentence)}.")
        elif not watch.get("on"):
            bits.append("The watch is off, so the page is as fresh as the last refresh.")
    return '<div class="byline">' + " ".join(bits) + "</div>"


# --- catalysts and volatility ---------------------------------------------------------

def catalyst_figure(rows: list, n: int = FIGURE_ROWS, width: int = 520) -> str:
    """The gates with the widest swing against the price, each leg as a share of the
    price the last refresh recorded."""
    bars = []
    for r in rows[:n]:
        price = r.get("price")
        if not _num(price) or price <= 0:
            continue
        bars.append({"label": f'{r["ticker"]} {str(r.get("asset") or "")[:16]}',
                     "down": r["if_fails"] / price, "up": r["if_passes"] / price,
                     "note": f'{r.get("gate") or "gate"}, {date_text(r.get("expected_date"))}'})
    return CH.swing_bars(bars, width=width,
                         value_fmt=lambda v: pct(v, signed=True),
                         caption="change in the book's value per share at each leg, "
                                 "against the recorded price")


def catalyst_rows_html(rows: list, horizon: str | None = None) -> str:
    if not rows:
        return ""
    out = ['<div class="sg-list">']
    for r in rows:
        odds = pct(r.get("p_gate")) if _num(r.get("p_gate")) else "odds not set"
        out.append(
            '<div class="sg-row">'
            f'<span class="d">{esc(date_text(r.get("expected_date")))}</span>'
            f'<span class="t">{company_cell(r, horizon)} {esc(r.get("asset") or "")}'
            f' <span class="m">{esc(r.get("gate") or "")}, {esc(odds)}</span></span>'
            f'<span class="v"><span class="dn">{esc(signed_usd(r.get("if_fails")))}</span>'
            f' / <span class="up">{esc(signed_usd(r.get("if_passes")))}</span></span>'
            f'{risk_chip(r.get("risk"))}</div>')
    out.append("</div>")
    return "".join(out)


def unpriced_html(rows: list, horizon: str | None = None) -> str:
    if not rows:
        return ""
    out = ['<div class="sg-list sg-quiet">']
    for r in rows:
        out.append(
            '<div class="sg-row">'
            f'<span class="d">{esc(date_text(r.get("expected_date")))}</span>'
            f'<span class="t">{company_cell(r, horizon)} {esc(short(r.get("title") or r.get("kind") or ""))}</span>'
            f'<span class="v m">not priced</span>{risk_chip(r.get("risk"))}</div>')
    out.append("</div>")
    return "".join(out)


# --- growth ---------------------------------------------------------------------------

def growth_figure(rows: list, width: int = 520) -> str:
    """Revenue growth against the book's twelve-month value gap, a point a company.
    A company the book has not valued has no honest place on the plane and is left off."""
    points = [{"label": r["ticker"], "x": r["revenue_growth"] * 100,
               "y": r["upside_12m"] * 100}
              for r in rows[:40]
              if _num(r.get("revenue_growth")) and _num(r.get("upside_12m"))]
    return CH.scatter(points, width=width, height=240,
                      x_label="revenue growth, % a year",
                      y_label="book value against price, 12 months, %",
                      fmt=lambda v: f"{v:,.0f}")


def growth_rows_html(rows: list, horizon: str, link: bool = True) -> str:
    if not rows:
        return ""
    out = ['<div class="sg-list">']
    for r in rows:
        if horizon == "day":
            lead = esc(r.get("read_at") or "")
            body = esc(r.get("read") or "")
            if r.get("url"):
                body = f'<a href="{esc(r["url"])}" target="_blank" rel="noopener">{body}</a>'
        elif horizon == "swing":
            lead = esc(date_text(r.get("next_date")))
            body = esc(short(r.get("next_event") or ""))
        else:
            lead = esc(pct(r.get("revenue_growth"), signed=True))
            body = (f'revenue {esc(usd(r.get("revenue")))}, loss of exclusivity in five '
                    f'years {esc(pct(r.get("loe_share_5y")))}')
        gap = (f'book {esc(pct(r.get("upside_12m"), signed=True))}'
               if _num(r.get("upside_12m")) else "not valued")
        growth = esc(pct(r.get("revenue_growth"), signed=True))
        out.append(
            '<div class="sg-row">'
            f'<span class="d">{lead}</span>'
            f'<span class="t">{company_cell(r, horizon if link else None)} <span class="m">{body}</span></span>'
            f'<span class="v">{growth if horizon != "growth" else ""}'
            f'{" " if horizon != "growth" else ""}<span class="m">{gap}</span></span>'
            f'{risk_chip(r.get("risk"))}</div>')
    out.append("</div>")
    return "".join(out)


# --- buyouts --------------------------------------------------------------------------

STRIP_MAX = 12           # past this many deals, labels on one axis pile into a smear


def buyout_figure(rows: list, width: int = 520) -> str:
    """Deals on a date axis: a filled mark announced, a hollow one only reported. Past a
    dozen, a square a deal in its month, announced and reported in lanes of their own."""
    dated = [r for r in rows if r.get("date")]
    if not dated:
        return ""
    start = min(r["date"] for r in dated)
    if len(dated) > STRIP_MAX:
        end = max(r["date"] for r in dated)
        lanes = [{"key": "announced", "label": "announced", "colour": TK.UP},
                 {"key": "reported", "label": "reported", "colour": TK.FLAG}]
        items = [{"date": r["date"], "lane": r.get("kind"),
                  "tip": f'{r["ticker"]} / {r.get("counterparty") or ""}, {r["date"]}'}
                 for r in dated]
        return CH.unit_lanes(items, lanes, start, end, step="month", width=width,
                             label="deals by month")
    items = [{"date": r["date"], "label": f'{r["ticker"]} / {str(r.get("counterparty") or "")[:14]}',
              "filled": r.get("kind") == "announced",
              "note": r.get("quote")} for r in dated[:24]]
    return CH.date_strip(items, start, width=width)


def buyout_rows_html(rows: list, horizon: str | None = None) -> str:
    if not rows:
        return ""
    out = ['<div class="sg-list">']
    for r in rows:
        kind = ("announced" if r.get("kind") == "announced"
                else f'reported by {r.get("publisher") or "a publisher"}')
        value = f', {r["value"]}' if r.get("value") else ""
        if (r.get("headlines") or 1) > 1:
            value += (f', {r["headlines"]} headlines naming '
                      f'{r.get("counterparty") or "no party"}')
        quote = esc(r.get("quote") or "")
        if r.get("url"):
            quote = f'<a href="{esc(r["url"])}" target="_blank" rel="noopener">{quote}</a>'
        out.append(
            '<div class="sg-row">'
            f'<span class="d">{esc(r.get("date") or "")}</span>'
            f'<span class="t">{company_cell(r, horizon)} <span class="m">{quote}</span></span>'
            f'<span class="v m">{esc(kind + value)}</span>{risk_chip(r.get("risk"))}</div>')
    out.append("</div>")
    return "".join(out)


def pending_html(rows: list) -> str:
    if not rows:
        return ""
    return ('<div class="byline">Agreed and not completed: '
            + "; ".join(f'{esc(r.get("acquirer"))} for {esc(r.get("target"))} '
                        f'({esc(r.get("asset"))}), agreed {esc(r.get("announced"))}, '
                        f'{esc(r.get("terms"))}' for r in rows) + ".</div>")


# --- the procurement lab --------------------------------------------------------------

def lab_figure(lab: dict, width: int = 980) -> str:
    """The leading targets down the side, every acquirer across, each cell the number of
    the six conditions that hold. The count is printed in the cell; colour repeats it."""
    matrix = (lab or {}).get("matrix") or {}
    rows, cols = matrix.get("targets") or [], matrix.get("acquirers") or []
    if not rows or not cols:
        return ""
    cells = {(t, a): {"count": n, "weight": n / 6, "flagged": False}
             for t, a, n in matrix.get("counts") or []}
    height = max(160, 34 + 26 * len(rows))
    return CH.heatmap_grid(rows, cols, cells, width=width, height=height, flag_note="",
                           zero_is_figure=True,
                           label="conditions met, each target against each acquirer")


def _tick(value) -> str:
    if value is None:
        return '<span class="sg-c unk" title="not known">?</span>'
    return ('<span class="sg-c yes" title="holds">●</span>' if value
            else '<span class="sg-c no" title="does not hold">○</span>')


def lab_rows_html(pairs: list, horizon: str | None = None) -> str:
    if not pairs:
        return ""
    head = "".join(f'<span class="h">{esc(FIT_LABELS[k])}</span>' for k in FIT_LABELS)
    out = ['<div class="sg-lab">',
           f'<div class="sg-lab-row sg-lab-head"><span>target</span><span>acquirer</span>'
           f'<span>lead asset</span>{head}<span class="n">fit</span></div>']
    for p in pairs:
        lead = p.get("lead") or {}
        lead_text = (f'{lead.get("name") or NO_DATA}, {lead.get("stage") or "stage not known"}'
                     f', {lead.get("area") or "area not known"}')
        bought = p.get("bought_in_area") or []
        title = (f'{p["acquirer_name"]}: {p.get("assets_in_area", 0)} assets in the area'
                 + (f'; bought {", ".join(b["counterparty"] for b in bought[:3])}' if bought else "")
                 + (f'; target worth {usd(p.get("market_cap"))}' if _num(p.get("market_cap")) else ""))
        ticks = "".join(_tick((p.get("met") or {}).get(k)) for k in FIT_LABELS)
        out.append(
            '<div class="sg-lab-row">'
            f'<span>{company_cell({"ticker": p["target"], "engine": p.get("target_engine"), "name": p.get("target_name")}, horizon)}'
            f' <span class="m">{esc(usd(p.get("market_cap")))}</span></span>'
            f'<span title="{esc(title)}">{company_cell({"ticker": p["acquirer"], "engine": "pharma", "name": p.get("acquirer_name")}, horizon)}</span>'
            f'<span class="m">{esc(lead_text)}</span>{ticks}'
            f'<span class="n">{p["count"]} of 6</span></div>')
    out.append("</div>")
    return "".join(out)


def lab_reading_html(lab: dict) -> str:
    if not lab:
        return ""
    conditions = "; ".join(f'<b>{esc(FIT_LABELS.get(c["key"], c["key"]))}</b>: {esc(c["words"])}'
                           for c in lab.get("conditions") or [])
    unvalued = lab.get("unvalued_targets") or []
    tail = (f" Left out with no market value on file: {esc(', '.join(unvalued))}."
            if unvalued else "")
    return (f'<div class="byline">{esc(lab.get("reading") or "")} The rule is '
            f'<code>{esc(lab.get("rule"))}</code> in the signal register, status '
            f'{esc(lab.get("status"))}. {conditions}.{tail}</div>')


# --- size and exit --------------------------------------------------------------------

def size_option(row: dict) -> str:
    return (f'{row["ticker"]} {row.get("asset") or ""}, {row.get("gate") or "gate"}, '
            f'{date_text(row.get("expected_date"))}')


def size_html(out: dict | None) -> str:
    """The book's arithmetic for the sum entered, laid out as a short statement with the
    figures in tiles, and the sentence that says what the figures are not."""
    if not out:
        return ""
    if not out.get("ok"):
        return f'<div class="state"><div class="d">{esc(out.get("reason"))}</div></div>'
    settles = {"before": "falls before your exit date",
               "after": "falls after your exit date",
               "inside its window": "is dated to a window your exit date falls inside"}
    exit_text = (f'The gate is dated {esc(date_text(out.get("expected_date")))} '
                 f'({esc(out.get("date_confidence") or "date confidence not stated")})')
    if out.get("exit_by"):
        exit_text += f' and {esc(settles.get(out.get("gate_settles"), "cannot be placed against your date"))}'
    tiles = [("Shares at the recorded price",
              f'{out["shares"]:,.1f} at {usd(out.get("price"))}'),
             ("This asset's book value in them", usd(out.get("book_value_now"))),
             ("If the gate passes", signed_usd(out.get("if_passes"))),
             ("If the gate fails", signed_usd(out.get("if_fails"))),
             ("The book's odds it passes",
              pct(out.get("p_gate")) if _num(out.get("p_gate")) else "not set")]
    cells = "".join(f'<div class="sg-tile"><div class="k">{esc(k)}</div>'
                    f'<div class="v">{esc(v)}</div></div>' for k, v in tiles)
    risk = out.get("risk") or {}
    facts = "; ".join(risk.get("reasons") or []) or "none of the high-risk facts"
    return (f'<div class="sg-size">{cells}</div>'
            f'<div class="byline">{exit_text}. Risk {esc(risk.get("level") or NO_DATA)}: '
            f'{esc(facts)}. {esc(out.get("reading") or "")}</div>')


# --- the Trading board's panels --------------------------------------------------------

def theme_summary(payload: dict, theme: str) -> tuple:
    """(rows, figure builder) for one theme, for a panel on the Trading board or a column
    here, so both draw the same thing."""
    part = ((payload or {}).get("themes") or {}).get(theme) or {}
    return part.get("rows") or [], part
