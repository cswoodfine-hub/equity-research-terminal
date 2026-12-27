"""Quarterly product revenue read out of the table in an 8-K earnings exhibit.

The SEC data sets tag one figure a year, and they tag it from the 10-K, so a product's
revenue is between two and fourteen months old at any moment and a product acquired
mid-year has no figure at all until the following February. Biogen bought Apellis in May
2026; Empaveli and Syfovre were not in the FY2025 data sets and will not be tagged until
the FY2026 10-K. The 8-K filed on 2026-07-29 states 30.4m and 97.4m for the June quarter,
in a table this repository already downloads and stores.

The table itself is read by ``revenue_mdna.parse``, unchanged. Nothing here re-implements
the column arithmetic; a press release prints the same shape of table as the MD&A and the
existing reader handles it. What is new is the period, and the period is the whole risk.

An exhibit prints several tables. Biogen's prints six months before three months, so the
first period heading in the document describes a table further down the page: attribute by
document order and half-year revenue is filed as a quarter, silently, forever. So a figure
is bound to the heading that precedes the table it was read from, the text is cut to that
one table before it is parsed, and a table with no heading above it is skipped. Four of
the seven filers checked print no heading this can read, and they produce nothing rather
than a guess.

A year to date is never stored as a quarter. Novartis heads its cumulative table "Nine
months to September 30 / 9M 2026", which no pattern read, so the "Q3 2026" heading above
it took the nine months: Pluvicto's third quarter was stored at 1,967, its nine months,
against 674, and Leqvio, Scemblix and Ilaris the same (2026-10-29, found 2026-12-26).
The cumulative labels now head their own tables, and a nine-month figure is turned into
its quarter by taking off the half the book already holds. The same arithmetic proves a
quarter: where the quarter read plus the quarters before it is the year to date the same
release prints, a figure this reader stored from that release and that the arithmetic
contradicts is corrected (``extract``).
"""

from __future__ import annotations

import datetime as dt
import re

import revenue_mdna

SOURCE = "earnings_exhibit"

# A 6-K body shorter than this is a notice, not a results release.
RESULTS_BODY_MIN_CHARS = 40000

# How far back the results releases a run reads reach, beside the newest eight exhibits.
# The eight are whatever the company filed last: Johnson & Johnson's three press releases
# of July and December pushed its first and second quarter releases out of them, so a
# reader that learned to read its table could reach only the third quarter, and four
# quarters back to back, which the quarterly re-base waits for, never came. Five quarters
# is the trailing year and the release before it.
RESULTS_LOOKBACK_DAYS = 460

# The heading a filer prints above a period's columns. Two shapes cover the filers that
# state one at all: the sentence form every US filer uses, and the bare quarter label.
_MONTHS = ("january february march april may june july august september october "
           "november december").split()
_SPAN_WORDS = {"three": 3, "six": 6, "nine": 9, "twelve": 12}

# "For the" is optional, because Gilead heads its columns "Three Months Ended". "ended
# on" is excluded, because that is the prose form and never a column header: Pfizer's
# footnotes say "the three months ended on March 29, 2026".
#
# The year may be separated from the date by the scale statement, which Gilead prints
# between them: "Three Months Ended / March 31, / (in millions, except per share amounts)
# 2026 2025". Only a parenthesis is allowed to intervene, so a stray year further down
# the page is never read as this table's.
#
# Merck stacks its column header one token to a line and puts the scale between the
# span and the date: "Year Ended / $ in millions / Dec. 31, 2025". So "year ended" is a
# twelve month span, an unbracketed scale line may sit before the date, and the month
# may be abbreviated. Its quarterly table does the same with a bare ordinal: "Second
# Quarter / $ in millions / 2026".
#
# A British filer puts the day first. GSK heads its sales tables "year ended 31 December
# 2025" and "three months ended 31 December 2025", and a pattern that knew only the
# American order read neither, so its full-year table had no heading of its own and its
# quarter was filed under whatever heading stood nearest above.
#
# AbbVie heads its quarter "Quarter Ended September 30, 2026" over "Key Product Revenues",
# and its year to date "Nine Months Ended September 30, 2026". The quarter's heading was
# not one, so its rows went unread (2026-10-30): a quarter ended on a day is the three
# months to it.
_SPAN = re.compile(
    r"(?:for\s+the\s+)?(?:(?P<months>three|six|nine|twelve)\s+months?|(?P<year_span>year)"
    r"|(?P<quarter_span>quarter))"
    r"\s+ended\s+(?!on\b)"
    r"(?:\$?\s*in\s+(?:millions|thousands|billions)\s*)?"
    r"(?:(?P<day_first>\d{1,2})\s+(?P<month_after>[a-z]+)\.?,?\s*(?P<year_after>\d{4})"
    r"|(?P<month>[a-z]+)\.?\s+(?P<day>\d{1,2}),?\s*(?:\([^)]{0,60}\))?\s*(?P<year>\d{4})?)",
    re.I)
# "Second Quarter 2026", "Second-Quarter 2026", "Q2 2026" and "Q2 FY2026". Pfizer heads
# its revenue table "FIRST-QUARTER 2026 and 2025 - (UNAUDITED)".
_QUARTER = re.compile(
    r"\b(?:(first|second|third|fourth)[-\s]+quarter|q([1-4]))"
    r"(?:\s*\$?\s*in\s+(?:millions|thousands|billions))?"
    r"\s+(?:fy\s?)?(\d{4})\b",
    re.I)

# A table these readers must not touch, whatever heading sits above it. Merck's Table 3,
# "Franchise / Key Product Sales", prints every quarter of two years plus the year-to-
# date and full-year columns on one row: "Keytruda 7,906 7,904 15,810 7,205 7,956
# 15,161 8,142 8,337 31,641". read_row proves a total by its arithmetic, and here the
# arithmetic holds three times over, so it returned 15,161 for a heading that said Q2
# and 31,641 for one that said Q4. A half year and a full year were stored as quarters.
# Reading that grid means mapping figures to column headers, which nothing here does;
# until something does, the grid fences a heading's reach the way an unreadable header
# line does. A YTD column is the same shape by any filer.
_UNREADABLE_TABLE = re.compile(
    r"franchise\s*/\s*key\s+product\s+sales|^\s*(?:[a-z]+\s+)?ytd\s*$", re.I | re.M)

# "SIX MONTHS 2026 and 2025 - (UNAUDITED)" is how Pfizer heads its year-to-date table,
# and it says neither "ended" nor a month. Anchored to the start of a line, because the
# same words appear in prose that is not a heading: "Results for the second quarter and
# first six months of 2026 and 2025 are summarized below" is 94 characters, short enough
# to pass for a header line, and it sits above the quarterly table rather than the
# year-to-date one. A span with no closing date takes the calendar year's, exactly as the
# bare quarter label above already does.
_SPAN_YEARS = re.compile(
    r"^[ \t]*(three|six|nine|twelve)\s+months?\s+(\d{4})\b", re.I | re.M)

