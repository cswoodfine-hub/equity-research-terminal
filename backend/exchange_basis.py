"""Every figure a filer reports is read at one exchange rate: the one its value is turned
into dollars at (the Sanofi audit of 2026-12-28).

What was wrong. A European filer sells mostly in dollars. Sanofi took EUR 11,833mm of its
EUR 15,714mm of 2025 Dupixent sales in the United States, turned into euros at the year's
average of 1.13 dollars. The forecast grew the euro figure and the value was turned back
into dollars at the day's rate, 1.07 on 2026-12-24. Every dollar of those sales came back
as 95 cents, and nobody had lost the other five. Growth had the same fault: Sanofi prints
+30.9% for Dupixent's nine months in euros and +34.5% at constant exchange rates, and the
forecast took the first as though it were how fast the drug was growing. And a dollar
price in a seed was turned into euros, pounds or kroner at whatever the rate was on the
day it was typed. ``currency_rates.py`` already says that growth is in the currency of the
sale and that a forecast is written at one fixed exchange rate; this makes it so.

The rule, for every filer. An amount sold in currency c and reported in currency R over a
period is multiplied by

    m = (c per R at the period's average rate) / (c per R today)

which is what the same sales come to at today's rates, the ones ``fx`` stores and the
company's value is read in dollars at. A product's multiplier is its regions' multipliers
weighted by what it sells in each: the United States in dollars, Europe as a filer reports
it in euros, Japan in yen, China in yuan. Every other region stays as filed, because no one
currency describes it, and so does a product with no split on file. Nothing is a forecast
of a rate: both sides are rates that happened.

What it touches, each in the loader, before anything reads it:
- a product's or line's base revenue, over the months its own words say it covers
  (``base_months``);
- its growth, where the row is a measure struck on reported figures: (1 + g) times the
  multiplier now over the multiplier before (``growth_basis``). A rate printed at constant
  exchange rates, solved to a peak, held or judged is left alone. Where that carries the
  rate into another band of ``growth_analogues``, the years it fades over are read again
  for the band it is now in, since they are measured on drugs growing as fast;
- its long-run rate, where that is reported sales over reported sales too: a line that runs
  off at the compound rate of its last three reported years (``fitted_years``), or at its
  near-term rate carried on;
- a price, a peak or a ceiling that began as dollars, from the rate its own words were
  converted at to today's (``stated_rate``);
- each region's share of the product, so the dollars weigh what they weigh today;
- the filed costs and revenue the company's own lines are read from, at the company's own
  mix (``company_multiplier``), so that a cost and the sales it stands against are read at
  the same rates;
- what the company owes in another currency (``owed_today``, 2026-12-29). Sanofi's dollar
  debt is in its books at the euro of its balance sheet, 1.1750 dollars, and at 1.07 it is
  9% more euros. Each amount is held in the currency it is owed in and read at the rate of
  the day the balance sheet was struck and at today's (``data/owed_currency.csv``).

The dollar filers. The rule is the same one, and it bites where a filer of dollars splits
out Europe or Japan: AstraZeneca and Gilead. Their European sales were booked at 1.13
dollars a euro in 2025 and are worth 1.07 today, and the forward-rate conversion of
``currency_rates`` starts from today's rate. A dollar filer that reports one international
lump (most of them) has no currency on file for it and is left as filed.

Where a rate is missing the multiplier is one, so a test database and a fresh install read
every figure as filed. The averages are the Federal Reserve's (``data/
exchange_rate_averages.csv``), and past the last month in that file the book's own daily
ECB rates. The splits are ``asset_revenue_regions`` and, for what that does not hold,
``data/sales_currency_mix.csv``. A balance sheet's own day is the ECB's reference rate of
that day, the book's or, before the book kept them, ``data/exchange_rate_closes.csv``."""

from __future__ import annotations

import csv
import datetime as dt
import pathlib
import re

import db

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
AVERAGES = DATA / "exchange_rate_averages.csv"
MIX = DATA / "sales_currency_mix.csv"
CLOSES = DATA / "exchange_rate_closes.csv"
OWED = DATA / "owed_currency.csv"

# The currency a region of ``asset_revenue_regions`` sells in, where one describes it.
# ``currency_rates.REGION_CURRENCY`` is shorter: it prices a part at that currency's own
# ten-year, and the book stores none for China.
REGION_CURRENCY = {"US": "USD", "EU": "EUR", "JP": "JPY", "CN": "CNY"}
MIX_COLUMNS = {"united_states": "USD", "europe": "EUR", "japan": "JPY", "china": "CNY"}

# A stated rate further than this from today's is not read as one: a figure beside a
# currency's name that is something else.
RATE_WINDOW = 0.25
# Days of the book's own rates a month needs before its average is taken from them.
MIN_DAYS = 15
# How long before a balance sheet's day the last rate may be: a weekend and a holiday.
CLOSE_DAYS = 5

# The keys that are money a patient or a product brings in, in the reporting currency.
MONEY_KEYS = ("list_price_per_patient", "net_price_per_patient", "cogs_per_patient",
              "revenue_ceiling_musd", "peak_revenue_musd", "franchise_revenue")

_FILES: dict = {}
_RATES: dict = {}


# ------------------------------------------------------------------ files and rates

def _read(path: pathlib.Path) -> list[dict]:
    """The rows of a register, its ``#`` lines left out, read again when the file moves."""
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return []
    held = _FILES.get(path)
    if held and held[0] == stamp:
        return held[1]
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(line for line in handle
                                   if not line.lstrip().startswith("#")))
    _FILES[path] = (stamp, rows)
    return rows


