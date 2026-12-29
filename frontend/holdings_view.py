"""Your holdings: the user's own Trading 212 account beside the model, on the Holdings tab.

The tab is one screen, drawn by ``components/holdingsboard`` from one read,
``/portfolio/board`` (backend/holdings_board.py; docs/design/holdings.md). Where that read
fails, or with ``ER_HOLDINGS_BOARD=0``, the page it replaced is drawn instead: the trades
from ``/portfolio/journal``, then the account from ``/portfolio/performance`` and
``/portfolio/mine`` (backend/my_portfolio.py).

All are live and never cached by the API; they are held here so a rerun does not call
Trading 212 again within five minutes. Every figure is from the payloads; nothing here
computes one. The model's view beside a holding is the model's, not a recommendation to buy
or sell.
"""

from __future__ import annotations

# Bumped when the tab's layout changes, for a server that holds the module in memory.
REVISION = 6

import datetime as _dt
import hashlib
import json
import os
import urllib.error
import urllib.request
from contextlib import nullcontext
from html import escape
from zoneinfo import ZoneInfo as _ZoneInfo

import streamlit as st

import holdings_lock
import odds_text as OT

_CSS = """<style>
.hd{font-size:13px;color:var(--text)}
.hd .hd-k{display:flex;flex-wrap:wrap;gap:6px 28px;margin:2px 0 10px}
.hd .hd-k div{display:flex;flex-direction:column}
.hd .hd-k span{font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.hd .hd-k b{font-size:20px;font-weight:600}
.hd .hd-k i{font-style:normal;font-size:11.5px;color:var(--muted)}
.hd .hd-s{color:var(--muted);margin:0 0 12px;line-height:1.5}
.hd .up{color:var(--up)} .hd .down{color:var(--down)}
.hd .hd-e{margin:0 0 10px;font-size:12px;color:var(--muted)}
.hd .hd-e .bar{display:flex;height:10px;border-radius:2px;overflow:hidden;margin:5px 0 5px}
.hd .hd-e .bar span{display:block;min-width:2px}
.hd .hd-e .keys{display:flex;flex-wrap:wrap;gap:3px 16px;margin:0 0 4px}
.hd .hd-e .k{white-space:nowrap} .hd .hd-e .k b{color:var(--text);font-weight:600}
.hd .hd-e .k i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:5px}
.hd .hd-e .k em{font-style:normal}
.hd .hd-c{margin:0 0 8px}
.hd .hd-c .plot{position:relative;height:104px;margin:0 150px 18px 34px}
.hd .hd-c svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
.hd .hd-c path{fill:none;stroke-width:1.8;vector-effect:non-scaling-stroke}
.hd .hd-c path.v{stroke:var(--text)} .hd .hd-c path.s{stroke:var(--up);stroke-dasharray:6 4}
.hd .hd-c path.p{stroke:var(--muted);stroke-dasharray:2 3}
.hd .hd-c .g{stroke:var(--rule);stroke-width:1;vector-effect:non-scaling-stroke}
.hd .hd-c .end{position:absolute;left:calc(100% + 8px);transform:translateY(-50%);
  font-size:11px;white-space:nowrap}
.hd .hd-c .end.v{color:var(--text);font-weight:600} .hd .hd-c .end.s{color:var(--up)}
.hd .hd-c .end.p{color:var(--muted)}
.hd .hd-c .yl{position:absolute;right:calc(100% + 6px);transform:translateY(-50%);
  font-size:10px;color:var(--muted)}
.hd .hd-c .xl{position:absolute;top:calc(100% + 4px);font-size:10px;color:var(--muted)}
.hd .hd-c .cap{font-size:11px;color:var(--muted)}
.hd .hd-t{max-height:calc(100vh - 530px + var(--bar-saved, 0px));overflow:auto;border-top:1px solid var(--rule)}
.hd table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;
  table-layout:fixed;border:none}
.hd table th,.hd table td{border-left:none;border-right:none;border-top:none}
.hd table td{border-bottom:none}
.hd th{position:sticky;top:0;background:var(--ground);z-index:1;font-size:10px;
  letter-spacing:.07em;text-transform:uppercase;color:var(--muted);font-weight:500;
  text-align:right;padding:6px 12px;border-bottom:1px solid var(--rule-strong)}
.hd th:first-child,.hd td:first-child{text-align:left}
.hd td{padding:5px 12px;text-align:right;vertical-align:middle;white-space:nowrap}
.hd tr.h td{border-top:1px solid var(--rule-faint)}
.hd tr.h:hover td{background:var(--panel)}
.hd td .nm{color:var(--text)} .hd td .tk{color:var(--muted);font-size:10.5px;margin-left:7px}
.hd td.up{color:var(--up)} .hd td.down{color:var(--down)} .hd td.mut{color:var(--muted)}
.hd tr.g td{padding:12px 12px 4px;font-size:10.5px;letter-spacing:.06em;
  text-transform:uppercase;color:var(--muted);border-bottom:1px solid var(--rule)}
.hd tr.g td b{color:var(--text);font-weight:600;letter-spacing:.04em}
.hd tr.g td .dot{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:8px;
  vertical-align:0}
.hd tr.g td.sum{text-transform:none;letter-spacing:0;font-size:11.5px}
.hd .w{display:inline-flex;align-items:center;gap:8px;justify-content:flex-end;width:100%}
.hd .w .trk{width:64px;height:5px;background:var(--rule);border-radius:3px;overflow:hidden}
.hd .w .trk i{display:block;height:100%;border-radius:3px}
.hd tr.d td{padding:0 12px 8px 12px;text-align:left;white-space:normal;font-size:11.5px;
  color:var(--muted)}
.hd tr.d .chip{display:inline-block;padding:0 6px;border:1px solid var(--rule-strong);
  border-radius:3px;color:var(--text);margin-right:6px;font-size:11px}
.hd tr.d .sep{margin:0 8px;color:var(--rule-strong)}
.hd tr.d b.up{color:var(--up);font-weight:500} .hd tr.d b.down{color:var(--down);font-weight:500}
.hd .hd-n{color:var(--muted);font-size:11.5px;margin-top:10px;line-height:1.5}
.jr{font-size:13px;color:var(--text);margin:0 0 14px}
.jr .jr-h{font-size:10.5px;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);
  margin:4px 0 6px}
.jr .jr-c{border:1px solid var(--rule);background:var(--panel);padding:10px 14px;
  margin:0 0 8px}
.jr .jr-t{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px}
.jr .jr-t .nm{font-weight:600;font-size:14px} .jr .jr-t .tk{color:var(--muted);font-size:11px}
.jr .jr-t .mv{margin-left:auto;font-size:20px;font-weight:600}
.jr .jr-t .mv.up{color:var(--up)} .jr .jr-t .mv.down{color:var(--down)}
.jr .jr-why{font-family:var(--font-prose);font-size:14px;margin:4px 0 6px}
.jr .jr-why span{color:var(--muted);font-family:var(--font-ui);font-size:11px;
  text-transform:uppercase;letter-spacing:.06em;margin-right:8px}
.jr .jr-f{font-size:12px;color:var(--muted);line-height:1.6}
.jr .jr-f b{color:var(--text);font-weight:500}
.jr .jr-f b.up{color:var(--up)} .jr .jr-f b.down{color:var(--down)}
.jr .jr-none{color:var(--muted);font-size:12px}
</style>"""


