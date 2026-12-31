"""What the one-screen Key insights page is given, built from figures the tab already has.
Pure: no Streamlit and no network (backend/tests/test_insights_view.py).

The drawing is ``components/companypage/insights.js``. Every figure here is one the API or
the tab's own builders worked out; this module picks, orders and words them, and adds up
only what the page draws as one bar. A figure not on file is left out or said to be missing.
"""

from __future__ import annotations

import datetime as dt
import re

import acquisitions_view as AQ
import drivers as DRV
import ki_cards as KC
import share_range_view as SR

MINUS = "\u2212"
CURRENCY = {"USD": "$", "EUR": "€", "GBP": "£"}
LAST_YEAR = 2045           # the sales chart ends here; the board runs on, on rules alone
NAMED = 3                  # products drawn as their own band on it
# What sets a line's revenue (backend/provenance.py), as a reader would say it, best first.
SET_BY = (("A", "Built from patients and price"), ("B", "The company's own guidance"),
          ("D", "Grown from reported sales"), ("C", "A broker's or the consensus figure"),
          ("E", "Placeholders and future research"))


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v


def morning(got: dict, value) -> dict | None:
    """The morning note on file as the page draws it, or None where there is none, or where it
    was written on a value the page no longer shows (more than 2% away): its figures would then
    contradict the ones beside it."""
    if not (got or {}).get("lead"):
        return None
    was = (got.get("basis") or {}).get("value")
    if not _num(was) or not _num(value) or abs(was - value) > 0.02 * max(1.0, abs(value)):
        return None
    day = _short_day(got.get("date"))
    model = got.get("by") != "rules"
    names = {"lead": "Bottom line"}
    sources = []
    for k, found in (got.get("sources") or {}).items():
        listed, seen = [], set()
        for s in found:
            text = s["source"] + (f", {_short_day(s['day'])}" if s.get("day") else "")
            if (text, s.get("url")) not in seen:
                seen.add((text, s.get("url")))
                url = s.get("url") or ""
                listed.append({"text": text, "url": url if url.startswith("http") else ""})
        sources.append([names.get(k, k), listed])
    return {"lead": got["lead"], "rows": got.get("rows") or [], "paras": [],
            "by": f"by Claude, {day}" if model else day, "sources": sources,
            "source": (f"Written by Claude on {day} from our values and the sources below. Code checked each "
                       "figure against them. It is commentary and moves no value." if model else
                       f"Put together by rule on {day} from our values and the sources below.")}


def _short_day(day) -> str:
    try:
        d = dt.date.fromisoformat(str(day)[:10])
    except ValueError:
        return ""
    return f"{d.day} {d:%b}"


def money(v, places: int | None = None) -> str:
    """A figure a share: whole above 100, two places below, unless told."""
    if not _num(v):
        return ""
    places = (0 if abs(v) >= 100 else 2) if places is None else places
    text = f"{abs(v):,.{places}f}"
    return MINUS + text if v < 0 and float(text.replace(",", "")) else text


def level(musd, currency: str = "USD") -> str:
    """Millions as "$23.0bn", "$548mm" or "DKK 79.1bn"."""
    if not _num(musd):
        return ""
    sign = CURRENCY.get(currency or "USD", f"{currency} ")
    if abs(musd) >= 1000:
        return f"{sign}{musd / 1000:,.1f}bn"
    return f"{sign}{musd:,.0f}mm" if abs(musd) >= 1 or not musd else f"{sign}{musd:,.1f}mm"


# ---- the call ----------------------------------------------------------------------------
def _against(move, close) -> dict:
    """The value set against the price, in parts, so the page can colour the middle one."""
    if not _num(move) or not _num(close):
        return {"move": "", "rest": ""}
    if abs(move) < 0.0005:
        return {"move": "level with", "rest": f" the price of {money(close, 2)}."}
    return {"move": f"{abs(move) * 100:,.1f}% {'above' if move > 0 else 'below'}",
            "rest": f" the price of {money(close, 2)}."}


def price_asks(sotp: dict | None, close) -> str:
    """What the price pays for the drugs still in trials and the research after them, beside
    what the book gives for the same: the price less everything else in the sum."""
    s = sotp or {}
    equity = s.get("equity_per_share")
    research = (s.get("research") or s.get("future") or {}).get("per_share")
    if not _num(equity) or not _num(close):
        return ""
    ours = ((s.get("pipeline") or {}).get("per_share") or 0.0) + (research or 0.0)
    pays = close - (equity - ours)
    if pays <= 0:
        return (f"The price is ${money(-pays)} less than we give the marketed products and the "
                "balance sheet alone.")
    both = (s.get("pipeline") or {}).get("n")
    said = (f"The price pays ${money(pays)} for "
            f"{'pipeline and research' if both else 'research still to come'}. ")
    return said + (f"We say ${money(ours)}." if ours > 0 else
                   f"We say {'they cost' if both else 'it costs'} more than "
                   f"{'they are' if both else 'it is'} worth.")


