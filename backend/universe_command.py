"""The Universe tab's command centre: the week across the group, in one read.

The redesigned Universe tab (AstraZeneca first) leads with the week's news across the
cohort: the week's items ranked by a stated rule (the lead story is rank 1), a company
board with each company's week move, news count and next dated event, the group from cheap
to expensive on the model's upside and a grid of every change. Under them sit the
approvals and readouts, a year of prices, rates and currencies, Medicare and exclusivity,
the policy calendar and the company picked against the group, and the company dialog
reads ``part="focal"``. Each of those already has a module; this assembles them so the
page makes one read rather than about thirty, and does the few things no route serves yet:
daily closes for the whole cohort ending on the latest close, the week's move, the rate
and currency paths, short names for dated events and the week itself. No rule of the week
reads the company picked, so the page reads the same whichever it is.

Two layers, so the rules can be tested without a book:

- ``read_sources`` reads every input from the modules and the database.
- ``assemble`` is pure: sources in, payload out. Nothing in it reads a clock, a file or
  the network.

Nothing is estimated here. A field a source does not carry is null, and the page says
"no free data" rather than drawing it as zero.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import statistics

import db

SCHEMA = 1
WINDOWS = (("1m", "1 month"), ("3m", "3 months"), ("1y", "1 year"))
WINDOW_LABEL = dict(WINDOWS)
# Words for the lead line: "in a month", "in three months", "in a year".
WINDOW_WORDS = {"1m": "in a month", "3m": "in three months", "1y": "in a year"}
DEFAULT_WINDOW = "1y"
# The week's news and the ranked list read the same seven days /headlines reads.
NEWS_DAYS = 7
# The board's radar: today and the 89 days after it.
AHEAD_DAYS = 90
# The approvals and readouts lanes run six months ahead of today.
LANE_MONTHS = 6
# A year of daily closes for the small multiples and the dialog, plus a margin so the
# first close of the year is on file.
CLOSES_DAYS = 372
# Rate and currency paths: about a quarter, enough to see the 30-day move in its context.
PATH_DAYS = 97
RATE_SERIES = ("DGS10", "DFII10", "T10YIE", "BAMLC0A3CAEY")
RATE_LABEL = {"DGS10": "10-year Treasury", "DFII10": "10-year real",
              "T10YIE": "Breakeven", "BAMLC0A3CAEY": "Single-A yield"}
FX_BASES = ("CHF", "DKK", "EUR", "GBP")
# The Universe tab reads the group against global big pharma (PPH) and the market (the
# S&P 500), both on closes: the group's own figures are price moves, so a benchmark on
# total return would charge its dividends against the group.
BENCHMARK = "PPH"
MARKET = "^GSPC"
# Each engine reads against its own sector. The biotech engine (the catalyst focus list)
# and cell and gene read against XBI, the equal-weighted S&P biotech fund, whose members
# are the small and mid caps those engines hold; PPH is a basket of the majors.
BENCHMARKS = {"pharma": (BENCHMARK, "global big pharma"),
              "biotech": ("XBI", "S&P biotech"), "cellgene": ("XBI", "S&P biotech")}
# The group's name on the page where the scorecard's cohort does not describe it: the
# biotech engine is a chosen list, not the commercial or clinical cohort of its focal name.
ENGINE_COHORT = {"biotech": {"label": "Catalyst focus list", "noun": "focus list companies"},
                 # Cell and gene is read as its own group too: all of it, against XBI.
                 "cellgene": {"label": "Cell and gene", "noun": "cell and gene companies"}}


def benchmark_for(engine: str | None) -> tuple:
    """(symbol, words) of the benchmark an engine reads against; big pharma's by default."""
    return BENCHMARKS.get(engine or "", BENCHMARKS["pharma"])
MARKET_LABEL = "S&P 500"
# The ranked feed keeps this many items; the page shows as many as fit its column.
WEEK_ITEMS = 16
# The week's counted record: what the book's own sources changed, each kind one item.
# These are kept off the ranked feed, which is for the week's headlines, and are drawn
# with the sector news instead. Slipped completion dates and exclusivities ending are a
# company's, read on its Trials and Portfolio tabs, and are not in the week.
RECORD_KINDS = ("filing", "labels", "due")
# The daily pulse's own label, carried by every item read from it.
PULSE_LABEL = "Daily pulse (AI summary)"
# The sector news view reads the pulse's briefings of this many days.
SECTOR_DAYS = 14
# A pulse headline and the book's own item are one story when they share a company and a
# kind and are dated this many days apart or fewer.
PULSE_MATCH_DAYS = 4
# The book's kinds a pulse kind can be the same story as.
PULSE_SAME = {"deal": ("deal",), "readout": ("readout", "readout2"),
              "approval": ("approval", "regulatory"), "regulatory": ("regulatory", "approval"),
              "rejection": ("regulatory",)}
# The ranked feed's look-ahead items: Phase 3 primary completions due inside 14 days and
# listed patents and exclusivities ending inside 60.
DUE_DAYS = 14
# The catalyst focus list's week (the biotech engine): what moves a small or mid-cap
# biotech is its next binary event, the share price itself, the money it raises, the
# analysts and the shorts, so its feed reads those as well as the majors' rules.
# Cell and gene companies are clinical-stage names like the focus list: their week is the
# same binary events, share moves, money raised, analysts and shorts.
FOCUS_ENGINES = ("biotech", "cellgene")
BINARY_DAYS = 90            # an FDA decision or pivotal readout this close is the story
# A registry date is the study's primary completion, and the topline follows it: eight
# matched toplines came 0 to 127 days after (event_moves.READOUT_LAG_DAYS), so the options
# move for a registry-dated readout is read to an expiry that late.
TOPLINE_LAG_DAYS = 120
BINARY_ITEMS = 3
MOVE_MIN = 0.10             # a day move this large is news for a biotech
MOVE_ITEMS = 3
TARGET_MIN = 0.05           # a consensus target moved this much is a change of view
SHORT_DAYS = 16             # a settlement this recent was published this week or last
FINANCING_ITEMS = 3
# A filing no reader opens: the voting-rights and share-admission notices and a bare cover
# form ("6-K: FORM 6-K", "6-K: 6-K"). Left out of the ranked feed and the grid, and
# counted, so the page can say how many it dropped.
_ROUTINE_FILING_RE = re.compile(
    r"TOTAL VOTING RIGHTS|ADMISSION OF FURTHER SECURITIES|BLOCK LISTING|"
    r"TRANSACTION IN OWN SHARES|DIRECTOR/PDMR|^\s*(?:FORM\s+)?\d{1,2}-K\s*$", re.I)
