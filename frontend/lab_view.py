"""The Strategy lab's markup: pure builders on plain dicts from the API.

``backend/lab.py`` and ``backend/signal_test.py`` make every figure; this module only
draws them. Nothing here reads the network, Streamlit or the clock, so a figure on the
page is one the API sent, and one it did not send says so rather than reading as nought.

The lab's words are careful in one direction above all: a rule that has not passed is
never called an edge, a test is always shown with how many tests stand behind it, and
nothing tells the reader to trade.
"""

from __future__ import annotations

import html
import re

import odds_text as OT
from components import charts as CH
from components import tokens as TK

# Bumped when a builder the page calls is added, for a server running from a worktree.
REVISION = 6

TABS = ("portfolio", "hunt", "draft", "gates", "record", "ma")
TAB_LABELS = {"portfolio": "Portfolio", "hunt": "Hunt", "draft": "Draft",
              "gates": "Gate cockpit", "record": "Record", "ma": "M&A lab"}
TAB_WORDS = {
    "portfolio": "Twenty covered names, weighted by four sourced signals and scored forward "
                 "against XLV and XBI. Research, not advice.",
    "hunt": "Where the register's rules fired lately, the price against the book's gate "
            "odds, and leads from the book's reads.",
    "draft": "Write an idea down, test a rule through the harness, put a read on the "
             "record.",
    "gates": "Pick a priced gate: the odds the price pays for against the book's, and which "
             "of the book's inputs would have to be wrong for the gap to close.",
    "record": "Every rule tried, kept or dropped, the thesis log and the model's record.",
    "ma": "Which small and mid-cap targets fit which big pharma acquirers.",
}
# A read on one company is marked by thesis_log in calendar days.
READ_HORIZONS = ((30, "1 month"), (90, "3 months"), (182, "6 months"), (365, "1 year"))
SIDE_WORDS = {"outperform": "beat XBI", "underperform": "lag XBI"}
STATUS_WORDS = {"registered": "registered", "passed": "passed", "dropped": "dropped",
                "forward only": "forward only"}
REGIME_WORDS = {
    "odds": "odds gap: the readout settles it",
    "payoff above success": "price above full success: a payoff gap the readout cannot "
                            "settle",
    "payoff below failure": "price below failure: a payoff gap the readout cannot settle",
}
NO_DATA = "no free data"
TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def pct(value, signed: bool = True, decimals: int = 1) -> str:
    if not _num(value):
        return NO_DATA
    text = f"{abs(value) * 100:,.{decimals}f}%"
    if value < 0:
        return "−" + text
    return ("+" + text) if signed else text


def share(value) -> str:
    return pct(value, signed=False, decimals=0)


def odds(value) -> str:
    """Odds to two significant figures where they are a probability (R7); a breakeven
    outside nought to one is no probability and keeps its plain share."""
    if _num(value) and 0.0 <= value <= 1.0:
        return OT.sig2(value)
    return share(value)


def calibration_words(cal: dict | None) -> str:
    """The live record of the book's gate odds in one sentence, from the payload's
    calibration (odds_calibration): never a fixed figure, which goes stale."""
    cal = cal if isinstance(cal, dict) else {}
    n, book, flat = cal.get("n"), cal.get("brier_book"), cal.get("brier_constant")
    if not (_num(n) and n and _num(book) and _num(flat)):
        return OT.caveat(cal)
    auc = cal.get("auc")
    when = f" ({cal['as_of']})" if cal.get("as_of") else ""
    words = (f"On {n} resolved gate{'' if n == 1 else 's'} the book's gate odds scored Brier "
             f"{book:.2f} against {flat:.2f} for a constant"
             + (f", AUC {auc:.2f}" if _num(auc) else "") + when)
    if OT.edge_shown(cal):
        return words + "."
    return words + ", so a gap is a question, not an edge."


def tstat(value) -> str:
    return f"{value:.2f}" if _num(value) else "cannot be computed"


def money(value) -> str:
    if not _num(value):
        return NO_DATA
    if value >= 1e6:
        return f"${value / 1e6:,.0f}m"
    if value >= 1e3:
        return f"${value / 1e3:,.0f}k"
    return f"${value:,.0f}"


def hunt_href(ticker: str) -> str:
    """Where a ticker in the lab's lists goes: Hunt, with the company on the chart."""
    safe = ticker if TICKER.fullmatch(str(ticker or "")) else ""
    return f"?engine=strategy&t=hunt&pick={safe}"


def ticker_link(ticker, name=None) -> str:
    if not ticker:
        return '<span class="lb-tk">no company</span>'
    return (f'<a class="sg-tk" href="{esc(hunt_href(ticker))}" target="_self"'
            f' title="{esc(name or ticker)}: draw it on the chart">{esc(ticker)}</a>')


def status_chip(status) -> str:
    key = status if status in STATUS_WORDS else "registered"
    return f'<span class="lb-st {esc(key.replace(" ", "-"))}">{esc(STATUS_WORDS[key])}</span>'


def short(text, limit: int = 110) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "…"


# --- Hunt -----------------------------------------------------------------------------------
def firing_html(payload: dict | None) -> str:
    """Where the live rules fired, newest first, each with its status beside it."""
    rows = (payload or {}).get("rows") or []
    if not rows:
        return ""
    out = ['<div class="lb-rows">']
    for r in rows:
        side = SIDE_WORDS.get(r.get("side"))
        claim = (f'claims the share will {esc(side)} over {esc(r["horizon_days"])} '
                 f'trading days' if side and r.get("horizon_days") else
                 "shown where it fires, not measured")
        out.append(
            f'<div class="lb-row"><span class="lb-day">{esc(r.get("day"))}</span>'
            f'{ticker_link(r.get("ticker"), r.get("company"))}'
            f'{status_chip(r.get("status"))}'
            f'<span class="lb-words" title="{esc(r.get("words"))}">'
            f'{esc(short(r.get("words"), 120))}</span>'
            f'<span class="lb-meta">{claim}</span></div>')
    out.append("</div>")
    return "".join(out)