# Five minutes, keyed on the path alone: the tab is drawn on every rerun whichever company
# is picked, so a change of company never waits on Trading 212.
@st.cache_data(ttl=300, show_spinner=False)
def _read(api_base: str, path: str):
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


# The journal's prices move through the session, so they are held a minute, not five.
@st.cache_data(ttl=60, show_spinner=False)
def _read_live(api_base: str, path: str):
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _money(v, cur="GBP", signed=False, pence=False):
    if v is None:
        return "no free data"
    sym = {"GBP": "£", "USD": "$", "EUR": "€"}.get(cur, cur + " ")
    fmt = "{:,.2f}" if pence or abs(v) < 100 else "{:,.0f}"
    text = fmt.format(abs(v))
    sign = ("+" if v >= 0 else "−") if signed else ("−" if v < 0 else "")
    return f"{sign}{sym}{text}"


def _pct(v, signed=True, dp=1):
    if v is None:
        return "no free data"
    sign = ("+" if v >= 0 else "−") if signed else ""
    return f"{sign}{abs(v) * 100:.{dp}f}%"


def _tone(v):
    return "" if v is None else ("up" if v >= 0 else "down")


def _summary(perf: dict) -> str:
    cur = perf.get("currency") or "GBP"
    total, cash = perf.get("total"), perf.get("cash")
    cells = [("Account value", _money(total, cur), "", f"cash {_money(cash, cur)}"
              + (f", {cash / total:.0%}" if total and cash is not None else "")),
             ("Gain since " + str(perf.get("since") or "")[:10],
              _money(perf.get("gain"), cur, True), _tone(perf.get("gain")),
              f"{_pct(perf.get('return'))} money-weighted, not annualised")]
    for b in perf.get("benchmarks") or []:
        cells.append((f"Same cash in {b['label']}", _money(b.get("gain"), cur, True),
                      _tone(b.get("gain")), f"{_pct(b.get('return'))} over the same days"))
    head = "".join(f'<div><span>{escape(k)}</span><b class="{tone}">{v}</b><i>{escape(i)}</i></div>'
                   for k, v, tone, i in cells)
    split = perf.get("split") or {}
    parts = [("price", split.get("unrealised_price")), ("currency", split.get("unrealised_currency")),
             ("dividends", split.get("dividends")), ("realised", split.get("realised"))]
    words = " · ".join(f"{k} {_money(v, cur, True)}" for k, v in parts if v is not None)
    other = split.get("not_itemised")
    note = ""
    # Transfers of shares are counted as money put in (backend/my_portfolio.py), so what is
    # left is small: currency conversion fees, interest. Said only when it is not.
    if other is not None and abs(other) >= 20:
        note = (f" · not itemised by the API {_money(other, cur, True)} (fees, interest, or a "
                f"movement the API does not list)")
    return f'<div class="hd-k">{head}</div><div class="hd-s">Where the gain came from: {words}{note}.</div>'