# A line naming a period that no pattern above turns into one. Bristol Myers heads both
# its product tables with a column header this module cannot read: "($ amounts in
# millions) Year Ended December 31, 2025 % Change from Year Ended December 31, 2024 %
# Change from Year Ended December 31, 2024 Ex-F/X**" is 190 characters, too long to be a
# heading line, and states a year rather than a span of months. The quarterly table's
# header is the same shape. So neither table has a heading, and the module's rule is that
# such a table is skipped rather than guessed at. Without this the nearest heading eight
# thousand characters above reaches down and claims it, and Eliquis's full year of 14,443
# is stored as a quarter.
#
# "ended on" is excluded here for the same reason it is excluded above: that is the prose
# form, and Pfizer's footnote about its international subsidiaries is not a column header
# whose table should be skipped.
_PERIOD_PHRASE = re.compile(
    r"\b(?:year|quarter|(?:three|six|nine|twelve)\s+months?)\s+ended\s+(?!on\b)", re.I)

# A half-year or a bare year on a line of its own: a period label this module has no
# reader for, whose presence just before a quarter label says the quarter is not the
# first column.
# AstraZeneca's third-quarter table heads its first block "9M 2026": nine months, which
# the half-year pattern alone let through, so every Q3 2026 product row was its nine-month
# sum (Tezspire 1,123 for a quarter of 429) and the run-rate floor annualised it threefold
# (2026-12-11). Any cumulative abbreviation counts: 3M, 6M, 9M, 12M, H1, H2, FY.
_LONGER_PERIOD_BEFORE = re.compile(
    r"(?im)^[ \t\u200b]*(?:(?:H[12]|[369]M|12M|YTD)\s+(?:FY)?\s*(?:19|20)\d\d|(?:FY\s*)?(?:19|20)\d\d)[ \t\u200b]*$")

# A cumulative label on a line of its own: "9M 2026", "H1 2026", "FY 2025". Novartis heads
# each of its tables with one ("Third quarter / Q3 2026" over the quarter, "Nine months to
# September 30 / 9M 2026" over the year to date), and only the quarter's was read. So the
# nine-month table had no heading and the quarter's heading above it reached down and took
# it: Xolair's nine months of 1,061 read as its third quarter against 331, and the half
# year's Promacta of 363 as its second quarter against 179. The label must be the whole
# line: the same labels run along a header row ("cc 9M 2026") beside the quarter's that
# heads it, and "FY 2026 guidance" is an outlook, not a column. A calendar year, as the
# bare quarter label already assumes. Where a quarter's label follows it in one header,
# AstraZeneca's "9M 2026 ... Q3 2026", it is the grid below and is read as main reads it.
_CUMULATIVE = re.compile(
    r"(?im)^[ \t\u200b]*(?P<label>H1|3M|6M|9M|12M|FY)[ \t]*(?P<year>(?:19|20)\d\d)"
    r"[ \t\u200b]*$")
_CUMULATIVE_MONTHS = {"H1": 6, "3M": 3, "6M": 6, "9M": 9, "12M": 12, "FY": 12}

# A bare label on a line of its own with the year row a line or two below it, a change
# column's title between them. Johnson & Johnson heads every page of its sales schedule
# "THIRD QUARTER / % Change / 2026 2025 Reported Operational (1)" and the nine months the
# same way, and with "% Change" between the label and the years neither the quarter nor
# the span pattern reached the year, so none of its product tables had a heading and no
# J&J product had a quarter on file (audit FR-1, 2026-12-27). The lines between are
# short and carry no figure; with none between, the patterns above read it already.
_STACKED_QUARTER = re.compile(
    r"(?im)^[ \t]*(first|second|third|fourth)[ \t]+quarter[ \t]*\n"
    r"(?:[^\n\d]{1,40}\n){1,2}[ \t]*((?:19|20)\d\d)[ \t]+(?:19|20)\d\d\b")
_STACKED_SPAN = re.compile(
    r"(?im)^[ \t]*(three|six|nine|twelve)[ \t]+months[ \t]*\n"
    r"(?:[^\n\d]{1,40}\n){1,2}[ \t]*((?:19|20)\d\d)[ \t]+(?:19|20)\d\d\b")

# A column header sits on a short line. A sentence that happens to name a period does not,
# and Pfizer's exhibit carries several: a 418 character footnote explaining that its
# international subsidiaries close a month early was being read as a table heading, and
# the table it then governed was somebody else's.
HEADING_MAX_LINE = 120

_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4}

# How far below the heading the table runs. Long enough for the biggest product table
# seen (Pfizer's), short enough that the next period's table is never inside it.
TABLE_WINDOW = 9000

# How far above the heading the body starts. A filer prints the table's title and its
# scale statement above the period heading, not below it, and the reader anchors on both:
# Biogen's "PRODUCT REVENUE & TOTAL REVENUE / (unaudited, in millions)" sits immediately
# before "For the Three Months Ended". Cutting at the heading threw away the two lines
# that say what the table is and what the numbers are counted in.
LEAD_IN = 420


# The label a year to date through September is read under. It is never stored: nine
# months is neither a quarter nor a year, and every use of the table wants one of those.
# ``extract`` turns it into the third quarter (the nine months less the half on file) and
# uses it to prove a third quarter read beside it.
NINE_MONTHS = "9M"


def span_to_period(months: int, end_month: int) -> str | None:
    """The period label for a span of months ending in a given month.

    A twelve month span is the year. A three month span is the quarter it ends in. Six
    months is the half. Nine months to September is the year to date, read as
    ``NINE_MONTHS`` so its quarter can be had from it; nine months ending in any other
    month runs across two calendar years and is not read.
    """
    if months == 12:
        return "FY"
    if months == 9:
        return NINE_MONTHS if end_month == 9 else None
    if months == 6:
        return "H1" if end_month <= 6 else None
    if months == 3:
        return f"Q{(end_month - 1) // 3 + 1}"
    return None


def _month_index(name: str):
    """1..12 for a month written in full or abbreviated, else None. "Dec." and "Sept" are
    both Merck's; three letters settle every month."""
    name = name.lower().rstrip(".")
    for i, full in enumerate(_MONTHS):
        if name == full or (len(name) >= 3 and full.startswith(name[:3])
                            and full.startswith(name)):
            return i + 1
    return None


def _span_head(m, year=None):
    """(period, period_end, fiscal_year) for a span match, or None where it is not one.

    ``year`` is the fallback for a heading that states none of its own, which is what
    happens where several headings share a line and the year row printed beneath them.
    """
    day_first = m.group("day_first")
    end_month = _month_index(m.group("month_after" if day_first else "month"))
    if end_month is None:
        return None
    stated = (m.group("year_after") if day_first else m.group("year")) or year
    if not stated:
        return None                      # a period with no year is not a period
    months = (12 if m.group("year_span") else 3 if m.group("quarter_span")
              else _SPAN_WORDS[m.group("months").lower()])
    period = span_to_period(months, end_month)
    if period is None:
        return None
    try:
        end = dt.date(int(stated), end_month, int(day_first or m.group("day")))
    except ValueError:
        return None
    return period, end.isoformat(), int(stated)