def call(got: dict, rated: dict, sotp: dict | None, close, reason: str = "") -> dict:
    """The page's lead: the word, the value and the sentence beside it. ``got`` is the tab's
    own reading of the rating (``_ki_call``), which holds a company its audit tier does not
    rate to "not rated"."""
    got, rated = got or {}, rated or {}
    if got.get("source") == "model":
        word = got.get("word") if got.get("word") not in (None, "", "·") else "Not rated"
        move = rated.get("upside_12m")
        if move is None and _num(close) and close:
            move = rated["forward_12m"] / close - 1
        line = {"lead": "Our value in 12 months, ", **_against(move, close)}
        if rated["forward_12m"] <= 0:
            line = {"lead": "Our value in 12 months is below nothing: costs and debt come to "
                            "more than the drugs.", "move": "", "rest": ""}
        return {"word": word, "tone": got.get("word_tone") if word != "Not rated" else "",
                "moveTone": got.get("move_tone") or "", "value": got.get("value") or "",
                "tip": got.get("tip") or "", "line": line, "why": got.get("note_tip") or got.get("word_tip") or "",
                "asks": price_asks(sotp, close), "ours": True}
    if got.get("source") == "street":
        return {"word": "Not rated", "tone": "", "moveTone": "", "value": got["value"],
                "tip": got.get("tip") or "", "why": got.get("note_tip") or "", "ours": False,
                "line": {"lead": "The analysts\u2019 target in 12 months, ",
                         **_against(float(got["value"].replace(",", "")) / close - 1
                                    if _num(close) and close else None, close)},
                "asks": "We hold no value of our own for this company."}
    return {"word": "Working it out" if got.get("waiting") else "No value",
            "tone": "", "moveTone": "", "value": "", "tip": "",
            "why": got.get("note_tip") or got.get("tip") or reason, "ours": False,
            "line": {"lead": got.get("sub") or "Not modelled, and no analysts\u2019 target on file.",
                     "move": "", "rest": ""}, "asks": ""}


_LONGER = {"P/E NTM": "P/E", "EV/Sales NTM": "Value to sales",
           "Market cap to sales": "Price to sales", "Market cap to cash": "Price to cash"}


def figures(rated: dict, tier: dict, market: list, business: list) -> list[dict]:
    """The twelve figures under the call, in two rows of six: what we and the analysts say
    and how the shares stand, then the size of the business. One not on file is left out.
    ``market`` and ``business`` are the tab's own rows of (value, name, tone, tip)."""
    rated, out = rated or {}, []

    def add(value, name, tip="", go="", tone=""):
        if value and value != "·":
            out.append({"v": value, "k": name, "tip": tip, "go": go, "tone": tone})

    def named(row):
        return str(row[1]).split(" · ")[0]

    if rated.get("ok") and _num(rated.get("forward_12m")):
        add(money(rated.get("value_today"), 2), "Worth today", "Our value at the last close",
            "value")
        low, high = rated.get("forward_low"), rated.get("forward_high")
        if _num(low) and _num(high):
            size = min(abs(low), abs(high))
            places = 0 if size >= 100 else 1 if size >= 10 else 2
            add(f"{money(low, places)} to {money(high, places)}", "12-month range",
                "Our value in 12 months at the ends of the range the model spans", "value")
        add((tier or {}).get("label"), "Reliability", (tier or {}).get("grade") or "", "tier")
    rows = {named(r): r for r in market or []}
    held = {named(r): r for r in business or []}

    def row(source, key, name, go="", grows=False):
        r = source.pop(key, None)
        if r is None:
            return
        more = str(r[1]).split(" · ")[1:]
        add(r[0], f"{name}, {more[-1]}" if grows and more and more[-1].endswith("%") else name,
            ". ".join(p for p in (*more, r[3]) if p), go, r[2] or "")

    row(rows, "street target", "Analysts\u2019 target")
    year, day = rows.pop("1 year", None), rows.pop("24 hours", None)
    rows.pop("close", None)
    for key in list(rows):
        row(rows, key, _LONGER.get(key, key), "peers")
    if year:
        add(year[0], "One year", ". ".join(
            p for p in ("The share price over a year, dividends left out",
                        *str(year[1]).split(" · ")[1:], year[3]) if p), "", year[2] or "")
    if day:
        add(day[0], "24 hours", day[3], "", day[2] or "")
    row(held, "market cap", "Market cap")
    for key in list(held):
        words = key if key[:2].isupper() else key[:1].upper() + key[1:]
        words = re.sub(r" revenue(?= [A-Z]{3}$)", "", words)     # "FY2025 DKK", as the assets say
        row(held, key, words.replace(" revenue", " sales").replace("Products on sale", "Marketed"),
            grows="revenue" in key)
    return out