# Theme colours from the house tokens, in the order themes are listed (largest first).
_THEME_COLOURS = ("var(--fda)", "var(--phase-approved)", "var(--purple-book)",
                  "var(--orange-book)", "var(--fda-bio)", "var(--phase-filed)",
                  "var(--muted)", "var(--rule-strong)")


def _exposure(mine: dict) -> str:
    """Where the money is: the cash and what it is for, the invested value by theme as one
    bar with each theme's share and return, and how concentrated it is by size. Facts only."""
    e = mine.get("exposure") or {}
    if not e.get("themes"):
        return ""
    cur = mine.get("currency") or "GBP"
    cash = ""
    if e.get("cash") is not None:
        purpose = f", {escape(e['cash_note'])}" if e.get("cash_note") else ""
        cash = (f"Cash {_money(e['cash'], cur)}, {_pct(e.get('cash_share'), signed=False, dp=0)} "
                f"of the account{purpose} · invested {_money(e.get('invested'), cur)} in "
                f"{e.get('positions')} positions")
    segs, keys = [], []
    for i, t in enumerate(e["themes"]):
        colour = _THEME_COLOURS[i % len(_THEME_COLOURS)]
        share = t.get("share") or 0
        segs.append(f'<span style="flex:{share:.4f};background:{colour}" '
                    f'title="{escape(t["theme"])} {share:.0%}"></span>')
        keys.append(f'<span class="k"><i style="background:{colour}"></i>{escape(t["theme"])} '
                    f'<b>{share:.0%}</b> {_money(t["value"], cur)} '
                    f'<em class="{_tone(t.get("return"))}">{_pct(t.get("return"))}</em>'
                    f'{holdings_note(t)}</span>')
    sm = e.get("small") or {}
    size = (f"Top three positions {_pct(e.get('top3_share'), signed=False, dp=0)} of invested · "
            f"{sm.get('count')} under {_money(sm.get('threshold'), cur)}, "
            f"{_money(sm.get('value'), cur)} together, {_pct(sm.get('share'), signed=False, dp=0)} "
            f"of invested")
    return (f'<div class="hd-e"><div class="l">{cash}</div><div class="bar">{"".join(segs)}</div>'
            f'<div class="keys">{"".join(keys)}</div><div class="l">{size}</div></div>')


def holdings_note(theme: dict) -> str:
    n = theme.get("holdings") or 0
    return f" · {n} holdings" if n > 1 else ""