def unbuilt_line(payload: dict | None) -> str:
    rules = (payload or {}).get("unbuilt") or []
    if not rules:
        return ""
    names = ", ".join(r["name"] for r in rules)
    return (f'<div class="byline">{len(rules)} registered rule'
            f'{"s have" if len(rules) != 1 else " has"} no way to find events yet and '
            f'cannot show where {"they fire" if len(rules) != 1 else "it fires"}: '
            f'{esc(names)}.</div>')


def marks_strip(marks: dict | None, start: str, width: int = 900) -> str:
    """Every day each rule on the register fired on the chosen company, on one time axis
    from ``start``. A dropped rule's mark is hollow: it fired, and it did not pass."""
    items = []
    for rule in (marks or {}).get("rules") or []:
        for day in rule.get("days") or []:
            if day >= start:
                items.append({"date": day, "label": rule["rule"],
                              "filled": rule.get("status") != "dropped",
                              "note": f'{rule.get("status")}: {short(rule.get("words"), 90)}'})
    return CH.date_strip(items, start, width=width) if items else ""


def marks_summary(marks: dict | None) -> str:
    rules = (marks or {}).get("rules") or []
    if not rules:
        return ('<div class="byline">No rule on the register has fired on this company. '
                'The strip shows only rules written down.</div>')
    parts = [f'{esc(r["rule"])} ({len(r["days"])}, {esc(r.get("status"))})' for r in rules]
    return ('<div class="byline">Rules that have fired on this company, with how often '
            'and their status: ' + "; ".join(parts) + '. A hollow mark is a dropped rule.'
            '</div>')


def gate_odds_html(payload: dict | None, limit: int | None = None) -> str:
    """Gates where the price and the book disagree, dated, with the regime in words."""
    rows = list((payload or {}).get("rows") or [])
    rows.sort(key=lambda r: str(r.get("expected_date") or "9999"))
    if limit:
        rows = rows[:limit]
    if not rows:
        return ""
    out = ['<div class="lb-rows">']
    for r in rows:
        regime = REGIME_WORDS.get(r.get("regime"), r.get("regime") or NO_DATA)
        implied = gate_price_words(r)
        out.append(
            f'<div class="lb-row"><span class="lb-day">{esc(r.get("expected_date") or NO_DATA)}'
            f'</span>{ticker_link(r.get("ticker"))}'
            f'<span class="lb-words">{esc(r.get("asset_name") or "a gate")}: the book holds '
            f'{odds(r.get("p_book"))}; {implied}</span>'
            f'<span class="lb-meta">{esc(regime)}; the gate swings {share(r.get("share"))} '
            f'of the book\'s value; <a href="{esc(gate_href(r.get("ticker"), r.get("asset_id")))}"'
            f' target="_self">open in the cockpit</a></span></div>')
    out.append("</div>")
    # Sizes and readings, not opportunities, until the odds are shown calibrated (R7).
    out.append(f'<div class="lb-warn">{esc(OT.caveat((payload or {}).get("calibration")))}</div>')
    return "".join(out)


MARKET_STATES = {
    "priced": "",
    "no_gate": "the book values the company and prices no gate on this event",
    "not_valued": "the book has no value for the company, so no gate is priced",
}


def event_words(r: dict) -> str:
    """The event's own priced move, beside the whole move to the expiry that holds it."""
    whole = f'{pct(r.get("implied_move", r.get("move")), signed=False)} by {esc(r.get("expiry"))}'
    event = r.get("event_move")
    if not _num(event):
        return f"options price {whole}; the event alone cannot be read ({esc(r.get('event_why') or r.get('why') or NO_DATA)})"
    if event == 0:
        return (f"options price {whole}, no more than the share's ordinary moves over "
                "those days, so nothing for the event itself")
    return f"options price {pct(event, signed=False)} for the event itself, {whole} in all"


def market_html(market: dict | None, limit: int = 12) -> str:
    """The events ahead ordered by the move the options market prices for the event
    itself, each with the book's stake beside it or the reason there is none. The
    event's move is the whole move to the first expiry after it less the share's
    ordinary days to that expiry; the line gives both."""
    rows = list((market or {}).get("rows") or [])[:limit]
    if not rows:
        return ""
    out = ['<div class="lb-rows">']
    for r in rows:
        if r.get("state") == "priced":
            book = (f'our value would change by {pct(r.get("book_up"))} of the price on success '
                    f'and {pct(r.get("book_down"))} on failure')
            if _num(r.get("ratio")):
                book += (f', so the options price {r["ratio"]:,.1f} times its larger leg '
                         'for the event')
            link = (f'; <a href="{esc(gate_href(r.get("ticker"), r.get("asset_id")))}"'
                    f' target="_self">open the asset</a>' if r.get("asset_id") else "")
        else:
            book, link = MARKET_STATES.get(r.get("state"), NO_DATA), ""
        out.append(
            f'<div class="lb-row"><span class="lb-day">{esc(r.get("expected_date") or NO_DATA)}'
            f'</span>{ticker_link(r.get("ticker"))}'
            f'<span class="lb-words">{esc(short(r.get("title"), 90))}: {event_words(r)}</span>'
            f'<span class="lb-meta">{shared_words(r)}{esc(book)}{link}; '
            f'{esc(quoted_words(r))}</span></div>')
    out.append("</div>")
    return "".join(out)


def shared_words(r: dict) -> str:
    """A chain prices the share to a date, so where several events fall before the expiry
    the line says how many the one price covers."""
    many = r.get("shared")
    return f"one price covers {many} events; " if _num(many) and many > 1 else ""


