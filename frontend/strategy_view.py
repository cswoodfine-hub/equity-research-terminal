"""The Strategy page's markup: pure builders over the API's ``/strategy`` reads.

No Streamlit, no network, no clock. Every figure printed here is one the API sent; this
module formats it and computes nothing. The page itself is ``strategy_page``.

Words matter more than usual here, because the page sits next to the words trade, size
and exit. So every builder says what a figure is (the book's value, a fit count, a
recorded price) and nothing here says buy, sell, target or edge.
"""

from __future__ import annotations

import datetime as dt
import html
import math
import re

import odds_text as OT
from components import charts as CH
from components import tokens as TK

# Bumped when a builder the lab calls changes, for a server running from a worktree.
REVISION = 4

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


def tier_suffix(row: dict) -> str:
    """The model audit's tier the book's value is shown under (roadmap R11a), as ", Tier 2"
    after a value; nothing where the row carries none."""
    label = (row or {}).get("tier_label")
    return f", {label}" if label else ""


def tier_sentence(row: dict) -> str:
    """The same tier as a sentence after the figures it labels."""
    label = (row or {}).get("tier_label")
    return f" The model audit grades the book's value {label}." if label else ""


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
            f' <span class="m">{esc(r.get("gate") or "")}, {esc(odds)}'
            f'{esc(tier_suffix(r))}</span></span>'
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
        gap = (f'book {esc(pct(r.get("upside_12m"), signed=True))}{esc(tier_suffix(r))}'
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


# --- the Hunt deck: every signal on one screen --------------------------------------
# The Hunt tab is one grid the height of the window: the biggest moves ahead and the
# price against the book down the first column, then the week, the next twelve weeks and
# the year beside it, each column scrolling on its own. A company with several trials in
# a window is one row, its key trial first, the rest folded under it.

BAND_ROWS = 5            # rows a list shows before its fold
BAND = (("day", "Short term", "this week"),
        ("swing", "Short term", "next 12 weeks"),
        ("growth", "Long term", "12 months and more"))
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
           "Dec")
EXACT = ("confirmed", "stated")     # a day the FDA or the company has set


def day_text(value) -> str:
    """A date at its own precision: 9 Dec 2026, Dec 2027, or 2028."""
    text = str(value or "")
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-(\d{2}))?", text[:10])
    if not m:
        return text or NO_DATA
    year, month, day = m.group(1), int(m.group(2)), m.group(3)
    if not 1 <= month <= 12:
        return year
    return (f"{int(day)} {_MONTHS[month - 1]} {year}" if day
            else f"{_MONTHS[month - 1]} {year}")


def when(value, confidence, guided: bool = False) -> tuple:
    """(text, exact, why): a date as precisely as it is known. A day only where the FDA
    or the company has set one; a registry estimate is a month, because the registry's
    day is when the study's last data is due, not when the results are shared.
    ``guided`` marks a month, quarter or half the company itself has given."""
    text = str(value or "")
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-(\d{2}))?", text[:10])
    if not m or not 1 <= int(m.group(2)) <= 12:
        return day_text(value), False, "no day on file"
    year, month, day = m.group(1), int(m.group(2)), m.group(3)
    conf = str(confidence or "").lower()
    said = "the company's own guidance: "
    if conf == "quarter":
        out = f"Q{(month - 1) // 3 + 1} {year}"
        return out, False, said + out if guided else "the company guides to a quarter, not a day"
    if conf == "half":
        out = f"H{1 if month <= 6 else 2} {year}"
        return out, False, said + out if guided else "the company guides to a half year, not a day"
    if conf == "year":
        return year, False, said + year
    if conf == "mid":
        return f"mid-{year}", False, said + f"mid-{year}"
    if day and conf in EXACT:
        return (f"{int(day)} {_MONTHS[month - 1]} {year}", True,
                "a day set by the FDA or stated by the company")
    out = f"{_MONTHS[month - 1]} {year}"
    if guided:
        return out, False, said + out
    if conf in ("estimated", "month"):
        # A window, never a day: the result follows the registry's date within about 120
        # days (backend readout_dates.RESULT_DAYS), four months on.
        end = month + 4
        last = f"{_MONTHS[(end - 1) % 12]} {int(year) + (end - 1) // 12}"
        same = (end - 1) // 12 == 0
        out = (f"{_MONTHS[month - 1]} to {last}" if same
               else f"{_MONTHS[month - 1]} {year} to {last}")
        return (out, False,
                "the registry's estimate of when the study's last data is collected; "
                "the result follows within about 120 days, on a day companies do not "
                "announce in advance")
    return out, False, "the day is not confirmed"


def payload_today(payloads: dict | None) -> dt.date | None:
    """The day the reads were made, as the API states it: the builders read no clock."""
    for p in (payloads or {}).values():
        try:
            return dt.date.fromisoformat(str((p or {}).get("today") or "")[:10])
        except ValueError:
            continue
    return None


def _when_cell(value, confidence, guided: bool = False, left=None) -> str:
    """The date at its precision. A day the FDA or the company set within the year also
    says how many days are left (``left``, from the API), the figure a decision before
    the event needs."""
    text, exact, why = when(value, confidence, guided)
    mark = " x" if exact else (" g" if guided else "")
    left = left if exact and isinstance(left, int) else None
    if left is not None and 0 <= left <= 365:
        go = "today" if left == 0 else f"{left}d"
        return (f'<span class="d{mark}" title="{esc(f"{why}: {text}, in {left} days")}">'
                f'{esc(" ".join(text.split()[:2]))} <span class="dd">{go}</span></span>')
    return (f'<span class="d{mark}" title="{esc(why)}">'
            f'{esc(text)}</span>')


def event_href(ticker: str, catalyst_id) -> str:
    """Where a trial goes when clicked: the Hunt tab with its card open."""
    safe = ticker if re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,11}", str(ticker or "")) else ""
    cid = catalyst_id if isinstance(catalyst_id, int) else ""
    return f"?engine=strategy&t=hunt&pick={safe}&ev={cid}"


def _ev_link(row: dict, inner: str, cls: str = "sg-ev") -> str:
    """``inner`` as a link to the trial's card, where the trial has a number."""
    if not isinstance(row.get("catalyst_id"), int):
        return inner
    return (f'<a class="{cls}" href="{esc(event_href(row.get("ticker"), row["catalyst_id"]))}" '
            f'target="_self">{inner}</a>')