def _table() -> dict:
    """{(currency, year, month or None): (USD per unit is quoted, rate)}: the averages, with
    ``None: {currency: (years given by month, the last month given)}`` beside them. Parsed
    once a version of the file: the loader asks for it for every product of a filer."""
    rows = _read(AVERAGES)
    held = _FILES.get("table")
    if held and held[0] is rows:
        return held[1]
    out: dict = {}
    for row in rows:
        try:
            month = int(row["month"]) if (row.get("month") or "").strip() else None
            out[(row["currency"].strip().upper(), int(row["year"]), month)] = (
                row["quoted"].strip().upper().startswith("USD PER"), float(row["rate"]))
        except (KeyError, TypeError, ValueError):
            continue
    monthly: dict = {}
    for currency, year, month in out:
        if month is not None:
            years, last = monthly.get(currency, (set(), (0, 0)))
            monthly[currency] = (years | {year}, max(last, (year, month)))
    out[None] = monthly
    _FILES["table"] = (rows, out)
    return out


def _stored(conn) -> dict:
    """{currency: {day: USD per unit}} as the book holds it, on this connection. Not
    ``fx.latest_usd_rates``, which opens a path of its own and, handed a database in
    memory, would answer from the live book."""
    key = db.version(conn)
    held = _RATES.get("days")
    if key[0] and held and held[0] == key:
        return held[1]
    out: dict = {}
    try:
        for row in conn.execute("SELECT base, rate, as_of FROM fx_rates WHERE quote = 'USD'"):
            if row[1]:
                out.setdefault(row[0], {})[str(row[2])[:10]] = float(row[1])
    except Exception:                                      # noqa: BLE001
        return {}
    if key[0]:
        _RATES["days"] = (key, out)
    return out


def today(conn, currency: str) -> float | None:
    """USD per unit on the newest day the book stores a rate for, 1.0 for the dollar."""
    currency = (currency or "").strip().upper()
    if currency == "USD":
        return 1.0
    stored = _stored(conn)
    newest = max((max(days) for days in stored.values() if days), default=None)
    return (stored.get(currency) or {}).get(newest)


def as_of(conn) -> str | None:
    """The day today's rates are for."""
    return max((max(days) for days in _stored(conn).values() if days), default=None)


def average(conn, currency: str, months) -> float | None:
    """USD per unit averaged over ``months``, a list of (year, month) with a month named as
    often as it counts. The average is of the rate as it is quoted, which is what the
    Federal Reserve's own annual figure is, turned into USD per unit at the end. None
    where any month has no rate."""
    currency = (currency or "").strip().upper()
    if currency == "USD":
        return 1.0
    table = _table()
    key = (currency, tuple(months))
    book = db.version(conn)
    held = _RATES.get("averages")
    if not (book[0] and held and held[0] == book and held[1] is table):
        held = (book, table, {})
        if book[0]:
            _RATES["averages"] = held
    if key not in held[2]:
        held[2][key] = _average(conn, currency, months, table)
    return held[2][key]


def _average(conn, currency: str, months, table: dict) -> float | None:
    values, direct = [], None
    by_month, last = table[None].get(currency, (set(), None))
    for year, month in months:
        found = table.get((currency, year, month))
        if found is None and year not in by_month:
            found = table.get((currency, year, None))
        if found is None and last is not None and (year, month) > last:
            found = _from_days(conn, currency, year, month)
        if found is None:
            return None
        if direct is None:
            direct = found[0]
        values.append(found[1] if found[0] == direct else 1.0 / found[1])
    if not values:
        return None
    mean = sum(values) / len(values)
    return mean if direct else (1.0 / mean if mean else None)


def _from_days(conn, currency: str, year: int, month: int):
    """A finished month past the end of the file, from the rates the book stores daily."""
    days = _stored(conn).get(currency) or {}
    stem = f"{year}-{month:02d}-"
    inside = [rate for day, rate in days.items() if day.startswith(stem)]
    if len(inside) < MIN_DAYS or max(days) <= f"{stem}31":
        return None
    return True, sum(inside) / len(inside)


def _day(text) -> dt.date | None:
    """A date as the book writes one, 2025-12-31 or 20251231; None for anything else."""
    text = str(text or "").strip()
    if re.fullmatch(r"\d{8}", text):
        text = f"{text[:4]}-{text[4:6]}-{text[6:]}"
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        return None


def close(conn, currency: str, day) -> float | None:
    """USD per unit on ``day``, which is what a balance sheet struck that day was turned
    into its reporting currency at: the book's own rate of the day or of the last one
    before it that has one, and before the book kept them, the ECB's from the register."""
    currency, day = (currency or "").strip().upper(), _day(day)
    if day is None:
        return None
    if currency == "USD":
        return 1.0
    stored = _stored(conn).get(currency) or {}
    last = max((d for d in stored if d <= day.isoformat()), default=None)
    if last and (day - _day(last)).days <= CLOSE_DAYS:
        return stored[last]
    per_euro = {row["currency"]: float(row["per_euro"]) for row in _read(CLOSES)
                if row["date"] == day.isoformat()}
    if not per_euro.get("USD") or (currency != "EUR" and not per_euro.get(currency)):
        return None
    return per_euro["USD"] / (1.0 if currency == "EUR" else per_euro[currency])


def factor(conn, sold: str, reported: str, months) -> float:
    """What an amount sold in ``sold`` and reported in ``reported`` over ``months`` comes to
    at today's rates, over what was reported. 1.0 where the two are one currency or where
    a rate is missing."""
    sold, reported = (sold or "").upper(), (reported or "").upper()
    if not sold or not reported or sold == reported or not months:
        return 1.0
    now = (today(conn, sold), today(conn, reported))
    then = (average(conn, sold, months), average(conn, reported, months))
    if not all(now) or not all(then):
        return 1.0
    return (now[0] / now[1]) / (then[0] / then[1])


