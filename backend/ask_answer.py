"""An answer from the Ask box, laid out, with every figure traced to its read.

The model answers in words. What makes the words worth reading is that each figure in them
is one the book holds, and the model is only told to keep to that. This checks it. Every
figure in an answer is looked for in the reads the answer was made from, by its value at the
precision it is written to, and carries back the field it was found in. A figure no read
holds is marked: it may be the model's own arithmetic (a difference, a share of a price) or
it may be wrong, and the page says which reads to look in rather than guessing between them.

The check is of the figure and not of the sentence. It says a value of that size is in that
read under that name, which a reader can compare with what the sentence claims. It cannot
say the sentence is right.

No model is used here and nothing is changed: the text on the page is the text that came
back, cut into runs.
"""

from __future__ import annotations

import re

GAP = re.compile(r"^\W*not in these reads\W*\s*", re.I)
_MONTHS = {m: i + 1 for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split())}
_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
_DATE = re.compile(rf"\b(?:(\d{{1,2}}) )?({_MONTH})(?: (\d{{1,2}}),)? ((?:19|20)\d\d)\b"
                   r"|\b((?:19|20)\d\d)-(\d\d)(?:-(\d\d))?\b")
_FIGURE = re.compile(
    r"(?<![\w.,/-])(?P<sign>[+\-\u2212])?(?P<cur>US\$|[$€£¥]|(?:USD|EUR|GBP|DKK|CHF|JPY|SEK) )?"
    r"(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?P<dec>\.\d+)?"
    r"(?P<to>\s?[-\u2013]\s?\d+(?:\.\d+)?(?=\s?%))?"
    r"(?P<unit>\s?(?:%|percent\b|bn\b|billion\b|mm\b|m\b|million\b|k\b|thousand\b|×|x\b))?"
    r"(?![\w]|-[A-Za-z]|\.\d|,\d{3})")
_UNITS = {"%": "%", "percent": "%", "bn": "bn", "billion": "bn", "m": "m", "mm": "m",
          "million": "m", "k": "k", "thousand": "k", "×": "", "x": ""}
# A number after one of these words names a thing and is not a figure.
_NAMES = re.compile(r"\b(?:phase|tier|type|part|form|item|cohort|stage|section|day|week|note|"
                    r"study|trial|top|first|next|last)\s*$", re.I)
# Fields the book keeps in millions of the company's currency.
_MILLIONS = re.compile(r"npv|swing|peak|musd|terminal|pv_|contribution|revenue_by_year|delta|"
                       r"^low$|^high$|^base$|^value$", re.I)
_PERCENT = re.compile(r"pct|percent", re.I)

