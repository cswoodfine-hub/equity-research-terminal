"""The pieces a rule in the Strategy lab is built from.

A rule is one event block, up to a few dated filters, a side and a horizon. The block says
when something happened to a company; ``signal_test.measure`` says what the share did
after it, against XBI and a same-day placebo, after costs. This module only finds the
events. It measures nothing and writes nothing.

Every event is dated by when the fact could have been acted on, not by when it happened:

- A filing carries the moment EDGAR accepted it. Accepted before the New York close, the
  fact was public that session and the event is dated the day before, so the harness
  enters at that day's close. Accepted after the close, or with no time on file, the event
  is the filing day and the entry is the next session's close.
- A price move is known at the close it happened on, so it enters at the next close.
- A balance sheet is taken as public 60 days after a quarter end and 90 after a year end
  (``signal_test.short_runway``).

A filter may only use a fact as it stood on the event day. Market value is the close that
day times the diluted share count of the last period whose figures were public by then.
Engine is the exception and says so: it is the engine a company is read on today, and a
company can move from one to another, so a rule filtered by engine carries that note.

Two blocks are forward only. Their history began in October and July 2026, short of the
months the harness needs, so the lab shows where they fire and does not measure them.
"""

from __future__ import annotations

import bisect
import datetime as dt
import hashlib
import json

import edgar_items
import signal_test

# --- the rule's shape ---------------------------------------------------------------------
SIDES = tuple(signal_test.SIDES)
# Day, swing and growth, in trading days, as the Strategy page has them.
HORIZONS = (("day", 5), ("swing (1 month)", 21), ("swing (3 months)", 63),
            ("growth (6 months)", 126), ("growth (1 year)", 252))
HORIZON_DAYS = tuple(d for _, d in HORIZONS)
DEFAULT_GAP = 30
GAPS = (0, 7, 30, 90)
CAP_BANDS = {"any": (None, None), "under $1bn": (None, 1e9), "$1bn to $10bn": (1e9, 10e9),
             "over $10bn": (10e9, None)}
ENGINES = ("any", "pharma", "biotech", "cellgene")
FLOORS = tuple(signal_test.FLOORS)
SHARES_PUBLIC_DAYS = 60     # a quarter's diluted share count is public this long after it
PEAK_WINDOW = 252           # sessions the high in a drawdown is taken over

FILING_ITEMS = ("2.02", "5.02", "1.01", "8.01", "2.01", "3.02", "1.02")
DEAL_TYPES = ("acquisition", "licensing", "collaboration", "divestiture")


def _label(code: str) -> str:
    return f"{code} {edgar_items.ITEMS.get(code, '')}".strip()


