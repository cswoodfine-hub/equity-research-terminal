"""The Strategy page in one read: the book's reads framed by theme and by horizon.

The page sits in the middle of the engine dial and runs across all three engines. It asks
three questions of the book, each over three horizons:

- **Growth.** Who is growing revenue, what the book's own value says against the price,
  and whose results the book has just read.
- **Catalysts and volatility.** The priced gates ahead, each with the per-share swing the
  book carries either way, ranked by that swing against the price.
- **Buyouts.** Acquisitions announced and reported, deals agreed and not completed, and
  the procurement lab (``lab``), which lines up small and mid-cap targets against the
  big pharma acquirers whose research they fit.

The horizons are windows on dates, not holding periods: day is the five sessions ahead
(and, for things that have happened, the week behind), swing is two to twelve weeks, and
growth is the long view past that. Risk is a separate factor carried on every row, from
facts with their thresholds stated (``risk_of``), and filtered on its own.

What this is not. Nothing here is advice and nothing here is an edge. Every figure is one
the book already holds: the gate legs and prices are the last refresh's ``gate_calls``,
the values its ``model_calls``, the growth and loss of exclusivity the screen's, the cash
the runway's. No signal in ``data/signals.csv`` has passed its test, the model's calls
have not beaten the street's (``call_log.score``), and both statements ride on the read so
the page cannot leave them off. The procurement lab's fit is a count of stated conditions,
not a probability: the rule is registered as ``takeover_fit`` and has not been measured.

Reads only. Nothing here writes to the book.
"""

from __future__ import annotations

import datetime as dt
import math
import re
import statistics

import db
import reliability

THEMES = ("growth", "catalysts", "buyouts")
THEME_LABELS = {"growth": "Growth", "catalysts": "Catalysts and volatility",
                "buyouts": "Buyouts"}
HORIZONS = ("day", "swing", "growth")
HORIZON_LABELS = {"day": "Day", "swing": "Swing", "growth": "Growth"}
# Days ahead of today a dated event must fall in; a month-only date counts where any day
# of its month does.
AHEAD = {"day": (0, 7), "swing": (8, 84), "growth": (85, 730)}
# Days behind today for things that have happened: results read, deals announced.
BEHIND = {"day": 7, "swing": 90, "growth": 1825}
HORIZON_WORDS = {
    "day": "the next five sessions, and the week behind for what has happened",
    "swing": "two to twelve weeks ahead, and the last 90 days behind",
    "growth": "past twelve weeks ahead, and five years behind",
}
RISKS = ("low", "medium", "high")
ENGINES = ("pharma", "biotech", "cellgene")

# --- risk, from facts with their thresholds stated ------------------------------------
CARRIES = 0.20          # a gate whose swing is a fifth of the book's value carries it
SHORT_RUNWAY = 12       # months of cash at the trailing burn
LONG_RUNWAY = 24
VOL_SESSIONS = 63       # three months of closes for realised volatility
HIGH_VOL = 0.60         # annualised
LOW_VOL = 0.30
RISK_WORDS = {
    "high": "a single gate carries a fifth or more of the book's value, or under 12 "
            "months of cash, or volatility of 60% or more a year",
    "low": "no gate carries a fifth of the value, cash-generating or 24 months of cash "
           "or more, and volatility under 30% a year",
    "medium": "neither of those",
}

# --- growth ---------------------------------------------------------------------------
FAST_GROWTH = 0.10      # revenue growth a year that the swing view asks for
MIN_REVENUE = 100e6     # under this a growth rate is a small base moving, not a business
RESULT_CHANGES = ("press_results", "pulse_earnings")

# --- the procurement lab --------------------------------------------------------------
SME_CAP = 10e9          # small and mid caps: a market value under $10bn
AFFORDABLE = 0.10       # a target worth a tenth of the acquirer or less
NEEDS_LOE = 0.20        # a fifth of revenue losing exclusivity inside five years
MATRIX_TARGETS = 12      # targets in the lab's grid, every acquirer against each
LATE_STAGES = ("Approved", "Marketed", "Filed", "Phase 3", "Phase 2/3")
_PHASE_RANK = {"Preclinical": 0, "Early Phase 1": 1, "Phase 1": 2, "Phase 1/2": 3,
               "Phase 2": 4, "Phase 2/3": 5, "Phase 3": 6, "Filed": 7, "Approved": 8,
               "Marketed": 9}
FIT = (
    ("area", "aligned research: the acquirer has a marketed or Phase 2 or later asset in "
             "the target's lead area"),
    ("platform", "a shared platform: both run assets in one modality theme (RNA, cell "
                 "therapy, gene editing and the rest)"),
    ("bought_there", "the acquirer has announced an acquisition in that area inside five "
                     "years"),
    ("needs", "the acquirer has a fifth or more of its revenue losing exclusivity inside "
              "five years"),
    ("affordable", "the target is worth a tenth of the acquirer or less"),
    ("late", "the target's lead asset is in Phase 3, filed or marketed"),
)
FIT_RULE = "takeover_fit"

EDGE_LINE = ("So nothing on this page is an edge, and the day view least of all: no read "
             "in the book has been tested over one to five sessions.")
ADVICE_LINE = ("Research, not advice: the page frames the book's reads by theme and "
               "horizon. Size and exit show the book's own arithmetic for a figure you "
               "enter; they are not instructions.")


# --- dates ----------------------------------------------------------------------------

def _day(value) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def span_of(value) -> tuple | None:
    """The first and last day a stored date can mean: a day is itself, a month-only date
    ("2026-12", as the calendar keeps it) is its whole month."""
    text = str(value or "").strip()
    if len(text) >= 10:
        day = _day(text)
        return (day, day) if day else None
    if len(text) == 7:
        first = _day(text + "-01")
        if not first:
            return None
        nxt = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        return first, nxt - dt.timedelta(days=1)
    return None