# A trial completion move: the study and the two dates, either a day or a month.
_SLIP_RE = re.compile(r"(NCT\d{8}).*?(\d{4}-\d{2}(?:-\d{2})?)\s*->\s*(\d{4}-\d{2}(?:-\d{2})?)")
# The day a results announcement names for its call: "Conference Call Oct. 29".
_MONTH_DAY_RE = re.compile(
    r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# A filed press release's own title, where the deal's terms were read off its exhibit:
# "Exhibit 99.1 Press Release <title> •".
_EXHIBIT_TITLE_RE = re.compile(r"Press Release\s+(.+?)\s+•")
_EXHIBIT_NO_RE = re.compile(r"\bEX-(99\.\d+)\b")
# Words too common in deal announcements to tie a filing to a deal by.
_DEAL_COMMON = {"announces", "announce", "completes", "complete", "strategic", "investment",
                "clinical", "collaboration", "advance", "equity", "leading", "strategy",
                "cancer", "agreement", "global", "therapeutics", "pharmaceuticals", "plc",
                "combination", "with", "license", "licensing", "acquire", "acquisition"}
# The grid of every change: one row per kind, every change type of the week in exactly one
# row, or left out (catalysts, LOE and market rows are not changes of the week).
GRID_KINDS = (("deal", "Deals"), ("result", "Results and data notices"),
              ("fda", "FDA approvals"), ("slip", "Trial dates slipped"),
              ("company", "Filings and company news"),
              ("routine", "Labels and registry updates"))
_GRID_OF = {"press_deal": "deal", "press_data_readout": "result",
            "press_approval": "fda", "efficacy_supplement": "fda", "new_approval": "fda",
            "press_regulatory": "fda", "date_slip": "slip",
            "new_filing": "company", "material event": "company", "press_results": "company",
            "leadership_change": "company",
            "label_change": "routine", "status_change": "routine", "date_change": "routine",
            "enrollment_change": "routine", "design_change": "routine",
            "endpoint_change": "routine"}
# Change types that count as company news on the board, and the glyph each draws as.
MATERIAL = {"efficacy_supplement": "approval", "new_approval": "approval",
            "press_approval": "approval", "press_data_readout": "readout",
            "press_deal": "deal", "PDUFA": "regulatory"}

_PHASE_RE = re.compile(r"\bphase\s*(2\s*/\s*3|II\s*/\s*III|1\s*/\s*2|I\s*/\s*II|3|III|2|II|1|I)\b",
                       re.I)
# The phase a release says its data come from: "52-Week Phase 2 Data from Ongoing Phase 2/3
# AMETHYST Study" reports Phase 2 data, whatever the study is called.
_DATA_PHASE_RE = re.compile(r"\bphase\s*(3|III|2|II)\s+(?:data|results?)\b", re.I)
_PRESENTS_RE = re.compile(r"\b(?:to|will)\s+(?:present|showcase|highlight|share|unveil)\b",
                          re.I)
# A compound code: AZD0901, BMS-986278, and the eight-digit Pfizer and J&J codes
# (PF-07275315, JNJ-95597528) the seven-digit limit used to miss. A three-digit code may
# take a space ("ABP 234", Amgen's biosimilar); a year after an acronym ("ESMO 2026") has
# four digits and does not.
_CODE_RE = re.compile(r"\b[A-Z]{2,5}(?:-?\d{3,8}| \d{3})[A-Z]?\b")
# A nonproprietary drug name, by the WHO stem it ends in (-mab, -tinib, -glutide, -siran,
# -vec ...): "A Study of Milvexian..." names no stem, but "Study of Ianalumab Versus
# Placebo" does. Four letters at least before the stem, so "beta" or "cel" alone never
# match. Measured on every catalyst title in the book: each word it took is a drug.
_INN_RE = re.compile(
    r"\b[A-Za-z][a-z]{3,}(?:mab|nib|ciclib|parib|lisib|degib|zomib|tide|stat|vir|gene|"
    r"vec|cel|dotin|tecan|xaban|gatran|gliflozin|gliptin|sartan|platin|taxel|rubicin|"
    r"rsen|siran|cept|kinra|tug|lutamide|rexant|bart)\b")
_MONEY_RE = re.compile(r"\$\s*([\d.,]+)\s*(bn|billion|m|million)\b", re.I)
_NAME_TAIL = re.compile(
    r"(?:,?\s+(?:PLC|plc|Inc\.?|Incorporated|AG|A/S|S\.A\.|SA|N\.V\.|NV|Ltd\.?|Limited|"
    r"Corporation|Corp\.?|Company|Co\.|Holding|Holdings|Aktiengesellschaft|and|&))+$")


# --------------------------------------------------------------------------- helpers
def _iso(value) -> str | None:
    return str(value)[:10] if value else None


def _date(value) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def short_company(name: str | None, ticker: str = "") -> str:
    """The company as a sentence names it: "AstraZeneca PLC" reads "AstraZeneca",
    "Eli Lilly and Company" reads "Eli Lilly". The ticker where no name is on file."""
    name = (name or "").strip()
    if not name:
        return ticker
    out = _NAME_TAIL.sub("", name).strip(" ,")
    return out or name


def phase_of(title: str | None) -> str | None:
    """The phase a catalyst title states, as p1/p2/p3. Phase 2/3 reads as Phase 3 and
    Phase 1/2 as Phase 2, the convention the charts already use. None where none."""
    head = (title or "").split(",")[0]
    m = _PHASE_RE.search(head)
    if not m:
        return None
    p = m.group(1).upper().replace(" ", "")
    if p in ("3", "III", "2/3", "II/III"):
        return "p3"
    if p in ("2", "II", "1/2", "I/II"):
        return "p2"
    return "p1"


def data_phase(text: str | None) -> str | None:
    """The phase a readout announcement reports, from its own words: "Phase 2 data from
    a Phase 2/3 study" is Phase 2. "3", "2" or None where the text names no phase."""
    text = text or ""
    m = _DATA_PHASE_RE.search(text)
    if m:
        return "3" if m.group(1).upper() in ("3", "III") else "2"
    m = _PHASE_RE.search(text)
    if not m:
        return None
    p = m.group(1).upper().replace(" ", "")
    return "3" if p in ("3", "III", "2/3", "II/III") else "2"


def short_event_basis(title: str | None, conditions=None) -> tuple[str, str]:
    """A short name for a dated event, read off its registry title, and what it names.

    The catalysts table carries "Phase 3, Truqap" where the trial maps to an asset and the
    whole registry title where it does not. A short remainder is the asset and is kept
    ("asset"). A long one gives the first drug it names, a compound code or a
    nonproprietary name ("drug"); else the first condition the registry lists
    ("condition"); else its first words ("title"). Never invented: every word comes from
    the title or the trial row.
    """
    title = (title or "").strip()
    head, _, rest = title.partition(", ")
    if not rest:
        rest, head = head, ""
    rest = rest.strip()
    if " PDUFA" in rest:
        rest = rest.split(" PDUFA")[0]
        return rest[:1].upper() + rest[1:], "drug"
    # "bepirovirsen PDUFA, treatment of adults with chronic hepatitis B": the asset is the
    # word before PDUFA, not the indication after the comma.
    if head.endswith(" PDUFA") and head[:-6].strip():
        name = head[:-6].strip()
        return name[:1].upper() + name[1:], "drug"
    if len(rest) <= 22:
        return rest, "asset"
    named = [m for m in (_CODE_RE.search(rest), _INN_RE.search(rest)) if m]
    if named:
        word = min(named, key=lambda m: m.start()).group(0)
        return word[:1].upper() + word[1:], "drug"
    for cond in conditions or []:
        cond = str(cond).strip()
        if cond:
            # The registry joins some conditions with ";" as well as ",".
            words = re.split(r"[,;]", cond)[0].split()
            two = " ".join(words[:2])
            return (two if len(two) <= 22 else words[0]), "condition"
    words = [w for w in re.split(r"\s+", rest) if w]
    out = ""
    for w in words:
        if len(out) + len(w) + 1 > 22:
            break
        out = (out + " " + w).strip()
    return out or rest[:22], "title"


def short_event(title: str | None, conditions=None) -> str:
    """The short name alone (see short_event_basis)."""
    return short_event_basis(title, conditions)[0]


def _money_usd(text: str | None) -> float | None:
    """'$8bn' or '$600 million' as USD, None where the text states no amount."""
    m = _MONEY_RE.search(text or "")
    if not m:
        return None
    try:
        value = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    unit = m.group(2).lower()
    return value * (1e9 if unit in ("bn", "billion") else 1e6)


def application_type(number: str | None) -> str | None:
    """NDA, BLA or ANDA, read off the application number's prefix. None where the number
    carries no prefix: the type is not guessed."""
    m = re.match(r"\s*(ANDA|NDA|BLA)", number or "", re.I)
    return m.group(1).upper() if m else None


def policy_short(item: dict) -> str:
    """A label short enough to sit on the policy calendar. The full title stays in the
    hover. Read off the title's own words by a few stated rules; the fallback is the
    title's first words."""
    title = item.get("title") or ""
    doc = item.get("doc_type") or ""
    low = title.lower()
    year = re.search(r"Contract Year (\d{4})", title)
    if year:
        return f"CY{year.group(1)} {'final rule' if doc == 'Rule' else 'proposed rule'}"
    if "negotiation program" in low and "guidance" in low:
        return "Negotiation " + ("draft" if "draft" in low else "final") + " guidance"
    if "negotiation program" in low and doc == "Proposed Rule":
        return "Negotiation proposed rule"
    if "request for information" in low:
        tail = title.split(";")[-1].strip().split()
        words = [w for w in tail if w.lower() not in ("standards", "and", "relevant",
                                                       "reasonable", "medicare", "part", "d")]
        what = " ".join(words[-2:]).lower()
        return (what[:1].upper() + what[1:] + " RFI").strip()
    if "onshoring" in low:
        return "Onshoring agreements"
    if "reduction of tariffs" in low:
        return "Tariff reduction, patented products"
    if "specialty pharmaceuticals" in low:
        return "Specialty pharmaceuticals guidance"
    if "request for public comments" in low and "section 232" in low:
        return "Section 232 comment request"
    for prefix in ("Medicare Program; ", "Medicare and Medicaid Programs; ", "Notice of "):
        if title.startswith(prefix):
            title = title[len(prefix):]
    words = title.split()
    out = ""
    for w in words:
        if len(out) + len(w) + 1 > 30:
            break
        out = (out + " " + w).strip()
    return out[:1].upper() + out[1:].lower() if out else ""


def note_rate_move(note: dict | None) -> dict | None:
    """The rate move the stored note measured on the company, read off its own sentence:
    the move in basis points, the level it was measured from, the change in equity per
    share, the two values and the two dates compared. None where the note carries no such
    sentence, so nothing is shown rather than anything restated."""
    body = (note or {}).get("body") or ""
    m = re.search(r"10-year Treasury is ([\d.]+)%, (\d+)bp (above|below) the ([\d.]+)%", body)
    n = re.search(r"equity per share (falls|rises) ([\d.]+)%, from (\d[\d,]*(?:\.\d+)?) to "
                  r"(\d[\d,]*(?:\.\d+)?)", body)
    d = re.search(r"Dates compared: (\d{4}-\d{2}-\d{2}) and (\d{4}-\d{2}-\d{2})", body)
    if not (m and n and d):
        return None
    sign = -1.0 if n.group(1) == "falls" else 1.0
    return {"level": float(m.group(1)) / 100, "move_bp": float(m.group(2)) * (
                1 if m.group(3) == "above" else -1),
            "anchor": float(m.group(4)) / 100,
            "change_pct": sign * float(n.group(2)) / 100,
            "before": float(n.group(3).replace(",", "")),
            "now": float(n.group(4).replace(",", "")),
            "from": d.group(1), "to": d.group(2),
            "generated_at": _iso((note or {}).get("generated_at"))}


def _month_end(day: dt.date) -> dt.date:
    nxt = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return nxt - dt.timedelta(days=1)


def _add_months(day: dt.date, months: int) -> dt.date:
    y, m = divmod(day.month - 1 + months, 12)
    year, month = day.year + y, m + 1
    return dt.date(year, month, min(day.day, _month_end(dt.date(year, month, 1)).day))


# --------------------------------------------------------------------------- sources
def _closes(conn, tickers, start: str, end: str) -> dict:
    out = {t: [] for t in tickers}
    marks = ",".join("?" * len(tickers))
    for r in conn.execute(
            f"""SELECT c.ticker, substr(p.as_of, 1, 10) AS d, p.close FROM prices p
                  JOIN companies c ON c.id = p.company_id
                 WHERE c.ticker IN ({marks}) AND p.interval = '1d' AND p.close IS NOT NULL
                   AND substr(p.as_of, 1, 10) > ? AND substr(p.as_of, 1, 10) <= ?
                 ORDER BY c.ticker, p.as_of""", (*tickers, start, end)):
        rows = out[r["ticker"]]
        if rows and rows[-1][0] == r["d"]:
            rows[-1] = [r["d"], round(r["close"], 4)]
        else:
            rows.append([r["d"], round(r["close"], 4)])
    return out


def _benchmark(conn, start: str, end: str, symbol: str = BENCHMARK) -> list:
    """A benchmark's closes over the window, on price (see BENCHMARK)."""
    return [[r["d"], round(r["close"], 4)] for r in conn.execute(
        """SELECT substr(as_of, 1, 10) AS d, close FROM benchmark_prices
            WHERE symbol = ? AND close IS NOT NULL
              AND substr(as_of, 1, 10) > ? AND substr(as_of, 1, 10) <= ?
            ORDER BY as_of""", (symbol, start, end))]


def _paths(conn, since: str) -> dict:
    rates = {s: [[_iso(r["as_of"]), r["value"]] for r in conn.execute(
        "SELECT as_of, value FROM market_rates WHERE series = ? AND as_of >= ? ORDER BY as_of",
        (s, since))] for s in RATE_SERIES}
    fx = {b: [[_iso(r["as_of"]), r["rate"]] for r in conn.execute(
        """SELECT as_of, rate FROM fx_rates WHERE base = ? AND quote = 'USD' AND as_of >= ?
            ORDER BY as_of""", (b, since))] for b in FX_BASES}
    return {"rates": rates, "fx": fx}


def _trials(conn, ncts) -> dict:
    ncts = sorted({n for n in ncts if n})
    out = {}
    for i in range(0, len(ncts), 400):
        chunk = ncts[i:i + 400]
        marks = ",".join("?" * len(chunk))
        for r in conn.execute(
                f"""SELECT nct_id, title, phase, overall_status, enrollment, conditions
                      FROM trials WHERE nct_id IN ({marks})""", chunk):
            row = dict(r)
            try:
                row["conditions"] = json.loads(row["conditions"] or "[]")
            except (TypeError, ValueError):
                row["conditions"] = []
            out[row["nct_id"]] = row
    return out


def _approvals(conn, since: str) -> list:
    return [{"ticker": r["ticker"], "label": r["brand_name"] or r["generic_name"] or "",
             "date": r["approval_date"], "application_number": r["application_number"]}
            for r in conn.execute(
                """SELECT c.ticker, a.brand_name, a.generic_name, ap.approval_date,
                          ap.application_number
                     FROM approvals ap JOIN assets a ON a.id = ap.asset_id
                     JOIN companies c ON c.id = a.owner_company_id
                    WHERE ap.approval_date IS NOT NULL AND ap.approval_date >= ?
                    ORDER BY ap.approval_date""", (since,))]


def _deal_rows(conn, tickers, since: str) -> list:
    """The deals table's rows for the cohort since ``since``: the stored announcing
    headline (``quote``, verbatim) and where it came from, so a deal on the ranked feed
    can carry its source's own words."""
    marks = ",".join("?" * len(tickers))
    return [dict(r) for r in conn.execute(
        f"""SELECT c.ticker, d.counterparty, d.event_date, d.quote, d.source_url,
                   d.article_url, d.terms_source, d.event_date_source
              FROM deals d JOIN companies c ON c.id = d.company_id
             WHERE c.ticker IN ({marks}) AND d.event_date >= ?
             ORDER BY d.event_date""", (*tickers, since))]


def _valuation():
    """The Comps valuation payload with its scorecard: the last one the API computed, or
    a fresh build where none is held."""
    import response_cache
    held = response_cache.cached_json("/comps/valuation")
    if held is not None:
        return held
    import comps_valuation
    import company_score
    payload = comps_valuation.build()
    payload["scorecard"] = company_score.build(payload)
    return payload


def _fair_value(ticker: str):
    """The company's value lenses as the API last computed them. Inside the API a cold
    read is left to the warmer rather than paid in this one (it values every peer and
    runs to most of a minute); outside it, with no cache to read, it is computed."""
    import response_cache
    held = response_cache.cached_json(f"/companies/{ticker}/fair-value")
    if held is not None or response_cache.enabled():
        return held
    import fair_value
    return fair_value.company(None, ticker)


def read_sources(ticker: str, today: dt.date | None = None, db_path=None,
                 part: str = "all") -> dict:
    """Every input the page draws, read from the modules that own it. ``part="focal"``
    reads only what the company dialog needs."""
    import asset_revenue
    import comps
    import insights
    import trial_readouts

    today = today or dt.date.today()
    ticker = ticker.upper()
    src: dict = {"today": today.isoformat(), "ticker": ticker}
    src["valuation"] = _valuation()
    records = {r["ticker"]: r for r in src["valuation"].get("companies") or []}
    focal = records.get(ticker) or {}
    engine = focal.get("engine")
    cohort = sorted(t for t, r in records.items() if engine and r.get("engine") == engine)
    if ticker not in cohort:
        cohort = sorted(set(cohort) | {ticker})
    src["cohort"] = cohort
    src["engine"] = engine
    src["benchmark_symbol"] = benchmark_for(engine)[0]
    start = (today - dt.timedelta(days=CLOSES_DAYS)).isoformat()
    conn = db.get_connection(db_path)
    try:
        src["closes"] = _closes(conn, cohort, start, today.isoformat())
        src["benchmark"] = _benchmark(conn, start, today.isoformat(),
                                      src["benchmark_symbol"])
        src["market"] = _benchmark(conn, start, today.isoformat(), MARKET)
        src["relative"] = comps.relative_performance(conn=conn, ticker=ticker)
        src["fair_value"] = _fair_value(ticker)
        src["rar_focal"] = asset_revenue.build_revenue_at_risk(db_path, ticker)
        src["readouts"] = trial_readouts.recent(db_path, ticker, today=today, limit=40)
        src["note"] = insights.latest_note(db_path, ticker=ticker)
        import forecast_view
        # Which of the company's dated events the model prices, and the swing a share;
        # the dialog's "at stake" column reads it, so an unpriced event says so.
        src["stakes"] = forecast_view.catalyst_stakes(db_path, ticker)
        import odds_calibration
        src["calibration"] = odds_calibration.summary(db_path)
        import catalysts
        import slippage
        import whatchanged
        src["catalysts"] = catalysts.list_catalysts(db_path, within_days=365)
        src["slippage"] = slippage.build(db_path).get("summary") or []
        src["changes"] = [] if part == "focal" else whatchanged.build_feed(db_path, days=30)
        ncts = [c.get("description") for c in src["catalysts"]
                if (c.get("description") or "").startswith("NCT")]
        ncts += re.findall(r"NCT\d{8}", " ".join(
            r.get("headline") or "" for r in src["changes"]
            if r.get("change_type") == "date_slip"))
        src["trials"] = _trials(conn, ncts)
        import ira
        src["rar"] = asset_revenue.build_universe_at_risk(db_path).get("rows") or []
        src["ira"] = {t: ira.company_view(conn, t) for t in (cohort if part != "focal"
                                                             else [ticker])}
        src["approvals"] = _approvals(conn, f"{today.year}-01-01")
        if part == "focal":
            return src
        import headlines
        import markets
        from fetchers import policy_fedreg
        src["headlines"] = headlines.build(db_path, tickers=cohort, days=NEWS_DAYS)
        src["markets"] = markets.build(db_path, days=30)
        src["paths"] = _paths(conn, (today - dt.timedelta(days=PATH_DAYS)).isoformat())
        src["policy"] = policy_fedreg.recent(db_path, days=730)
        src["deal_rows"] = _deal_rows(conn, cohort,
                                      (today - dt.timedelta(days=2 * NEWS_DAYS)).isoformat())
        src["pulse"] = _pulse_leads(conn, (today - dt.timedelta(days=NEWS_DAYS)).isoformat())
        src["pulse_recent"] = _pulse_recent(
            conn, (today - dt.timedelta(days=SECTOR_DAYS)).isoformat())
        if engine in FOCUS_ENGINES:
            src["focus"] = _focus_reads(conn, db_path, cohort, today, src["catalysts"])
    finally:
        conn.close()
    return src


def _focus_reads(conn, db_path, cohort: list, today: dt.date, catalysts: list) -> dict:
    """What the focus list's week reads beyond the majors' rules: the consensus target
    rows of three weeks, the financings filed this week, short interest, and each FDA
    decision or Phase 3 readout inside BINARY_DAYS with the model's stake and the move the
    options price. Network reads go through market_reads, cached and soft."""
    import market_reads
    marks = ",".join("?" * len(cohort))
    since = (today - dt.timedelta(days=21)).isoformat()
    targets = [dict(r) for r in conn.execute(
        f"""SELECT c.ticker, e.as_of, e.value, e.low, e.high, e.note
              FROM consensus_estimates e JOIN companies c ON c.id = e.company_id
             WHERE e.metric = 'PriceTarget' AND c.ticker IN ({marks}) AND e.as_of >= ?
             ORDER BY c.ticker, e.as_of""", (*cohort, since))]
    import consensus
    mixed = consensus.mixed_unit_targets()
    targets = [r for r in targets if consensus.target_usable(r["ticker"], r["as_of"], mixed)]
    week = (today - dt.timedelta(days=NEWS_DAYS)).isoformat()
    money = [dict(r) for r in conn.execute(
        f"""SELECT c.ticker, f.closed_month, f.amount_usd, f.kind, f.evidence, f.accession,
                   f.form_type, f.filed_date
              FROM financings f JOIN companies c ON c.id = f.company_id
             WHERE c.ticker IN ({marks}) AND f.filed_date >= ?
             ORDER BY f.amount_usd DESC""", (*cohort, week))]
    symbols = {r["ticker"]: (r["us_adr_ticker"] or r["ticker"]) for r in conn.execute(
        f"SELECT ticker, us_adr_ticker FROM companies WHERE ticker IN ({marks})", cohort)}
    end = today + dt.timedelta(days=BINARY_DAYS)
    near = []
    for c in catalysts:
        t = c.get("ticker")
        if t not in symbols or (c.get("status") or "pending") != "pending":
            continue
        d = c.get("expected_date") or ""
        day = _date(d) if len(d) >= 10 else (_month_end(_date(d[:7] + "-01"))
                                              if _date(d[:7] + "-01") else None)
        if day is None or not (today <= day <= end):
            continue
        regulatory = (c.get("catalyst_type") or "") != "data readout"
        if not regulatory and "phase 3" not in (c.get("title") or "").lower():
            continue
        registry = not regulatory and not c.get("is_curated")
        near.append({"id": c.get("id"), "ticker": t, "date": day.isoformat(),
                     "month": len(d) < 10, "regulatory": regulatory,
                     "type": c.get("catalyst_type"), "title": c.get("title"),
                     "confidence": c.get("date_confidence"), "registry": registry,
                     "options_from": (day + dt.timedelta(days=TOPLINE_LAG_DAYS)).isoformat()
                     if registry else day.isoformat()})
    stakes = {}
    for t in sorted({n["ticker"] for n in near}):
        stakes[t] = _stakes(t, db_path)
    moves = market_reads.implied_moves([(symbols[n["ticker"]], n["options_from"])
                                        for n in near])
    stored = _recorded_moves(db_path, today)
    for n in near:
        priced = {r.get("id"): r for r in (stakes.get(n["ticker"]) or {}).get("priced") or []}
        hit = priced.get(n["id"]) or {}
        n["stake"] = {"pos_now": hit.get("pos_now"), "per_share": hit.get("per_share"),
                      "pos_success": hit.get("pos_success"),
                      "pos_failure": hit.get("pos_failure")} if hit else None
        n["move"] = (moves.get((symbols[n["ticker"]], n["options_from"]))
                     or stored.get((n["ticker"], n["title"])))
    # The event's own share of each move: the whole move runs to the expiry and holds
    # the ordinary days to it (implied_record.event_only).
    import implied_record
    series: dict = {}
    for n in near:
        m = n.get("move")
        if not m or m.get("iv") is None:
            continue
        if n["ticker"] not in series:
            series[n["ticker"]] = implied_record.closes(conn, n["ticker"])
        n["move"] = {**m, **implied_record.event_only(
            {**m, "as_of": m.get("recorded") or today.isoformat()}, series[n["ticker"]])}
    return {"targets": targets, "financings": money, "near": near,
            "short": market_reads.short_interest(sorted(set(symbols.values()))),
            "symbols": symbols}


# How old a recorded implied move may be and still be shown. Three days until 2026-12-01,
# when the record read the same nearest events every day. It now takes turns
# (implied_record.order), and an event months off is read about once in five weeks, so a
# three day window would hide most of what is on file. The figure is shown for as long as
# a turn can take to come round, and always with the day it was quoted.
RECORDED_DAYS = 45


def _recorded_moves(db_path, today: dt.date) -> dict:
    """{(ticker, title): move} from the daily record (``implied_record``), for an event
    the live chain gives nothing for. Cboe's chain has refused every script since
    2026-11-30, so the live read is usually empty and the scheduled run's record is the
    figure there is. Only a row read in the last ``RECORDED_DAYS`` days is shown, and it
    carries the day it was read as ``recorded`` and the time of its quote as
    ``quoted_at``, which the source's delay puts a session or two before that."""
    import implied_record
    try:
        conn = db.get_connection(db_path)
    except Exception:
        return {}
    try:
        rows = implied_record.latest(conn)
    except Exception:
        return {}
    finally:
        conn.close()
    floor = (today - dt.timedelta(days=RECORDED_DAYS)).isoformat()
    return {key: {"expiry": r["expiry"], "iv": r["iv"], "years": r["years"],
                  "move": r["move"], "spot": r["spot"], "recorded": r["as_of"],
                  "source": r.get("source"), "quoted_at": r.get("quoted_at")}
            for key, r in rows.items() if (r.get("as_of") or "") >= floor}


def _stakes(ticker: str, db_path):
    """The company's priced events, from the warmed response where there is one."""
    import response_cache
    held = response_cache.cached_json(f"/companies/{ticker}/catalysts/stakes")
    if held is not None or response_cache.enabled():
        return held
    import forecast_view
    return forecast_view.catalyst_stakes(db_path, ticker)


# --------------------------------------------------------------------------- assemble
def _relative(record: dict) -> dict:
    rel = ((record.get("detail") or {}).get("relative") or record.get("relative") or {})
    out = {}
    for key, _label in WINDOWS:
        w = rel.get(key) or {}
        out[key] = {"rel": _finite(w.get("relative_pct")), "own": _finite(w.get("company_pct")),
                    "covers": w.get("covers_window")}
    return out


def _tier(tag) -> dict | None:
    """The audit tier a value is labelled with, cut to what a page prints: the label, the
    tier's words and the audit's reasons (reliability.grade)."""
    if not isinstance(tag, dict):
        return None
    return {k: tag.get(k) for k in ("tier", "label", "grade", "reason")}


def _company(record: dict, score: dict) -> dict:
    m = record.get("market") or {}
    model = record.get("model") or {}
    street = ((record.get("street") or {}).get("price_target")) or {}
    hc = record.get("healthcare") or {}
    ratings = street.get("ratings") or {}
    cap = m.get("market_cap_usd_m")
    price = m.get("price")
    target = street.get("value")
    rng = model.get("range_today") or [None, None]
    return {
        "ticker": record["ticker"], "name": record.get("name") or record["ticker"],
        "short": short_company(record.get("name"), record["ticker"]),
        "region": record.get("region"), "currency": record.get("reporting_currency"),
        "price": price, "price_as_of": m.get("price_as_of"),
        "change_1d": m.get("change_1d"), "change_5d": m.get("change_5d"),
        "close_5d_as_of": m.get("close_5d_as_of"),
        "range_52w": m.get("range_52w"), "ttm_change": m.get("ttm_change"),
        "cap_usd_bn": cap / 1000.0 if cap is not None else None, "beta": m.get("beta"),
        "rel": _relative(record),
        "model": {"state": model.get("state"), "rating": model.get("rating"),
                  "upside": model.get("upside_12m"), "forward_12m": model.get("forward_12m"),
                  "value_today": model.get("fair_value_per_share"),
                  "low_today": rng[0], "high_today": rng[1],
                  # The audit tier the value is labelled with (reliability.py, R11a), and
                  # False where the tier allows no call.
                  "tier": _tier(model.get("tier")), "rated": model.get("rated")},
        "street": {"value": target, "low": street.get("low"), "high": street.get("high"),
                   "as_of": street.get("as_of"),
                   "buy": ratings.get("buy"), "hold": ratings.get("hold"),
                   "sell": ratings.get("sell"),
                   "upside": (target / price - 1.0) if target and price else None},
        "catalysts_12m": hc.get("catalysts_12m"), "late_trials": hc.get("late_trials"),
        "score": {"score": score.get("score"), "rank": score.get("rank"),
                  "ranked_of": score.get("ranked_of"), "rank_range": score.get("rank_range")},
    }


def _in_ahead(c: dict, start: dt.date, end: dt.date) -> str:
    """'in' when a catalyst falls inside start..end, 'left' when it is dated only to a
    month that runs past end, else 'out'."""
    d = c.get("expected_date") or ""
    if c.get("date_confidence") == "month" or len(d) == 7:
        m0 = _date(d[:7] + "-01")
        if m0 is None:
            return "out"
        m1 = _month_end(m0)
        if m1 < start:
            return "out"
        if m1 <= end:
            return "in"
        return "left" if m0 <= end else "out"
    day = _date(d)
    return "in" if day and start <= day <= end else "out"


def _event(c: dict, trials: dict) -> dict:
    nct = c.get("description") if (c.get("description") or "").startswith("NCT") else None
    trial = trials.get(nct) or {}
    short, basis = short_event_basis(c.get("title"), trial.get("conditions"))
    d = c.get("expected_date") or ""
    month = c.get("date_confidence") == "month" or len(d) == 7
    return {"id": c.get("id"), "ticker": c.get("ticker"), "date": d[:7] if month else d[:10],
            "month": month, "confidence": c.get("date_confidence"),
            "firm": c.get("date_confidence") in ("confirmed", "stated"),
            "type": c.get("catalyst_type"),
            "regulatory": (c.get("catalyst_type") or "") != "data readout",
            "phase": phase_of(c.get("title")), "title": c.get("title"), "nct": nct,
            "short": short, "short_basis": basis,
            "conditions": trial.get("conditions") or [], "enrollment": trial.get("enrollment"),
            "trial_title": trial.get("title"), "url": c.get("source_url")}


def _news(headlines: list, changes: list, cohort, since: str) -> dict:
    """The week's news by company: the headlines' own items plus the feed's material
    types, without counting one event twice."""
    news = {t: [] for t in cohort}
    for h in headlines:
        t = h.get("ticker")
        if t not in news:
            continue
        text = (h.get("headline") or "")
        text = text[len(t) + 1:] if text.startswith(t + " ") else text
        news[t].append({"kind": h.get("kind"), "date": _iso(h.get("date")), "text": text})
    held = {(t, n["kind"]) for t in news for n in news[t]}
    for r in changes:
        t = r.get("ticker")
        if t not in news or r.get("kind") != "change":
            continue
        if (_iso(r.get("detected_at")) or _iso(r.get("date")) or "") < since:
            continue
        kind = MATERIAL.get(r.get("change_type"))
        if r.get("change_type") == "date_slip" and r.get("significance") == "high":
            kind = "slip"
        if not kind or (kind in ("approval", "readout", "deal") and (t, kind) in held):
            continue
        text = r.get("headline") or ""
        text = text[len(t) + 1:] if text.startswith(t + " ") else text
        news[t].append({"kind": kind, "date": _iso(r.get("date")), "text": text})
    return news


def _day_move(closes: list, day: str):
    """Close on ``day`` against the close before it, None where either is missing."""
    for i, (d, c) in enumerate(closes):
        if d == day:
            return (c / closes[i - 1][1] - 1.0) if i > 0 and closes[i - 1][1] else None
        if d > day:
            # The first session on or after a non-trading day.
            return (c / closes[i - 1][1] - 1.0) if i > 0 and closes[i - 1][1] else None
    return None


def _seen(r: dict) -> str:
    """When the book first saw a row: detected_at, else the row's own date."""
    return _iso(r.get("detected_at")) or _iso(r.get("date")) or ""


def _strip_ticker(text: str | None, ticker: str | None) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text[len(ticker) + 1:] if ticker and text.startswith(ticker + " ") else text


def _first_day(iso: str) -> dt.date | None:
    """A day, or the first day of a month-only date."""
    return _date(iso if len(iso or "") == 10 else f"{iso}-01")


def _dshort(iso) -> str:
    """'5 Oct', or the month alone for a month-only date."""
    d = _date(iso)
    if d:
        return f"{d.day} {_MONTHS[d.month - 1]}"
    m = _first_day(str(iso or "")[:7])
    return _MONTHS[m.month - 1] if m else str(iso or "")


def _dlong(iso) -> str:
    """'25 May 2028', or 'May 2028' for a month-only date."""
    d = _date(iso)
    if d and len(str(iso)) >= 10:
        return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"
    m = _first_day(str(iso or "")[:7])
    return f"{_MONTHS[m.month - 1]} {m.year}" if m else str(iso or "")


def _slip(r: dict) -> dict | None:
    """A date_slip row's study and its two dates, either a day or a month: the days
    between (a month-only date counts from its first day), whether either date is a month
    only, and the feed's own significance (high is a Phase 3 moved more than 30 days,
    materiality.slip_significance). None where the row states no later date."""
    m = _SLIP_RE.search(r.get("headline") or "")
    if not m:
        return None
    was, now = m.group(2), m.group(3)
    a, b = _first_day(was), _first_day(now)
    if not (a and b) or b <= a:
        return None
    return {"ticker": r.get("ticker"), "nct": m.group(1), "was": was, "now": now,
            "days": (b - a).days, "month": len(was) == 7 or len(now) == 7,
            "seen": _seen(r), "high": r.get("significance") == "high", "moves": 1}


def _span(s: dict) -> str:
    """A slip's size as the page words it: in days under 120, in months from 120 days,
    and in months whenever either date is a month only."""
    if s["month"] or s["days"] >= 120:
        a, b = _first_day(s["was"]), _first_day(s["now"])
        months = (b.year - a.year) * 12 + b.month - a.month
        if months >= 1:
            return f"{months} month{'' if months == 1 else 's'}"
    return f"{s['days']} day{'' if s['days'] == 1 else 's'}"


_FIELD_WORDS = {"enrollment_change": "enrolment", "design_change": "design",
                "endpoint_change": "endpoints"}


def _row_text(r: dict) -> tuple[str, bool]:
    """A week row as the page words it, and whether the words are the source's own.

    A press headline or a filing title stays as the source wrote it, the leading ticker
    the feed adds dropped. The rows the diff engine writes are re-worded: a slip as its
    study, size and new date; an efficacy supplement as the brand approved; a label as
    its brand and version; a registry change as its study and what changed."""
    t = r.get("ticker")
    text = _strip_ticker(r.get("headline"), t)
    ct = r.get("change_type")
    if ct == "date_slip":
        s = _slip(r)
        if s:
            return f"{s['nct']} completion slips {_span(s)}, to {_dlong(s['now'])}", False
    elif ct == "efficacy_supplement":
        m = re.search(r"efficacy supplement: (.+?) approved (\d{4}-\d{2}-\d{2})", text)
        if m:
            return f"{m.group(1)} efficacy supplement approved {_dlong(m.group(2))}", False
    elif ct == "label_change":
        m = re.search(r"label: (.+?) revised to version (\d+)", text)
        if m:
            return f"{m.group(1)} label revised, version {m.group(2)}", False
    elif ct == "status_change":
        m = re.search(r"trial (NCT\d{8}): status .+? -> (.+)$", text)
        if m:
            return f"{m.group(1)} now {m.group(2).lower()}", False
    elif ct == "date_change":
        m = re.search(r"trial (NCT\d{8}): primary completion \S+ -> (\S+)", text)
        if m:
            return f"{m.group(1)} completion moves to {_dlong(m.group(2))}", False
    elif ct in _FIELD_WORDS:
        m = re.search(r"trial (NCT\d{8})", text)
        if m:
            return f"{m.group(1)} {_FIELD_WORDS[ct]} changed", False
    verbatim = ct in ("press_data_readout", "press_approval", "press_deal", "press_results",
                      "press_regulatory", "new_filing", "material event")
    return text, verbatim


def _routine_filing(r: dict) -> bool:
    """A filing no reader opens (see _ROUTINE_FILING_RE), read off its title."""
    if r.get("change_type") not in ("new_filing", "material event"):
        return False
    body = _strip_ticker(r.get("headline"), r.get("ticker"))
    return bool(_ROUTINE_FILING_RE.search(body.split(": ", 1)[-1]))


def _week_rows(feed: list, cohort, since: str, today: str) -> list:
    """The week's change rows for the cohort: the one set the grid, the board's news and
    the ranked feed's counts read.

    A row is in when its kind is change or filing, its ticker is in the cohort, it was
    first seen (detected_at, else its own date) between ``since`` and ``today``, and its
    own date is no more than seven days before ``since``: an approval dated the Thursday
    before and first read on Saturday is this week's news, a July 8-K first read this
    week is not. A filing the feed carries twice (as a new filing and as a material event)
    is taken once. Catalyst, LOE, market and policy rows are not changes of the week."""
    floor = (_date(since) - dt.timedelta(days=NEWS_DAYS)).isoformat()
    out, held = [], set()
    for r in feed:
        if r.get("kind") not in ("change", "filing") or r.get("ticker") not in cohort:
            continue
        seen = _seen(r)
        if not (since <= seen <= today):
            continue
        if (_iso(r.get("date")) or seen) < floor:
            continue
        key = (r.get("ticker"), _iso(r.get("date")),
               _strip_ticker(r.get("headline"), r.get("ticker")))
        if r.get("change_type") in ("new_filing", "material event"):
            if key in held:
                continue
            held.add(key)
        out.append(r)
    return out


def _distinct_words(text: str | None, own: str | None = "") -> set:
    """The words of five letters or more that can tie a filing to a deal: not the common
    words of a deal announcement and not the company's own name."""
    words = set(re.findall(r"[a-z]{5,}", (text or "").lower()))
    return words - _DEAL_COMMON - set(re.findall(r"[a-z]{5,}", (own or "").lower()))


def _fold_filings(deal: dict, rows: list, companies: dict, folded: set) -> None:
    """Add to a deal the week's filings by its parties that name it: a filing that is not
    routine and shares a distinctive word with the deal's head (AstraZeneca's three
    Summit 6-Ks fold into its Summit deal). Each folded row is marked in ``folded`` so it
    is not listed again as a filing."""
    for t in deal["tickers"]:
        mark = _distinct_words(deal.get("head"), (companies.get(t) or {}).get("name"))
        if not mark:
            continue
        for r in rows:
            if r.get("ticker") != t or id(r) in folded or _routine_filing(r):
                continue
            if r.get("change_type") not in ("new_filing", "material event"):
                continue
            body = _strip_ticker(r.get("headline"), t)
            if mark & _distinct_words(body, (companies.get(t) or {}).get("name")):
                folded.add(id(r))
                deal.setdefault("folded", []).append(
                    {"ticker": t, "date": _iso(r.get("date")), "text": body})
                deal["rows"].append([f"Filed {_dshort(r.get('date'))}", body])


def _deal_quote(h: dict, deal_rows: list) -> tuple:
    """A priced deal's source title, quoted verbatim, and where it is from: the filed
    press release's own title where the terms were read off its exhibit ("Exhibit 99.1
    Press Release <title> •"); else the stored announcing headline of a deal the book read
    from the news. (None, None) where neither is on file: no deck is drawn."""
    ev = h.get("evidence") or ""
    m = _EXHIBIT_TITLE_RE.search(ev)
    if m:
        ex = _EXHIBIT_NO_RE.search(ev)
        return (m.group(1).strip(), "the press release, filed as exhibit " + ex.group(1)
                if ex else "the filed press release")
    day = _iso(h.get("date"))
    for d in deal_rows:
        if d.get("ticker") == h.get("ticker") and _iso(d.get("event_date")) == day \
                and d.get("quote") and d.get("event_date_source") == "news" \
                and not d.get("terms_source"):
            return d["quote"].strip(), "the headline as published"
    return None, None


def _ev_name(e: dict) -> str:
    """A dated event's drug, or its condition's study where the registry title names no
    drug."""
    if e.get("short_basis") in ("condition", "title"):
        cond = re.split(r"[;(]", ((e.get("conditions") or [""])[0] or e.get("short") or ""))[0]
        return f"{cond.strip()} study" if cond.strip() else "a study"
    return e.get("short") or e.get("title") or ""


def _week_items(src: dict, companies: dict, events: list, today: dt.date,
                rows: list | None = None) -> list:
    """The week across the group, ranked by a stated rule that never reads the company in
    focus, so the feed is the same whichever company is picked:

    1. Deals with a stated value, largest first (the headlines' deals). Each carries its
       terms, both parties' day moves, the filings it folds in (_fold_filings) and its
       source's own title where one is on file (_deal_quote).
    2. The rate move the book is priced on, when the 10-year was flagged this week: the
       10-year's level and 30-day move and the single-A yield beside it, from /markets;
       the week's flags in the rows.
    3. Phase 3 results, from the companies' own announcements. A notice that data will
       be presented is not a result (item 9).
    4. Deals with no stated value: the feed's press deals and headline deals with no
       figure, each folding in its filings.
    5. Phase 2 results.
    6. The week's label expansions (efficacy supplements), one item.
    8. The next firm FDA date inside 30 days.
    9. Notices that data will be presented.
    10. Results dates the companies announced, the call's day read from the text.
    11. Filings a reader would open: not routine and not folded into a deal, one item.
    12. US labels revised, one item.
    13. Phase 3 primary completions estimated inside DUE_DAYS, one item.

    There is no item 7 or 14: completion dates that slipped and exclusivities ending are
    a company's, read on its Trials and Portfolio tabs.

    Every item carries ``verbatim`` (its head is the source's own words), its own figure
    and date.

    The ranked feed is the week's headlines: the daily pulse's sector-moving items lead
    (_pulse_items), each replaced by the book's own item of the same story where there is
    one (_with_pulse), then the rules above in order without the counted record. At most
    WEEK_ITEMS are kept, ranked from 1. The counted record (RECORD_KINDS: items 11
    to 13) follows them unranked, each marked ``record``, and is drawn with the sector
    news."""
    since = (today - dt.timedelta(days=NEWS_DAYS)).isoformat()
    closes = src.get("closes") or {}
    heads = src.get("headlines") or []
    feed = src.get("changes") or []
    if rows is None:
        rows = _week_rows(feed, companies, since, today.isoformat())
    deal_rows = src.get("deal_rows") or []
    folded: set = set()
    items = []

    def move(t, day):
        return _day_move(closes.get(t) or [], day) if day else None

    # 1. Deals with a stated value, largest first.
    priced = []
    for h in heads:
        if h.get("kind") != "deal" or h.get("ticker") not in companies:
            continue
        t = h["ticker"]
        body = (h.get("headline") or "")[len(t) + 1:]
        terms = {p.get("label"): p.get("value") for p in h.get("summary") or []}
        value = _money_usd(h.get("figure"))
        up, ms = _money_usd(terms.get("Upfront")), _money_usd(terms.get("Milestones"))
        party = terms.get("Counterparty")
        party_t = next((u for u, c in companies.items() if party and u != t
                        and c["short"].split()[0].lower() == party.split()[0].lower()), None)
        day = _iso(h.get("date"))
        moves = [(t, move(t, day))] + ([(party_t, move(party_t, day))] if party_t else [])
        quote, quote_src = _deal_quote(h, deal_rows)
        priced.append({"kind": "deal", "tag": "deal", "tickers": [t] + ([party_t] if party_t else []),
                       "head": (body[:1].upper() + body[1:] + (f": {h['detail']}" if h.get("detail") else "")),
                       "verbatim": False,
                       "fig": h.get("figure"), "value_usd": value, "date": day,
                       "terms": {"upfront": terms.get("Upfront"),
                                 "milestones": terms.get("Milestones"),
                                 "counterparty": party},
                       "parties": [{"ticker": u, "short": companies[u]["short"]}
                                   for u in [t] + ([party_t] if party_t else [])],
                       "quote": quote, "quote_src": quote_src,
                       "mini": {"type": "deal", "upfront": up, "milestones": ms},
                       "rows": [[p.get("label"), p.get("value")] for p in h.get("summary") or []]
                               + [[f"Day move, {day}", [[u, mv] for u, mv in moves]]],
                       "url": h.get("url"), "src": "/headlines (deal)"})
    priced.sort(key=lambda i: -(i["value_usd"] or 0))
    for d in priced:
        if d["value_usd"]:
            _fold_filings(d, rows, companies, folded)
    items += [i for i in priced if i["value_usd"]]
    unpriced_heads = [i for i in priced if not i["value_usd"]]

    # 2. The rate move the book is priced on: the latest 10-year flag of the week.
    rate_flags = sorted([r for r in feed if r.get("kind") == "market"
                         and r.get("change_type") == "rate_move"
                         and since <= (_iso(r.get("detected_at") or r.get("date")) or "")],
                        key=lambda r: r.get("date") or "")
    markets = src.get("markets") or {}
    rates = {r["series"]: r for r in markets.get("rates") or []}
    if rate_flags and rates.get("DGS10"):
        r10 = rates["DGS10"]
        path = [[d, v] for d, v in ((src.get("paths") or {}).get("rates") or {}).get("DGS10", [])]
        last = rate_flags[-1]
        rows_ = [["Level", {"value": r10.get("value"), "as_of": r10.get("as_of"),
                            "change_bp": r10.get("change_bp"), "from": r10.get("change_from")}],
                 ["Flags this week", [[_iso(f.get("date")), f.get("headline")] for f in rate_flags]]]
        for s in ("DFII10", "T10YIE", "BAMLC0A3CAEY"):
            if rates.get(s) and rates[s].get("change_bp") is not None:
                rows_.append([RATE_LABEL[s], {"change_bp": rates[s]["change_bp"],
                                              "from": rates[s].get("change_from"),
                                              "as_of": rates[s].get("as_of")}])
        head = last.get("headline")
        days = markets.get("days") or 30
        if r10.get("value") is not None and r10.get("change_bp") is not None:
            bp = r10["change_bp"]
            head = (f"10-year Treasury {r10['value'] * 100:.2f}%, "
                    f"{'up' if bp > 0 else 'down' if bp < 0 else 'flat'}"
                    + (f" {abs(bp):.0f}bp" if bp else "") + f" in {days} days")
            ca = rates.get("BAMLC0A3CAEY") or {}
            if ca.get("value") is not None and ca.get("change_bp") is not None:
                cb = ca["change_bp"]
                head += (f"; single-A yield {ca['value'] * 100:.2f}%, "
                         f"{'up' if cb > 0 else 'down' if cb < 0 else 'flat'}"
                         + (f" {abs(cb):.0f}bp" if cb else ""))
        items.append({"kind": "market", "tag": "rates", "tickers": ["ALL"], "verbatim": False,
                      "head": head, "fig_bp": r10.get("change_bp"),
                      "fig_sub": f"{days} days", "date": _iso(last.get("date")),
                      "mini": {"type": "spark", "values": [v for _d, v in path]},
                      "rows": rows_, "url": None, "src": "/markets, /changes (rate_move)"})

    # 3 and 5. Readouts from the headlines, by the phase the announcement reports.
    readouts = []
    for h in heads:
        if h.get("kind") != "readout" or h.get("ticker") not in companies:
            continue
        t = h["ticker"]
        body = (h.get("headline") or "")[len(t) + 1:]
        if _PRESENTS_RE.search(body):
            continue
        ph = data_phase(body)
        day = _iso(h.get("date"))
        readouts.append({"kind": "readout" if ph != "2" else "readout2",
                         "tag": f"phase {ph}" if ph else "result", "tickers": [t],
                         "head": body, "verbatim": True, "fig_move": move(t, day),
                         "date": day, "phase": ph,
                         "mini": {"type": "stock", "ticker": t, "marks": [day]},
                         "rows": [["Read out of", "the company's own announcement"],
                                  ["Day move", [[t, move(t, day)]]]],
                         "url": h.get("url"), "src": "/headlines (readout)"})
    items += [r for r in readouts if r["phase"] != "2"]

    # The focus list's own rules, after the Phase 3 results: the binary events ahead, the
    # week's share moves, the money raised and the analysts' changes of view.
    focus = src.get("engine") in FOCUS_ENGINES and src.get("focus") is not None
    if focus:
        items += _binary_items(src, companies, today)
        items += _mover_items(src, companies, since, today, heads, rows)
        items += _financing_items(src, companies)
        items += _street_items(src, companies, since)

    # 4. Deals with no stated value: the feed's press deals of the week, and any headline
    # deal that came without a figure. The company's filings that name the deal fold in.
    for r in feed:
        if r.get("change_type") != "press_deal" or r.get("ticker") not in companies:
            continue
        if (_iso(r.get("detected_at") or r.get("date")) or "") < since:
            continue
        t = r["ticker"]
        if any(t in i["tickers"] for i in items if i["kind"] == "deal"):
            continue
        text = _strip_ticker(r.get("headline"), t)
        day = _iso(r.get("date"))
        deal = {"kind": "deal", "tag": "deal", "tickers": [t], "head": text,
                "verbatim": True, "fig": None, "value_usd": None, "date": day,
                "parties": [{"ticker": t, "short": companies[t]["short"]}],
                "rows": [["Announced value", None], ["Announced", day]],
                "url": None, "src": "/changes (press_deal)"}
        _fold_filings(deal, rows, companies, folded)
        deal["rows"].append(["Day move", [[t, move(t, day)]]])
        deal["mini"] = {"type": "stock", "ticker": t,
                        "marks": [day] + [f["date"] for f in deal.get("folded") or []]}
        items.append(deal)
    for d in unpriced_heads:
        _fold_filings(d, rows, companies, folded)
    items += unpriced_heads
    items += [r for r in readouts if r["phase"] == "2"]

    # 6. Label expansions of the week, one item.
    supps = [r for r in feed if r.get("change_type") == "efficacy_supplement"
             and r.get("ticker") in companies
             and (_iso(r.get("detected_at") or r.get("date")) or "") >= since]
    if supps:
        brands, dates, rows_, tickers = [], [], [], []
        for r in supps:
            m = re.search(r"efficacy supplement: (.+?) approved (\d{4}-\d{2}-\d{2})",
                          r.get("headline") or "")
            if not m:
                continue
            brands.append(m.group(1))
            dates.append(m.group(2))
            rows_.append([r["ticker"], f"{m.group(1)} approved {m.group(2)}"])
            if r["ticker"] not in tickers:
                tickers.append(r["ticker"])
        if brands:
            items.append({"kind": "approval", "tag": "approval", "tickers": tickers,
                          "verbatim": False,
                          "brands": brands, "fig_n": len(brands), "date": max(dates),
                          "mini": {"type": "dates", "dates": sorted(dates)},
                          "rows": rows_ + [["Seen", _iso(max(_iso(r.get("date")) for r in supps))]],
                          "url": None, "src": "/changes (efficacy_supplement)"})

    # 8. The next firm FDA date inside 30 days.
    end30 = today + dt.timedelta(days=30)
    firm = [e for e in events if e["firm"] and e["regulatory"] and not e["month"]
            and _date(e["date"]) and today <= _date(e["date"]) <= end30]
    if firm and not focus:              # the focus list reads its own, to 90 days
        e = min(firm, key=lambda e: e["date"])
        items.append({"kind": "regulatory",
                      "tag": "PDUFA" if (e.get("type") or "").upper() == "PDUFA" else "FDA date",
                      "tickers": [e["ticker"]],
                      "verbatim": False, "event": e, "n_firm": len(firm),
                      "days": (_date(e["date"]) - today).days, "date": e["date"],
                      "mini": {"type": "countdown", "days": (_date(e["date"]) - today).days,
                               "of": 30},
                      "rows": [["Date", f"{e['date']}, {e['confidence']}"]],
                      "url": e.get("url"), "src": "/catalysts"})

    # 9. Notices that data will be presented.
    for r in rows:
        if r.get("change_type") == "press_data_readout" \
                and _PRESENTS_RE.search(r.get("headline") or ""):
            t = r["ticker"]
            items.append({"kind": "notice", "tag": "notice", "tickers": [t],
                          "verbatim": True, "head": _strip_ticker(r.get("headline"), t),
                          "fig": _dshort(r.get("date")), "fig_sub": "announced",
                          "date": _iso(r.get("date")),
                          "rows": [["Announced", _iso(r.get("date"))],
                                   ["What it is", "a notice that data will be presented, "
                                                  "not a result"]],
                          "url": None, "src": "/changes (press_data_readout)"})

    # 10. Results dates, the call's day read from the announcement.
    for r in rows:
        if r.get("change_type") != "press_results":
            continue
        t = r["ticker"]
        body = _strip_ticker(r.get("headline"), t)
        said = _date(r.get("date"))
        call = None
        m = _MONTH_DAY_RE.search(body)
        if m and said:
            try:
                call = dt.date(said.year, _MONTHS.index(m.group(1)[:3]) + 1, int(m.group(2)))
            except ValueError:
                call = None
            if call and call < said - dt.timedelta(days=30):
                call = call.replace(year=said.year + 1)
        items.append({"kind": "earnings", "tag": "earnings", "tickers": [t],
                      "verbatim": True, "head": body,
                      "fig": _dshort(call.isoformat()) if call else _dshort(r.get("date")),
                      "fig_sub": "call" if call else "announced",
                      "call": call.isoformat() if call else None, "date": _iso(r.get("date")),
                      "rows": [["Announced", _iso(r.get("date"))]]
                              + ([["Call", f"{call.isoformat()}, as the announcement states"]]
                                 if call else []),
                      "url": None, "src": "/changes (press_results)"})

    if focus:
        items += _short_items(src, companies, today)

    # 11. Filings a reader would open, one item.
    routine = [r for r in rows if _routine_filing(r)]
    forms = sorted([r for r in rows if r.get("change_type") in ("new_filing", "material event")
                    and not _routine_filing(r) and id(r) not in folded],
                   key=lambda r: r.get("date") or "", reverse=True)
    if forms:
        texts = [_strip_ticker(r.get("headline"), r["ticker"]) for r in forms]
        items.append({"kind": "filing", "tag": "filings", "verbatim": False,
                      "tickers": list(dict.fromkeys(r["ticker"] for r in forms)),
                      "head": "; ".join(texts), "fig": str(len(forms)), "fig_sub": "filed",
                      "date": _iso(forms[0].get("date")),
                      "rows": [[f"{r['ticker']} {_dshort(r.get('date'))}", x]
                               for r, x in zip(forms, texts)],
                      "note": (f"{len(routine)} routine filing{'' if len(routine) == 1 else 's'}"
                               " left out: voting rights, share admissions, cover forms."
                               if routine else None),
                      "url": None, "src": "/changes (new_filing)"})

    # 12. Labels revised, one item.
    labs = sorted([r for r in rows if r.get("change_type") == "label_change"],
                  key=lambda r: r.get("date") or "", reverse=True)
    if labs:
        last = _iso(labs[0].get("date"))
        by: dict = {}
        for r in labs:
            by.setdefault(r["ticker"], []).append(_row_text(r)[0])
        latest = [re.sub(r" label revised.*$", "", _row_text(r)[0]) for r in labs
                  if _iso(r.get("date")) == last]
        n = len(labs)
        items.append({"kind": "labels", "tag": "labels", "verbatim": False,
                      "tickers": sorted(by, key=lambda t: -len(by[t]))[:3],
                      "head": (f"{n} US label{'' if n == 1 else 's'} revised; "
                               f"{len(latest)} on {_dshort(last)}: {', '.join(latest)}"),
                      "fig": str(n), "fig_sub": "revised", "date": last,
                      "rows": [[t, "; ".join(v)] for t, v in
                               sorted(by.items(), key=lambda kv: -len(kv[1]))],
                      "url": None, "src": "/changes (label_change, openFDA)"})

    # 13. Phase 3 primary completions estimated inside DUE_DAYS.
    end_due = today + dt.timedelta(days=DUE_DAYS)
    due = sorted([e for e in events if not e["month"] and e.get("phase") == "p3"
                  and _date(e["date"]) and today <= _date(e["date"]) <= end_due],
                 key=lambda e: (e["date"], e["ticker"]))
    if due:
        n = len(due)
        items.append({"kind": "due", "tag": "due", "verbatim": False,
                      "tickers": list(dict.fromkeys(e["ticker"] for e in due)),
                      "head": (f"{n} Phase 3 trial{'' if n == 1 else 's'} reach{'es' if n == 1 else ''} "
                               f"estimated primary completion by {_dshort(end_due.isoformat())}, "
                               f"{_ev_name(due[0])} first"),
                      "fig": str(n), "fig_sub": f"in {DUE_DAYS} days", "date": due[0]["date"],
                      "mini": {"type": "dates", "dates": [e["date"] for e in due],
                               "a": today.isoformat(), "b": end_due.isoformat()},
                      "rows": [[f"{_dshort(e['date'])} {e['ticker']}", _ev_name(e)
                                + (f", {e['conditions'][0]}" if e.get("conditions")
                                   and e.get("short_basis") not in ("condition", "title") else "")
                                + (f", {e['enrollment']:,} enrolled" if e.get("enrollment") else "")]
                               for e in due],
                      "note": "Estimated primary completion dates from the registry, not "
                              "result dates.",
                      "url": None, "src": "/catalysts (ClinicalTrials.gov)"})

    # The headlines lead: the pulse's sector-moving items, each standing in for the book's
    # own item of the same story where there is one, then the rest of the book's news in
    # the order above. The counted record follows unranked, for the sector news.
    record = [i for i in items if i["kind"] in RECORD_KINDS]
    news = [i for i in items if i["kind"] not in RECORD_KINDS]
    ranked = _with_pulse(_pulse_items(src, companies, move), news, companies)[:WEEK_ITEMS]
    for i, it in enumerate(ranked, 1):
        it["rank"] = i
    for it in record:
        it["record"] = True
    return ranked + record


def _pulse_leads(conn, since: str) -> list:
    """The daily pulse's sector-moving items (tier 1) of briefings since ``since``,
    newest briefing first and in the pulse's own order within one."""
    try:
        cur = conn.execute(
            "SELECT pulse_date, kind, headline, detail, url, published_at, companies, tickers"
            " FROM pulse_items WHERE tier = 1 AND pulse_date >= ?"
            " ORDER BY pulse_date DESC, id", (since,))
    except Exception:                       # a book from before the pulse table
        return []
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _pulse_recent(conn, since: str) -> dict:
    """Every pulse item of briefings since ``since`` and each briefing's opening read,
    newest briefing first and by tier within it, for the sector news view."""
    try:
        cur = conn.execute(
            "SELECT pulse_date, tier, kind, headline, detail, url, published_at, companies,"
            " tickers FROM pulse_items WHERE pulse_date >= ?"
            " ORDER BY pulse_date DESC, COALESCE(tier, 4), id", (since,))
        cols = [c[0] for c in cur.description]
        items = [dict(zip(cols, r)) for r in cur.fetchall()]
        reads = {r[0]: r[1] for r in conn.execute(
            "SELECT pulse_date, read FROM pulse_reads WHERE pulse_date >= ?", (since,))}
    except Exception:                       # a book from before the pulse tables
        return {"items": [], "reads": {}}
    for it in items:
        try:
            it["companies"] = [c for c in json.loads(it.get("companies") or "[]") if c]
        except ValueError:
            it["companies"] = []
        it["tickers"] = [t for t in (it.get("tickers") or "").split(",") if t]
    return {"items": items, "reads": reads}


def _sector(src: dict, since: str) -> dict:
    """The sector news view: the pulse's items of SECTOR_DAYS, without the sector-moving
    items of the week, which lead the ranked feed."""
    recent = src.get("pulse_recent") or {}
    items = [i for i in recent.get("items") or []
             if not (i.get("tier") == 1 and (i.get("pulse_date") or "") >= since)]
    return {"label": PULSE_LABEL, "days": SECTOR_DAYS, "items": items,
            "reads": recent.get("reads") or {}}


def _pulse_items(src: dict, companies: dict, move) -> list:
    """The pulse's sector-moving items as ranked items. One is kept when it names a
    company of this group, or names no company the book covers at all (a policy or market
    item, read the same on every engine); one naming only another engine's companies is
    that engine's. The head is the pulse's words and every item says so. Its figure is
    the book's own day move for the first company it names, never a figure from the
    pulse."""
    covered = {r.get("ticker") for r in (src.get("valuation") or {}).get("companies") or []}
    out = []
    for r in src.get("pulse") or []:
        named = [t for t in (r.get("tickers") or "").split(",") if t]
        ours = [t for t in named if t in companies]
        if not ours and any(t in covered for t in named):
            continue
        day = _iso(r.get("published_at")) or _iso(r.get("pulse_date"))
        try:
            others = [c for c in json.loads(r.get("companies") or "[]") if c]
        except ValueError:
            others = []
        rows = []
        if r.get("detail"):
            rows.append(["In brief", r["detail"]])
        if others:
            rows.append(["Names", ", ".join(others)])
        rows.append(["Briefing", r.get("pulse_date")])
        first = ours[0] if ours else None
        if first:
            rows.append(["Day move", [[t, move(t, day)] for t in ours[:3]]])
        out.append({"kind": "pulse", "tag": r.get("kind") or "pulse",
                    "pulse_kind": r.get("kind"), "tickers": ours, "head": r.get("headline") or "",
                    "verbatim": False, "pulse": True, "date": day,
                    "fig_move": move(first, day) if first else None,
                    "mini": {"type": "stock", "ticker": first, "marks": [day]} if first else {},
                    "rows": rows, "url": r.get("url"), "src": PULSE_LABEL})
    return out


def _story_names(t: str, companies: dict) -> set:
    """How a headline may name a company: its ticker, the first word of its short name,
    and the initials of a name like Johnson & Johnson."""
    short = (companies.get(t) or {}).get("short") or ""
    names = {t.lower()}
    if short:
        names.add(short.split()[0].lower())
        if "&" in short:
            parts = [w for w in short.replace("&", " & ").split() if w]
            names.add("".join(w[0] if w != "&" else "&" for w in parts).lower())
    return names


def _with_pulse(pulse: list, news: list, companies: dict) -> list:
    """The pulse's items first, each replaced by the book's own item of the same story
    (a company the pulse headline names, a kind of the same story, dated within
    PULSE_MATCH_DAYS), which then carries the pulse's line; the book's other news after."""
    used: set = set()
    lead = []
    for p in pulse:
        low = (p["head"] or "").lower()
        same = PULSE_SAME.get(p.get("pulse_kind") or "", ())
        hit = None
        for i, it in enumerate(news):
            if i in used or it["kind"] not in same:
                continue
            shared = [t for t in it.get("tickers") or [] if t in p["tickers"]]
            if not any(n in low for t in shared for n in _story_names(t, companies)):
                continue
            a, b = _date(it.get("date")), _date(p.get("date"))
            if a and b and abs((a - b).days) <= PULSE_MATCH_DAYS:
                hit = i
                break
        if hit is None:
            lead.append(p)
            continue
        used.add(hit)
        item = news[hit]
        item["rows"] = list(item.get("rows") or []) + [[PULSE_LABEL, p["head"]]]
        item["pulse_url"] = p.get("url")
        item["pulse_head"] = p["head"]
        lead.append(item)
    return lead + [it for i, it in enumerate(news) if i not in used]


# --- the focus list's week -------------------------------------------------------------
def _pc(v) -> str:
    return f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v) * 100:.1f}%"