# ---- the assets --------------------------------------------------------------------------
def sales_and_peaks(board: dict | None, to_date: dict | None) -> tuple[int | None, dict]:
    """(the last full year reported, {asset id: its sales that year and its modelled peak}),
    each as (the figure, what it covers). Quarters stand in where no full year is held, and
    say which quarters they are."""
    board = board if (board or {}).get("ok") else {}
    cur = board.get("currency") or "USD"
    years = (board.get("years") or {}).get("reported") or []
    year = years[-1] if years else None
    marketed = [a for a in board.get("assets") or [] if a.get("kind") == "marketed"]
    whole = ((board.get("reported") or {}).get("revenue") or {}).get(str(year))
    part = (to_date or {}).get("products") or {}
    out = {}
    for a in board.get("assets") or []:
        aid, sales = a.get("asset_id"), None
        value = (a.get("reported") or {}).get(str(year))
        q = part.get(str(aid))
        if a.get("kind") != "marketed":
            pass
        elif _num(value):
            sales = (level(value, cur), f"Reported for {year}")
        elif q and _num(q.get("value")):
            names = q["quarters"]
            span = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
            sales = (f"{level(q['value'] / 1e6, q.get('unit'))} ytd" if q["year"] != year
                     else level(q["value"] / 1e6, q.get("unit")),
                     f"{span} {q['year']}. No full-year {year} figure is held.")
        elif len(marketed) == 1 and whole:
            sales = (level(whole, cur), f"The company\u2019s whole revenue for {year}: "
                                        "this is the one product it sells")
        peak = None
        if _num(a.get("peak_revenue")) and a["peak_revenue"] > 0:
            odds = "" if a.get("kind") == "marketed" else ", before its odds"
            peak = (level(a["peak_revenue"], cur), f"Modelled for {a.get('peak_year')}{odds}")
        out[aid] = {"sales": sales, "peak": peak}
    return year, out


def assets(rows: dict, verdict: dict | None, figures: dict, year, ahead: list = (),
           empty: str = "") -> dict:
    """The two lists of Key assets. ``rows`` is the tab's own (``_ki_key_assets``, every row)
    and ``figures`` what ``sales_and_peaks`` holds for each. ``ahead`` is
    ``coming``'s list: a drug's next readout is one on it, because the registry goes on
    dating a study that has read out."""
    odds = {a.get("asset_id"): a for a in (verdict or {}).get("modelled") or []}
    share = bool((rows or {}).get("modelled"))
    dates: dict = {}
    for r in ahead or []:
        dates.setdefault(str(r.get("name") or "").casefold(), []).append((r["stage"], r["when"]))
    out = {"unit": "$ a share" if share else "Of revenue", "modelled": share, "year": year,
           "empty": empty}
    for kind in ("marketed", "pipeline"):
        listed = ((rows or {}).get(kind) or {}).get("rows") or []
        top = max([r["value"] for r in listed if _num(r.get("value"))] + [0.0])
        out[kind] = []
        for r in listed:
            held, model = figures.get(r.get("asset_id")) or {}, odds.get(r.get("asset_id")) or {}
            sales, peak = held.get("sales"), held.get("peak")
            pos = model.get("pos_odds") or {}
            when = str(r.get("meta") or "").split(" · ")[-1]
            if kind == "pipeline":
                due = dates.get(str(r.get("name") or "").casefold()) or []
                if due and when not in [d for _, d in due]:
                    stage, when = due[0]
                    r = {**r, "meta": f"{stage} · {when}"}
            value = r.get("value")
            out[kind].append({
                "name": r.get("name"), "value": r.get("text") or "",
                "bar": round(100 * max(value, 0) / top, 1) if top and _num(value) else 0,
                "sales": sales, "peak": peak, "when": when,
                "odds": (_point(pos) or (f"{r['pos']:.0%}" if _num(r.get("pos")) else ""),
                         pos.get("display") or ""),
                "card": KC.asset_card({**r, "sales": sales, "peak": peak})})
    return out


# ---- what comes next ---------------------------------------------------------------------
_NCT = re.compile(r"NCT\d{8}")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _point(odds: dict | None) -> str:
    """The odds alone, "58%". Their sampling interval is in the tooltip and on the card,
    because a column this narrow cannot carry both (``odds_display.describe``)."""
    return ((odds or {}).get("short") or "").split(" (")[0]


_SPANS = ("month", "quarter", "half", "mid", "year")


def _due(text) -> str:
    """A catalyst's date at the precision it is held: 27 Jan 2027, Jan 2027 or 2027."""
    parts = str(text or "")[:10].split("-")
    try:
        if len(parts) == 3:
            return f"{int(parts[2])} {_MONTHS[int(parts[1]) - 1]} {parts[0]}"
        return f"{_MONTHS[int(parts[1]) - 1]} {parts[0]}" if len(parts) == 2 else parts[0]
    except (ValueError, IndexError):
        return str(text or "")


def _stage(label) -> str:
    label = str(label or "")
    phase = re.search(r"Phase (\d(?:/\d)?)", label)
    return f"Ph {phase.group(1)}" if phase else "FDA" if "FDA" in label else label