def _ticker(row: dict, horizon: str) -> str:
    return company_cell(row, horizon)


def _band_row(lead: str, ticker: str, what: str, value: str, tip: str = "",
              value_cls: str = "") -> str:
    return (f'<div class="sg-hr" title="{esc(tip)}">'
            f'<span class="d">{lead}</span>'
            f'<span class="n">{ticker} <span class="w">{what}</span></span>'
            f'<span class="v{" " + value_cls if value_cls else ""}">{value}</span></div>')


def _band_list(title: str, rows: list, total, empty: str, header: str = "",
               shown: int = BAND_ROWS) -> str:
    head = (f'<div class="sg-hsub"><span>{esc(title)}</span>'
            f'<span class="c">{esc(total)}</span></div>')
    if not rows:
        return head + f'<div class="ki-empty">{esc(empty)}</div>'
    first, rest = rows[:shown], rows[shown:]
    body = header + "".join(first)
    if rest:
        body += (f'<details class="sg-hmore"><summary>{len(rest)} more</summary>'
                 + "".join(rest) + "</details>")
    return head + f'<div class="sg-hlist">{body}</div>'


def implied_index(market: dict | None) -> dict:
    """The options' newest read for each event ahead, keyed by the book's catalyst number
    and, where the read carries none, by ticker and month."""
    out = {}
    for m in (market or {}).get("rows") or []:
        if m.get("catalyst_id") is not None:
            out.setdefault(("id", m["catalyst_id"]), m)
        out.setdefault((m.get("ticker"), str(m.get("expected_date") or "")[:7]), m)
    return out


def implied_for(index: dict, row: dict, exact: bool = False) -> dict | None:
    """The read for one event. ``exact`` takes only a read made for this event: the month's
    read is the company's chain, which every trial that month shares."""
    if not index:
        return None
    got = index.get(("id", row.get("catalyst_id")))
    if got or exact:
        return got
    return index.get((row.get("ticker"), str(row.get("expected_date") or "")[:7]))


def implied_words(m: dict | None) -> str:
    """The read in a sentence, for a tooltip: the event's own move, the whole move to the
    expiry, and the implied volatility a year."""
    if not m:
        return "no options read on file for this event"
    parts = []
    if _num(m.get("event_move")):
        parts.append(f'the options price a move of {pct(m["event_move"], decimals=1)} on '
                     f'the event alone')
    else:
        parts.append(f'the event alone cannot be read ({m.get("event_why") or "no figure"})')
    parts.append(f'{pct(m.get("implied_move"), decimals=1)} to the {m.get("expiry")} expiry')
    if _num(m.get("iv")):
        parts.append(f'implied volatility {pct(m["iv"])} a year')
    if _num(m.get("ordinary_vol")):
        parts.append(f'against {pct(m["ordinary_vol"])} on ordinary days')
    when_quoted = str(m.get("quoted_at") or m.get("as_of") or "")[:10]
    return "; ".join(parts) + (f" (quoted {when_quoted})" if when_quoted else "")


# --- events: one row a company, its key trial first ---------------------------------

def _phase_tag(row: dict) -> str:
    label = str(row.get("gate") or row.get("kind") or row.get("catalyst_type") or "").lower()
    if row.get("phase"):
        return f'Ph{row["phase"]}'
    m = re.search(r"phase\s*([1-4])", label)
    if m:
        return f"Ph{m.group(1)}"
    if any(w in label for w in ("pdufa", "fda", "decision", "approval")):
        return "FDA"
    return ""


def ph_class(tag: str) -> str:
    """The tag's colour class: the phase ramp for a phase, FDA blue for a decision,
    violet for a readout. The tag's own text is the second signal."""
    return {"Ph1": "p1", "Ph2": "p2", "Ph3": "p3", "Ph4": "p3", "FDA": "fda",
            "data": "rd"}.get(tag, "")


def _trial_words(row: dict) -> str:
    """The drug and, where the book has no drug for it, the registry's title."""
    if row.get("asset"):
        return str(row["asset"])
    title = re.sub(r"^\s*phase\s*[1-4](?:\s*/\s*[1-4])?\s*,\s*", "", str(row.get("title") or ""),
                   flags=re.I)
    return title or str(row.get("kind") or "event")


def trial_rank(row: dict, implied: dict | None = None) -> tuple:
    """What makes one trial matter more than another, in order: a stake the book prices
    (the gap between passing and failing as a share of the price), then a move the options
    price on this event, then the phase, then a drug the book models. Lower sorts first."""
    stake = row.get("swing_to_price") if _num(row.get("swing_to_price")) else None
    move = (implied_for(implied, row, exact=True) or {}).get("event_move")
    move = move if _num(move) else None
    phase = row.get("phase") or {"Ph3": 3, "Ph2": 2, "Ph1": 1, "Ph4": 4,
                                 "FDA": 5}.get(_phase_tag(row), 0)
    return (stake is None, -(stake or 0.0), move is None, -(move or 0.0), -phase,
            not row.get("asset"), str(row.get("expected_date") or ""))


def _why_key(n: int, key: dict) -> str:
    if n < 2:
        return ""
    if _num(key.get("swing_to_price")):
        return (f"Key trial: the largest stake the book prices among the company's {n} "
                f"trials in this window. ")
    return (f"Key trial of {n} in this window: the book prices none of them, so it is "
            f"ranked by the options, then by phase. ")