def _usd(v) -> str:
    if v is None:
        return "no free data"
    return f"${v / 1e9:.2f}bn" if abs(v) >= 1e9 else f"${v / 1e6:,.0f}mm"


OPTION_SOURCES = {"marketdata": "the daily options record (MarketData.app, a day delayed)",
                  "cboe": "the daily options record (Cboe delayed options)"}


def _quoted(move: dict) -> str | None:
    """The day a recorded move was quoted, or the day it was read where the row keeps no
    quote time. None for a live read, which is of the moment."""
    if not move.get("recorded"):
        return None
    return str(move.get("quoted_at") or move["recorded"])[:10]


def _event_row(move: dict) -> str:
    """The event's own priced move: the whole move less the share's ordinary days."""
    if move.get("move") is None:
        return "no listed options that late"
    event = move.get("event_move")
    if event is None:
        return f"not read: {move.get('why') or 'no price series'}"
    ordinary = (f"the share's ordinary moves over {move.get('sessions')} sessions to the "
                f"expiry ({move.get('ordinary_vol'):.0%} a year)")
    if event == 0:
        return f"nothing beyond {ordinary}"
    return f"±{event:.1%}, one standard deviation, after {ordinary}"


def _binary_items(src: dict, companies: dict, today: dt.date) -> list:
    """Each FDA decision or Phase 3 readout inside BINARY_DAYS, soonest first: the model's
    odds and swing a share where it prices the event, and the one standard deviation move
    the options price by the first expiry after it."""
    out = []
    for n in sorted((src.get("focus") or {}).get("near") or [], key=lambda n: n["date"]):
        t = n["ticker"]
        if t not in companies:
            continue
        name = short_event_basis(n.get("title"), None)[0] or n.get("title") or t
        what = "FDA decision" if n["regulatory"] else "Phase 3 readout"
        days = (_date(n["date"]) - today).days
        stake, move = n.get("stake") or {}, n.get("move") or {}
        parts = []
        if stake.get("per_share") is not None:
            # A swing in the company's value, so it carries the value's audit tier (R11a).
            tier = (((companies.get(t) or {}).get("model") or {}).get("tier") or {}).get("label")
            parts.append(f"the model's swing is ${stake['per_share']:.2f} a share"
                         + (f" at {stake['pos_now']:.0%} odds" if stake.get("pos_now") is not None
                            else "")
                         + (f" ({tier})" if tier else ""))
        quoted = _quoted(move)
        if move.get("move") is not None:
            event = move.get("event_move")
            parts.append((f"options price ±{event:.0%} for the event, ±{move['move']:.0%} in all"
                          if event else f"options price ±{move['move']:.0%}")
                         + f" by {_dshort(move['expiry'])}"
                         + (f", quoted {_dshort(quoted)}" if quoted else ""))
        when = (f"by the end of {_dlong(n['date'])[3:]}" if n["month"]
                else _dshort(n["date"]))
        head = f"{name} {what}, {when}" + (": " + "; ".join(parts) if parts else "")
        rows = [["Date", f"{n['date'][:7] if n['month'] else n['date']}, "
                         f"{n.get('confidence') or 'estimated'}"
                         + (", the registry's primary completion: a topline follows it, "
                            f"so the options are read to {TOPLINE_LAG_DAYS} days later"
                            if n.get("registry") else "")],
                ["What it is", n.get("title")],
                ["Model odds now", f"{stake['pos_now']:.0%}" if stake.get("pos_now") is not None
                 else "not priced: no stated legs or no model"],
                ["Model swing a share", f"${stake['per_share']:.2f}"
                 if stake.get("per_share") is not None else "no free data"],
                ["Options price", (f"±{move['move']:.0%} by the {_dlong(move['expiry'])} expiry, "
                                   f"one standard deviation at {move['iv']:.0%} volatility"
                                   + (f"; quoted {_dlong(quoted)}, read {_dlong(move['recorded'])}"
                                      if quoted else ""))
                 if move.get("move") is not None else "no listed options that late"],
                ["The event itself", _event_row(move)],
                ["Close", companies[t].get("price")]]
        out.append({"kind": "binary", "tag": "FDA date" if n["regulatory"] else "readout",
                    "tickers": [t], "head": head, "verbatim": False,
                    "fig": f"{days}d", "fig_sub": "to go", "date": n["date"],
                    "days": days, "mini": {"type": "countdown", "days": days,
                                           "of": BINARY_DAYS},
                    "rows": rows, "url": None,
                    "src": "/catalysts, catalyst stakes, " + (
                        OPTION_SOURCES.get(move.get("source"), "the daily options record")
                        if move.get("recorded") else "Cboe delayed options")})
        if len(out) >= BINARY_ITEMS:
            break
    return out


