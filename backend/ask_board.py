"""The Ask tab's opening questions, the picture beside an answer, and what can be read.

The Ask box used to open on three starters and a blank line. It opens now on the questions
a reader of this company usually has, each with the one figure that answers it and a small
picture, so the tab says something before a word is typed.

Everything here is taken from the desk tools' own reads (``mcp_tools``), the same ones the
model answers from. Nothing is worked out beyond a sum a reader could do on the page: a
stake split at its odds, a share as a percentage. No model is used, so the opening screen is
the same with no key set.

A picture is drawn by the page from ``ex``, a small payload cut from one read. The model
never draws and never supplies a figure for a picture. ``exhibit`` picks the picture for an
answer from the reads that answer was made from, and from no other.

Each question belongs to a builder (``CARDS``). A builder that has nothing to say returns
None and the question is not offered: a company with nothing on sale is not asked about its
patents, and one that funds itself is not asked how long its cash lasts.
"""

from __future__ import annotations

import datetime as dt
import re
from concurrent.futures import ThreadPoolExecutor, wait

import mcp_tools
from universe_command import short_company

# What a read rests on, and the tab that shows the same thing in full.
SOURCES = {
    "lens_universe": ("the list of covered companies", "Universe"),
    "lens_company": ("our model on the close", "Forecast"),
    "lens_asset": ("our model and its inputs", "Forecast"),
    "lens_whatif": ("our model, run again", "Forecast"),
    "lens_sensitivity": ("our model, run again", "Forecast"),
    "lens_breakpoints": ("our model, solved backwards", "Forecast"),
    "lens_gates": ("trial registry, filings, published odds", "Catalysts"),
    "lens_as_of": ("the recorded calls", "Key insights"),
    "lens_why_moved": ("the recorded calls and their inputs", "Key insights"),
    "lens_track_record": ("our calls, scored later", "Universe"),
    "lens_street": ("Nasdaq consensus, closing prices", "Comps"),
    "lens_runway": ("latest filed balance sheet and cash flow", "Financials"),
    "lens_revenue_at_risk": ("Orange Book, Purple Book, annual reports", "Portfolio"),
    "lens_evidence": ("filings, registry, labels, press", "Key insights"),
    "lens_indication": ("trial registry and approvals", "Comps"),
    "lens_changes": ("releases, registry, daily pulse", "Key insights"),
    "lens_calendar": ("registry and company dates", "Catalysts"),
    "lens_base_rates": ("published success rates", "Catalysts"),
    "lens_comparable_readouts": ("filings, releases, closing prices", "Catalysts"),
    "lens_positioning": ("short interest, options, Form 4, Form 13F", "Holdings"),
    "lens_insiders": ("SEC Form 4", "Key insights"),
    "lens_holders": ("SEC Form 13F", "Key insights"),
    "lens_portfolio": ("your own account", "Holdings"),
    "lens_theses": ("the thesis log", "Universe"),
    "lens_log_thesis": ("the thesis log", "Universe"),
}

# The reads each opening question is answered from, made before the model is asked.
READS = {
    "company": ("lens_company", {}),
    "breakpoints": ("lens_breakpoints", {}),
    "gates": ("lens_gates", {}),
    "runway": ("lens_runway", {}),
    "loe": ("lens_revenue_at_risk", {}),
    "street": ("lens_street", {}),
    "changes": ("lens_changes", {"days": 30}),
    "holders": ("lens_holders", {}),
    "insiders": ("lens_insiders", {}),
    "moves": ("lens_comparable_readouts", {}),
}
BOOK_READS = {"all_gates": ("lens_gates", {}), "record": ("lens_track_record", {})}
READ_S = 45          # the longest the board waits for its reads
SLOW_S = 8           # and for the two that ask an outside source
CARDS_A_COMPANY = 7

ENGINES = {"pharma": "big pharma", "biotech": "biotech", "cellgene": "cell and gene"}
OTHER_ENGINE = "biopharma"
SIGN = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}


# --- small things ---------------------------------------------------------------------
_SHORT = {"31-valent pneumococcal conjugate vaccine": "VAX-31",
          "cemacabtagene ansegedleucel": "Cema-cel",
          "nexiguran ziclumeran": "Nex-z", "lonvoguran ziclumeran": "Lonvo-z"}
_CODE = re.compile(r"\(([A-Z]{2,6}-?\d{2,5}[A-Z]?)\)")


def drug_name(name) -> str:
    """A drug by the name its company uses, as the Universe tab prints it
    (frontend/universe_board_view.drug_name, held to this one by a test)."""
    text = re.sub(r"[®™]", "", str(name or "")).strip()
    text = re.sub(r"^(?:Drug|Biological):?\s+", "", text)
    known = re.match(r"^also known as ([^)\s]+)\)?$", text, re.I)
    if known:
        return known.group(1)
    plain = re.sub(r"\s*\(.*", "", text).strip() or text
    if plain.lower() in _SHORT:
        return _SHORT[plain.lower()]
    code = _CODE.search(text)
    if code and len(plain) > 16:
        return code.group(1)
    if plain.isupper() and len(plain) > 4 and not re.search(r"\d", plain):
        plain = plain.title()
    return plain[:1].upper() + plain[1:]


def _rows(table) -> list:
    rows = table.get("rows") if isinstance(table, dict) else table
    return [r for r in rows or [] if isinstance(r, dict)]


def _count(rows) -> int:
    """How many rows a list held before a desk tool cut it."""
    more = re.match(r"\[(\d+) more rows cut\]", str(rows[-1])) if rows else None
    return len(_rows(rows)) + (int(more.group(1)) if more else 0)


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _day(text) -> dt.date | None:
    """A date as written, a month or a bare year at its first day."""
    text = str(text or "")
    for whole in (text[:10], text[:7] + "-01", text[:4] + "-01-01"):
        try:
            return dt.date.fromisoformat(whole)
        except ValueError:
            continue
    return None


def _said(day: dt.date | None) -> str:
    return f"{day.day} {day:%b %Y}" if day else ""


