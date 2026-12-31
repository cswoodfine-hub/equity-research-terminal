"""The Forecast tab's page as data: one payload for the company, one for an asset's card.

``components/forecasttab`` draws both. Everything here is pure: the terminal's own reads go
in and plain values come out, so it is tested without a browser or a server. No figure is
worked out here that the terminal does not already hold; the two exceptions are arithmetic
on figures shown beside each other, and each says so where it is made:

* a sales growth where the read does not carry one, and
* an asset's value under a moved input, turned into a share at the count its own value uses.

A read that has not come back is ``None`` and its panel says it is still being worked out;
one that came back empty is told apart from it, so a panel never claims "nothing on file"
for a figure that is merely late.
"""

from __future__ import annotations

import datetime as dt

import forecast_board_view as FB
from catalysts_view import plain_name

SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "DKK": "kr ", "CHF": "CHF ",
          "SEK": "SEK ", "KRW": "₩"}
# The measures a split is offered on, as the page has always offered them.
SPLIT_ON = {"revenue": ("group", "phase", "product", "none"),
            "operating_profit": ("group", "product", "none"),
            "free_cash_flow": ("group", "product", "none"), "rd": ("group", "product", "none")}
# What the page asks for beside the board, and the panel each one fills.
READS = {"fair": "fair-value", "street": "street", "breaks": "breakpoints",
         "dev": "development", "verdict": "forecast-verdict", "ira": "ira"}


def rnd(value, places: int = 2):
    """Rounded for the wire, lists and all. Not for show: the page prints fewer places."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return None if value != value else round(value, places)
    if isinstance(value, (list, tuple)):
        return [rnd(v, places) for v in value]
    return value


def symbol(currency) -> str:
    return SYMBOL.get(currency or "USD", f"{currency} ")


def _pick(row, *keys) -> dict:
    row = row or {}
    return {k: row.get(k) for k in keys}


# ------------------------------------------------------------------ the company over time
def figures(board: dict) -> dict:
    """{"measure|split|basis": figure}, each what ``forecast_board_view`` draws."""
    out = {}
    for measure in FB.MEASURES:
        for split in SPLIT_ON.get(measure, ("group",)):
            for basis in FB.BASES:
                f = FB.company_figure(board, measure, split, "year", basis)
                out[f"{measure}|{split}|{basis}"] = {
                    "labels": f["labels"], "split": f["split_at"],
                    "bands": [{"n": b["name"], "c": b["colour"], "h": bool(b.get("hatched")),
                               "v": rnd(b["values"], 1)} for b in f["bands"]
                              if any(v is not None for v in b["values"])]}
    return out


def growth(board: dict, verdict) -> dict:
    """{year: change on the year before}, as the read states it (``revenue_path``'s own
    like-for-like growth), for the years it states one."""
    path = ((verdict or {}).get("sotp") or {}).get("revenue_path") or []
    return {str(row["year"]): rnd(row["growth"], 4) for row in path
            if isinstance(row, dict) and row.get("growth") is not None and row.get("year")}


def later(verdict) -> dict:
    """Products already selling whose forecast opens next year, so this year's bar leaves
    them out: what they come to, and the year."""
    one = ((verdict or {}).get("sotp") or {}).get("year_one") or {}
    return {"base": rnd(one.get("opens_later_base"), 1), "year": one.get("year"),
            "rows": [{"n": r.get("name"), "v": rnd(r.get("base_revenue"), 1)}
                     for r in one.get("opens_later") or []]}


# ------------------------------------------------------------------------------ the assets
def next_events(catalysts, today: str) -> dict:
    """{asset_id: {date, title, type}}: the first pending event still ahead for each."""
    out: dict = {}
    for row in catalysts or []:
        when, asset = row.get("expected_date"), row.get("asset_id")
        if (row.get("status") != "pending" or asset is None or not when
                or when < today[:len(when)]):
            continue
        if asset not in out or when < out[asset]["date"]:
            out[asset] = {"date": when, "title": row.get("title"),
                          "type": row.get("catalyst_type")}
    return out


def _event_words(event: dict) -> str:
    """ "Phase 3 data readout" from a calendar row whose title opens with its phase."""
    lead = str(event.get("title") or "").split(",")[0].strip()
    kind = str(event.get("type") or "event")
    return f"{lead} {kind}" if lead.lower().startswith("phase") else kind


def headline(strip: dict, catalysts, names: dict) -> dict:
    """The call's strip, its next event carrying the asset's own name where the calendar
    ties the two: a trial's registered title does not fit beside a date."""
    event = strip.get("next_catalyst")
    if not event:
        return strip
    same = (event.get("title"), event.get("expected_date"))
    who = next((names.get(r.get("asset_id")) for r in catalysts or []
                if (r.get("title"), r.get("expected_date")) == same), None)
    return {**strip, "next_catalyst": {**event, "who": who}}