def _mover_items(src: dict, companies: dict, since: str, today: dt.date, heads: list,
                 rows: list) -> list:
    """The week's largest day moves of MOVE_MIN or more, one item, each with the
    company's news of that day where the feed holds any."""
    closes = src.get("closes") or {}
    moves = []
    for t in companies:
        series = closes.get(t) or []
        for i in range(1, len(series)):
            d, c = series[i]
            p = series[i - 1][1]
            if d < since or d > today.isoformat() or not p:
                continue
            r = c / p - 1.0
            if abs(r) >= MOVE_MIN:
                moves.append((t, d, r, p, c))
    if not moves:
        return []
    moves.sort(key=lambda m: -abs(m[2]))
    top = moves[:MOVE_ITEMS]

    def said(t, d):
        texts = [(h.get("headline") or "")[len(t) + 1:] for h in heads
                 if h.get("ticker") == t and _iso(h.get("date")) == d]
        texts += [_strip_ticker(r.get("headline"), t) for r in rows
                  if r.get("ticker") == t and _iso(r.get("date")) == d]
        return texts[0] if texts else None

    t0, d0, r0 = top[0][0], top[0][1], top[0][2]
    return [{"kind": "mover", "tag": "moves", "verbatim": False,
             "tickers": list(dict.fromkeys(m[0] for m in top)),
             "head": "; ".join(f"{t} {_pc(r)} on {_dshort(d)}" for t, d, r, _p, _c in top),
             "fig": _pc(r0), "fig_sub": "largest day", "date": d0,
             "mini": {"type": "stock", "ticker": t0, "marks": [d0]},
             "rows": [[f"{t} {_dshort(d)}", f"{p:.2f} to {c:.2f}, {_pc(r)}"
                       + (f"; that day: {said(t, d)}" if said(t, d) else "; no news on file")]
                      for t, d, r, p, c in top]
                     + ([["The rest", f"{len(moves) - len(top)} more days of {MOVE_MIN:.0%} or more"]]
                        if len(moves) > len(top) else []),
             "url": None, "src": "prices (daily closes)"}]


