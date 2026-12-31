"""The company-facts parser, shared by every source that produces XBRL facts.

EDGAR's company facts are one shape: ``{"facts": {taxonomy: {concept: {"units": {unit:
[entries]}}}}}``, each entry carrying ``start``, ``end``, ``val``, ``form`` and ``filed``.
Everything that turns that shape into the three statements lives here, so a second
source can reach the same lines by producing the same shape. The ESEF fetcher does that
for filers the SEC never sees: an annual report filed in the European Single Electronic
Format is tagged in the same ``ifrs-full`` taxonomy a 20-F is, so Bayer's revenue
resolves through the candidate list Novo's already does.

Pure: no network, no database.
"""

from __future__ import annotations

import datetime as dt

import statements

# The line map is the single source of truth for which concepts belong to which line;
# these three are named here because the snapshot payload and comps read them by key.
METRIC_CANDIDATES = {
    key: list(statements.LINES_BY_KEY[key].candidates)
    for key in ("Revenues", "NetIncomeLoss", "ResearchAndDevelopmentExpense")
}
CASH_CANDIDATES = list(statements.LINES_BY_KEY["CashAndEquivalents"].candidates)
US_COMBINED_DEBT = ("us-gaap", "DebtLongtermAndShorttermCombinedAmount")
# The one total an IFRS filer may tag in its notes. It is not always the face's total, so
# total_debt_series tries the face's own split first: GSK tags its net debt under it,
# AstraZeneca its borrowings with its lease liabilities, Novartis its long-term debt alone.
IFRS_BORROWINGS = ("ifrs-full", "Borrowings")
DEBT_COMBINED_CANDIDATES = [US_COMBINED_DEBT, IFRS_BORROWINGS]

# How many recent periods of each line to store. Company facts already carry the full
# history in one response, so raising these costs storage rather than extra EDGAR calls.
# Instants get the largest budget because a balance sheet date lands every quarter.
# One more fiscal year is kept than the six shown: the seventh is the base the oldest
# shown year's year-over-year growth divides by, so the growth and margin lines on the
# trend start together instead of the growth line missing its first year.
# Company facts carry the whole history in one response, so the only cost of a longer one
# is storage. Twenty years reaches 2006 for a filer that has tagged XBRL since the mandate
# phased in, which is what makes a growth line long enough to show a patent cliff and a
# recovery rather than one cycle.
# It was seventeen, which cut off at exactly 2009 and threw away years the payload already
# carried: the FY2009 10-K tags its two comparative columns, so 2007 and 2008 are in the
# response for eight of the filers and were being dropped on the floor. The launch
# productivity rate divides fresh revenue by the R&D that bought it, and every year of R&D
# history it loses is a year the window cannot be moved back towards the spend that
# actually paid for the launches.
MAX_FISCAL_YEARS = 20
MAX_PERIODS = {statements.FY: MAX_FISCAL_YEARS, statements.Q: 40,
               statements.YTD: 40, statements.INSTANT: 60}


# --- pure parsing --------------------------------------------------------
def _concept(facts: dict, taxonomy: str, name: str) -> dict | None:
    return (facts.get(taxonomy) or {}).get(name)


def _entries_by_period(concept: dict, kind: str) -> dict[tuple[str, str], dict]:
    """Values of one period kind, deduped by period, keeping the latest filed.

    Deduping on filed date is what makes restatements resolve to the current number:
    a fiscal year appears in its own 10-K and again as the comparative in the next two,
    and the latest filing is the one that stands.
    """
    by_period: dict[tuple[str, str], dict] = {}
    for unit, entries in (concept.get("units") or {}).items():
        for e in entries:
            key = statements.classify_period(e)
            if key is None or key[1] != kind:
                continue
            current = by_period.get(key)
            if current is None or e.get("filed", "") > current["filed"]:
                by_period[key] = {"val": e["val"], "unit": unit, "end": key[0],
                                  "period_type": key[1],
                                  "months": statements.duration_label(e),
                                  "filed": e.get("filed", "")}
    return by_period


# A second concept may backfill years the winner lacks, but only if the two agree where
# they overlap. Filers switch tags mid-history and the old one keeps reporting the same
# number for a year or two, which is the signal that they mean the same thing.
_AGREEMENT_TOLERANCE = 0.01


def _agrees(series, winner) -> bool:
    """True when two annual series report the same value in every shared year.

    LLY moved R&D from the plain concept to the excluding-acquired one in 2021 and both
    read 6.93bn for that year, so the older series safely extends the newer one back to
    2020. JNJ reports both concurrently and they differ by two orders of magnitude,
    because the plain one holds acquired in-process R&D alone; that fails here and the
    winner is used by itself.
    """
    shared = set(series) & set(winner)
    if not shared:
        return False           # nothing to check it against, so do not trust it
    return all(abs(series[y]["val"] - winner[y]["val"])
               <= abs(winner[y]["val"]) * _AGREEMENT_TOLERANCE for y in shared)


# How far apart two values can sit at a handover and still be the same line. A revenue
# standard changing does not change the size of a company: JNJ reported 76.5bn in 2017
# under the old concept and 81.6bn in 2018 under the new one.
_HANDOVER_RATIO = 2.0
# And how far apart the two period ends can sit. One fiscal year, give or take the weeks
# a 52/53-week filer moves its year end by.
_HANDOVER_MIN_DAYS = 300
_HANDOVER_MAX_DAYS = 430


