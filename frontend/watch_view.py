"""What to watch, drawn: the dated events of one company, and of every company.

Pure. Every function takes the payload of ``GET /companies/{t}/calendar`` or
``GET /calendar`` (backend/event_calendar.py) and returns rows or a markup string; none
reads the API, the clock or Streamlit. Three pages draw from it:

- **Key insights** merges the events its own readout list cannot hold (a partner's study,
  results day, an officer, a deal) into that list (``merge``), so the page gains no height.
- **Catalysts** opens with ``company_html``: what has happened first, then the four signals.
- **Universe** carries ``universe_html``: the nearest events across the companies, and
  which companies have the most.

A date is printed as its source holds it. A quarter is a quarter, a registry estimate is
marked with an open circle and never printed as a day, and a rule or a projection says so.
"""

from __future__ import annotations

import datetime as dt
import html
import re

import drivers as DRV

DATA, MANAGEMENT, OWNERSHIP, DEALS = ("Data", "Management", "Ownership",
                                      "Deals and policy")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
           "Dec")
FIRM = "firm day"
REGISTRY = "registry estimate"
# What a reader is told a date is, on hover and in the legend.
FIRM_WORDS = {
    FIRM: "a day set by an agency, a filing or the company",
    "company period": "the period the company has given",
    REGISTRY: "when the last patient's main measure is due, from ClinicalTrials.gov; the "
              "result follows by weeks to months",
    "rule": "worked out from a filing deadline",
    "projected": "projected from past dates or the current burn, not announced",
    "patent or exclusivity": "when a patent or exclusivity on file ends",
    "stated": "as the source gives it",
}
DATA_SHOWN, OTHER_SHOWN, NEAR_SHOWN = 6, 3, 16


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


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


def _stake(r: dict) -> str:
    stake = r.get("stake") or {}
    share = stake.get("pct_of_price")
    if share is None:
        return ""
    text = f"{share:.0%}" if share >= 0.095 else f"{share:.1%}" if share >= 0.001 else ""
    return (f'<span class="k" title="What a pass is worth over a miss in the model, '
            f'${stake["per_share"]:,.2f} a share, as a part of the price">{text}</span>'
            if text else "")


def _flags(r: dict) -> str:
    out = ""
    if r.get("unchecked_since"):
        out += (f'<span class="wb-flag" title="Nobody has checked this since then">'
                f'not checked since {esc(_short(_day(r["unchecked_since"])))}</span>')
    if r.get("unreviewed"):
        out += '<span class="wb-flag" title="Drafted by Claude, not yet reviewed">unreviewed</span>'
    return out


_STATUS = {"due": "due", "reported": "reported"}


def row_html(r: dict, today: dt.date, tickers: bool = False) -> str:
    """One event: the date, the companies on the universe list, what it is, what is at
    stake. The date links to its source."""
    name, detail = parts(r)
    status = r.get("status")
    mark = "○" if r.get("firm") == REGISTRY and status in ("ahead", "due") else "●"
    tag = ""
    if status == "landed":
        good = str(r.get("outcome")) in ("met", "approved")
        bad = str(r.get("outcome")) in ("missed", "not approved")
        tag = (f'<b class="{"up" if good else "down" if bad else "flat"}">'
               f'{esc(r.get("outcome"))}</b>')
    elif status in _STATUS:
        tag = f'<b class="flag">{_STATUS[status]}</b>'
    text = esc(when(r, today))
    if r.get("source_url"):
        text = (f'<a href="{esc(r["source_url"])}" target="_blank" rel="noopener">{text}</a>')
    names = r.get("tickers") or []
    if r.get("kind") == "conference" and len(names) > 2:
        detail += f", presenting: {', '.join(names)}"
        names = [names[0], f"+{len(names) - 1}"]
    who = f'<span class="t">{esc(" ".join(names) or "all")}</span>' if tickers else ""
    body = (f"<em>{esc(name)}</em> " if name else "") + esc(detail)
    return (f'<div class="wb-r{" wt" if tickers else ""}" title="{esc(_tip(r))}">'
            f'<span class="d"><i>{mark}</i>{text}</span>{who}'
            f'<span class="w">{tag}{body}{_flags(r)}</span>{_stake(r)}</div>')