def _quarter_head(m):
    """(period, period_end, fiscal_year) for a bare quarter label.

    A quarter label carries no closing day, so the period end is the quarter's on a
    calendar year. A filer on a broken fiscal year states the span form instead.
    """
    quarter = _ORDINALS.get((m.group(1) or "").lower()) or int(m.group(2))
    year, month = int(m.group(3)), quarter * 3
    end = dt.date(year, month, 30 if month in (6, 9) else 31)
    return f"Q{quarter}", end.isoformat(), year


def _span_years_head(m):
    """(period, period_end, fiscal_year) for a span headed with years and no month."""
    return _calendar_span(_SPAN_WORDS[m.group(1).lower()], int(m.group(2)))


def _stacked_quarter_head(m):
    """(period, period_end, fiscal_year) for a quarter label over its year row."""
    quarter, year = _ORDINALS[m.group(1).lower()], int(m.group(2))
    month = quarter * 3
    return f"Q{quarter}", dt.date(year, month, 30 if month in (6, 9) else 31).isoformat(), year


def _stacked_span_head(m):
    """(period, period_end, fiscal_year) for a span label over its year row."""
    return _calendar_span(_SPAN_WORDS[m.group(1).lower()], int(m.group(2)))


def _cumulative_head(m):
    """(period, period_end, fiscal_year) for a cumulative label: "9M 2026", "H1 2026"."""
    return _calendar_span(_CUMULATIVE_MONTHS[m.group("label").upper()],
                          int(m.group("year")))


def _calendar_span(months: int, year: int):
    """The period of ``months`` from January of ``year``, or None where it is not one."""
    period = span_to_period(months, months)
    if period is None:
        return None
    day = 31 if months in (3, 12) else 30
    return period, dt.date(year, months, day).isoformat(), year


# Every heading shape, each with the reader that turns a match into a period.
_HEADING_READERS = ((_SPAN, _span_head), (_QUARTER, _quarter_head),
                    (_SPAN_YEARS, _span_years_head), (_CUMULATIVE, _cumulative_head),
                    (_STACKED_QUARTER, _stacked_quarter_head),
                    (_STACKED_SPAN, _stacked_span_head))


def read_heading(text: str):
    """The last period heading in ``text``, as (period, period_end, fiscal_year).

    The last one, not the first: the heading that governs a table is the one directly
    above it, and this is called on the text leading up to a table rather than on the
    document. Returns None where no heading can be read, which is the signal to skip.
    """
    best = None
    for pattern, reader in _HEADING_READERS:
        for m in pattern.finditer(text):
            head = reader(m)
            if head and (best is None or m.start() >= best[0]):
                best = (m.start(), *head)
    return best[1:] if best else None


def _on_a_heading_line(text: str, index: int) -> bool:
    """Whether the match at ``index`` sits on a line short enough to be a column header."""
    start = text.rfind("\n", 0, index) + 1
    stop = text.find("\n", index)
    stop = len(text) if stop == -1 else stop
    return stop - start <= HEADING_MAX_LINE


def _line_start(text: str, index: int) -> int:
    """Where the line holding ``index`` begins."""
    return text.rfind("\n", 0, index) + 1


# How far apart two headings can sit and still head one table's columns. Vertex prints
# both on one line with a space between them; BioMarin's wraps, so its "Three Months
# Ended" and "Six Months Ended" are separated by a newline and the date that belongs to
# the first. Two headings over two different tables are separated by the whole of the
# first table, which is never this close.
HEADER_GAP = 80


def _one_per_header(text: str, marks: list) -> list:
    """Collapse a block of headings to the leftmost, which heads the leftmost columns.

    Vertex prints its product table under two headings on one line, "Three Months Ended
    June 30, Six Months Ended June 30,", over the columns 2026 2025 2026 2025. Every
    reader here takes the figures at the front of a row, so the figures they return are
    the quarter's, and the heading describing them is the first of the block rather than
    the last. Binding them to the nearest heading above filed each Vertex quarter as a
    half year: Casgevy's June quarter of 76.4 was stored as six months, when the six
    month column two places to its right reads 119.3.

    Proximity rather than a shared line, because the same header wraps. BioMarin prints

        Three Months Ended
        June 30, Six Months Ended
        June 30,
        2026 2025 % Change 2026 2025 % Change

    which is one header over six columns and two headings on three lines. Keyed on the
    line, the three month heading was invisible and the six month one took the table, so
    VOXZOGO's June quarter of $253mm was filed as a half year against the $472mm printed
    three columns along.

    The rest of the block is dropped rather than parsed, because the columns those
    headings own are not columns these readers can reach. The headings share the year row
    printed beneath them, so one stating no year of its own takes a neighbour's.
    """
    out, consumed, index = [], set(), 0
    while index < len(marks):
        stop = index + 1
        while stop < len(marks) and marks[stop][0] - marks[stop - 1][1] <= HEADER_GAP:
            stop += 1
        group = marks[index:stop]
        year = next((head[2] for _, _, head, _ in reversed(group) if head), None)
        start, _end, head, match = group[0]
        if head is None and match is not None and year is not None:
            head = _span_head(match, year)
        if head:
            out.append((start, head))
            # Every line the block spans, so the members this dropped are not then read
            # as headers nobody could parse. BioMarin's header wraps onto the line that
            # carries its six month heading, and fencing there cut the table off at the
            # heading that had just been chosen for it.
            for mark in group:
                consumed.add(_line_start(text, mark[0]))
                consumed.add(_line_start(text, mark[1]))
        index = stop
    return out, consumed


def _unread_headings(text: str, headed: set) -> list:
    """Line starts that name a period but that no reader here turned into one, sorted.

    These fence a heading's reach. A table sitting under one of them is headed by
    something this module cannot read, and the module skips such a table rather than
    letting a heading further up the page describe it.

    ``headed`` is every line a heading block covers, not only the line of the heading
    kept from it: a block's other members were read and deliberately dropped, and a
    fence on one of those lines would cut a table off from the heading just chosen for
    it.
    """
    out = set()
    for m in _PERIOD_PHRASE.finditer(text):
        line = _line_start(text, m.start())
        if line not in headed:
            out.add(line)
    for m in _UNREADABLE_TABLE.finditer(text):
        out.add(_line_start(text, m.start()))
    # A span headed with years alone and no month that heads nothing. Pfizer heads its
    # third-quarter year-to-date table "NINE MONTHS 2025 and 2024", and until nine months
    # was read as a year to date it yielded no heading, so the quarterly heading above it
    # reached down and took the cumulative column: Eliquis's nine months of 5,941 was
    # stored as its third quarter. Such a line still fences wherever it heads nothing.
    for m in _SPAN_YEARS.finditer(text):
        line = _line_start(text, m.start())
        if line not in headed:
            out.add(line)
    return sorted(out)