def assets(board: dict, catalysts, today: str) -> list:
    ahead = next_events(catalysts, today)
    out = []
    for a in board.get("assets") or []:
        when, words = a.get("next_date"), a.get("next_label")
        event = ahead.get(a["asset_id"])
        # The gate's own date stands while it is ahead; the calendar fills a gate with none,
        # or one whose day has gone by.
        if event and (not when or when < today[:len(when)]):
            when, words = event["date"], _event_words(event)
        series = a.get("series") or {}
        out.append({
            "id": a["asset_id"], "n": plain_name(a["name"]), "k": a["kind"], "c": bool(a.get("counted")),
            "pos": a.get("pos"), "od": _pick(a.get("pos_odds"), "display", "short"),
            "ps": rnd(a.get("per_share"), 4), "pss": rnd(a.get("per_share_success"), 4),
            "sh": rnd(a.get("share_of_value"), 5), "pk": rnd(a.get("peak_revenue"), 1),
            "py": a.get("peak_year"), "loe": a.get("loe_year"), "area": a.get("area"),
            "nd": when, "nl": words, "ph": bool(a.get("placeholder")),
            "ev": a.get("evidence") or {}, "as": rnd(a.get("assumption_share"), 4),
            "ys": (a.get("years") or [None])[0], "rev": rnd(series.get("revenue") or [], 1),
            "fcf": rnd(series.get("free_cash_flow") or [], 1),
            # Reported sales are the whole product's and the forecast is this company's
            # part of it, so the page takes the same part of both (Casgevy for CRISPR).
            "cut": rnd(a.get("share"), 4) if a.get("share") is not None else 1,
            "rep": {y: rnd(v, 1) for y, v in (a.get("reported") or {}).items()}})
    return out


# --------------------------------------------------------------------------- the right side
def value(board: dict) -> dict:
    return {view: [{"l": r["label"], "v": rnd(r["value"], 4), "s": rnd(r.get("start"), 4),
                    "c": r["colour"], "h": bool(r.get("hatched")),
                    "strong": bool(r.get("strong"))} for r in FB.value_rows(board, view)]
            for view in FB.VALUE_VIEWS}


def value_notes(verdict) -> dict:
    """What each step of the value rests on, in the words of the read that made it, and the
    dates it is struck at."""
    sotp = (verdict or {}).get("sotp") or {}
    why = {}
    for label, key in (("General and administrative", "g_and_a"),
                       ("Plant and working capital", "growth_investment"),
                       ("Tax on the whole profit", "tax_adjustment")):
        part = sotp.get(key) or {}
        why[label] = part.get("basis") or part.get("lag_source") if isinstance(part, dict) else None
    research = sotp.get("research") if isinstance(sotp.get("research"), dict) else {}
    return {"why": why, "research": _pick(research, "launches_per_share", "spend_per_share",
                                          "first_launch_year", "said"),
            "dates": {"bs": sotp.get("balance_sheet_as_of"), "anchor": sotp.get("valuation_anchor"),
                      "price": sotp.get("price_date")}}