# The registry's words for a disease, in the ones a reader would use. Display only.
_SAY = ((r"non-small[- ]cell lung (carcinoma|cancer)", "NSCLC"), (r"small cell lung carcinoma", "small-cell lung cancer"),
        (r"B-cell chronic lymphocytic leukemia", "CLL"), (r"transitional cell carcinoma", "urothelial cancer"),
        (r"prostatic neoplasms", "prostate cancer"), (r" neoplasms", " cancer"), (r"(type [12] diabetes) mellitus", r"\1"),
        (r"IGA glomerulonephritis", "IgA nephropathy"), (r"human influenza", "influenza"),
        (r"chronic inflammatory demyelinating polyradiculoneuropathy", "CIDP"),
        (r"chronic obstructive pulmonary disease", "COPD"), (r"respiratory syncytial virus infections", "RSV"),
        (r"sleep initiation and maintenance disorders", "insomnia"), (r"idiopathic thrombocytopenic purpura", "ITP"),
        (r"chronic renal insufficiency", "chronic kidney disease"), (r"sickle cell anemia", "sickle cell disease"),
        (r"transthyretin-related hereditary amyloidosis", "ATTR amyloidosis"), (r"papillomavirus infections", "HPV"),
        (r"systemic lupus erythematosus", "lupus"), (r"hereditary angioedemas", "hereditary angioedema"),
        (r"diabetic neuropathies", "diabetic neuropathy"), (r"diffuse large B-cell lymphoma", "DLBCL"))


def disease(text) -> str:
    """A study's diseases in plain words. A piece cut from inside a bracket is left out."""
    parts = [p.strip() for p in str(text or "").split(", ")]
    said = ", ".join(p for p in parts if p and p.count("(") == p.count(")"))
    for old, new in _SAY:
        said = re.sub(old, new, said, flags=re.I)
    return said


def share_moves(ranges: dict | None, failed: str = "") -> dict:
    """How far the share itself is likely to move on a result, by phase, from past results at
    similar companies (``/readout-ranges``), beside its ordinary day and what options price.
    Shares of the price, never our own value. ``why`` says what is missing where there is no
    range; nothing is estimated here."""
    r = ranges or {}
    out = {"phases": {}, "quiet": None, "options": SR.options_words(r).strip(), "past": "",
           "why": f"The share price ranges did not load: {failed}." if failed else "", "like": []}
    for phase, got in (r.get("by_phase") or {}).items():
        works, fails = got.get("pass"), got.get("miss")
        if not works or not fails:
            continue
        out["phases"][phase] = {
            "works": [works["low"], works["mid"], works["high"]], "worksText": SR.span_words(works),
            "fails": [fails["low"], fails["mid"], fails["high"]], "failsText": SR.span_words(fails),
            "typical": got.get("typical")}
    if not out["phases"]:
        if (r.get("inputs") or {}).get("why"):
            out["why"] = f"No share price range: {r['inputs']['why']}."
        return out
    vol = (r.get("inputs") or {}).get("vol_21d")
    # The middle size of a two-session move, to set beside a result's, which is one too.
    out["quiet"] = round(0.6745 * vol * (2 / 252) ** 0.5, 5) if _num(vol) else None
    nearest = (r["by_phase"].get("3") or r["by_phase"].get("2") or {}).get("like") or {}
    out["like"] = [{"name": q["ticker"], "when": DRV.date_parts({"date": q["announced"]})[0],
                    "phase": f"Ph {q['phase']}", "move": q["net_move"], "url": q.get("source_url") or "",
                    "won": side == "pass"} for side in ("pass", "miss") for q in nearest.get(side) or []]
    seen = r.get("record") or {}
    tested = seen.get("tested") or {}
    if _num(tested.get("inside")):
        out["past"] = (f"Eight in ten results should land inside a range. Of {tested['results']} results it had "
                       f"not seen, at companies of this size, {tested['inside']:.0%} did.")
    return out


def _with_moves(row: dict, card: dict, moves: dict | None, close=None) -> dict:
    """``row`` with its phase, how big an event it is (``share_range_view.event_size``) and
    its card. The page draws the share's own likely move above the card."""
    found = re.fullmatch(r"Ph (?:2/)?([23])", str(row.get("stage") or ""))
    row["phase"] = found.group(1) if found else ""
    got = ((moves or {}).get("phases") or {}).get(row["phase"]) or {}
    p, up, down, ours = row.get("p"), row.get("up"), row.get("down"), None
    if _num(p) and _num(up) and _num(down) and _num(close) and close > 0:
        ours = (p * abs(up) + (1 - p) * abs(down)) / close
        row["swing"] = [round(down / close, 4), round(up / close, 4)]
    row["size"] = SR.event_size(got.get("typical"), ours)
    row["card"] = KC.readout_card(card)
    return row


