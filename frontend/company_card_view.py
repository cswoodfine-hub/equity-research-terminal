"""One company's card on the Universe tab: the figures its frame draws, in one payload.

The card opens over the board when a company is clicked. Everything on it is on file
already: the value and its parts (``/forecast-verdict``), each line's years (``/forecast``),
sales by product and in all (``/revenue``, ``/financials``), products losing protection
(``/revenue-at-risk``), the cash and how long it lasts (``/runway``), and the company
against its group (``/universe/command?part=focal``). This module only picks, names and adds
up. Pure, and each read may be missing, which leaves its part of the card empty.

Money is in millions of dollars. A figure a share stays in the currency the share trades in.
The parts always add up to the value the rest of the terminal prints: what the named parts
leave is one last part, "Central costs, tax", which holds the company's own costs, its tax
and the steps that carry the value to today.
"""

from __future__ import annotations

import datetime as dt

from universe_board_view import _MONTHS, decision_name, drug_name

LENSES = {"sotp_wacc": "Novatalis, value today", "pe_ntm": "Profit multiple of peers",
          "ev_sales": "Sales multiple of peers", "precedents": "Takeover prices paid",
          "targets": "Analyst targets", "range": "52-week share price",
          "net_cash_only": "Net cash a share", "liquidation": "Cash if wound up"}
DRUGS_SHOWN, CURVES_SHOWN, LAST_YEAR = 7, 3, 2035


def _sig(value, figures=4):
    """A figure cut to the digits a card can show, so the payload stays small."""
    if value is None:
        return None
    return float(f"{value:.{figures}g}") if abs(value) < 10 ** figures else round(value)


def _marketed(line: dict) -> bool:
    return line.get("mode") == "marketed" or bool(line.get("is_marketed"))


# ---- the value ----------------------------------------------------------------------------
def bridge(sotp: dict) -> list:
    """What a share is worth, part by part, adding up to ``equity_per_share``."""
    worth, equity = sotp.get("equity_per_share"), sotp.get("equity")
    if worth is None or not equity:
        return []

    def share(part):
        return (sotp.get(part) or {}).get("per_share") or 0.0

    cash = sotp.get("net_cash_per_share") or 0.0
    parts = [["Marketed", share("marketed")], ["Pipeline", share("pipeline")],
             ["Other sales", share("lines")],
             ["Future research", ((sotp.get("research") or {}).get("value") or 0) * worth / equity],
             ["Net cash" if cash >= 0 else "Net debt", cash]]
    parts.append(["Central costs, tax", worth - sum(v for _, v in parts)])
    least = .005 * max(1, abs(worth))
    return [[k, round(v, 2)] for k, v in parts if abs(v) >= least]


def _a_share(sotp: dict, part: str):
    held = sotp.get(part) or {}
    if held.get("rnpv") and held.get("per_share") is not None:
        return held["per_share"] / held["rnpv"]
    return (sotp["equity_per_share"] / sotp["equity"]) if sotp.get("equity") else 0.0


def newest_sales(revenue: dict | None, since: int) -> dict:
    """{asset: [year, millions of dollars]} for the newest year filed for each product."""
    out: dict = {}
    for r in (revenue or {}).get("rows") or []:
        year, value = r.get("fiscal_year"), r.get("value")
        if year and year >= since and value and r.get("unit") == "USD" \
                and year > (out.get(r["asset_id"]) or [0])[0]:
            out[r["asset_id"]] = [year, _sig(value / 1e6)]
    return out


def drugs(verdict: dict, sales: dict, fx: float) -> tuple[list, int]:
    """The drugs that carry the value, largest first, and how many are counted in all."""
    sotp = verdict["sotp"]
    each = {True: _a_share(sotp, "marketed"), False: _a_share(sotp, "pipeline")}
    lines = [x for x in verdict.get("modelled") or []
             if x.get("counted") and x.get("rnpv_share") is not None]
    lines.sort(key=lambda x: -x["rnpv_share"])
    return [{"n": drug_name(x.get("name")), "id": x.get("asset_id"), "sold": _marketed(x),
             "v": round(x["rnpv_share"] * each[_marketed(x)], 2),
             "peak": _sig((x.get("peak_revenue") or 0) * fx), "peakYear": x.get("peak_year"),
             "odds": round(x.get("pos") or 0, 3), "sales": sales.get(x.get("asset_id")),
             "loe": x.get("loe_year"), "phase": (x.get("phase") or "").replace("Phase ", "Ph ")}
            for x in lines[:DRUGS_SHOWN]], len(lines)