_PHASE = re.compile(r"^\s*phase\s*([1-4])(?:\s*/\s*([1-4]))?\b", re.I)


# A study that will not make a headline: its result is adverse events, access or the
# registry's own close. Read from the registry title where no analyst has filed it.
_QUIET_TITLE = re.compile(
    r"\b(open[- ]label extension|extension (study|trial|period)|long[- ]term (safety|"
    r"extension|follow[- ]?up)|extended access|expanded access|continued access|"
    r"roll[- ]?over)\b", re.I)


def quiet_reason(row: dict, settled: dict) -> str | None:
    """Why a readout will not move anything, or None. A study the settled register has
    read (``settled_readouts``, a kind that decides nothing) says so in its own words;
    otherwise an extension, access or long-term safety study by its registry title."""
    import settled_readouts
    entry = settled.get((row.get("asset_id"), row.get("study")))
    if entry and entry.get("kind") in settled_readouts.KINDS:
        return settled_readouts.KINDS[entry["kind"]]
    if _QUIET_TITLE.search(" ".join(str(row.get(k) or "") for k in ("trial_title", "title"))):
        return "an extension, access or long-term safety study, by its registry title"
    return None


def phase_of(title) -> int | None:
    """The phase a registry title leads with ("Phase 2/3, ..." is 3), or None."""
    m = _PHASE.match(str(title or ""))
    if not m:
        return None
    return int(m.group(2) or m.group(1))


def ahead_in(value, horizon: str, today: dt.date) -> bool:
    span = span_of(value)
    if not span:
        return False
    lo, hi = AHEAD[horizon]
    return span[1] >= today + dt.timedelta(days=lo) and span[0] <= today + dt.timedelta(days=hi)


_EXACT = ("confirmed", "stated")


def due_in(row: dict, horizon: str, today: dt.date) -> bool:
    """Whether an event belongs in a horizon. By its date, as ``ahead_in`` reads it; and
    a period the company has guided to that ends this month is also this week's, since
    its result can come any day now (a Q4 2026 readout on 6 December)."""
    if ahead_in(row.get("expected_date"), horizon, today):
        return True
    if horizon != "day" or not row.get("guided"):
        return False
    if str(row.get("date_confidence") or "").lower() in _EXACT:
        return False
    end = _day(row.get("expected_date"))
    return bool(end) and today <= end and (end.year, end.month) == (today.year, today.month)


def days_left(row: dict, today: dt.date) -> int | None:
    """Days to a day the FDA or the company set, or None where the date is a period or
    a registry estimate, whose day is not known."""
    if str(row.get("date_confidence") or "").lower() not in _EXACT:
        return None
    day = _day(row.get("expected_date"))
    return (day - today).days if day and len(str(row.get("expected_date"))) >= 10 else None


def behind_in(value, horizon: str, today: dt.date) -> bool:
    day = _day(value)
    return bool(day) and today - dt.timedelta(days=BEHIND[horizon]) <= day <= today


# --- risk -----------------------------------------------------------------------------

def volatility(closes) -> float | None:
    """Annualised volatility of daily log returns over the closes given, oldest first.
    None on fewer than twenty returns, which is not enough to say."""
    values = [c for c in closes if isinstance(c, (int, float)) and c > 0]
    returns = [math.log(b / a) for a, b in zip(values, values[1:])]
    if len(returns) < 20:
        return None
    return statistics.stdev(returns) * math.sqrt(252)


def risk_of(ticker: str, inputs: dict) -> dict:
    """The facts that make a name risky, and the level they add up to under the written
    thresholds (``RISK_WORDS``). A fact the book does not hold is named as unknown and
    never counts towards low."""
    gates = [g for g in inputs["gates"] if g["ticker"] == ticker]
    carried = max(gates, key=lambda g: g.get("share") or 0, default=None)
    carried = carried if carried and (carried.get("share") or 0) >= CARRIES else None
    run = inputs["runway"].get(ticker) or {}
    months = run.get("runway_months")
    burn = run.get("burn_annual")
    generating = run.get("stage") == "commercial" or (isinstance(burn, (int, float)) and burn >= 0)
    vol = inputs["vol"].get(ticker)
    reasons, unknown = [], []
    if carried:
        reasons.append(f"{carried['asset_name'] or 'one gate'} carries "
                       f"{carried['share']:.0%} of the book's value")
    if isinstance(months, (int, float)) and months < SHORT_RUNWAY:
        reasons.append(f"{months:.0f} months of cash at the trailing burn")
    if vol is not None and vol >= HIGH_VOL:
        reasons.append(f"volatility {vol:.0%} a year")
    if vol is None:
        unknown.append("volatility")
    if not generating and months is None:
        unknown.append("runway")
    if reasons:
        level = "high"
    elif (vol is not None and vol < LOW_VOL
          and (generating or (isinstance(months, (int, float)) and months >= LONG_RUNWAY))):
        level = "low"
    else:
        level = "medium"
    return {"level": level, "reasons": reasons, "unknown": unknown,
            "volatility": vol, "runway_months": months, "cash_generating": generating,
            "carried_by": carried["asset_name"] if carried else None}


def _keep(row: dict, risk: str | None, engine: str | None, ticker: str | None = None) -> bool:
    if ticker and row.get("ticker") != ticker:
        return False
    if risk and row.get("risk", {}).get("level") != risk:
        return False
    return not engine or row.get("engine") == engine


# --- the three themes -----------------------------------------------------------------