def coming(stakes: dict | None, readouts: list, today, moves: dict | None = None, close=None) -> list[dict]:
    """Every dated readout and decision ahead, soonest first. One the book has priced carries
    its odds and what a share gains or loses on each side of it (``/catalysts/stakes``)."""
    out, priced = [], set()
    listed = {}
    for r in readouts or []:
        found = _NCT.search(str(r.get("tip") or ""))
        listed.setdefault(found.group(0) if found else f"{r.get('asset')}|{r.get('date')}", r)
    for s in (stakes or {}).get("priced") or []:
        p, swing = s.get("p_gate"), s.get("per_share")
        date = str(s.get("expected_date") or "")
        if not _num(p) or not _num(swing) or date[:7] < today.isoformat()[:7]:
            continue
        study = s.get("trial") or (_NCT.search(str(s.get("description") or "")) or [""])[0]
        row = listed.get(study) or {}
        priced.add(study)
        shown = s.get("p_gate_odds") or {}
        up, down = swing * (1 - p), -swing * p
        # The book's best date: the company's own words where it has given any, else the
        # registry's month. The calendar's row beside it carries the registry's date alone.
        said = str(s.get("date_confidence") or "").lower()
        when = DRV.date_parts({"date": date, "date_confidence": said, "date_precision":
                               "month" if said == "estimated" else
                               said if said in _SPANS else None})[0].replace("est. ", "")
        dated = {"when": when, "date_text": when, "guided": bool(s.get("guided_date")),
                 "estimated": said not in ("confirmed", "stated") and not s.get("guided_date"),
                 "guided_url": s.get("guided_source_url")}
        out.append(_with_moves({"date": date, "when": when, "name": s.get("asset_name") or row.get("asset"),
                    "stage": _stage(s.get("gate_label")) or row.get("short") or "",
                    "what": disease(row.get("indication") or row.get("area")),
                    "pipeline": bool(row.get("pipeline", True)), "up": round(up, 2),
                    "down": round(down, 2) or 0.0, "odds": _point(shown) or f"{p:.0%}",
                    "p": round(p, 4), "oddsTip": shown.get("display") or ""}, {
                        **{"asset": s.get("asset_name"), "event": s.get("gate_label"), "short": _stage(s.get("gate_label")),
                           "tip": f"{s.get('title') or ''} · {study}", "pipeline": True}, **row, **dated,
                        "odds": shown.get("display") or f"{p:.0%}", "up": up, "down": down,
                        "note": (s.get("held") or {}).get("note")}, moves, close))
    for key, r in listed.items():
        if key in priced:
            continue
        out.append(_with_moves({
            "date": str(r.get("date") or ""), "when": r.get("when") or "", "name": r.get("asset"),
            "stage": (r.get("short") or "").replace("PDUFA", "FDA"),
            "what": disease(r.get("indication") or r.get("area")),
            "pipeline": bool(r.get("pipeline"))}, r, moves, close))
    return sorted(_one_decision(out), key=lambda r: (r["date"], str(r["name"])))


def on_the_drug(ahead: list, rows: dict | None, close) -> list[dict]:
    """``ahead`` with what our value holds on each drug still in trials (``holds``, as a share
    of the price), and a size for an event nothing else sizes: an FDA decision has no past
    record of share moves, and the book prices no gate for most small companies. There the
    two sides are the drug never approved, which takes that value away, and approved, which
    lifts it to its value before the odds. ``rows`` is the Key assets list."""
    held = {str(r.get("name") or "").casefold(): r
            for r in ((rows or {}).get("pipeline") or {}).get("rows") or []}
    for r in ahead:
        drug = held.get(str(r.get("name") or "").casefold()) if r.get("pipeline") else None
        value, pos = (drug or {}).get("value"), (drug or {}).get("pos")
        if not (_num(value) and _num(close) and close > 0 and value > 0) or not (rows or {}).get("modelled"):
            continue
        r["holds"] = [round(value, 2), round(value / close, 4)]
        # An early study settles only a part of that, so it is left without a size.
        early = re.fullmatch(r"Ph (?:1|1/2|2)", str(r.get("stage") or ""))
        if r.get("size") or early or not (_num(pos) and 0 < pos < 1):
            continue
        r["swing"] = [round(-value / close, 4), round((value / pos - value) / close, 4)]
        r["size"] = SR.event_size(None, 2 * (1 - pos) * value / close)
        r["whole"] = True
    return ahead


def _one_decision(rows: list) -> list[dict]:
    """An FDA date the book prices and the calendar lists again for the same drug and day is
    one decision: the priced row stands, with the disease the other names."""
    priced = {(r["name"], r["date"]): r for r in rows if r["stage"] == "FDA" and "up" in r}
    out = []
    for r in rows:
        held = priced.get((r["name"], r["date"])) if r["stage"] == "FDA" else None
        if held is None or held is r or "up" in r or (held["what"] and r["what"] and held["what"] != r["what"]):
            out.append(r)
        else:
            held["what"] = held["what"] or r["what"]
    return out