_FIELDS = {
    "close": "Close", "price": "Close", "equity_per_share": "Our value today",
    "value_today": "Our value today", "fair_value": "Our value today",
    "low_today": "Our range, low", "high_today": "Our range, high",
    "forward_12m": "Our value in 12 months", "forward_low": "In 12 months, low",
    "forward_high": "In 12 months, high", "gap_per_share": "Gap to our value",
    "model": "ours", "break": "at the price", "p_book": "our odds", "p_mkt": "odds in the price",
    "p_gate": "odds it works", "p_gate_published": "published odds",
    "shown": "counted", "share_5y": "Share of sales gone in five years", "net_value": "Net value",
    "min_gates": "Readouts needed before we say more", "p_book_published": "published odds", "p_gate_display": "odds it works",
    "p_book_display": "our odds", "p_mkt_display": "odds in the price",
    "pos": "odds of approval", "pos_now": "odds of approval",
    "pos_display": "odds of approval", "pos_now_display": "odds of approval",
    "pos_success": "odds after a success", "pos_failure": "odds after a failure",
    "pos_success_display": "odds after a success", "pos_failure_display": "odds after a failure",
    "per_share": "a share", "span": "success to failure, a share",
    "rnpv_now": "value now", "rnpv_success": "value if it works",
    "rnpv_failure": "value if it fails", "rnpv": "value", "rnpv_change": "Change on our value",
    "npv": "value before odds", "wacc": "discount rate", "peak_revenue": "peak sales",
    "peak_year": "peak year", "loe_year": "exclusivity ends", "loe": "exclusivity ends",
    "expected_date": "date", "runway_months": "Months of cash", "available": "Cash and investments",
    "cash": "Cash and investments", "cash_only": "Cash alone", "burn_annual": "Spend, 12 months",
    "cash_as_of": "Balance sheet date", "cash_out": "Cash runs out",
    "rd_annual": "R&D, 12 months", "p_raise_12m": "Chance of a raise, 12 months",
    "extra_shares_12m": "Extra shares, expected", "n": "count", "holders": "Managers holding it",
    "period": "Period", "previous_period": "Period before", "shares": "shares",
    "previous_shares": "shares, quarter before", "change_shares": "change in shares",
    "top_ten_share": "Top ten, share of reported", "share_of_reported": "share of reported",
    "new": "New holders", "added": "Added", "cut": "Cut", "sold_out": "Sold out",
    "revenue": "sales", "cumulative_share": "Running share of sales",
    "share_by_year": "Share of sales", "products_at_risk": "Products with a date",
    "priced_total": "Sales on file by product", "median": "median", "worst": "worst",
    "best": "best", "readouts": "Readouts", "companies": "Companies",
    "event_date": "result date", "after_1d": "day move", "low": "low", "high": "high",
    "c_share": "Share of our value set by brokers", "c_per_share": "Value set by brokers' figures",
    "gate": "Limit before a value is not a view", "band": "Band for a call",
    "cost_of_equity": "Cost of equity", "total": "count", "implied_move": "move priced to expiry",
    "expiry": "options expiry", "quoted_at": "quoted", "date": "date", "headline": "news",
    "as_of": "as of", "price_date": "Close date", "transaction_date": "date",
    "first": "first dealt", "last": "last dealt", "value": "value", "audit": "Audited on",
    "constant": "a constant", "book": "our odds", "table": "the published table",
    "passed": "Passed", "pass_rate": "Pass rate", "mean_odds": "Our average odds",
}
_ROW_NAMES = ("asset_name", "brand_name", "generic_name", "drug", "name", "manager", "owner",
              "lens", "words", "metric", "outcome", "event", "title", "ticker")
# A count is named by what it counts.
_COUNTS = {"expected_raise": "Past cases", "unpriced": "Readouts without a value",
           "priced": "Readouts with a value", "gate_odds_calibration": "Readouts resolved"}
_PARENTS = {"purchases": "Insider purchases", "sales": "Insider sales", "positive": "Success",
            "negative": "Failure", "brier": "Score", "after_1d": "day move",
            "after_1w": "week after", "after_1m": "month after", "runup_1m": "month before",
            "runup_3m": "three months before", "expected_raise": "", "unpriced": "Without a value", "feed": "Changes", "varied": "as asked",
            "base": "ours"}


# --- the read, as a list of its leaves ------------------------------------------------
def _leaves(node, path=(), row="", depth=0):
    """(path, key, the row's own name, value) for every scalar in a read."""
    if depth > 9:
        return
    if isinstance(node, dict):
        named = next((str(node[k]) for k in _ROW_NAMES
                      if isinstance(node.get(k), str) and node[k].strip()), "")
        if named and node.get("lever"):
            named = f"{named}, {node['lever']}"
        if named and node.get("metric") and node.get("period"):
            named = f"{node['metric']} {node['period']}"
        for key, value in node.items():
            yield from _leaves(value, path + (str(key),), named or row, depth + 1)
    elif isinstance(node, list):
        for value in node:
            yield from _leaves(value, path, row, depth + 1)
    elif node is not None and not isinstance(node, bool):
        yield path, path[-1] if path else "", row, node


def _humane(key: str) -> str:
    return _FIELDS.get(key) or key.replace("_", " ").strip()