def quoted_words(row: dict) -> str:
    """When a recorded move was quoted and read. The options source runs a day behind,
    so the quote is a session or two older than the read and the line says both."""
    read = row.get("as_of") or row.get("read") or NO_DATA
    quoted = str(row.get("quoted_at") or "")[:10]
    if quoted and quoted != read:
        return f"quoted {quoted}, read {read}"
    return f"read {read}"


CALIBRATION_STATES = {
    "no_gate": "the book valued the company and had priced no gate on the drug",
    "not_valued": "the book had no value for the company",
    "before_log": "before the call log began",
}
OUTCOMES = {"positive": "met its endpoint", "negative": "missed its endpoint"}


def calibration_html(cal: dict | None, limit: int | None = None) -> str:
    """Each signed readout as one line: what the share did, the stake the book had
    recorded before it, and the move the options had priced the day before. The three
    are different measures and the line keeps them apart: the reaction is one day's move
    against the benchmark, the stake is the book's swing on that outcome, and the priced
    move is the share's whole one standard deviation to the next expiry."""
    rows = list((cal or {}).get("rows") or [])
    if limit:
        rows = rows[:limit]
    if not rows:
        return ""
    out = ['<div class="lb-rows">']
    for r in rows:
        did = (f'the share moved {pct(r.get("reaction"))}' if _num(r.get("reaction"))
               else "the reaction is not measured yet")
        if r.get("state") == "priced":
            book = (f'our value was to change by {pct(r.get("book_move"), decimals=2)} of the price'
                    f' (recorded {esc(r.get("call_date"))})')
        else:
            book = esc(CALIBRATION_STATES.get(r.get("state"), NO_DATA))
        if _num(r.get("implied_move")):
            market = (f'options had priced ±{pct(r.get("implied_move"), signed=False)} '
                      f'(read {esc(r.get("implied_as_of"))})')
        else:
            market = "no priced move was on file before it"
        phase = r.get("phase")               # the readers store the phase as a number
        if phase is not None and not str(phase).lower().startswith("phase"):
            phase = f"Phase {phase}"
        what = " ".join(str(x) for x in (r.get("drug"), phase) if x)
        out.append(
            f'<div class="lb-row"><span class="lb-day">{esc(r.get("event_date") or NO_DATA)}'
            f'</span>{ticker_link(r.get("ticker"))}'
            f'<span class="lb-words">{esc(short(what, 70))} '
            f'{esc(OUTCOMES.get(r.get("outcome"), r.get("outcome") or ""))}: {did}</span>'
            f'<span class="lb-meta">{book}; {market}</span></div>')
    out.append("</div>")
    return "".join(out)


def score_line(score: dict | None) -> str:
    """How the three things on file before each result have done, a sentence each: the pass
    and miss ranges, the options' price of the event, and the change in our own value."""
    s = (score or {}).get("summary") or {}
    if not s.get("results"):
        return ""
    ranged, priced, booked = s.get("range") or {}, s.get("options") or {}, s.get("book") or {}
    n = ranged.get("results") or 0
    words = [f"Likely share moves are recorded before each result"
             + (f" from {esc(score['ranges_from'])}" if score.get("ranges_from") else "")
             + (f": {ranged['inside']} of {n} {'result' if n == 1 else 'results'} fell inside, "
                f"against a target of 8 in 10." if n else ", and no result has landed since.")]
    if priced.get("results"):
        words.append(f"Options priced a median {pct(priced['median_said'], signed=False)} for the "
                     f"event against {pct(priced['median_actual'], signed=False)} actual "
                     f"({priced['results']} results).")
    if booked.get("results"):
        words.append(f"The change in our value was a median "
                     f"{pct(booked['median_said'], signed=False, decimals=2)} of the price against "
                     f"{pct(booked['median_actual'], signed=False)} actual ({booked['results']} "
                     f"results), so it is not a forecast of the share.")
    return f'<div class="lb-warn">{" ".join(words)}</div>'


def score_html(score: dict | None) -> str:
    """Each result as a line: what the share did, then the three figures from before it."""
    rows = (score or {}).get("rows") or []
    if not rows:
        return ""
    out = ['<div class="lb-rows">']
    for r in rows:
        said, opts, book = r.get("range"), r.get("options") or {}, r.get("book")
        kind = {"pass": "passed", "miss": "missed"}.get(r.get("outcome"), "one passed and one missed")
        many = len(r.get("studies") or [])
        what = f"Phase {r.get('phase')} {kind}" + (f", {many} studies" if many > 1 else "")
        did = (f'the share moved {pct(r["move"])} against {esc(r.get("benchmark"))}'
               if _num(r.get("move")) else "the two sessions have not closed yet")
        if said:
            where = "" if r.get("inside") is None else (", inside" if r["inside"] else ", outside")
            first = (f'likely {pct(said["low"])} to {pct(said["high"])}{where} '
                     f'(recorded {esc(said["as_of"])})')
        else:
            first = ("not scored, the share had both results to answer to"
                     if r.get("outcome") == "mixed" else "no range was on file before it")
        second = (f'options {pct(opts["event_move"], signed=False)} for the event '
                  f'(read {esc(opts["as_of"])})' if _num(opts.get("event_move"))
                  else "no options read before it")
        third = (f'our value {pct(book["move"], decimals=2)} of the price' if book
                 else "no change in our value on file")
        out.append(f'<div class="lb-row"><span class="lb-day">{esc(r.get("event_date"))}</span>'
                   f'{ticker_link(r.get("ticker"))}<span class="lb-words">{what}: {did}</span>'
                   f'<span class="lb-meta">{first}; {second}; {third}</span></div>')
    out.append("</div>")
    return "".join(out)