def _event_line(row: dict, horizon: str, implied: dict | None, tip_lead: str = "",
                sub: bool = False, chain: bool = False) -> str:
    """One trial: its date at its own precision, the drug, the book's stake and the
    options' move. ``chain`` lets the row borrow the company's chain read for its month."""
    swing = row.get("swing_to_price")
    m = implied_for(implied, row, exact=not chain)
    move = (m or {}).get("event_move")
    tag = _phase_tag(row)
    if _num(swing):
        odds = pct(row.get("p_gate")) if _num(row.get("p_gate")) else "odds not set"
        tip = (f'{row.get("asset") or ""}, {row.get("gate") or "event"} at {odds}. If it '
               f'passes {signed_usd(row.get("if_passes"))} a share, if it fails '
               f'{signed_usd(row.get("if_fails"))}; the gap between the two is '
               f'{pct(swing, decimals=1)} of the price.' + tier_sentence(row))
    else:
        tip = (f'{row.get("title") or row.get("kind") or "event"}: the book prices no gate '
               f'on this trial.')
    who = ("" if sub else
           _ev_link(row, esc(row.get("ticker")), "sg-tk") + " ")
    return (f'<div class="sg-hr ev{" sub" if sub else ""}" '
            f'title="{esc(tip_lead + tip + " " + implied_words(m) + ".")}">'
            f'{_when_cell(row.get("expected_date"), row.get("date_confidence"), row.get("guided"), row.get("days_to"))}'
            f'<span class="n">{who}</span><span class="w">'
            + (f'<span class="ph {ph_class(tag)}">{esc(tag)}</span> ' if tag else "")
            + _ev_link(row, esc(short(_trial_words(row), 48))) + '</span>'
            f'<span class="v a1{"" if _num(swing) else " none"}">'
            f'{esc(pct(swing, decimals=1)) if _num(swing) else "–"}</span>'
            f'<span class="v a2{"" if _num(move) else " none"}">'
            f'{esc(pct(move, decimals=1)) if _num(move) else "–"}</span></div>')


def company_events(part: dict, implied: dict | None = None) -> list:
    """[(ticker, [trials, key first])], companies ordered by their key trial."""
    by = {}
    for r in list(part.get("rows") or []) + list(part.get("unpriced") or []):
        by.setdefault(r.get("ticker"), []).append(r)
    groups = [(t, sorted(rows, key=lambda r: trial_rank(r, implied))) for t, rows in by.items()]
    groups.sort(key=lambda g: trial_rank(g[1][0], implied))
    return groups


def _company_block(ticker: str, trials: list, horizon: str, implied: dict | None) -> str:
    key, rest = trials[0], trials[1:]
    line = _event_line(key, horizon, implied, _why_key(len(trials), key), chain=True)
    if not rest:
        return line
    more = "".join(_event_line(r, horizon, implied, sub=True) for r in rest)
    line = line.replace('</span><span class="w">', f' <span class="sg-n">+{len(rest)}</span>'
                        '</span><span class="w">', 1)
    return (f'<details class="sg-co"><summary>{line}</summary>'
            f'<div class="sg-co-body">{more}</div></details>')


EVENT_HEAD = ('<div class="sg-hr ev h"><span class="d"></span><span class="n"></span>'
              '<span class="w"></span><span class="v a1" title="the book\'s gap between passing and failing, as a '
              'share of the price">book</span>'
              '<span class="v a2" title="one standard deviation of the event alone, from the '
              'option chain">options</span></div>')


def _growth_band_rows(part: dict, horizon: str) -> list:
    out = []
    rows = list(part.get("rows") or [])
    if horizon == "growth":
        # A year out the question is the book against the price: valued companies first,
        # the largest gap first, then the ones the book has not valued.
        rows.sort(key=lambda r: (not _num(r.get("upside_12m")), -(r.get("upside_12m") or 0)))
    for r in rows:
        gap = (f'book {pct(r.get("upside_12m"), signed=True)}{tier_suffix(r)}'
               if _num(r.get("upside_12m")) else "not valued")
        tip = (f'{r.get("name") or r["ticker"]}: revenue {usd(r.get("revenue"))}, growing '
               f'{pct(r.get("revenue_growth"), signed=True)}; {gap} against the price')
        if horizon == "day":
            lead, what = esc(day_text(r.get("read_at"))), esc(short(r.get("read") or "", 60))
        elif horizon == "swing":
            lead = esc(when(r.get("next_date"), r.get("next_confidence"),
                                r.get("next_guided"))[0])
            what = esc(short(r.get("next_event") or "", 60))
        else:
            lead = esc(pct(r.get("revenue_growth"), signed=True))
            what = esc(short(r.get("name") or "", 40))
        value = (esc(pct(r.get("revenue_growth"), signed=True)) if horizon != "growth"
                 else esc(pct(r.get("upside_12m"), signed=True))
                 if _num(r.get("upside_12m")) else "not valued")
        # A year out the cell is the book's value against the price, so it carries the
        # value's tier; the other horizons' cell is revenue growth and the tier is in the tip.
        tier = (f' <span class="m">{esc(r["tier_label"])}</span>'
                if horizon == "growth" and value != "not valued" and r.get("tier_label")
                else "")
        out.append(_band_row(lead, _ticker(r, horizon), what, value + tier, tip,
                             value_cls="" if value != "not valued" else "none"))
    return out


def _deal_band_rows(part: dict, horizon: str) -> list:
    out = []
    for r in part.get("rows") or []:
        kind = ("announced" if r.get("kind") == "announced"
                else f'reported by {r.get("publisher") or "a publisher"}')
        tip = " ".join(x for x in (r.get("quote") or "", r.get("value") or "", f"({kind})") if x)
        out.append(_band_row(esc(day_text(r.get("date"))), _ticker(r, horizon),
                             esc(short(r.get("counterparty") or "no party named", 40)),
                             esc(kind if r.get("kind") == "announced" else "reported"),
                             tip, value_cls="" if r.get("kind") == "announced" else "none"))
    return out


def _empty_words(theme: str, horizon: str) -> str:
    return {
        ("catalysts", "day"): "No dated event in the next five sessions.",
        ("catalysts", "swing"): "No dated event in the next twelve weeks.",
        ("catalysts", "growth"): "No dated event in the next year.",
        ("growth", "day"): "No results were read in the last week.",
        ("growth", "swing"): "No company growing 10% or more has an event in the window.",
        ("growth", "growth"): "No company with $100m of revenue passes the filters.",
        ("buyouts", "day"): "No deal in the last week.",
        ("buyouts", "swing"): "No deal in the look back.",
        ("buyouts", "growth"): "No deal in the look back.",
    }.get((theme, horizon), "Nothing at this horizon.")


def _head(label: str, basis: str) -> str:
    return (f'<div class="sec ki-sec"><span class="sec-label">{esc(label)}</span>'
            f'<span class="sec-basis">{esc(basis)}</span></div>')


EVENT_ROWS = 12          # companies a horizon shows before its fold
SIDE_ROWS = 4            # growth and deal rows before theirs