def when(row: dict) -> str:
    """The date of an event at the width it was given: a day, a quarter, a half."""
    day, width = _day(row.get("expected_date")), row.get("date_confidence")
    if not day:
        return "no date"
    if width == "half":
        return f"H{1 if day.month < 7 else 2} {day.year}"
    if width == "quarter":
        return f"Q{(day.month + 2) // 3} {day.year}"
    if width == "confirmed" and len(str(row.get("expected_date"))) >= 10:
        return _said(day)
    if len(str(row.get("expected_date"))) == 4:
        return str(day.year)
    return f"{day:%b %Y}"


def _pct(value, places=0) -> str:
    return f"{value * 100:.{places}f}%"


def money(value, currency="USD") -> str:
    """An amount as a card prints it: $1.13bn, $90.5m, $40,000."""
    sign = SIGN.get(currency or "USD", f"{currency} ")
    size = abs(value)
    minus = "-" if value < 0 else ""
    if size >= 1e10:
        return f"{minus}{sign}{size / 1e9:.1f}bn"
    if size >= 1e9:
        return f"{minus}{sign}{size / 1e9:.2f}bn"
    if size >= 1e6:
        return f"{minus}{sign}{size / 1e6:.1f}m"
    return f"{minus}{sign}{size:,.0f}"


def odds_only(display) -> str:
    """"46% (40-52%)" as the odds alone, for a column of them."""
    return str(display or "").split(" (")[0]


# --- the reads ------------------------------------------------------------------------
_TRADE = re.compile(r"\s+(?:Therapeutics|Pharmaceuticals?|Pharma|Biopharma|Biosciences|"
                    r"Biotherapeutics|Biopharmaceuticals|Oncology)$", re.I)


class Reads:
    """The desk tools' reads for one company, each made once and only when wanted.

    ``given`` is what an answer has already read, so its picture is cut from the same
    payload the model saw."""

    def __init__(self, ticker: str, fetch, today: dt.date | None = None):
        self.ticker = (ticker or "").strip().upper()
        self._ask = fetch
        self.today = today or dt.date.today()
        self._held: dict = {}
        self.broken: set = set()

    def fetch(self, method, path, params=None, body=None):
        """The API, remembering what did not answer: a tool that softens a failed part
        still leaves the screen short of it. A 404 is an answer, and short interest is
        Nasdaq's to give or not."""
        try:
            status, payload = self._ask(method, path, params, body)
        except Exception:
            self.broken.add(path)
            raise
        if status >= 500 and not path.endswith("/positioning"):
            self.broken.add(path)
        return status, payload

    def give(self, tool: str, args: dict, data) -> None:
        self._held[_key(tool, args)] = data

    def tool(self, tool: str, args: dict):
        """A read's payload, or None where it could not be made."""
        key = _key(tool, args)
        if key not in self._held:
            try:
                self._held[key] = mcp_tools.call(tool, args, self.fetch)
            except Exception:             # a read that fails takes its question with it
                self._held[key] = None
        return self._held[key]

    def args(self, name: str) -> dict:
        if name in BOOK_READS:
            return dict(BOOK_READS[name][1])
        return {"ticker": self.ticker, **READS[name][1]}

    def get(self, name: str) -> dict:
        tool = (BOOK_READS.get(name) or READS.get(name))[0]
        return self.tool(tool, self.args(name)) or {}

    def raw(self, path: str, **params):
        """A read of the API no desk tool makes: a picture's dots, a list's names."""
        key = path + repr(sorted(params.items()))
        if key not in self._held:
            try:
                status, payload = self.fetch("GET", path, params or None, None)
                self._held[key] = payload if status < 400 else None
            except Exception:
                self._held[key] = None
        return self._held[key]

    def company(self) -> dict:
        rows = self.raw("/companies")
        return next((c for c in rows if isinstance(c, dict)
                     and c.get("ticker") == self.ticker), {}) if isinstance(rows, list) else {}

    def name(self) -> str:
        """The company as a question says it: "Dyne", not "Dyne Therapeutics"."""
        name = short_company(self.company().get("name") or self.get("company").get("name"),
                             self.ticker)
        short = _TRADE.sub("", name).strip()
        return short if len(short) > 3 and short != "United" else name

    def currency(self) -> str:
        return self.company().get("reporting_currency") or "USD"

    def sells(self) -> bool:
        return (self.company().get("stage") or "") != "clinical"


def _key(tool: str, args: dict) -> str:
    return tool + repr(sorted((k, str(v)) for k, v in (args or {}).items()))


# --- the pictures ---------------------------------------------------------------------
_LEVERS = {"every discount rate": "discount rate", "launch productivity": "research payback",
           "every growth fade": "years of growth", "every revenue ceiling": "sales ceiling",
           "LOE year": "exclusivity ends", "near-term growth": "sales growth",
           "probability of success": "odds of approval"}


def _lever_words(lever: dict, value) -> str:
    key, kind = lever.get("key"), lever.get("kind")
    if not _num(value):
        return "none"
    if key in ("pos", "revenue_growth_pct", "discontinuation_pct"):
        return f"{value * 100:.0f}%"
    if kind == "price" and value < 1:         # in millions a patient a year, sign left off
        return f"{value * 1e3:,.0f}k" if value >= 0.01 else f"{value * 1e6:,.0f}"
    if key == "launch_rate":
        return f"{value:.3f}"
    if kind == "rate":
        return f"{value * 100:.2f}%"
    if kind == "year":
        return f"{value:.0f}"
    if kind == "years":
        return f"{value:.1f}y"
    if kind == "scale":
        return f"{value:.2f}×"
    return f"{value:,.0f}" if abs(value) >= 100 else f"{value:.3g}"


def ex_levers(r: Reads):
    got = r.get("breakpoints")
    rows = []
    for x in _rows(got.get("levers")):
        if not _num(x.get("break")) or not _num(x.get("distance")):
            continue
        if x.get("lever") == "uncapped growth fade":
            continue
        rows.append({"n": "Every product" if x.get("scope") == "company"
                     else drug_name(x.get("name")),
                     "l": _LEVERS.get(x.get("lever"), x.get("lever")),
                     "a": _lever_words(x, x.get("model")), "b": _lever_words(x, x["break"]),
                     "d": round(x["distance"], 3), "e": x.get("evidence") or "not graded"})
    if not got.get("ok") or not rows:
        return None
    return {"kind": "levers", "title": "How far one input must move, alone, to reach the price",
            "rows": rows[:7]}