# Each parameter: name, kind (choice or number), choices or bounds, default, words.
BLOCKS = {
    "filing_item": {
        "label": "8-K filed under an item",
        "words": "an 8-K filed under item {item}",
        "params": [{"name": "item", "kind": "choice", "default": "2.02",
                    "choices": [[c, _label(c)] for c in FILING_ITEMS]}],
        "since": "2021-03-15", "anchor": "EDGAR's acceptance time", "testable": True,
        "note": ("Item 5.02 covers appointments as well as departures: the book keeps the "
                 "item, not the direction."),
    },
    "readout": {
        "label": "Trial result announced",
        "words": "a {outcome} trial result announced ({phase})",
        "params": [{"name": "outcome", "kind": "choice", "default": "positive",
                    "choices": [["positive", "positive"], ["negative", "negative"]]},
                   {"name": "phase", "kind": "choice", "default": "any",
                    "choices": [["any", "any phase"], ["3", "Phase 3"]]}],
        "since": "2019-12-03", "anchor": "the filing's acceptance time, else the day",
        "testable": True,
        "note": "Read by the book's readers from filings and press releases.",
    },
    "approval": {
        "label": "First approval of a drug",
        "words": "a drug's first approval ({region})",
        "params": [{"name": "region", "kind": "choice", "default": "US",
                    "choices": [["US", "US"], ["any", "any region"]]}],
        "since": "2016-10-31", "anchor": "the approval day", "testable": True,
        "note": ("Placed with the drug's owner today: a drug that changed hands is read "
                 "against its present owner."),
    },
    "deal": {
        "label": "Deal announced",
        "words": "a {deal_type} announced",
        "params": [{"name": "deal_type", "kind": "choice", "default": "licensing",
                    "choices": [[d, d] for d in DEAL_TYPES]}],
        "since": "2016-10-31", "anchor": "the announcement day", "testable": True,
        "note": ("The reader does not say which side of a deal the company was on, and "
                 "names some counterparties loosely."),
    },
    "price_move": {
        "label": "One-day move",
        "words": "a one-day move of {pct}% or more {direction}",
        "params": [{"name": "direction", "kind": "choice", "default": "down",
                    "choices": [["down", "down"], ["up", "up"]]},
                   {"name": "pct", "kind": "number", "default": 15, "min": 3, "max": 80}],
        "since": "2016-10-31", "anchor": "the close it happened at", "testable": True,
        "note": "Close to close. A move on news is the news, so the entry is the next close.",
    },
    "drawdown": {
        "label": "Down from the year's high",
        "words": "a close {pct}% or more below the high of the last year",
        "params": [{"name": "pct", "kind": "number", "default": 50, "min": 10, "max": 95}],
        "since": "2017-11-01", "anchor": "the close it happened at", "testable": True,
        "note": "The high is the highest close of the 252 sessions before.",
    },
    "runway": {
        "label": "Short of cash",
        "words": "a balance sheet with under {months} months of cash at its burn",
        "params": [{"name": "months", "kind": "number", "default": 12, "min": 3,
                    "max": 36}],
        "since": "2016-10-31", "anchor": "60 days after a quarter, 90 after a year",
        "testable": True,
        "note": "The book holds no company that ran out of cash.",
    },
    "gate_ahead": {
        "label": "Gate ahead that carries the company",
        "words": ("a priced gate inside {days} days whose swing is {share}% or more of "
                  "the book's value"),
        "params": [{"name": "days", "kind": "number", "default": 30, "min": 5, "max": 180},
                   {"name": "share", "kind": "number", "default": 20, "min": 5,
                    "max": 100}],
        "since": "2026-10-09", "anchor": "the day the book recorded the gate",
        "testable": False,
        "note": ("The book has recorded its gates since 2026-10-09, short of the 12 months "
                 "a test needs. Shown where it fires, not measured."),
    },
}

FILTERS = {
    "cap": {"label": "Market value at the event", "choices": list(CAP_BANDS),
            "default": "any"},
    "engine": {"label": "Engine (today's)", "choices": list(ENGINES), "default": "any"},
    "gap_days": {"label": "First event in", "choices": list(GAPS), "default": DEFAULT_GAP},
    "min_dollar_volume": {"label": "Traded a day at least", "choices": list(FLOORS),
                          "default": signal_test.MIN_DOLLAR_VOLUME},
}


# --- the rule as data -------------------------------------------------------------------
def normalise(spec) -> dict:
    """A rule with every default written in and nothing else kept, so the same rule
    always looks the same. Raises ValueError for a rule that cannot be measured."""
    if not isinstance(spec, dict):
        raise ValueError("a rule is a block, its parameters, filters, a side and a horizon")
    key = spec.get("block")
    block = BLOCKS.get(key)
    if block is None:
        raise ValueError(f"no block called {key!r}")
    given = spec.get("params") or {}
    params = {}
    for p in block["params"]:
        value = given.get(p["name"], p["default"])
        if p["kind"] == "choice":
            value = str(value)
            if value not in [c[0] for c in p["choices"]]:
                raise ValueError(f"{p['name']} must be one of "
                                 f"{', '.join(c[0] for c in p['choices'])}")
        else:
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{p['name']} must be a number")
            if not p["min"] <= value <= p["max"]:
                raise ValueError(f"{p['name']} must be between {p['min']} and {p['max']}")
            value = int(value) if value == int(value) else round(value, 2)
        params[p["name"]] = value
    given_f = spec.get("filters") or {}
    filters = {}
    for name, f in FILTERS.items():
        value = given_f.get(name, f["default"])
        if name in ("gap_days",):
            value = int(value)
        elif name == "min_dollar_volume":
            value = float(value)
        if value not in f["choices"]:
            raise ValueError(f"{f['label'].lower()} must be one of "
                             f"{', '.join(str(c) for c in f['choices'])}")
        filters[name] = value
    side = spec.get("side", "outperform")
    if side not in SIDES:
        raise ValueError("side is outperform or underperform")
    try:
        horizon = int(spec.get("horizon", 63))
    except (TypeError, ValueError):
        raise ValueError("horizon is a number of trading days")
    if horizon not in HORIZON_DAYS:
        raise ValueError(f"horizon is one of {', '.join(map(str, HORIZON_DAYS))} days")
    return {"block": key, "params": params, "filters": filters, "side": side,
            "horizon": horizon}