def tables(text: str) -> list:
    """Every period heading in the document with the stretch of text it governs.

    Each entry is (period, period_end, fiscal_year, body). Bodies overlap where a filer
    prints two headings close together; each is parsed separately and the reader binds a
    product to whichever heading is nearest above it.
    """
    return [entry[:4] for entry in _table_spans(text)]


def _table_spans(text: str) -> list:
    """``tables``, each entry carrying a fifth item: where its heading starts in the body."""
    marks, cumulative = [], set()
    for pattern, reader in _HEADING_READERS:
        for m in pattern.finditer(text):
            if _on_a_heading_line(text, m.start()):
                marks.append((m.start(), m.end(), reader(m),
                              m if pattern is _SPAN else None))
                if pattern is _CUMULATIVE:
                    cumulative.add(m.start())
    marks.sort(key=lambda mark: mark[0])
    # A quarter label with a longer period standing just before it heads a grid whose
    # rows lead with the longer period. AstraZeneca heads its product table "H1 2026 ...
    # Q2 2026" and GSK's narrative table "2025 / Q4 2025", and under the quarter's heading
    # the first figure on every row is the half or the year. The heading is dropped, and
    # the rows go unread rather than misfiled. The cumulative label that leads the grid
    # goes with it: grouped with a quarter named in prose above it ("Outlook for Q3 2026
    # is unchanged."), it would hand the half-year rows to that quarter.
    # The other order is fine: GSK's "Q2 2026 / Year to date" leads with the quarter.
    grids = [mark[0] for mark in marks
             if mark[3] is None and mark[0] not in cumulative
             and _LONGER_PERIOD_BEFORE.search(text[max(0, mark[0] - HEADER_GAP):mark[0]])]
    led = {mark[0] for mark in marks if mark[0] in cumulative
           and any(0 < grid - mark[1] <= HEADER_GAP for grid in grids)}
    marks = [mark for mark in marks if mark[0] not in grids and mark[0] not in led]
    heads, consumed = _one_per_header(text, marks)
    # The grid's label fences as well as failing to head, or a heading further up the
    # page reaches down and claims the rows instead: AstraZeneca's outlook mentions
    # Q3 2026 twenty lines above its product table, and that is where the half-year
    # figures went once the Q2 label beneath was dropped.
    fences = sorted(set(_unread_headings(text, consumed)) | set(grids))
    out = []
    for i, (start, head) in enumerate(heads):
        stop = heads[i + 1][0] if i + 1 < len(heads) else len(text)
        # A heading owns the text up to the next heading or the next header line that
        # could not be read as one, capped so a document that states one heading and then
        # runs on does not hand a table the whole filing. The lead-in reaches back for the
        # title and scale line printed above it, but never past the previous heading,
        # which belongs to another period.
        stop = min(stop, next((f for f in fences if f > start), stop))
        floor = heads[i - 1][0] if i else 0
        begin = max(floor, start - LEAD_IN)
        body = text[begin: min(stop, start + TABLE_WINDOW)]
        out.append((*head, body, start - begin))
    return out


# --- Table shapes revenue_mdna does not read --------------------------------
#
# It reads a table whose row is one line of product name and figures. Two filers here
# print neither.
#
# Gilead splits a product across a geography block, so the name line carries only the US
# figure and the worldwide total is a bare line of numbers underneath:
#
#     Biktarvy U.S. $ 2,573 $ 2,474
#     Europe 437 375
#     Rest of World 352 301
#     3,361 3,150
#
# Pfizer leads with the worldwide figure and puts the name on its own line whenever a
# footnote marker follows it:
#
#     Eliquis (b)
#     2,166 1,923 13% 8% 1,435 1,299 10% 731 624 17% 4%
#
# Reading either by position alone would be guessing, so neither is trusted on position:
# a figure is kept only when the row's own arithmetic holds. Gilead's legs must sum to
# the total it prints, and Pfizer's United States and international columns must sum to
# the worldwide one. A misread row does not reconcile and is dropped, which is what makes
# it safe to read a table this repository cannot see the column headers of.

# A number. The grouped form must end where the digits do, or a year splits: "2026" read
# as 202 and then 6, and 202 is what Regeneron's Libtayo was stored at for its third
# quarter (below).
_NUMBER = re.compile(
    r"\(?\$?\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?(?!\d)|\d+(?:\.\d+)?)\)?(\s*%)?")
_GEOGRAPHY = re.compile(r"^\s*(u\.?s\.?|united states|europe|rest of world|international)",
                        re.I)
# What may follow a block's label: figures, currency signs, brackets, percent signs and the
# dashes that print a nil. A word is prose. Regeneron writes "Libtayo U.S. net product sales
# increased in the third quarter of 2026" under its revenue table, and the next sentence
# begins with a figure-free word too; read as a block, the year's first three digits were
# both the United States leg and the total, and Libtayo's third quarter was stored at 202
# (2026-10-30) against the 550 its table prints and the 396 of its United States line.
_FIGURES_ONLY = re.compile(r"^[\s\d,.$\u20ac\u00a3()%*\-\u2013\u2014\u2212]*$")
_BRAND = r"[A-Z][A-Za-z0-9\u00ae\u2019'\-/ ]*?"
# A name that leads its own geography block: "Biktarvy U.S. $ 2,573 $ 2,474".
_BLOCK_HEAD = re.compile(rf"^\s*({_BRAND})\s*(?:\(\d\))?\s+(?:U\.S\.|United States)\s",
                         re.I)
# The same, where a footnote pushes the geographies onto the following lines.
_BLOCK_ALONE = re.compile(rf"^\s*({_BRAND})(?:\s*-\s*[A-Za-z ]+)?\s*\(\d\)\s*$")
# A name and its figures on one line, and a name whose figures are on the next.
_ROW_INLINE = re.compile(rf"^\s*({_BRAND})\s+(\d[\d,.].*)$")
_ROW_ALONE = re.compile(rf"^\s*({_BRAND})\s*(?:\([a-z]\))?\s*$")


def _figures(line: str) -> list:
    """The plain numbers on a line. Percentages are not figures and are dropped, which is
    what separates a value column from the change column printed beside it."""
    return [float(m.group(1).replace(",", ""))
            for m in _NUMBER.finditer(line) if not m.group(2)]


def _a_leg(line: str) -> bool:
    """Whether ``line`` is a region of a block: a geography label and figures, no words."""
    label = _GEOGRAPHY.match(line)
    return bool(label) and bool(_FIGURES_ONLY.match(line[label.end():]))