def multiplier(conn, mix: dict | None, reported: str, months) -> float:
    """The product's multiplier: its currencies' factors weighted by its sales in each, what
    has no currency on file at one."""
    return 1.0 + sum(share * (factor(conn, currency, reported, months) - 1.0)
                     for currency, share in (mix or {}).items())


# ------------------------------------------------------------------ what is sold where

def mix_of(regions, ticker: str | None = None, names=(), *, medicine: bool = True):
    """({currency: share}, where it was read) of a product or line, or (None, None).

    ``regions`` is the engine's own list (``regional_loe.for_asset``: every region but the
    United States, with its share). What that does not hold is looked up by name in the
    register, then under ``*`` for a medicine of the company."""
    listed = [r for r in regions or [] if r.get("share") is not None]
    if listed:
        out = {"USD": 1.0 - sum(float(r.get("share_reported", r["share"])) for r in listed)}
        for region in listed:
            currency = REGION_CURRENCY.get(region.get("region"))
            if currency:
                out[currency] = out.get(currency, 0.0) + float(
                    region.get("share_reported", region["share"]))
        return out, "the filed split of its sales by region"
    wanted = {str(n).strip().lower() for n in names or () if n}
    general = None
    for row in _read(MIX):
        if (row.get("ticker") or "").strip().upper() != (ticker or "").strip().upper():
            continue
        name = (row.get("name") or "").strip().lower()
        if name in wanted:
            return _shares(row), _said(row)
        if name == "*" and medicine:
            general = row
    return (_shares(general), _said(general)) if general else (None, None)


def _shares(row: dict) -> dict:
    total = float(row["total"])
    return {currency: float(row[column]) / total for column, currency in MIX_COLUMNS.items()
            if (row.get(column) or "").strip() and total}


def _said(row: dict) -> str:
    return f"{(row.get('basis') or 'filed').strip()}: {(row.get('source') or '').strip()}"


# ------------------------------------------------------------------ periods, from the words

def year_months(year: int) -> list:
    return [(int(year), m) for m in range(1, 13)]


_PARTS = {"9M": range(1, 10), "H1": range(1, 7), "Q1": range(1, 4), "Q2": range(4, 7),
          "Q3": range(7, 10), "Q4": range(10, 13)}


def _part(kind: str, year: int) -> list:
    return [(int(year), m) for m in _PARTS[kind]]


_RUN_RATE_Q3 = re.compile(
    r"nine months of (\d{4})\b.{0,160}?fourth quarter at the third quarter's pace|"
    r"\b9M (\d{4})\b.{0,80}?plus a fourth quarter at Q3's", re.I | re.S)
_RUN_RATE_H1 = re.compile(
    r"first half of (\d{4})\b.{0,120}?second half at the second quarter's pace", re.I | re.S)


def _run_rate(text: str):
    """The months a run rate stands on, each as often as it counts, or None: nine months and
    the third quarter again, or a half and its second quarter twice more."""
    found = _RUN_RATE_Q3.search(text)
    if found:
        year = int(found.group(1) or found.group(2))
        return _part("9M", year) + _part("Q3", year)
    found = _RUN_RATE_H1.search(text)
    if found:
        year = int(found.group(1))
        return _part("H1", year) + _part("Q2", year) * 2
    return None


def base_months(source: str | None, start_year) -> list:
    """The months a base revenue covers, read from its own words as
    ``assumptions.base_period_end`` reads the day it ends: trailing quarters, a run rate,
    or the last full year before the forecast."""
    import assumptions
    text = " ".join(str(source or "").split())
    trailing = assumptions._TRAILING.search(text)
    if trailing:
        q, y, q_end, y_end = (int(trailing.group(i)) for i in range(1, 5))
        out = []
        while (y, q) <= (y_end, q_end):
            out += _part(f"Q{q}", y)
            y, q = (y, q + 1) if q < 4 else (y + 1, 1)
        return out
    found = _run_rate(text)
    if found:
        return found
    return year_months(int(start_year) - 1) if start_year else []


# Printed at constant exchange rates already, in the words a seed says it with.
_CONSTANT = re.compile(r"\b(?:at constant exchange rates|currency and portfolio adjusted),"
                       r" as printed\b", re.I)
# Taken from somewhere other than the figures beside it.
_CHOSEN = re.compile(r"\btaken (?:here )?at\b", re.I)
_NINE_AS_FILED = re.compile(r"\bfiled nine-month growth\b", re.I)
_NINE = re.compile(r"\bnine months of (\d{4})\b", re.I)
_HALF_ANNUALISED = re.compile(r"\bto the first half of (\d{4}) annualised\b", re.I)
_IMPLIED = re.compile(r"\bthe (\d{4}) the filed quarters imply against the FY(\d{4})\b", re.I)