def _legs(row: dict, shares) -> tuple | None:
    """What a success and a failure each add to our value a share."""
    if not (_num(shares) and shares and all(_num(row.get(k)) for k in
                                            ("rnpv_success", "rnpv_now", "rnpv_failure"))):
        return None
    share = row.get("share") if _num(row.get("share")) else 1
    each = share * 1e6 / shares
    return ((row["rnpv_success"] - row["rnpv_now"]) * each,
            (row["rnpv_failure"] - row["rnpv_now"]) * each)


def ex_gates(r: Reads):
    got = r.get("gates")
    rows = []
    for x in _rows(got.get("priced")):
        legs = _legs(x, got.get("diluted_shares"))
        # A row whose success is worth less than its failure is an input to look at, not a
        # stake to draw.
        if not legs or not _num(x.get("per_share")) or x["per_share"] <= 0:
            continue
        rows.append({"n": drug_name(x.get("asset_name")), "w": when(x),
                     "up": round(legs[0], 2), "dn": round(legs[1], 2),
                     "o": odds_only(x.get("p_gate_display") or x.get("pos_now_display")),
                     "per": round(x["per_share"], 2)})
    rows.sort(key=lambda x: -x["per"])
    return {"kind": "gates", "title": "Change in our value a share", "rows": rows[:6]} \
        if rows else None


def _implied(r: Reads) -> list:
    rows = [x for x in _rows(r.get("gates").get("market_implied"))
            if _num(x.get("p_book")) and _num(x.get("p_mkt")) and _num(x.get("span"))
            and 0 < x["p_book"] < 1 and x["span"] > 0 and _day(x.get("expected_date"))
            and not x.get("due_passed")]
    newest = max((x.get("as_of") or "" for x in rows), default="")
    return sorted((x for x in rows if (x.get("as_of") or "") == newest),
                  key=lambda x: str(x["expected_date"]))[:4]


def ex_odds(r: Reads):
    rows = [{"n": drug_name(x.get("asset_name")), "w": when(x),
             "m": round(x["p_mkt"] * 100, 1),
             "ms": ("over 100%" if x["p_mkt"] > 1 else "below 0%" if x["p_mkt"] < 0
                    else odds_only(x.get("p_mkt_display"))),
             "b": round(x["p_book"] * 100, 1), "bs": odds_only(x.get("p_book_display")),
             "up": round(x["span"] * (1 - x["p_book"]), 2),
             "dn": round(-x["span"] * x["p_book"], 2)} for x in _implied(r)]
    return {"kind": "odds", "title": "Odds it works: in the price, and ours",
            "rows": rows} if rows else None


def _event_words(event: dict, drugs: dict) -> tuple:
    """("DYNE-251 FDA decision", "f") for a dated event on the cash line."""
    title = str(event.get("title") or "")
    drug = drugs.get(title)
    if not drug:
        head = re.sub(r"^Phase [\w/]+, ", "", title)
        named = re.match(r"(.+?)(?: \([^)]*\))? (?:PDUFA|decision)\b", head)
        drug = drug_name(named.group(1)) if named else " ".join(head.split()[:3]).strip(",;")
    if "PDUFA" in (event.get("catalyst_type") or "") or "decision" in (event.get("catalyst_type") or ""):
        return f"{drug} FDA decision", "f"
    phase = re.match(r"Phase [\w/]+", title)
    return f"{drug} {phase.group(0) if phase else 'readout'}", "p"


def ex_runway(r: Reads):
    got = r.get("runway").get("runway") or {}
    months, cash, start = got.get("runway_months"), got.get("available"), got.get("cash_as_of")
    if not (_num(months) and _num(cash) and _day(start)) or months > 60 or cash <= 0:
        return None
    gates = r.get("gates")
    drugs = {x.get("title"): drug_name(x.get("asset_name"))
             for part in ("priced", "unpriced") for x in _rows(gates.get(part))
             if x.get("title") and x.get("asset_name")}
    events, seen = [], set()
    ahead = list(got.get("catalysts_in_runway") or [])
    if isinstance(got.get("next_catalyst"), dict):
        ahead.append(got["next_catalyst"])
    for x in sorted((e for e in ahead if isinstance(e, dict) and _day(e.get("expected_date"))),
                    key=lambda e: str(e["expected_date"])):
        words, tone = _event_words(x, drugs)
        day = _day(x["expected_date"])
        if words in seen or day < r.today:
            continue
        seen.add(words)
        events.append([day.isoformat(), f"{words}, {when(x)}", tone])
    return {"kind": "runway", "title": "Cash against the dates it has to reach",
            "start": _day(start).isoformat(), "from": _said(_day(start)),
            "months": round(months, 1), "cash": round(cash / 1e6, 1),
            "sign": SIGN.get(r.currency(), r.currency() + " "),
            "today": r.today.isoformat(), "ev": events[:4]}


def _whatif_asset(r: Reads):
    """The unlaunched drug with the largest stake, and the odds to try on it: the first ten
    at least ten points above ours."""
    marketed = {x.get("asset_id") for x in _rows(r.get("company").get("assets"))
                if x.get("is_marketed")}
    for x in sorted(_rows(r.get("gates").get("priced")),
                    key=lambda x: -(x.get("per_share") or 0)):
        now = x.get("pos_now")
        if (x.get("asset_id") in marketed or not _num(now) or not 0.02 < now <= 0.85
                or not (x.get("per_share") or 0) > 0):
            continue
        return x, min(0.95, int(now * 10 + 1.9999) / 10)
    return None, None