def catalyst_rows(inputs: dict, horizon: str, today: dt.date) -> dict:
    """Priced gates dated inside the horizon, ranked by the book's swing against the
    price, with the dated events in the window that carry no priced gate counted and
    listed apart so a gap in the pricing is not read as a quiet week."""
    names = inputs["companies"]
    rows = []
    for g in inputs["gates"]:
        if not due_in(g, horizon, today) or g["ticker"] not in names:
            continue
        now, up, down = g["per_share_now"], g["per_share_success"], g["per_share_failure"]
        price = g.get("price")
        if not all(isinstance(v, (int, float)) for v in (now, up, down)):
            continue
        swing = up - down
        tier = reliability.grade(g["ticker"])
        rows.append({
            "ticker": g["ticker"], "name": names[g["ticker"]]["name"],
            "engine": names[g["ticker"]]["engine"],
            # The audit tier the book's value per share at each leg is shown under (R11a).
            "tier": tier["tier"], "tier_label": tier["label"],
            "catalyst_id": g["catalyst_id"], "asset": g["asset_name"],
            "gate": g["gate_label"], "trial": g["trial"],
            "expected_date": g["expected_date"], "date_confidence": g["date_confidence"],
            "guided": g.get("guided", False), "days_to": days_left(g, today),
            "date_note": g.get("date_note"), "date_url": g.get("date_url"), "kind": g.get("kind"),
            "p_gate": g["p_gate"], "price": price,
            "per_share_now": now, "per_share_success": up, "per_share_failure": down,
            "if_passes": up - now, "if_fails": down - now,
            "swing_to_price": swing / price if isinstance(price, (int, float)) and price > 0 else None,
            "share": g.get("share"),
            "risk": risk_of(g["ticker"], inputs),
        })
    rows.sort(key=lambda r: -(r["swing_to_price"] or 0))
    priced = {g["catalyst_id"] for g in inputs["gates"]}
    unpriced = [{"ticker": c["ticker"], "name": names[c["ticker"]]["name"],
                 "engine": names[c["ticker"]]["engine"], "catalyst_id": c["id"],
                 "kind": c["catalyst_type"], "title": c["title"],
                 "asset": c.get("asset_name"), "phase": phase_of(c["title"]),
                 "expected_date": c["expected_date"],
                 "date_confidence": c["date_confidence"],
                 "guided": bool(c.get("guided")), "quiet": c.get("quiet"),
                 "days_to": days_left(c, today),
                 "date_note": c.get("date_note"), "date_url": c.get("date_url"),
                 "trial_title": c.get("trial_title"),
                 "risk": risk_of(c["ticker"], inputs)}
                for c in inputs["catalysts"]
                if c["id"] not in priced and c["ticker"] in names
                and due_in(c, horizon, today)]
    unpriced.sort(key=lambda r: span_of(r["expected_date"])[0])
    return {"rows": rows, "unpriced": unpriced}


def growth_rows(inputs: dict, horizon: str, today: dt.date) -> dict:
    """Day: the companies whose results the book read in the week. Swing: revenue growing
    10% or more with a dated event inside twelve weeks. Growth: every company with
    revenue of $100m or more, fastest first, beside its loss of exclusivity and the book's
    value against the price. Names under that are counted, not ranked: a growth rate on
    a small base is the base moving."""
    names, screen, calls = inputs["companies"], inputs["screen"], inputs["calls"]

    def row(ticker, **extra):
        s, c = screen.get(ticker) or {}, calls.get(ticker) or {}
        tier = reliability.grade(ticker)
        return {"ticker": ticker, "name": names[ticker]["name"],
                "engine": names[ticker]["engine"],
                "revenue": s.get("revenue"), "revenue_growth": s.get("revenue_growth"),
                "net_margin": s.get("net_margin"), "loe_share_5y": s.get("loe_share_5y"),
                "ttm_price_change": s.get("ttm_price_change"),
                "price": c.get("price"), "fair_value": c.get("fair_value"),
                "upside_12m": c.get("upside_12m"), "call_as_of": c.get("as_of"),
                # The audit tier the book's value is shown under (reliability.py, R11a).
                "tier": tier["tier"], "tier_label": tier["label"],
                "market_cap": inputs["market_cap"].get(ticker),
                "risk": risk_of(ticker, inputs), **extra}

    if horizon == "day":
        seen = {}
        for ch in inputs["results"]:
            if ch["ticker"] in names and behind_in(ch["detected_at"], "day", today):
                seen.setdefault(ch["ticker"], ch)
        rows = [row(t, read=ch["headline"], read_at=ch["detected_at"][:10], url=ch["url"])
                for t, ch in seen.items()]
        rows.sort(key=lambda r: r["read_at"], reverse=True)
        return {"rows": rows, "under_min_revenue": None}

    with_revenue = [t for t in names
                    if ((screen.get(t) or {}).get("revenue") or 0) >= MIN_REVENUE]
    pre = len(names) - len(with_revenue)
    if horizon == "swing":
        dated = {}
        for c in inputs["catalysts"]:
            if c["ticker"] in names and ahead_in(c["expected_date"], "swing", today):
                first = dated.get(c["ticker"])
                if first is None or span_of(c["expected_date"])[0] < span_of(first["expected_date"])[0]:
                    dated[c["ticker"]] = c
        rows = [row(t, next_event=dated[t]["title"], next_date=dated[t]["expected_date"],
                    next_confidence=dated[t]["date_confidence"],
                    next_guided=bool(dated[t].get("guided")))
                for t in with_revenue
                if (screen[t].get("revenue_growth") or 0) >= FAST_GROWTH and t in dated]
    else:
        rows = [row(t) for t in with_revenue
                if isinstance(screen[t].get("revenue_growth"), (int, float))]
    rows.sort(key=lambda r: -(r["revenue_growth"] or 0))
    return {"rows": rows, "under_min_revenue": pre}


