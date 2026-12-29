"""What the Portfolio tab's frame is given, built from the API's answers (pure).

``payload`` takes the reads ``portfolio_tab_page`` makes and returns one JSON-able dict that
``components/portfolio`` draws. Nothing here works a figure out: products are folded as the
older page folds them, the values, odds and forecast sales are the forecast verdict's, and
reported sales are the revenue call's.

One currency. Product revenue on file arrives in dollars (``/revenue`` converts it), the
verdict's per share figures are in the currency of the close, and its revenue is in millions
of the currency the company reports in. So everything still in the reporting currency is
turned into dollars here at the verdict's own rate, which is the rate ``/revenue`` used.
Sales are carried in billions of dollars. Any read may be missing: its own part is empty.
"""

from __future__ import annotations

import datetime as dt
import re

import dates_view as DV
import portfolio_cards as PC

TRIALS_SHOWN = 14
FIRST_YEAR = 2016            # the oldest reported year a product carries
YEARS_BACK, YEARS_ON = 5, 14
SLIP_DAYS = DV.SLIP_DAYS
OUR_DATE = "year used in our forecast"


def _r(value, places: int = 3):
    return None if value is None else round(value, places)


def _year(value):
    try:
        return int(str(value)[:4]) if value else None
    except ValueError:
        return None


def _day(value):
    return str(value)[:10] if value else None


def _name(text) -> str:
    return str(text or "").replace(" (Copackaged)", "")


def _by_asset(rows) -> dict:
    """The first row for each asset."""
    out: dict = {}
    for row in rows or []:
        out.setdefault(row.get("asset_id"), row)
    return out


def rate_of(verdict: dict) -> tuple:
    """(dollars a unit of the reporting currency, that currency, the day of the rate).
    (1, "USD", None) for a dollar filer."""
    fx = (verdict.get("sotp") or {}).get("fx") or {}
    if fx.get("rate") and fx.get("currency") not in (None, "USD"):
        return fx["rate"], fx["currency"], fx.get("as_of")
    return 1.0, "USD", None


def open_year(revenue: dict, today: dt.date) -> int:
    """The first year the page draws as forecast: the one after the latest full year
    reported, or this year where the last one on file is too old to run on from."""
    years = [int(y) for y in (revenue.get("company_revenue") or {})]
    years += [int(r["fiscal_year"]) for r in revenue.get("rows") or []]
    last = max((y for y in years if y <= today.year), default=None)
    behind = today.year - last if last else None
    if behind in (0, 1) or (behind == 2 and today.month <= 5):
        return last + 1
    return today.year


def last_year(verdict: dict, first: int) -> int:
    """The last year every marketed forecast still runs to. Forecasts end in different
    years, so a total drawn past the first to end would fall for want of a figure."""
    ends = [m["years"][-1] for m in verdict.get("modelled") or []
            if m.get("is_marketed") and m.get("counted") and m.get("years")]
    ends += [s["years"][-1] for s in verdict.get("streams") or [] if s.get("years")]
    return max(first + 1, min(ends + [first + YEARS_ON]))


# --- products -------------------------------------------------------------------------------

def _from_approval(a: dict) -> dict:
    return {"id": a.get("asset_id"), "name": a.get("brand_name") or a.get("generic_name") or "unnamed",
            "gen": a.get("generic_name"), "mod": a.get("modality"), "area": a.get("area"),
            "shelf": a.get("shelf_state"), "appr": a.get("approval_date"),
            "loe": a.get("loe"), "basis": a.get("loe_basis"), "vloe": a.get("valued_loe"),
            "vbasis": a.get("valued_loe_basis"), "vpast": a.get("valued_loe_past"),
            "ident": a.get("loe_identifier"), "rev": a.get("revenue"), "ry": a.get("revenue_year"),
            **({"gone": True} if a.get("approval_status") == "missing_record" else {})}