def ex_whatif(r: Reads, asset_id=None, name=None, pick=None):
    """A drug's value at each odds from nought to one, every point a run of the model."""
    band = None
    if asset_id is None:
        row, pick = _whatif_asset(r)
        if not row:
            return None
        asset_id, name = row["asset_id"], row.get("asset_name")
    row = next((x for x in _rows(r.get("company").get("assets"))
                if x.get("asset_id") == asset_id), {})
    name = drug_name(name or row.get("name"))
    said = re.search(r"\((\d+)-(\d+)%\)", str(row.get("pos_display") or ""))
    if said:
        band = [int(said.group(1)) / 100, int(said.group(2)) / 100]
    path = f"/companies/{r.ticker}/forecast/{asset_id}/whatif"
    points, base = [], None
    with ThreadPoolExecutor(max_workers=6) as pool:
        asked = [(p, pool.submit(r.raw, path, scenario="base", pos=p))
                 for p in sorted({round(i / 20, 2) for i in range(21)} | {round(pick or 0, 4)})]
        for odds, future in asked:
            got = future.result()
            if not isinstance(got, dict) or not got.get("ok", True):
                return None
            varied, base = got.get("varied") or {}, got.get("base") or base
            if not _num(varied.get("rnpv")) or "pos" in (got.get("ignored") or {}):
                return None
            points.append([odds, round(varied["rnpv"], 1)])
    if not base or not _num(base.get("pos")) or not _num(base.get("rnpv")) or base["rnpv"] <= 0:
        return None
    return {"kind": "whatif", "title": f"{name}, our value at different odds", "name": name,
            "pts": points, "base": [round(base["pos"], 4), round(base["rnpv"], 1)],
            "pick": round(pick if pick is not None else base["pos"], 4), "band": band,
            "asset_id": asset_id, "sign": SIGN.get(r.currency(), r.currency() + " ")}


def ex_loe(r: Reads):
    got = r.get("loe").get("by_year")
    if not isinstance(got, dict) or not got.get("revenue_at_risk"):
        return None
    rows, running = [], got.get("cumulative_share") or {}
    for bucket in _rows(got.get("buckets")):
        if bucket.get("year") == "later" or not _num(bucket.get("year")):
            continue
        parts = sorted((c for c in _rows(bucket.get("covered")) if _num(c.get("revenue"))),
                       key=lambda c: -c["revenue"])
        share = running.get(str(bucket["year"]))
        rows.append({"y": bucket["year"], "c": round(share * 100) if _num(share) else None,
                     "p": [[str(c.get("brand_name") or c.get("generic_name")).split(" (")[0],
                            round(c["revenue"] / 1e9, 3)] for c in parts]})
    if not rows:
        return None
    year = (got.get("company_reported") or {}).get("fiscal_year")
    return {"kind": "loe", "now": r.today.year, "rows": rows,
            "title": f"{year or 'Latest'} sales by the year protection ends, "
                     f"{SIGN.get(got.get('currency'), str(got.get('currency') or '') + ' ')}bn"}


def _target(r: Reads) -> dict:
    street = r.get("street").get("street")
    for x in _rows(street):
        if x.get("metric") == "PriceTarget" and isinstance(x.get("street"), dict) \
                and _num(x["street"].get("value")):
            return x["street"]
    return {}


def _gated(r: Reads) -> bool:
    """Whether the street's own figures set too much of our value to compare the two."""
    return bool((r.get("company").get("provenance") or {}).get("gated"))


def _rating(r: Reads) -> dict:
    return (r.get("company").get("fair_value") or {}).get("rating") or {}


def ex_ranges(r: Reads):
    target, close = _target(r), r.get("company").get("close")
    if not target or not _num(close):
        return None
    rows = [["Analysts", target.get("low"), target["value"], target.get("high"), "a"]]
    ours = _rating(r)
    if not _gated(r) and all(_num(ours.get(k)) for k in
                             ("forward_low", "forward_12m", "forward_high")):
        rows.append(["Novatalis", ours["forward_low"], ours["forward_12m"],
                     ours["forward_high"], "n"])
    for lens in (r.get("company").get("fair_value") or {}).get("lenses") or []:
        if isinstance(lens, dict) and lens.get("key") == "pe_ntm" \
                and all(_num(lens.get(k)) for k in ("low", "mid", "high")):
            rows.append(["Peers' P/E, today", lens["low"], lens["mid"], lens["high"], "c"])
            break
    rows = [[n] + [round(v if _num(v) else mid, 2) for v in (low, mid, high)] + [tone]
            for n, low, mid, high, tone in rows]
    return {"kind": "ranges", "title": "A share, in 12 months unless marked", "rows": rows,
            "close": round(close, 2)}


_KINDS = {"status_change": ("Trial", "d"), "readout_landed": ("Result", "u"),
          "data readout": ("Date", "m"), "date_slip": ("Dates", "m"),
          "new_indication": ("Label", "b"), "press_data_readout": ("Result", "u"),
          "press_deal": ("Deal", "f"), "deal": ("Deal", "f"), "pulse_deal": ("Deal", "f"),
          "pulse_approval": ("FDA", "b"), "new_approval": ("FDA", "b"),
          "pulse_readout": ("Result", "u"), "new_filing": ("Filing", "m"),
          "management_change": ("People", "f")}
_BAD = re.compile(r"\b(terminated|withdrawn|suspended|discontinu\w*|did not meet|missed|"
                  r"fail\w*|complete response letter|rejects?|rejected|clinical hold|halts?)\b", re.I)
# Two kinds the list leaves out: a stored figure restated and a rate moved are the book's
# housekeeping, not the company's month.
_SKIP = ("revenue_restatement", "rate_move")


def _headline(row: dict, ticker: str, name: str) -> str:
    """A change as a line of a list: the ticker and the arrow taken out."""
    text = str(row.get("headline") or "").strip()
    text = re.sub(rf"^{re.escape(ticker)}:?\s+", "", text)
    status = re.match(r"trial (NCT\d+): status (.+?) -> (.+)$", text)
    if status:
        return f"{status.group(1)} is now {status.group(3).strip().lower()}"
    moved = re.match(r"trial (NCT\d+)\S* .*?(\d{4}-\d\d(?:-\d\d)?) -> (\d{4}-\d\d(?:-\d\d)?)", text)
    if moved:
        first, then = _day(moved.group(2)), _day(moved.group(3))
        word = "slips to" if then and first and then > first else "moves up to"
        return f"{moved.group(1)} {word} {then:%b %Y}, from {first:%b %Y}"
    text = re.sub(rf"^{re.escape(name)}[\w .,&]* \({re.escape(ticker)}\)\s+", "", text)
    text = re.split(r"; (?:recorded against|no priced gate)", text)[0]
    text = text.replace(" -> ", " to ")
    return mcp_tools._clip(text[:1].upper() + text[1:], 200).replace(" [cut]", "…")