def _chart(hist: dict) -> str:
    """The account as a unit price, 100 on the day it first held 100 or more, so money put
    in moves the value and never the line, beside the S&P 500 and PPH in the account's
    currency on the same base. The lines are an SVG stretched to the width; the labels are
    HTML laid over it, so the type never stretches with them."""
    dates = hist.get("dates") or []
    lines = [("You", hist.get("index") or [], "v"),
             ("S&P 500", hist.get("sp500_index") or [], "s"),
             ("PPH", hist.get("pph_index") or [], "p")]
    first = next((i for i, v in enumerate(lines[0][1]) if v is not None), None)
    if first is None or len(dates) - first < 2:
        return ""
    allv = [v for _l, seq, _c in lines for v in seq[first:] if v is not None]
    lo, hi = min(allv + [100.0]), max(allv + [100.0])
    pad = (hi - lo) * 0.08 or 1
    lo, hi = lo - pad, hi + pad
    n = len(dates) - first
    x = lambda i: 100 * (i - first) / (n - 1)
    y = lambda v: 100 * (1 - (v - lo) / (hi - lo))
    paths = []
    for _label, seq, cls in lines:
        pts = [f"{'M' if not k else 'L'}{x(i):.2f},{y(v):.2f}"
               for k, (i, v) in enumerate((i, v) for i, v in enumerate(seq)
                                         if i >= first and v is not None)]
        paths.append(f'<path d="{"".join(pts)}" class="{cls}"/>')
    base = f'<line x1="0" x2="100" y1="{y(100):.2f}" y2="{y(100):.2f}" class="g"/>'
    # End labels sorted by height and pushed apart, so two lines ending close together
    # never print over each other.
    placed = sorted(((y(last), label, cls, last) for label, seq, cls in lines
                     for last in [next((v for v in reversed(seq) if v is not None), None)]
                     if last is not None))
    tops, gap = [], 11.0
    for top, *_rest in placed:
        tops.append(max(top, tops[-1] + gap) if tops else top)
    ends = [f'<span class="end {cls}" style="top:{top:.1f}%">{escape(label)} '
            f'{_pct((last - 100) / 100)}</span>'
            for top, (_y, label, cls, last) in zip(tops, placed)]
    ticks = [f'<span class="yl" style="top:{y(v):.1f}%">{v:.0f}</span>'
             for v in sorted({round(lo + pad), 100, round(hi - pad)})]
    months, seen, last_x = [], set(), -100.0
    for i in range(first, len(dates)):
        if dates[i][:7] not in seen:
            seen.add(dates[i][:7])
            if x(i) - last_x >= 8:               # a month a few days in is not labelled
                months.append(f'<span class="xl" style="left:{x(i):.1f}%">'
                              f'{dt_label(dates[i])}</span>')
                last_x = x(i)
    return (f'<div class="hd-c"><div class="plot"><svg viewBox="0 0 100 100" '
            f'preserveAspectRatio="none" role="img" aria-label="Account unit price since '
            f'{dates[first]}">{base}{"".join(paths)}</svg>{"".join(ticks)}{"".join(ends)}'
            f'{"".join(months)}</div><div class="cap">Your account as a unit price, 100 on '
            f'{escape(dates[first])}: deposits and transfers move the value, not the line. '
            f'The S&amp;P 500 and PPH in pounds on the same base.</div></div>')


def dt_label(day: str) -> str:
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return f"{int(day[8:10])} {months[int(day[5:7]) - 1]}"