def growth_basis(source: str | None, start_year, reported: str) -> dict:
    """What a growth rate was struck on: ``{"kind", "now", "before"}``.

    ``measured``: reported figures over ``now`` against ``before``, so the exchange rates
    between them are in it. ``constant``: printed with them taken out. ``dollars``: struck
    on dollar figures by a filer of another currency. ``stated``: solved, held, judged or
    chosen, which is somebody's view of the drug and holds no exchange rate. Only the
    first is restated."""
    import assumptions
    text = " ".join(str(source or "").split())
    if not text or not start_year or assumptions._NOT_A_MEASURE.search(text):
        return {"kind": "stated"}
    if _CONSTANT.search(text):
        return {"kind": "constant"}
    if _CHOSEN.search(text):
        return {"kind": "stated"}
    if (reported or "").upper() != "USD" and "$" in text:
        return {"kind": "dollars"}
    implied = _IMPLIED.search(text)
    if implied:
        now = _run_rate(text)
        return ({"kind": "measured", "now": now, "before": year_months(implied.group(2))}
                if now else {"kind": "unread"})
    annualised = _HALF_ANNUALISED.search(text)
    if annualised:
        year = int(annualised.group(1))
        return {"kind": "measured", "now": _part("H1", year),
                "before": year_months(year - 1)}
    if _NINE_AS_FILED.search(text):
        year = int((_NINE.search(text) or [0, start_year])[1])
        return {"kind": "measured", "now": _part("9M", year), "before": _part("9M", year - 1)}
    # The first part of a year the text sets against the same part of the year before.
    first = int(start_year)
    for year in (first, first - 1):
        earlier = {kind for kind, _ in assumptions._periods_named(text, year - 1)}
        named = sorted(assumptions._periods_named(text, year), key=lambda k: k[1])
        for kind, at in named:
            ahead = text[at:at + 160]
            if (kind in earlier or re.match(rf"\s+and {year - 1}\b", ahead)
                    or re.search(rf"\ba year (?:earlier|before)\b|"
                                 rf"\bagainst the same (?:half|months|quarter)\b", ahead, re.I)
                    or re.match(rf"\s+against (?:9M|H1|Q[1-4]) {year - 1}\b", ahead)):
                return {"kind": "measured", "now": _part(kind, year),
                        "before": _part(kind, year - 1)}
        if year == first and named:
            # Named and not set against anything: a figure in passing, or the form this
            # cannot read. The full-year reading below would be a guess.
            if re.search(r"\bagainst\b", text[named[0][1]:named[0][1] + 160]):
                return {"kind": "unread"}
    return {"kind": "measured", "now": year_months(first - 1),
            "before": year_months(first - 2)}


_FITTED = re.compile(r"\blog-linear fit to the three years\b", re.I)


def fitted_years(source: str | None, start_year) -> tuple | None:
    """(first, last): the reported years a long-run rate is the compound rate of, where the
    row says it is a fit to the three years before the forecast opens; else None."""
    text = " ".join(str(source or "").split())
    if not start_year or not _FITTED.search(text):
        return None
    first, last = int(start_year) - 3, int(start_year) - 1
    return (first, last) if all(re.search(rf"\b{y}\b", text) for y in (first, last)) else None


# ------------------------------------------------------------------ dollars, from the words

def _patterns(currency: str) -> tuple:
    return (rf"(\d\.\d{{2,}}) USD per {currency}\b",
            rf"\b{currency}/USD (?:of |at )?(\d\.\d{{2,}})",
            rf"/ (\d\.\d{{2,}}) \((?:ECB|{currency}/USD)",
            rf"/ (\d\.\d{{2,}}) = {currency}\b",
            rf"\b{currency} [\d.,]+(?:bn|mm|m)? at (\d\.\d{{2,}})",
            rf"\bECB rate of (\d\.\d{{2,}}) USD\b")


def stated_rate(source: str | None, note: str | None, currency: str,
                near: float | None) -> float | None:
    """The USD per unit of ``currency`` the row's own words say its dollars were converted
    at: the first in the source, else in the note. None where neither states one, and where
    the figure is nowhere near ``near``, today's rate."""
    currency = (currency or "").upper()
    if not currency or currency == "USD" or not near:
        return None
    for text in (source, note):
        flat = " ".join(str(text or "").split())
        hits = sorted((m.start(), float(m.group(1))) for pattern in _patterns(currency)
                      for m in re.finditer(pattern, flat))
        for _, rate in hits:
            if abs(rate / near - 1.0) <= RATE_WINDOW:
                return rate
    return None


_AT_AVERAGE = re.compile(r"\bread at the average exchange rates of (\d{4})\b", re.I)


def stated_year(source: str | None, note: str | None) -> int | None:
    """The year whose average rates a figure in the filer's own currency is stated at, where
    the row says so: a guide given "at constant exchange rates" is at the year before's."""
    for text in (source, note):
        found = _AT_AVERAGE.search(" ".join(str(text or "").split()))
        if found:
            return int(found.group(1))
    return None


# ------------------------------------------------------------------ a product's or line's inputs

_MONTH = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")
_SOLD = {"USD": "dollars", "EUR": "euros", "JPY": "yen", "CNY": "yuan", "GBP": "sterling",
         "CHF": "francs", "DKK": "kroner"}
# A change smaller than this is no change: the arithmetic of a mix whose rates did not move.
_NOTHING = 1e-9
# The inputs that are a rate of growth, so an exchange rate works on one plus them.
GROWTH_KEYS = ("revenue_growth_pct", "terminal_growth_pct")
# What each money key is called in a note, for one figure and for several.
_CALLED = {"list_price_per_patient": ("list price a patient", "list prices a patient"),
           "net_price_per_patient": ("net price a patient", "net prices a patient"),
           "cogs_per_patient": ("cost of goods a patient", "costs of goods a patient"),
           "revenue_ceiling_musd": ("ceiling in millions", "ceilings in millions"),
           "peak_revenue_musd": ("peak in millions", "peaks in millions"),
           "franchise_revenue": ("franchise in millions", "franchises in millions")}


def months_on_file(conn, year: int) -> list:
    """The finished months of a year that every currency the book sells in has a rate for."""
    return [(int(year), m) for m in range(1, 13)
            if all(average(conn, currency, [(int(year), m)])
                   for currency in REGION_CURRENCY.values())]