def fold_products(approvals: list, exclusivities: list, modelled: list, rows: list) -> list:
    """One entry a product. Approvals repeat by indication and the earliest date stands; a
    biologic licensed by CBER has no approval row and comes from its exclusivity; and a
    product the forecast values with neither on file comes from the forecast."""
    found: dict = {}
    for a in approvals:
        key = a.get("asset_id") or a.get("brand_name") or a.get("application_number")
        held = found.get(key)
        if held is None:
            found[key] = _from_approval(a)
        elif a.get("approval_date") and (not held["appr"] or a["approval_date"] < held["appr"]):
            held["appr"] = a["approval_date"]
    have = {p["id"] for p in found.values()}
    for e in exclusivities:
        if e.get("brand_name") and e.get("asset_id") not in have:
            have.add(e.get("asset_id"))
            found[f"x{e.get('asset_id')}"] = _from_approval({**e, "approval_date": None})
    sold = _by_asset(rows)
    for m in modelled:
        if m.get("is_marketed") and m["asset_id"] not in have:
            have.add(m["asset_id"])
            row = sold.get(m["asset_id"]) or {}
            found[f"m{m['asset_id']}"] = _from_approval({
                "asset_id": m["asset_id"], "brand_name": m["name"], "area": row.get("area"),
                "generic_name": row.get("generic_name"), "modality": row.get("modality")})
    return list(found.values())


def _forecast(m: dict, rate: float) -> dict:
    """What the forecast says of one asset, in billions of dollars."""
    years, whole = m.get("years") or [], m.get("peak_revenue")
    ours = [(x or 0) * rate / 1e3 for x in m.get("revenue_share") or []]
    peak = max(ours, default=0)
    # The peak is of the company's own share, which is what its value and the build carry.
    # Where a partner takes the rest, the whole drug's peak goes beside it.
    partnered = bool(peak and whole and whole * rate / 1e3 > peak * 1.01)
    return {"ps": _r(m.get("per_share"), 4), "peak": _r(peak) if peak else None,
            "py": years[ours.index(peak)] if peak else None, "my": m.get("loe_year"), "fy": years,
            "fr": [_r(x) for x in ours],
            **({"whole": _r(whole * rate / 1e3)} if partnered else {}),
            "wacc": _r(m.get("wacc"), 4), **({} if m.get("counted") else {"nc": 1})}


def _stack(s: dict, rate: float) -> dict:
    """What sets the date, who has challenged it and how far it could move."""
    governs, filed = s.get("governing") or {}, s.get("paragraph_iv")
    ends, erosion = s.get("loe_range") or {}, s.get("erosion")
    legs = [ends.get(k) for k in ("bear", "base", "bull")]
    return {"gov": [governs["identifier"], governs.get("kind")] if governs.get("identifier") else None,
            "later": s.get("later_patents"), "lto": str(s.get("later_to") or "")[:4],
            "piv": ([filed["filers"], filed.get("first_submission"), filed.get("first_approval"),
                     filed.get("first_marketing")] if filed else None),
            "rng": ([x for leg in legs for x in (leg["date"][:10], _r(leg["npv"] * rate, 0))]
                    if all(leg and leg.get("date") and leg.get("npv") is not None for leg in legs)
                    else None),
            "ero": [erosion.get("row"), erosion.get("year1_pct"), erosion.get("sample_n")]
                   if erosion else None}


def _medicare(b: dict) -> dict:
    return {"part": b.get("part"), "y": b.get("latest_year"), "sp": _r((b.get("spending") or 0) / 1e9),
            "g": _r(b.get("spend")), "pt": _r(b.get("patients")), "use": _r(b.get("intensity")),
            "pr": _r(b.get("price")), "us": _r(b.get("us_growth")), "mg": _r(b.get("model_growth"))}


def _so_far(y: dict, rate: float):
    """The year so far for a product with no recent full year: [year, quarters, sales]."""
    if not y or y.get("value") is None:
        return None
    return [y.get("year"), y.get("quarters") or [],
            _r(y["value"] * (rate if y.get("unit") not in (None, "USD") else 1) / 1e9)]


def _studies(rows: list) -> list:
    """[number, title, phase, status, date, patients], the furthest phase first."""
    return sorted(rows, key=lambda x: (-(PC.phase_position(x[2]) or 0), x[4] or "9"))[:TRIALS_SHOWN]