def ranges_line(rng: dict | None) -> str:
    """The open gate's company, in a sentence: how far its share is likely to move on a pass
    and on a miss, which the breakeven odds do not say."""
    got = (rng or {}).get("by_phase") or {}
    if not got:
        why = (rng or {}).get("why")
        return f'<div class="byline">No likely share move: {esc(why)}.</div>' if why else ""
    parts = []
    for phase in (rng.get("ahead") or sorted(got, reverse=True)):
        g = got.get(str(phase)) or {}
        if g.get("pass") and g.get("miss"):
            words = tuple(f'{pct(g[o]["low"])} to {pct(g[o]["high"])}' for o in ("pass", "miss"))
            parts.append(f"on a Phase {phase} pass {words[0]}, on a miss {words[1]}")
    if not parts:
        return ""
    return ('<div class="byline">Likely move in the share itself over two sessions, from past '
            f'results at similar companies: {"; ".join(parts)}.</div>')


def history_option(row: dict) -> str:
    """A priced event as one line in the history picker."""
    return (f'{row.get("ticker")} · {row.get("expected_date") or "undated"} · '
            f'{short(row.get("title"), 50)}')


def history_event(payload: dict | None, title: str | None) -> dict | None:
    """The event of that title in a company's series, the one read last where two share it."""
    found = [e for e in (payload or {}).get("events") or [] if e.get("title") == title]
    return max(found, key=lambda e: str((e.get("rows") or [{}])[-1].get("as_of") or ""),
               default=None)


def history_svg(event: dict | None, width: int = 760) -> str:
    """The priced move by the day it was read. Nothing for fewer than two reads: one
    point is a figure, not a path, and the words carry it."""
    rows = [r for r in (event or {}).get("rows") or [] if _num(r.get("move"))]
    if len(rows) < 2:
        return ""
    return CH.line_chart(
        [{"name": "whole move to the expiry, % of the price", "colour": TK.MUTED,
          "values": [round(r["move"] * 100, 2) for r in rows]},
         {"name": "the event itself, % of the price", "colour": TK.TEXT,
          "values": [round(r["event_move"] * 100, 2) if _num(r.get("event_move")) else None
                     for r in rows]}],
        [str(r.get("as_of") or "")[5:] for r in rows], width, 200,
        y_fmt=lambda v: f"{v:,.1f}%", zero=True)


def history_words(event: dict | None) -> str:
    """The path in a sentence: how many reads, the first and the newest, and when the
    newest was quoted."""
    rows = [r for r in (event or {}).get("rows") or [] if _num(r.get("move"))]
    if not rows:
        return ('<div class="byline">No read of this event is on file.</div>')
    first, last = rows[0], rows[-1]
    words = (f'Options priced ±{pct(last["move"], signed=False)} by {esc(last.get("expiry"))} '
             f'at {pct(last.get("iv"), signed=False, decimals=0)} volatility, '
             f'{esc(quoted_words(last))}.')
    if len(rows) > 1:
        words += (f' Read on {len(rows)} days from {esc(first.get("as_of"))}, when it was '
                  f'±{pct(first["move"], signed=False)}.')
        if first.get("expiry") != last.get("expiry"):
            words += (f' The expiry read moved from {esc(first.get("expiry"))}, so the two '
                      'figures cover different spans.')
    else:
        words += " One read so far: the path draws from the second."
    if _num(last.get("event_move")):
        words += (f" Less the share's ordinary moves over the {last.get('sessions')} sessions"
                  f" to that expiry ({pct(last.get('ordinary_vol'), signed=False, decimals=0)}"
                  f" a year), the event itself is priced at "
                  f"±{pct(last['event_move'], signed=False)}.")
    words += (" The whole move falls as the event nears because fewer ordinary days are"
              " left in it; the event's own line is the one to compare across days. Reads"
              " come by turns, so the days are not evenly spaced.")
    return f'<div class="byline">{words}</div>'


def calibration_line(cal: dict | None) -> str:
    """One sentence on how the book's stakes have compared with what shares did."""
    s = (cal or {}).get("summary") or {}
    priced, states = s.get("priced") or {}, s.get("states") or {}
    since_log = sum((states.get(k) or {}).get("events") or 0
                    for k in ("priced", "no_gate", "not_valued"))
    if not since_log:
        return ""
    held = (states.get("priced") or {}).get("events") or 0
    words = (f"Of {since_log} signed readouts since the call log began on "
             f"{esc(cal.get('log_start'))}, the book had priced a gate on the drug for {held}.")
    if priced.get("events"):
        beyond = (priced.get("verdicts") or {}).get("size") or 0
        words += (f" Where it had and the reaction is measured ({priced['events']}), the "
                  f"median stake was {pct(priced.get('median_abs_book_move'), signed=False, decimals=2)}"
                  f" of the price against a median move of "
                  f"{pct(priced.get('median_abs_reaction'), signed=False)}, and {beyond} moved "
                  f"further than any odds could carry the asset as the book sizes it.")
    return f'<div class="lb-warn">{words}</div>'


# --- the gate cockpit -----------------------------------------------------------------------
def gate_href(ticker, asset_id) -> str:
    """The cockpit with one gate open: ``?t=gates&g=TICKER-ASSET``."""
    safe = ticker if TICKER.fullmatch(str(ticker or "")) else ""
    aid = asset_id if isinstance(asset_id, int) and not isinstance(asset_id, bool) else ""
    return f"?engine=strategy&t=gates&g={safe}-{aid}"


def per_share(value) -> str:
    return f"{value:,.2f}" if _num(value) else NO_DATA


def _legs(row: dict) -> tuple:
    """(rest, failure, success) per share from a gate row's recorded legs."""
    span, rest, fair = row.get("span"), row.get("rest"), row.get("fair_value")
    if not all(_num(v) for v in (span, rest, fair, row.get("p_book"))):
        return None, None, None
    failure = (fair - rest) - row["p_book"] * span
    return rest, failure, failure + span