def _party(text: str | None) -> str:
    return " ".join(str(text or "").split())


def buyout_rows(inputs: dict, horizon: str, today: dt.date) -> dict:
    """Acquisitions the book's companies announced and talks reported, inside the
    horizon's look back, newest first, and every acquisition agreed and not completed.
    A report is a report: it carries its publisher and is never merged into a deal."""
    names = inputs["companies"]
    announced = [{"kind": "announced", "ticker": d["ticker"], "name": names[d["ticker"]]["name"],
                  "engine": names[d["ticker"]]["engine"],
                  "counterparty": _party(d["counterparty"]), "date": d["event_date"][:10],
                  "value": d.get("announced_value"), "area": d.get("area"),
                  "quote": d.get("quote"), "url": d.get("source_url"),
                  "risk": risk_of(d["ticker"], inputs)}
                 for d in inputs["deals"]
                 if d["ticker"] in names and behind_in(d["event_date"], horizon, today)]
    reported = [{"kind": "reported", "ticker": r["ticker"], "name": names[r["ticker"]]["name"],
                 "engine": names[r["ticker"]]["engine"],
                 "counterparty": _party(r["counterparty"]), "date": (r["event_date"] or "")[:10],
                 "value": r.get("reported_value"), "publisher": r.get("publisher"),
                 "quote": r.get("quote"), "url": r.get("article_url"),
                 "risk": risk_of(r["ticker"], inputs)}
                for r in inputs["reported"]
                if r["ticker"] in names and behind_in(r["event_date"], horizon, today)]
    rows = sorted(group_headlines(announced) + group_headlines(reported),
                  key=lambda r: r["date"], reverse=True)
    return {"rows": rows, "pending": list(inputs["pending"])}


def group_headlines(rows: list) -> list:
    """Headlines one buyer ran on one day, as one row naming every counterparty the
    sources gave. The headline reader names the party loosely ("Austin" for Austin's
    Ollin Biosciences), so one deal arrives as several; two real deals the same day are
    rare but happen, and grouping keeps both names in view rather than dropping one."""
    out, at = [], {}
    for r in rows:
        key = (r["kind"], r["ticker"], r["date"])
        if key not in at:
            at[key] = dict(r, counterparties=[r["counterparty"]], quotes=[r.get("quote")],
                           headlines=1)
            out.append(at[key])
            continue
        g = at[key]
        g["headlines"] += 1
        if r["counterparty"] and r["counterparty"] not in g["counterparties"]:
            g["counterparties"].append(r["counterparty"])
        if r.get("quote") and r["quote"] not in g["quotes"]:
            g["quotes"].append(r["quote"])
        if not g.get("value") and r.get("value"):
            g["value"] = r["value"]
    for g in out:
        g["counterparty"] = " / ".join(c for c in g["counterparties"] if c)
    return out


# --- the procurement lab --------------------------------------------------------------

def _rank(phase) -> int:
    return _PHASE_RANK.get(str(phase or ""), -1)


def fit(target: dict, acquirer: dict) -> dict:
    """Which of the six stated conditions (``FIT``) hold for one target and one acquirer.
    A condition the book cannot judge is None, and it is not counted as met."""
    lead = target.get("lead") or {}
    area, platforms = lead.get("area"), set(target.get("platforms") or ())
    held = acquirer.get("areas") or {}
    t_cap, a_cap = target.get("market_cap"), acquirer.get("market_cap")
    loe = acquirer.get("loe_share_5y")
    met = {
        "area": (held.get(area, 0) > 0) if area else None,
        "platform": bool(platforms & set(acquirer.get("platforms") or ())) if platforms else None,
        "bought_there": (area in (acquirer.get("bought_areas") or {})) if area else None,
        "needs": (loe >= NEEDS_LOE) if isinstance(loe, (int, float)) else None,
        "affordable": (t_cap <= AFFORDABLE * a_cap)
                      if isinstance(t_cap, (int, float)) and isinstance(a_cap, (int, float)) and a_cap > 0
                      else None,
        "late": (lead.get("stage") in LATE_STAGES) if lead.get("stage") else None,
    }
    return {"met": met, "count": sum(1 for v in met.values() if v),
            "unknown": [k for k, v in met.items() if v is None]}


BEST_SHOWN = 12          # pairs kept for each company, for a page about that one company


def best_by_company(pairs: list, max_cap: float = SME_CAP) -> dict:
    """{ticker: its closest pairs}: for a target every buyer, whatever the target's size, and
    for a buyer the targets under ``max_cap``. ``pairs`` are every pair, closest first. It
    rides on the lab's own read so a page about one company does not run the lab again."""
    out: dict = {}
    for p in pairs:
        kept = {k: p.get(k) for k in ("target", "target_name", "acquirer", "acquirer_name",
                                      "market_cap", "met", "count")}
        kept["lead"] = (p.get("lead") or {}).get("name")
        small = isinstance(p.get("market_cap"), (int, float)) and p["market_cap"] <= max_cap
        for ticker in (p["target"],) + ((p["acquirer"],) if small else ()):
            mine = out.setdefault(ticker, [])
            if len(mine) < BEST_SHOWN:
                mine.append(kept)
    return out