def _moved(rows) -> list:
    return [{"nct": x["nct"], "was": x["was"], "now": x["now"], "days": x.get("days")}
            for x in rows or []]


def products(got: dict, rate: float, moved: dict) -> list:
    """Every product, the most valuable first."""
    verdict, revenue = got["verdict"], got["revenue"]
    rows, modelled = revenue.get("rows") or [], verdict.get("modelled") or []
    model = {m["asset_id"]: m for m in modelled}
    stack, copies = _by_asset(got["stack"].get("products")), _by_asset(got["competitors"].get("products"))
    priced, demand = _by_asset(got["ira"].get("selected")), _by_asset(got["split"].get("brands"))
    access = _by_asset(got["payer"].get("brands"))
    so_far = got["ytd"].get("products")
    so_far = so_far if isinstance(so_far, dict) else {}
    labels = got["labels"]
    trials: dict = {}
    for x in got["trials"].get("trials") or []:
        trials.setdefault(x.get("asset_id"), []).append(x)
    out = []
    for p in fold_products(got["approvals"].get("approvals") or [],
                           got["exclusivities"].get("assets") or [], modelled, rows):
        a, called = p["id"], (p["name"] or "").lower()
        known = a is not None
        open_studies = trials.get(a, []) if known else []
        d = {**p, "name": _name(p["name"]), "loe": _day(p["loe"]), "vloe": _day(p["vloe"]),
             "vpast": bool(p["vpast"]), "rev": _r(p["rev"] / 1e9, 4) if p["rev"] else None,
             "hist": {int(q["fiscal_year"]): _r(q["value"] / 1e9, 4) for q in rows
                      if known and q.get("asset_id") == a and q.get("value") is not None
                      and int(q["fiscal_year"]) >= FIRST_YEAR},
             "g": _r(PC.growth(PC.history(rows, a))) if known else None,
             "mv": _moved(moved.get(a)) if known else [], "nt": len(open_studies),
             "st": _studies([[x["nct_id"], x["title"], x["phase"], x["overall_status"],
                              x["primary_completion_date"], x.get("enrollment")]
                             for x in open_studies])}
        m = model.get(a) if known else None
        if m:
            d.update(_forecast(m, rate), b=_r((m.get("base_revenue") or 0) * rate / 1e3),
                     share=m.get("share"),
                     prov=[[q["class"], q["words"], _r(q["weight"])]
                           for q in m.get("provenance") or [] if isinstance(q, dict)],
                     regions=[[q["label"], _r(q["share"], 2), q["loe_year"]]
                              for q in m.get("regions") or []])
            if not (d["loe"] or d["vloe"]) and m.get("loe_year"):
                # No register gives a date, so the one the value rests on is shown as that.
                d.update(vloe=f"{m['loe_year']}-12-31", vbasis=OUR_DATE)
        if not known:
            out.append(d)
            continue
        if so_far.get(str(a)):
            d["ytd"] = _so_far(so_far[str(a)], rate)
        if a in stack:
            d["stack"] = _stack(stack[a], rate)
        if a in copies:
            c = copies[a]
            d["comp"] = [c.get("status"), c.get("kind"), c.get("since"), c.get("licensed")]
        if a in priced:
            d["ira"] = [priced[a].get("ipay"), _r(priced[a].get("ceiling_cut"))]
        if a in demand:
            d["md"] = _medicare(demand[a])
        if a in access:
            b = access[a]
            d["pay"] = [b.get(k) for k in ("prescribing_year", "prescribers", "claims",
                                           "formularies_listing", "formularies_total",
                                           "pa_formularies")]
        label = next((x for x in labels.get("current") or []
                      if (x.get("drug_name") or "").lower() == called), None)
        if label:
            d["label"] = [label.get("effective_time"), label.get("spl_version"),
                          label.get("population_text")]
        added = [x["approval_date"] for x in labels.get("supplements") or []
                 if (x.get("brand_name") or "").lower() == called and x.get("description") == "Efficacy"]
        if added:
            d["supp"] = added[:4]
        out.append(d)
    out.sort(key=lambda d: (-(d["ps"] if d.get("ps") is not None else -1), -(d["rev"] or 0), d["name"]))
    return out