def _continues(series, winner) -> bool:
    """True when an annual series ends one year before the winner begins, at a like size.

    The agreement test refuses a series with no shared period, which is right for a
    concept measuring something else and wrong for a concept the filer stopped using. ASC
    606 moved revenue from SalesRevenueGoodsNet to RevenueFromContractWithCustomer on a
    date: JNJ tagged the old one to 2017 and the new one from 2018, and the two never
    overlap by construction. Without this its history starts in 2018.

    Two conditions, both needed. The two period ends have to be about a year apart, so an
    unrelated concept that happens to stop early cannot be glued on. And the values at the
    join have to be within a factor, so a line measuring a different quantity is refused
    even where its dates line up.
    """
    if not series or not winner or set(series) & set(winner):
        return False
    last, first = max(series), min(winner)
    try:
        gap = (dt.date.fromisoformat(first[0]) - dt.date.fromisoformat(last[0])).days
    except (ValueError, TypeError, IndexError):
        return False
    if not _HANDOVER_MIN_DAYS <= gap <= _HANDOVER_MAX_DAYS:
        return False
    old_value, new_value = abs(series[last]["val"]), abs(winner[first]["val"])
    if not old_value or not new_value:
        return False
    return max(old_value, new_value) / min(old_value, new_value) <= _HANDOVER_RATIO


def pick_kind_series(facts: dict, candidates, kind: str):
    """Build one period kind's series from the highest-priority concept that reaches
    the latest period, extended backwards by any candidate that agrees with it.

    Returns (unit, {period_key: entry}); (None, {}) when no candidate has data.

    Selection runs per kind rather than across all of them at once. A filer can tag its
    quarters under a newer concept than its years, and judging "reaches the latest
    period" over the pooled set would let the quarterly concept win and take the annual
    series down with it, since the two share no period to be checked for agreement.
    """
    per_candidate = []
    for taxonomy, name in candidates:
        concept = _concept(facts, taxonomy, name)
        if not concept:
            continue
        by_period = _entries_by_period(concept, kind)
        if by_period:
            per_candidate.append((name, by_period))
    if not per_candidate:
        return None, {}
    latest = max(k for _, by in per_candidate for k in by)
    name, chosen = next(((n, by) for n, by in per_candidate if latest in by),
                        per_candidate[0])

    merged = {k: dict(v, concept=name) for k, v in chosen.items()}
    for other_name, by_period in per_candidate:
        if by_period is chosen:
            continue
        extends = (_agrees(by_period, chosen)
                   or (kind == statements.FY and _continues(by_period, chosen)))
        if not extends:
            continue
        for key, entry in by_period.items():
            merged.setdefault(key, dict(entry, concept=other_name))  # winner keeps ties

    return chosen[max(chosen)]["unit"], merged


# Concepts a filer tags acquired in-process R&D under, the part the excluding concept
# leaves out and the plain concept keeps in.
_IPRD_CONCEPTS = ("ResearchAndDevelopmentInProcess",
                  "ResearchAndDevelopmentAssetAcquiredOtherThanThroughBusinessCombinationWrittenOff")


def backfill_rd_less_iprd(facts: dict, periods: dict) -> dict:
    """Years before a filer's excluding-acquired R&D series begins, read as its plain R&D
    less the acquired in-process R&D it tags for the same year.

    Vertex moved to the excluding concept in 2020, and the plain one includes acquired
    in-process R&D, so the two disagree and the agreement test refuses the older years.
    Its history on file started in 2020, and its launch record was measured on five years
    of R&D. But the difference is exactly what it tags as acquired in-process R&D:
    $1,829.5mm less $184.6mm is the excluding concept's $1,644.9mm for 2020, and 2021
    reconciles the same way. Where that holds in every year all three are tagged, the
    earlier years are the plain figure less the tagged in-process amount.

    A year is filled only where both are tagged, a zero included. The fill is refused
    outright if any year with all three tagged fails to reconcile. Gilead's 2018 plain
    figure sits $1,098mm above its excluding one against a tagged in-process nil, so its
    older years stay off. Returns the new entries, keyed like ``periods``.
    """
    us = facts.get("us-gaap") or {}
    fy = statements.FY
    winner = {statements.fiscal_year_of(end): e for (end, kind), e in periods.items()
              if kind == fy and e.get("concept") == "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"}
    if not winner or "ResearchAndDevelopmentExpense" not in us:
        return {}
    plain = {statements.fiscal_year_of(end): e for (end, _), e in
             _entries_by_period(us["ResearchAndDevelopmentExpense"], fy).items()}
    iprd: dict[int, float] = {}
    for name in _IPRD_CONCEPTS:
        if name in us:
            for (end, _), e in _entries_by_period(us[name], fy).items():
                iprd.setdefault(statements.fiscal_year_of(end), e["val"])
    shared = set(winner) & set(plain) & set(iprd)
    if not shared:
        return {}
    for year in shared:
        expected = winner[year]["val"]
        if abs(plain[year]["val"] - iprd[year] - expected) > abs(expected) * _AGREEMENT_TOLERANCE:
            return {}
    first = min(winner)
    out = {}
    for year, e in plain.items():
        if year >= first or year not in iprd:
            continue
        out[(e["end"], fy)] = dict(e, val=e["val"] - iprd[year],
                                   concept="ResearchAndDevelopmentExpense less in-process R&D")
    return out


