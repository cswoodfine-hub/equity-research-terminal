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


# --- the signals band: every horizon on one screen -----------------------------------
# The Hunt tab reads like Key insights: one grid, a column a horizon, each column a set of
# short dated lists in the Key insights row (date, name, one figure), so the week, the
# quarter and the year sit side by side instead of behind a toggle.

BAND_ROWS = 5            # rows a list shows before its fold
BAND = (("day", "Short term", "this week"),
        ("swing", "Short term", "next 12 weeks"),
        ("growth", "Long term", "12 months and more"))
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
           "Dec")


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


def _ticker(row: dict, horizon: str) -> str:
    return company_cell(row, horizon)


def _band_row(lead: str, ticker: str, what: str, value: str, tip: str = "",
              estimated: bool = False, value_cls: str = "") -> str:
    mark = '<i title="not confirmed by the company">○</i>' if estimated else ""
    return (f'<div class="sg-hr" title="{esc(tip)}">'
            f'<span class="d">{mark}{lead}</span>'
            f'<span class="n">{ticker} <span class="w">{what}</span></span>'
            f'<span class="v{" " + value_cls if value_cls else ""}">{value}</span></div>')


def _band_list(title: str, rows: list, total: int, empty: str, header: str = "") -> str:
    head = (f'<div class="sg-hsub"><span>{esc(title)}</span>'
            f'<span class="c">{total}</span></div>')
    if not rows:
        return head + f'<div class="ki-empty">{esc(empty)}</div>'
    shown, rest = rows[:BAND_ROWS], rows[BAND_ROWS:]
    body = header + "".join(shown)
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


def implied_for(index: dict, row: dict) -> dict | None:
    if not index:
        return None
    return (index.get(("id", row.get("catalyst_id")))
            or index.get((row.get("ticker"), str(row.get("expected_date") or "")[:7])))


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
    when = str(m.get("quoted_at") or m.get("as_of") or "")[:10]
    return "; ".join(parts) + (f" (quoted {when})" if when else "")


def _event_row(lead: str, ticker: str, what: str, book: str, options: str, tip: str,
               estimated: bool, book_cls: str, options_cls: str) -> str:
    mark = '<i title="not confirmed by the company">○</i>' if estimated else ""
    return (f'<div class="sg-hr ev" title="{esc(tip)}">'
            f'<span class="d">{mark}{lead}</span>'
            f'<span class="n">{ticker} <span class="w">{what}</span></span>'
            f'<span class="v{" " + book_cls if book_cls else ""}">{book}</span>'
            f'<span class="v{" " + options_cls if options_cls else ""}">{options}</span></div>')


EVENT_HEAD = ('<div class="sg-hr ev h"><span></span><span></span>'
              '<span class="v" title="the book\'s gap between passing and failing, as a '
              'share of the price">book</span>'
              '<span class="v" title="one standard deviation of the event alone, from the '
              'option chain">options</span></div>')


def _catalyst_band_rows(part: dict, horizon: str, implied: dict | None = None) -> list:
    rows = list(part.get("rows") or [])
    if horizon == "growth":
        # A year out, what matters is how much rides on the event, not which comes first.
        rows.sort(key=lambda r: -(r.get("swing_to_price") or 0))
    out = []
    for r in rows:
        odds = pct(r.get("p_gate")) if _num(r.get("p_gate")) else "odds not set"
        tip = (f'{r.get("name") or r["ticker"]}: {r.get("asset") or ""}, '
               f'{r.get("gate") or "event"} at {odds}. If it passes '
               f'{signed_usd(r.get("if_passes"))} a share, if it fails '
               f'{signed_usd(r.get("if_fails"))}; the book\'s gap between the two is '
               f'{pct(r.get("swing_to_price"), decimals=1)} of the price.')
        swing = r.get("swing_to_price")
        m = implied_for(implied, r)
        move = (m or {}).get("event_move")
        out.append(_event_row(
            esc(day_text(r.get("expected_date"))), _ticker(r, horizon),
            esc(short(r.get("asset") or "", 40)),
            esc(pct(swing, decimals=1)) if _num(swing) else "–",
            esc(pct(move, decimals=1)) if _num(move) else "–",
            tip + " " + implied_words(m) + ".",
            (r.get("date_confidence") or "") != "confirmed",
            "" if _num(swing) else "none", "" if _num(move) else "none"))
    for r in part.get("unpriced") or []:
        m = implied_for(implied, r)
        move = (m or {}).get("event_move")
        out.append(_event_row(
            esc(day_text(r.get("expected_date"))), _ticker(r, horizon),
            esc(short(r.get("title") or r.get("kind") or "", 40)), "–",
            esc(pct(move, decimals=1)) if _num(move) else "–",
            "a dated event with no priced gate in the book; " + implied_words(m) + ".",
            True, "none", "" if _num(move) else "none"))
    return out


