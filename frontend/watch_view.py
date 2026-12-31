"""What to watch: the calendar's rows as three pages draw them.

Pure. Every function takes the payload of ``GET /companies/{t}/calendar`` or
``GET /calendar`` (backend/event_calendar.py) and returns plain rows for a frame to draw;
none reads the API, the clock or Streamlit. Two readers:

- ``for_company``: what a company's own readout list cannot hold. Key insights and Catalysts
  list its readouts, FDA dates and exclusivity losses already, so those are left out, and a
  partner's study, results day, officers, deals, the 13F deadline and policy dates are in.
- ``for_universe``: the nearest events across every covered company, for the Universe board.

A date is printed as its source holds it: a quarter is a quarter, a registry estimate is a
month and never a day, and a deal with no closing date says so.
"""

from __future__ import annotations

import datetime as dt
import re

import drivers as DRV

DATA, MANAGEMENT, OWNERSHIP, DEALS = ("Data", "Management", "Ownership",
                                      "Deals and policy")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
           "Dec")
REGISTRY = "registry estimate"
# What a reader is told a date is, on hover.
FIRM_WORDS = {
    "firm day": "a day set by an agency, a filing or the company",
    "company period": "the period the company has given",
    REGISTRY: "when the last patient's main measure is due, from ClinicalTrials.gov; the "
              "result follows by weeks to months",
    "rule": "worked out from a filing deadline or a statute",
    "projected": "projected from past dates or the current burn, not announced",
    "patent or exclusivity": "when a patent or exclusivity on file ends",
    "stated": "as the source gives it",
}
# A decision by a regulator, and what the pages a company row is drawn on list already.
DECISIONS = ("pdufa", "regulatory decision")
LISTED = (*DECISIONS, "data readout", "regulatory submission", "loss of exclusivity")
SHORT = {"JNJ": "J&J"}
# The officers whose change is news outside their own company's page.
HEADS = ("Chief executive", "Chief financial officer", "President")


def _day(value) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _short(day: dt.date, today: dt.date | None = None) -> str:
    """"21 Jan" inside twelve months of today, "21 Jan 2028" past them."""
    far = today is None or not (0 <= (day - today).days < 300 or day.year == today.year)
    return f"{day.day} {_MONTHS[day.month - 1]}" + (f" {day.year}" if far else "")


def when(r: dict, today: dt.date) -> str:
    """The date in the fewest words that claim no more than its source does."""
    if not r.get("date"):
        return "no date"
    if r.get("status") in ("reported", "landed"):
        day = _day(r.get("landed_on") or r["date"])
        return _short(day, today) if day else str(r["date"])
    first, last = (_day(x) for x in (r.get("window") or [r["date"]] * 2))
    if r.get("firm") == REGISTRY or not first or not last:
        text = str(r["date"])
        if len(text) == 4:
            return text
        return f"{_MONTHS[int(text[5:7]) - 1]} {text[:4]}"
    if first == last:
        return _short(first, today)
    # A period already running: what is left of it is what matters.
    if first <= today <= last and (last - today).days <= 120:
        return f"by {_short(last, today)}"
    months = (last.year - first.year) * 12 + last.month - first.month + 1
    if months == 1 and (last - first).days < 14:
        return f"{first.day} to {_short(last, today)}"
    if months == 1:
        return f"{_MONTHS[last.month - 1]} {last.year}"
    if months == 3 and last.month % 3 == 0:
        return f"Q{last.month // 3} {last.year}"
    if months == 6 and last.month in (6, 12):
        return f"H{last.month // 6} {last.year}"
    if months == 12 and last.month == 12:
        return str(last.year)
    return f"{_MONTHS[first.month - 1]} to {_MONTHS[last.month - 1]} {last.year}"


def _drug(name) -> str:
    """The asset's name, a code or combination in brackets left off."""
    text = re.sub(r"\s*\([^)]*\)\s*$", "", str(name or "")).strip()
    return text[:1].upper() + text[1:]


_EVENT = {"pdufa": "FDA decision", "regulatory decision": "regulatory decision",
          "regulatory submission": "filing", "adcom": "advisory committee"}