def needs(breaks, this_year: int, span) -> dict | None:
    """The inputs that would, alone, bring the value to the price, nearest first.

    ``span(lever)`` is the page's own "4.2% to 7.9%", so an input reads here as it does
    everywhere else. ``fails`` is what a share is worth where one asset, or every asset of a
    group, comes to nothing."""
    if not breaks:
        return None
    rows = []
    for row in FB.depends_rows(breaks, this_year, 40):
        ours, _, theirs = span(row["lever"]).partition(" to ")
        rows.append({"l": row["label"], "room": rnd(row["room"], 4), "g": row["grade"],
                     "ev": row["lever"].get("evidence"), "a": ours, "b": theirs,
                     "basis": row["lever"].get("basis")})
    return {"rows": rows, "dir": breaks.get("direction"),
            "say": (breaks.get("sentence") or {}).get("body") or [],
            "groups": [{"g": g.get("group"), "x": rnd(g.get("if_all_fail")),
                        "m": [m.get("name") for m in g.get("members") or []]}
                       for g in breaks.get("groups") or []]}


def notes(read: dict, verdict) -> list:
    """What a reader of the value should know that no bar says: the read's own remarks, the
    sales no path is drawn for, and the products with no forecast."""
    out = list(((verdict or {}).get("note") or {}).get("body") or [])
    apart = (read.get("basis") or {}).get("revenue")
    if apart:
        out.insert(0, f"Sales in the chart are {apart}.")
    cover = (verdict or {}).get("coverage") or {}
    if cover.get("untagged_revenue"):
        out.append(f"{cover['untagged_revenue'] / 1e6:,.0f}mm of {cover.get('fiscal_year')} sales "
                   "has neither a product nor a line of its own, so no path is drawn for it.")
    if cover.get("outside_reported_revenue"):
        names = ", ".join(str(x.get("name")) for x in cover.get("outside_lines") or [])
        out.append(f"{cover['outside_reported_revenue'] / 1e6:,.0f}mm is earned outside the "
                   f"reported total ({names}): valued and drawn, but not coverage of it.")
    for row in read.get("not_valued") or []:
        if isinstance(row, dict) and row.get("name"):
            why = row.get("why") or row.get("reason")
            out.append(f"{row['name']} has no value here" + (f": {why}" if why else "") + ".")
    return out


def lenses(fair) -> list:
    return [{"k": l.get("key"), "l": l.get("lens"), "lo": rnd(l.get("low")), "m": rnd(l.get("mid")),
             "hi": rnd(l.get("high")), "b": l.get("basis"), "cmp": l.get("comparison")}
            for l in (fair or {}).get("lenses") or []
            if l.get("low") is not None and l.get("high") is not None]


def street_rows(street) -> list:
    """Reported, guidance, analysts and ours, a row a measure and a year, each figure with
    the currency it is quoted in: a company that files in sterling is followed in dollars."""
    street = street or {}
    home = street.get("reporting_currency")

    def side(entry):
        if not isinstance(entry, dict) or entry.get("value") is None:
            return None
        return {**_pick(entry, "value", "low", "high", "as_of", "note"),
                "cur": symbol(entry.get("currency") or home)}

    out = []
    for row in street.get("rows") or []:
        filed = row.get("reported") if isinstance(row.get("reported"), dict) else None
        out.append({"metric": row.get("metric"), "period": row.get("period"),
                    "mine": row.get("mine"), "g": side(row.get("guidance")),
                    "st": side(row.get("street")),
                    "rep": ({"value": filed["value"],
                             "cur": symbol(str(filed.get("unit") or "").split("/")[0] or home)}
                            if filed and filed.get("value") is not None else None)})
    return [r for r in out if r["g"] or r["st"] or r["rep"] or r["mine"] is not None]