def _list(rows: list, shown: int, today: dt.date, tickers: bool = False) -> str:
    out = "".join(row_html(r, today, tickers) for r in rows[:shown])
    rest = rows[shown:]
    if rest:
        out += (f'<details class="wb-more"><summary>{len(rest)} more</summary>'
                + "".join(row_html(r, today, tickers) for r in rest) + "</details>")
    return out


def _head(label: str, basis: str = "") -> str:
    chip = f'<span class="sec-basis">{esc(basis)}</span>' if basis else ""
    return f'<div class="sec"><span class="sec-label">{esc(label)}</span>{chip}</div>'


def happened(cal: dict) -> list:
    """What has landed, been reported or fallen due, newest first in that order."""
    return ((cal.get("landed") or []) + (cal.get("reported") or [])
            + (cal.get("due") or []))


def company_html(cal: dict, today: dt.date) -> str:
    """The Catalysts tab's block. Data on the left, what has happened first; management,
    ownership, deals and policy on the right."""
    if not cal:
        return ""
    ahead = cal.get("events") or []
    done = happened(cal)
    data = [r for r in done + ahead if r.get("signal") == DATA]
    left = (_list(data, DATA_SHOWN, today) if data else
            '<div class="wb-none">Nothing dated in the next 12 months.</div>')
    right = ""
    for signal in (MANAGEMENT, OWNERSHIP, DEALS):
        rows = [r for r in ahead + (cal.get("undated") or []) if r.get("signal") == signal]
        # The company's own before what is dated for everybody.
        rows.sort(key=lambda r: (r.get("scope") == "all", r.get("order") or "9999"))
        rows = [r for r in done if r.get("signal") == signal] + rows
        right += (f'<div class="wb-g">{esc(signal)}</div>'
                  + (_list(rows, OTHER_SHOWN, today) if rows else
                     '<div class="wb-none">Nothing on file.</div>'))
    return ('<div class="wb">' + _head("What to watch", "next 12 months · ○ registry estimate "
                                       "· % is what a result moves, of the price")
            + f'<div class="wb-cols"><div><div class="wb-g">{esc(DATA)}</div>{left}</div>'
              f'<div>{right}</div></div></div>')


def _expiries_joined(rows: list) -> list:
    """Exclusivities that end on one day as one row: eight patents dated to 31 December
    were half the list, and it is one date to know."""
    by_day: dict = {}
    for r in rows:
        if r.get("kind") == "loss of exclusivity":
            by_day.setdefault(r["date"], []).append(r)
    out, done = [], set()
    for r in rows:
        group = by_day.get(r["date"]) if r.get("kind") == "loss of exclusivity" else None
        if not group or len(group) == 1:
            out.append(r)
        elif r["date"] not in done:
            done.add(r["date"])
            tickers = list(dict.fromkeys(t for g in group for t in g.get("tickers") or []))
            names = [f"{_drug(g['what'])} ({(g.get('tickers') or [''])[0]})" for g in group]
            out.append({**r, "kind": "exclusivities", "what": ", ".join(names), "why": None,
                        "tickers": tickers[:1] + ([f"+{len(tickers) - 1}"] if tickers[1:] else [])})
    return out


def universe_html(cal: dict, today: dt.date) -> str:
    """The Universe tab's band: the nearest events, and who has the most of them."""
    if not cal:
        return ""
    rows, busy = cal.get("events") or [], cal.get("busiest") or []
    quiet = len(cal.get("quiet") or []) + (cal.get("quiet_due") or 0)
    news = happened(cal)
    near = (_list(_expiries_joined(rows), NEAR_SHOWN, today, True) if rows else
            f'<div class="wb-none">Nothing dated in the next {cal.get("days")} days.</div>')
    if quiet:
        near += (f'<div class="wb-note">{quiet} more are registry estimates for studies the '
                 "model puts no price on. Each is on its company's Catalysts tab.</div>")
    most = "".join(
        f'<div class="wb-b" title="{esc(b.get("name"))}"><span class="t">{esc(b["ticker"])}</span>'
        f'<span class="n"><i style="width:{100 * b["events"] / busy[0]["events"]:.0f}%"></i></span>'
        f'<span class="v">{b["events"]}</span></div>' for b in busy[:6])
    just = (f'<div class="wb-g">Just happened</div>{_list(news, 5, today, True)}' if news else "")
    large = sorted((r for r in rows if (r.get("stake") or {}).get("pct_of_price")),
                   key=lambda r: -r["stake"]["pct_of_price"])[:5]
    if len(rows) > len(large) > 1:
        just += ('<div class="wb-g">Largest at stake</div>'
                 + "".join(row_html(r, today, True) for r in large))
    return (f'<div class="wb"><div class="wb-cols near"><div><div class="wb-g">Nearest first · '
            f'{len(rows)} events</div>{near}</div><div>{just}'
            + (f'<div class="wb-g">Most to watch</div>{most}' if most else "")
            + "</div></div></div>")