def said_months(months) -> str:
    """The period a list of months is, in words."""
    distinct = sorted(set(months))
    if not distinct:
        return "the period"
    (first_year, first), (last_year, last) = distinct[0], distinct[-1]
    if len(months) == len(distinct) == 12:
        return (f"{first_year}" if first == 1 and first_year == last_year
                else f"the twelve months to {_MONTH[last - 1]} {last_year}")
    if first == 1 and first_year == last_year:
        span = {9: f"the first nine months of {last_year}",
                6: f"the first half of {last_year}",
                3: f"the first quarter of {last_year}"}.get(
            last, f"the months to {_MONTH[last - 1]} {last_year}")
        again = sorted({m for m in months if months.count(m) > 1})
        if not again:
            return span
        return span + (" and its last quarter again" if len(months) - len(distinct) == 3
                       else " and its last quarter twice more")
    if len(distinct) == 1:
        return f"{_MONTH[first - 1]} {first_year}"
    return f"{_MONTH[first - 1]} {first_year} to {_MONTH[last - 1]} {last_year}"


def _said_mix(mix: dict) -> str:
    parts = [f"{share:.0%} in {_SOLD.get(currency, currency)}"
             for currency, share in sorted(mix.items(), key=lambda kv: -kv[1]) if share]
    return ", ".join(parts)


def _rates_said(conn, reported: str, months) -> str:
    """The dollar's rate then and now against the reporting currency, as the filer's own
    releases quote it."""
    then, now = average(conn, reported, months), today(conn, reported)
    if not then or not now or reported == "USD":
        return ""
    return f" (1 {reported} averaged {then:.4g} USD over it and is {now:.4g} now)"


_BAND = re.compile(r"\bdrugs that grew (.+?):", re.I)


def _fade_read_again(source: str | None, filed: float, now: float):
    """(years, the band in words) for a fade measured on drugs growing as fast as the rate
    as filed, once the rate has moved into another band; None where it has not, where the
    years were not measured for the filed rate's band, or where no drug's climb was measured
    from the rate as it now stands."""
    import growth_analogues
    stated = _BAND.search(" ".join(str(source or "").split()))
    if not stated or filed <= 0 or now <= 0:
        return None
    was, band = (growth_analogues.band_words(growth_analogues.band_of(g)) for g in (filed, now))
    if stated.group(1) != was or was == band:
        return None
    stamp = growth_analogues.DATA.stat().st_mtime_ns
    held = _FILES.get("analogues")
    if not held or held[0] != stamp:
        held = _FILES["analogues"] = (stamp, growth_analogues.measure())
    row = growth_analogues.for_growth(held[1], now)
    return (growth_analogues.whole_years(row["median"]), band) if row else None