def _financing_items(src: dict, companies: dict) -> list:
    """Money raised in filings of the week, largest first: what was raised, how, and the
    filing that says so."""
    out = []
    for f in (src.get("focus") or {}).get("financings") or []:
        t = f["ticker"]
        if t not in companies:
            continue
        out.append({"kind": "financing", "tag": "raise", "tickers": [t], "verbatim": False,
                    "head": f"{companies[t]['short']} raised {_usd(f['amount_usd'])}"
                            + (f", {f['kind']}" if f.get("kind") else ""),
                    "fig": _usd(f["amount_usd"]), "fig_sub": "net proceeds",
                    "date": _iso(f.get("filed_date")),
                    "rows": [["Kind", f.get("kind") or "not stated"],
                             ["Closed", f.get("closed_month")],
                             ["Filed", f"{f.get('form_type') or ''} {f.get('accession') or ''}, "
                                       f"{_iso(f.get('filed_date'))}".strip()],
                             ["Filing text", f.get("evidence")]],
                    "url": None, "src": "financings (filing text)"})
        if len(out) >= FINANCING_ITEMS:
            break
    return out


_RATINGS_RE = re.compile(r"(\d+) buy, (\d+) hold, (\d+) sell")


def _street_items(src: dict, companies: dict, since: str) -> list:
    """The consensus changes of the week, one item: a mean target moved TARGET_MIN or more,
    or a change in the buy, hold and sell count, against the last reading before the week."""
    by: dict = {}
    for r in (src.get("focus") or {}).get("targets") or []:
        by.setdefault(r["ticker"], []).append(r)
    changes = []
    for t, rs in by.items():
        if t not in companies:
            continue
        before = [r for r in rs if r["as_of"] < since]
        during = [r for r in rs if r["as_of"] >= since]
        if not before or not during:
            continue
        a, b = before[-1], during[-1]
        ra, rb = _RATINGS_RE.search(a.get("note") or ""), _RATINGS_RE.search(b.get("note") or "")
        counts_a = tuple(int(x) for x in ra.groups()) if ra else None
        counts_b = tuple(int(x) for x in rb.groups()) if rb else None
        moved = (a["value"] and b["value"] and abs(b["value"] / a["value"] - 1) >= TARGET_MIN)
        recount = counts_a and counts_b and counts_a != counts_b
        if not (moved or recount):
            continue
        bits = []
        if moved:
            bits.append(f"mean target {'cut' if b['value'] < a['value'] else 'raised'} "
                        f"{abs(b['value'] / a['value'] - 1):.0%} to ${b['value']:.2f}")
        if recount:
            bits.append(f"{counts_b[0]} buy, {counts_b[1]} hold, {counts_b[2]} sell "
                        f"(was {counts_a[0]}, {counts_a[1]}, {counts_a[2]})")
        changes.append((t, ", ".join(bits), a, b, abs(b["value"] / a["value"] - 1)
                        if a["value"] and b["value"] else 0))
    if not changes:
        return []
    changes.sort(key=lambda c: -c[4])
    return [{"kind": "street", "tag": "analysts", "verbatim": False,
             "tickers": [c[0] for c in changes][:6],
             "head": "; ".join(f"{t} {text}" for t, text, *_r in changes[:3]),
             "fig": str(len(changes)), "fig_sub": "changed", "date": changes[0][3]["as_of"],
             "rows": [[t, f"${a['value']:.2f} on {_dshort(a['as_of'])} to ${b['value']:.2f} on "
                          f"{_dshort(b['as_of'])}; range ${b['low']:.0f} to ${b['high']:.0f}; "
                          f"{b.get('note') or ''}"] for t, _x, a, b, _m in changes],
             "note": "Nasdaq's consensus target and rating count, read daily.",
             "url": None, "src": "consensus_estimates (Nasdaq)"}]