def ex_log(r: Reads):
    feed = r.get("changes").get("feed") or {}
    rows = [x for x in _rows(feed) if x.get("change_type") not in _SKIP and x.get("headline")]
    rows.sort(key=lambda x: (x.get("significance") != "high",
                             x.get("change_type") == "date_slip"))
    chosen, seen, name = [], set(), r.name()
    for x in rows:
        said = _headline(x, r.ticker, name)
        if said.lower()[:60] in seen:
            continue
        seen.add(said.lower()[:60])
        kind, tone = _KINDS.get(x.get("change_type"),
                                (str(x.get("change_type") or "News").replace("press_", "")
                                 .replace("pulse_", "").replace("_", " ").capitalize()[:8], "m"))
        if _BAD.search(said):
            tone = "d"
        elif x.get("change_type") == "status_change":
            tone = "m"
        day = _day(x.get("date"))
        chosen.append([day.isoformat() if day else "", f"{day.day} {day:%b}" if day else "",
                       kind, said, tone])
        if len(chosen) == 7:
            break
    chosen.sort(key=lambda c: c[0], reverse=True)
    return {"kind": "log", "title": "The month, newest first",
            "rows": [c[1:] for c in chosen]} if chosen else None


_FUNDS = {"FMR LLC": "FMR (Fidelity)", "STATE STREET CORP": "State Street"}
_FUND_TAIL = re.compile(
    r"[ ,]+(?:(?:INVESTMENTS?|ASSET|CAPITAL|PORTFOLIO|PRICE)[ ]+)?(?:MANAGEMENT|ADVISORS?|"
    r"ADVISERS?|PARTNERS|HOLDINGS?|GROUP|INVESTORS|INC\.?|LLC|L\.?L\.?C\.?|L\.?P\.?|LLP|LTD\.?|"
    r"CORP\.?|CO\.?|PLC|N\.?A\.?|S\.?A\.?|/[A-Z]{2}/?).*$", re.I)


def fund_name(name) -> str:
    """A manager as a row prints it: "WELLINGTON MANAGEMENT GROUP LLP" reads Wellington."""
    name = str(name or "").strip()
    if name in _FUNDS:
        return _FUNDS[name]
    short = _FUND_TAIL.sub("", name).strip(" ,&") or name
    if short.isupper() and len(short) > 4:
        short = " ".join(w if len(w) <= 3 and w not in ("AND", "OF", "THE") else w.title()
                         for w in short.split())
    return short


def ex_holders(r: Reads):
    got = r.get("holders")
    rows = []
    for x in _rows(got.get("top"))[:8]:
        if not _num(x.get("shares")):
            continue
        before = x.get("previous_shares") if _num(x.get("previous_shares")) else None
        rows.append({"n": fund_name(x.get("manager")), "s": round(x["shares"] / 1e6, 2),
                     "p": None if before is None else round(before / 1e6, 2),
                     "d": None if before is None else round((x["shares"] - before) / 1e6, 2)})
    # Two of one house's managers can file apart: they keep the words that tell them apart.
    names = [row["n"] for row in rows]
    for row, x in zip(rows, _rows(got.get("top"))):
        if names.count(row["n"]) > 1:
            row["n"] = " ".join(str(x.get("manager") or "").title().split()[:3])
    period, before = _day(got.get("period")), _day(got.get("previous_period"))
    return {"kind": "holders", "title": "Largest reported holders, million shares",
            "at": _said(period), "was": _said(before), "rows": rows} if rows else None


def ex_moves(r: Reads):
    got = r.get("moves")
    stats = {x.get("outcome"): x for x in _rows(got.get("summary"))}
    rows = []
    for outcome in ("positive", "negative"):
        window = ((stats.get(outcome) or {}).get("windows") or {}).get("after_1d") or {}
        if not _num(window.get("median")):
            return None
        rows.append({"o": outcome, "n": stats[outcome].get("readouts"),
                     "c": stats[outcome].get("companies"),
                     **{k: round((window.get(k) if _num(window.get(k)) else window["median"]) * 100, 1)
                        for k in ("worst", "median", "best")}})
    whole = r.raw("/comparable-readouts", ticker=r.ticker, limit=100) or {}
    dots = [{"o": x.get("outcome"), "v": round(x["abnormal"]["after_1d"] * 100, 1),
             "n": f"{x.get('ticker')} {x.get('drug') or 'unnamed'}", "d": x.get("event_date")}
            for x in _rows(whole.get("comparables")) + _rows(whole.get("own"))
            if _num((x.get("abnormal") or {}).get("after_1d"))]
    return {"kind": "comps", "title": "Share move on the news, against the "
            f"{got.get('benchmark') or 'sector'} fund", "rows": rows,
            "dots": [dict(t) for t in dict.fromkeys(tuple(d.items()) for d in dots)]}


def ex_built(r: Reads):
    company, rating = r.get("company"), _rating(r)
    classes = (company.get("provenance") or {}).get("classes") or {}
    rows = [{"n": str(v.get("words") or k).capitalize(), "v": round(v.get("per_share") or 0, 2),
             "k": k} for k, v in sorted(classes.items()) if isinstance(v, dict)]
    if not any(x["v"] for x in rows) or not all(
            _num(rating.get(k)) for k in ("low_today", "value_today", "high_today", "close")):
        return None
    return {"kind": "prov", "title": "What sets the revenue behind our value, a share",
            "rows": rows, "low": round(rating["low_today"], 2),
            "mid": round(rating["value_today"], 2), "high": round(rating["high_today"], 2),
            "close": round(rating["close"], 2)}