def rd_less_expensed_iprd(facts: dict, periods: dict) -> dict:
    """The R&D line with the acquired in-process R&D inside it taken out, for every fiscal
    year and for each year-to-date span whose in-process amount the filer tags, keyed like
    ``periods``.

    Launch productivity divides the revenue R&D bought by the R&D that bought it, and an
    asset purchase expensed as in-process R&D is capital allocation, not research: the
    cost charge already treats deal payments that way. Merck expenses them inside R&D,
    $11.4bn of its $30.5bn in 2023, so its research read a third larger than it was, while
    AbbVie, Pfizer and Lilly present them on a line of their own and report R&D without.

    Only a period the R&D line took from the plain concept is netted, by the in-process
    amount tagged for that period. The excluding concept and the backfilled fill already
    leave it out. A filer whose plain and excluding figures agree in a period it tags
    in-process R&D is presenting that R&D elsewhere, so nothing of it is netted: Lilly's
    2021 plain and excluding R&D are both $6,931mm against $970mm tagged.

    The year-to-date spans are what the research budget's trailing twelve months is built
    from (cost_structure.trailing), and a deal closed after the last full year lands in
    them alone: Merck's Cidara and Terns charges put $13,811mm into its first half of 2026,
    tagged for the half under the written-off concept, inside R&D of $22,333mm. A span is
    netted by the amount tagged for that same span, never by quarters added up or a year
    shared out. A span on the plain concept that the filer tags no in-process amount for,
    not even a nil, is left out rather than copied: whether a deal sits inside it is not
    known, and a trailing figure built from it would net the year it is set against and
    not the span. Merck tags the nil comparatives as well (the first half of 2025 at nil
    beside the $13,811mm), so its spans are all there.
    """
    us = facts.get("us-gaap") or {}
    fy = statements.FY
    iprd: dict[int, float] = {}
    for name in _IPRD_CONCEPTS:
        if name in us:
            for (end, _), e in _entries_by_period(us[name], fy).items():
                if e["val"]:
                    iprd.setdefault(statements.fiscal_year_of(end), e["val"])
    annual = {key: e for key, e in periods.items() if key[1] == fy}
    excluding = "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"
    elsewhere = False
    if iprd and excluding in us and "ResearchAndDevelopmentExpense" in us:
        plain = {statements.fiscal_year_of(end): e["val"] for (end, _), e in
                 _entries_by_period(us["ResearchAndDevelopmentExpense"], fy).items()}
        excl = {statements.fiscal_year_of(end): e["val"] for (end, _), e in
                _entries_by_period(us[excluding], fy).items()}
        for year in set(plain) & set(excl) & set(iprd):
            if abs(plain[year] - excl[year]) <= abs(excl[year]) * _AGREEMENT_TOLERANCE:
                iprd = {}
                elsewhere = True
                break
    out = {}
    for key, e in annual.items():
        year = statements.fiscal_year_of(e["end"])
        amount = iprd.get(year)
        if e.get("concept") == "ResearchAndDevelopmentExpense" and amount and 0 < amount < e["val"]:
            out[key] = dict(e, val=e["val"] - amount,
                            concept="ResearchAndDevelopmentExpense less expensed in-process R&D")
        else:
            out[key] = dict(e)
    out.update(_ytd_less_expensed_iprd(us, periods, elsewhere=elsewhere))
    return out


def _ytd_less_expensed_iprd(us: dict, periods: dict, *, elsewhere: bool) -> dict:
    """The year-to-date spans of rd_less_expensed_iprd, keyed like ``periods``.

    ``tagged`` holds the in-process amount for each span any of the concepts is tagged at,
    a nil included, the first concept with an amount winning as it does for years. A span
    is copied as filed where nothing of the in-process R&D is inside the figure (the line
    took another concept, or the filer presents in-process R&D elsewhere, by the years'
    test or the spans' own), netted where the filer tags an amount inside it, and left out
    where the filer tags nothing for it."""
    ytd = statements.YTD
    spans = {key: e for key, e in periods.items() if key[1] == ytd}
    if not spans:
        return {}
    tagged: dict = {}
    for name in _IPRD_CONCEPTS:
        if name in us:
            for key, e in _entries_by_period(us[name], ytd).items():
                if not tagged.get(key):
                    tagged[key] = e["val"]
    plain_name = "ResearchAndDevelopmentExpense"
    excluding = "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"
    if not elsewhere and excluding in us and plain_name in us:
        plain = {k: e["val"] for k, e in _entries_by_period(us[plain_name], ytd).items()}
        excl = {k: e["val"] for k, e in _entries_by_period(us[excluding], ytd).items()}
        elsewhere = any(abs(plain[k] - excl[k]) <= abs(excl[k]) * _AGREEMENT_TOLERANCE
                        for k in set(plain) & set(excl) if tagged.get(k))
    out = {}
    for key, e in spans.items():
        if e.get("concept") != plain_name or elsewhere:
            out[key] = dict(e)
            continue
        if key not in tagged:
            continue
        amount = tagged[key]
        if amount and 0 < amount < e["val"]:
            out[key] = dict(e, val=e["val"] - amount,
                            concept="ResearchAndDevelopmentExpense less expensed in-process R&D")
        else:
            out[key] = dict(e)
    return out


# The concepts the SG&A line reads that are general and administrative cost alone.
_GA_ALONE = ("GeneralAndAdministrativeExpense", "AdministrativeExpense")