# ---- where the value comes from ----------------------------------------------------------
_COSTS = {"G&A", "tax", "growth capital", "raise cost"}
_TIME = {"to today", "in cash", "dividends"}
_BALANCE = {"net cash", "net debt", "paid since", "price agreed", "owed"}
_SAID = {"marketed": "Marketed products", "pipeline": "Pipeline", "acquired": "Bought lately",
         "lines": "Other income", "research": "Future research", "G&A": "General costs",
         "tax": "Tax on the whole profit", "to today": "Carried to the last close",
         "in cash": "Already in the cash", "growth capital": "Growth capital",
         "net cash": "Net cash", "net debt": "Net debt", "paid since": "Deals paid since",
         "price agreed": "Deals agreed", "owed": "Still owed on deals",
         "raise cost": "Cost of raising cash", "dividends": "Dividends paid",
         "a year on": "A year on"}


def bridge(got: dict | None, sotp: dict | None, close) -> dict:
    """The value as at most ten bars, from what is sold to the value in twelve months, and
    every step behind them. ``got`` is the tab's bridge (``_ki_bridge``), drawn only where
    it adds up; the bars put its smaller steps together and end on the same figures."""
    got, s = got or {}, sotp or {}
    if not got.get("ok"):
        return {"bars": [], "steps": [], "why": got.get("reason") or "no value on file"}
    steps = [x for x in got["steps"] if x.get("kind") != "end"]
    held = {x["label"]: x.get("value") or 0.0 for x in steps}
    ends = [x["label"] for x in got["steps"] if x.get("kind") == "end"]

    def total(labels):
        return sum(v for k, v in held.items() if k in labels)

    bars = [("Marketed", (s.get("marketed") or {}).get("per_share"), "marketed"),
            ("Pipeline", (s.get("pipeline") or {}).get("per_share"), "pipeline"),
            ("Other", held.get("lines"), ""), ("Research", held.get("research"), ""),
            ("Costs", total(_COSTS), ""), ("To date", total(_TIME), "")]
    if "today" in ends:
        balance = total(_BALANCE)
        bars.append(("Cash" if balance >= 0 else "Debt", balance, ""))
    run = sum(v for _, v, _ in bars if _num(v))
    bars = [{"label": k, "value": v, "kind": c} for k, v, c in bars if _num(v) and abs(v) >= 0.005]
    if bars:        # a step under half a cent is not drawn, and the largest bar carries it
        widest = max(bars, key=lambda b: abs(b["value"]))
        widest["value"] += run - sum(b["value"] for b in bars)
    bars.append({"label": "Today" if "today" in ends else "Before debt", "value": run, "end": True})
    if "12 months" in ends:
        bars += [{"label": "1 year", "value": held["a year on"], "kind": ""},
                 {"label": "12 mths", "value": run + held["a year on"], "end": True}]
    listed, running = [], 0.0
    for x in got["steps"]:
        if x.get("kind") == "end":
            listed.append({"label": {"today": "Worth today", "12 months": "Worth in 12 months",
                                     "EV today": "Before cash and debt"}.get(x["label"], x["label"]),
                           "value": money(running, 2), "end": True, "tip": ""})
            continue
        running += x.get("value") or 0.0
        tip = str(x.get("tip") or "")
        listed.append({"label": _SAID.get(x["label"], x["label"]), "value": money(x["value"], 2),
                       "tip": tip[:1].upper() + tip[1:]})
    end = money(bars[-1]["value"], 2)
    for b in bars:                      # past the cent, so each bar starts where the last ended
        b["value"] = round(b["value"], 4)
    return {"bars": bars, "steps": listed, "price": close, "why": "", "end": end}


def set_by(sotp: dict | None) -> list[dict]:
    """What sets each dollar of value: the shares of the operating value by the class of the
    figure behind its revenue."""
    got = ((sotp or {}).get("provenance") or {}).get("operating_shares") or {}
    return [{"k": key, "name": words, "share": round(got[key], 4)}
            for key, words in SET_BY if _num(got.get(key)) and got[key] >= 0.005]


# ---- the lists behind the tabs -----------------------------------------------------------
def _basis(r: dict) -> str:
    """What protects the product until then, without its name again."""
    said = str(r.get("tip") or r.get("kind") or "")
    said = said.split(" \u00b7 ", 1)[-1].strip()
    return said[:1].upper() + said[1:]


def expiries(rows: list, near: str) -> list[dict]:
    return [{"when": r.get("when"), "name": r.get("asset"), "share": r.get("share_text") or "",
             "value": money(r["value"], 2) if _num(r.get("value")) else "",
             "soon": bool(near and str(r.get("date") or "9999") < near),
             "why": _basis(r),
             "card": KC.expiry_card(r)} for r in rows or []]