def _detail(row: dict, cur: str) -> str:
    """The line under a holding the model covers: its call, next catalyst, the biggest
    priced gate in pounds for this holding, and the week's changes. Empty for the rest."""
    if not row.get("covered"):
        return ""
    parts = []
    m = row.get("model") or {}
    if m:
        moved = (f" (was {escape(row['previous_rating'])})" if row.get("previous_rating")
                 and row["previous_rating"] != m.get("rating") else "")
        # The call the company's audit tier allows, and the tier beside the value (R11a).
        word = m.get("rating") or ("not rated" if m.get("rated") is False else "")
        tag = m.get("tier") if isinstance(m.get("tier"), dict) else {}
        tier = f', {escape(tag["label"])}' if tag.get("label") else ""
        parts.append(f'<span class="chip">{escape(str(word))}{moved}</span>'
                     f'model {_pct(m.get("upside_12m"))} 12-month upside{tier}')
    nxt = row.get("next_catalyst") or {}
    if nxt:
        what = nxt.get("asset") or nxt.get("catalyst_type") or ""
        parts.append(f"next {escape(str(what))} {escape(_day(nxt.get('expected_date')))}")
    gates = [g for g in row.get("gates") or [] if g.get("pass_adds") is not None]
    if gates:
        g = max(gates, key=lambda x: abs(x.get("miss_takes") or 0) + abs(x.get("pass_adds") or 0))
        # A gate priced on the analyst's stated legs names no transition, so its odds are
        # null (60 of 278 gates on 2026-12-24): said, never formatted as a number.
        odds = (f'{OT.sig2(g["odds"])} odds' if g.get("odds") is not None
                else "stated legs")
        parts.append(f'{escape(str(g.get("asset") or ""))} {escape(_day(g.get("date")))}, '
                     f'{escape(odds)}: pass <b class="up">{_money(g["pass_adds"], cur, True, True)}</b> '
                     f'· miss <b class="down">{_money(g.get("miss_takes"), cur, True, True)}</b>')
    flags = row.get("flags") or {}
    if flags.get("count"):
        lead = "; ".join(escape(h) for h in flags.get("high") or [])
        parts.append(f'{flags["count"]} changes this week' + (f": {lead}" if lead else ""))
    return '<span class="sep">·</span>'.join(parts)


def _day(iso) -> str:
    """'2026-10-27' as 27 Oct 2026; a month alone as Oct 2026."""
    text = str(iso or "")
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    try:
        mon = months[int(text[5:7]) - 1]
    except (ValueError, IndexError):
        return text
    return f"{int(text[8:10])} {mon} {text[:4]}" if len(text) >= 10 else f"{mon} {text[:4]}"


def _table(mine: dict) -> str:
    """The holdings under their themes, largest theme first and the same colour as the
    exposure bar: each theme's total, then each holding's weight, value, return and the
    difference from the S&P 500 over the same days, with a detail line under the ones the
    model covers."""
    cur = mine.get("currency") or "GBP"
    e = mine.get("exposure") or {}
    order = [t["theme"] for t in e.get("themes") or []]
    colour = {t: _THEME_COLOURS[i % len(_THEME_COLOURS)] for i, t in enumerate(order)}
    invested = e.get("invested") or sum(r.get("value") or 0 for r in mine.get("rows") or [])
    themes = {t["theme"]: t for t in e.get("themes") or []}
    head = ('<colgroup><col><col style="width:200px"><col style="width:110px">'
            '<col style="width:100px"><col style="width:150px"><col style="width:110px">'
            '</colgroup>'
            "<thead><tr><th>Holding</th><th>Weight</th><th>Value</th><th>Return</th>"
            "<th>S&amp;P 500, same days</th><th>Against it</th></tr></thead>")
    body = []
    groups: dict = {}
    for r in mine.get("rows") or []:
        groups.setdefault(r.get("theme") or "Unclassified", []).append(r)
    for theme in order + [t for t in groups if t not in order]:
        rows = sorted(groups.get(theme) or [], key=lambda r: -(r.get("value") or 0))
        if not rows:
            continue
        t = themes.get(theme) or {}
        c = colour.get(theme, "var(--muted)")
        body.append(
            f'<tr class="g"><td colspan="3"><span class="dot" style="background:{c}"></span>'
            f'<b>{escape(theme)}</b>{f" · {len(rows)}" if len(rows) > 1 else ""}</td>'
            f'<td class="sum {_tone(t.get("return"))}" colspan="3">'
            f'{_money(t.get("value"), cur)} · {_pct(t.get("share"), signed=False, dp=0)} of invested'
            f' · {_pct(t.get("return"))}</td></tr>')
        for r in rows:
            weight = (r.get("value") or 0) / invested if invested else 0
            body.append(
                f'<tr class="h"><td><span class="nm">{escape(str(r.get("name") or r.get("t212_ticker")))}'
                f'</span><span class="tk">{escape(str(r.get("t212_ticker") or "").split("_")[0])}</span></td>'
                f'<td><span class="w"><span class="trk"><i style="width:{min(weight / 0.25, 1) * 100:.0f}%;'
                f'background:{c}"></i></span>{weight:.1%}</span></td>'
                f'<td>{_money(r.get("value"), cur)}</td>'
                f'<td class="{_tone(r.get("return"))}">{_pct(r.get("return"))}</td>'
                f'<td class="mut">{_pct(r.get("market"))}</td>'
                f'<td class="{_tone(r.get("pick"))}">{_pct(r.get("pick"))}</td></tr>')
            detail = _detail(r, cur)
            if detail:
                body.append(f'<tr class="d"><td colspan="6">{detail}</td></tr>')
    return f'<div class="hd-t"><table>{head}<tbody>{"".join(body)}</tbody></table></div>'