def restate(conn, *, reported: str | None, scalars: dict, words: dict, mix: dict | None,
            said: str | None = None, indications=(), regions=()) -> dict | None:
    """Put one product's or line's loaded inputs at today's exchange rates, in place, and
    say what moved; None where nothing did.

    ``words`` is {(indication id or None, key): (source, note)} for the rows behind the
    inputs, whose own text says the period or the rate each figure stands at. ``regions``
    keep the share the filer reported as ``share_reported``."""
    reported = (reported or "").strip().upper()
    now = today(conn, reported) if reported else None
    if now is None or (reported == "USD" and not set(mix or {}) - {"USD"}):
        return None
    start = scalars.get("forecast_start_year")
    raw = dict(scalars)
    moved: list = []
    notes: list = []

    def move(holder, indication_id, key, factor_of, why):
        """One figure moved, on the record. A growth rate's factor is on one plus it."""
        value = holder[key]
        after = ((1.0 + value) * factor_of - 1.0 if key in GROWTH_KEYS
                 else value * factor_of)
        holder[key] = after
        moved.append({"indication_id": indication_id, "key": key, "filed": value,
                      "at_today": after, "factor": factor_of, "why": why})

    # The base, over the months its words say it covers. A base written from dollars at a
    # stated rate (a product bought from a dollar filer) goes back through that rate.
    base = scalars.get("base_revenue")
    source, note = words.get((None, "base_revenue"), (None, None))
    months = base_months(source, start)
    stated = stated_rate(source, None, reported, now)
    whole = stated / now if stated else multiplier(conn, mix, reported, months)
    if base and abs(whole - 1.0) > _NOTHING:
        if stated:
            why = f"written from dollars at {stated:g} USD to the {reported}"
            notes.append(f"the base of {base:,.0f}mm was {why}, and is {base * whole:,.0f}mm "
                         f"at today's {now:.4g}")
        else:
            why = f"reported over {said_months(months)}, {_said_mix(mix)}"
            notes.append(
                f"the {base:,.0f}mm reported for {said_months(months)} is "
                f"{base * whole:,.0f}mm at the exchange rates of {as_of(conn)}, the ones the "
                f"value is read in dollars at: {_said_mix(mix)}"
                + _rates_said(conn, reported, months))
        move(scalars, None, "base_revenue", whole, why)

    # Each region's share, so that a dollar of its sales weighs what it weighs today.
    if mix and not stated:
        for region in regions or ():
            if region.get("share") is None:
                continue
            of = factor(conn, REGION_CURRENCY.get(region.get("region")), reported, months)
            region["share_reported"] = region["share"]
            region["share"] = float(region["share"]) * of / whole

    # Prices, peaks and ceilings that began as dollars, at the rate their words state, or a
    # figure of the filer's own at a stated year's average rates.
    ceiling_factor = 1.0
    for holder, indication_id in [(scalars, None)] + [
            (entry["scalars"], entry.get("indication_id")) for entry in indications or ()]:
        for key in MONEY_KEYS:
            value = holder.get(key)
            if not isinstance(value, (int, float)) or not value:
                continue
            row_words = words.get((indication_id, key), (None, None))
            rate, year = stated_rate(*row_words, reported, now), stated_year(*row_words)
            if rate:
                of, why = rate / now, (f"dollars turned at {rate:g} USD to the {reported}")
            elif year and mix:
                of = multiplier(conn, mix, reported, year_months(year))
                why = f"stated at the average rates of {year}, {_said_mix(mix)}"
            else:
                continue
            if key == "revenue_ceiling_musd" and indication_id is None:
                ceiling_factor = of
            if abs(of - 1.0) > _NOTHING:
                move(holder, indication_id, key, of, why)

    # Growth, where it is reported sales over reported sales. A rate that was solved to
    # carry the base to the ceiling is solved again where the two moved apart.
    growth, struck = scalars.get("revenue_growth_pct"), {"kind": "stated"}
    if growth is not None and base:
        struck = growth_basis(words.get((None, "revenue_growth_pct"), (None, None))[0],
                              start, reported)
        if struck["kind"] == "measured" and mix:
            of = (multiplier(conn, mix, reported, struck["now"])
                  / multiplier(conn, mix, reported, struck["before"]))
            if abs(of - 1.0) > _NOTHING:
                why = (f"{said_months(struck['now'])} over {said_months(struck['before'])} "
                       "as reported")
                move(scalars, None, "revenue_growth_pct", of, why)
                notes.append(f"growth of {growth:+.1%} as reported is "
                             f"{scalars['revenue_growth_pct']:+.1%} with exchange rates held "
                             "still")
                again = _fade_read_again(words.get((None, "growth_fade_years"),
                                                   (None, None))[0],
                                         growth, scalars["revenue_growth_pct"])
                years = scalars.get("growth_fade_years")
                if again and years and again[0] != years:
                    scalars["growth_fade_years"] = float(again[0])
                    moved.append({"indication_id": None, "key": "growth_fade_years",
                                  "filed": years, "at_today": float(again[0]),
                                  "factor": again[0] / years,
                                  "why": f"measured on drugs that grew {again[1]}"})
                    notes.append(f"growth fades over {again[0]} years where it was {years:g}: "
                                 f"the years are measured on drugs that grew {again[1]}, the "
                                 "band the rate sits in with exchange rates held still")
        elif (struck["kind"] == "stated" and raw.get("revenue_ceiling_musd")
              and abs(ceiling_factor / whole - 1.0) > _NOTHING):
            import forecast
            solved = forecast.resolved_growth(
                raw, raw["revenue_ceiling_musd"] * ceiling_factor / whole)
            if solved is not None:
                move(scalars, None, "revenue_growth_pct",
                     (1.0 + solved) / (1.0 + growth),
                     "solved to its ceiling, and solved again as the base and the ceiling "
                     "stand at today's rates")
    # The rate it settles at, where that is reported sales over reported sales as well: the
    # compound rate of three reported years, or the near-term rate carried on, which goes
    # where the near-term rate goes. Any other is somebody's view and holds no exchange rate.
    settles = scalars.get("terminal_growth_pct")
    if settles and base and mix:
        fitted = fitted_years(words.get((None, "terminal_growth_pct"), (None, None))[0], start)
        of, why = 1.0, None
        if fitted:
            first, last = fitted
            of = (multiplier(conn, mix, reported, year_months(last))
                  / multiplier(conn, mix, reported, year_months(first))) ** (1.0 / (last - first))
            why = f"{first} to {last} as reported"
        elif settles == growth and struck["kind"] == "measured":
            of = (1.0 + scalars["revenue_growth_pct"]) / (1.0 + growth)
            why = "the near-term rate carried on"
        if abs(of - 1.0) > _NOTHING:
            move(scalars, None, "terminal_growth_pct", of, why)
            notes.append(f"the long-run rate of {settles:+.1%} a year as reported is "
                         f"{scalars['terminal_growth_pct']:+.1%} with exchange rates held still")
    if not moved and all("share_reported" not in r or r["share"] == r["share_reported"]
                         for r in regions or ()):
        return None
    alike: dict = {}
    for one in moved:
        if one["key"] in MONEY_KEYS:
            alike.setdefault((one["key"], one["why"]), []).append(one)
    for (key, why), group in alike.items():
        single, several = _CALLED[key]
        notes.append(
            f"the {single} of {group[0]['filed']:,.0f}, {why}, is "
            f"{group[0]['at_today']:,.0f} at today's rates" if len(group) == 1 else
            f"{len(group)} {several}, {why}, are {group[0]['factor'] - 1.0:+.1%} at today's "
            "rates")
    return {"as_of": as_of(conn), "reported": reported, "mix": mix, "mix_source": said,
            "multiplier": whole, "base_months": months, "stated_rate": stated,
            "moved": moved, "notes": notes}


def restate_actuals(conn, actuals: list, mix: dict | None, reported: str | None) -> None:
    """Each reported period at today's rates, in place, with what was filed kept beside it
    as ``reported``. The engine sets these against a base and a forecast that stand at
    today's rates; a page shows the filed figure."""
    reported = (reported or "").strip().upper()
    if not mix or not reported or today(conn, reported) is None:
        return
    for row in actuals:
        year, period = row.get("fiscal_year"), row.get("period")
        if row.get("value") is None or year is None:
            continue
        if period != "FY" and period not in _PARTS:
            continue
        months = year_months(year) if period == "FY" else _part(period, year)
        of = multiplier(conn, mix, reported, months)
        if abs(of - 1.0) > _NOTHING:
            row["reported"] = row["value"]
            row["value"] = row["value"] * of


def as_loaded(inputs: dict, indication_id, key: str, value):
    """A value as it is stored, put where the loader would have put it: what a reader who
    sets an earlier figure back into loaded inputs needs (news_value.live_effect)."""
    if not isinstance(value, (int, float)):
        return value
    for row in ((inputs or {}).get("exchange") or {}).get("moved") or []:
        if row["key"] == key and row["indication_id"] == indication_id:
            if key == "growth_fade_years":           # read again for a band, not multiplied
                return row["at_today"] if value == row["filed"] else value
            return ((1.0 + value) * row["factor"] - 1.0 if key in GROWTH_KEYS
                    else value * row["factor"])
    return value