def spec_hash(spec) -> str:
    """Twelve characters that name one rule: the same rule gives the same hash whatever
    order its fields came in, and changing any field gives a new one."""
    text = json.dumps(normalise(spec), sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def words(spec) -> str:
    """The rule in a sentence, built only from its fields."""
    s = normalise(spec)
    block = BLOCKS[s["block"]]
    labels = {p["name"]: dict(p.get("choices") or []) for p in block["params"]}
    shown = {k: labels.get(k, {}).get(v, v) if isinstance(v, str) else v
             for k, v in s["params"].items()}
    event = block["words"].format(**shown)
    parts = [f"After {event}"]
    f = s["filters"]
    if f["cap"] != "any":
        parts.append(f"at a market value {f['cap']}")
    if f["engine"] != "any":
        parts.append(f"on the {f['engine']} engine")
    if f["gap_days"]:
        parts.append(f"the first in {f['gap_days']} days")
    sentence = ", ".join(parts)
    side = "beats" if s["side"] == "outperform" else "lags"
    sentence += f", the share {side} XBI over {s['horizon']} trading days"
    if f["min_dollar_volume"]:
        sentence += f", where it traded ${f['min_dollar_volume']:,.0f} a day or more"
    return sentence + "."


# --- dating ---------------------------------------------------------------------------------
def known_day(day, accepted_at=None) -> str | None:
    """The event day the harness should be given so that it enters at the first close
    after the fact was public. ``signal_test.entry_day`` enters at the first session after
    the day it is given."""
    stamp = (accepted_at or "").strip()
    if stamp:
        try:
            moment = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=dt.timezone.utc)
            from zoneinfo import ZoneInfo
            import market_session
            local = moment.astimezone(ZoneInfo(market_session.US_ZONE))
            if local.time() < market_session.US_CLOSE:
                return (local.date() - dt.timedelta(days=1)).isoformat()
            return local.date().isoformat()
        except (ValueError, KeyError):
            pass
    try:
        return dt.date.fromisoformat((day or "")[:10]).isoformat()
    except ValueError:
        return None


# --- the blocks -------------------------------------------------------------------------
def _filing_item(conn, params, prices):
    label = edgar_items.ITEMS[params["item"]]
    out = []
    for r in conn.execute(
            "SELECT company_id, filed_date, accepted_at, title FROM filings"
            " WHERE form_type = '8-K' AND filed_date IS NOT NULL AND title LIKE ?",
            (f"%{label}%",)):
        day = known_day(r["filed_date"], r["accepted_at"])
        if day:
            out.append({"company_id": r["company_id"], "day": day})
    return out


def _readout(conn, params, prices):
    phase = " AND t.phase LIKE '%3%'" if params["phase"] == "3" else ""
    out = []
    for r in conn.execute(
            "SELECT t.company_id, t.event_date, f.accepted_at FROM trial_readouts t"
            "  LEFT JOIN filings f ON f.accession = t.accession"
            " WHERE t.outcome = ? AND t.event_date IS NOT NULL"
            "   AND t.company_id IS NOT NULL" + phase, (params["outcome"],)):
        day = known_day(r["event_date"], r["accepted_at"])
        if day:
            out.append({"company_id": r["company_id"], "day": day})
    return out