def label(path: tuple, row: str) -> str:
    """The field a figure was found in, in words: "DYNE-101, odds of approval"."""
    key = path[-1] if path else ""
    parent = next((_PARENTS[p] for p in reversed(path[:-1]) if _PARENTS.get(p)), "")
    field = _humane(key)
    if key in ("n", "total", "count"):
        counted = next((_COUNTS[p] for p in reversed(path[:-1]) if p in _COUNTS), None)
        if counted:
            return counted
    if re.fullmatch(r"(19|20)\d\d", key):
        field = f"{_humane(path[-2]) if len(path) > 1 else ''} {key}".strip()
    if key in ("model", "break") and "," in row:
        from ask_board import _LEVERS
        name, lever = row.rsplit(", ", 1)
        words = _LEVERS.get(lever, lever)
        # One input moved for the whole company is named by the input alone.
        whole = lever.startswith("every") or lever == "launch productivity"
        said = f"{words}, {field}" if whole else f"{_drug(name)}, {words}, {field}"
        return said[:1].upper() + said[1:]
    named = row and not re.fullmatch(r"[A-Z]{2,6}", row)   # a ticker names nobody's row
    words = [_drug(row)] if named and key in _ROW_FIELDS else []
    words += [parent] if parent and parent.lower() not in field.lower() else []
    words.append(field[:1].lower() + field[1:] if words and field[1:2].islower() else field)
    said = ", ".join(w for w in words if w)
    return said[:1].upper() + said[1:]


_ROW_FIELDS = {"p_book", "p_mkt", "p_gate", "p_gate_display", "p_book_display", "p_mkt_display",
               "pos", "pos_now", "pos_display", "pos_now_display", "pos_success", "pos_failure",
               "pos_success_display", "pos_failure_display", "per_share", "span", "rnpv_now",
               "rnpv_success", "rnpv_failure", "wacc", "peak_revenue", "peak_year", "loe_year",
               "loe", "expected_date", "shares", "previous_shares", "change_shares", "revenue",
               "event_date", "after_1d", "low", "high", "value", "share_of_reported",
               "transaction_date", "first", "last", "transactions", "share", "v", "mid",
               "implied_move", "expiry", "median", "worst", "best", "readouts", "companies",
               "quoted_at", "rnpv_share"}


def _drug(name: str) -> str:
    from ask_board import drug_name, fund_name
    short = drug_name(name)
    if short.lower() in _PARENTS:
        return _PARENTS[short.lower()]
    # A manager files in capitals; so does a drug's code, which has a number in it.
    return (fund_name(name) if name.isupper() and not re.search(r"\d", name) else short)[:60]


# --- matching -------------------------------------------------------------------------
def _words(text) -> set:
    return {w for w in re.findall(r"[a-z][a-z0-9]{2,}", str(text).lower().replace("_", " "))}


_SAME = {"odds": {"pos", "book", "mkt", "probability"}, "sales": {"revenue"},
         "discount": {"wacc"}, "rate": {"wacc"}, "target": {"pricetarget"}, "price": {"close"},
         "cash": {"available", "runway"}, "burn": {"burn"}, "spending": {"burn"},
         "spent": {"burn"}, "spend": {"burn"}, "bought": {"purchases"}, "sold": {"sales"},
         "success": {"positive"}, "successes": {"positive"}, "win": {"positive"},
         "failure": {"negative"}, "failures": {"negative"}, "exclusivity": {"loe"},
         "raise": {"raise"}, "months": {"months"}, "analysts": {"pricetarget"},
         "options": {"implied", "options"}, "brokers": {"share"}, "constant": {"constant"},
         "value": {"value", "equity", "rnpv"}, "managers": {"holders", "manager"},
         "peak": {"peak"}, "needs": {"break"}, "falls": {"break"}, "ours": {"model"}}


def _context(text: str, start: int, end: int) -> tuple:
    """The words of the sentence a figure is in, and those right beside it."""
    a = max((m.end() for m in re.finditer(r"[.!?]\s|\n", text[:start])), default=0)
    after = re.search(r"[.!?]\s|\n|$", text[end:])
    whole, near = text[a:end + after.start()], text[max(a, start - 45):end + 40]

    def grown(words):
        return words | {s for w in words for s in _SAME.get(w, ())}
    return grown(_words(whole)), grown(_words(near)), whole.lower()


def _score(path, row, whole, near, sentence) -> float:
    field = _words(" ".join(path[-3:]))
    score = 2.0 * len(field & near) + 0.8 * len(field & whole)
    if row:
        named = _words(row)
        hit = len(named & whole)
        # A row about another drug is a worse home for a figure than no row at all.
        score += 3.0 * min(hit, 2) if hit else -1.0
        code = re.search(r"\(([\w-]+)\)", row)
        if code and code.group(1).lower() in sentence:
            score += 4
    return score - 0.05 * len(path)