def _price(v, cur) -> str:
    """A share price in its own quote: pence for a London line, the currency otherwise."""
    if v is None:
        return "no free data"
    if cur in ("GBp", "GBX"):
        return f"{v:,.0f}p"
    return _money(v, cur, pence=True)


def _when(iso, tz: str | None = None) -> str:
    """A UTC stamp as the day and the UK clock time the analyst acted at."""
    try:
        stamp = _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return str(iso or "")
    local = stamp.astimezone(_ZoneInfo("Europe/London"))
    return local.strftime("%-d %b %Y, %H:%M UK")


def _placed_card(e: dict) -> str:
    latest, pos = e.get("latest") or {}, e.get("position") or {}
    cur = e.get("currency")
    fills = "".join(
        f'<div>{"Bought" if f.get("side") == "buy" else "Sold"} '
        f'<b>{f.get("quantity") or 0:,.2f}</b> at <b>{_price(f.get("price"), cur)}</b>, '
        f'{_money(f.get("value"), f.get("value_currency") or "GBP")} · {_when(f.get("at"))}'
        + (f' · realised <b class="{_tone(f.get("realised"))}">'
           f'{_money(f.get("realised"), "GBP", signed=True, pence=True)}</b>'
           if f.get("realised") is not None else "") + "</div>"
        for f in e.get("fills") or [])
    move = e.get("move_since_first")
    held = (f'<div>Held now <b>{pos.get("shares") or 0:,.2f}</b> shares, worth '
            f'<b>{_money(e.get("value_now"), "GBP")}</b>; gain on what is held '
            f'<b class="{_tone(e.get("gain_unrealised"))}">'
            f'{_money(e.get("gain_unrealised"), "GBP", signed=True)}</b></div>'
            if pos.get("shares") else "")
    last = (f'<div>Last {_price(latest.get("price"), cur)} at {escape(str(latest.get("as_of")))} '
            f'{escape(e.get("venue") or "")} time</div>' if latest else
            "<div>No live price could be read.</div>")
    return (f'<div class="jr-c"><div class="jr-t"><span class="nm">{escape(e.get("name") or "")}'
            f'</span><span class="tk">{escape(e.get("ticker") or "")} · {escape(e.get("venue") or "")}'
            f'</span><span class="mv {_tone(move)}">{_pct(move)}</span></div>'
            f'<div class="jr-why"><span>Why</span>{escape(e.get("why") or "No reason written.")}</div>'
            f'<div class="jr-f">{fills}{held}{last}'
            f'<div>The move is since the first buy.</div></div></div>')


def _passed_card(e: dict) -> str:
    latest, ref = e.get("latest") or {}, e.get("reference") or {}
    cur = e.get("currency")
    move = e.get("move_since")
    side = "buy" if (e.get("side") or "buy") == "buy" else "sell"
    return (f'<div class="jr-c"><div class="jr-t"><span class="nm">{escape(e.get("name") or "")}'
            f'</span><span class="tk">{escape(e.get("ticker") or "")} · {escape(e.get("venue") or "")}'
            f'</span><span class="mv {_tone(move)}">{_pct(move)}</span></div>'
            f'<div class="jr-why"><span>Why</span>{escape(e.get("why") or "")} '
            f'<span>Not placed</span>{escape(e.get("not_placed") or "")}</div>'
            f'<div class="jr-f"><div>Wanted to {side} at {_when(e.get("at"))}: '
            f'<b>{_price(ref.get("price"), cur)}</b> on the {escape(ref.get("bar") or "")} '
            f'{escape(e.get("venue") or "")} bar</div>'
            + (f'<div>Last <b>{_price(latest.get("price"), cur)}</b> at '
               f'{escape(str(latest.get("as_of")))} {escape(e.get("venue") or "")} time</div>'
               if latest else "<div>No live price could be read.</div>")
            + f'<div>The move is the {side}\'s side since that price, before costs; no '
              'order was placed.</div></div></div>')