def read_geography_blocks(text: str) -> dict:
    """{brand: total} for a table that splits each product across its regions.

    A block is two regions or more and the total they add to, each a line of figures. One
    region is a sub-line of the product and never the product: a lone United States line
    whose next line happened to carry the same figure was a whole product read off a part.
    """
    lines, out = text.split("\n"), {}
    index = 0
    while index < len(lines):
        head = _BLOCK_HEAD.match(lines[index])
        if head and _FIGURES_ONLY.match(lines[index][head.end():]):
            brand, legs, cursor = head.group(1).strip(), _figures(lines[index])[:1], index + 1
        else:
            alone = _BLOCK_ALONE.match(lines[index])
            if not (alone and index + 1 < len(lines) and _a_leg(lines[index + 1])):
                index += 1
                continue
            brand, legs, cursor = alone.group(1).strip(), [], index + 1
        while cursor < len(lines) and _a_leg(lines[cursor]):
            legs += _figures(lines[cursor])[:1] or [0.0]
            cursor += 1
        # The total is a bare line of figures: the next product's row, or a sentence that
        # opens with a figure, is not this block's total.
        total = (_figures(lines[cursor])[:1]
                 if cursor < len(lines) and _FIGURES_ONLY.match(lines[cursor]) else [])
        # Every leg and the total are printed rounded, so the sum can be out by half a
        # unit per line. Further apart than that is not this shape, and is dropped.
        if (total and len(legs) >= 2
                and abs(sum(legs) - total[0]) <= 0.5 * (len(legs) + 1)):
            out[brand] = total[0]
        index = cursor + 1
    return out


def read_worldwide_rows(text: str) -> dict:
    """{brand: worldwide} for a table whose row leads with the worldwide figure."""
    lines, out = text.split("\n"), {}
    for index, line in enumerate(lines):
        inline = _ROW_INLINE.match(line)
        if inline:
            brand, cells = inline.group(1).strip(), inline.group(2)
        else:
            alone = _ROW_ALONE.match(line)
            if not alone or not alone.group(1).strip() or index + 1 >= len(lines):
                continue
            brand, cells = alone.group(1).strip(), lines[index + 1]
        # The figures _figures reads, each with the unit it is printed to.
        values = [(float(m.group(1).replace(",", "")), revenue_mdna._unit(m.group(1)))
                  for m in _NUMBER.finditer(cells) if not m.group(2)]
        # Worldwide, then the prior year, then the same pair for the United States and
        # for international. Fewer columns than that is a different table.
        if len(values) < 5:
            continue
        (worldwide, w), (united_states, u), (international, i) = (values[0], values[2],
                                                                   values[4])
        # The two legs make the worldwide figure to within their rounding: half a printed
        # unit of each of the three, as revenue_mdna._rounding holds a row's total. Pfizer
        # prints to the unit, so that is the one and a half it always was. Regeneron prints
        # to one decimal, the United States, the rest of the world and the total for this
        # quarter and last: "Lynozyfic $ 18.6 $ 0.4 $ 19.0 $ 0.8 $ — $ 0.8". Read as this
        # shape, 19.0 and 0.8 made the 18.6 in front within one and a half, and the United
        # States column passed for the product (2026-10-30 release). Within 0.15 it does not.
        if abs((united_states + international) - worldwide) <= 0.5 * (w + u + i) + 1e-9:
            out[brand] = worldwide
    return out


# Johnson & Johnson prints each product as its name on a line of its own and three legs
# under it, each leading with the period's figure: the United States, international and
# worldwide.
#
#     DARZALEX
#     US 2,528 2,088 21.1 21.1 -
#     Intl 1,711 1,584 8.0 8.5 (0.5)
#     WW 4,239 3,672 15.4 15.6 (0.2)
#
# The worldwide figure is kept only where the two legs add to it within their rounding,
# which is what makes it safe to read a table whose column header is a page away.
_SEGMENT_LEGS = (re.compile(r"^\s*(?:US|U\.S\.)\s+(.*)$"),
                 re.compile(r"^\s*(?:Intl|International)\s+(.*)$"),
                 re.compile(r"^\s*(?:WW|Worldwide)\s+(.*)$"))
_SEGMENT_NAME = re.compile(r"^\s*([A-Z][A-Za-z0-9\u00ae\u2019'\-/ ]*?)\s*(?:\(\d\))?\s*$")


def read_segment_blocks(text: str) -> dict:
    """{name: worldwide} for a table printing each product's US, international and
    worldwide legs under its name. Names as printed; the caller matches them."""
    lines, out = text.split("\n"), {}
    for index in range(len(lines) - 3):
        name = _SEGMENT_NAME.match(lines[index])
        if not name or not name.group(1).strip():
            continue
        legs = []
        for offset, pattern in enumerate(_SEGMENT_LEGS, start=1):
            leg = pattern.match(lines[index + offset])
            figures = _figures(leg.group(1)) if leg and _FIGURES_ONLY.match(leg.group(1)) else []
            if not figures:
                break
            legs.append(figures[0])
        if len(legs) == 3 and abs(legs[0] + legs[1] - legs[2]) <= 1.5:
            out[name.group(1).strip()] = legs[2]
    return out


def _folded(name: str) -> str:
    """A brand as a table and the book can both print it: case, slashes and spacing
    aside. J&J prints "RYBREVANT / LAZCLUZE" and "SIMPONI / SIMPONI ARIA"."""
    return " ".join(name.replace("/", " ").casefold().split())


def read_table(body: str, brands, company_revenue=None, period: str = None,
               heading_at: int = None) -> dict:
    """The products in one table, whichever of the three shapes it is printed in.

    The shapes are tried in order and the first that yields anything wins. They do not
    overlap: a row read by one is not a row the others recognise, since each is gated on
    arithmetic only its own layout satisfies.

    A nine-month table is also read from its own heading where nothing in it is an anchor
    ``revenue_mdna`` opens a table at. Regeneron prints one title and one scale line,
    "NET PRODUCT SALES ... (In millions)", over a table whose three months run above its
    nine, so the nine months had neither and Libtayo's 1,477.6 was never read. Nine
    months only: the figure is never stored as itself, it settles a quarter
    (``_settle_year_to_date``), so a window opened this way cannot put a figure in the
    book the release's own arithmetic does not agree with.
    """
    found = revenue_mdna.parse(body, brands, company_revenue)
    if not found and period == NINE_MONTHS and heading_at is not None:
        window = re.sub(r"\s+", " ", body[heading_at:heading_at + revenue_mdna.WINDOW])
        found = revenue_mdna._parse_window(window, brands, company_revenue)
        if company_revenue and sum(found.values()) > company_revenue:
            found = {}
    if found:
        return found
    known = set(brands)
    folded = {}
    for brand in brands:
        folded.setdefault(_folded(brand), brand)
    for reader in (read_geography_blocks, read_worldwide_rows, read_segment_blocks):
        # A subtotal row is shaped exactly like a product row, so the brand list is the
        # only thing separating "Total HIV" from a drug. Same guard revenue_mdna applies.
        # The segment table prints its names in capitals, so it is matched on the folded
        # name, and a name the book does not carry ("ONCOLOGY", a franchise) is dropped.
        if reader is read_segment_blocks:
            got = {folded[_folded(name)]: value for name, value in reader(body).items()
                   if _folded(name) in folded}
        else:
            got = {brand: value for brand, value in reader(body).items() if brand in known}
        if got:
            # The table states its own scale. Both filers reading this way print
            # millions, but the statement is read rather than assumed.
            scale = revenue_mdna.scale(body)
            out = {brand: value * scale for brand, value in got.items()}
            # The parts cannot exceed the whole, as revenue_mdna.parse holds its own
            # tables to. Alnylam prints its Q4 2025 product table in thousands with the
            # scale line outside the slice read, so the millions default stored Amvuttra's
            # quarter as $826.6bn. A table that states no scale and only fits the
            # company's revenue in thousands is read in thousands; one that fits at
            # neither is refused rather than half-trusted.
            if company_revenue and sum(out.values()) > company_revenue:
                stated = revenue_mdna._SCALE.search(body or "")
                if not stated and sum(out.values()) / 1e3 <= company_revenue:
                    return {brand: value * 1e3 for brand, value in got.items()}
                return {}
            return out
    return {}