def _growth_band_rows(part: dict, horizon: str) -> list:
    out = []
    rows = list(part.get("rows") or [])
    if horizon == "growth":
        # A year out the question is the book against the price: valued companies first,
        # the largest gap first, then the ones the book has not valued.
        rows.sort(key=lambda r: (not _num(r.get("upside_12m")), -(r.get("upside_12m") or 0)))
    for r in rows:
        gap = (f'book {pct(r.get("upside_12m"), signed=True)}'
               if _num(r.get("upside_12m")) else "not valued")
        tip = (f'{r.get("name") or r["ticker"]}: revenue {usd(r.get("revenue"))}, growing '
               f'{pct(r.get("revenue_growth"), signed=True)}; {gap} against the price')
        if horizon == "day":
            lead, what = esc(day_text(r.get("read_at"))), esc(short(r.get("read") or "", 60))
        elif horizon == "swing":
            lead = esc(day_text(r.get("next_date")))
            what = esc(short(r.get("next_event") or "", 60))
        else:
            lead = esc(pct(r.get("revenue_growth"), signed=True))
            what = esc(short(r.get("name") or "", 40))
        value = (esc(pct(r.get("revenue_growth"), signed=True)) if horizon != "growth"
                 else esc(pct(r.get("upside_12m"), signed=True))
                 if _num(r.get("upside_12m")) else "not valued")
        out.append(_band_row(lead, _ticker(r, horizon), what, value, tip,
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


def horizon_column_html(payload: dict | None, horizon: str, problem: str | None = None,
                        implied: dict | None = None) -> str:
    """One horizon's column: its head, then events, growth and deals as short lists."""
    label, basis = next((l, b) for h, l, b in BAND if h == horizon)
    head = (f'<div class="sec ki-sec"><span class="sec-label">{esc(label)}</span>'
            f'<span class="sec-basis">{esc(basis)}</span></div>')
    if problem or not payload:
        return head + (f'<div class="ki-empty">This horizon did not load: '
                       f'{esc(problem or "no answer")}.</div>')
    themes = payload.get("themes") or {}
    cat, gro, buy = (themes.get("catalysts") or {}, themes.get("growth") or {},
                     themes.get("buyouts") or {})
    cat_rows = _catalyst_band_rows(cat, horizon, implied)
    parts = [
        _band_list("Events" + (", largest stake first" if horizon == "growth" else ""),
                   cat_rows, len(cat_rows), _empty_words("catalysts", horizon), EVENT_HEAD),
        _band_list({"day": "Results read", "swing": "Growing, with an event",
                    "growth": "Growing, against the book"}[horizon],
                   _growth_band_rows(gro, horizon), len(gro.get("rows") or []),
                   _empty_words("growth", horizon)),
        _band_list("Deals", _deal_band_rows(buy, horizon), len(buy.get("rows") or []),
                   _empty_words("buyouts", horizon)),
    ]
    return head + "".join(f'<div class="sg-hblock">{p}</div>' for p in parts)


def horizons_band_html(payloads: dict, problems: dict | None = None,
                       market: dict | None = None) -> str:
    """The three horizons side by side, one grid, the Key insights band. ``market`` is
    the options' record of events ahead (``/lab/gates`` market), set beside each event."""
    problems = problems or {}
    implied = implied_index(market)
    cells = "".join(f'<div class="ki-cell">{horizon_column_html(payloads.get(h), h, problems.get(h), implied)}</div>'
                    for h, _l, _b in BAND)
    return f'<div class="ki-band c3e sg-band">{cells}</div>'


# --- the biggest moves ahead: what the options price, with the book's stake beside it --

OPPORTUNITIES = 6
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
        return "PDUFA", "PDUFA"
    if "readout" in t or "data" in t:
        return "data_readout", "readout"
    return "catalyst", t or "event"


def opportunities_html(market: dict | None, payloads: dict | None = None,
                       limit: int = OPPORTUNITIES) -> str:
    """The events ahead with the largest move the options price on the event alone, a
    lead box each: the move, the implied volatility, and the book's stake beside it."""
    rows = [m for m in (market or {}).get("rows") or [] if _num(m.get("event_move"))
            and m["event_move"] > 0]
    if not rows:
        return ('<div class="ki-empty">No event ahead has an options read on file: the '
                'scheduled refresh records them each day.</div>')
    stakes = _book_stakes(payloads or {})
    seen, picked = set(), []
    for m in sorted(rows, key=lambda r: -r["event_move"]):
        key = (m.get("ticker"), str(m.get("expected_date") or "")[:7], m.get("event_move"))
        if key in seen:           # one chain, several events in its window: name it once
            continue
        seen.add(key)
        picked.append(m)
        if len(picked) == limit:
            break
    boxes = []
    for m in picked:
        book = (stakes.get(m.get("catalyst_id"))
                or stakes.get((m.get("ticker"), str(m.get("expected_date") or "")[:7])) or {})
        swing = book.get("swing_to_price")
        kind, label = _kind(m)
        name = book.get("asset") or short(m.get("title") or "", 70)
        ratio = (m["event_move"] / swing) if _num(swing) and swing > 0 else None
        flag = (f'<span class="sg-ox">{ratio:,.1f}× the book</span>'
                if ratio is not None and ratio >= PRICED_OVER_BOOK else "")
        stake = (f"book's stake {pct(swing, decimals=1)}" if _num(swing)
                 else "no stake in the book's last call")
        iv = f'IV {pct(m.get("iv"))} a year' if _num(m.get("iv")) else "IV not read"
        terms = [("Event", m.get("title") or ""),
                 ("Event alone", pct(m["event_move"], decimals=1)),
                 ("To the expiry", f'{pct(m.get("implied_move"), decimals=1)} by {m.get("expiry")}'),
                 ("Implied volatility", f'{pct(m.get("iv"))} a year' if _num(m.get("iv")) else "not read"),
                 ("Ordinary days", f'{pct(m.get("ordinary_vol"))} a year' if _num(m.get("ordinary_vol")) else "not read"),
                 ("Book's stake", (f'{pct(swing, decimals=1)} of the price between passing and failing'
                                   + (f', at odds of {pct(book.get("p_gate"))}' if _num(book.get("p_gate")) else ""))
                                  if _num(swing) else "none: the book prices no gate on this event"),
                 ("Quoted", str(m.get("quoted_at") or m.get("as_of") or "")[:10])]
        body = "".join(f'<div class="lead-r"><span class="lead-rk">{esc(k)}</span>'
                       f'<span class="lead-rv">{esc(v)}</span></div>' for k, v in terms)
        href = esc(pick_href(m.get("ticker") or "", "swing"))
        boxes.append(
            f'<details class="lead lead-{kind} sg-opp"><summary>'
            f'<span class="lead-chev"></span><span class="lead-f">{esc(label)}</span>'
            f'<span class="lead-d">{esc(day_text(m.get("expected_date")))}</span>'
            f'<span class="lead-h"><a class="lead-tk sg-tk" href="{href}" target="_self" '
            f'title="Draw {esc(m.get("ticker"))} on the chart">{esc(m.get("ticker"))}</a>'
            f'{esc(short(name, 60))}</span>'
            f'<span class="sg-of"><b>{esc(pct(m["event_move"], decimals=1))}</b>'
            f'<span>priced move</span>{flag}</span>'
            f'<span class="sg-ol">{esc(iv)} · {esc(stake)}</span>'
            f'</summary><div class="lead-body">{body}</div></details>')
    return f'<div class="leads sg-opps">{"".join(boxes)}</div>'