def _soon(r: Reads) -> tuple:
    rows = [x for x in _rows(r.get("all_gates").get("single_gate_names"))
            if _num(x.get("share")) and x["share"] > 0 and _day(x.get("expected_date"))
            and _num(x.get("p_book")) and 0 < x["p_book"] < 1 and not x.get("due_passed")]
    newest = max((x.get("as_of") or "" for x in rows), default="")
    # To the end of the third month ahead: from 29 December, to 31 March.
    after = r.today.year * 12 + r.today.month + 3
    last = dt.date(after // 12, after % 12 + 1, 1) - dt.timedelta(days=1)
    return sorted((x for x in rows if (x.get("as_of") or "") == newest
                   and r.today <= _day(x["expected_date"]) <= last),
                  key=lambda x: (str(x["expected_date"]), -x["share"])), last


def ex_soon(r: Reads):
    rows, last = _soon(r)
    return {"kind": "soon", "title": f"Dates to {last.day} {last:%B}, share of our value at stake",
            "rows": [{"t": x["ticker"], "n": drug_name(x.get("asset_name")), "w": when(x),
                      "s": round(x["share"] * 100), "o": odds_only(x.get("p_book_display"))}
                     for x in rows[:8]]} if rows else None


def ex_record(r: Reads):
    got = r.get("record").get("gate_odds_calibration") or {}
    brier = got.get("brier") or {}
    if not all(_num(brier.get(k)) for k in ("constant", "book", "table")):
        return None
    return {"kind": "brier", "title": "Average squared miss, lower is better",
            "rows": [["A constant", round(brier["constant"], 3)],
                     ["Our odds", round(brier["book"], 3)],
                     ["Published table", round(brier["table"], 3)]]}


# --- the questions --------------------------------------------------------------------
def _card(ident, group, question, figure, words, ex, reads) -> dict:
    return {"id": ident, "g": group, "q": question, "fig": figure, "sub": words, "ex": ex,
            "reads": list(reads)}


def _their(name: str) -> str:
    return name + ("'" if name.endswith("s") else "'s")


def card_price(r: Reads):
    ex, got = ex_levers(r), r.get("breakpoints")
    ours, close = got.get("equity_per_share"), got.get("close")
    if not ex or not (_num(ours) and _num(close)):
        return None
    if r.sells():
        question = f"What does the {close:.2f} price assume about {r.name()}?"
    else:
        question = (f"What would {'bring' if ours > close else 'lift'} our value "
                    f"{'down ' if ours > close else ''}to {close:.2f}?")
    return _card("price", "Value", question, f"{ours:.2f}", "our value today", ex,
                 ("breakpoints", "company"))


def card_readouts(r: Reads):
    ex = ex_gates(r)
    return _card("readouts", "Readouts", f"Which readouts move {r.name()} most?",
                 f"{ex['rows'][0]['per']:.2f}", "a share, the largest", ex,
                 ("gates",)) if ex else None


def card_next(r: Reads):
    ex = ex_odds(r)
    if not ex:
        return None
    n, first = len(ex["rows"]), ex["rows"][0]
    inside = 0 <= first["m"] <= 100
    count = {1: "event", 2: "two events", 3: "three events", 4: "four events"}[n]
    return _card("next", "Readouts", f"What does the price assume about {_their(r.name())} next "
                 f"{count}?", first["ms"] if inside else first["bs"],
                 "odds in the price" if inside else "our odds", ex, ("gates",))


def card_funded(r: Reads):
    ex = ex_runway(r)
    if not ex:
        return None
    question = (f"Is {r.name()} funded through its next readout?" if ex["ev"]
                else f"How long does {_their(r.name())} cash last?")
    return _card("funded", "Cash", question, f"{ex['months']:.1f}", "months of cash", ex,
                 ("runway",))


def card_whatif(r: Reads):
    ex = ex_whatif(r)
    if not ex:
        return None
    at = dict((p, v) for p, v in ex["pts"])[ex["pick"]]
    change = at / ex["base"][1] - 1
    card = _card("whatif", "Value", f"What is {ex['name']} worth at {ex['pick'] * 100:.0f}% odds?",
                 f"{change * 100:+.0f}%", f"against our {ex['base'][0] * 100:.0f}%", ex, ())
    card["tools"] = [["lens_whatif", {"ticker": r.ticker, "asset_id": ex["asset_id"],
                                      "pos": ex["pick"]}],
                     ["lens_asset", {"ticker": r.ticker, "asset_id": ex["asset_id"]}]]
    return card


def card_loe(r: Reads):
    ex = ex_loe(r)
    if not ex:
        return None
    at = ex["rows"][min(4, len(ex["rows"]) - 1)]
    if at["c"] is None:
        return None
    year = ((r.get("loe").get("by_year") or {}).get("company_reported") or {}).get("fiscal_year")
    return _card("loe", "Business", f"How much of {_their(r.name())} sales lose protection by "
                 f"{at['y']}?", f"{at['c']}%", f"of {year} sales" if year else "of sales", ex,
                 ("loe",))


def card_street(r: Reads):
    ex = ex_ranges(r)
    if not ex:
        return None
    question = (f"What do analysts say about {r.name()}?" if _gated(r)
                else f"How far are we from the analysts on {r.name()}?")
    return _card("street", "Market", question, f"{_target(r)['value']:.2f}", "average target",
                 ex, ("street", "company"))


def card_changed(r: Reads):
    ex, total = ex_log(r), (r.get("changes").get("feed") or {}).get("total")
    return _card("changed", "News", f"What changed at {r.name()} this month?", f"{total:,}",
                 "changes in 30 days", ex, ("changes",)) if ex and _num(total) else None


def _insider_sales(r: Reads):
    market = ((r.get("insiders").get("summary") or {}).get("open_market") or {})
    return (market.get("sales") or {}).get("value")


def card_holders(r: Reads):
    ex, sold = ex_holders(r), _insider_sales(r)
    if not ex:
        return None
    if _num(sold) and sold >= 5e6:
        return _card("holders", "Market", f"Who has been buying and selling {r.name()}?",
                     money(sold), "insider sales", ex, ("insiders", "holders"))
    count = r.get("holders").get("holders")
    return _card("holders", "Market", f"Who holds {r.name()}, and are insiders dealing?",
                 f"{count:,}", "reported holders", ex,
                 ("holders", "insiders")) if _num(count) else None


def card_moves(r: Reads):
    ex = ex_moves(r)
    if not ex:
        return None
    group = ENGINES.get((r.get("moves").get("filters") or {}).get("engine"), OTHER_ENGINE)
    return _card("moves", "Readouts", f"How have {group} shares moved on results?",
                 f"{ex['rows'][1]['median']:+.1f}%", "median on a failure", ex, ("moves",))


def card_built(r: Reads):
    ex, company = ex_built(r), r.get("company")
    if not ex:
        return None
    tier = (company.get("tier") or {}).get("tier")
    if _rating(r).get("rating"):
        return _card("built", "Value", f"What is our value of {r.name()} built on?",
                     f"{ex['mid']:.2f}", "our value today", ex, ("company",))
    figure, words = ((f"{company['provenance'].get('c_per_share') or 0:.2f}", "a share set by brokers")
                     if _gated(r) else (f"Tier {tier}", "reliability"))
    return _card("built", "Value", f"Why is {r.name()} not rated?", figure, words, ex,
                 ("company",))


def card_soon(r: Reads):
    ex = ex_soon(r)
    if not ex:
        return None
    rows, last = _soon(r)
    return _card("soon", "Whole book", f"Which companies face a make-or-break date by {last:%B}?",
                 str(len({x["ticker"] for x in rows})), "companies", ex, ("all_gates",))


def card_record(r: Reads):
    ex, got = ex_record(r), r.get("record").get("gate_odds_calibration") or {}
    return _card("record", "Whole book", "How good have our odds been so far?",
                 str(got.get("n")), "resolved", ex, ("record",)) if ex and got.get("n") else None


CARDS = {"price": card_price, "readouts": card_readouts, "next": card_next,
         "funded": card_funded, "whatif": card_whatif, "loe": card_loe,
         "street": card_street, "changed": card_changed, "holders": card_holders,
         "moves": card_moves, "built": card_built}
BOOK_CARDS = {"soon": card_soon, "record": card_record}
SELLER = ("price", "readouts", "loe", "street", "changed", "holders", "moves", "built",
          "funded", "next", "whatif")
BURNING = ("price", "funded", "next", "loe", "street", "holders", "moves", "changed", "built",
           "readouts", "whatif")
CLINICAL = ("funded", "next", "whatif", "price", "moves", "holders", "built", "street",
            "changed", "readouts")


def _order(r: Reads) -> tuple:
    if not r.sells():
        return CLINICAL
    months = (r.get("runway").get("runway") or {}).get("runway_months")
    return BURNING if _num(months) and months <= 60 else SELLER


def _soft(build, r: Reads):
    """A card, or None: a payload in a shape nobody foresaw loses one question, not the
    screen."""
    try:
        return build(r)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, ZeroDivisionError):
        return None