# Novartis groups thousands with a narrow space (U+2005): "Pluvicto 674 564 20 20 1 967".
# Read as two numbers, 1 and 967, the row's arithmetic settled on the nine-month column
# for every product whose quarter is under a thousand, and Pluvicto's 1,967 for nine
# months was filed as its third quarter (674) (2026-12-11).
_THIN_THOUSANDS = re.compile(r"(?<=\d)[\u2005\u2006\u2009\u202f\u00a0](?=\d{3}(?!\d))")
# And it prints a negative change with a narrow space after the minus, "\u2013\u200525", which read
# as 25: Xolair's -25% change was filed as its quarter.
_MINUS_SPACE = re.compile(r"([\u2013\u2212-])[\u2005\u2006\u2009\u202f\u00a0]")
# A footnote marker printed after the name, "Fabhalta 2 237 149 ...", read as the quarter (2 for
# 237). Dropped only where the next figure is at least ten times it, which a marker always is and
# a real small quarter beside its prior year almost never is.
#
# The marker is on the name's own line. Novartis's first-quarter release prints a name on one
# line and its figure on the next, "Kisqali / 1 516", thousands parted by a plain space, and a
# marker read across the line break took the 1 for a footnote: Kisqali's quarter of 1,516 read
# as 516, Kesimpta's 1,164 as 164, Entresto's 1,305 as 305 (found 2026-12-26; the book kept the
# figures read before the rule). A marker ending the name's line is a marker whatever follows,
# since no number breaks across a line. One with its figure beside it on the same line is
# dropped only where the document parts its thousands with a narrow space, because there a
# plain space never joins two groups of one number.
_FOOTNOTE_LINE_END = re.compile(
    r"(?m)^([A-Za-z][^\d\n]*?[A-Za-z)])[ \t]+([1-9])[ \t]*\n[ \t]*(\d[\d,]*)")
_FOOTNOTE_INLINE = re.compile(
    r"(?m)^([A-Za-z][^\d\n]*?[A-Za-z)])[ \t]+([1-9])[ \t]+(\d[\d,]*)")
# Novartis's first- and second-quarter appendices print a table a cell to a line, thousands
# parted by a plain space: "Kesimpta / 1 164 / 899 / 29 / 26". The window read over it also
# holds the commentary beneath ("more than 200,000 patients treated"), so it was taken for a
# table that parts thousands with commas and 1 164 became two figures: Kesimpta's quarter
# read as 1, the figure its third quarter was stored at. A line holding one figure so
# written, with a line holding one figure under it, is a cell of such a table and its
# figure is one number. Gilead's two-column totals, "807 586", sit over the next product's
# row and never over a lone figure.
_LONE_FIGURE = (r"[ \t]*[-\u2013\u2212]?[ \t]*\(?\$?[ \t]*(?:[1-9]\d{0,2} \d{3}|\d[\d,.]*)"
                r"\)?[ \t]*%?[ \t]*")
_SPACED_CELL = re.compile(
    r"(?m)^([ \t]*[-\u2013\u2212]?[ \t]*)([1-9]\d{0,2}) (\d{3})([ \t]*)$"
    rf"(?=\n{_LONE_FIGURE}$)")


def _clean(text: str) -> str:
    """Novartis's typography made readable: narrow-space thousands, minus signs and
    footnote markers (2026-12-11), and plain-space thousands a cell to a line."""
    narrow = bool(_THIN_THOUSANDS.search(text or ""))
    text = _THIN_THOUSANDS.sub(",", text or "")
    text = _SPACED_CELL.sub(r"\1\2,\3\4", text)
    text = _MINUS_SPACE.sub(r"\1", text)
    def drop(m):
        nxt = float(m.group(3).replace(",", ""))
        return f"{m.group(1)} {m.group(3)}" if nxt >= 10 * int(m.group(2)) else m.group(0)
    text = _FOOTNOTE_LINE_END.sub(drop, text)
    return _FOOTNOTE_INLINE.sub(drop, text) if narrow else text


# How a period ranks when a product is stated under several: the quarter first, then the
# half, the nine months and the year, so the shortest period is the one stored.
_RANK = {"FY": 4, NINE_MONTHS: 3, "H1": 2}


def parse(text: str, brands, company_revenue=None) -> dict:
    """{brand: {value, period, period_end, fiscal_year}} for the periods stated.

    A brand found under more than one heading keeps the shortest period, so a product
    printed in both the three month and six month table is stored as the quarter. The
    half-year figure is the quarter plus the one before it and carries nothing the two
    quarters do not. A product stated only for the nine months comes back under
    ``NINE_MONTHS``, which is not a period to store; ``extract`` makes its quarter.
    """
    found = {}
    text = _clean(text)
    for period, period_end, year, body, heading_at in _table_spans(text):
        for brand, value in read_table(body, brands, company_revenue, period,
                                       heading_at).items():
            prior = found.get(brand)
            if prior and _RANK.get(prior["period"], 1) <= _RANK.get(period, 1):
                continue
            found[brand] = {"value": value, "period": period,
                            "period_end": period_end, "fiscal_year": year}
    return found


def _quarter_revenue(conn, company_id: int, period_end: str, period: str = None):
    """The company's own total for the period, as the ceiling a product is checked on.

    The annual figure is the wrong ceiling for a quarter: it would pass a product whose
    row was misread by four times over. Returns None where no quarterly total is on file,
    and the caller then parses without a ceiling rather than against a wrong one.

    A half or nine months is held to the company's own year to date, never to the quarter
    ending the same day: Regeneron's products add to 7,989 for the nine months, more than
    its third quarter of 5,116, and the table was refused whole; against its nine months of
    13,012 it reads. A year to date with none on file has no ceiling, as a quarter with
    none has.
    """
    if period in ("H1", NINE_MONTHS):
        row = conn.execute(
            "SELECT value, unit FROM financials WHERE company_id = ?"
            "  AND metric = 'Revenues' AND period_type = 'YTD' AND period_end = ?"
            "  ORDER BY fiscal_year DESC LIMIT 1", (company_id, period_end)).fetchone()
        return (row["value"], row["unit"]) if row else (None, None)
    row = None if period == "FY" else conn.execute(
        "SELECT value, unit FROM financials WHERE company_id = ?"
        "  AND metric = 'Revenues' AND period_type = 'Q' AND period_end = ?"
        "  ORDER BY fiscal_year DESC LIMIT 1", (company_id, period_end)).fetchone()
    if row:
        return row["value"], row["unit"]
    # A fourth quarter has no quarterly total of its own: the 10-K reports the year.
    # The year ending the same day is a looser ceiling, but it still catches a
    # thousandfold misreading, which no ceiling at all let through.
    row = conn.execute(
        "SELECT value, unit FROM financials WHERE company_id = ?"
        "  AND metric = 'Revenues' AND period_type = 'FY' AND period_end = ?"
        "  ORDER BY fiscal_year DESC LIMIT 1", (company_id, period_end)).fetchone()
    return (row["value"], row["unit"]) if row else (None, None)