def gate_price_words(row: dict) -> str:
    """What the price says about one gate, in its regime: the odds it pays for, or where
    it sits outside both outcomes, the payoff it needs. Never "no odds" and nothing more."""
    p, price = row.get("p_mkt"), row.get("price")
    if not _num(p):
        return "the price cannot be read against the legs"
    if 0 <= p <= 1:
        return f"the price pays for {odds(p)}"
    rest, failure, success = _legs(row)
    if p > 1 and _num(success) and success > 0 and _num(price):
        return (f"the price needs the asset worth {(price - rest) / success:.1f}x the "
                "book's value if it passes")
    if p < 0 and _num(failure) and _num(price):
        return (f"the price is {per_share(rest + failure - price)} a share under the "
                "book's value if it fails")
    return "the price sits outside both outcomes"


def gate_option(row: dict) -> str:
    """A gate as one line in the picker."""
    return (f'{row.get("expected_date") or "undated"} · {row.get("ticker")} · '
            f'{short(row.get("asset_name") or "a gate", 40)}')


def cockpit_head_html(c: dict) -> str:
    """The three figures and the verdict in words, before anything else."""
    if not c:
        return ""
    be, book = c.get("breakeven"), c.get("p_book")
    gate, needs = c.get("gate") or {}, c.get("needs") or {}
    regime = c.get("regime")
    gap = (f"{(be - book) * 100:+.0f} points" if _num(be) and _num(book)
           and regime == "odds" else "outside the legs")
    out = ['<div class="lb-stats">',
           _stat("Breakeven odds", odds(be),
                 "the odds at which the book's value equals the price"
                 + ("; over 100%, no odds reach it" if _num(be) and be > 1 else
                    "; below nought, the price is under the failure case"
                    if _num(be) and be < 0 else "")),
           _stat("The book holds", odds(book), "from the same day's legs"),
           # The model's arithmetic until the odds beat a constant (the line below).
           _stat("Gap", esc(gap), REGIME_WORDS.get(regime, "")),
           _stat("Gate swings", share(gate.get("share")), "of the book's value"),
           "</div>"]
    if regime == "odds":
        line = (f"The price pays for {odds(be)} that the gate passes, against the book's "
                f"{odds(book)}. That is a disagreement about odds, and the readout "
                "settles it.")
    elif needs.get("kind") == "above success" and _num(needs.get("multiple")):
        line = (f"The price sits above the book's value even if the gate passes: it needs "
                f"the asset worth {needs['multiple']:.1f}x the book's value if it passes, "
                f"{per_share(needs.get('gap'))} a share more. The readout cannot settle that; "
                "the question is the payoff, not the odds.")
    elif needs.get("kind") == "below failure":
        line = (f"The price is {per_share(-(needs.get('gap') or 0))} a share under the "
                "book's value even if the gate fails. The disagreement is about the failure "
                "case or the rest of the company, not the odds.")
    else:
        line = "The price cannot be read against this gate's legs."
    out.append(f'<div class="lb-sentence">{esc(line)}</div>')
    out.append(f'<div class="lb-warn">{esc(OT.caveat(c.get("calibration")))}</div>')
    out.append(f'<div class="byline">{esc(gate.get("asset_name"))}, '
               f'{esc(gate.get("gate_label") or "the next gate")}, due '
               f'{esc(gate.get("expected_date") or NO_DATA)}. Legs and price as recorded '
               f'{esc(c.get("as_of") or NO_DATA)}.</div>')
    return "".join(out)


def legs_figure(c: dict, width: int = 760) -> str:
    legs = (c or {}).get("legs") or {}
    rest = legs.get("rest")
    if not _num(rest):
        return ""
    pts = [{"label": "fails", "value": rest + legs["failure"], "tone": "down"},
           {"label": "book now", "value": legs.get("fair_value"), "tone": "now"},
           {"label": "passes", "value": rest + legs["success"], "tone": "up"}]
    return CH.legs_line(pts, legs.get("price"), width=width,
                        caption="the company's value per share in each outcome, the rest "
                                "of the company included")


def _step_words(row: dict) -> tuple:
    kind = row.get("kind")
    if kind == "multiple":
        return f"x{row['low_step']:g}", f"x{row['high_step']:g}"
    if kind == "years":
        return (f"{row['low_step']:+d} yr", f"{row['high_step']:+d} yr")
    return (f"{row['low_step'] * 100:+.0f} pt", f"{row['high_step'] * 100:+.0f} pt")


def tornado_figure(c: dict, width: int = 760) -> str:
    """Which input moves the breakeven most, at the settings in force."""
    rows = [r for r in (c or {}).get("tornado") or [] if r.get("why") is None
            and _num(r.get("low")) and _num(r.get("high"))]
    centre = (c or {}).get("breakeven_set")
    if not rows or not _num(centre):
        return ""
    drawn = []
    for r in rows:
        lo, hi = _step_words(r)
        drawn.append({"label": f"{r['label']} {lo} / {hi}", "low": r["low"], "high": r["high"]})
    return CH.tornado(drawn, width=width, height=34 + 28 * len(drawn), centre=centre,
                      value_fmt=lambda v: f"{v * 100:.0f}%", label_width=200)


def tornado_note(c: dict) -> str:
    skipped = [r for r in (c or {}).get("tornado") or [] if r.get("why")]
    ignored = (c or {}).get("ignored") or {}
    bits = [f"{r['label']}: {r['why']}" for r in skipped]
    bits += [f"{k}: {v}" for k, v in ignored.items() if k not in {r["key"] for r in skipped}]
    if not bits:
        return ""
    return ('<div class="byline">Not read by this model. ' + esc("; ".join(bits)) + ".</div>")