# --- compounds ------------------------------------------------------------------------------

def _launch(q: dict) -> dict:
    return {"flag": q.get("flag"), "seed": q.get("seed_year"), "first": q.get("first_possible_year"),
            "dec": q.get("decision_date"), "msg": q.get("message")}


def compounds(got: dict, rate: float, moved: dict, group) -> list:
    """Every compound in development, in the older page's order. ``group`` is the app's own
    rule for the phase a compound is filed under."""
    verdict = got["verdict"]
    book, modelled = PC.book_from_verdict(verdict), verdict.get("modelled") or []
    model, launch = {m["asset_id"]: m for m in modelled}, _by_asset(got["launch"].get("assets"))
    shares = verdict.get("diluted_shares")
    done: dict = {}
    for x in got["completed"].get("trials") or []:
        done[x.get("asset_id")] = done.get(x.get("asset_id"), 0) + 1
    listed = list(got["programmes"].get("programmes") or [])
    have = {p.get("asset_id") for p in listed}
    listed += [{"asset_id": m["asset_id"], "name": m["name"], "phase": m.get("phase"), "studies": [],
                "areas": [], "source": "model"}
               for m in modelled if not m.get("is_marketed") and m["asset_id"] not in have]
    out = []
    for p in PC.pipeline_order(listed, book):
        a = p.get("asset_id")
        said, m = book.get(a) or {}, model.get(a) or {}
        if m.get("is_marketed"):
            continue                    # approved since: it is on the marketed side
        ran = PC.studies_summary(p.get("studies"))
        d = {"id": a, "name": _name(p.get("name")), "mod": p.get("modality"), "ph": group(p),
             "area": PC.lead_area(p), "n": ran["n"], "enr": ran["enrolling"], "pts": ran["patients"],
             "next": list(PC.next_event(p, said)), "mv": _moved(moved.get(a)), "done": done.get(a, 0),
             "st": _studies([[x["nct_id"], x["title"], x["phase"], x["status"], x["due"], x["enrollment"]]
                             for x in p.get("studies") or []])}
        if p.get("source") == "filing":
            d["ev"] = p.get("evidence")
        if said.get("per_share") is not None:
            d["ps"] = _r(said["per_share"], 4)
        if m and said.get("state") == "valued":
            odds, gate = m.get("pos_odds") or {}, m.get("gate") or {}
            d.update(_forecast(m, rate), pos=_r(m.get("pos"), 4), iv=odds.get("interval"),
                     up=_r(said.get("pass"), 4), dn=_r(said.get("miss"), 4), gate=gate.get("label"),
                     un=_r((m.get("npv_share") or 0) * 1e6 / shares) if shares else None)
            d["l0"] = next((y for y, x in zip(m.get("years") or [], m.get("revenue_share") or [])
                            if (x or 0) > 0), None)
            if a in launch:
                d["lt"] = _launch(launch[a])
        out.append(d)
    return out


# --- the page -------------------------------------------------------------------------------

READS = ("verdict", "approvals", "programmes", "trials", "revenue", "exclusivities", "stack", "split",
         "changes", "competitors", "ira", "completed", "launch", "payer", "ytd", "labels", "at_risk")


def nothing_sold(count: int, stage: str) -> str:
    """Why the marketed side is empty, where it is."""
    if count:
        return ""
    if stage == "clinical":
        return ("Nothing on the market. Its filings report no product sale and no approval is on "
                "file. What it is developing is on the Pipeline side.")
    return ("No marketed product or approval is linked here. This is missing coverage, not "
            "evidence that the company has no products.")