def lab_rows(targets: list, acquirers: list, target: str | None = None,
             acquirer: str | None = None, max_cap: float = SME_CAP, limit: int = 60) -> dict:
    """Every target under ``max_cap`` against every acquirer, most conditions met first,
    then the smaller target. Narrowed to one target or one acquirer when named."""
    pool = [t for t in targets
            if isinstance(t.get("market_cap"), (int, float)) and t["market_cap"] <= max_cap]
    unvalued = [t["ticker"] for t in targets if not isinstance(t.get("market_cap"), (int, float))]
    if target:
        pool = [t for t in targets if t["ticker"] == target.upper()]
    buyers = [a for a in acquirers if not acquirer or a["ticker"] == acquirer.upper()]

    def paired(t: dict, a: dict) -> dict:
        area = (t.get("lead") or {}).get("area")
        return {"target": t["ticker"], "target_name": t["name"], "target_engine": t["engine"],
                "market_cap": t.get("market_cap"), "lead": t.get("lead"),
                "platforms": t.get("platforms"), "acquirer": a["ticker"],
                "acquirer_name": a["name"], "acquirer_cap": a.get("market_cap"),
                "loe_share_5y": a.get("loe_share_5y"),
                "assets_in_area": (a.get("areas") or {}).get(area, 0),
                "bought_in_area": (a.get("bought_areas") or {}).get(area, []), **fit(t, a)}

    def closest(pairs: list) -> list:
        return sorted(pairs, key=lambda p: (-p["count"], p["market_cap"] or 0, p["acquirer"]))

    pairs = closest([paired(t, a) for t in pool for a in buyers])
    best = {} if target or acquirer else best_by_company(
        closest([paired(t, a) for t in targets for a in acquirers]), max_cap)
    # Every acquirer's count for the targets that lead the list, so a grid of them has a
    # figure in every cell and a blank never stands for "not in the top rows".
    lead, seen = [], set()
    for p in pairs:
        if p["target"] not in seen:
            seen.add(p["target"])
            lead.append(p["target"])
        if len(lead) == MATRIX_TARGETS:
            break
    matrix = {"targets": lead, "acquirers": sorted(a["ticker"] for a in buyers),
              "counts": [[p["target"], p["acquirer"], p["count"]] for p in pairs
                         if p["target"] in seen]}
    return {"pairs": pairs[:limit], "total": len(pairs), "targets": len(pool),
            "acquirers": len(buyers), "unvalued_targets": unvalued, "max_cap": max_cap,
            "matrix": matrix, "best": best}


# --- reading the book -----------------------------------------------------------------

def _rows(conn, sql: str, args=()) -> list:
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


_MEMO: dict = {}


def _stamp(db_path) -> tuple:
    """What the inputs depend on: the database file and the register beside it."""
    import pending_acquisitions
    path = db.DB_PATH if db_path is None else db_path
    out = []
    import settled_readouts
    for f in (path, pending_acquisitions.DATA, settled_readouts.CURATED):
        try:
            out.append(__import__("os").stat(f).st_mtime_ns)
        except (OSError, TypeError):
            out.append(None)
    return (str(path), *out)


_REGISTRY = "https://clinicaltrials.gov/study/"


def date_source(c: dict) -> tuple:
    """(the sentence a date rests on, its page). The company's words where it has given
    a date; a curated row's own text where the FDA or the company set it; else the
    registry entry, whose date is an estimate and carries no sentence."""
    if c.get("guided_note") or c.get("guided_source_url"):
        return c.get("guided_note"), c.get("guided_source_url")
    if c.get("is_curated") and (c.get("date_confidence") or "estimated") != "estimated":
        return c.get("study"), c.get("source_url")   # the curated row's own text
    study = str(c.get("study") or "")
    return None, (_REGISTRY + study) if re.fullmatch(r"NCT\d{8}", study) else c.get("source_url")


def company_dates(gates: list, catalysts: list) -> list:
    """Date each gate by the company where it has said when.

    A gate call carries the date its run read, and the run is daily; a date the company
    has given since (a curated row, or the guided date on a registry readout) is the one
    to show and to place the gate in its horizon by. Marks every gate ``guided``."""
    due = {c["id"]: c for c in catalysts}
    for g in gates:
        c = due.get(g.get("catalyst_id"))
        g["guided"] = bool(c and c.get("guided"))
        g["date_note"], g["date_url"] = (c.get("date_note"), c.get("date_url")) if c else (None, None)
        g["kind"] = c.get("catalyst_type") if c else None
        if g["guided"]:
            g["expected_date"], g["date_confidence"] = c["expected_date"], c["date_confidence"]
    return gates


def inputs_for(db_path=None, today: dt.date | None = None) -> dict:
    """``load`` held in memory against the database's modification time and the day, so
    a change of filter on the page does not read the book again. A refresh or a watch
    that writes moves the time, and the next read is fresh."""
    today = today or dt.date.today()
    key = (_stamp(db_path), today)
    held = _MEMO.get(key)
    if held is None:
        conn = db.get_connection(db_path)
        try:
            held = load(conn, today)
        finally:
            conn.close()
        held["record"] = _record(db_path)
        # Held only once whole, and answered from here: another request may read the memo
        # while this one is still filling it, or clear it for a newer stamp.
        _MEMO.clear()
        _MEMO[key] = held
    return held