def sized(trials: list, implied: dict | None) -> bool:
    """True where any of a company's trials carries a stake in the book or an options
    read of its own."""
    return any(_num(r.get("swing_to_price"))
               or _num((implied_for(implied, r, exact=True) or {}).get("event_move"))
               for r in trials)


def _events(rows: list, horizon: str, implied: dict | None, title: str, empty: str,
            shown: int = EVENT_ROWS, fold_all: bool = False) -> str:
    """Companies with a stake or an options read, key trial first; the rest folded under
    one line, so a trial nobody has sized does not push one that is sized off the screen.
    ``fold_all`` folds every company, for a list worth keeping but not reading first."""
    groups = company_events({"rows": rows}, implied)
    trials = sum(len(g) for _t, g in groups)
    count = f"{len(groups)} · {trials} trials" if trials != len(groups) else str(trials)
    if fold_all:
        live, rest = [], groups
        body = (f'<div class="sg-hsub"><span>{esc(title)}</span>'
                f'<span class="c">{esc(count)}</span></div>')
    else:
        live = [(t, g) for t, g in groups if sized(g, implied)]
        rest = [(t, g) for t, g in groups if not sized(g, implied)]
        blocks = [_company_block(t, g, horizon, implied) for t, g in live]
        words = empty if not groups else "None of these carries a stake in the book or an options read."
        body = _band_list(title, blocks, count, words, EVENT_HEAD if blocks else "",
                          shown=shown)
    if rest:
        n = sum(len(g) for _t, g in rest)
        label = (f"Show all {n}" if fold_all else
                 f"{len(rest)} {'company' if len(rest) == 1 else 'companies'} with no stake "
                 f"or options read · {n} {'trial' if n == 1 else 'trials'}")
        body += (f'<details class="sg-hmore sg-unsized"><summary>{esc(label)}</summary>'
                 + EVENT_HEAD + "".join(_company_block(t, g, horizon, implied) for t, g in rest)
                 + "</details>")
    return body


def _quiet(rows: list) -> str:
    """The studies left out, with why: an extension, an access study, or one the settled
    register has read and found to decide nothing."""
    if not rows:
        return ""
    lines = "".join(
        f'<div class="sg-hr" title="{esc(r.get("quiet"))}"><span class="d">'
        f'{esc(when(r.get("expected_date"), r.get("date_confidence"))[0])}</span>'
        f'<span class="n">{esc(r.get("ticker"))} <span class="w">'
        f'{esc(short(r.get("trial_title") or _trial_words(r), 60))}</span></span>'
        f'<span class="v none">left out</span></div>' for r in rows)
    return (f'<details class="sg-hmore sg-quiet"><summary>{len(rows)} left out: extension, '
            f'access and settled studies</summary>{lines}</details>')


def _tier(row: dict) -> int:
    """This week's three kinds of date: a day set by the FDA or the company, the
    company's own period, and the registry's estimate."""
    if (str(row.get("date_confidence") or "").lower() in EXACT
            and len(str(row.get("expected_date") or "")) >= 10):
        return 0
    return 1 if row.get("guided") else 2


def horizon_column_html(payload: dict | None, horizon: str, problem: str | None = None,
                        implied: dict | None = None) -> str:
    """One horizon's column: its head, then events (a row a company, its key trial
    first, the unsized folded), growth and deals as short lists. This week separates a
    day that is set from a month someone guessed."""
    label, basis = next((l, b) for h, l, b in BAND if h == horizon)
    head = _head(label, basis)
    if problem or not payload:
        return head + (f'<div class="ki-empty">This horizon did not load: '
                       f'{esc(problem or "no answer")}.</div>')
    themes = payload.get("themes") or {}
    cat, gro, buy = (themes.get("catalysts") or {}, themes.get("growth") or {},
                     themes.get("buyouts") or {})
    rows = list(cat.get("rows") or []) + list(cat.get("unpriced") or [])
    quiet = [r for r in rows if r.get("quiet")]
    live = [r for r in rows if not r.get("quiet")]
    if horizon == "day":
        tiers = [[r for r in live if _tier(r) == k] for k in (0, 1, 2)]
        events = (
            _events(tiers[0], horizon, implied, "Set for the next 7 days",
                    "No event has a day set by the FDA or the company in the next seven "
                    "days.")
            + _events(tiers[1], horizon, implied, "Company guidance, this month",
                      "No company has guided a result to this month.")
            + (_events(tiers[2], horizon, implied, "Registry estimates, this month", "",
                       fold_all=True) if tiers[2] else ""))
    else:
        events = _events(live, horizon, implied, "Events, key trial first",
                         _empty_words("catalysts", horizon))
    parts = [
        events + _quiet(quiet),
        _band_list({"day": "Results read", "swing": "Growing, with an event",
                    "growth": "Growing, against the book"}[horizon],
                   _growth_band_rows(gro, horizon), len(gro.get("rows") or []),
                   _empty_words("growth", horizon), shown=SIDE_ROWS),
        _band_list("Deals", _deal_band_rows(buy, horizon), len(buy.get("rows") or []),
                   _empty_words("buyouts", horizon), shown=SIDE_ROWS),
    ]
    return head + "".join(f'<div class="sg-hblock">{p}</div>' for p in parts)


# --- the biggest moves ahead: what the options price, with the book's stake beside it --

OPPORTUNITIES = 8
PRICED_OVER_BOOK = 2.0   # the options' move at this multiple of the book's stake is flagged


def _book_stakes(payloads: dict) -> dict:
    """{catalyst_id: the book's row} from every horizon's events, the widest first."""
    out = {}
    for h in ("growth", "swing", "day"):
        for r in (((payloads.get(h) or {}).get("themes") or {}).get("catalysts") or {}).get("rows") or []:
            if r.get("catalyst_id") is not None:
                out.setdefault(r["catalyst_id"], r)
            # The options read and the book's gate can carry different numbers for one
            # event (a PDUFA date and the readout before it), so the month joins them too.
            if _num(r.get("swing_to_price")):
                out.setdefault((r.get("ticker"), str(r.get("expected_date") or "")[:7]), r)
    return out