def trial_costs(dev) -> dict:
    dev = dev or {}
    rows = []
    for part in ("failing", "rows", "uncosted"):
        for r in dev.get(part) or []:
            g = r.get("gate") if isinstance(r.get("gate"), dict) else {}
            rows.append({"id": r.get("asset_id"), "n": plain_name(r.get("name")), "gate": g.get("label"),
                         "date": g.get("date"), "p": g.get("p"), "cost": rnd(g.get("cost"), 1),
                         "ev": rnd(g.get("ev_per_share")), "win": rnd(g.get("success_leg_per_share")),
                         "cps": rnd(g.get("cost_per_share"), 3), "net": rnd(g.get("net_per_share"), 3),
                         "grade": g.get("grade"), "basis": g.get("basis")})
    seen, once = set(), []
    for r in rows:                       # a gate that does not pay is in two of the lists
        if r["id"] not in seen:
            seen.add(r["id"])
            once.append(r)
    return {"rows": once, "say": (dev.get("reconciliation") or {}).get("sentence"),
            "refused": [{"n": r.get("name"), "why": r.get("why") or r.get("reason")}
                        for r in dev.get("refused") or [] if isinstance(r, dict)]}


def board(read: dict, got: dict, *, today: dt.date, span, others: list = ()) -> dict:
    """The page for one company. ``read`` is the forecast board and ``got`` the other reads
    by their name in ``READS`` with ``catalysts``: missing while still running, None where
    the read failed. ``others`` are the assets the board does not carry."""
    day, reads = today.isoformat(), {k: got.get(k) for k in (*READS, "catalysts")}
    fair, verdict = reads["fair"] or {}, reads["verdict"]
    years = read["years"]
    rated = fair.get("rating") if isinstance(fair.get("rating"), dict) else {}
    proof = fair.get("provenance") if isinstance(fair.get("provenance"), dict) else {}
    last = years["forecast"][-1] if years["forecast"] else 0
    total = {basis: {key: {y: rnd(v, 1) for y, v in
                           ((read[basis]["company"].get(name) or {}).items()) if int(y) <= last}
                     for key, name in (("revenue", "revenue"), ("ebit", "operating_profit"))}
             for basis in FB.BASES}
    reported = read.get("reported") or {}
    return {
        "t": read["ticker"], "name": read.get("name"), "today": day,
        "cur": symbol(read.get("currency")), "code": read.get("currency") or "USD",
        "late": [k for k in READS if k not in got], "lost": [k for k in READS if k in got and got[k] is None],
        "strip": headline(read["strip"], reads["catalysts"],
                          {a["asset_id"]: plain_name(a.get("name")) for a in read.get("assets") or []}),
        "shares": read.get("diluted_shares"),
        "years": years, "figs": figures(read),
        "notes": {str(i): n for i, n in
                  FB.exclusivity_notes(read, years["reported"] + years["forecast"]).items()},
        "total": total, "growth": growth(read, verdict), "later": later(verdict),
        "apart": (read.get("basis") or {}).get("revenue"),
        "reported": {"revenue": reported.get("revenue") or {},
                     "ebit": reported.get("operating_profit") or {}},
        "value": value(read), **value_notes(verdict),
        "need": needs(reads["breaks"], today.year, span), "lens": lenses(fair),
        "split": fair.get("revenue_split"),
        "prov": ({"share": proof.get("c_share"),
                  "parts": [{"n": p.get("name"), "ps": rnd(p.get("per_share"))}
                            for p in proof.get("c_parts") or []]} if proof else None),
        "rating": _pick(rated, "rating", "forward_12m", "forward_low", "forward_high",
                        "upside_12m", "not_rated"),
        "tier": _pick(rated.get("tier") if isinstance(rated.get("tier"), dict)
                      else fair.get("tier"), "tier", "label", "grade"),
        "street": street_rows(reads["street"]), "dev": trial_costs(reads["dev"]),
        "remarks": notes(read, verdict),
        "ira": [_pick(r, "drug", "ipay", "mfp_30des", "in_force", "ceiling_cut")
                for r in (reads["ira"] or {}).get("selected") or []],
        "assets": assets(read, reads["catalysts"], day), "others": list(others)}


# ----------------------------------------------------------------------------------- a card
PNL = ("revenue", "cogs", "sga", "rd", "other", "ebit", "tax", "fcff", "royalty")