def _scales(unit: str, key: str) -> tuple:
    if unit == "%":
        return (1.0,) if _PERCENT.search(key) else (100.0,)
    if unit == "bn":
        return (1e-9, 1e-3) if _MILLIONS.search(key) else (1e-9,)
    if unit == "m":
        return (1e-6, 1.0) if _MILLIONS.search(key) else (1e-6,)
    if unit == "k":
        return (1e-3, 1e3) if "price" in key or key in ("model", "break") else (1e-3,)
    return (1.0,)


def _parse_date(m) -> tuple | None:
    if m.group(4):
        month = _MONTHS.get(m.group(2)[:3].lower())
        day = m.group(1) or m.group(3)
        return int(m.group(4)), month, int(day) if day else None
    return int(m.group(5)), int(m.group(6)), int(m.group(7)) if m.group(7) else None


def _find(test, leaves, context):
    best = None
    for at, read in enumerate(leaves):
        for path, key, row, value in read:
            near = test(key, value)
            if near is None:
                continue
            score = _score(path, row, *context) - near - 0.3 * at
            if best is None or score > best[0]:
                best = (score, at, path, row)
    return best


def _date_test(year, month, day):
    want = f"{year}-{month:02d}" + (f"-{day:02d}" if day else "")

    def test(key, value):
        if not isinstance(value, str) or want not in value:
            return None
        # A field that is the date beats a sentence that mentions it.
        return 0.0 if len(value) <= 19 else 3.0
    return test


def _figure_test(text, number, places, unit, currency):
    plain = text.replace("\u2212", "-").replace("\u2013", "-").strip()

    def test(key, value):
        if isinstance(value, str):
            # Odds and ranges are held as words as well ("46% (40-52%)"), and so is a
            # figure quoted from a filing.
            if unit == "%" or currency or "." in plain or "," in plain:
                at = re.search(rf"(?<![\d.,]){re.escape(plain.lstrip('+-'))}(?![\d]|\.\d)", value)
                return (0.0 if len(value) < 60 else 3.0) if at else None
            return None
        size = abs(float(value))
        for scale in _scales(unit, key):
            off = abs(size * scale - number)
            if off <= 0.5001 * 10 ** -places:
                return 0.0
        return None
    return test


def figures(text: str, reads: list) -> list:
    """Every figure in ``text``, in order: {start, end, text, read, label, found}. ``reads``
    is the payload of each read, in the order they were made; ``read`` is an index into it.

    A small whole number with no unit ("two of the 12 inputs") is left as a word where no
    read holds it, since it is as often a count the sentence makes for itself."""
    leaves = [list(_leaves(read)) for read in reads]
    out, taken = [], []

    def add(start, end, test, loose):
        said = text[start:end]
        best = _find(test, leaves, _context(text, start, end))
        if best is None and loose:
            return
        out.append({"start": start, "end": end, "text": said, "found": best is not None,
                    "read": best[1] if best else None,
                    "label": label(best[2], best[3]) if best else None})

    for m in _DATE.finditer(text):
        taken.append((m.start(), m.end()))
        parts = _parse_date(m)
        if parts and parts[1]:
            add(m.start(), m.end(), _date_test(*parts), True)
    for m in _FIGURE.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in taken):
            continue
        unit = _UNITS.get((m.group("unit") or "").strip(), "")
        currency, whole = m.group("cur"), m.group("int")
        number = float(whole.replace(",", "") + (m.group("dec") or ""))
        places = len(m.group("dec") or ".") - 1
        bare = not (unit or currency or places or "," in whole)
        if bare and (_NAMES.search(text[:m.start()]) or number < 13
                     or (len(whole) == 4 and 1900 <= number <= 2100)):
            continue
        end = m.end() if (m.group("unit") or "").strip() else m.end() - len(m.group("unit") or "")
        if m.group("to"):
            # "40-52%" is one figure where a read prints the pair, and is not checked where
            # none does: the reader's eye takes it as a range.
            add(m.start(), end, _pair_test(text[m.start():end]), True)
            continue
        add(m.start(), end, _figure_test(text[m.start():end], number, places, unit, currency),
            bare)
    return sorted(out, key=lambda f: f["start"])