def _kind(m: dict) -> tuple:
    t = str(m.get("catalyst_type") or "").lower()
    if "pdufa" in t or "decision" in t or "approval" in t:
        return "PDUFA", "FDA"
    if "readout" in t or "data" in t:
        return "data_readout", "data"
    return "catalyst", t or "event"


def _move_line(m: dict, book: dict, n_more: int = 0, sub: bool = False) -> str:
    swing = book.get("swing_to_price")
    _k, label = _kind(m)
    name = book.get("asset") or short(m.get("title") or "", 70)
    ratio = (m["event_move"] / swing) if _num(swing) and swing > 0 else None
    # Two sizes set side by side, not a mispricing: the book's odds are not shown
    # calibrated (odds_calibration), so its stake is its arithmetic (R7).
    flag = (f'<span class="sg-ox" title="the options\' move is {ratio:,.1f} times the book\'s '
            f'stake: two sizes, not an edge">{ratio:,.1f}×</span>'
            if ratio is not None and ratio >= PRICED_OVER_BOOK else "")
    stake = (f"book's stake {pct(swing, decimals=1)}" if _num(swing)
             else "no stake in the book's last call")
    iv = f'IV {pct(m.get("iv"))} a year' if _num(m.get("iv")) else "IV not read"
    tip = f'{m.get("title") or ""}. {implied_words(m)}; {stake}.'
    who = ("" if sub else _ev_link(m, esc(m.get("ticker")), "sg-tk") + " ")
    more = f'<span class="sg-n">+{n_more}</span>' if n_more else ""
    return (f'<div class="sg-hr mv{" sub" if sub else ""}" title="{esc(tip)}">'
            f'{_when_cell(m.get("expected_date"), m.get("date_confidence"), m.get("guided"), m.get("days_to"))}'
            f'<span class="n">{who}{more}</span>'
            f'<span class="w"><span class="ph {ph_class("FDA" if label == "FDA" else "data" if label == "data" else "")}">{esc(label)}</span> '
            f'{_ev_link(m, esc(short(name, 48)))}</span>'
            f'<span class="v a1 b">{esc(pct(m["event_move"], decimals=1))}</span>'
            f'<span class="v a2 f">{flag}</span>'
            f'<span class="v a3 l">{esc(iv.replace(" a year", ""))}</span></div>')


MOVE_HEAD = ('<div class="sg-hr mv h"><span class="d"></span><span class="n"></span>'
             '<span class="w"></span><span class="v a1" title="one standard deviation of '
             'the event alone, from the option chain">move</span><span class="v a2" '
             'title="the options\' move over the book\'s stake, where it is twice or '
             'more: two sizes, not an edge">×stake</span><span class="v a3" title="the chain\'s implied volatility '
             'a year">IV</span></div>')


def opportunities_html(market: dict | None, payloads: dict | None = None,
                       limit: int = OPPORTUNITIES, calibration: dict | None = None) -> str:
    """The events ahead with the largest move the options price on the event alone, a row
    a company: its largest event first and the rest folded under it, with the book's stake
    and the implied volatility beside the move. Sizes, not opportunities: the list ends on
    the calibration line, since the book's odds have not been shown to beat a constant."""
    rows = [m for m in (market or {}).get("rows") or [] if _num(m.get("event_move"))
            and m["event_move"] > 0]
    if not rows:
        return ('<div class="ki-empty">No event ahead has an options read on file: the '
                'scheduled refresh records them each day.</div>')
    stakes = _book_stakes(payloads or {})

    def book_of(m):
        return (stakes.get(m.get("catalyst_id"))
                or stakes.get((m.get("ticker"), str(m.get("expected_date") or "")[:7])) or {})

    by, order = {}, []
    for m in sorted(rows, key=lambda r: (-r["event_move"],
                                         -(book_of(r).get("swing_to_price") or 0))):
        if m.get("ticker") not in by:
            order.append(m.get("ticker"))
        by.setdefault(m.get("ticker"), []).append(m)
    blocks = []
    for t in order[:limit]:
        events = by[t]
        key, rest = events[0], events[1:]
        line = _move_line(key, book_of(key), len(rest))
        if rest:
            more = "".join(_move_line(m, book_of(m), sub=True) for m in rest)
            blocks.append(f'<details class="sg-co"><summary>{line}</summary>'
                          f'<div class="sg-co-body">{more}</div></details>')
        else:
            blocks.append(line)
    tail = ""
    if len(order) > limit:
        tail = (f'<details class="sg-hmore"><summary>{len(order) - limit} more</summary>'
                + "".join(_move_line(by[t][0], book_of(by[t][0])) for t in order[limit:])
                + "</details>")
    return (f'<div class="sg-hlist sg-moves">{MOVE_HEAD}{"".join(blocks)}{tail}</div>'
            f'<div class="byline sg-cal">{esc(OT.caveat(calibration))}</div>')


def _priced_cell(r: dict) -> str:
    """The odds the price pays for, or which side of the two legs the price sits."""
    p_mkt = r.get("p_mkt")
    if _num(p_mkt) and 0 <= p_mkt <= 1:
        return OT.sig2(p_mkt)
    return {"payoff above success": "> pass", "payoff below failure": "< fail"}.get(
        r.get("regime"), "–")


BOOK_GAP_TITLE = "Gates that carry their company"