def sga_from_parts(lines: dict) -> dict:
    """The SG&A line's periods with selling and marketing added where the filer shows it
    apart, keyed like a line's periods.

    A period is the sum of the two where the filer tags both and the SG&A line is either
    absent for it or resolved to general and administrative cost alone, which is all a
    filer with no combined figure gives it to resolve to. A period the combined concept
    carries is left as filed, and so is one with no selling line beside it: a company
    with nothing on sale has general and administrative cost and nothing else.
    """
    sga = (lines.get("SellingGeneralAndAdministrative") or {}).get("periods") or {}
    selling = (lines.get("SellingAndMarketingExpense") or {}).get("periods") or {}
    general = (lines.get("GeneralAndAdministrativeExpense") or {}).get("periods") or {}
    out = dict(sga)
    for key, sold in selling.items():
        admin = general.get(key)
        held = sga.get(key)
        if admin is None or (held is not None and held.get("concept") not in _GA_ALONE):
            continue
        out[key] = dict(admin, val=admin["val"] + sold["val"],
                        concept=f"{sold.get('concept')} + {admin.get('concept')}")
    return out


def pick_annual_series(facts: dict, candidates):
    """The fiscal-year series, keyed by year. Returns (unit, {year: {'val','end'}})."""
    unit, series = pick_kind_series(facts, candidates, statements.FY)
    by_year = {statements.fiscal_year_of(end): {"val": e["val"], "end": e["end"]}
               for (end, _), e in series.items()}
    return unit, by_year


def instant_series(facts: dict, candidates):
    """(unit, {period_key: entry}) for a balance sheet line, at every date tagged."""
    return pick_kind_series(facts, candidates, statements.INSTANT)


def select_instant(facts: dict, candidates, at: str):
    """The value of a balance sheet line on one date, or (None, None)."""
    unit, series = instant_series(facts, candidates)
    entry = series.get((at, statements.INSTANT))
    return (entry["val"], entry["unit"]) if entry else (None, None)


# The current portion of debt, in priority order. Filers move between these by period:
# JNJ tags DebtCurrent at its year ends and ShortTermBorrowings at its quarters. They go
# through the same agreement check as any other line, so a filer that tags two of them
# at once only has them merged when they match where they overlap.
DEBT_CURRENT_CANDIDATES = [("us-gaap", "DebtCurrent"),
                           ("us-gaap", "LongTermDebtCurrent"),
                           ("us-gaap", "ShortTermBorrowings")]

# Drawn facilities, which sit outside a convertible note rather than inside it. These
# are only consulted where the note is the whole of the non-current leg (below): a filer
# that tags LongTermDebtNoncurrent has put its facility in that total already, and most
# of the book tags one of these somewhere as a facility disclosure, so reading them more
# widely than this empties the debt line for Lilly, Pfizer and forty others.
FACILITY_BORROWINGS = [("us-gaap", "LineOfCredit"),
                       ("us-gaap", "LongTermLineOfCredit"),
                       ("us-gaap", "SecuredDebt")]