# --- what can be read -----------------------------------------------------------------
def coverage(r: Reads, offered: dict, options=None, short=None, holdings: bool = False) -> list:
    """What the reads hold on this company and how old it is, gaps named: [{n, s, v, off,
    q, t}], ``q`` the opening question that uses it and ``t`` the tool that reads it."""
    out = []

    def add(name, tool, words, q=None, off=False, source=None):
        out.append({"n": name, "s": source or SOURCES[tool][0], "v": words, "t": tool,
                    "off": off, "q": q if q in offered else None})

    company, gates = r.get("company"), r.get("gates")
    add("Our value and range", "lens_company", _said(_day(company.get("price_date"))) or "none",
        "price", not _num((company.get("fair_value") or {}).get("equity_per_share")))
    levers = _count(r.get("breakpoints").get("levers"))
    add("What the price needs", "lens_breakpoints", f"{levers} inputs" if levers else "none",
        "price", not levers)
    priced = (gates.get("priced") or {}).get("total") or 0
    dated = priced + ((gates.get("unpriced") or {}).get("total") or 0)
    add("Readouts and decisions", "lens_gates", f"{priced} of {dated} priced" if dated
        else "none dated", "next" if "next" in offered else "readouts", not dated)
    cash = _day((r.get("runway").get("runway") or {}).get("cash_as_of"))
    add("Cash and spend", "lens_runway", _said(cash) or "none on file", "funded", not cash)
    at_risk = (r.get("loe").get("by_year") or {})
    dated = at_risk.get("products_at_risk") if isinstance(at_risk, dict) else None
    add("Exclusivity and sales", "lens_revenue_at_risk",
        f"{dated} product{'' if dated == 1 else 's'}" if dated else
        "nothing on sale" if not r.sells() else "no date on file", "loe", not dated)
    target = _target(r)
    add("Analysts", "lens_street", _said(_day(target.get("as_of"))) or "no target", "street",
        not target)
    holders = r.get("holders")
    count = holders.get("holders") if holders.get("available") else None
    add("Fund holdings", "lens_holders", f"{count:,} managers, {_day(holders.get('period')):%-d %b}"
        if count and _day(holders.get("period")) else "not a 13F security" if holders else "none",
        "holders", not count)
    seen = r.get("insiders").get("coverage") or {}
    forms, latest = seen.get("filings_opened"), _day(seen.get("latest_filed"))
    add("Insider dealing", "lens_insiders", f"{forms} forms, to {latest.day} {latest:%b}"
        if forms and latest else "no forms", "holders", not forms)
    past = r.get("moves").get("comparables_on_file")
    add("Past results", "lens_comparable_readouts", f"{past} readouts" if past else "none",
        "moves", not past)
    changed = (r.get("changes").get("feed") or {}).get("total")
    add("What changed", "lens_changes", f"{changed or 0} in 30 days", "changed", not changed)
    quoted = [day for e in _rows((options or {}).get("events")) for row in (e.get("rows") or [])[-1:]
              for day in [_day(row.get("quoted_at"))] if day]
    add("Options", "lens_positioning", f"{len(quoted)} date{'' if len(quoted) == 1 else 's'}, "
        f"to {max(quoted).day} {max(quoted):%b}" if quoted else "none on file", None, not quoted,
        "option quotes, by day")
    if short is not None:
        interest = short.get("short_interest") or {}
        settled = _day(interest.get("as_of") or interest.get("settlement_date"))
        add("Short interest", "lens_positioning", _said(settled) or "none came back", None,
            not settled, "Nasdaq")
    if not holdings:
        out.append({"n": "Your holdings", "s": "your own account", "v": "kept from the model",
                    "t": None, "off": True, "q": None})
    return out


# --- the board ------------------------------------------------------------------------
def _gather(r: Reads) -> bool:
    """Make the board's reads side by side. False where one had not come back in time."""
    jobs = [lambda n=n: r.get(n) for n in list(READS) + list(BOOK_READS)]
    jobs += [lambda: r.raw("/companies"), lambda: r.raw(f"/companies/{r.ticker}/implied"),
             lambda: r.raw("/comparable-readouts", ticker=r.ticker, limit=100)]
    pool = ThreadPoolExecutor(max_workers=8)
    asked = [pool.submit(job) for job in jobs]
    done, late = wait(asked, timeout=READ_S)
    pool.shutdown(wait=False, cancel_futures=True)
    return not late