# ------------------------------------------------------------------ the company's own figures

_BASIS_TWELVE = re.compile(r"\btwelve months to (\d{4})-(\d{2})")
_BASIS_YEAR = re.compile(r"\bFY(\d{4})\b")


def basis_months(text: str | None) -> list:
    """The months a filed company figure covers, from the basis ``cost_structure`` reads it
    on: "twelve months to 2026-09-30" or "FY2025". Calendar-year filers, which is every
    filer of a currency other than the dollar in the book."""
    found = _BASIS_TWELVE.search(text or "")
    if found:
        year, month = int(found.group(1)), int(found.group(2))
        return [(year if m <= month else year - 1, m)
                for m in list(range(month + 1, 13)) + list(range(1, month + 1))]
    found = _BASIS_YEAR.search(text or "")
    return year_months(found.group(1)) if found else []


def company_mix(conn, company_id: int) -> dict | None:
    """{currency: share} of what the company itself reports selling: every product on sale
    and every line inside its reported revenue, each by its own mix and weighted by its base
    as filed, a line named for a product already counted left out as the book's sum leaves
    it out. A base written from dollars at a stated rate is another filer's (a product
    whose purchase is agreed or new), so it is no part of the company's own figures. Kept
    for the book's version: a company's value asks for it three times."""
    book, register = db.version(conn), _read(MIX)
    held = _RATES.get("mixes")
    if not (book[0] and held and held[0] == book and held[1] is register):
        held = (book, register, {})
        if book[0]:
            _RATES["mixes"] = held
    if company_id not in held[2]:
        held[2][company_id] = _company_mix(conn, company_id)
    return held[2][company_id]


# A currency held to another by a peg moves with it: the krone's central rate to the euro.
PEGGED = {"DKK": "EUR"}


def sold_elsewhere(conn, company_id: int) -> float:
    """The share of a company's sales, at today's rates, made in a currency other than the
    one it reports in: what is worth the same in dollars whatever the reporting currency
    does. What has no currency on file counts with the reporting one, and so does one the
    reporting currency is pegged to. Nil for a dollar filer and where no split is on file."""
    owner = conn.execute("SELECT reporting_currency FROM companies WHERE id = ?",
                         (company_id,)).fetchone()
    reported = ((owner[0] if owner else None) or "USD").strip().upper()
    mix, day = company_mix(conn, company_id), as_of(conn)
    if reported == "USD" or not mix or not day:
        return 0.0
    months = year_months(int(day[:4]) - 1)
    stands = {c: share * factor(conn, c, reported, months) for c, share in mix.items()}
    whole = 1.0 + sum(stands[c] - mix[c] for c in mix)
    home = {reported, PEGGED.get(reported)}
    return sum(v for c, v in stands.items() if c not in home) / whole if whole else 0.0


def company_multiplier(conn, company_id: int, months) -> float:
    """What a figure the whole company reported over ``months`` comes to at today's rates,
    over what it reported."""
    mix = company_mix(conn, company_id)
    if not mix:
        return 1.0
    owner = conn.execute("SELECT reporting_currency FROM companies WHERE id = ?",
                         (company_id,)).fetchone()
    return multiplier(conn, mix, (owner[0] if owner else None) or "USD", months)


def _company_mix(conn, company_id: int) -> dict | None:
    import company_lines
    import regional_loe
    owner = conn.execute("SELECT ticker, reporting_currency FROM companies WHERE id = ?",
                         (company_id,)).fetchone()
    if owner is None:
        return None
    ticker, reported = owner[0], (owner[1] or "USD").strip().upper()
    now = today(conn, reported)
    if now is None:
        return None
    weighed: dict = {}
    products: set = set()
    total = 0.0

    def add(value, source, mix):
        nonlocal total
        if not value or value <= 0 or stated_rate(source, None, reported, now):
            return
        total += value
        for currency, share in (mix or {}).items():
            weighed[currency] = weighed.get(currency, 0.0) + value * share

    for row in conn.execute(
            """SELECT s.asset_id, s.value, s.source, a.brand_name, a.generic_name
                 FROM assumptions s JOIN assets a ON a.id = s.asset_id
                WHERE a.owner_company_id = ? AND a.is_marketed = 1 AND s.scenario = 'base'
                  AND s.key = 'base_revenue' AND s.indication_id IS NULL
                  AND s.year IS NULL AND s.value IS NOT NULL""", (company_id,)):
        add(row[1], row[2], mix_of(regional_loe.for_asset(conn, row[0]), ticker,
                                   (row[3], row[4]))[0])
        products |= {str(n).strip().lower() for n in (row[3], row[4]) if n}
    lines: dict = {}
    for row in company_lines.rows(conn, company_id):
        lines.setdefault(row["line"], {})[row["key"]] = row
    for line, by_key in lines.items():
        flag = {k: (by_key.get(k) or {}).get("value") for k in ("in_reported_revenue",
                                                                "buys_launches")}
        if flag["in_reported_revenue"] == 0 or line.strip().lower() in products:
            continue
        base = by_key.get("base_revenue") or {}
        add(base.get("value"), base.get("source"),
            mix_of((), ticker, (line,), medicine=flag["buys_launches"] != 0)[0])
    if not total or not weighed:
        return None
    return {currency: value / total for currency, value in weighed.items()}


# Each filed cost line and the words that say which twelve months it covers.
_COMPANY_LINES = {"revenue": "revenue_basis", "cogs": "cogs_basis", "sga": "sga_basis",
                  "sga_filed": "sga_basis", "admin": "sga_basis", "rd": "rd_basis",
                  "rd_trailing": "rd_trailing_basis", "operating": "operating_basis"}