def _owner(result: dict):
    """The company's own part of the asset's value, where it shares the economics."""
    return result.get("owner_rnpv") if result.get("economics_share") is not None \
        else result.get("rnpv")


def levers(result: dict, scalars: dict) -> list:
    """The sliders an asset has: name, the word the what-if takes, the reach, the step and
    where it stands. The same inputs and the same reach as the sliders they replace. One
    built from patients moves by volume, price and odds; one grown from reported sales by
    its growth, the rate that fades to, its exclusivity and the fall after it."""
    out, mode = [], result.get("mode")

    def add(name, key, low, high, at, step, kind):
        out.append({"n": name, "k": key, "lo": low, "hi": high, "at": at, "step": step, "f": kind})

    if result.get("sales_path"):
        add("Yearly sales", "volume", 0.4, 1.6, 1.0, 0.05, "times")
        if (result.get("pos") or 1.0) < 1.0:
            add("Odds of approval", "pos", 0, 100, round(result["pos"] * 100, 2), 2.5, "pct")
    elif mode in ("marketed", "franchise"):
        grown = scalars.get("franchise_growth_pct" if mode == "franchise" else "revenue_growth_pct")
        fade = scalars.get("terminal_growth_pct")
        ends = None if result.get("loe_in_base") else result.get("loe_year")
        fall = result.get("erosion_year1_pct")
        if grown is not None:
            at = round(grown * 100, 1)
            add("Franchise growth" if mode == "franchise" else "Growth", "growth",
                round(max(at - 10, -40.0), 1), round(at + 10, 1), at, 0.5, "pct")
        if mode == "marketed" and fade is not None:
            at = round(fade * 100, 1)
            add("Long-run growth", "terminal_growth", round(at - 4, 1), round(at + 4, 1), at, 0.5, "pct")
        if ends:
            add("Exclusivity ends", "loe_year", int(ends) - 6, int(ends) + 8, int(ends), 1, "year")
            if fall is not None:
                add("Lost in year one", "erosion", 5, 95, round(fall * 100), 5, "pct0")
    else:
        add("Volume", "volume", 0.4, 1.6, 1.0, 0.05, "times")
        if result.get("net_price"):
            add("Net price", "price", 50, 150, 100, 5, "pct0")
        add("Odds of approval", "pos", 0, 100, round(result["pos"] * 100, 2), 2.5, "pct")
    at = round(result["wacc"] * 100, 2)
    add("Discount rate", "wacc", round(at - 3, 2), round(at + 3, 2), at, 0.25, "pct2")
    return out


# What each slider's figure is divided by on its way back to the engine, and the places the
# engine is sent. A price goes back as the price itself, not as a share of it.
_SENT = {"growth": (100.0, 4), "terminal_growth": (100.0, 4), "erosion": (100.0, 4),
         "pos": (100.0, 6), "wacc": (100.0, 6), "volume": (1.0, 4)}


def sent(moved: dict, sliders: list, net_price) -> dict:
    """The what-if's words for the sliders that were moved. A slider the asset does not
    have, one standing where it began and one past its reach are all left out."""
    out = {}
    by = {s["k"]: s for s in sliders}
    for key, value in (moved or {}).items():
        s = by.get(key)
        if s is None or isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if not s["lo"] - 1e-9 <= value <= s["hi"] + 1e-9 or abs(value - s["at"]) < 1e-9:
            continue
        if key == "loe_year":
            out[key] = int(round(value))
        elif key == "price":
            if net_price:
                out[key] = round(net_price * value / 100.0, 6)
        else:
            by_, places = _SENT[key]
            out[key] = round(value / by_, places)
    return out