# Borrowings and finance leases reported as one line. An upper bound on debt rather than
# debt, so it is the last basis the ladder tries and only a filer the others leave stale
# ever reaches it (total_debt_series says which).
LEASE_MIXED_CANDIDATES = [
    ("us-gaap", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"),
    ("us-gaap", "LongTermDebtAndCapitalLeaseObligations"),
]
# The second of those is the non-current amount alone, as the taxonomy defines it. Its
# current portion and the short-term borrowings are lines of their own on the face.
LEASE_MIXED_NONCURRENT = ("us-gaap", "LongTermDebtAndCapitalLeaseObligations")
LEASE_MIXED_CURRENT = ("us-gaap", "LongTermDebtAndCapitalLeaseObligationsCurrent")
SHORT_TERM_BORROWINGS = ("us-gaap", "ShortTermBorrowings")

# What a filer may tag the part of its debt due within a year under, beside a long-term
# line: read only to test whether that line and one of these add up to a total the filer
# also tags (_long_term_tag_made_whole).
CURRENT_DEBT_TAGS = [("us-gaap", "DebtCurrent"),
                     ("us-gaap", "LongTermDebtCurrent"),
                     ("us-gaap", "NotesPayableCurrent"),
                     ("us-gaap", "SecuredDebtCurrent"),
                     ("us-gaap", "ShortTermBorrowings")]
# Totals a filer tags that can confirm such a sum.
CONFIRMING_TOTALS = [("us-gaap", "NotesPayable"), US_COMBINED_DEBT]

# IFRS: the two borrowings lines of a statement of financial position. The current line
# goes by either name, the first being the fuller one where a filer tags both.
IFRS_LONG_TERM_BORROWINGS = [("ifrs-full", "LongtermBorrowings")]
IFRS_CURRENT_BORROWINGS = [
    ("ifrs-full", "CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings"),
    ("ifrs-full", "ShorttermBorrowings")]

# How close two routes to one total have to come before one confirms the other. Tighter
# than the agreement test between two series: a confirmation is what lets a sum of tags
# stand, so it has to be the same figure and not a similar one.
_CONFIRM_TOLERANCE = 0.001


# A convertible note under either of the two names filers give it. Alnylam tags
# ConvertibleDebtNoncurrent; Viking, Revolution Medicines and Moderna tag
# ConvertibleLongTermNotesPayable, and are the three in this book that did at
# 2026-09-30. Read under the first name alone, Viking's $250.7mm of 2.00% notes due 2032
# was no debt line at all and the company lost its value for it.
CONVERTIBLE_NONCURRENT = [("us-gaap", "ConvertibleDebtNoncurrent"),
                          ("us-gaap", "ConvertibleLongTermNotesPayable")]
CONVERTIBLE_CURRENT = [("us-gaap", "ConvertibleDebtCurrent"),
                       ("us-gaap", "ConvertibleNotesPayableCurrent")]


# How long after a filer last tagged a current portion a date without one is still read
# as a gap in its tagging: five quarters, so a filer that tags the portion in its annual
# report alone is never read as having paid it off in the quarters between.
_GAP_DAYS = 460


def _nothing_due(current: dict, key) -> bool:
    """Whether a date the filer tags no current portion on is one with nothing due.

    A filer that tagged a current portion a quarter or a year ago and not on this date
    has a gap in its tagging, not zero short-term debt. Adding zero would understate the
    total and read as a paydown, so the date is left out (the caller skips it).

    A portion last tagged long ago is another matter, and so is one last tagged at nil:
    the line has left the balance sheet. Regeneron tagged $1,500mm of short-term
    borrowings at 2020-06-30 and nothing since, and read as a gap on every later date
    its $1,987mm of notes never resolved; uniQure last tagged a current portion in 2018,
    so its year ends fell to the single long-term tag, $71.9mm of payments due against
    $49.7mm on the face at 2025-12-31. Alnylam tagged its current converts at nil on
    2025-12-31 and left the line out six months later.

    A date before the filer's first current tag stays a gap. Nothing says the line was
    not there under a name this ladder does not read: Amgen's 2010 balance sheets carry
    $2.4bn due within the year that it first tagged a year later.
    """
    earlier = [k for k in current if k[0] < key[0]]
    if not earlier:
        return False
    last = max(earlier)
    if not current[last]["val"]:
        return True
    try:
        days = (dt.date.fromisoformat(key[0]) - dt.date.fromisoformat(last[0])).days
    except (TypeError, ValueError):
        return False
    return days > _GAP_DAYS


def _made_whole(noncurrent: dict, current: dict, name: str) -> dict:
    """A non-current series plus its current portion, at every date both resolve or
    nothing is due within the year (_nothing_due). ``name`` labels an entry that
    carries no concept."""
    out = {}
    for key, entry in noncurrent.items():
        near = current.get(key)
        if near is None and current and not _nothing_due(current, key):
            continue
        out[key] = {"val": entry["val"] + (near["val"] if near else 0),
                    "unit": entry["unit"],
                    "concept": f"{entry.get('concept') or name} + current portion"}
    return out


def _convertible_split(facts: dict) -> dict:
    """Convertible notes, non-current plus the current portion, at every date both or
    the non-current alone resolve."""
    _, noncurrent = instant_series(facts, CONVERTIBLE_NONCURRENT)
    _, current = instant_series(facts, CONVERTIBLE_CURRENT)
    return _made_whole(noncurrent, current, "ConvertibleDebtNoncurrent")


def _same(left: float, right: float) -> bool:
    """Two routes to one figure that land on it (_CONFIRM_TOLERANCE)."""
    return abs(left - right) <= max(abs(left), abs(right)) * _CONFIRM_TOLERANCE


def _lease_mixed(facts: dict) -> tuple:
    """(unit, series) for borrowings and finance leases reported as one line, whole.

    The concept including current maturities is whole as tagged. The plain concept is
    the non-current amount, and AbbVie tags its face with it and with nothing the other
    bases read: taken for the total, its debt stood at $72,230mm at 2026-09-30 against
    $80,903mm on the face, short by the $8,673mm current portion. So the plain concept
    takes its own current portion, on the rule the long-term split follows. One of the
    two then carries the series, the fuller concept first, as any line's candidates do.

    Short-term borrowings (commercial paper, a loan under a year) are outside both by
    definition and a face line of their own, so they are added on every date the filer
    tags them: AbbVie's were $2,499mm at 2025-12-31 and nil nine months later.
    """
    unit, including = instant_series(facts, LEASE_MIXED_CANDIDATES[:1])
    plain_unit, noncurrent = instant_series(facts, [LEASE_MIXED_NONCURRENT])
    _, portion = instant_series(facts, [LEASE_MIXED_CURRENT])
    whole = _made_whole(noncurrent, portion, LEASE_MIXED_NONCURRENT[1])
    if not including and not whole:
        return None, {}
    latest = max(list(including) + list(whole))
    chosen, other = (including, whole) if latest in including else (whole, including)
    series = dict(chosen)
    if _agrees(other, chosen):
        for key, entry in other.items():
            series.setdefault(key, entry)
    _, short = instant_series(facts, [SHORT_TERM_BORROWINGS])
    for key, entry in list(series.items()):
        extra = short.get(key)
        if extra and extra["val"]:
            series[key] = dict(entry, val=entry["val"] + extra["val"],
                               concept=f"{entry.get('concept')} + short-term borrowings")
    return unit or plain_unit, series


def _long_term_tag_made_whole(facts: dict, single: dict) -> dict:
    """The single long-term tag, with the part due within a year added on the dates the
    filer's own total shows the tag leaves it out.

    us-gaap LongTermDebt is long-term debt whole, current maturities included, and that
    is how this basis has always read it. Biogen tags its non-current face line with it
    ("Notes payable and term loan") and the current portion of its term loan as
    SecuredDebtCurrent, so the basis read $7,292.0mm at 2026-09-30 against $7,692.0mm
    on the face. The tag cannot say which use a filer makes of it. A total the filer
    also tags can: Biogen's NotesPayable is $7,692.0mm that day, the long-term tag plus
    the $400.0mm. So a current tag is added only on a date where the two add up to such
    a total, and every other date and filer reads as before.
    """
    currents = [instant_series(facts, [tag])[1] for tag in CURRENT_DEBT_TAGS]
    totals = [instant_series(facts, [tag])[1] for tag in CONFIRMING_TOTALS]
    out = {}
    for key, entry in single.items():
        out[key] = entry
        for total in totals:
            whole = total.get(key)
            if whole is None or whole["val"] <= entry["val"]:
                continue
            part = next((series[key] for series in currents if key in series
                         and series[key]["val"] > 0
                         and _same(entry["val"] + series[key]["val"], whole["val"])), None)
            if part is not None:
                out[key] = dict(entry, val=entry["val"] + part["val"],
                                concept=f"{entry.get('concept') or 'LongTermDebt'}"
                                        f" + {part.get('concept')}")
                break
    return out


def _ifrs_borrowings(facts: dict) -> tuple:
    """(unit, series) for the ifrs-full Borrowings tag, or nothing where the filer uses
    it for its net debt.

    GSK does: the tag reads £14,453mm at 2025-12-31, the figure it also tags as NetDebt
    and reports as its net debt, against £17,720mm of borrowings on its statement of
    financial position. Netting that against cash took GSK's cash off twice. A filer
    whose two tags are one figure on every date they share means net debt by it.
    """
    unit, borrowings = instant_series(facts, [IFRS_BORROWINGS])
    _, net_debt = instant_series(facts, [("ifrs-full", "NetDebt")])
    shared = set(borrowings) & set(net_debt)
    if shared and all(_same(borrowings[key]["val"], net_debt[key]["val"])
                      for key in shared):
        return None, {}
    return unit, borrowings


def _ifrs_parts_confirmed(facts: dict, borrowings: dict) -> dict:
    """Borrowings plus the short-term borrowings and commercial paper tagged beside it,
    on every date the face's own financial debt lines confirm the sum.

    Novartis tags no long-term borrowings line. Its Borrowings is its long-term
    financial debt with the current portion, $28,729mm at 2025-12-31; its commercial
    paper ($4,045mm) and other short-term debt ($682mm) are tags beside it. Its face
    carries "Financial debts" ($27,935mm) and "Financial debts and derivative financial
    instruments" ($5,602mm, $81mm of it derivatives) under the taxonomy's other
    financial liabilities. Both routes come to $33,456mm, and agree in 2023 and 2024.

    Neither is read without the other. Those face tags hold something else for another
    filer (GSK's held contingent consideration), and another filer's Borrowings is
    already its total, so the sum stands only on a date where the two routes agree.
    """
    def series(name):
        return instant_series(facts, [("ifrs-full", name)])[1]

    short, paper = series("ShorttermBorrowings"), series("CommercialPapersIssued")
    face_long = series("OtherNoncurrentFinancialLiabilities")
    face_current = series("OtherCurrentFinancialLiabilities")
    derivatives = series("DerivativeFinancialLiabilities")
    out = {}
    for key, entry in borrowings.items():
        beside = sum(part[key]["val"] for part in (short, paper) if key in part)
        if not beside or key not in face_long or key not in face_current:
            continue
        face = (face_long[key]["val"] + face_current[key]["val"]
                - (derivatives[key]["val"] if key in derivatives else 0))
        if _same(entry["val"] + beside, face):
            out[key] = dict(entry, val=entry["val"] + beside,
                            concept="Borrowings + short-term borrowings and commercial paper")
    return out


def total_debt_series(facts: dict) -> dict[str, dict]:
    """Total debt at every date it resolves, as {end: {'val','unit','concept'}}.

    Three bases, in order: long-term non-current plus the current portion, the single
    combined tag, then the single long-term tag. The basis reaching the latest date
    wins the whole series and the others only fill dates it lacks, and then only where
    they agree with it. Resolving each date independently instead reads as a debt
    move that is really a tag change: Lilly tags the combined amount at year ends only,
    which put a 1.6bn step into every fourth quarter of an otherwise clean series.

    The two bases do reconcile for Lilly, exactly, once DebtCurrent is in the ladder:
    40.868 non-current plus 1.635 current is the 42.503 the combined tag reports.

    Every basis is the whole of what the filer owes or it is not a basis (audit BS-1,
    2026-12-27). A non-current line takes its current portion: the long-term split
    always did, and the lease-mixed concept and the single long-term tag do now
    (_lease_mixed, _long_term_tag_made_whole), where AbbVie's debt read $8.7bn short and
    Biogen's $0.4bn. An IFRS filer is read from the two borrowings lines of its statement
    of financial position ahead of the Borrowings tag, which is a note's figure and has
    meant net debt (GSK), borrowings with lease liabilities (AstraZeneca) and long-term
    debt alone (Novartis). Leases are in the total only where the filer's own borrowings
    lines hold them.
    """
    _, noncurrent = instant_series(facts, [("us-gaap", "LongTermDebtNoncurrent")])
    _, current = instant_series(facts, DEBT_CURRENT_CANDIDATES)
    combined_unit, combined = instant_series(facts, [US_COMBINED_DEBT])
    single_unit, single = instant_series(facts, [("us-gaap", "LongTermDebt")])
    single = _long_term_tag_made_whole(facts, single)
    split = _made_whole(noncurrent, current, "LongTermDebtNoncurrent")

    _, ifrs_long = instant_series(facts, IFRS_LONG_TERM_BORROWINGS)
    _, ifrs_current = instant_series(facts, IFRS_CURRENT_BORROWINGS)
    ifrs_split = _made_whole(ifrs_long, ifrs_current, "LongtermBorrowings")
    borrowings_unit, borrowings = _ifrs_borrowings(facts)
    ifrs_parts = _ifrs_parts_confirmed(facts, borrowings)

    # Convertible notes, last. A company whose only borrowing is a convertible tags the
    # note and nothing else, which reads the same as no debt: Alnylam's $1.01bn of
    # converts was missing from a book that showed its $3.6bn of cash, and the sum of
    # the parts stopped at the enterprise value for want of the other half.
    #
    # It is a basis of its own rather than another candidate beside LongTermDebtNoncurrent
    # because a candidate reaching a later date wins the whole series: as a candidate it
    # moved Regeneron's debt from $1.99bn at 2025-12-31 to nil at 2019-12-31 and lost
    # Revolution Medicines' altogether. Last in the order, it is reached only by filers
    # the three bases above leave empty.
    conv = _convertible_split(facts)
    # A filer can stop tagging the three concepts above and keep filing its debt under
    # the lease-mixed one. Lantheus did after 2022: it owes $571.7mm of 2.625% converts
    # at 2026-09-30 and its debt line read $558.1mm at 2022-12-31, 45 months stale, so
    # the sum stopped at enterprise value for "no debt line filed near the balance
    # sheet" however many of its products were modelled.
    #
    # The concept covers finance leases as well as borrowings, which is why it is last:
    # it is an upper bound on debt, not debt. Operating leases, the large ones for this
    # universe, are a different concept and are not in it, and the finance-lease part is
    # what makes this approximate. Lantheus was the whole of its reach in this book: of
    # the ten companies carrying a debt line stale by nine months or more, nine do not
    # tag it at all and the tenth, Century Therapeutics, last tagged it in 2023. AbbVie
    # reaches it too, with nothing else tagged at its quarter ends (_lease_mixed).
    lease_unit, lease_mixed = _lease_mixed(facts)
    bases = [(b, u) for b, u in ((split, None),
                                 (combined, combined_unit),
                                 (ifrs_split, None),
                                 (ifrs_parts, None),
                                 (borrowings, borrowings_unit),
                                 (single, single_unit),
                                 (conv, None),
                                 (lease_mixed, lease_unit)) if b]
    if not bases:
        return {}
    latest = max(k for b, _ in bases for k in b)
    chosen, chosen_unit = next(((b, u) for b, u in bases if latest in b), bases[0])

    merged = dict(chosen)
    for base, _ in bases:
        if base is chosen or not _agrees(base, chosen):
            continue
        for key, entry in base.items():
            merged.setdefault(key, entry)

    # Where a convertible note is the whole of the non-current leg, a drawn facility on
    # the same date is a second instrument the ladder cannot add to it, and none of the
    # bases is a sum across instruments. Reporting the note alone would read as net cash
    # the company does not have, so the date is dropped instead: Arrowhead tags
    # $682.7mm of converts and a $181.4mm drawn line at 2026-06-30, and $682.7mm is not
    # its debt. A filer tagging LongTermDebtNoncurrent has its facility in that total
    # already, so this never reaches one.
    # The convertible basis is a single instrument, so anything else the filer owes on
    # the same date sits outside it and no basis here sums across instruments. Reporting
    # the note alone would read as net cash the company does not have, so a filer with
    # both resolves to nothing and says so: Arrowhead tags $682.7mm of converts and a
    # $181.4mm drawn line at 2026-06-30, and $682.7mm is not its debt.
    if conv and chosen is conv:
        # A drawn facility is a live second instrument, and the note alone is not the
        # filer's debt on any date: dropping only the dates the facility is tagged on
        # left Arrowhead resolving to $681.9mm from the quarter before, which the sum
        # would have read against a balance sheet where it owed half as much again.
        _, facilities = instant_series(facts, FACILITY_BORROWINGS)
        if facilities:
            return {}
        # A long-term tag is not: Alnylam carries one for a 2022 instrument that no
        # longer exists, and it never shares a balance sheet with the converts, so only
        # the dates the two do share are dropped.
        beside = set(noncurrent) | set(combined) | set(single)
        merged = {k: e for k, e in merged.items() if k not in beside}

    return {end: {"val": e["val"], "unit": e.get("unit") or chosen_unit,
                  "concept": e.get("concept", "LongTermDebt")}
            for (end, _), e in merged.items()}


def select_total_debt(facts: dict, fy_end: str):
    """Total debt at one date, as (value, unit); (None, None) when nothing resolves."""
    entry = total_debt_series(facts).get(fy_end)
    return (entry["val"], entry["unit"]) if entry else (None, None)


def latest_shares(facts: dict) -> dict | None:
    concept = _concept(facts, "dei", "EntityCommonStockSharesOutstanding")
    if not concept:
        return None
    best = None
    for entries in (concept.get("units") or {}).values():
        for e in entries:
            end = e.get("end")
            if not end:
                continue
            key = (end, e.get("filed", ""))
            if best is None or key > best[0]:
                best = (key, e["val"], end)
    return {"as_of": best[2], "val": int(best[1])} if best else None


def _trim(periods: dict) -> dict:
    """Keep the most recent N periods of each kind, N per MAX_PERIODS."""
    kept: dict = {}
    for kind, limit in MAX_PERIODS.items():
        of_kind = sorted((k for k in periods if k[1] == kind), reverse=True)[:limit]
        kept.update({k: periods[k] for k in of_kind})
    return kept


def parse_statements(payload: dict) -> dict:
    """Every reported line at every period the filer tags. Pure.

    Lines the filer does not tag are absent from the result, not zero. Lines that exist
    only as arithmetic on other lines (free cash flow, net debt) are not computed here:
    this function returns reported facts and nothing else.
    """
    facts = payload.get("facts") or {}
    lines: dict[str, dict] = {}
    for line in statements.LINES:
        if not line.candidates:
            continue                       # derived, or resolved by its own ladder
        kinds = ((statements.INSTANT,) if line.kind == "instant"
                 else statements.DURATION_TYPES)
        unit, periods = None, {}
        for kind in kinds:
            kind_unit, series = pick_kind_series(facts, line.candidates, kind)
            periods.update(series)
            # The annual series names the unit when there is one, so a line whose
            # quarters are tagged in a different unit cannot rename the column.
            if kind_unit and (unit is None or kind == statements.FY):
                unit = kind_unit
        if line.resign:
            periods = {key: (dict(entry, val=-entry["val"])
                             if entry.get("concept") in line.resign else entry)
                       for key, entry in periods.items()}
        if line.key == "ResearchAndDevelopmentExpense" and periods:
            for key, entry in backfill_rd_less_iprd(facts, periods).items():
                periods.setdefault(key, entry)
        if periods:
            lines[line.key] = {"unit": unit, "periods": _trim(periods)}

    whole = sga_from_parts(lines)
    if whole:
        parts = lines.get("SellingGeneralAndAdministrative") or lines.get(
            "GeneralAndAdministrativeExpense") or {}
        lines["SellingGeneralAndAdministrative"] = {"unit": parts.get("unit"),
                                                    "periods": _trim(whole)}

    rd = lines.get("ResearchAndDevelopmentExpense")
    if rd:
        net = rd_less_expensed_iprd(facts, rd["periods"])
        if net:
            lines["ResearchLessExpensedIprd"] = {"unit": rd["unit"], "periods": net}

    debt = total_debt_series(facts)
    if debt:
        lines["TotalDebt"] = {
            "unit": next((d["unit"] for d in debt.values() if d["unit"]), None),
            "periods": _trim({
                (end, statements.INSTANT): {
                    "val": d["val"], "unit": d["unit"], "end": end,
                    "period_type": statements.INSTANT, "months": None,
                    "concept": d["concept"]}
                for end, d in debt.items()}),
        }

    revenue = lines.get("Revenues", {})
    income = lines.get("NetIncomeLoss", {})
    currency = revenue.get("unit") or income.get("unit")
    fy_ends = sorted(end for key in ("Revenues", "NetIncomeLoss")
                     for (end, kind) in lines.get(key, {}).get("periods", {})
                     if kind == statements.FY)
    return {
        "entity_name": payload.get("entityName"),
        "currency": currency,
        "fy_end": fy_ends[-1] if fy_ends else None,
        "lines": lines,            # {key: {'unit', 'periods': {(end, type): entry}}}
        "shares": latest_shares(facts),
    }


def _annual_from(parsed: dict, key: str) -> dict[int, dict]:
    periods = parsed["lines"].get(key, {}).get("periods", {})
    return {statements.fiscal_year_of(end): {"val": e["val"], "end": e["end"]}
            for (end, kind), e in periods.items() if kind == statements.FY}


def headline(parsed: dict) -> dict:
    """The three headline metrics plus the balance-sheet inputs to EV.

    A projection of parse_statements, kept because comps and the financials snapshot
    read this shape.
    """
    annual = {metric: _annual_from(parsed, metric) for metric in METRIC_CANDIDATES}
    fy_end = parsed["fy_end"]

    def at_fy_end(key):
        entry = parsed["lines"].get(key, {}).get("periods", {}).get(
            (fy_end, statements.INSTANT))
        return entry["val"] if entry else None

    return {
        "entity_name": parsed["entity_name"],
        "currency": parsed["currency"],
        "fy_end": fy_end,
        "annual": annual,          # {metric: {year: {'val','end'}}}
        "shares": parsed["shares"],
        "cash": at_fy_end("CashAndEquivalents") if fy_end else None,
        "total_debt": at_fy_end("TotalDebt") if fy_end else None,
    }


def parse_companyfacts(payload: dict) -> dict:
    return headline(parse_statements(payload))


def _latest(series: dict):
    """Latest {'val'} from an annual series, or None."""
    if not series:
        return None
    return series[max(series)]["val"]


def _latest_year(series):
    return max(series) if series else None


def financial_rows(parsed: dict) -> list[dict]:
    """``parse_statements`` output as rows for the ``financials`` table, less the source.

    One conversion for every fetcher that parses company facts, so a line stored from
    EDGAR and the same line stored from an ESEF filing cannot differ in shape.
    """
    rows: list[dict] = []
    for key, line in parsed["lines"].items():
        for (end, period_type), entry in line["periods"].items():
            rows.append(
                {
                    "metric": key,
                    "value": entry["val"],
                    # The tagged unit, not the reporting currency: EPS is USD/shares
                    # and share counts are shares, and calling either of those USD
                    # would put a currency symbol on a number that has none.
                    "unit": entry.get("unit") or line["unit"],
                    "period_end": end,
                    "period_type": period_type,
                    "fiscal_year": statements.fiscal_year_of(end),
                    # The months covered is a fact about the filing. Which fiscal
                    # quarter that makes it depends on the filer's year end, so the
                    # API works that out where the whole series is in hand.
                    "fiscal_period": entry.get("months"),
                }
            )
    shares = parsed["shares"]
    if shares:
        rows.append(
            {
                "metric": "SharesOutstanding",
                "value": shares["val"],
                "unit": "shares",
                "period_end": shares["as_of"],
                "period_type": "instant",
                "fiscal_year": statements.fiscal_year_of(shares["as_of"]),
                "fiscal_period": None,
            }
        )
    return rows