# --- Draft: a test's result -----------------------------------------------------------------
def tries_line(tries: dict | None) -> str:
    t = tries or {}
    if not t:
        return ""
    return (f'This exact rule has been tested {t.get("this_rule", 0)} '
            f'time{"s" if t.get("this_rule") != 1 else ""}; the lab has run '
            f'{t.get("lab", 0)} tests on {t.get("rules", 0)} rules. A rule that passes '
            f'is one of all of them.')


def path_figure(test: dict | None, width: int = 760) -> str:
    if not test or not test.get("path"):
        return ""
    side = SIDE_WORDS.get((test.get("spec") or {}).get("side"), "")
    return CH.event_path(test["path"], width=width,
                         caption=f"above nought is the side the rule claims ({side}); "
                                 "before costs; band is the middle half of events")


def _stat(label, value, note="") -> str:
    return (f'<div class="lb-stat"><div class="k">{esc(label)}</div>'
            f'<div class="v">{value}</div>'
            + (f'<div class="n">{esc(note)}</div>' if note else "") + "</div>")


def result_html(test: dict | None) -> str:
    """A test's answer: the verdict first, then the counts the verdict rests on, how many
    tests stand behind it, and what was left out and why."""
    if not test:
        return ""
    r = test.get("result") or {}
    net = r.get("over_placebo_net") or {}
    verdict = r.get("verdict") or "nothing to measure"
    passed = bool(r.get("passes_backtest"))
    out = [f'<div class="lb-verdict {"pass" if passed else "no"}">'
           f'<span class="lb-v">{"Passes the backtest" if passed else "Does not pass"}'
           f'</span> {esc(verdict)}</div>']
    if test.get("warning"):
        out.append(f'<div class="lb-warn">{esc(test["warning"])}</div>')
    if r.get("measured"):
        need = test.get("t_needed")
        out.append('<div class="lb-stats">')
        out.append(_stat("Events measured", f'{r["measured"]:,}',
                         f'{net.get("companies", 0)} companies, {net.get("months", 0)} months'))
        out.append(_stat("Median against XBI", pct(r.get("median_against_xbi")),
                         f'at {test["spec"]["horizon"]} sessions'))
        out.append(_stat("On the rule's side of XBI", share(r.get("on_side_of_xbi")),
                         f'placebo {share(r.get("placebo_on_side_of_xbi"))}'))
        out.append(_stat("Over placebo, after costs", pct(net.get("mean")),
                         f'median {pct(net.get("median"))}'))
        out.append(_stat("t by month", tstat(net.get("t_by_month")),
                         f'needs {need:.0f}' if _num(need) else ""))
        out.append(_stat("t by company", tstat(net.get("t_by_company")),
                         f'needs {need:.0f}' if _num(need) else ""))
        out.append("</div>")
        halves = r.get("halves") or []
        if halves:
            out.append('<div class="byline">Halves: ' + "; ".join(
                f'{esc(h.get("first", "")[:7])} to {esc(h.get("last", "")[:7])} '
                f'{pct(h.get("mean"))} (t {tstat(h.get("t_by_month"))})' for h in halves)
                + f'. Spread charged: median {pct(r.get("median_spread"), signed=False)} a '
                  f'round trip. {esc(r.get("costs") or "")}.</div>')
        fwd = r.get("forward") or {}
        if "since" in fwd:
            out.append(f'<div class="byline">Since the rule was written on '
                       f'{esc(fwd["since"])}: {fwd.get("n", 0)} events, the only part of '
                       f'the record that cannot have been fitted.</div>')
    line = tries_line(test.get("tries"))
    if line:
        out.append(f'<div class="byline">{esc(line)}</div>')
    left = test.get("left_out") or {}
    dropped = r.get("dropped") or {}
    words = {"inside_gap": "inside the gap", "other_engine": "on another engine",
             "outside_band": "outside the market value band",
             "no_market_value": "with no market value on file", "same_day": "on the same day",
             "no_entry_day": "with no session after them", "no_price_at_entry":
             "with no price at entry", "window_not_over": "whose window has not closed",
             "too_thin_to_trade": "too thin to trade", "no_spread": "with no spread on file",
             "no_placebo": "with no placebo"}
    gone = [f'{v:,} {words.get(k, k)}' for k, v in {**left, **dropped}.items() if v]
    out.append(f'<div class="byline">Found {test.get("found", 0):,} events'
               + (f'; left out {", ".join(gone)}' if gone else "") + '.</div>')
    for note in test.get("notes") or []:
        out.append(f'<div class="byline">{esc(note)}</div>')
    return "".join(out)


def floors_html(test: dict | None) -> str:
    rows = (test or {}).get("by_liquidity_floor") or []
    if not rows:
        return ""
    out = ['<table class="lb-table"><thead><tr><th>Traded a day at least</th>'
           '<th>Measured</th><th>Median against XBI</th><th>t by month</th>'
           '<th>t by company</th></tr></thead><tbody>']
    for f in rows:
        out.append(f'<tr><td>{money(f.get("floor")) if f.get("floor") else "no floor"}</td>'
                   f'<td>{f.get("measured", 0):,}</td>'
                   f'<td>{pct(f.get("median_against_xbi"))}</td>'
                   f'<td>{tstat(f.get("t_by_month"))}</td>'
                   f'<td>{tstat(f.get("t_by_company"))}</td></tr>')
    out.append("</tbody></table>")
    return "".join(out)


def horizons_html(test: dict | None) -> str:
    rows = (test or {}).get("other_horizons") or {}
    if not rows:
        return ""
    out = ['<table class="lb-table"><thead><tr><th>Horizon</th><th>Measured</th>'
           '<th>Median against XBI</th><th>On side</th><th>Placebo</th><th>t by month</th>'
           '</tr></thead><tbody>']
    for label, h in rows.items():
        out.append(f'<tr><td>{esc(label)}</td><td>{h.get("measured", 0):,}</td>'
                   f'<td>{pct(h.get("median_against_xbi"))}</td>'
                   f'<td>{share(h.get("on_side_of_xbi"))}</td>'
                   f'<td>{share(h.get("placebo_on_side_of_xbi"))}</td>'
                   f'<td>{tstat(h.get("t_by_month"))}</td></tr>')
    out.append("</tbody></table>")
    return ("".join(out) + '<div class="byline">Another horizon is context, not a second '
            'chance: the rule is judged at the horizon it names.</div>')