def ahead(forecast: dict | None, fx: float, first: int) -> list:
    """Sales by year as the value counts them: [year, marketed, pipeline at its odds, other]."""
    got = forecast or {}
    by: dict = {y: [0.0, 0.0, 0.0] for y in range(first, LAST_YEAR + 1)}

    def add(line, amounts, place, odds=1.0):
        for year, value in zip(line.get("years") or [], amounts or []):
            if year in by:
                by[year][place] += (value or 0) * odds

    for x in got.get("lines") or []:
        if x.get("counted"):
            sold = _marketed(x)
            add(x, x.get("revenue_share"), 0 if sold else 1, 1.0 if sold else x.get("pos") or 0)
    for x in got.get("streams") or []:
        add(x, x.get("revenue"), 2)
    return [[y] + [_sig(v * fx) for v in vs] for y, vs in by.items()] if got.get("lines") else []


def curves(forecast: dict | None, shown: list, counted: int, fx: float) -> list:
    """Where a company has few drugs, each one's own sales by year if it reaches them."""
    if counted > CURVES_SHOWN:
        return []
    by = {x.get("asset_id"): x for x in (forecast or {}).get("lines") or []}
    return [{"n": d["n"], "sold": d["sold"],
             "p": [[y, _sig((v or 0) * fx)] for y, v in
                   zip(by[d["id"]].get("years") or [], by[d["id"]].get("revenue_share") or [])
                   if y <= LAST_YEAR + 10]}
            for d in shown if d["id"] in by]


# ---- what is filed ------------------------------------------------------------------------
def filed(financials: dict | None, verdict: dict, fx: float) -> tuple[list, dict | None]:
    """Sales by full year, and the twelve months to the newest quarter or half filed since:
    the last full year, less its own part to that date, plus this year's."""
    rows = [r for r in (financials or {}).get("rows") or [] if r.get("metric") == "Revenues"]
    year = {r["fiscal_year"]: r["value"] / 1e6 for r in rows if r.get("period_type") == "FY"}
    for r in verdict.get("reported_revenue") or []:
        year[r["fiscal_year"]] = r["value"]
    part = {r["period_end"]: r["value"] / 1e6 for r in rows if r.get("period_type") == "YTD"}
    years, latest = [[y, _sig(v * fx)] for y, v in sorted(year.items()) if y >= 2019], None
    if part and year:
        end = max(part)
        before = f"{int(end[:4]) - 1}{end[4:]}"
        last = year.get(int(end[:4]) - 1)
        if int(end[:4]) > max(year) and part.get(before) and last:
            latest = {"to": _MONTHS[int(end[5:7]) - 1], "year": int(end[:4]),
                      "v": _sig((last - part[before] + part[end]) * fx)}
    return years, latest


def cliffs(at_risk: dict | None, company: dict) -> list:
    """Products by the year they lose US protection: [year, [[product, $mm], ...]]."""
    got = at_risk or {}
    total = got.get("priced_total")
    dollars = (company.get("loe") or {}).get("priced_total_usd")
    fx = dollars / total if total and dollars else 1
    by: dict = {}
    for bucket in got.get("buckets") or []:
        for x in bucket.get("covered") or []:
            when = str(x.get("loe") or bucket.get("year") or "")[:4]
            if when.isdigit() and (x.get("revenue") or 0) > 0:
                name = str(x.get("brand_name") or x.get("generic_name") or "").split(" /")[0]
                by.setdefault(int(when), []).append([drug_name(name),
                                                     _sig(x["revenue"] * fx / 1e6)])
    return [[y, sorted(p, key=lambda r: -r[1])] for y, p in sorted(by.items())]


def cash(runway: dict | None, fx: float) -> dict | None:
    r = runway or {}
    if not r.get("cash"):
        return None
    return {"v": _sig(r["cash"] / 1e6 * fx), "asOf": r.get("cash_as_of"),
            "months": r.get("runway_months"),
            "burn": _sig(abs(r.get("burn_annual") or 0) / 1e6 * fx)}


# ---- the whole card -----------------------------------------------------------------------
def _event(e: dict) -> list:
    if e.get("short_basis") in ("condition", "title"):
        name = f"{(e.get('conditions') or ['Study'])[0]} study"
    else:
        name = decision_name(e) or drug_name(e.get("short"))
    return [e.get("date") or "", name, "FDA" if e.get("regulatory") else
            (e.get("phase") or "").replace("p", "Ph "), e.get("id")]