def load(conn, today: dt.date) -> dict:
    """Everything the page frames, read once from the stored tables and the existing
    builders. Each read stands alone, so a table a fresh install has not filled yet gives
    an empty list rather than taking the page down."""
    import engines
    import runway as runway_module
    import screen as screen_module
    import comps
    import pending_acquisitions

    home = engines.home()
    companies = {r["ticker"]: {"name": r["name"], "engine": home.get(r["ticker"])}
                 for r in _rows(conn, "SELECT id, ticker, name FROM companies")}
    ids = {r["ticker"]: r["id"] for r in _rows(conn, "SELECT id, ticker FROM companies")}

    calls = {r["ticker"]: r for r in _rows(conn, """
        SELECT ticker, as_of, price, price_date, fair_value, upside_12m FROM model_calls
         WHERE as_of = (SELECT MAX(as_of) FROM model_calls)""")}
    gates = _rows(conn, """
        SELECT ticker, catalyst_id, asset_id, asset_name, gate, gate_label, trial,
               expected_date, date_confidence, p_gate, per_share_now, per_share_success,
               per_share_failure, price, as_of
          FROM gate_calls WHERE as_of = (SELECT MAX(as_of) FROM gate_calls)""")
    for g in gates:
        fair = (calls.get(g["ticker"]) or {}).get("fair_value")
        try:
            span = g["per_share_success"] - g["per_share_failure"]
            g["share"] = span / fair if fair and fair > 0 else None
        except TypeError:
            g["share"] = None
    # A catalyst is dated by the company where it has said when (migration 110, or a
    # curated row the company or the FDA dated: a curated row that copies a registry
    # estimate is still an estimate), else by the register; ``guided`` says which, because a registry
    # month is when the last data is collected and a company's month is when it reports.
    catalysts = _rows(conn, """
        SELECT c.id, co.ticker, c.catalyst_type, c.title,
               COALESCE(c.guided_date, c.expected_date) AS expected_date,
               CASE WHEN c.guided_date IS NOT NULL THEN c.guided_confidence
                    ELSE c.date_confidence END AS date_confidence,
               (c.guided_date IS NOT NULL OR (c.is_curated = 1 AND
                    COALESCE(c.date_confidence, 'estimated') <> 'estimated')) AS guided,
               c.asset_id, c.description AS study, c.source_url, c.is_curated,
               c.guided_note, c.guided_source_url,
               (SELECT t.title FROM trials t WHERE t.nct_id = c.description LIMIT 1)
                   AS trial_title,
               COALESCE(a.brand_name, a.generic_name, a.internal_code) AS asset_name
          FROM catalysts c JOIN companies co ON co.id = c.company_id
          LEFT JOIN assets a ON a.id = c.asset_id
         WHERE c.status = 'pending'
           AND COALESCE(c.guided_date, c.expected_date) IS NOT NULL""")
    for c in catalysts:
        c["date_note"], c["date_url"] = date_source(c)
    company_dates(gates, catalysts)
    import settled_readouts
    try:
        settled = settled_readouts.load(conn)
    except Exception:  # noqa: BLE001 - a book the register cannot be read against
        settled = {}
    for c in catalysts:
        c["quiet"] = quiet_reason(c, settled)
    results = _rows(conn, f"""
        SELECT entity_key AS key, new_value AS headline, detected_at FROM changes
         WHERE entity_type = 'company'
           AND change_type IN ({",".join("?" * len(RESULT_CHANGES))})
         ORDER BY detected_at DESC LIMIT 400""", RESULT_CHANGES)
    for r in results:
        # A press item is keyed "TICKER|link"; a pulse item by the ticker alone.
        ticker, _, link = str(r.pop("key") or "").partition("|")
        r["ticker"], r["url"] = ticker, (link if link.startswith("http") else None)
    deals = _rows(conn, """
        SELECT co.ticker, d.counterparty, d.area, d.event_date, d.announced_value,
               d.quote, d.source_url
          FROM deals d JOIN companies co ON co.id = d.company_id
         WHERE d.deal_type = 'acquisition' AND d.event_date IS NOT NULL
         ORDER BY d.event_date DESC""")
    # A deal filed more than once (agreed, completed, recapped) is one deal: the same
    # buyer and counterparty is kept once, at the earliest filing the market saw.
    seen, unique = {}, []
    for d in sorted(deals, key=lambda d: d["event_date"]):
        key = (d["ticker"], _party(d["counterparty"]).lower())
        if key not in seen:
            seen[key] = True
            unique.append(d)
    deals = sorted(unique, key=lambda d: d["event_date"], reverse=True)
    try:
        reported = _rows(conn, """
            SELECT co.ticker, r.counterparty, r.deal_type, r.reported_value, r.publisher,
                   r.quote, r.article_url, r.event_date
              FROM reported_deals r JOIN companies co ON co.id = r.company_id
             ORDER BY r.event_date DESC""")
    except Exception:  # noqa: BLE001 - a book built before the table existed
        reported = []

    vol = {}
    for ticker, cid in ids.items():
        closes = [r["close"] for r in conn.execute(
            "SELECT close FROM prices WHERE company_id = ? AND interval = '1d' "
            "ORDER BY as_of DESC LIMIT ?", (cid, VOL_SESSIONS + 1)).fetchall()]
        vol[ticker] = volatility(list(reversed(closes)))

    return {
        "today": today, "companies": companies, "calls": calls, "gates": gates,
        "catalysts": catalysts, "results": results, "deals": deals, "reported": reported,
        "pending": pending_acquisitions.rows(),
        "screen": {r["ticker"]: r for r in screen_module.build_screen()},
        "market_cap": {r["ticker"]: r.get("market_cap") for r in comps.build_comps()},
        "runway": {r["ticker"]: r for r in runway_module.build(stage_filter=None)},
        "vol": vol,
    }


def _signals() -> dict:
    """The register's statuses and the model's record, as the page must show them."""
    import signal_test
    register = signal_test.register()
    passed = [s["name"] for s in register if s["status"] == "passed"]
    return {"tried": len(register), "passed": passed,
            "dropped": sum(1 for s in register if s["status"] == "dropped"),
            "registered": sum(1 for s in register if s["status"] == "registered"),
            "rows": [{"name": s["name"], "status": s["status"], "rule": s["rule"],
                      "horizon_days": s["horizon_days"]} for s in register],
            "line": (f"{len(passed)} of {len(register)} signals in the register "
                     "passed their backtest; none is proven outside the book."
                     if passed else
                     f"None of the {len(register)} signals in the register has passed "
                     "its test.")}