def varied(answer, shares) -> dict | None:
    """A what-if's answer: the sales path and the value a share it comes to."""
    if not answer or not answer.get("ok"):
        return None
    base, new = answer["base"], answer["varied"]
    owner = new.get("owner_rnpv") if new.get("owner_rnpv") is not None else new.get("rnpv")
    cash = [r.get("fcff") for r in new.get("pnl") or []]
    ahead = max(len(new.get("revenue") or []) - len(cash), 0)      # years with no profit line
    return {"rev": rnd(new.get("revenue"), 1) if new.get("revenue") != base.get("revenue") else None,
            "fcff": [None] * ahead + rnd(cash, 1),
            "ps": rnd(owner * 1e6 / shares, 4) if owner is not None and shares else None}


def _input(row: dict) -> dict:
    text = row.get("value") if row.get("value") is not None else row.get("text_value")
    return {"k": row.get("key"), "i": row.get("indication"), "y": row.get("year"), "v": text,
            "u": row.get("unit"), "s": row.get("source"), "e": row.get("evidence"),
            "n": row.get("note"), "at": (row.get("updated_at") or "")[:10]}


def _inputs(detail: dict) -> list:
    """The asset's inputs. Sales entered year by year (backend/sales_paths.py) stand in for
    the rows they replace, one row a use, so no row is listed that sets nothing."""
    rows = [_input(r) for r in detail.get("assumptions") or []]
    path = (detail.get("result") or {}).get("sales_path")
    if not path:
        return rows
    gone = set(path.get("replaced") or [])
    entered = [{"k": "peak_yearly_sales_musd", "i": p["part"], "y": None,
                "v": max(p["sales"]), "u": "mm USD", "s": path["source"], "e": "judgement",
                "n": (("" if p["odds"] >= 0.9995 else f"At odds of {p['odds']:.0%}. ")
                      + "Sales by year if approved, $mm: "
                      + ", ".join(f"{y} {s:,.0f}" for y, s in zip(p["years"], p["sales"]))),
                "at": path["as_of"]} for p in path["parts"]]
    return entered + [r for r in rows
                      if r["k"] not in gone and r["i"] is None and r["y"] is None]


def odds_chain(granular) -> dict | None:
    """Where the odds were placed: the published steps still ahead, the same steps under
    each other cut the asset fits, and the design of its largest study. The design is a
    fact beside the number; no free source publishes success by design."""
    g = granular if isinstance(granular, dict) else {}
    if not g:
        return None
    filing = g.get("filing") if isinstance(g.get("filing"), dict) else {}
    return {"steps": [_pick(s, "gate", "pos", "n", "source") for s in g.get("chain") or []],
            "cuts": [_pick(c, "group", "pos", "how") for c in g.get("cuts") or []],
            "refused": [{"g": c.get("group") or c.get("cut"), "why": c.get("why")}
                        for c in g.get("refused") or []],
            "design": _pick(g.get("design"), "nct_id", "enrollment", "allocation", "masking",
                            "status", "primary_completion", "title") if g.get("design") else None,
            "filing": _pick(filing, "date", "lifts", "why") if filing else None}


def ceiling_words(rule) -> str | None:
    """What the ceiling rule did to a marketed line, where it did anything."""
    rule = rule or {}
    return (rule.get("note") if rule.get("status") == "held" else rule.get("run_rate_note")) or None


def changes(read) -> list | None:
    """What was changed on the asset since its first inputs, newest first."""
    if read is None:
        return None
    return [{"k": e.get("key"), "i": e.get("indication"),
             "a": e.get("old_value") if e.get("old_value") is not None else e.get("old_text"),
             "b": e.get("new_value") if e.get("new_value") is not None else e.get("new_text"),
             "u": e.get("new_unit") or e.get("old_unit"), "op": e.get("op"),
             "why": str(e.get("reason") or "").replace("_", " "), "say": e.get("rationale"),
             "by": e.get("changed_by"), "at": str(e.get("changed_at") or "")[:10],
             "d": (rnd(e["rnpv_after"] - e["rnpv_before"], 1)
                   if isinstance(e.get("rnpv_before"), (int, float))
                   and isinstance(e.get("rnpv_after"), (int, float)) else None)}
            for e in read.get("changes") or []
            if e.get("reason") and e["reason"] != "initial_seed"]