def _approval(conn, params, prices):
    region = "" if params["region"] == "any" else " AND ap.region = 'US'"
    return [{"company_id": r["company_id"], "day": r["day"][:10]} for r in conn.execute(
        "SELECT a.owner_company_id AS company_id, MIN(ap.approval_date) AS day"
        "  FROM approvals ap JOIN assets a ON a.id = ap.asset_id"
        " WHERE ap.approval_date IS NOT NULL AND a.owner_company_id IS NOT NULL" + region
        + " GROUP BY ap.asset_id")]


def _deal(conn, params, prices):
    return [{"company_id": r["company_id"], "day": r["event_date"][:10]}
            for r in conn.execute(
                "SELECT company_id, event_date FROM deals WHERE deal_type = ?"
                "   AND event_date IS NOT NULL AND company_id IS NOT NULL",
                (params["deal_type"],))]


def _price_move(conn, params, prices):
    cut = params["pct"] / 100.0
    down = params["direction"] == "down"
    out = []
    for cid, s in prices.items():
        close = s["close"]
        for i in range(1, len(close)):
            if not close[i - 1] or close[i] is None:
                continue
            move = close[i] / close[i - 1] - 1
            if (move <= -cut) if down else (move >= cut):
                out.append({"company_id": cid, "day": s["days"][i]})
    return out


def _drawdown(conn, params, prices):
    from collections import deque
    cut = params["pct"] / 100.0
    out = []
    for cid, s in prices.items():
        close, below = s["close"], False
        peak: deque = deque()     # indices of the window's closes, highest first
        for i, c in enumerate(close):
            while peak and peak[0] < i - PEAK_WINDOW:
                peak.popleft()
            if i >= PEAK_WINDOW and c is not None and peak:
                now_below = c <= close[peak[0]] * (1 - cut)
                if now_below and not below:
                    out.append({"company_id": cid, "day": s["days"][i]})
                below = now_below
            if c:
                while peak and close[peak[-1]] <= c:
                    peak.pop()
                peak.append(i)
    return out


def _runway(conn, params, prices):
    return signal_test.short_runway(conn, months=float(params["months"]))


def _gate_ahead(conn, params, prices):
    fair = {(r["as_of"], r["ticker"]): r["fair_value"] for r in conn.execute(
        "SELECT as_of, ticker, fair_value FROM model_calls WHERE fair_value > 0")}
    ids = {r["ticker"]: r["id"] for r in conn.execute("SELECT id, ticker FROM companies")}
    share = params["share"] / 100.0
    out = []
    for r in conn.execute(
            "SELECT as_of, ticker, expected_date, per_share_success, per_share_failure"
            "  FROM gate_calls WHERE expected_date IS NOT NULL"):
        value, cid = fair.get((r["as_of"], r["ticker"])), ids.get(r["ticker"])
        if not value or cid is None or r["per_share_success"] is None \
                or r["per_share_failure"] is None:
            continue
        try:
            ahead = (dt.date.fromisoformat(r["expected_date"][:10])
                     - dt.date.fromisoformat(r["as_of"][:10])).days
        except ValueError:
            continue
        if 0 <= ahead <= params["days"] and \
                (r["per_share_success"] - r["per_share_failure"]) / value >= share:
            out.append({"company_id": cid, "day": r["as_of"][:10]})
    return out


FINDERS = {"filing_item": _filing_item, "readout": _readout, "approval": _approval,
           "deal": _deal, "price_move": _price_move, "drawdown": _drawdown,
           "runway": _runway, "gate_ahead": _gate_ahead}