def journal_html(journal: dict | None) -> str:
    """Trades placed on the terminal's reads, then trades wanted and not placed."""
    j = journal or {}
    placed, passed = j.get("placed") or [], j.get("passed") or []
    out = ['<div class="jr"><div class="jr-h">Trades placed with the terminal</div>']
    out += [_placed_card(e) for e in placed] or [
        '<div class="jr-none">No trade recorded yet.</div>']
    out.append('<div class="jr-h">Trades wanted and not placed</div>')
    out += [_passed_card(e) for e in passed] or [
        '<div class="jr-none">None recorded.</div>']
    out.append("</div>")
    return "".join(out)


def _board(api_base: str) -> bool:
    """The tab on one screen. False where its read fails, for the page below to be drawn."""
    # No spinner over a board already up: it would push the board down the page.
    wait = nullcontext() if _BOARD in st.session_state else st.spinner(
        "Reading your Trading 212 account")
    try:
        with wait:
            payload = _read(api_base, "/portfolio/board")
    except (urllib.error.URLError, OSError, ValueError):
        return False
    if not payload.get("ok") or not payload.get("acct"):
        return False
    from components import holdingsboard
    stamp = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    holdingsboard.show(payload, stamp=stamp, key=_BOARD)
    return True


_BOARD, _HEARD = "holdingsboard", "holdings_heard"


def _hear() -> None:
    """What the board last said, taken once: to lock, or that it is in use. Read before the
    lock is looked at, so that Lock takes the account off the page in the run it starts."""
    heard = st.session_state.get(_BOARD)
    if not isinstance(heard, dict) or heard.get("nonce") == st.session_state.get(_HEARD):
        return
    st.session_state[_HEARD] = heard.get("nonce")
    if heard.get("lock"):
        holdings_lock.shut()
    else:
        holdings_lock.used()


# A fragment, so that a passcode given or the board's Lock button runs this tab and not the
# whole app, which on Streamlit 1.50 draws every tab again.
@st.fragment
def render(api_base: str) -> None:
    _hear()
    # Nothing is asked of the API until the passcode is given (holdings_lock.py).
    if not holdings_lock.gate():
        return
    if os.getenv("ER_HOLDINGS_BOARD") != "0" and _board(api_base):
        return
    holdings_lock.button()
    # The trades the terminal led to lead the tab; the whole account is folded under them,
    # since most of it was bought before the terminal existed.
    try:
        journal = _read_live(api_base, "/portfolio/journal")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        journal = None
        st.warning(f"The trade journal did not load: {exc}")
    if journal is not None:
        st.markdown(_CSS + journal_html(journal), unsafe_allow_html=True)
    with st.expander("The whole Trading 212 account"):
        _account(api_base)


def _account(api_base: str) -> None:
    try:
        with st.spinner("Reading your Trading 212 account"):
            perf = _read(api_base, "/portfolio/performance")
            mine = _read(api_base, "/portfolio/mine")
            hist = _read(api_base, "/portfolio/history")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        st.warning(f"Your holdings did not load: {exc}")
        return
    if not perf.get("ok") or not mine.get("ok"):
        st.info("Your Trading 212 account is not connected: add T212_API_KEY and "
                "T212_API_SECRET to .env (read permissions only).")
        return
    covered = mine.get("covered") or 0
    note = (f"{mine.get('positions')} positions, {covered} in the universe the model covers. "
            "Return is since each holding was first bought, in pounds; the S&amp;P 500 column is "
            "its return over the same days in pounds, and Against it is the difference. Weight is "
            "the share of what is invested; the bar is full at 25%. A gate's "
            "pounds scale the model's swing a share to this holding's value. The model's view "
            "is the model's, not a recommendation to buy or sell. Read live from your Trading "
            "212 account, read only.")
    chart = _chart(hist) if hist.get("ok") else ""
    if hist.get("ok") and hist.get("left_out"):
        note += (" Left out of the chart, no matching price series: "
                 + ", ".join(escape(n) for n in hist["left_out"]) + ".")
    st.markdown(_CSS + f'<div class="hd">{_summary(perf)}{_exposure(mine)}{chart}'
                f'{_table(mine)}'
                f'<div class="hd-n">{note}</div></div>', unsafe_allow_html=True)