def company_figures(conn, co: dict, mix: dict | None, reported: str | None) -> dict:
    """The company's filed lines (``cost_structure.company``) at today's rates, as a copy.
    The costs take the mix of the sales, which is how the book already discounts them
    (``currency_rates``): the filers do not split them."""
    reported = (reported or "").strip().upper()
    if not mix or not reported or today(conn, reported) is None:
        return co
    out, moved = dict(co), {}
    for key, basis in _COMPANY_LINES.items():
        if out.get(key) is None:
            continue
        of = multiplier(conn, mix, reported, basis_months(co.get(basis)))
        if abs(of - 1.0) > _NOTHING:
            out[key] = co[key] * of
            moved[key] = {"filed": co[key], "factor": of}
    if moved:
        out["exchange"] = {"as_of": as_of(conn), "mix": mix, "moved": moved}
    return out


def company_to_date(conn, to_date: dict, mix: dict | None, reported: str | None) -> dict:
    """The filed year-to-date figures (``forecast_view._filed_to_date``) at today's rates,
    each at its own months, as a copy that says so under ``at_today``."""
    reported = (reported or "").strip().upper()
    if not mix or not reported or today(conn, reported) is None:
        return to_date
    out, moved = {}, False
    for key, value in to_date.items():
        if isinstance(key, tuple) and value is not None:
            _, year, months = key
            of = multiplier(conn, mix, reported, [(year, m) for m in range(1, months + 1)])
            moved = moved or abs(of - 1.0) > _NOTHING
            value = value * of
        out[key] = value
    if not moved:
        return to_date
    out["at_today"] = as_of(conn)
    return out


# ------------------------------------------------------------------ what is owed

def owed_today(conn, ticker: str, lines: list, balance_sheet=None) -> tuple[list, float]:
    """(the company's claims with what is owed in another currency at today's rate, what of
    its debts and claims is owed in other currencies at today's rates).

    ``lines`` are ``other_claims`` rows, in the reporting currency at the rate of their own
    ``as_of``. One the register gives a currency for is restated, with ``filed`` kept
    beside it. Its net debt stays as filed, as the Financials tab shows it, and what the
    rates have done to the part in other currencies since ``balance_sheet``, the day the net
    debt in use stands on, is one line more, nil and saying why where a rate is missing.
    Lines are given back as they came where the register has nothing for the company or the
    book holds no rates. The second figure is in the reporting currency's millions, positive
    where the company owes."""
    rows = [r for r in _read(OWED)
            if (r.get("ticker") or "").strip().upper() == (ticker or "").strip().upper()]
    if not rows:
        return lines, 0.0
    owner = conn.execute("SELECT reporting_currency FROM companies WHERE ticker = ?",
                         (ticker,)).fetchone()
    reported, day = ((owner[0] if owner else None) or "USD").strip().upper(), as_of(conn)
    home = today(conn, reported) if day else None
    if not home:
        return lines, 0.0
    claims = {r["item"]: r for r in rows if r["item"] != "net_debt"}
    out, stands = [], 0.0
    for line in lines:
        row = claims.get(line["item"])
        then = row and _cross(conn, row["currency"], reported, line.get("as_of"))
        now = row and today(conn, row["currency"])
        if not then or not now or line.get("value") is None:
            out.append(line)
            continue
        share = float(row["share"])
        value = line["value"] * (1.0 + share * (now / home / then - 1.0))
        stands -= line["sign"] * line["value"] * share * (now / home / then)
        said = (f"owed in {row['currency']}: {line['value']:,.0f}mm as filed is "
                f"{value:,.0f}mm at the exchange rates of {day}")
        out.append({**line, "filed": line["value"], "value": value,
                    "note": "; ".join(p for p in (line.get("note"), said) if p)})
    debts, struck_on = [r for r in rows if r["item"] == "net_debt"], _day(balance_sheet)
    if not debts or not struck_on:
        return out, stands
    parts, unread = [], []
    for row in debts:
        currency, unit = row["currency"], row["unit"]
        struck = _cross(conn, unit, currency, row["as_of"]) if unit != currency else 1.0
        then, now = _cross(conn, currency, reported, struck_on), today(conn, currency)
        if struck and then and now:
            parts.append({"currency": currency, "amount": float(row["amount"]) * struck,
                          "then": then, "now": now / home})
        else:
            unread.append(currency)
    before = sum(p["amount"] * p["then"] for p in parts)
    after = sum(p["amount"] * p["now"] for p in parts)
    said = []
    if parts:
        listed = ", ".join(f"{p['currency']} {abs(p['amount']):,.0f}mm "
                           f"{'owed' if p['amount'] > 0 else 'held'}" for p in parts)
        said.append(f"{listed} ({debts[0]['as_of']}, the newest split on file): net {reported} "
                    f"{before:,.0f}mm at the exchange rates of {struck_on}, the balance sheet "
                    f"in use, and {after:,.0f}mm at those of {day}")
    if unread:
        said.append(f"no exchange rate on file for {', '.join(unread)} on {struck_on}, so that "
                    "part is left as filed")
    out.append({
        "item": "net_debt_exchange", "label": "exchange rates on debt in other currencies",
        "value": abs(after - before), "sign": -1 if after > before else 1, "unit": None,
        "as_of": day, "basis": "calculated",
        "source": "; ".join(dict.fromkeys(r["source"] for r in debts)), "note": "; ".join(said)})
    return out, stands + after


def _cross(conn, currency: str, other: str, day) -> float | None:
    """Units of ``other`` for one of ``currency`` on ``day``."""
    one, two = close(conn, currency, day), close(conn, other, day)
    return one / two if one and two else None