def book_gap_html(odds: dict | None, limit: int = 6) -> str:
    """The gates that carry a fifth of their company, soonest first, in one line each:
    the book's odds beside the odds the price pays for. A size and a reading of the
    price, never an opportunity: until the book's gate odds are shown to beat a constant
    the list ends on the calibration line (R7)."""
    rows = sorted((odds or {}).get("rows") or [],
                  key=lambda r: str(r.get("expected_date") or "9999"))
    caveat = f'<div class="byline sg-cal">{esc(OT.caveat((odds or {}).get("calibration")))}</div>'
    if not rows:
        return _band_list(BOOK_GAP_TITLE, [], 0,
                          "No gate carries a fifth of its company.")
    out = []
    for r in rows:
        p_mkt = r.get("p_mkt")
        priced = (OT.sig2(p_mkt) if _num(p_mkt) and 0 <= p_mkt <= 1
                  else {"payoff above success": "more than full success",
                        "payoff below failure": "less than failure"}.get(
                            r.get("regime"), "a figure outside the legs"))
        tip = (f'{r.get("asset_name") or "a gate"}: the book holds {OT.sig2(r.get("p_book"))}; '
               f'the price pays for {priced}. The gate swings {pct(r.get("share"))} of the '
               f'book\'s value. A size and a reading, not an edge.')
        aid = r.get("asset_id") if isinstance(r.get("asset_id"), int) else ""
        safe = r.get("ticker") if re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,11}", str(r.get("ticker") or "")) else ""
        href = esc(f"?engine=strategy&t=gates&g={safe}-{aid}")
        out.append(
            f'<div class="sg-hr gp" title="{esc(tip)}">'
            f'{_when_cell(r.get("expected_date"), r.get("date_confidence"))}'
            f'<span class="n"><a class="sg-tk" href="{href}" target="_self">'
            f'{esc(r.get("ticker"))}</a></span><span class="w">'
            f'{esc(short(r.get("asset_name") or "", 36))}</span>'
            f'<span class="v a1">{esc(OT.sig2(r.get("p_book")))}</span>'
            f'<span class="v a2{"" if _num(p_mkt) and 0 <= p_mkt <= 1 else " none"}">'
            f'{esc(_priced_cell(r))}</span></div>')
    head = ('<div class="sg-hr gp h"><span class="d"></span><span class="n"></span>'
            '<span class="w"></span><span class="v a1" title="the book\'s odds, its '
            'arithmetic, not shown calibrated">book</span>'
            '<span class="v a2" title="the odds the price pays for, with the rest of the '
            'company taken out; > pass where the price is above full success, < fail where it is below failure">price</span>'
            '</div>')
    return _band_list(BOOK_GAP_TITLE, out, len(rows), "", head, shown=limit) + caveat


def firing_line(firing: dict | None) -> str:
    rows = (firing or {}).get("rows") or []
    live = (firing or {}).get("rules_live")
    if not rows:
        return (f'<div class="sg-hsub"><span>Firing now</span><span class="c">0</span></div>'
                f'<div class="ki-empty">No live rule fired in the last 30 days'
                f'{f" ({live} live)" if isinstance(live, int) else ""}.</div>')
    out = [_band_row(esc(day_text(r.get("day"))),
                     f'<span class="sg-tk">{esc(r.get("ticker"))}</span>',
                     esc(short(r.get("words") or "", 60)), esc(r.get("status") or ""),
                     r.get("words") or "") for r in rows]
    return _band_list("Firing now", out, len(rows), "")


# --- the next 90 days on one line ---------------------------------------------------------

TIMELINE_DAYS = 90
_PERIOD_MONTHS = {"month": 1, "quarter": 3, "half": 6, "mid": 4, "year": 12}