def parts(r: dict) -> tuple:
    """(name, detail): what the event is about, and the event in words."""
    kind = str(r.get("kind") or "").lower()
    if r.get("status") == "reported":
        # The daily pulse leads with the company's name, which the page already says.
        story = re.sub(r"^[^:]{2,60}\([A-Z]{1,5}\)[^:]{0,30}:\s*", "", str(r.get("what") or ""))
        return "", story[:1].upper() + story[1:]
    if kind == "data readout" or kind in _EVENT:
        drug = _drug(r.get("asset"))
        if not drug:
            title = re.sub(r"^Phase [0-9/]+,\s*", "", str(r.get("what") or ""))
            code = re.search(r"\b[A-Z]{2,5}-?\d{3,}[A-Z0-9-]*\b", title)
            drug = code.group(0) if code else re.split(
                r",|\s(?:PDUFA|decision)\b", title)[0][:60]
        event = _EVENT.get(kind) or f"{r.get('phase') or 'Data'} readout"
        study = r.get("study") if kind == "data readout" else None
        about = DRV.indication_prose(r["indication"]) if r.get("indication") else None
        detail = ", ".join(x for x in (event, study, about) if x)
        if r.get("owner"):
            detail += f" ({r['owner']}'s study)"
        return drug, detail
    if kind == "exclusivities":
        return f"{str(r['what']).count('(')} products", f"lose US exclusivity: {r['what']}"
    if kind == "loss of exclusivity":
        return _drug(r.get("what")), "loses US exclusivity"
    if kind == "cash out":
        return "Cash", "spent at the current burn"
    return "", str(r.get("what") or "")


def _tip(r: dict) -> str:
    firm = FIRM_WORDS.get(r.get("firm"))
    return " · ".join(x for x in (
        r.get("what"), r.get("why"), r.get("label"),
        f"Date: {firm}" if firm else None,
        f"last checked {r['checked_on']}" if r.get("checked_on") else None) if x)


def _signal(r: dict) -> str:
    """The row's label: deals and policy are one signal in the calendar and two words here."""
    if r.get("signal") == DEALS:
        return "Deals" if r.get("kind") == "deal" else "Policy"
    return r.get("signal") or DATA


def _word(r: dict) -> tuple:
    """(the word a row opens with, its tone): what happened, or that it is late."""
    status = r.get("status")
    if status == "landed":
        said = str(r.get("outcome") or "done")
        return said[:1].upper() + said[1:], ("up" if said in ("met", "approved") else "down"
                                             if said in ("missed", "not approved") else "")
    return {"due": ("Due", "flag"), "reported": ("Reported", "flag")}.get(status, ("", ""))


def _text(r: dict) -> tuple:
    """(the event in a few words, whose study it is)."""
    kind = str(r.get("kind") or "").lower()
    name, detail = parts(r)
    if kind in DECISIONS:
        return f"FDA: {name}" if kind == "pdufa" else f"{name}, regulator's decision", ""
    if kind == "data readout":
        about = DRV.indication_prose(r["indication"]) if r.get("indication") else r.get("study")
        whose = f"{SHORT.get(r['owner'], r['owner'])}'s study" if r.get("owner") else ""
        return ", ".join(x for x in (name, about) if x), whose
    if kind == "loss of exclusivity":
        return f"{name} loses exclusivity", ""
    return " ".join(x for x in (name, detail) if x), ""


def _flag(r: dict) -> str:
    if r.get("unchecked_since"):
        return f"not checked since {_short(_day(r['unchecked_since']))}"
    return "unreviewed" if r.get("unreviewed") else ""


def row(r: dict, today: dt.date) -> dict:
    """One event for a frame: the date in words, the signal, the event, its source."""
    word, tone = _word(r)
    text, whose = _text(r)
    url = str(r.get("source_url") or "")
    return {"w": when(r, today), "by": str(r.get("order") or r.get("landed_on")
                                           or r.get("date") or "9999")[:10],
            "sig": _signal(r), "st": r.get("status") or "ahead", "word": word, "tone": tone,
            "x": text, "n": whose, "u": url if url.startswith("http") else "", "tip": _tip(r),
            "flag": _flag(r), "all": r.get("scope") == "all",
            "fda": str(r.get("kind") or "").lower() in DECISIONS}