def payload(got: dict, *, ticker: str, name: str, today: dt.date, group, colours: dict, areas: dict,
            short: dict, stage: str = "", failed=(), waiting=()) -> dict:
    """The page's data. ``colours`` is the build's {asset id: colour}, ``areas`` {area: colour}
    and ``short`` the areas' short names, all the app's own."""
    got = {k: got.get(k) or ([] if k == "changes" else {}) for k in READS}
    verdict, revenue = got["verdict"], got["revenue"]
    rate, currency, rate_day = rate_of(verdict)
    slips = DV.slip_rows(got["changes"] or [], today)
    moved = PC.moved_by_asset(slips, got["trials"].get("trials") or [])
    sold, coming = products(got, rate, moved), compounds(got, rate, moved, group)
    first = open_year(revenue, today)
    totals = {int(y): _r(x["value"] / 1e9) for y, x in (revenue.get("company_revenue") or {}).items()
              if x.get("value") is not None and x.get("unit") == "USD" and int(y) >= first - 9}
    tagged = [int(r["fiscal_year"]) for r in revenue.get("rows") or [] if r.get("value") is not None]
    parts = verdict.get("sotp") or {}
    mk, pp = parts.get("marketed") or {}, parts.get("pipeline") or {}
    summary = PC.pipeline_summary(got["programmes"].get("programmes") or [],
                                  PC.book_from_verdict(verdict), today)
    risk = got["at_risk"]
    risk_rate = rate if risk.get("currency") not in (None, "USD") else 1
    typical = (got["split"].get("baseline") or {}).get("D")
    bound = {m["nct"] for rows in moved.values() for m in rows}
    due = summary.get("next")
    return {
        "t": ticker, "name": name, "day": today.isoformat(), "first": first,
        "end": last_year(verdict, first), "y0": max(tagged, default=max(totals, default=first - 1)),
        "fx": [currency, _r(rate, 4), rate_day] if currency != "USD" else None,
        "none": nothing_sold(len(sold), stage), "failed": list(failed), "waiting": list(waiting),
        "mk": [mk.get("n") or 0, _r(mk.get("per_share") or 0, 4)],
        "pp": [pp.get("n") or 0, _r(pp.get("per_share") or 0, 4), _r(pp.get("per_share_unrisked"), 4)],
        "tot": totals, "products": sold, "compounds": coming,
        "lines": [{"line": s["line"], "base": _r((s.get("base_revenue") or 0) * rate / 1e3),
                   "fy": s.get("years") or [],
                   "fr": [_r((x or 0) * rate / 1e3) for x in s.get("revenue") or []]}
                  for s in verdict.get("streams") or []],
        "risk": [[b["year"], _r((b.get("revenue") or 0) * risk_rate / 1e9)]
                 for b in risk.get("buckets") or []],
        "riskTot": _r((risk.get("priced_total") or 0) * risk_rate / 1e9),
        "late": summary["late"], "due": list(due) if due else None,
        "loose": [x["nct"] for x in slips if x["nct"] not in bound], "slipDays": SLIP_DAYS,
        "medY": got["split"].get("latest_year"),
        "typical": ({"g": _r(typical.get("spend")), "pt": _r(typical.get("patients")),
                     "pr": _r(typical.get("price"))} if typical else None),
        "payer": payer_words(got["payer"]),
        "pal": {str(k): c for k, c in colours.items()}, "area": areas, "short": short,
    }


def payer_words(payer: dict) -> dict | None:
    """What the access figures cover, and the National Library of Medicine's statement, which
    has to stand on every view made from its drug codes."""
    brands = payer.get("brands") or []
    if not brands:
        return None
    years = {b["prescribing_year"] for b in brands if b.get("prescribing_year")}
    lists = {str(b["release_date"])[:7] for b in brands if b.get("release_date")}
    said = ["Medicare Part D only"]
    if years:
        said.append(f"prescribers {max(years)}")
    if lists:
        said.append(f"plan lists {PC.month_text(max(lists))}")
    return {"cover": ", ".join(said), "nlm": payer.get("attribution")}


def asset_for(application, approvals: list):
    """The product an application number names. An approval clicked on another tab arrives as
    one, since it is the only product number that survives the change feed."""
    wanted = re.sub(r"\s+", "", str(application or ""))
    if not wanted:
        return None
    return next((a.get("asset_id") for a in approvals or []
                 if re.sub(r"\s+", "", str(a.get("application_number") or "")) == wanted), None)