def _short_items(src: dict, companies: dict, today: dt.date) -> list:
    """Short interest from the newest settlement, published inside SHORT_DAYS: the most
    shorted names as a share of shares outstanding, with the change from the settlement
    before."""
    focus = src.get("focus") or {}
    symbols = focus.get("symbols") or {}
    rows_ = []
    for t, sym in symbols.items():
        c = companies.get(t)
        series = (focus.get("short") or {}).get(sym) or []
        if not c or not series or not c.get("price") or not c.get("cap_usd_bn"):
            continue
        new = series[0]
        if (_date(new["settlement"]) or today) < today - dt.timedelta(days=SHORT_DAYS):
            continue
        shares = c["cap_usd_bn"] * 1e9 / c["price"]
        old = series[1] if len(series) > 1 else None
        rows_.append((t, new, new["shares"] / shares,
                      (new["shares"] / old["shares"] - 1) if old and old["shares"] else None))
    if not rows_:
        return []
    rows_.sort(key=lambda r: -r[2])
    day = rows_[0][1]["settlement"]
    return [{"kind": "short", "tag": "shorts", "verbatim": False,
             "tickers": [r[0] for r in rows_][:6],
             "head": f"Short interest at {_dshort(day)}: " + "; ".join(
                 f"{t} {pct:.0%} of shares, {n['days_to_cover']:.1f} days to cover"
                 if n.get("days_to_cover") is not None else f"{t} {pct:.0%} of shares"
                 for t, n, pct, _ch in rows_[:3]),
             "fig": f"{rows_[0][2]:.0%}", "fig_sub": f"{rows_[0][0]} short",
             "date": day, "mini": {"type": "pctbars",
                                   "rows": [[t, round(pct * 100)] for t, _n, pct, _c in rows_[:3]]},
             "rows": [[t, f"{n['shares']:,.0f} shares, {pct:.1%} of shares outstanding"
                          + (f", {n['days_to_cover']:.1f} days to cover" if n.get('days_to_cover')
                             is not None else "")
                          + (f", {_pc(ch)} since the settlement before" if ch is not None else "")]
                      for t, n, pct, ch in rows_],
             "note": "FINRA settlement figures through Nasdaq; shares outstanding are market "
                     "capitalisation over price, so a count is approximate to the latest close.",
             "url": None, "src": "Nasdaq short interest"}]