def period_span(value, confidence) -> tuple | None:
    """(first day, last day) of a company's period, held as its last day."""
    try:
        end = dt.date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None
    months = _PERIOD_MONTHS.get(str(confidence or "").lower())
    if not months:
        return None
    back = end.year * 12 + end.month - months
    return dt.date(back // 12, back % 12 + 1, 1), end


def _timeline_events(payloads: dict, market: dict | None) -> list:
    """Every dated event the horizons and the options hold, once each, with its size:
    the larger of the book's stake and the options' move."""
    moves = {m.get("catalyst_id"): m for m in (market or {}).get("rows") or []
             if m.get("catalyst_id") is not None}
    out = {}
    for h in ("day", "swing", "growth"):
        cat = (((payloads or {}).get(h) or {}).get("themes") or {}).get("catalysts") or {}
        for r in list(cat.get("rows") or []) + list(cat.get("unpriced") or []):
            if r.get("quiet") or r.get("catalyst_id") is None:
                continue
            out.setdefault(r["catalyst_id"], dict(r))
    for cid, m in moves.items():
        row = out.setdefault(cid, {"catalyst_id": cid, "ticker": m.get("ticker"),
                                   "asset": None, "title": m.get("title"),
                                   "expected_date": m.get("expected_date"),
                                   "date_confidence": m.get("date_confidence"),
                                   "guided": m.get("guided")})
        row["event_move"] = m.get("event_move")
    for r in out.values():
        sizes = [v for v in (r.get("swing_to_price"), r.get("event_move")) if _num(v)]
        r["size"] = max(sizes) if sizes else None
    return list(out.values())


def timeline_svg(payloads: dict, market: dict | None, today: dt.date | None = None,
                 width: int = 1400, height: int = 48) -> str:
    """The next 90 days on one line. A dot is a day set for an event, FDA blue where the
    FDA set it and paper white where the company did, sized by the larger of the book's
    stake and the options' move; a hollow dot is unsized. A bar above the line is a
    company's own period ending inside the 90 days, its events counted. Registry
    estimates are left off, since their day is when the last data is collected."""
    today = today or payload_today(payloads)
    if today is None:
        return ""
    last = today + dt.timedelta(days=TIMELINE_DAYS)
    left, right, axis = 96, width - 70, 28
    span = (right - left) / TIMELINE_DAYS

    def x(day):
        return left + (day - today).days * span

    parts = [f'<text x="0" y="{axis + 3}" class="tl-k">NEXT 90 DAYS</text>',
             f'<line x1="{left}" y1="{axis}" x2="{right}" y2="{axis}" class="tl-ax"/>']
    for i in range(0, TIMELINE_DAYS + 1):
        day = today + dt.timedelta(days=i)
        if i == 0:
            parts.append(f'<line x1="{x(day):.1f}" y1="{axis - 7}" x2="{x(day):.1f}" '
                         f'y2="{axis + 7}" class="tl-now"/>'
                         f'<text x="{x(day):.1f}" y="{height - 2}" class="tl-m" '
                         f'text-anchor="middle">TODAY</text>')
        elif day.day == 1:
            parts.append(f'<line x1="{x(day):.1f}" y1="{axis - 5}" x2="{x(day):.1f}" '
                         f'y2="{axis + 5}" class="tl-ax"/>'
                         f'<text x="{x(day) + 3:.1f}" y="{axis - 7}" class="tl-m">'
                         f'{_MONTHS[day.month - 1].upper()}</text>')
        elif day.weekday() == 0:
            parts.append(f'<line x1="{x(day):.1f}" y1="{axis - 2}" x2="{x(day):.1f}" '
                         f'y2="{axis + 2}" class="tl-wk"/>')
    events = _timeline_events(payloads, market)
    periods, dots = {}, []
    for r in events:
        conf = str(r.get("date_confidence") or "").lower()
        text = str(r.get("expected_date") or "")
        if conf in EXACT and len(text) >= 10:
            d = dt.date.fromisoformat(text[:10])
            if today <= d <= last:
                dots.append((d, r))
        elif r.get("guided"):
            # A period is drawn where it ends inside the 90 days: one running past them
            # says nothing about which weeks are busy.
            got = period_span(text, conf)
            if got and today <= got[1] <= last:
                periods.setdefault((max(got[0], today), got[1],
                                    when(text, conf, True)[0]), []).append(r)
    for i, ((a, b, name), rows) in enumerate(sorted(periods.items(), key=lambda k: k[0][:2])):
        y = 7 - (i % 2) * 5
        tip = f"{name}, the companies' own guidance: " + "; ".join(
            f'{r.get("ticker")} {_trial_words(r)}' for r in rows[:12]) + (
            f" and {len(rows) - 12} more" if len(rows) > 12 else "")
        parts.append(f'<g class="tl-p"><title>{esc(tip)}</title>'
                     f'<rect x="{x(a):.1f}" y="{y}" width="{max(x(b) - x(a), 3):.1f}" '
                     f'height="3"/><text x="{x(b) + 5:.1f}" y="{y + 4}" class="tl-c">'
                     f'{esc(name)} · {len(rows)} guided</text></g>')
    dots.sort(key=lambda t: -(t[1].get("size") or 0))
    for d, r in reversed(dots):     # smallest first, so a large dot is drawn on top
        size = r.get("size")
        rad = 2.5 + 6.5 * math.sqrt(min(size, 0.8) / 0.8) if _num(size) else 2.5
        fda = _phase_tag(r) == "FDA" or "pdufa" in str(r.get("kind") or r.get("title") or "").lower()
        tip = (f'{r.get("ticker")} {_trial_words(r)}: {day_text(d.isoformat())}, in '
               f'{(d - today).days} days, {"set by the FDA" if fda else "stated by the company"}'
               + (f'; the larger of the book\'s stake and the options\' move is '
                  f'{pct(size, decimals=1)}' if _num(size) else "; no stake or options read"))
        cls = "tl-d " + ("fda" if fda else "co") + ("" if _num(size) else " none")
        parts.append(f'<a href="{esc(event_href(r.get("ticker"), r.get("catalyst_id")))}" '
                     f'target="_self"><circle cx="{x(d):.1f}" cy="{axis}" r="{rad:.1f}" '
                     f'class="{cls}"><title>{esc(tip)}</title></circle></a>')
    named, labelled = set(), 0
    for d, r in dots:               # the eight largest carry their ticker, once a day
        if labelled >= 8 or not _num(r.get("size")) or (d, r.get("ticker")) in named:
            continue
        named.add((d, r.get("ticker")))
        labelled += 1
        parts.append(f'<text x="{x(d):.1f}" y="{axis + 16}" text-anchor="middle" '
                     f'class="tl-t">{esc(r.get("ticker"))}</text>')
    return (f'<svg class="sg-line" viewBox="0 0 {width} {height}" width="100%" '
            f'preserveAspectRatio="xMinYMid meet" role="img" aria-label="Dated events in '
            f'the next 90 days">{"".join(parts)}</svg>')


# --- one trial's card: what you need before the event -------------------------------------

def _date_words(row: dict) -> str:
    conf = str(row.get("date_confidence") or "").lower()
    text, exact, _why = when(row.get("expected_date"), conf, row.get("guided"))
    left = row.get("days_to")
    if exact:
        who = "set by the FDA" if _phase_tag(row) == "FDA" else "stated by the company"
        return f"{text}, {who}" + (f", in {left} days" if left is not None and left >= 0 else "")
    if row.get("guided"):
        return f"{text}, the company's own guidance"
    return (f"{text}, the registry's estimate of when the study's last data is collected; "
            f"results follow on a day no company announces in advance")


def record_words(cal: dict | None, phase) -> str:
    """The book's record on readouts like this one, from the calibration: how many signed
    readouts at the phase, the median one-day move against the benchmark, and how often
    the share moved further than the stake the book had recorded."""
    rows = [r for r in (cal or {}).get("rows") or [] if _num(r.get("reaction"))]
    same = [r for r in rows if phase and r.get("phase") == phase] or rows
    if not same:
        return "No signed readout with a measured move is on file yet."
    moves = sorted(abs(r["reaction"]) for r in same)
    median = moves[len(moves) // 2] if len(moves) % 2 else (
        moves[len(moves) // 2 - 1] + moves[len(moves) // 2]) / 2
    priced = [r for r in same if _num(r.get("book_move"))]
    beyond = sum(1 for r in priced if abs(r["reaction"]) > abs(r["book_move"]))
    which = f"at Phase {phase}" if phase and same is not rows else "of every kind"
    out = (f"{len(same)} signed readouts {which} with a measured move: median one-day "
           f"move against the benchmark {pct(median, decimals=1)}.")
    if priced:
        out += (f" The book had a stake on {len(priced)}; the share moved further than "
                f"the stake on {beyond}.")
    return out + " The book's stake has not ranked realised moves, so read it as a size."


def verdict_words(stake, move) -> str:
    """The row in one line: which side sees the larger move."""
    if _num(stake) and _num(move) and stake > 0:
        r = move / stake
        if r >= PRICED_OVER_BOOK:
            return f"The options price {r:,.1f}× the book's stake: the market expects far more than the book."
        if r <= 1 / PRICED_OVER_BOOK:
            return f"The book's stake is {1 / r:,.1f}× the options' move: the book sees more riding on it than the market."
        return "The book and the options size this event alike."
    if _num(stake):
        return "Only the book sizes this event: no options read is on file."
    if _num(move):
        return "Only the options size this event: the book prices no gate on it."
    return "Neither the book nor the options size this event."


def _kpi(label: str, value, note: str = "") -> str:
    """One cell of the card's strip: a micro label over a mono figure, a missing figure
    drawn as a dash in Slate."""
    have = value not in (None, "")
    return (f'<div class="sg-k"><span class="k">{esc(label)}</span>'
            f'<span class="f{"" if have else " none"}">{esc(value if have else "–")}</span>'
            + (f'<span class="m">{esc(note)}</span>' if note else "") + '</div>')


def event_card_html(row: dict, move: dict | None, cal: dict | None) -> str:
    """One trial before its event: the verdict, four figures, then when and on whose
    word, what the book has riding on it, what the options charge, and how readouts like
    it have gone."""
    stake = row.get("swing_to_price")
    em = (move or {}).get("event_move")
    tag = _phase_tag(row)
    trial = row.get("trial_title") or row.get("trial") or row.get("title") or ""
    note, url = row.get("date_note"), row.get("date_url")
    src = (f' <a href="{esc(url)}" target="_blank" rel="noopener">Source</a>' if url else "")
    said = (f'<blockquote class="sg-cq">{esc(short(note, 320))}</blockquote>' if note else "")
    if _num(stake):
        odds = (f'Odds {pct(row.get("p_gate"))}. ' if _num(row.get("p_gate"))
                else "The book sets no odds on this gate. ")
        book = (f'{odds}If it passes {signed_usd(row.get("if_passes"))} a share, if it '
                f'fails {signed_usd(row.get("if_fails"))}, against a price of '
                f'{usd(row.get("price"))}.' + tier_sentence(row))
    else:
        book = "The book prices no gate on this trial."
    if _num(em):
        opts = (f'{pct(move.get("implied_move"), decimals=1)} to the {move.get("expiry")} '
                f'expiry, implied volatility {pct(move.get("iv"))} a year. Quoted '
                f'{str(move.get("quoted_at") or move.get("as_of") or "")[:10]}.')
    else:
        opts = "No options read for this event is on file."
    left = row.get("days_to")
    ratio = (em / stake) if _num(stake) and _num(em) and stake > 0 else None
    strip = (_kpi("Days left", left if isinstance(left, int) and left >= 0 else None,
                  "" if isinstance(left, int) else "no set day")
             + _kpi("Book stake", pct(stake, decimals=1) if _num(stake) else None)
             + _kpi("Options move", pct(em, decimals=1) if _num(em) else None)
             + _kpi("Options ÷ book", f"{ratio:,.1f}×" if ratio is not None else None))
    head = (f'<div class="sg-ch"><span class="sg-ct">{esc(row.get("ticker"))}</span>'
            f'<span class="sg-cn">{esc(_trial_words(row))}</span>'
            + (f'<span class="ph {ph_class(tag)}">{esc(tag)}</span>' if tag else "")
            + '</div>')
    return (f'<div class="sg-card">{head}'
            f'<div class="sg-cs">{esc(short(trial, 160))}</div>'
            f'<div class="sg-cv">{esc(verdict_words(stake, em))}</div>'
            f'<div class="sg-kpi">{strip}</div>'
            f'<dl><dt>When</dt><dd>{esc(_date_words(row))}.{src}{said}</dd>'
            f'<dt>Book</dt><dd>{esc(book)}</dd>'
            f'<dt>Options</dt><dd>{esc(opts)}</dd>'
            f'<dt>Record</dt><dd>{esc(record_words(cal, row.get("phase")))}</dd>'
            f'<dt>Timing</dt><dd>The move lands within minutes of the news, so the choice '
            f'is whether to hold before the date, not to chase after it. Research, not '
            f'advice.</dd></dl></div>')


def deck_html(payloads: dict, problems: dict | None = None, market: dict | None = None,
              odds: dict | None = None, firing: dict | None = None) -> str:
    """The whole Hunt tab in one grid: the moves and the price against the book in the
    first column, the three horizons beside them."""
    problems = problems or {}
    implied = implied_index(market)
    n_moves = len({m.get("ticker") for m in (market or {}).get("rows") or []
                   if _num(m.get("event_move")) and m["event_move"] > 0})
    first = (f'<section class="sg-cell sg-c1">'
             f'{_head("Biggest moves ahead", f"options · {n_moves}")}'
             f'{opportunities_html(market, payloads, calibration=(odds or {}).get("calibration"))}'
             f'<div class="sg-hblock">{book_gap_html(odds)}</div>'
             f'<div class="sg-hblock">{firing_line(firing)}</div></section>')
    cols = "".join(f'<section class="sg-cell">'
                   f'{horizon_column_html(payloads.get(h), h, problems.get(h), implied)}'
                   f'</section>' for h, _l, _b in BAND)
    return (f'<div class="sg-linebox">{timeline_svg(payloads, market)}</div>'
            f'<div class="sg-deck">{first}{cols}</div>')


def horizons_band_html(payloads: dict, problems: dict | None = None,
                       market: dict | None = None) -> str:
    """The three horizons alone, for a page with no room for the first column."""
    problems = problems or {}
    implied = implied_index(market)
    cells = "".join(f'<section class="sg-cell">'
                    f'{horizon_column_html(payloads.get(h), h, problems.get(h), implied)}'
                    f'</section>' for h, _l, _b in BAND)
    return f'<div class="sg-deck sg-deck3">{cells}</div>'


DECK_LEGEND = ("A day appears only where the FDA or the company has set one (in bold). "
               "A month, quarter or half in full colour is the company's own guidance; "
               "one in grey is the registry's estimate of when the study's last data is "
               "collected, since results come on a day no company announces in advance. "
               "Book: the gap between passing and "
               "failing as a share of the price. Options and move: one standard deviation "
               "of the event alone. A size, not a direction or an edge: {calibration} "
               "+N opens a company's other trials; a ticker or a drug opens "
               "the trial's card. A set day shows the days left. The line above the "
               "columns is the next 90 days: a dot a set day, sized by the larger of the "
               "book's stake and the options' move, a bar a company's period ending in "
               "them. Extension, access and settled studies are left out and listed; "
               "companies with neither a stake nor an options read are folded. "
               "Research, not advice.")


def deck_legend(calibration: dict | None = None) -> str:
    """The deck's legend with the live calibration line (odds_calibration) where the
    fixed figure stood: the book's stakes are sizes until its odds beat a constant."""
    return DECK_LEGEND.format(calibration=OT.caveat(calibration))

DECK_SHORT = ("Bold dates are set by the FDA or the company, dark ones guided by the "
              "company, grey ones the registry's estimate. Sizes, not directions. Research, not advice. More on the figures")