def draft_status(draft: dict | None, standard: dict | None) -> str:
    """What the page says about a rule draft before it is tested."""
    if not draft or draft.get("kind") != "rule":
        return ""
    s = standard or {}
    reg = draft.get("registered")
    if reg:
        return (f'<div class="byline">On the register as {esc(reg["name"])}, '
                f'{esc(reg["basis"]).replace("_", " ")}, {esc(reg["status"])}. '
                f'Tested {draft.get("tests", 0)} times.</div>')
    tested = draft.get("tests", 0)
    if tested:
        return (f'<div class="lb-warn">Tested {tested} time{"s" if tested != 1 else ""} and '
                f'not written down: if it is put on the register now it goes in as searched '
                f'and needs t of {s.get("t_searched", 3):.0f}.</div>')
    return (f'<div class="lb-warn">Not tested and not written down. Write it down first and '
            f'it needs t of {s.get("t_written_first", 2):.0f}; test it first and it counts '
            f'as searched and needs {s.get("t_searched", 3):.0f}.</div>')


def thesis_body(read: dict) -> dict:
    """A read draft as the thesis log takes it."""
    return {"ticker": str(read.get("ticker") or "").upper(), "side": read.get("side"),
            "horizon_days": int(read.get("horizon_days") or 90),
            "claim": read.get("claim") or "", "rests_on": read.get("rests_on") or "",
            "wrong_if": read.get("wrong_if") or ""}


# --- Record ---------------------------------------------------------------------------------
def register_html(payload: dict | None) -> str:
    """Every rule on the register, kept or dropped, each with its verdict."""
    rows = (payload or {}).get("signals") or []
    if not rows:
        return ""
    out = ['<div class="lb-rows">']
    for s in rows:
        r = s.get("result") or {}
        net = r.get("over_placebo_net") or {}
        figures = (f'{r.get("measured", 0):,} measured, median {pct(r.get("median_against_xbi"))} '
                   f'against XBI, t {tstat(net.get("t_by_month"))} by month and '
                   f'{tstat(net.get("t_by_company"))} by company'
                   if r.get("measured") else "not measured")
        out.append(
            f'<div class="lb-row lb-reg"><span class="lb-name">{esc(s.get("name"))}</span>'
            f'{status_chip(s.get("status"))}'
            f'<span class="lb-words" title="{esc(s.get("rule"))}">{esc(short(s.get("rule"), 150))}'
            f'</span><span class="lb-meta">{esc(SIDE_WORDS.get(s.get("side"), ""))} over '
            f'{esc(s.get("horizon_days"))} sessions; written {esc(s.get("written"))}, '
            f'{esc(str(s.get("basis") or "").replace("_", " "))}; {figures}. '
            f'{esc(s.get("verdict") or "")}</span></div>')
    out.append("</div>")
    return "".join(out)


def register_line(payload: dict | None, tries: dict | None) -> str:
    p = payload or {}
    rows = p.get("signals") or []
    passed = sum(1 for s in rows if s.get("status") == "passed")
    t = tries or {}
    return (f'<div class="byline">{len(rows)} rules on the register, {p.get("dropped", 0)} '
            f'dropped, {passed} passed. The lab has run {t.get("tests", 0)} tests on '
            f'{t.get("rules", 0)} distinct rules. Passing is a backtest on the book\'s own '
            f'names and is never proven until it holds outside them.</div>')


def theses_html(payload: dict | None) -> str:
    rows = (payload or {}).get("theses") or []
    summary = (payload or {}).get("summary") or {}
    if not rows:
        return ('<div class="byline">No read is on the record yet. Write one in Draft and '
                'put it on the record: it is marked against XBI on its due date and never '
                'changed.</div>')
    out = [f'<div class="byline">{summary.get("theses", 0)} reads, {summary.get("open", 0)} '
           f'open, {summary.get("marked", 0)} marked, {summary.get("right", 0)} right, on '
           f'{summary.get("companies", 0)} companies and {summary.get("starting_days", 0)} '
           f'starting days.</div><div class="lb-rows">']
    for t in rows:
        state = t.get("status") or "open"
        mark = (f'{pct(t.get("excess"))} against XBI'
                + (" so far" if state == "open" else
                   (", right" if t.get("right") else ", wrong")))
        out.append(
            f'<div class="lb-row"><span class="lb-day">{esc(t.get("as_of"))}</span>'
            f'{ticker_link(t.get("ticker"))}<span class="lb-st {esc(state)}">{esc(state)}</span>'
            f'<span class="lb-words">{esc(short(t.get("claim"), 140))}</span>'
            f'<span class="lb-meta">{esc(SIDE_WORDS.get(t.get("side"), ""))} by '
            f'{esc(t.get("due"))}; {mark}</span></div>')
    out.append("</div>")
    return "".join(out)


# --- the Investment Portfolio (P1) -----------------------------------------------------------
COHORT_WORDS = {"pharma": "Big pharma", "biotech": "Biotech", "cellgene": "Cell and gene"}
SIGNAL_WORDS = (("street", "Street target"), ("value", "L5 value"), ("momentum", "Momentum"),
                ("funding", "Funding"), ("steadiness", "Steadiness"))