def _short_interest(r: Reads):
    """Short interest is asked of Nasdaq as it is wanted, and Nasdaq does not always
    answer: the board waits a little and says nothing of it where it is late."""
    pool = ThreadPoolExecutor(max_workers=1)
    asked = pool.submit(r.raw, f"/companies/{r.ticker}/positioning", parts="short")
    done, _ = wait([asked], timeout=SLOW_S)
    pool.shutdown(wait=False, cancel_futures=True)
    return (asked.result() or {}) if done else None


def board(ticker: str, fetch, today: dt.date | None = None, holdings: bool = False) -> dict:
    """The opening screen for one company: {ticker, name, cards, coverage, complete}."""
    r = Reads(ticker, fetch, today)
    with ThreadPoolExecutor(max_workers=2) as pool:
        whole, short = pool.submit(_gather, r), pool.submit(_short_interest, r)
        whole, short = whole.result(), short.result()
    cards = []
    for ident in _order(r):
        card = _soft(CARDS[ident], r)
        if card:
            cards.append(card)
        if len(cards) == CARDS_A_COMPANY:
            break
    cards += [c for c in (_soft(build, r) for build in BOOK_CARDS.values()) if c]
    for card in cards:
        card.pop("tools", None)
        card["reads"] = [mcp_tools.BY_NAME[t]["title"] for t, _ in wanted(card["id"], r)]
    failed = [n for n in list(READS) + list(BOOK_READS) if not r.get(n)]
    return {"ticker": r.ticker, "name": r.name(), "cards": cards,
            "coverage": coverage(r, {c["id"]: c for c in cards},
                                 r.raw(f"/companies/{r.ticker}/implied"), short, holdings),
            "complete": whole and not failed and not r.broken, "failed": failed, "today": r.today.isoformat()}


def wanted(card: str, r: Reads) -> list:
    """The (tool, args) an opening question is answered from, or nothing for a card that is
    not one or cannot be made for this company."""
    if card == "whatif":
        made = _soft(card_whatif, r)
        return [tuple(t) for t in made["tools"]] if made else []
    reads = {"price": ("breakpoints", "company"), "readouts": ("gates",), "next": ("gates",),
             "funded": ("runway", "gates"), "loe": ("loe",), "street": ("street", "company"),
             "changed": ("changes",), "holders": ("holders", "insiders"), "moves": ("moves",),
             "built": ("company",), "soon": ("all_gates",), "record": ("record",)}.get(card, ())
    return [((BOOK_READS.get(n) or READS[n])[0], r.args(n)) for n in reads]


# --- the picture beside an answer -----------------------------------------------------
_PICTURES = {"price": ex_levers, "readouts": ex_gates, "next": ex_odds, "funded": ex_runway,
             "whatif": ex_whatif, "loe": ex_loe, "street": ex_ranges, "changed": ex_log,
             "holders": ex_holders, "moves": ex_moves, "built": ex_built, "soon": ex_soon,
             "record": ex_record}
# The picture each read can carry, the most particular read first.
_BY_TOOL = (("lens_breakpoints", ("price",)), ("lens_revenue_at_risk", ("loe",)),
            ("lens_runway", ("funded",)), ("lens_gates", ("next", "readouts")),
            ("lens_comparable_readouts", ("moves",)), ("lens_street", ("street",)),
            ("lens_insiders", ("holders",)), ("lens_holders", ("holders",)),
            ("lens_changes", ("changed",)), ("lens_track_record", ("record",)),
            ("lens_company", ("built",)))


def exhibit(steps: list, fetch, card: str | None = None, today: dt.date | None = None):
    """The picture for an answer, cut from the reads it was made from. None where none of
    them draws one, or where the answer read several companies and no one of them is it."""
    good = [s for s in steps if s.get("ok")]
    tickers = {str((s.get("args") or {}).get("ticker") or "").upper() for s in good} - {""}

    def reads(ticker):
        r = Reads(ticker, fetch, today)
        for s in good:
            if str((s.get("args") or {}).get("ticker") or "").upper() == ticker:
                r.give(s["tool"], s.get("args") or {}, s.get("data"))
        return r

    def draw(name, r, **kw):
        return _soft(lambda x: _PICTURES[name](x, **kw), r)

    tried = [s for s in good if s["tool"] == "lens_whatif"
             and _num((s.get("args") or {}).get("pos"))]
    if tried:
        args = tried[0]["args"]
        ex = draw("whatif", reads(str(args.get("ticker")).upper()),
                  asset_id=args.get("asset_id"), pick=args["pos"])
        if ex:
            return ex
    if card in BOOK_CARDS:
        return draw(card, reads(""))
    if len(tickers) > 1:
        return None
    ticker = next(iter(tickers), "")
    r = reads(ticker)
    made = {s["tool"] for s in good}
    if card in _PICTURES and card != "whatif" and ticker:
        ex = draw(card, r)
        if ex:
            return ex
    for tool, names in _BY_TOOL:
        if tool not in made:
            continue
        if not ticker:
            names = {"lens_gates": ("soon",), "lens_track_record": ("record",)}.get(tool, ())
        for name in names:
            ex = draw(name, r)
            if ex:
                return ex
    return None


def step_words(step: dict, names: dict) -> str:
    """What a read was asked for, in words: "DYN, DYNE-101, 60% odds"."""
    said = []
    for key, value in (step.get("args") or {}).items():
        if value in (None, ""):
            continue
        if key == "asset_id":
            said.append(names.get(value) or f"asset {value}")
        elif key == "pos" and _num(value):
            said.append(f"{value * 100:.0f}% odds")
        elif key == "days":
            said.append(f"{value} days")
        elif key == "limit":
            continue
        elif isinstance(value, list):
            said.append(", ".join(str(v) for v in value))
        elif key in ("ticker", "kind", "date", "query", "theme", "engine", "contains", "phase",
                     "outcome", "start", "end"):
            said.append(str(value))
        else:
            said.append(f"{key.replace('_', ' ')} {value}")
    return ", ".join(said) or "the whole book"