_FIRST = {"landed": 0, "reported": 1, "due": 2}


def _in_order(rows: list) -> list:
    """What has happened or is late first, by its day, then what is ahead; no date last."""
    return sorted(rows, key=lambda r: (0 if r["st"] in _FIRST else 1, r["by"], r["x"]))


def for_company(cal: dict | None, today: dt.date, listed=()) -> list[dict]:
    """A company's rows, in date order. The page puts its own ahead of everybody's where it
    has room for a few (``all`` says which are everybody's). ``listed`` names the drugs whose
    readouts the page lists itself: a partner's study of one of them is not said twice, until
    it has a result, which the page holds under the company that ran it."""
    named = {_drug(x).lower() for x in listed}
    if not cal:
        return []
    out = []
    for r in [r for k in ("landed", "reported", "due", "events", "undated") for r in cal.get(k) or []]:
        kind = str(r.get("kind") or "").lower()
        if kind in LISTED and not r.get("owner") and r.get("status") != "reported":
            continue
        if r.get("owner") and r.get("status") in ("ahead", "due") and _drug(r.get("asset")).lower() in named:
            continue
        out.append(row(r, today))
    return _in_order(out)


def _joined(rows: list) -> list:
    """Exclusivities that end on one day as one row: seven patents dated to 31 December were
    a third of the list, and it is one date to know."""
    by_day: dict = {}
    for r in rows:
        if r.get("kind") == "loss of exclusivity":
            by_day.setdefault(r["date"], []).append(r)
    out, done = [], set()
    for r in rows:
        group = by_day.get(r.get("date")) if r.get("kind") == "loss of exclusivity" else None
        if not group or len(group) == 1:
            out.append(r)
        elif r["date"] not in done:
            done.add(r["date"])
            named = ", ".join(f"{_drug(g['what'])} ({(g.get('tickers') or ['?'])[0]})" for g in group)
            out.append({**r, "kind": "expiries", "what": f"{len(group)} lose US exclusivity",
                        "why": named, "label": None, "source_url": None,
                        "tickers": list(dict.fromkeys(t for g in group for t in g.get("tickers") or []))})
    return out


def _weight(r: dict) -> int:
    """How much a row is worth a line where the panel holds ten: what has just happened, an
    FDA day or a stake worth having first, then any firm day, then a period or an estimate."""
    kind, share = str(r.get("kind") or "").lower(), (r.get("stake") or {}).get("pct_of_price") or 0
    if r.get("status") in _FIRST or kind == "pdufa" or share >= 0.03:
        return 3
    if kind in ("conference", "results", "expiries", "deal") or r.get("firm") == "firm day" \
            or len(r.get("tickers") or []) > 1 or share >= 0.01:
        return 2
    return 1


def _who(r: dict) -> str:
    names = r.get("tickers") or []
    if not names:
        return "All"
    if r.get("kind") == "conference" and len(names) > 2:
        return f"{len(names)} cos"
    return " ".join(names) if len(names) < 3 else f"{names[0]} +{len(names) - 1}"


def for_universe(cal: dict | None, today: dt.date) -> list[dict]:
    """Every covered company's rows, in date order. An officer counts here only at the head of
    the company, and a meeting's row says how many companies present and names them on hover."""
    if not cal:
        return []
    rows = [r for k in ("landed", "reported", "due", "events", "undated") for r in cal.get(k) or []
            if not (r.get("kind") == "officer" and not str(r.get("what") or "").startswith(HEADS))]
    out = []
    for r in _joined(rows):
        drawn = {**row(r, today), "t": _who(r), "k": _weight(r), "n": ""}
        names = r.get("tickers") or []
        if len(names) > 2:
            drawn["tip"] = f"{', '.join(names)}. {drawn['tip']}"
        out.append(drawn)
    return _in_order(out)
