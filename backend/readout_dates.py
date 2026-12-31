"""What a readout's date is: who set it, how wide it is, and the words it came from.

Phase 2 of docs/plans/2026-12-09-nothing-unaccounted.md. A readout's date comes from one
of three places, and they are not the same kind of fact:

- **agency**: a day an agency or a congress sets. FDA's action date, an advisory
  committee, a late-breaking session at ASCO, ESMO, ASH or AAN. A day.
- **company**: a period the company has stated ("topline in the second half of 2027"),
  held as the last day of that period with its width (``guided_confidence``: month,
  quarter, half, mid or year). A window, and the company's own.
- **registry**: the primary completion ClinicalTrials.gov estimates. Not a result date at
  all: it is when the last patient's primary measure is taken, and the result follows it
  by weeks to months (median 46 days after it, 12% within 30 days, measured 9 December).
  So it is never shown as a day. Its window runs from that date to ``RESULT_DAYS`` after.

Once the registry marks a primary completion as having happened, the readout carries a
"result due by" date (``result_due_by``, ``RESULT_DAYS`` after it): the window has opened,
and the watch reads that company's releases first.

Everything here is pure. ``parse_period`` turns the company's own words into a date by
rule, so the model that reads the release only ever quotes; it never computes a date.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re

import clinical_holds

# The days after a primary completion a result is owed by. The same 120 the resolver
# allows after an actual completion (catalyst_outcomes.LATE_ACTUAL_DAYS): Amgen's
# dazodalibep study completed on 2026-07-23 and its result came 111 days on.
RESULT_DAYS = 120

WIDTHS = ("confirmed", "month", "quarter", "mid", "half", "year")
# How many months each width spans, ending on the guided date (catalyst_outcomes keeps
# the same table for its windows).
WIDTH_MONTHS = {"month": 1, "quarter": 3, "half": 6, "mid": 4, "year": 12}
AGENCY_TYPES = ("PDUFA", "regulatory decision", "AdCom")

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
_ORD = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3,
        "fourth": 4, "4th": 4}
_YEAR = r"(?:(?:'|’)?(?P<y2>\d{2})\b|(?P<y4>20\d{2}))"


def _last_day(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def _year_of(m, doc_date: dt.date | None, text: str) -> int | None:
    """The year a period names: written out, two digits, or this or next year relative
    to the document's own date. None where the words give none."""
    gd = m.groupdict() if m else {}
    if gd.get("y4"):
        return int(gd["y4"])
    if gd.get("y2"):
        return 2000 + int(gd["y2"])
    if doc_date is None:
        return None
    if re.search(r"\bnext year\b", text, re.I):
        return doc_date.year + 1
    if re.search(r"\b(?:this|the current) year\b|\byear[- ]end\b|\bend of the year\b", text, re.I):
        return doc_date.year
    return None


def parse_period(text: str, doc_date: dt.date | None = None) -> tuple[str, str] | None:
    """(guided_date, width) for the period a company names, or None where the words do
    not name exactly one. The date is the period's last day, as curated rows are held.

    "second half of 2027" -> (2027-12-31, half); "Q1 2027", "1Q27" -> (2027-03-31,
    quarter); "mid-2027" -> (2027-08-31, mid), read as May to August; "early 2027" ->
    (2027-06-30, half); "late 2027" -> (2027-12-31, half); "year-end 2027", "end of
    2027" -> (2027-12-31, quarter); "December 2027" -> (2027-12-31, month); "2027" ->
    (2027-12-31, year); "December 8, 2026" -> (2026-12-08, confirmed).

    A period with no year is read against the document's date only where the words say
    which ("this year", "next year", "year-end"). Two periods joined by "or" or "to"
    ("late 2026 or early 2027") are refused: the company has not said which.
    """
    t = " ".join(str(text or "").split())
    if not t:
        return None
    # Open-ended: ">2027", "2027+", "beyond 2027", "after 2027", "2027 or later" has no
    # last day, so it names no period.
    if re.search(r">|\b20\d{2}\s*\+|\bbeyond\b|\bafter\b|\bonwards?\b|\bor later\b"
                 r"|\bat the earliest\b|\bno earlier than\b", t, re.I):
        return None
    pieces = [p for p in re.split(r"\s*(?:\bor\b|\bto\b|\bthrough\b|\band\b|;|,(?!\s*20\d{2}))\s*", t)
              if p]
    if len(pieces) > 1:
        found = {got for got in (_one(p, doc_date) for p in pieces) if got}
        if len(found) > 1:
            return None
        if len(found) == 1:
            return found.pop()
    return _one(t, doc_date)