# --------------------------------------------------------------------------- Key insights
_HEADS = {"Chief executive": "CEO", "Chief financial officer": "CFO", "President": "President"}


def _head_of(r: dict) -> tuple | None:
    """("CFO", "steps down") for the officers this page has room for."""
    for title, short in _HEADS.items():
        if r.get("kind") == "officer" and str(r.get("what") or "").startswith(title + " "):
            return short, r["what"][len(title) + 1:]
    return None


def _own(r: dict) -> bool:
    """An event the page's own list cannot hold: not a readout or decision of this
    company's own, and not one that is dated for every company alike. Of the officers,
    the chief executive, the president and the finance chief."""
    if r.get("scope") == "all" or not r.get("date"):
        return False
    if r.get("kind") == "officer" and not _head_of(r):
        return False
    return bool(r.get("owner")) or r.get("signal") != DATA or r.get("status") in (
        "reported", "landed")


def merge(readouts: list, cal: dict, today: dt.date) -> list:
    """The page's readout rows with the calendar's other events among them, soonest first
    and what has just happened ahead of both. A drug whose result is reported or landed is
    not also listed as ahead for the same study."""
    if not cal:
        return readouts
    extra = []
    for r in happened(cal) + (cal.get("events") or []):
        if r.get("status") == "due" or not _own(r):
            continue
        name, detail = _head_of(r) or parts(r)
        settled = r.get("status") in ("reported", "landed")
        if settled:
            word = r.get("outcome") or "reported"
            name = name or _drug(r.get("asset")) or "Result"
            detail = f"{word} · {detail}" if r.get("status") == "landed" else (
                "reported, not confirmed")
        extra.append({"date": "" if settled else (r.get("order") or r["date"])[:10],
                      "when": when(r, today), "estimated": r.get("firm") == REGISTRY,
                      "asset": name or detail, "pipeline": bool(r.get("asset")),
                      "short": detail if name else "", "indication": None,
                      "tip": _tip(r), "watch": r})
    studies = {x["watch"].get("nct_id") for x in extra if x["watch"].get("nct_id")
               and x["watch"].get("status") != "ahead"}
    kept = [r for r in readouts if not any(n in str(r.get("tip") or "") for n in studies)]
    return sorted(extra + kept, key=lambda r: (r["date"], r.get("asset") or ""))


def card(row: dict, today: dt.date) -> str:
    """The dialog a merged row opens."""
    r = row["watch"]
    name, detail = parts(r)
    link = (f'<a href="{esc(r["source_url"])}" target="_blank" rel="noopener">'
            f'{esc(re.sub(r"^https?://(www[.])?", "", r["source_url"]).split("/")[0])}</a>'
            if r.get("source_url") else "")
    lines = [("What", esc(" ".join(x for x in (name, detail) if x))),
             ("Date", esc(when(r, today))),
             ("How firm", esc(FIRM_WORDS.get(r.get("firm")) or "")),
             ("Outcome", esc(r.get("outcome") or "")), ("Why", esc(r.get("why") or "")),
             ("Source", link)]
    body = "".join(f'<div class="dq-row"><span class="k">{k}</span><span class="v" '
                   f'style="text-align:left;white-space:normal">{v}</span></div>'
                   for k, v in lines if v)
    return f'<div class="dq"><div class="dq-dl">{body}</div></div>'