# The year to date that ends with each quarter, and the quarters it holds before that one.
_YEAR_TO_DATE = {"Q2": "H1", "Q3": NINE_MONTHS, "Q4": "FY"}
_BEFORE = {"Q2": ("Q1",), "Q3": ("Q1", "Q2"), "Q4": ("Q1", "Q2", "Q3")}
_SPOKEN = {"H1": "the half", NINE_MONTHS: "the nine months", "FY": "the year"}


def _printed_unit(*values) -> float:
    """The last digit the figures are printed to, in units: 1e6 for whole millions, 1e5
    for millions to one decimal. Each printed figure is rounded to it, which is what the
    arithmetic between them is allowed to miss by."""
    for unit in (1e6, 1e5, 1e4, 1e3, 1e2, 1e1):
        if all(abs(v / unit - round(v / unit)) < 1e-6 for v in values):
            return unit
    return 1.0


def _agree(total: float, parts: list) -> bool:
    """Whether printed ``parts`` add to a printed ``total`` within their rounding."""
    unit = _printed_unit(total, *parts)
    return abs(sum(parts) - total) <= 0.5 * unit * (len(parts) + 1) + 1e-9 * abs(total)


def _earlier(conn, asset_id: int, year: int, quarter: str, unit: str):
    """The figures the book holds for the year's quarters before ``quarter``, or None.

    A half on file stands for the first two quarters. Every part must be on file and in
    the read's unit, or there is nothing to take off: a quarter missing is not a nil. A
    half that disagrees with its own two quarters leaves nothing proven either.
    """
    rows = {r["period"]: r for r in conn.execute(
        "SELECT period, value, unit FROM asset_revenue WHERE asset_id = ?"
        "  AND fiscal_year = ? AND period IN ('Q1', 'Q2', 'Q3', 'H1')", (asset_id, year))}
    for row in rows.values():
        if row["value"] is None or (row["unit"] or unit) != unit:
            return None
    half, first, second = rows.get("H1"), rows.get("Q1"), rows.get("Q2")
    if half and first and second and not _agree(half["value"],
                                                [first["value"], second["value"]]):
        return None
    wanted = list(_BEFORE[quarter])
    if half and quarter in ("Q3", "Q4"):
        wanted = ["H1"] + [p for p in wanted if p not in ("Q1", "Q2")]
    if any(p not in rows for p in wanted):
        return None
    return [rows[p]["value"] for p in wanted]


def _settle_year_to_date(conn, section, reads: dict) -> tuple:
    """(corrected, derived): a release's quarters made good from its year to date.

    ``reads`` is what the release states, {(asset, period, year): (value, end, unit)}.
    For each year to date it prints (the half, the nine months, the year) the quarter it
    ends with is settled by the filer's own arithmetic, the quarter plus the quarters
    before it on file being the year to date:

    - a quarter read beside it that the arithmetic proves replaces a figure this reader
      stored from the same release and the arithmetic contradicts. Novartis's third
      quarters were the nine months (Pluvicto 674 plus 642 and 651 is the 1,967 printed;
      1,967 was stored), Kesimpta's was read as 1 from "1 484", and Regeneron's Libtayo
      as 202 from a sentence (550 plus 438.2 and 489.4 is the 1,477.6 printed);
    - a product the release states for the year to date and not for the quarter gets
      the quarter as the year to date less the quarters before it, where they are on
      file; so does a figure this reader stored that is the year to date itself.

    A hand entered figure, one from another source, and one read from another release
    are never touched; nor is anything the arithmetic does not settle.
    """
    corrected = derived = 0
    accession = section["accession"]
    stamp = (f"{section['form_type']} {section['section']} {accession}, "
             f"filed {section['filed_date']}")
    for (asset_id, period, year), (ytd, period_end, unit) in reads.items():
        quarter = next((q for q, label in _YEAR_TO_DATE.items() if label == period), None)
        if quarter is None or not ytd:
            continue
        direct = reads.get((asset_id, quarter, year))
        q = direct[0] if direct else None
        earlier = _earlier(conn, asset_id, year, quarter, unit)
        proven = q if (q is not None and earlier is not None
                       and _agree(ytd, [q] + earlier)) else None
        rest = ytd - sum(earlier) if earlier is not None else None
        row = conn.execute(
            "SELECT id, value, source, note, is_curated FROM asset_revenue"
            " WHERE asset_id = ? AND fiscal_year = ? AND period = ?",
            (asset_id, year, quarter)).fetchone()
        if row is None:
            # Nothing on file and no quarter printed: the year to date less the quarters
            # before it, which is the filer's arithmetic and not an estimate.
            if q is None and rest is not None and rest > 0:
                conn.execute(
                    "INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end,"
                    "   value, unit, source, note, is_curated)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (asset_id, year, quarter, period_end, rest, unit, SOURCE,
                     f"{stamp}: {_SPOKEN[period]} of {ytd / 1e6:,.1f}mm less "
                     f"{sum(earlier) / 1e6:,.1f}mm on file before it"))
                derived += 1
            continue
        if (row["is_curated"] or row["source"] != SOURCE
                or accession not in (row["note"] or "") or row["value"] is None):
            continue
        if proven is not None and not _agree(row["value"], [proven]):
            value, why = proven, (f"the quarter read plus the {_spoken_parts(earlier)} on "
                                  f"file is {_SPOKEN[period]} printed")
        elif (q is None and rest is not None and rest > 0
              and _agree(row["value"], [ytd]) and not _agree(row["value"], [rest])):
            value, why = rest, (f"{_SPOKEN[period]} of {ytd / 1e6:,.1f}mm less "
                                f"{sum(earlier) / 1e6:,.1f}mm on file before it")
        else:
            continue
        conn.execute(
            "UPDATE asset_revenue SET value = ?, note = ?, updated_at = datetime('now')"
            " WHERE id = ?",
            (value, f"{stamp}; read again: {row['value'] / 1e6:,.1f}mm stored, "
                    f"{value / 1e6:,.1f}mm because {why}", row["id"]))
        corrected += 1
    return corrected, derived


def _spoken_parts(earlier: list) -> str:
    return "quarter before it" if len(earlier) == 1 else "quarters before it"