def _one(t: str, doc_date: dt.date | None) -> tuple[str, str] | None:
    """One period's words, as parse_period reads them."""
    low = t.lower()
    # A day: "December 8, 2026", "8 December 2026", "2026-12-08".
    m = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", t)
    if m:
        try:
            return dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat(), "confirmed"
        except ValueError:
            return None
    m = (re.search(r"\b(?P<mon>[A-Za-z]{3,9})\.?\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<y4>20\d{2})\b", t)
         or re.search(r"\b(?P<d>\d{1,2})(?:st|nd|rd|th)?\s+(?P<mon>[A-Za-z]{3,9})\.?,?\s+(?P<y4>20\d{2})\b", t))
    if m and m["mon"].lower() in _MONTHS:
        try:
            return dt.date(int(m["y4"]), _MONTHS[m["mon"].lower()], int(m["d"])).isoformat(), "confirmed"
        except ValueError:
            return None
    # Part of a month: "the first half of December 2026", "late January 2027": the month.
    m = re.search(r"\b(?:(?:first|second|1st|2nd)\s+half\s+of|early|mid|middle of|late|end of)\s+"
                  r"(?P<mon>[a-z]{3,9})\.?,?\s+(?:of\s+)?" + _YEAR, low)
    if m and m["mon"] in _MONTHS:
        year = _year_of(m, doc_date, low)
        if year:
            return _last_day(year, _MONTHS[m["mon"]]).isoformat(), "month"
    # Halves: "second half of 2027", "2H 2027", "H2'27", "1H27", "the first half of next year".
    m = (re.search(r"\b(?P<o>first|second|1st|2nd)\s+half\b(?:\s+(?:of|in)\s+)?(?:\s*(?:fiscal\s+)?(?:year\s+)?" + _YEAR + r")?", low)
         or re.search(r"\b(?:(?P<n>[12])h|h(?P<m>[12]))\s*(?:fy)?\s*" + _YEAR, low))
    if m:
        gd = m.groupdict()
        half = _ORD.get(gd.get("o") or "", None) or int(gd.get("n") or gd.get("m") or 0)
        year = _year_of(m, doc_date, low)
        if year and half in (1, 2):
            return _last_day(year, 6 * half).isoformat(), "half"
        return None
    # Quarters: "first quarter of 2027", "Q1 2027", "1Q27", "Q4'26", "the fourth quarter".
    m = (re.search(r"\b(?P<o>first|second|third|fourth|1st|2nd|3rd|4th)\s+(?:calendar\s+)?quarter\b(?:\s+(?:of|in)\s+)?(?:\s*(?:fiscal\s+)?(?:year\s+)?" + _YEAR + r")?", low)
         or re.search(r"\b(?:q(?P<n>[1-4])|(?P<m>[1-4])q)\s*(?:fy)?\s*" + _YEAR, low))
    if m:
        gd = m.groupdict()
        q = _ORD.get(gd.get("o") or "", None) or int(gd.get("n") or gd.get("m") or 0)
        year = _year_of(m, doc_date, low)
        if year and 1 <= q <= 4:
            return _last_day(year, 3 * q).isoformat(), "quarter"
        return None
    # Mid, early, late, end of a year.
    m = re.search(r"\b(?P<w>mid[- ]year|mid|middle of|early|beginning of|start of|late|end of|year[- ]end|by year[- ]end)[\s-]*(?:of\s+)?" + _YEAR, low)
    if m:
        year = _year_of(m, doc_date, low)
        word = m["w"]
        if not year:
            return None
        if word.startswith("mid") or word == "middle of":
            return _last_day(year, 8).isoformat(), "mid"
        if word in ("early", "beginning of", "start of"):
            return _last_day(year, 6).isoformat(), "half"
        if word == "late":
            return _last_day(year, 12).isoformat(), "half"
        return _last_day(year, 12).isoformat(), "quarter"
    m = re.search(r"\b(?:by\s+)?(?:the\s+)?(?:year[- ]end|end of (?:this|the) year|end of next year)\b", low)
    if m:
        year = _year_of(None, doc_date, low) if doc_date else None
        if "next year" in low and doc_date:
            year = doc_date.year + 1
        return (_last_day(year, 12).isoformat(), "quarter") if year else None
    # A month: "December 2027", "Dec. 2027", "in January" (with this or next year).
    m = re.search(r"\b(?P<mon>[a-z]{3,9})\.?,?\s+(?:of\s+)?" + _YEAR, low)
    if m and m["mon"] in _MONTHS:
        year = _year_of(m, doc_date, low)
        if year:
            return _last_day(year, _MONTHS[m["mon"]]).isoformat(), "month"
    # "next year", "this year", against the document's date.
    if doc_date and re.fullmatch(r"(?:(?:in|during)\s+)?(?:next|this) year", low):
        year = doc_date.year + (1 if "next" in low else 0)
        return f"{year}-12-31", "year"
    # A year alone: "in 2027", "during 2027", "2027".
    years = re.findall(r"\b(20\d{2})\b", low)
    if len(set(years)) == 1 and not re.search(r"\b(?:half|quarter|q[1-4]|[12]h|h[12])\b", low):
        return f"{years[0]}-12-31", "year"
    return None