def deals(payload: dict | None) -> list[dict]:
    listed = (payload or {}).get("deals") or []
    largest = max([d["total_musd"] for d in listed if _num(d.get("total_musd"))] or [0.0])
    out = []
    for d in listed:
        paid, owed, whole = AQ.split(d)
        parts = [[c, round(100 * v / largest, 1)] for c, v in
                 (("paid", paid), ("owed", owed), ("whole", whole)) if v and largest]
        _, said = AQ._bar(d, largest)
        out.append({"when": AQ.when(d.get("event_date")), "name": d.get("target") or "",
                    "bar": parts, "value": AQ.money(d["total_musd"])
                    if _num(d.get("total_musd")) else "", "open": d.get("status") != "completed",
                    "tip": f"{AQ.what(d)}. {said}.", "card": AQ.dossier_html(d)})
    return out


# What a headline is about, the first that fits. A line with no news in it (an appearance at a
# conference, the date of the next results, a bare filing) is kept in the full list alone.
_DIARY = re.compile(
    r"\bto (present|participate|report|host|webcast|announce|attend|release|hold|showcase)\b|"
    r"conference call|investor (conference|day|event)s?\b|healthcare conference|"
    r"^(8-K|6-K)(/A)?:|declares .*dividend|inducement (grant|award)|annual general meeting", re.I)
_KINDS = (
    ("Turned down", "bad", r"complete response letter|\bCRL\b|\brejects?\b|refus|negative opinion|declin(es|ed) to approve|not approv"),
    ("Results", "", r"(first|second|third|fourth)[- ]quarter|full[- ]year|\bQ[1-4]\b.*(result|earning|beat|miss|sales|revenue)|half[- ]year|"
                    r"\b(falls?|fell|rises?|rose|drops?)\b.*after Q[1-4]|results of operations|sales and revenue|nine months"),
    ("Deal", "deal", r"\bacqui|\bbuys?\b|licens(es|ing|e agreement)|collaborat|\bmerger\b|\bpartner(s|ship)\b|\bdivest"),
    ("Regulatory", "", r"accepts?\b|accepted|\bCHMP\b|(positive|negative) opinion|recommend|extends?\b.*review|\blabel|\bseeks?\b|validat|priority review|submits?\b|submission|PDUFA|target action date|breakthrough|fast track|orphan"),
    ("Approval", "good", r"\bapprov(es|ed|als?)\b"),
    ("Trial", "trial", r"phase \d|\btrial\b|\bstudy\b|\bdata\b|topline|top-line|endpoint|clinical|first patient|dosed"),
    ("Pricing", "", r"\bpric(e|es|ing)\b|medicare|medicaid|tariff|\bIRA\b"),
    ("Safety", "bad", r"safety|recall|warning|\bdeaths?\b"),
    ("People", "", r"appoint|\bCEO\b|\bCFO\b|director|officer|steps down|retire|layoff|\broles\b|\bjobs\b"),
    ("Legal", "", r"lawsuit|court|patent|settle|litigation|jury"),
    ("Shares", "", r"offering|share repurchase|buyback|\bstock\b|\bshares\b"),
)
_FROM = {"press_ir": "Release", "press_page": "Release", "edgar_8k": "Filing", "fda_press": "FDA",
         "fda_drugs": "FDA", "fda_safety": "FDA", "pulse": "Pulse"}
_PLAIN_WORDS = {"announces", "announced", "patients", "positive", "results", "clinical", "study",
                "phase", "trial", "treatment", "adults", "disease", "update", "company", "topline",
                "secondary", "moderately", "severely", "active", "presents", "present", "approval", "approves", "approved", "agreement", "quarter",
                "global", "primary", "endpoint", "endpoints", "demonstrating", "therapy", "medicine",
                "therapeutics", "pharmaceuticals", "biotech", "accepts", "application", "review"}


def _tokens(title: str, ticker: str) -> set:
    """The words that tell one story from another: a drug, a study, a target's name."""
    return {w for w in re.findall(r"[a-z0-9][a-z0-9/-]{4,}", title.lower())
            if w not in _PLAIN_WORDS and w != ticker.lower()}


def news(rows: list, ticker: str) -> list[dict]:
    """The company's own lines as stories, newest first. A headline is the source's own, less
    the name and ticker a pulse item opens with. Lines of one kind within three days that share
    two telling words are one story, led by the company's own release where there is one."""
    out = []
    for r in rows or []:
        title = re.sub(rf"^[^:]{{2,60}}\({re.escape(ticker)}\)[^:]{{0,40}}:\s*", "", str(r.get("title") or ""))
        url, day = str(r.get("url") or ""), str(r.get("published_at") or "")[:10]
        diary = bool(_DIARY.search(title))
        kind, tone = ("Diary", "") if diary else next(
            ((k, t) for k, t, words in _KINDS if re.search(words, title, re.I)), ("News", ""))
        source = str(r.get("source") or "")
        if source == "edgar_8k":
            kind, tone = "Filing", ""
        row = {"date": day, "when": _due(day), "title": title, "kind": kind, "tone": tone, "diary": diary,
               "from": _FROM.get(source, "Source"), "url": url if re.match(r"^https?://", url, re.I) else "",
               "also": []}
        words = _tokens(title, ticker)
        # A company puts out one release a story, so two releases are two stories.
        same = [t for t in out if not diary and t["row"]["kind"] == kind
                and _days(t["row"]["date"], day) <= 3 and len(words & t["words"]) >= 2
                and "Pulse" in (row["from"], t["row"]["from"])]
        if not same:
            out.append({"row": row, "words": words})
            continue
        told = max(same, key=lambda t: len(words & t["words"]))
        lead = told["row"]
        if row["from"] != "Pulse":
            row["also"], lead["also"] = [lead] + lead["also"], []
            told.update(row=row, words=words)
        else:
            lead["also"].append(row)
    return [t["row"] for t in out]