def _pair_test(said):
    want = re.sub(r"\s", "", said.replace("\u2013", "-").replace("\u2212", "-"))

    def test(key, value):
        return 0.0 if isinstance(value, str) and want in value.replace("\u2013", "-") else None
    return test


# --- layout ---------------------------------------------------------------------------
_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__|(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|`(.+?)`")
_BULLET = re.compile(r"^\s*(?:[-*\u2022]|\d{1,2}[.)])\s+")


def _unmarked(line: str) -> tuple:
    """A line with its emphasis marks out, and where the bold runs were."""
    plain, bold, at = "", [], 0
    for m in _BOLD.finditer(line):
        plain += line[at:m.start()]
        inner = next(g for g in m.groups() if g is not None)
        if m.group(1) or m.group(2):
            bold.append((len(plain), len(plain) + len(inner)))
        plain += inner
        at = m.end()
    return plain + line[at:], bold


def _lead(line: str) -> tuple:
    """(the first sentence, the rest). A full stop inside a figure or after a name's
    initial does not end it."""
    m = re.search(r"(?<![A-Z])(?<!\bvs)(?<!\bapprox)[.!?](?=\s+[A-Z\d\"“$€£])", line)
    if not m:
        return line, ""
    return line[:m.end()], line[m.end():].strip()


def layout(text: str, reads: list) -> dict:
    """An answer for the page: {lead, body, gap, figures, matched, stated}. ``lead`` is the
    sentence that answers, ``body`` the rest as paragraphs, bullets and table rows, ``gap``
    what the model said the reads did not hold, as text. The first two are runs {s, b, f},
    ``f`` the index of the figure the run is."""
    lines = [ln.rstrip() for ln in str(text or "").replace("\r", "").split("\n")]
    blocks, gap = [], None
    for line in lines:
        bare = re.sub(r"^#+\s*", "", line.strip())
        if not bare or re.fullmatch(r"[|:\-\s]+", bare):
            blocks.append(None)
            continue
        if GAP.match(re.sub(r"[*_]", "", bare)):
            gap = GAP.sub("", re.sub(r"[*_]", "", bare)).strip() or None
            continue
        if bare.startswith("|") and bare.endswith("|"):
            blocks.append({"t": "row", "cells": [c.strip() for c in bare.strip("|").split("|")]})
        elif _BULLET.match(line):
            blocks.append({"t": "li", "s": _BULLET.sub("", line)})
        elif blocks and blocks[-1] and blocks[-1]["t"] == "p" and line == line.lstrip():
            blocks[-1]["s"] += " " + bare
        else:
            blocks.append({"t": "p", "s": bare})
    blocks = [b for b in blocks if b]
    lead = ""
    if blocks and blocks[0]["t"] == "p":
        lead, rest = _lead(blocks[0]["s"])
        blocks = ([{"t": "p", "s": rest}] if rest else []) + blocks[1:]

    found = []

    def runs(line):
        plain, bold = _unmarked(line)
        marks = figures(plain, reads)
        cuts = sorted({0, len(plain)} | {x for a, b in bold for x in (a, b)}
                      | {x for f in marks for x in (f["start"], f["end"])})
        first, out = len(found), []
        found.extend({k: f[k] for k in ("text", "read", "label", "found")} for f in marks)
        for a, b in zip(cuts, cuts[1:]):
            run = {"s": plain[a:b]}
            if any(x <= a and b <= y for x, y in bold):
                run["b"] = 1
            hit = next((i for i, f in enumerate(marks) if f["start"] <= a and b <= f["end"]), None)
            if hit is not None:
                run["f"] = first + hit
            out.append(run)
        return out

    top = runs(lead) if lead else []
    body = [{"t": "row", "cells": [runs(c) for c in b["cells"]]} if b["t"] == "row"
            else {"t": b["t"], "r": runs(b["s"])} for b in blocks]
    return {"lead": top, "body": body, "gap": gap, "figures": found,
            "matched": sum(1 for f in found if f["found"]), "stated": len(found)}