# --- filters --------------------------------------------------------------------------------
def diluted_shares(conn) -> dict:
    """{company_id: ([public_day...], [shares...])}: each period's diluted share count,
    from the day it can be taken as public, in the US-listed shares the price is for."""
    out: dict = {}
    for r in conn.execute(
            "SELECT f.company_id, f.period_end,"
            "       MAX(f.value) / COALESCE(a.ordinary_per_adr, 1.0) AS v"
            "  FROM financials f JOIN companies c ON c.id = f.company_id"
            "  LEFT JOIN adr_ratios a ON a.ticker = c.ticker"
            " WHERE f.metric = 'WeightedAverageDilutedShares' AND f.value > 0"
            " GROUP BY f.company_id, f.period_end ORDER BY f.period_end"):
        try:
            public = (dt.date.fromisoformat(r["period_end"][:10])
                      + dt.timedelta(days=SHARES_PUBLIC_DAYS)).isoformat()
        except ValueError:
            continue
        days, values = out.setdefault(r["company_id"], ([], []))
        days.append(public)
        values.append(r["v"])
    return out


def market_value(prices, shares, cid, day) -> float | None:
    """The close on or before ``day`` times the last diluted share count public by then."""
    s, sh = prices.get(cid), shares.get(cid)
    if not s or not sh:
        return None
    i = bisect.bisect_right(s["days"], day) - 1
    j = bisect.bisect_right(sh[0], day) - 1
    if i < 0 or j < 0 or not s["close"][i]:
        return None
    return s["close"][i] * sh[1][j]


def engine_of(conn, db_path=None) -> dict:
    """{company_id: engine} as each company is read today (``engines.home``)."""
    import engines
    ids = {r["ticker"]: r["id"] for r in conn.execute("SELECT id, ticker FROM companies")}
    return {ids[t]: e for t, e in engines.home(db_path).items() if t in ids and e}


def events(conn, spec, prices=None, *, engines_now=None, shares=None) -> dict:
    """The rule's events, each {company_id, day}, with what was left out and why.

    ``prices`` is ``signal_test.load_prices(conn)``, passed in so one load serves many
    rules. ``engines_now`` and ``shares`` may be passed for the same reason."""
    s = normalise(spec)
    if prices is None:
        prices = signal_test.load_prices(conn)
    raw = FINDERS[s["block"]](conn, s["params"], prices)
    left_out = {}
    f = s["filters"]
    kept = raw
    if f["engine"] != "any":
        engines_now = engine_of(conn) if engines_now is None else engines_now
        before = len(kept)
        kept = [e for e in kept if engines_now.get(e["company_id"]) == f["engine"]]
        left_out["other_engine"] = before - len(kept)
    if f["cap"] != "any":
        low, high = CAP_BANDS[f["cap"]]
        shares = diluted_shares(conn) if shares is None else shares
        held, unknown = [], 0
        for e in kept:
            value = market_value(prices, shares, e["company_id"], e["day"])
            if value is None:
                unknown += 1
            elif (low is None or value >= low) and (high is None or value < high):
                held.append(e)
        left_out["outside_band"] = len(kept) - len(held) - unknown
        left_out["no_market_value"] = unknown
        kept = held
    if f["gap_days"]:
        before = len(kept)
        kept = signal_test.first_in(kept, f["gap_days"])
        left_out["inside_gap"] = before - len(kept)
    else:
        seen, unique = set(), []
        for e in sorted(kept, key=lambda e: (e["day"], e["company_id"])):
            key = (e["company_id"], e["day"])
            if key not in seen:
                seen.add(key)
                unique.append(e)
        left_out["same_day"] = len(kept) - len(unique)
        kept = unique
    kept = sorted(kept, key=lambda e: (e["day"], e["company_id"]))
    notes = [BLOCKS[s["block"]]["note"]]
    if f["engine"] != "any":
        notes.append("Engine is the one each company is read on today, not on the "
                     "event day.")
    return {"spec": s, "events": kept, "found": len(raw),
            "left_out": {k: v for k, v in left_out.items() if v}, "notes": notes}


def catalogue() -> dict:
    """What the lab offers, for the page to draw its form from."""
    return {"blocks": [dict({k: v for k, v in b.items()}, key=k)
                       for k, b in BLOCKS.items()],
            "filters": [dict(f, key=k) for k, f in FILTERS.items()],
            "sides": list(SIDES), "horizons": [[label, d] for label, d in HORIZONS]}