def _next_event(mine: list) -> dict | None:
    """A company's next dated event on the board: the first firm FDA date in the 90 days,
    else the first FDA date, else the first Phase 3, else the first dated event. A
    month-only date sorts at its month's end. None where nothing is dated."""
    ordered = sorted(mine, key=lambda e: e["date"] + ("-99" if e["month"] else ""))
    for keep in (lambda e: e["regulatory"] and e["firm"], lambda e: e["regulatory"],
                 lambda e: e.get("phase") == "p3", lambda e: True):
        hit = [e for e in ordered if keep(e)]
        if hit:
            e = hit[0]
            return {k: e.get(k) for k in ("date", "month", "firm", "confidence", "regulatory",
                                          "type", "phase", "short", "short_basis", "title")} \
                | {"name": _ev_name(e)}
    return None


def _slip_news(slips: list) -> list:
    """A company's high slips of the week as news, one per study: a study the feed moved
    more than once is one item from its first date to its last, its text saying so, and
    it is news when any of its moves was high."""
    by: dict = {}
    for x in slips:
        s = x.get("slip")
        key = s["nct"] if s else id(x)
        by.setdefault(key, []).append(x)
    out = []
    for group in by.values():
        if not any(x["high"] for x in group):
            continue
        last = max(group, key=lambda x: x["date"] or "")
        moves = [x["slip"] for x in group if x.get("slip")]
        if len(moves) > 1:
            was = min((m["was"] for m in moves), key=_first_day)
            now = max((m["now"] for m in moves), key=_first_day)
            span = _span({"was": was, "now": now, "days": (_first_day(now) - _first_day(was)).days,
                          "month": len(was) == 7 or len(now) == 7})
            text = (f"{moves[0]['nct']} completion slips {span}, to {_dlong(now)}, "
                    f"moved {len(moves)} times")
        else:
            text = last["text"]
        out.append({"kind": "slip", **{k: v for k, v in last.items() if k != "slip"},
                    "text": text, "high": True})
    return out


def _week_block(src: dict, companies: dict, events: list, today: dt.date, rows: list,
                items: list, tickers: list) -> dict:
    """What the page reads beside the ranked feed. Every rule here is independent of the
    company in focus.

    - ``grid``: every change of the week (_week_rows) by company and kind (GRID_KINDS),
      each a list of {date, text, verbatim, type}, newest first. A routine filing is left
      out and counted in ``routine_filings``. A headline deal counts once under each
      party it names; a filing folded into a deal counts under deals. An efficacy
      supplement is left out where the company's own press release of the week announces
      the same brand's approval, so one approval is one change.
    - ``kinds``: the count of each kind across the group.
    - ``news``: per company, the board's news: its deals, results and data notices, FDA
      approvals, filings and company news, and its high slips (a Phase 3 moved more than
      30 days). A filing folded into a deal is that deal, and a study that slipped twice
      in the week is one slip, first date to last (_slip_news), so neither is counted
      again. Labels, registry updates and the other slips are counted in the grid and are
      not news.
    - ``next``: per company, the board's next dated event (_next_event).
    - ``value_order``: the cohort from the most model upside to the least, the companies
      with no model value last, in market-cap order (the ribbon)."""
    since = (today - dt.timedelta(days=NEWS_DAYS)).isoformat()
    grid = {t: {k: [] for k, _l in GRID_KINDS} for t in tickers}
    folded = {(f["ticker"], f["date"], f["text"]) for it in items if it.get("kind") == "deal"
              for f in it.get("folded") or []}
    press_approved = {}
    for r in rows:
        if r.get("change_type") == "press_approval":
            press_approved.setdefault(r["ticker"], []).append((r.get("headline") or "").lower())
    routine = 0
    for r in rows:
        t, ct = r["ticker"], r.get("change_type")
        if _routine_filing(r):
            routine += 1
            continue
        kind = _GRID_OF.get(ct)
        if not kind or t not in grid:
            continue
        text, verbatim = _row_text(r)
        if ct == "efficacy_supplement":
            m = re.search(r"efficacy supplement: (.+?) approved", r.get("headline") or "")
            if m and any(m.group(1).lower() in h for h in press_approved.get(t, [])):
                continue
        fold = (t, _iso(r.get("date")), text) in folded
        entry = {"date": _iso(r.get("date")), "text": text, "verbatim": verbatim, "type": ct,
                 "high": r.get("significance") == "high", "folded": fold}
        if ct == "date_slip":
            entry["slip"] = _slip(r)
        grid[t]["deal" if fold else kind].append(entry)
    for it in items:
        if it.get("kind") == "deal" and it.get("value_usd"):
            for t in it.get("tickers") or []:
                if t in grid:
                    grid[t]["deal"].append({"date": it.get("date"), "text": it.get("head"),
                                            "verbatim": False, "type": "deal", "high": True,
                                            "folded": False})
    for t in grid:
        for k in grid[t]:
            grid[t][k].sort(key=lambda x: x["date"] or "", reverse=True)
    news = {t: sorted([{"kind": k, **x} for k in ("deal", "result", "fda", "company")
                       for x in grid[t][k] if not x["folded"]] + _slip_news(grid[t]["slip"]),
                      key=lambda x: x["date"] or "", reverse=True) for t in grid}
    for t in grid:
        for x in grid[t]["slip"]:
            x.pop("slip", None)
    nxt = {t: _next_event([e for e in events if e["ticker"] == t]) for t in tickers}
    up = {t: (companies[t].get("model") or {}).get("upside") for t in tickers}
    order = sorted([t for t in tickers if up[t] is not None], key=lambda t: -up[t]) \
        + [t for t in tickers if up[t] is None]
    return {"since": since, "to": today.isoformat(), "grid": grid,
            "kinds": {k: sum(len(grid[t][k]) for t in grid) for k, _l in GRID_KINDS},
            "kind_labels": dict(GRID_KINDS), "routine_filings": routine,
            "news": news, "next": nxt, "value_order": order}