def _days(a: str, b: str) -> int:
    try:
        return abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)
    except ValueError:
        return 99


def china(payload: dict | None) -> list[dict]:
    """Deals with a Chinese party, in the company's own words, no direction claimed."""
    return [{"when": _due(d.get("event_date")), "what": d.get("deal_type") or "deal",
             "quote": str(d.get("quote") or "")[:220]}
            for d in ((payload or {}).get("deals") or [])[:6]] if (payload or {}).get("count") else []


def peers(groups: list, title: str) -> dict:
    rows = []
    for g in groups or []:
        for r in g.get("rows") or []:
            if r.get("value") is None:
                continue
            rows.append({"label": r.get("label"), "full": r.get("full_label"), "text": r.get("text"),
                         "place": str(r.get("place_text") or ""), "tone": r.get("tone"),
                         "value": r["value"], "lower": r.get("better") == "lower",
                         "median": r.get("median"), "group": g.get("title"),
                         "peers": [[p["ticker"], p["value"], p.get("text") or ""]
                                   for p in r.get("peers") or []]})
    return {"title": title, "rows": rows}


# ---- sales, reported and forecast --------------------------------------------------------
def sales(board: dict | None) -> dict:
    """The company's sales by year, the largest products each a band of their own: reported
    to the last full year, then the book's forecast with each pipeline drug at its odds."""
    if not (board or {}).get("ok"):
        return {"years": [], "why": "This company is not modelled, so there is no sales forecast."}
    years = board.get("years") or {}
    past, ahead = years.get("reported") or [], years.get("forecast") or []
    if not ahead:
        return {"years": [], "why": "No sales forecast on file."}
    known = (board.get("reported") or {}).get("revenue") or {}
    past = [y for y in past if _num(known.get(str(y)))]
    first = past[0] if past else ahead[0]
    listed = list(range(first, min(max(ahead), LAST_YEAR) + 1))
    now = past[-1] if past else first - 1
    groups = (board.get("weighted") or {}).get("groups") or {}

    def group(name, y):
        return ((groups.get(name) or {}).get("revenue") or {}).get(str(y)) or 0.0

    marketed = sorted((a for a in board.get("assets") or []
                       if a.get("kind") == "marketed" and a.get("counted", True)),
                      key=lambda a: -(a.get("peak_revenue") or 0))[:NAMED]
    split = any(a.get("reported") for a in board.get("assets") or [] if a.get("kind") == "marketed")

    def product(a, y):
        if y <= now:
            return (a.get("reported") or {}).get(str(y)) or 0.0
        at = dict(zip(a.get("years") or [], (a.get("series") or {}).get("revenue") or []))
        return at.get(y) or 0.0

    bands = [{"k": f"p{i}", "name": a["name"], "kind": "marketed",
              "v": [product(a, y) for y in listed]} for i, a in enumerate(marketed)]
    rest, whole = [], []
    for j, y in enumerate(listed):
        named = sum(b["v"][j] for b in bands)
        total = (known.get(str(y)) or 0.0) if y <= now else group("marketed", y)
        whole.append(total if y <= now and not split else 0.0)
        rest.append(max(0.0, total - named) if y > now or split else 0.0)
    bands += [{"k": "rest", "name": "Other products", "kind": "marketed", "v": rest},
              {"k": "whole", "name": "All reported sales", "kind": "marketed", "v": whole}]
    for key, name, source in (("pipe", "Pipeline", "pipeline"), ("res", "Research", "assumed"),
                              ("lines", "Other income", "lines")):
        bands.append({"k": key, "name": name, "kind": key,
                      "v": [max(0.0, group(source, y)) if y > now else 0.0 for y in listed]})
    top = max([sum(b["v"][j] for b in bands) for j in range(len(listed))] + [0.0])
    kept = [{**b, "v": [round(x, 2) for x in b["v"]]} for b in bands
            if top and max(b["v"]) >= 0.004 * top]
    if not kept:
        return {"years": [], "why": "No sales reported or forecast."}
    cur = board.get("currency") or "USD"
    return {"years": listed, "reportedTo": now, "bands": kept,
            "sign": CURRENCY.get(cur, f"{cur} "), "why": ""}