def card(ticker: str, focal: dict, got: dict) -> dict:
    """The card's payload. ``focal`` is the company's read against its group; ``got`` holds
    the rest by name: verdict, forecast, revenue, financials, runway, at_risk, trials."""
    f, c = focal.get("focal") or {}, (focal.get("companies") or {}).get(ticker) or {}
    verdict = got.get("verdict") or {}
    sotp = verdict.get("sotp") or {}
    fair, runs = f.get("fair_value") or {}, got.get("runway") or {}
    rate = (fair.get("rating") or {})
    money = sotp.get("fx") or {}
    fx = money.get("rate") or 1
    today = dt.date.fromisoformat(str(focal.get("today"))[:10])
    years, latest = filed(got.get("financials"), verdict, fx)
    # The year in hand is forecast until twelve months ending in it are filed.
    first = max([today.year - 1] + [y for y, _ in years] + ([latest["year"]] if latest else [])) + 1
    # The page's own test: a company with no value on the board has none on its card.
    modelled = (bool(verdict.get("modelled")) and sotp.get("equity_per_share") is not None
                and (c.get("model") or {}).get("value_today") is not None)
    shown, counted = (drugs(verdict, newest_sales(got.get("revenue"), today.year - 2), fx)
                      if modelled else ([], 0))
    street, slip = c.get("street") or {}, c.get("slip") or {}
    score, loe = c.get("score") or {}, c.get("loe") or {}
    low, high = rate.get("forward_low"), rate.get("forward_high")
    trials = got.get("trials") or []
    trials = trials if isinstance(trials, list) else trials.get("trials") or []
    return {
        "t": ticker,
        "range": [round(low, 2), round(high, 2)] if None not in (low, high) else None,
        "street": [street.get("low"), street.get("high")],
        "converted": money.get("currency") if fx != 1 else None,
        "worth": round(sotp["equity_per_share"], 2) if modelled else None,
        "bridge": bridge(sotp) if modelled else [],
        "drugs": shown, "counted": counted,
        "curves": curves(got.get("forecast"), shown, counted, fx) if modelled else [],
        "ahead": ahead(got.get("forecast"), fx, first) if modelled else [],
        "filed": years, "latest": latest,
        "score": [score.get("score"), score.get("rank"), score.get("ranked_of")],
        "pillars": [[k, v.get("score"), v.get("median")]
                    for k, v in (f.get("pillars") or {}).items() if v.get("score") is not None],
        "for": [[x["text"], x.get("source")] for x in f.get("positives") or []][:4],
        "against": [[x["text"], x.get("source")] for x in f.get("negatives") or []][:4],
        "results": [[drug_name(x.get("drug")), x.get("phase"), x.get("outcome"), x.get("date")]
                    for x in f.get("readouts") or []],
        "approvals": [list(a) for a in dict.fromkeys(
            (drug_name(a["label"]), a["date"]) for a in f.get("approvals") or [])],
        "events": [_event(e) for e in f.get("events") or [] if e.get("date")],
        "medicare": [[drug_name(str(z.get("brand") or "").title()), z.get("ipay")]
                     for z in (c.get("ira") or {}).get("selected") or []],
        "moved": [slip.get("slipped"), slip.get("pulled_in")] if slip.get("moved") else None,
        "loe5": loe.get("share_5y"), "deals": (f.get("deals") or {}).get("n"),
        "cliffs": [] if runs.get("runway_months") is not None and runs.get("stage") == "clinical"
        else cliffs(got.get("at_risk"), c),
        "cash": cash(runs, fx), "netCash": _sig(sotp.get("net_cash_per_share")),
        "lenses": [[x["key"], LENSES[x["key"]], _sig(x["low"], 5), _sig(x.get("mid"), 5),
                    _sig(x["high"], 5)] for x in fair.get("lenses") or []
                   if x.get("key") in LENSES and None not in (x.get("low"), x.get("high"))],
        "trials": [] if shown else [
            [drug_name(z.get("asset_name")) or "Study", (z.get("phase") or "").replace("Phase ", "Ph "),
             ((z.get("conditions") or [""])[0]).replace("&#39;", "’"),
             (z.get("primary_completion_date") or "")[:7], z.get("overall_status") or ""]
            for z in trials][:6]}