def _record(db_path=None) -> dict | None:
    """The model's calls against the street at one month and twelve, from the scorer
    lens_track_record reads. None where nothing has been scored."""
    import call_log
    try:
        out = call_log.score(db_path)
    except Exception:  # noqa: BLE001 - a record that cannot be read is said, not raised
        return None
    keep = {}
    for h in ("1m", "12m"):
        part = (out.get("horizons") or {}).get(h) or {}
        model, street = part.get("model") or {}, part.get("street") or {}
        keep[h] = {"model_ic": model.get("ic"), "model_hit_rate": model.get("hit_rate"),
                   "street_ic": street.get("ic"), "calls": model.get("calls"),
                   "independent_days": model.get("independent_days")}
    calibration = out.get("odds_calibration") or {}
    return {"calls": out.get("calls"), "first_call": out.get("first_call"),
            "benchmark": out.get("benchmark"), "horizons": keep,
            "gates": {"resolved": (out.get("gates") or {}).get("resolved"),
                      "brier": (out.get("gates") or {}).get("brier"),
                      # Whether a stake may be read as an edge, and the line that says
                      # it may not (odds_calibration, R7).
                      "edge_shown": bool(calibration.get("edge_shown")),
                      "line": calibration.get("line")}}


def build(db_path=None, today: dt.date | None = None, horizon: str = "swing",
          risk: str | None = None, engine: str | None = None,
          ticker: str | None = None) -> dict:
    """The three themes at one horizon, filtered by risk and engine (and to one company
    for a panel on the Trading board), with the standing lines the page must show."""
    today = today or dt.date.today()
    if horizon not in HORIZONS:
        raise ValueError(f"horizon must be one of {HORIZONS}")
    if risk and risk not in RISKS:
        raise ValueError(f"risk must be one of {RISKS}")
    if engine and engine not in ENGINES:
        raise ValueError(f"engine must be one of {ENGINES}")
    inputs = inputs_for(db_path, today)
    themes = {
        "growth": growth_rows(inputs, horizon, today),
        "catalysts": catalyst_rows(inputs, horizon, today),
        "buyouts": buyout_rows(inputs, horizon, today),
    }
    for part in themes.values():
        for key in ("rows", "unpriced"):
            if key in part:
                part[f"{key}_total"] = len(part[key])
                part[key] = [r for r in part[key] if _keep(r, risk, engine, ticker)]
    gate_day = max((g["as_of"] for g in inputs["gates"]), default=None)
    call_day = max((c["as_of"] for c in inputs["calls"].values()), default=None)
    return {
        "today": today.isoformat(), "as_of": gate_day or call_day,
        "horizon": horizon, "horizon_words": HORIZON_WORDS[horizon],
        "risk": risk, "risk_words": RISK_WORDS, "engine": engine, "ticker": ticker,
        "themes": themes,
        "signals": _signals(), "record": inputs["record"],
        "edge_line": EDGE_LINE, "advice_line": ADVICE_LINE,
        "method": {"carries": CARRIES, "short_runway": SHORT_RUNWAY,
                   "long_runway": LONG_RUNWAY, "high_vol": HIGH_VOL, "low_vol": LOW_VOL,
                   "fast_growth": FAST_GROWTH, "min_revenue": MIN_REVENUE, "ahead": AHEAD, "behind": BEHIND},
    }


# --- size and exit, the book's arithmetic for a figure entered -------------------------

def sized(gate: dict | None, size: float, exit_by: dt.date | None = None,
          risk: dict | None = None, today: dt.date | None = None) -> dict:
    """What the book's own legs say about one priced gate for a sum entered: the shares
    it buys at the gate's recorded price, and the change in the book's value of those
    shares if the gate passes or fails. Book value, not a price forecast: the price need
    not move to either leg. The exit is the dated event that settles the read, or a date
    the reader names, with whether the gate falls before it."""
    today = today or dt.date.today()
    if not gate:
        return {"ok": False, "reason": "That gate is not priced in the last refresh."}
    price = gate.get("price")
    if not isinstance(price, (int, float)) or price <= 0:
        return {"ok": False, "reason": "The gate carries no recorded price."}
    if not isinstance(size, (int, float)) or size <= 0:
        return {"ok": False, "reason": "Enter a sum above nought."}
    shares = size / price
    now, up, down = gate["per_share_now"], gate["per_share_success"], gate["per_share_failure"]
    span = span_of(gate.get("expected_date"))
    settles = None
    if exit_by and span:
        settles = ("before" if span[1] <= exit_by else
                   "after" if span[0] > exit_by else "inside its window")
    return {"ok": True, "size": size, "price": price, "price_as_of": gate.get("as_of"),
            "shares": shares, "ticker": gate["ticker"], "asset": gate.get("asset_name"),
            "gate": gate.get("gate_label"), "expected_date": gate.get("expected_date"),
            "date_confidence": gate.get("date_confidence"), "p_gate": gate.get("p_gate"),
            "book_value_now": shares * now, "if_passes": shares * (up - now),
            "if_fails": shares * (down - now),
            "per_share": {"now": now, "success": up, "failure": down},
            "exit_by": exit_by.isoformat() if exit_by else None,
            "gate_settles": settles, "risk": risk,
            "reading": ("The change in the book's value of these shares at the gate's "
                        "legs, at the price the last refresh recorded. It is not a "
                        "forecast of the price, and not an instruction to trade, size "
                        "or exit.")}