def _pips(ranks: dict, neutral: dict) -> str:
    """The five signal ranks as five short bars, 0 to 1; a neutral input is hatched."""
    out = ['<span class="pf-pips">']
    for key, words in SIGNAL_WORDS:
        v = (ranks or {}).get(key)
        h = max(2, round(14 * v)) if _num(v) else 2
        why = (neutral or {}).get(key)
        title = f"{words}: {why}" if why else f"{words}: {share(v)} of the way up its cohort"
        cls = "pf-pip neutral" if why else "pf-pip"
        out.append(f'<i class="{cls}" style="height:{h}px" title="{esc(title)}"></i>')
    out.append("</span>")
    return "".join(out)


def _gap(value) -> str:
    if not _num(value):
        return '<span class="pf-na">none</span>'
    if abs(value) < 0.005:
        return "0%"
    cls = "up" if value > 0 else "down"
    return f'<span class="{cls}">{pct(value, decimals=0)}</span>'


def portfolio_stats_html(p: dict | None) -> str:
    p = p or {}
    if not p.get("run"):
        return ""
    mix = p.get("cohort_mix") or {}
    bench = p.get("benchmark") or {}
    med = p.get("medians") or {}
    def tile(k, v, n):
        return (f'<div class="lb-stat"><div class="k">{esc(k)}</div><div class="v">{v}</div>'
                f'<div class="n">{esc(n)}</div></div>')
    street, value = med.get("street_upside") or {}, med.get("value_upside") or {}
    return ('<div class="lb-stats">'
            + tile("Holdings", f'{len(p.get("holdings") or [])}',
                   f'of {p.get("eligible")} eligible names')
            + tile("Mix", " / ".join(share(mix.get(c)) for c in ("pharma", "biotech", "cellgene")),
                   "pharma / biotech / cell and gene")
            + tile("Benchmark", f'{share(bench.get("XLV"))} XLV',
                   f'{share(bench.get("XBI"))} XBI, and a 1,000-set placebo')
            + tile("Street target, median", pct(street.get("held"), decimals=0),
                   f'over price; eligible {pct(street.get("eligible"), decimals=0)}')
            + tile("L5 value, median", pct(value.get("held"), decimals=0),
                   f'over price; eligible {pct(value.get("eligible"), decimals=0)}')
            + tile("First read", esc(p.get("first_read") or ""),
                   f'{p.get("builds", 0)} build{"" if p.get("builds") == 1 else "s"} logged')
            + "</div>")


def portfolio_html(p: dict | None) -> str:
    """The holdings, largest first: weight as a bar, the stated gaps, and the five ranks."""
    rows = sorted((p or {}).get("holdings") or [], key=lambda r: -(r.get("weight") or 0))
    if not rows:
        return ""
    top = max(r.get("weight") or 0 for r in rows) or 1
    out = ['<table class="lb-table pf-table"><thead><tr><th>Company</th><th>Cohort</th>'
           '<th class="pf-wcol">Weight</th><th>Street</th><th>L5</th><th>Momentum</th>'
           '<th>Volatility</th><th>Funding</th><th title="Street, L5 value, momentum, '
           'funding, steadiness: each ranked 0 to 1 within its cohort">Signals</th>'
           '<th>Rank</th></tr></thead><tbody>']
    for r in rows:
        w = r.get("weight") or 0
        out.append(
            f'<tr><td>{ticker_link(r.get("ticker"), r.get("name"))}'
            f'<span class="pf-name">{esc(short(r.get("name"), 28))}</span></td>'
            f'<td class="pf-co">{esc(COHORT_WORDS.get(r.get("cohort"), r.get("cohort")))}</td>'
            f'<td class="pf-wcol"><span class="pf-w">{w * 100:.1f}%</span>'
            f'<span class="pf-bar"><i style="width:{100 * w / top:.0f}%"></i></span></td>'
            f'<td>{_gap(r.get("street_upside"))}</td><td>{_gap(r.get("value_upside"))}</td>'
            f'<td>{_gap(r.get("momentum"))}</td><td>{share(r.get("vol"))}</td>'
            f'<td class="pf-co">{esc(r.get("funding_why") or "")}</td>'
            f'<td>{_pips(r.get("ranks"), r.get("neutral"))}</td>'
            f'<td>{esc(r.get("rank"))}</td></tr>')
    out.append("</tbody></table>")
    return "".join(out)


def portfolio_notes_html(p: dict | None) -> str:
    p = p or {}
    if not p.get("run"):
        return ""
    parts = []
    neutral = [(r.get("ticker"), k, why) for r in (p.get("holdings") or []) + (p.get("outside") or [])
               for k, why in (r.get("neutral") or {}).items()]
    if neutral:
        parts.append('<div class="lb-warn">Read neutral, not estimated: ' + "; ".join(
            f'{esc(t)} {esc(dict(SIGNAL_WORDS).get(k, k).lower())} ({esc(why)})'
            for t, k, why in neutral) + ".</div>")
    outside = p.get("outside") or []
    if outside:
        parts.append('<div class="byline">Just outside: ' + ", ".join(
            f'{ticker_link(r.get("ticker"), r.get("name"))} ({esc(r.get("rank"))})'
            for r in outside) + ".</div>")
    sw = p.get("signal_weights") or {}
    parts.append(
        '<div class="byline">Built ' + esc(p.get("run")) + " on closes of "
        + esc(p.get("price_date")) + " by the rule registered before it was computed ("
        + esc(p.get("registered")) + "): "
        + ", ".join(f'{esc(dict(SIGNAL_WORDS).get(k, k).lower())} {share(v)}'
                    for k, v in sw.items())
        + ". The 20 highest scores, each weighted by its score over its volatility (Grinold), "
        "2.5% to 8% a name, no cohort over 50%. Rebuilt each month end; none of the book's "
        "signals has passed its own test yet, so this is a forecaster on trial. "
        f'The case for each name is in {esc(p.get("doc"))}.</div>')
    return "".join(parts)