def _end_of(text) -> dt.date | None:
    """A stored date as its last day: "2027-03-15", "2027-03" (the month's last day),
    "2027" (the year's). None where it is none of these."""
    t = str(text or "")[:10]
    try:
        if len(t) == 10:
            return dt.date.fromisoformat(t)
        if len(t) == 7:
            return _last_day(int(t[:4]), int(t[5:7]))
        if len(t) == 4:
            return dt.date(int(t), 12, 31)
    except ValueError:
        return None
    return None


def window(guided_date: str | None, width: str | None) -> tuple[str, str] | None:
    """The first and last day of a company's period, from its last day and its width."""
    end = _end_of(guided_date)
    if end is None:
        return None
    if len(str(guided_date)[:10]) == 7 and not width:
        width = "month"
    if len(str(guided_date)[:10]) == 4 and not width:
        width = "year"
    months = WIDTH_MONTHS.get(width or "")
    if not months:
        return end.isoformat(), end.isoformat()
    back = end.year * 12 + (end.month - 1) - (months - 1)
    return dt.date(back // 12, back % 12 + 1, 1).isoformat(), end.isoformat()


def registry_window(expected_date: str | None) -> tuple[str, str] | None:
    """A registry date read as what it is: the primary completion, after which the result
    follows within RESULT_DAYS. A month-only date opens on its first day."""
    if not expected_date:
        return None
    text = str(expected_date)[:10]
    last = _end_of(text)
    if last is None:
        return None
    start = {7: last.replace(day=1), 4: dt.date(last.year, 1, 1)}.get(len(text), last)
    return start.isoformat(), (last + dt.timedelta(days=RESULT_DAYS)).isoformat()


def result_due_by(primary_completion: str | None) -> str | None:
    """RESULT_DAYS after a primary completion that has happened."""
    if not primary_completion:
        return None
    text = str(primary_completion)[:10]
    if len(text) == 7:
        text += "-01"
    try:
        return (dt.date.fromisoformat(text) + dt.timedelta(days=RESULT_DAYS)).isoformat()
    except ValueError:
        return None


def _month_label(day: str) -> str:
    d = _end_of(day)
    return f"{calendar.month_abbr[d.month]} {d.year}"


def _period_label(guided_date: str, width: str | None) -> str:
    d = _end_of(guided_date)
    if d is None:
        return str(guided_date)
    if not width or width not in WIDTH_MONTHS:
        width = {7: "month", 4: "year"}.get(len(str(guided_date)[:10]), width)
    if width == "quarter":
        return f"Q{(d.month - 1) // 3 + 1} {d.year}"
    if width == "half":
        return f"H{1 if d.month <= 6 else 2} {d.year}"
    if width == "mid":
        return f"mid-{d.year}"
    if width == "year":
        return str(d.year)
    if width == "month":
        return _month_label(guided_date)
    return d.isoformat()


def basis(row: dict) -> dict:
    """What a catalyst's date is, for every view that prints one.

    {"basis": agency | company | registry, "label": what to print, "day": the day where
    an agency or congress set one else None, "window": [first, last], "source_url",
    "note", "checked_on": the day a reader found no timing, "result_due_by"}.

    A registry estimate is never a day: its label is the window. A row the company dated
    shows the company's period; a day an agency set shows that day.
    """
    ctype = row.get("catalyst_type")
    guided = row.get("guided_date")
    g_basis = row.get("guided_basis")
    width = row.get("guided_confidence")
    expected = row.get("expected_date") if not guided or "registry_date" not in row else (
        row.get("registry_date") or row.get("expected_date"))
    if row.get("registry_date"):
        expected = row["registry_date"]
    out = {"basis": "registry", "label": None, "day": None, "window": None,
           "source_url": None, "note": None, "checked_on": row.get("timing_checked_on"),
           "result_due_by": row.get("result_due_by"), "set_by": None}
    if guided:
        day_level = (width == "confirmed" or len(str(guided)) >= 10 and width in (None, "", "day")) \
            and len(str(guided)) >= 10
        agency = g_basis in ("agency", "congress") or (
            g_basis is None and ctype in AGENCY_TYPES and width == "confirmed")
        out.update(source_url=row.get("guided_source_url"), note=row.get("guided_note"))
        if agency and day_level:
            out.update(basis="agency", day=str(guided)[:10], window=[str(guided)[:10]] * 2,
                       set_by="congress" if g_basis == "congress" else "agency",
                       label=f"{str(guided)[:10]} ({'congress' if g_basis == 'congress' else 'agency'} date)")
            return out
        win = window(guided, width if width in WIDTH_MONTHS else None)
        out.update(basis="company", window=list(win) if win else None, set_by="company",
                   label=f"{_period_label(guided, width)} (company)")
        return out
    # No guided date: a curated or extracted regulatory row carries its own.
    conf = row.get("date_confidence")
    if expected and ctype in AGENCY_TYPES and conf == "confirmed":
        out.update(basis="agency", day=str(expected)[:10], window=[str(expected)[:10]] * 2,
                   set_by="agency", source_url=row.get("source_url"),
                   label=f"{str(expected)[:10]} (agency date)")
        return out
    if expected and row.get("is_curated") and conf and conf not in ("estimated",):
        width = conf if conf in WIDTH_MONTHS else None
        win = window(expected, width)
        out.update(basis="company", window=list(win) if win else None, set_by="company",
                   source_url=row.get("source_url"),
                   label=(f"{_period_label(expected, width)} (company)" if width
                          else f"{str(expected)[:10]} (company)"))
        return out
    win = registry_window(expected)
    if win:
        label = f"{_month_label(win[0])} to {_month_label(win[1])} (registry estimate)"
        if row.get("result_due_by"):
            label = f"result due by {row['result_due_by']} (primary completion reached)"
        elif row.get("timing_checked_on"):
            label += f"; no timing given, checked on {row['timing_checked_on']}"
        out.update(window=list(win), label=label)
    return out


def for_company(conn, company_id: int) -> dict:
    """{"by_id": {catalyst id: basis}, "by_nct": {study: basis}} for every pending
    catalyst of the company, as ``basis`` reads it. Empty on a book before migration 132."""
    out = {"by_id": {}, "by_nct": {}}
    try:
        rows = conn.execute(
            """SELECT id, catalyst_type, expected_date, expected_date AS registry_date,
                      date_confidence, is_curated, source_url, description, guided_date,
                      guided_confidence, guided_source_url, guided_note, guided_basis,
                      timing_checked_on, result_due_by
                 FROM catalysts WHERE company_id = ?
                  AND COALESCE(status, 'pending') = 'pending'""", (company_id,)).fetchall()
    except Exception:                                               # noqa: BLE001
        return out
    held = clinical_holds.in_force()
    for r in rows:
        got = basis(dict(r))
        out["by_id"][str(r["id"])] = got
        nct = str(r["description"] or "")
        if nct[:11] in held:
            # A date set before the hold is not when the result comes, and says so.
            got["hold"] = held[nct[:11]]
            got["label"] = (f"{clinical_holds.words(held[nct[:11]])}. "
                            f"Dated before it: {got['label'] or 'no date on file'}")
        if nct.startswith("NCT") and r["catalyst_type"] == "data readout":
            out["by_nct"][nct[:11]] = got
    return out