def _lead(companies: dict, window: str) -> dict:
    us = [c["rel"][window]["own"] for c in companies.values() if c.get("region") == "US"]
    eu = [c["rel"][window]["own"] for c in companies.values() if c.get("region") == "Europe"]
    own = {t: c["rel"][window]["own"] for t, c in companies.items()
           if c["rel"][window]["own"] is not None}
    return {"us_median": _median(us), "us_n": len([v for v in us if v is not None]),
            "eu_median": _median(eu), "eu_n": len([v for v in eu if v is not None]),
            "own": own}


def assemble(src: dict, ticker: str, window: str = DEFAULT_WINDOW,
             part: str = "all") -> dict:
    """The page's payload from its sources. Pure."""
    ticker = ticker.upper()
    window = window if window in WINDOW_LABEL else DEFAULT_WINDOW
    today = _date(src["today"])
    val = src.get("valuation") or {}
    sc = val.get("scorecard") or {}
    sc_companies = sc.get("companies") or {}
    records = {r["ticker"]: r for r in val.get("companies") or []}
    cohort = [t for t in src.get("cohort") or [] if t in records]
    companies = {t: _company(records[t], sc_companies.get(t) or {}) for t in cohort}
    focal_rec = sc_companies.get(ticker) or {}
    cohort_id = focal_rec.get("cohort")
    cohort_meta = {**((sc.get("cohorts") or {}).get(cohort_id) or {}),
                   **ENGINE_COHORT.get(src.get("engine") or "", {})}
    bench_symbol, bench_words = benchmark_for(src.get("engine"))

    closes = src.get("closes") or {}
    bench = src.get("benchmark") or []
    price_date = max((c["price_as_of"] for c in companies.values() if c.get("price_as_of")),
                     default=None)
    # The benchmark over the week, on its close: the same five sessions as change_5d.
    bench_week = None
    xb = [r for r in bench if price_date and r[0] <= price_date]
    if len(xb) > 5 and xb[-6][1]:
        bench_week = {"change": xb[-1][1] / xb[-6][1] - 1.0, "from": xb[-6][0], "to": xb[-1][0]}

    trials = src.get("trials") or {}
    start, end = today, today + dt.timedelta(days=AHEAD_DAYS - 1)
    cats = src.get("catalysts") or []
    in90 = [c for c in cats if c.get("ticker") in companies and _in_ahead(c, start, end) == "in"]
    left = [c for c in cats if c.get("ticker") in companies and _in_ahead(c, start, end) == "left"]
    events = sorted((_event(c, trials) for c in in90),
                    key=lambda e: (e["date"] if not e["month"] else e["date"] + "-99", e["ticker"]))
    for t, c in companies.items():
        c["n90"] = sum(1 for e in events if e["ticker"] == t)
        slip = next((s for s in src.get("slippage") or [] if s.get("ticker") == t), None)
        c["slip"] = ({"moved": slip.get("trials_moved"), "slipped": slip.get("slipped"),
                      "pulled_in": slip.get("pulled_in"), "median_days": slip.get("median_days"),
                      "on_file": True} if slip else
                     {"moved": 0, "slipped": 0, "pulled_in": 0, "median_days": None,
                      "on_file": False})

    rel = src.get("relative") or {}
    windows = {k: {"label": lab, "xlv": (rel.get(k) or {}).get("benchmark_pct"),
                   "first": (rel.get(k) or {}).get("first_as_of"),
                   "last": (rel.get(k) or {}).get("last_as_of")} for k, lab in WINDOWS}

    fv = src.get("fair_value") or {}
    rating = fv.get("rating") if isinstance(fv.get("rating"), dict) else {}
    rar_f = src.get("rar_focal") or {}
    buckets = []
    for b in rar_f.get("buckets") or []:
        for row in b.get("covered") or []:
            buckets.append({"brand": row.get("brand_name"), "loe": row.get("loe"),
                            "basis": row.get("basis"), "revenue": row.get("revenue"),
                            "fiscal_year": row.get("fiscal_year"), "year": b.get("year")})
    year0 = f"{today.year}-01-01"
    readouts = [{"drug": r.get("drug"), "phase": r.get("phase"), "outcome": r.get("outcome"),
                 "date": _iso(r.get("event_date")), "quote": r.get("quote")}
                for r in src.get("readouts") or [] if (_iso(r.get("event_date")) or "") >= year0]
    deals = (focal_rec.get("facts") or {}).get("deals") or {}
    stakes = {}
    for r in (src.get("stakes") or {}).get("priced") or []:
        stakes[r.get("id")] = {"priced": True, "per_share": _finite(r.get("per_share")),
                               "share_swing_usd_m": _finite(r.get("share_swing"))}
    for r in (src.get("stakes") or {}).get("unpriced") or []:
        stakes[r.get("id")] = {"priced": False, "per_share": None,
                               "missing": r.get("missing") or []}
    focal_events = [{**e, "stake": stakes.get(e["id"])} for e in events
                    if e["ticker"] == ticker]
    focal = {
        "ticker": ticker,
        "name": (companies.get(ticker) or {}).get("name") or ticker,
        "short": (companies.get(ticker) or {}).get("short") or ticker,
        "fair_value": {"ok": bool(fv.get("ok")), "price_date": fv.get("price_date"),
                       "close": fv.get("close"),
                       "lenses": [{"key": l.get("key"), "lens": l.get("lens"), "low": l.get("low"),
                                   "mid": l.get("mid"), "high": l.get("high"),
                                   "basis": l.get("basis")} for l in fv.get("lenses") or []],
                       "rating": {**{k: rating.get(k) for k in (
                           "rating", "value_today", "low_today", "high_today", "forward_12m",
                           "forward_low", "forward_high", "upside_12m", "cost_of_equity",
                           "model_rating", "rated", "not_rated", "band")},
                           "tier": _tier(rating.get("tier") or fv.get("tier"))},
                       "tier": _tier(fv.get("tier"))},
        "loe_first": buckets[:3],
        "readouts": readouts,
        "pillars": {p: {"score": (v or {}).get("score"), "median": (v or {}).get("median")}
                    for p, v in (focal_rec.get("pillars") or {}).items()},
        "positives": [{"text": p.get("text"), "source": p.get("source")}
                      for p in focal_rec.get("positives") or []],
        "negatives": [{"text": p.get("text"), "source": p.get("source")}
                      for p in focal_rec.get("negatives") or []],
        "deals": {"n": deals.get("n"), "count_text": deals.get("count_text"),
                  "chip": deals.get("chip")},
        "note_rate": note_rate_move(src.get("note")),
        "events": focal_events,
        # A stake is the model's arithmetic until the gate odds are shown calibrated
        # (odds_calibration, R7): the line the events' stakes are shown with.
        "calibration": src.get("calibration"),
        "approvals": [{**a, "application_type": application_type(a.get("application_number"))}
                      for a in src.get("approvals") or [] if a.get("ticker") == ticker],
    }
    medians = dict(cohort_meta.get("medians") or {})
    if src.get("engine") in ENGINE_COHORT:
        # The scorecard's medians are of its own cohort (Capricor scores among the
        # clinical-stage names). The page's group is the list, so the score cell's median
        # is of the companies drawn beside it; the pillar medians stay the scorecard's,
        # since each pillar is scored against that cohort.
        medians["score"] = _median([(c.get("score") or {}).get("score")
                                    for c in companies.values()])
    out = {
        "schema": SCHEMA, "complete": bool(val.get("complete", True)) and bool(cohort),
        "ticker": ticker, "window": window, "today": today.isoformat(),
        "price_date": price_date, "windows": windows,
        "cohort": {"id": cohort_id, "label": cohort_meta.get("label"),
                   "noun": cohort_meta.get("noun"), "n": len(cohort),
                   "medians": medians},
        "tickers": sorted(cohort, key=lambda t: -(companies[t]["cap_usd_bn"] or 0)),
        "companies": companies, "focal": focal, "bench_week": bench_week,
        "closes": {t: closes.get(t) or [] for t in cohort}, "benchmark": bench,
        "benchmark_symbol": src.get("benchmark_symbol") or bench_symbol,
        "benchmark_label": bench_words, "market": src.get("market") or [],
        "market_symbol": MARKET_LABEL,
    }
    rar = {r["ticker"]: r for r in src.get("rar") or []}
    for t, c in companies.items():
        r = rar.get(t) or {}
        c["loe"] = {"share_5y": r.get("share_5y"), "at_risk_5y_usd": r.get("at_risk_5y_usd"),
                    "priced_total_usd": r.get("priced_total_usd")}
        if t not in (src.get("ira") or {}):
            continue
        iv = (src.get("ira") or {}).get(t) or {}
        ex = iv.get("exposure") or {}
        seen, selected = set(), []
        for s in iv.get("selected") or []:
            key = (s.get("brand"), s.get("ipay"))
            if key in seen:
                continue
            seen.add(key)
            selected.append({"brand": s.get("brand"), "ipay": s.get("ipay"),
                             "ceiling_cut": s.get("ceiling_cut")})
        c["ira"] = {"share": ex.get("share"), "part_d_spending": ex.get("part_d_spending"),
                    "revenue_usd": ex.get("revenue_usd"), "spending_years": ex.get("spending_years"),
                    "selected": selected, "reason": iv.get("reason") or ex.get("reason")}
    if part == "focal":
        return out

    since = (today - dt.timedelta(days=NEWS_DAYS)).isoformat()
    news = _news(src.get("headlines") or [], src.get("changes") or [], cohort, since)
    for t, c in companies.items():
        c["news"] = news.get(t) or []

    lane_end = _add_months(today, LANE_MONTHS)
    lane_events = [_event(c, trials) for c in cats if c.get("ticker") in companies
                   and _in_ahead(c, today, lane_end) == "in"]
    approvals = [{**a, "application_type": application_type(a.get("application_number"))}
                 for a in src.get("approvals") or [] if a.get("ticker") in companies]

    markets = src.get("markets") or {}
    paths = src.get("paths") or {}
    reporters: dict = {}
    for t in cohort:
        reporters.setdefault(companies[t].get("currency"), []).append(t)
    mk = {"rates": [{**r, "label": RATE_LABEL.get(r.get("series"), r.get("series")),
                     "path": (paths.get("rates") or {}).get(r.get("series")) or []}
                    for r in markets.get("rates") or []],
          "fx": [{**f, "path": (paths.get("fx") or {}).get(f.get("base")) or [],
                  "reporters": reporters.get(f.get("base")) or []}
                 for f in markets.get("fx") or []],
          "benchmarks": markets.get("benchmarks") or [], "days": markets.get("days")}

    events_policy = []
    for r in src.get("changes") or []:
        if r.get("kind") != "policy" or r.get("ticker") not in companies:
            continue
        text = r.get("headline") or ""
        if r.get("change_type") == "ira_selected":
            m = re.search(r"IPAY (\d{4}): (.+)$", text)
            events_policy.append({"date": _iso(r.get("date")), "ticker": r["ticker"],
                                  "kind": "selected",
                                  "drug": m.group(2).strip() if m else None,
                                  "year": int(m.group(1)) if m else None})
        elif r.get("change_type") == "ira_deselected":
            m = re.search(r"deselected (.+?) from Medicare", text)
            events_policy.append({"date": _iso(r.get("date")), "ticker": r["ticker"],
                                  "kind": "deselected",
                                  "drug": m.group(1).split(";")[0].strip() if m else None,
                                  "year": None})
    policy_items = [{**p, "short": policy_short(p)} for p in src.get("policy") or []]
    # The week across the group: one set of rows, the ranked feed over it, then the grid,
    # the board's news and next dates and the ribbon's order. None of it reads the company
    # in focus.
    week_rows = _week_rows(src.get("changes") or [], companies, since, today.isoformat())
    week_items = _week_items(src, companies, events, today, week_rows)

    out.update({
        "lead": {k: _lead(companies, k) for k, _l in WINDOWS},
        "events": events, "events_left_off": len(left),
        "events_window": {"start": start.isoformat(), "end": end.isoformat()},
        "week_items": week_items,
        "week": _week_block(src, companies, events, today, week_rows, week_items,
                            out["tickers"]),
        "week_since": since,
        "sector": _sector(src, since),
        "lanes": {"start": f"{today.year}-01-01", "end": lane_end.isoformat(),
                  "events": lane_events, "approvals": approvals},
        "markets": mk,
        "policy": {"items": policy_items, "events": events_policy},
    })
    return out


def build(ticker: str = "AZN", window: str = DEFAULT_WINDOW, today: dt.date | None = None,
          db_path=None, part: str = "all") -> dict | None:
    """The payload for one company in focus, or None for a ticker the book does not hold."""
    ticker = (ticker or "").upper()
    conn = db.get_connection(db_path)
    try:
        known = conn.execute("SELECT 1 FROM companies WHERE ticker = ?", (ticker,)).fetchone()
    finally:
        conn.close()
    if not known:
        return None
    src = read_sources(ticker, today=today, db_path=db_path, part=part)
    return json.loads(json.dumps(assemble(src, ticker, window, part=part), default=str),
                      parse_constant=lambda _c: None)