def asset(detail: dict, got: dict, *, scenario: str = "base", gate_html: str = "",
          medicare_html: str = "", cik=None) -> dict:
    """One asset's card. ``detail`` is its forecast; ``got`` its other reads (``verdict``,
    ``cash``, ``price``, ``loe``, ``changes``), missing while still running."""
    base = {"scenario": scenario, "cik": cik,
            "inputs": _inputs(detail),
            "changes": changes(got.get("changes"))}
    if not detail.get("ok"):
        return {**base, "missing": detail.get("missing") or ["a forecast"]}
    r, v = detail["result"], got.get("verdict") or {}
    pnl, patients = r.get("pnl") or [], r.get("patients") or {}
    gate = v.get("gate") if isinstance(v.get("gate"), dict) else {}
    cash = got.get("cash") or {}
    # A forecast that shows years already past carries no profit line for them, and the read
    # of its cash counts from the first line it has: both are set back under their years.
    ahead = len(r["years"]) - len(pnl)
    after = lambda row: [None] * ahead + rnd(list(row)[:len(r["years"]) - ahead], 1)
    grids = []
    for name in ("price", "loe"):
        g = got.get(name) or {}
        if g.get("ok"):
            grids.append({"x": g["x_values"], "y": g["y_values"], "xk": g["x_key"],
                          "yk": g["y_key"], "g": rnd(g["grid"], 1)})
    out = {
        **base, "mode": r.get("mode"), "years": r["years"],
        "rev": rnd(r.get("revenue_after_loe"), 1),
        "pnl": {k: after(row.get(k) for row in pnl) for k in PNL},
        "starts": rnd(patients.get("total") or [], 0), "treated": rnd(patients.get("treated") or [], 0),
        "pos": r.get("pos"), "pos_basis": r.get("pos_basis"),
        "odds": (detail.get("pos_odds") or v.get("pos_odds") or {}).get("display"),
        "chain": odds_chain(r.get("pos_granular")),
        "wacc": r.get("wacc"), "wacc_basis": r.get("wacc_basis"), "loe": r.get("loe_year"),
        "loe_basis": r.get("loe_basis"), "in_base": bool(r.get("loe_in_base")),
        "erosion_basis": r.get("erosion_basis"), "curve": r.get("curve_basis"),
        "pv": rnd(r.get("pv_fcff"), 1), "tv": rnd(r.get("terminal_pv"), 1), "npv": rnd(r.get("npv"), 1),
        "rnpv": rnd(r.get("rnpv"), 1), "owner": rnd(_owner(r), 1), "share": r.get("economics_share"),
        "notes": r.get("notes") or [], "unsourced": detail.get("unsourced") or [],
        "prov": [_pick(p, "part", "class", "why", "weight") for p in detail.get("provenance") or []],
        "ceiling": ceiling_words(r.get("ceiling_rule")),
        "sliders": levers(r, detail.get("scalars") or {}),
        "shares": v.get("diluted_shares"), "ps": rnd(v.get("per_share"), 4),
        "ranged": bool(v.get("has_range")), "say": (v.get("note") or {}).get("headline"),
        "moves": [{"l": m.get("lever"), "step": m.get("step"), "lo": rnd(m.get("down"), 1),
                   "hi": rnd(m.get("up"), 1)} for m in v.get("levers") or []
                  if m.get("down") is not None and m.get("up") is not None],
        "gate": ({**_pick(gate, "label", "date", "why", "p_gate"),
                  "odds": ((gate.get("p_gate_odds") or {}).get("short") or gate.get("p_gate_display")),
                  "now": rnd(gate.get("per_share_now"), 4), "win": rnd(gate.get("per_share_success"), 4),
                  "lose": rnd(gate.get("per_share_failure"), 4)} if gate else None),
        "cash": after(cash["success"]["cumulative"]) if cash.get("ok") else None,
        "grids": grids, "gate_html": gate_html, "medicare_html": medicare_html,
        "late": [k for k in ("verdict", "cash", "price", "loe", "changes", "dev", "demand")
                 if k not in got]}
    return out