def size_view(db_path=None, catalyst_id: int = 0, size: float = 0.0,
              exit_by: str | None = None, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    inputs = inputs_for(db_path, today)
    gate = next((g for g in inputs["gates"] if g["catalyst_id"] == catalyst_id), None)
    when = _day(exit_by) if exit_by else None
    risk = risk_of(gate["ticker"], inputs) if gate else None
    return sized(gate, size, when, risk, today)


# --- the procurement lab, read from the book ------------------------------------------

def _lead_assets(conn, ticker: str, gates: list) -> dict | None:
    """The target's furthest-advanced active asset, with the per-share value the book
    carries breaking a tie, its area by the rule every view uses, and its next gate."""
    import product_areas
    rows = _rows(conn, """
        SELECT a.id, COALESCE(a.brand_name, a.generic_name, a.internal_code) AS name,
               a.modality, a.is_marketed, ai.phase, ai.development_status
          FROM assets a JOIN companies co ON co.id = a.owner_company_id
          LEFT JOIN asset_indications ai ON ai.asset_id = a.id
         WHERE co.ticker = ?""", (ticker,))
    best = {}
    for r in rows:
        if str(r.get("development_status") or "").lower() in ("discontinued", "terminated"):
            continue
        stage = "Marketed" if r["is_marketed"] else r.get("phase")
        if r["id"] not in best or _rank(stage) > _rank(best[r["id"]]["stage"]):
            best[r["id"]] = {"asset_id": r["id"], "name": r["name"], "stage": stage,
                             "modality": r["modality"]}
    if not best:
        return None
    value = {g["asset_id"]: g["per_share_now"] or 0 for g in gates if g["ticker"] == ticker}
    lead = max(best.values(), key=lambda a: (_rank(a["stage"]), value.get(a["asset_id"], 0)))
    lead["area"] = product_areas.area_for(conn, lead["asset_id"])
    nxt = sorted((g for g in gates if g["asset_id"] == lead["asset_id"]),
                 key=lambda g: span_of(g["expected_date"]) or (dt.date.max,))
    if nxt:
        lead["next_gate"] = {"label": nxt[0]["gate_label"], "date": nxt[0]["expected_date"],
                             "p_gate": nxt[0]["p_gate"]}
    return lead


def lab(db_path=None, target: str | None = None, acquirer: str | None = None,
        max_cap: float = SME_CAP, today: dt.date | None = None) -> dict:
    """The procurement lab: small and mid-cap targets against the big pharma acquirers,
    each pair with the conditions that hold. A fit count, not a probability."""
    import disease_areas
    import therapeutic_areas
    import themes_view
    today = today or dt.date.today()
    inputs = inputs_for(db_path, today)
    conn = db.get_connection(db_path)
    try:
        names = inputs["companies"]
        theme_rows = themes_view.build(db_path, today=today)
        platforms = {}
        for t in theme_rows:
            for ticker in set(t.get("platform_companies") or ()) | {
                    c["ticker"] for c in t.get("top_companies") or ()}:
                platforms.setdefault(ticker, set()).add(t["theme"])
        areas = {}
        for a in disease_areas.index(db_path):
            for ticker, n in (a.get("assets_by_ticker") or {}).items():
                areas.setdefault(ticker, {})[a["area"]] = n
        cutoff = today - dt.timedelta(days=BEHIND["growth"])
        bought = {}
        for d in inputs["deals"]:
            if _day(d["event_date"]) and _day(d["event_date"]) >= cutoff and d.get("area"):
                area = therapeutic_areas.classify([d["area"]])
                if area and area != therapeutic_areas.OTHER:
                    bought.setdefault(d["ticker"], {}).setdefault(area, []).append(
                        {"counterparty": _party(d["counterparty"]),
                         "date": d["event_date"][:10]})
        acquirers = [{"ticker": t, "name": c["name"],
                      "market_cap": inputs["market_cap"].get(t),
                      "loe_share_5y": (inputs["screen"].get(t) or {}).get("loe_share_5y"),
                      "areas": areas.get(t, {}), "platforms": sorted(platforms.get(t, ())),
                      "bought_areas": bought.get(t, {})}
                     for t, c in names.items() if c["engine"] == "pharma"]
        targets = [{"ticker": t, "name": c["name"], "engine": c["engine"],
                    "market_cap": inputs["market_cap"].get(t),
                    "platforms": sorted(platforms.get(t, ())),
                    "lead": _lead_assets(conn, t, inputs["gates"]),
                    "runway_months": (inputs["runway"].get(t) or {}).get("runway_months"),
                    "risk": risk_of(t, inputs)}
                   for t, c in names.items() if c["engine"] != "pharma"]
    finally:
        conn.close()
    out = lab_rows(targets, acquirers, target=target, acquirer=acquirer, max_cap=max_cap)
    return {"today": today.isoformat(), **out,
            "conditions": [{"key": k, "words": w} for k, w in FIT],
            "rule": FIT_RULE,
            "status": _signals_status(FIT_RULE),
            "acquirer_list": sorted(a["ticker"] for a in acquirers),
            "target_list": sorted(t["ticker"] for t in targets),
            "reading": ("The count is how many of six stated conditions hold. It is not a "
                        "probability of a bid: the rule is registered and has not been "
                        "measured, and the companies already bought have left the book, "
                        "so a test needs names outside it.")}


def _signals_status(name: str) -> str:
    import signal_test
    entry = next((s for s in signal_test.register() if s["name"] == name), None)
    return entry["status"] if entry else "not registered"