def extract(db_path=None) -> dict:
    """Read every stored earnings exhibit and record the product revenue it states.

    Never overwrites a figure already on file for the same asset, year and period by a
    plain re-read, so a hand entered correction and the data sets both outrank this, and a
    reader that misreads a figure it once read right cannot undo it. The one exception is
    a figure this reader stored that the release's own year-to-date arithmetic
    contradicts (``_settle_year_to_date``). Idempotent.
    """
    import db

    conn = db.get_connection(db_path)
    written, skipped_no_period, corrected, derived = 0, 0, 0, 0
    try:
        removed = purge_beyond_company(conn)
        for company in conn.execute(
                "SELECT id, ticker, reporting_currency FROM companies"):
            sections = conn.execute(
                "SELECT text, filed_date, accession, form_type, section"
                "  FROM filing_sections"
                "  WHERE company_id = ? AND form_type IN ('8-K', '6-K')"
                "    AND section LIKE 'exhibit%'"
                "  ORDER BY filed_date DESC LIMIT 8", (company["id"],)).fetchall()
            # A foreign private issuer files its results release as the body of a 6-K,
            # not as an exhibit to one. GSK's is the body, and so are AstraZeneca's and
            # Novo's. The length separates a results release from the buyback notices
            # and director dealings the same filer sends on the same form, which run to
            # two thousand characters against a hundred and seventy thousand.
            sections += conn.execute(
                "SELECT text, filed_date, accession, form_type, section"
                "  FROM filing_sections"
                "  WHERE company_id = ? AND form_type = '6-K' AND section = 'body'"
                f"    AND char_count >= {RESULTS_BODY_MIN_CHARS}"
                "  ORDER BY filed_date DESC LIMIT 8", (company["id"],)).fetchall()
            # And every results release of the last five quarters the filing list names
            # as one (an 8-K's Item 2.02, "Results of operations"; a 6-K titled for its
            # results), wherever it falls among the company's filings. Read after the
            # newest, so a figure the newest release states settles first, as before.
            seen = {(r["accession"], r["section"]) for r in sections}
            sections += [r for r in conn.execute(
                "SELECT fs.text, fs.filed_date, fs.accession, fs.form_type, fs.section"
                "  FROM filing_sections fs JOIN filings f ON f.accession = fs.accession"
                "  WHERE fs.company_id = ? AND fs.form_type IN ('8-K', '6-K')"
                "    AND (fs.section LIKE 'exhibit%' OR (fs.section = 'body'"
                f"         AND fs.char_count >= {RESULTS_BODY_MIN_CHARS}))"
                "    AND (f.title = 'Results of operations' OR UPPER(f.title) LIKE '%RESULTS%')"
                "    AND fs.filed_date >= date((SELECT MAX(filed_date) FROM filing_sections"
                "                               WHERE company_id = ?), ?)"
                "  ORDER BY fs.filed_date DESC",
                (company["id"], company["id"], f"-{RESULTS_LOOKBACK_DAYS} days")).fetchall()
                if (r["accession"], r["section"]) not in seen]
            if not sections:
                continue
            # Only products the database can identify by something other than a name: a
            # subtotal row headed "Launches" would otherwise be collected as a drug.
            # Pfizer's six largest products failed this for a while, being brand-only
            # rows whose applications Astellas and Bristol Myers hold; asset_identity
            # gives them their ingredient, so the guard can stay as strict as it reads.
            brands = {r["brand_name"]: r["id"] for r in conn.execute(
                """
                SELECT a.id, a.brand_name FROM assets a
                 WHERE a.owner_company_id = ? AND a.brand_name IS NOT NULL
                   AND a.brand_name <> ''
                   AND (a.internal_code IS NOT NULL OR a.generic_name IS NOT NULL
                        OR EXISTS (SELECT 1 FROM approvals ap WHERE ap.asset_id = a.id))
                """, (company["id"],))}
            if not brands:
                continue
            read = []
            for section in sections:
                text = _clean(section["text"])
                heads = _table_spans(text)
                if not heads:
                    skipped_no_period += 1
                    continue
                # What the release states, the first table to state a product for a
                # period settling it, as the writes below always have.
                reads = {}
                for period, period_end, year, body, heading_at in heads:
                    total, unit = _quarter_revenue(conn, company["id"], period_end, period)
                    for brand, value in read_table(body, list(brands), total, period,
                                                   heading_at).items():
                        # The unit is the quarter's where one is on file, and the
                        # filer's own currency where none is: a full-year table has no
                        # quarter, and GSK's pounds stored as dollars would be wrong by
                        # a third.
                        reads.setdefault((brands[brand], period, year), (
                            value, period_end,
                            unit or company["reporting_currency"] or "USD"))
                read.append((section, reads))
                # A figure already on file is not replaced by a plain re-read: the reader
                # itself can misread (Novartis's footnote marker "Fabhalta 2 237" was read
                # as a quarter of 2 on 2026-12-11), so a correction goes in
                # data/product_revenue.csv with its quote, which outranks every read.
                for (asset_id, period, year), (value, period_end, unit) in reads.items():
                    if period == NINE_MONTHS:
                        continue              # a year to date, never a period of its own
                    if conn.execute(
                            "SELECT 1 FROM asset_revenue WHERE asset_id = ?"
                            "  AND fiscal_year = ? AND period = ?",
                            (asset_id, year, period)).fetchone():
                        continue
                    conn.execute(
                        "INSERT INTO asset_revenue (asset_id, fiscal_year, period,"
                        "   period_end, value, unit, source, note, is_curated)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                        (asset_id, year, period, period_end, value, unit, SOURCE,
                         f"{section['form_type']} {section['section']} "
                         f"{section['accession']}, filed {section['filed_date']}"))
                    written += 1
            # Once every release is on file, so the quarters a year to date is settled
            # against are there whichever release was read first.
            for section, reads in read:
                fixed, made = _settle_year_to_date(conn, section, reads)
                corrected += fixed
                derived += made
        conn.commit()
    finally:
        conn.close()
    return {"written": written + derived, "corrected": corrected, "derived": derived,
            "skipped_no_period": skipped_no_period, "removed": removed}


def purge_beyond_company(conn) -> int:
    """Delete stored exhibit rows that earn more than their company did in the period.

    The pass only inserts, so a row read at the wrong scale before the ceiling held would
    stay on file for ever: Alnylam's four Q4 2025 products sat at a thousand times their
    size (Amvuttra $826.6bn) from 2026-10-29. A hand-entered row is never touched.
    """
    gone = 0
    for row in conn.execute(
            """SELECT r.id, r.value, r.period, r.period_end,
                      a.owner_company_id AS company_id
                 FROM asset_revenue r JOIN assets a ON a.id = r.asset_id
                WHERE r.source = ? AND COALESCE(r.is_curated, 0) = 0""", (SOURCE,)).fetchall():
        ceiling, _unit = _quarter_revenue(conn, row["company_id"], row["period_end"],
                                          row["period"])
        if ceiling and row["value"] > ceiling:
            conn.execute("DELETE FROM asset_revenue WHERE id = ?", (row["id"],))
            gone += 1
    conn.commit()
    return gone
