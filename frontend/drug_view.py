"""The drug card Key insights opens over itself, built from ``/companies/{ticker}/drugs`` and
the reads the page already has. Pure: no Streamlit and no network (backend/tests/test_drug_view.py).

The drawing is ``components/companypage/drug.js``. The facts are ``backend/drug_cards.py``'s;
the value, the odds, the forecast and the protection date are the ones the page itself shows,
passed in, so a drug never says one thing on the page and another on its card. Nothing here
is worked out beyond a share of the price and a growth between two reported years.
"""

from __future__ import annotations

import re

import insights_view as IV

STUDIES, RIVALS, NEWS, SOURCE = 14, 9, 10, 300       # rows sent of each list, and a source's length
_ROUTES = {"ORAL": "taken by mouth", "SUBCUTANEOUS": "injected under the skin",
           "INTRAVENOUS": "given into a vein", "INTRAMUSCULAR": "injected into muscle",
           "TOPICAL": "put on the skin", "OPHTHALMIC": "put in the eye",
           "RESPIRATORY (INHALATION)": "inhaled", "NASAL": "given in the nose",
           "INTRAVITREAL": "injected into the eye", "INTRATHECAL": "injected into the spinal fluid",
           "SUBLINGUAL": "held under the tongue", "INTRADERMAL": "injected into the skin"}
# What each input is, in plain words, in the order a reader builds the sales from them.
INPUTS = (("base_revenue", "Sales it starts from"), ("revenue_growth_pct", "Growth a year, near term"),
          ("growth_fade_years", "Years that growth fades over"), ("revenue_ceiling_musd", "Highest sales allowed"),
          ("prevalence", "People with it"), ("incidence", "New cases a year"),
          ("eligible_pct", "Share who could take it"), ("penetration_peak_pct", "Share won at its peak"),
          ("list_price_per_patient", "List price"), ("gross_to_net_pct", "Taken off list in rebates"),
          ("net_price_per_patient", "Net price"), ("net_price_decline_pct", "Price falls each year"),
          ("discontinuation_pct", "Patients who stop each year"),
          ("exus_multiple", "Sales outside the US per $1 in it"), ("pos", "Chance of approval"),
          ("layer_pos", "Chance of approval"), ("pos_given_lead", "Chance, if the lead use is approved"),
          ("forecast_start_year", "First year of sales"), ("loe_year", "Protection ends"),
          ("royalty_pct", "Royalty paid"), ("economics_share", "Share the company keeps"))
_ORDER = {k: i for i, (k, _) in enumerate(INPUTS)}
_NAMED = dict(INPUTS)
# How an input was come by: the word shown, and whether it is a fact on file or an estimate.
KINDS = {"filed": ("Filed", True), "published": ("Published", True), "measured": ("Measured", True),
         "analogue": ("Similar drugs", False), "convention": ("Rule of thumb", False),
         "judgement": ("Judgement", False)}
_PCT = {"revenue_growth_pct", "eligible_pct", "penetration_peak_pct", "gross_to_net_pct",
        "net_price_decline_pct", "discontinuation_pct", "pos", "layer_pos", "pos_given_lead",
        "royalty_pct", "economics_share"}
_num = IV._num


def _share(v: float) -> str:
    text = f"{v * 100:.0f}" if abs(v) >= 0.0995 or not v else f"{v * 100:.1f}"
    return text.replace("-", IV.MINUS) + "%"


def _dollars(v: float) -> str:
    text = IV.money(v, 2)
    return f"{IV.MINUS}${text[1:]}" if text.startswith(IV.MINUS) else f"${text}"


def _count(v: float) -> str:
    if v >= 1e6:
        return f"{v / 1e6:,.1f}m".replace(".0m", "m")
    return f"{v:,.0f}"


def input_value(key: str, value, unit: str) -> str:
    """An input as a reader would say it: "$12,718 a year", "14.9m", "34%"."""
    if not _num(value):
        return str(value or "")
    unit = unit or ""
    if key in _PCT:
        return f"{value:.2f}x" if key == "eligible_pct" and value > 1 else _share(value)
    if key in ("base_revenue", "revenue_ceiling_musd"):
        return IV.level(value, (re.search(r"\b[A-Z]{3}\b", unit) or ["USD"])[0])
    if key in ("list_price_per_patient", "net_price_per_patient"):
        code = (re.search(r"\b[A-Z]{3}\b", unit) or ["USD"])[0]
        per = " a course" if "course" in unit else " a year" if "year" in unit else ""
        return f"{IV.CURRENCY.get(code, code + ' ')}{value * 1e6:,.0f}{per}"
    if key in ("prevalence", "incidence"):
        noun = unit.split(" ")[0]
        return _count(value) + (f" {noun}" if noun in ("pregnancies", "procedures", "episodes") else "")
    if key in ("forecast_start_year", "loe_year"):
        return f"{value:.0f}"
    if key == "growth_fade_years":
        return f"{value:g}"
    if key == "exus_multiple":
        return f"${value:.2f}"
    return f"{value:g}"


def _inputs(rows: list, marketed: bool = False) -> list:
    """[{"of", "name", "value", "kind", "fact", "source", "link"}], the drug's own first and
    then each disease's. A drug on sale is approved and selling, so its own row saying so goes."""
    out = []
    for r in sorted(rows or [], key=lambda r: (bool(r.get("of")), r.get("of") or "",
                                               _ORDER.get(r.get("key"), 99))):
        if r.get("key") not in _NAMED or r.get("value") is None:
            continue
        if marketed and not r.get("of") and r["key"] in ("pos", "forecast_start_year"):
            continue
        word, fact = KINDS.get(r.get("kind") or "", ("", False))
        source = str(r.get("source") or "")
        name = _NAMED[r["key"]]
        if r["key"] == "penetration_peak_pct" and re.search(r"\b(?:a|per) year\b|each year", r.get("unit") or ""):
            name = "Share starting it each year, at peak"
        out.append({"of": IV.disease(plain(r.get("of"))), "name": name,
                    "value": input_value(r["key"], r["value"], r.get("unit")), "kind": word, "fact": fact,
                    "source": source if len(source) <= SOURCE else source[:SOURCE].rsplit(" ", 1)[0] + "…",
                    "link": _safe(r.get("link"))})
    return out


# Names that keep their capital where a label's heading is put in sentence case.
_PROPER = re.compile(r"^(?:Alzheimer|Aspergillus|Bacillus|Barrett|Behçet|Burkitt|Candida|Castleman|Chagas|Chester|"
                     r"Clostridioides|Clostridium|Crohn|Cushing|Dravet|Duchenne|Eaton|Ebola|Ellison|Enterococcus|Erdheim|"
                     r"Escherichia|Ewing|Fabry|Fanconi|Fontan|Friedreich|Gastaut|Gaucher|Graves|Haemophilus|Helicobacter|"
                     r"Hippel|Hodgkin|Huntington|Japanese|Kaposi|Lambert|Leber|Lennox|Lindau|Lyme|Merkel|Mycobacterium|"
                     r"Neisseria|Paget|Parkinson|Peyronie|Philadelphia|Pneumocystis|Pompe|Prader|Pseudomonas|Raynaud|Rett|"
                     r"Sj[oö]gren|Staphylococcus|Still|Streptococcus|Tourette|Turner|Waldenstr[oö]m|Wegener|Willebrand|"
                     r"Willi|Wilson|Zollinger)")


def plain(name) -> str:
    """A registry's "Diabetes Mellitus, Type 2" in the order it is said: "type 2 diabetes"."""
    text = str(name or "").strip()
    parts = text.split(", ")
    if len(parts) == 2 and not re.search(r"\band\b", text):
        text = f"{parts[1]} {parts[0]}"
    elif len(parts) == 3:
        text = f"{parts[1]} {parts[2]} {parts[0]}"
    said = IV.disease(text)
    if said[1:2].islower() and not re.search(r"\b(?![IVX]+\b)[A-Z]{2,}", said):
        said = re.sub(r"[a-zà-ÿ]+", lambda m: m[0].capitalize() if _PROPER.match(m[0].capitalize()) else m[0], said.lower())
        said = re.sub(r"\btype (i{1,3}|iv|v)\b", lambda m: "type " + m[1].upper(), said)
    return said[:1].upper() + said[1:]


def _safe(url) -> str:
    url = str(url or "")
    return url if url.startswith("https://") or url.startswith("http://") else ""


def _day(text) -> str:
    """"2027-06" as "Jun 2027", "2026-12-07" as "7 Dec 2026"."""
    m = re.match(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", str(text or ""))
    if not m:
        return str(text or "")
    year, month, day = m.groups()
    if not month:
        return year
    return " ".join(x for x in (str(int(day)) if day else "", IV._MONTHS[int(month) - 1], year) if x)


def _written(text) -> str:
    """DailyMed's "Dec 14, 2026" as "14 Dec 2026"."""
    m = re.match(r"([A-Z][a-z]{2})[a-z]* (\d{1,2}), (\d{4})$", str(text or "").strip())
    return f"{int(m[2])} {m[1]} {m[3]}" if m else str(text or "")


def _effect(e: dict | None) -> str:
    """A result's measured effect in one line, with its interval and what it was against."""
    if not e or not _num(e.get("value")):
        return ""
    def f(v):
        return f"{v:,.3g}".replace("-", IV.MINUS)
    between = f" ({f(e['low'])} to {f(e['high'])})" if _num(e.get("low")) and _num(e.get("high")) else ""
    p = str(e.get("p") or "")
    p = f", p {p}" if p[:1] in "<>=" else f", p={p}" if p else ""
    kind = re.sub(r"\s*\(.*?\)", "", str(e.get("kind") or "")).strip()
    against = [str(a) for a in e.get("arms") or []]
    return (f"{e.get('measure') or 'Primary measure'}: {kind + ' ' if kind else ''}{f(e['value'])}{between}{p}"
            + (f". {against[0]} against {against[-1]}" if len(against) > 1 else ""))


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _studies(s: dict | None, today) -> dict:
    s = s or {}

    def row(r):
        nct = r.get("nct") or ""
        name = r.get("name") or ""
        if re.match(r"Phase [\d/ab]+, ", name):        # a calendar row's own heading, not a study's name
            name = r.get("title") or name.split(", ", 1)[1]
        return {"name": name or r.get("title") or nct, "title": r.get("title") or "",
                "phase": (r.get("phase") or "").replace("Phase ", "Ph "), "what": _upper(IV.disease(re.sub(r"Diabetes Mellitus, Type ([12])", r"Type \1 diabetes", str(r.get("disease") or "")))),
                "n": r.get("n"), "when": _day(r.get("when")), "decision": bool(r.get("decision")),
                "url": _safe(r.get("url")) or (f"https://clinicaltrials.gov/study/{nct}" if nct else "")}

    # A date the registry gave that has gone by: the result is due, or the date has slipped.
    ahead = [{**row(r), "basis": r.get("basis") or "",
              "due": str(r.get("when") or "9") < today.isoformat()[:len(str(r.get("when") or ""))]} for r in (s.get("ahead") or [])[:STUDIES]]
    results = [{**row(r), "outcome": r.get("outcome") or "", "effect": _effect(r.get("effect")),
                "quote": "" if re.match(r"readout \d{10}-", r.get("quote") or "") else r.get("quote") or ""} for r in (s.get("results") or [])[:STUDIES]]
    return {"ahead": ahead, "aheadAll": s.get("aheadAll") or 0, "results": results,
            "resultsAll": s.get("resultsAll") or 0, "open": s.get("open") or 0, "done": s.get("done") or 0}


def _rivals(rows: list) -> list:
    def one(r):
        return {"name": r.get("name"), "by": ", ".join(r.get("by") or []), "company": r.get("company") or "",
                "status": (r.get("status") or "").replace("Phase ", "Ph "), "same": bool(r.get("same")),
                "usd": round(r["usd"]) if _num(r.get("usd")) else None, "year": r.get("year")}
    return [{"disease": plain(g.get("disease")), "label": bool(g.get("label")),
             "sold": [one(r) for r in (g.get("sold") or [])[:RIVALS]], "soldAll": g.get("soldAll") or 0,
             "ahead": [one(r) for r in (g.get("ahead") or [])[:RIVALS]], "aheadAll": g.get("aheadAll") or 0}
            for g in rows or [] if g.get("soldAll") or g.get("aheadAll")]


def _sales(held: dict | None, model: dict | None, currency: str) -> dict | None:
    """Reported years, then the forecast's from the year after, both the company's own share
    in the currency it reports in. ``ends`` is the year the forecast lets protection go."""
    held, model = held or {}, model or {}
    unit = held.get("unit") or currency
    past = [[y, v] for y, v in held.get("years") or [] if _num(v)]
    last = past[-1][0] if past else 0
    ahead = []
    if model and unit == currency:
        ahead = [[y, round(v, 1)] for y, v in zip(model.get("years") or [], model.get("revenue_share") or [])
                 if _num(v) and last < y <= IV.LAST_YEAR]
    # A line whose last reported year is well behind the forecast's first has years no one filed.
    if not past and not any(v for _, v in ahead):
        return None
    share = model.get("share")
    return {"sign": IV.CURRENCY.get(unit, f"{unit} "), "past": past, "ahead": ahead,
            "ends": None if model.get("loe_in_base") else model.get("loe_year"),
            "gone": bool(model.get("loe_in_base")),
            "part": (lambda q: {"year": q["year"], "to": q["quarters"][-1],
                                "value": IV.level(q["value"], q.get("unit") or unit)}
                     if q and q.get("quarters") else None)(held.get("part")),
            "share": round(share, 3) if _num(share) and share < 0.995 else None}


def _guard(p: dict, access: dict, drug: dict, until: dict | None, now: int) -> dict:
    """What protects a marketed drug and what is coming at it, as lines a reader can take one
    at a time: [tone, words, detail]."""
    lines = []
    copy, filers, medicare = p.get("copy") or {}, p.get("filers") or {}, p.get("medicare")
    kind = "Biosimilar" if copy.get("kind") == "biosimilar" else "Generic"
    status = str(copy.get("status") or "")
    if status == "on the market":
        lines.append(["bad", f"{kind} on the market", f"since {_day(copy['since'])}" if copy.get("since") else ""])
    elif status.startswith("licensed"):
        lines.append(["mid", f"{kind} approved, not selling", f"since {_day(copy['since'])}" if copy.get("since") else ""])
    elif status:
        lines.append(["ok", "No copy on file as selling", ""])
    if filers:
        lines.append(["bad" if filers.get("sold") else "mid",
                      f"{filers['n']} generic filer{'' if filers['n'] == 1 else 's'}",
                      f"first sold {_day(filers['sold'])}" if filers.get("sold") else
                      f"one approved {_day(filers['approved'])}" if filers.get("approved") else
                      f"first {_day(filers.get('since'))}, none approved"])
    if medicare:
        lines.append(["mid", "Medicare negotiated price", f"from January {medicare}"])
    d, w, plans = access.get("demand") or {}, access.get("prescribers") or {}, access.get("plans") or {}
    use = []
    if _num(d.get("spend")):
        use.append([f"Medicare Part {d['part']} spend, {d['year']}", IV.level(d["spend"]), "Before rebates, so not revenue"])
    if _num(d.get("patients")):
        grown = _num(d.get("before")) and d["before"] > 0
        use.append([f"Medicare Part {d['part']} patients, {d['year']}", _count(d["patients"]) + (
            f" ({'+' if d['patients'] >= d['before'] else IV.MINUS}{abs(d['patients'] / d['before'] - 1):.0%})" if grown else ""),
            f"{d['before']:,.0f} the year before" if grown else ""])
    if _num(w.get("n")):
        use.append([f"Medicare Part D prescribers, {w['year']}", f"{w['n']:,.0f}", "Medicare Part D only"])
    if plans.get("of"):
        use.append([f"Part D plan lists carrying it, {plans['year']}", f"{plans.get('listing') or 0} of {plans['of']}",
                    "Employer plans are not in this file"])
        if plans.get("listing"):
            use.append(["Of those, ask for approval first", f"{plans.get('asks') or 0} of {plans['listing']}", ""])
    held = until or ({"text": _day(p.get("date")), "date": p.get("date"), "basis": p.get("basis")} if p.get("date") else {})
    date = str(held.get("date") or "")
    years = None
    if re.match(r"\d{4}-\d{2}-\d{2}", date):
        years = round(int(date[:4]) + (int(date[5:7]) - 1) / 12 + int(date[8:10]) / 365 - now, 1)
    basis = str(held.get("basis") or p.get("basis") or "")
    return {"until": held.get("text") or "", "years": years, "gone": bool(p.get("past")) or held.get("text") == "lapsed",
            "basis": basis[:1].upper() + basis[1:], "last": _day(p.get("last")) if p.get("last") else "",
            "lines": lines, "use": use}


def _gate(model: dict | None) -> dict | None:
    """What the drug's next step does to our value a share, where the forecast prices one."""
    g = (model or {}).get("gate") or {}
    if not all(_num(g.get(k)) for k in ("per_share_now", "per_share_success", "per_share_failure")):
        return None
    odds = g.get("p_gate_odds") or {}
    return {"label": g.get("label") or "Next step", "now": _dollars(g["per_share_now"]),
            "works": _dollars(g["per_share_success"]), "fails": _dollars(g["per_share_failure"]),
            "values": [g["per_share_failure"], g["per_share_now"], g["per_share_success"]],
            "odds": IV._point(odds) or (f"{g['p_gate']:.0%}" if _num(g.get("p_gate")) else ""),
            "first": (g.get("evidence") or {}).get("p_gate") == "first cycle",
            "oddsTip": odds.get("display") or "", "why": g.get("why") or ""}


def _set_by(model: dict | None) -> list:
    got: dict = {}
    for p in (model or {}).get("provenance") or []:
        got[p.get("class")] = got.get(p.get("class"), 0) + (p.get("weight") or 0)
    return sorted(([words, round(got[k], 3)] for k, words in IV.SET_BY if got.get(k, 0) >= 0.005),
                  key=lambda q: -q[1])


def _tiles(drug: dict, model: dict, row: dict, figs: dict, close, guard: dict, year: int, sold: dict | None = None,
           currency: str = "USD") -> list:
    """The figures across the top: [figure, what it is, tone, tip]."""
    out = []
    marketed, value = drug.get("marketed"), row.get("value") if row.get("asset_id") else model.get("per_share")
    if _num(value) and (row.get("asset_id") or model):
        out.append([_dollars(value), "of our value a share", "up" if value > 0 else "down",
                    "" if marketed else "Counted at its chance of approval"])
        if _num(close) and close > 0:
            out.append([_share(value / close), "of the share price", "", f"The price is ${IV.money(close, 2)}"])
    if not marketed:
        pos = model.get("pos_odds") or {}
        odds = IV._point(pos) or (_share(model["pos"]) if _num(model.get("pos")) else "")
        if odds:
            out.append([odds, "chance of approval", "", pos.get("display") or ""])
    sales, peak = figs.get("sales"), figs.get("peak")
    if marketed and sales:
        span = re.match(r"Q[1-4][^.]*\d{4}(?=\.)", sales[1])
        out.append([sales[0].replace(" ytd", ""), f"sales, {span[0] if span else year}", "", sales[1]])
        years = (drug.get("sales") or {}).get("years") or []
        if len(years) > 1 and years[-1][0] == year and years[-2][0] == year - 1 and years[-2][1] > 0:
            grew = years[-1][1] / years[-2][1] - 1
            out.append([f"{'+' if grew >= 0 else IV.MINUS}{abs(grew):.0%}", f"{year} on {year - 1}",
                        "up" if grew >= 0 else "down", "As reported, in the currency reported"])
    before = max(((v, y) for y, v in (drug.get("sales") or {}).get("years") or [] if _num(v)), default=None)
    ahead = max(((v, y) for y, v in ((sold or {}).get("ahead") or []) if _num(v)), default=None)
    if marketed and before and ahead and before[0] > ahead[0]:
        out.append([IV.level(before[0], (drug["sales"].get("unit") or currency)), f"peak sales, {before[1]}", "",
                    "Reported. Our forecast does not pass it"])
    elif peak:
        at = re.search(r"\d{4}", peak[1])
        out.append([peak[0], f"peak sales{', ' + at[0] if at else ''}", "", peak[1]])
    if marketed and guard["until"]:
        out.append(["None left" if guard["gone"] else guard["until"], "protection" if guard["gone"] else "protected to",
                    "down" if guard["gone"] else "", guard["basis"]])
    elif not marketed and (model.get("launch") or {}).get("seed_year"):
        out.append([str(model["launch"]["seed_year"]), "first sales in our forecast", "", model["launch"].get("message") or ""])
    return out


# A list a label gives with its bullets lost: "in: adults with X. children with Y". Short words
# before the stop ("H. pylori", "spp.") are no end of a line.
_ITEM = re.compile(r"\s*\u2022\s*|(?<=[A-Za-z)]{4}[.;])\s+(?:and |or )?(?=[a-z]{2})(?!replace)")
# What a boxed warning opens with: its own name for the risk, in capitals.
_RISK = re.compile(r"^((?:(?:[^a-z\s\u2022]*[A-Z][^a-z\s\u2022]+|[B-Z],?|and|or|of|with|in|from|by|for|including|&)\s+)+)(?=\S)")
_SHORT = {"HIV", "HIV-1", "HBV", "HCV", "HDV", "CNS", "QT", "REMS", "PML", "DRESS", "HLH", "HLH/MAS", "MAS", "B", "C", "T", "CMV", "US",
          "TMA", "ICANS", "CRS", "JAK", "JC", "G6PD", "DPD", "VMAT2", "NSAIDS", "TEN", "SJS", "SJS/TEN", "VOD", "RNA", "DNA", "II", "III"}
_JOINS = {"and", "or", "of", "with", "in", "from", "by", "for", "including", "&", "to", "the"}


def _sentence(text: str) -> str:
    """A name in capitals on each word as a phrase, proper names and short forms kept."""
    return _upper(re.sub(r"[A-Za-zÀ-ÿ]+", lambda m: m[0].lower() if m[0][1:].islower() and not _PROPER.match(m[0])
                         else m[0], text))


def use_title(text) -> str:
    """A label's own heading as a line to scan: "Neoadjuvant Treatment of Resectable Non-Small
    Cell Lung Cancer" as "Neoadjuvant treatment of resectable NSCLC". Capitals and the short
    forms in brackets go; no word of the use does."""
    said = re.sub(r"\s*\((?=[^)]*[A-Z][^)]*[A-Z])[A-Za-z0-9+/-]{2,8}\)", "", str(text or ""))
    said = _sentence(re.sub(r"^Treatment of (?:Patients [Ww]ith )?", "", said))
    said = re.sub(r"non-small cell lung (?:carcinoma|cancer)", "NSCLC", said, flags=re.I)
    return _upper(re.sub(r"\s+", " ", said).strip())


def _uses(rows: list | None) -> list:
    """The label's uses: a heading, the words before any list, and the list a line at a time."""
    out = []
    for r in rows or []:
        said, lead, items, seen = r.get("words") or "", "", [], []
        for w in _ITEM.split(said):
            w = re.sub(r"[\s;,]+(?:and|or)$|^(?:and|or)(?:\s+|$)|^uses$", "", w.strip(" ;,:") + (":" if w.rstrip().endswith(":") else ""), flags=re.I)
            told = re.sub(r"[^a-z0-9]", "", re.sub(r"\([^)]*\)", "", w.lower()))
            # A label filed as summary and full section gives its list twice. Only the same words
            # are the same use: two lines of therapy can differ by one.
            if told and not any(told in old for old in seen):
                items.append(w)
                seen.append(told)
        opens = re.match(r"(.{10,}?:)\s+(?=[a-z])", items[0]) if len(items) > 1 else None
        if opens:
            lead, items[0] = opens[1], items[0][opens.end():]
        elif len(items) > 1 and not said.lstrip(" :;,").startswith("\u2022") and not items[0].endswith("."):
            lead, items = items[0], items[1:]
        out.append({"t": use_title(r.get("title")), "lead": _upper(lead), "w": [_upper(w) for w in items]})
    return out


def _warning(text, names: list) -> list:
    """A boxed warning as its risk, in a sentence's case, and what the label says of it. One
    set in capitals throughout, or that names no risk first, is given whole."""
    said = re.sub(r"\s*\[\s*see\b[^\]]*(?:\]|$)|\s*See full prescribing information for complete boxed warning\s*\.?"
                  r"|\s*\(\s*\d+(?:\.\d+)?(?:\s*,\s*\d+(?:\.\d+)?)*\s*\)", "", re.sub(r"\s*[\u25cf\u2022]\s*", " \u2022 ", str(text or "")), flags=re.I)
    said = re.sub(r"\s+([.,;])", r"\1", re.sub(r"^.{0,300}\bWARNINGS?:", "", said)).strip()
    m = _RISK.match(said)
    if not m:
        return ["", said]
    head, rest = m[1].split(), said[m.end():]
    called = {w.upper(): w for n in names for w in str(n or "").split()}
    if len(head) > 1 and head[-1].strip(",") in called and head[-2].lower() not in _JOINS:
        rest = f"{head.pop()} {rest}"
    while head and head[-1].lower() in _JOINS:
        rest = f"{head.pop()} {rest}"
    again = _RISK.match(rest)
    if again and again[1].split()[:len(head)] == head:
        rest = rest[again.end():]
    # the risk's first part named again, as the heading over its own text
    for n in range(len(head) // 2, 0, -1):
        if len(" ".join(head[:n])) > 7 and [w.strip(",.:;") for w in head[-n:]] == [w.strip(",.:;") for w in head[:n]]:
            head = head[:-n]
            break
    if not head or len(head) > 24 or len(" ".join(head)) < 8 or head[0] in called or not re.match(r"[A-Z0-9\u2022]", rest):
        return ["", said]
    risk = " ".join(w if w.strip(",.;:()") in _SHORT or re.match(r"\([A-Z]", w) else called[w] if w in called
                    else re.sub(r"\b([bct])-cell", lambda c: c[1].upper() + "-cell", w.lower()) for w in head)
    return [_upper(risk).strip(" .:,"), rest.strip(" \u2022")]


def _line(drug: dict) -> str:
    """"Tirzepatide, a peptide, injected under the skin"."""
    generic = str(drug.get("generic") or "")
    same = generic.casefold() == str(drug.get("name") or "").casefold()
    made = str(drug.get("modality") or "")
    if made:
        made = f"{'an' if made[0] in 'aeiou' else 'a'} {made}" if not made.startswith("RNA") else f"an {made}"
    routes = list(dict.fromkeys(_ROUTES.get(r, "") for r in drug.get("route") or []))
    words = [w for w in ("" if same else generic.lower() if generic[1:].islower() else generic, made,
                         " or ".join(r for r in routes[:2] if r)) if w]
    said = ", ".join(words)
    return said[:1].upper() + said[1:]


def find(drugs: dict, valued: set):
    """``(name, asset_id) -> card id``. An id is taken as it stands; a name goes to the drug
    called that, one we value before one we do not and one on sale before one in trials."""
    index: dict = {}
    for aid, d in sorted(drugs.items(), key=lambda kv: (int(kv[0]) not in valued, not kv[1].get("marketed"), int(kv[0]))):
        for n in [d.get("name"), *(d.get("names") or [])]:
            index.setdefault(str(n or "").casefold(), aid)

    def look(name, aid=None):
        if aid is not None and str(aid) in drugs:
            return str(aid)
        return index.get(str(name or "").casefold()) if name else None
    return look


def cards(read: dict | None, verdict: dict | None, page: dict, held: dict, figures: dict, year,
          losses: list, currency: str, close, today) -> dict:
    """{card id: card} for every drug ``page`` names, and each of the page's rows given its
    card's id as ``drug``. ``page`` holds the frame's own lists (``assets``, ``next``, ``loe``);
    ``held`` the tab's Key assets rows, ``figures`` the sales and peaks beside them and
    ``losses`` the tab's loss of exclusivity rows, which carry the ids."""
    drugs = (read or {}).get("drugs") or {}
    if not drugs:
        return {}
    models = {a.get("asset_id"): a for a in (verdict or {}).get("modelled") or []}
    look = find(drugs, set(models))
    rows, until = {}, {}
    for kind in ("marketed", "pipeline"):
        for given, shown in zip(((held or {}).get(kind) or {}).get("rows") or [], page["assets"][kind]):
            shown["drug"] = look(given.get("name"), given.get("asset_id"))
            if shown["drug"]:
                rows.setdefault(shown["drug"], given)
                if kind == "marketed" and given.get("meta"):
                    until.setdefault(shown["drug"], {"text": given["meta"], "basis": given.get("basis") or ""})
    for r in page["next"]:
        r["drug"] = look(r.get("name"))
    for given, shown in zip(losses or [], page["loe"]):
        shown["drug"] = look(given.get("asset"))
        if shown["drug"]:
            until[shown["drug"]] = {"text": given.get("when") or "", "date": given.get("date"),
                                    "basis": shown.get("why") or ""}
    wanted = [r["drug"] for r in (*page["assets"]["marketed"], *page["assets"]["pipeline"],
                                  *page["next"], *page["loe"]) if r.get("drug")]
    now = today.year + (today.timetuple().tm_yday - 1) / 365
    out = {}
    for aid in dict.fromkeys(wanted):
        d, model, row = drugs[aid], models.get(int(aid)) or {}, rows.get(aid) or {}
        said = until.get(aid)
        p = d.get("protection") or {}
        if said and p.get("date") and str(p["date"])[:4] == said["text"][-4:] and (
                not said.get("date") or re.fullmatch(r"\d{4}", said["text"])):
            # The page gives the year; the record behind it knows the day and says why.
            said = {**said, "date": p["date"], "basis": p.get("basis") or said.get("basis")}
        guard = _guard(p, d.get("access") or {}, d, said, now) if d.get("marketed") else None
        phase = next((x["phase"] for x in d.get("diseases") or [] if x.get("phase")), "") or model.get("phase") or ""
        sold = _sales(d.get("sales"), model, currency)
        out[aid] = {
            "name": d.get("name"), "kind": "mk" if d.get("marketed") else "pipe",
            "stage": "Marketed" if d.get("marketed") else phase or "Pipeline", "line": _line(d),
            "mech": " and ".join(m if i == 0 or m[1:2].isupper() else m[:1].lower() + m[1:]
                                for i, m in enumerate(d.get("mechanism") or [])), "mechUrl": _safe(d.get("mechanismSource")),
            "shared": d.get("shared") or [],
            "tiles": _tiles(d, model, row, figures.get(int(aid)) or {}, close, guard or {}, year, sold, currency),
            "sales": sold,
            "label": {"uses": _uses(d["label"].get("uses")), "as_of": _written(d["label"].get("as_of")),
                      "url": _safe(d["label"].get("url"))} if d.get("label") else None,
            "warning": _warning(d.get("warning"), [d.get("name"), d.get("generic")]) if d.get("warning") else None,
            "warningElsewhere": bool(d.get("warningElsewhere")),
            "trials": [[_sentence(plain(x["name"])), x.get("phase") or ""] for x in d.get("diseases") or [] if not x.get("label")],
            "dates": [[k, _day(v)] for k, v in (("US approval", d.get("approved")),
                                                ("Newest US use", d.get("newUse")),
                                                ("EU approval", d.get("europe"))) if v],
            "guard": guard, "gate": None if d.get("marketed") else _gate(model),
            "studies": _studies(d.get("studies"), today), "rivals": _rivals(d.get("rivals")),
            "inputs": _inputs(d.get("inputs"), bool(d.get("marketed"))), "setBy": _set_by(model),
            "rate": f"{model['wacc']:.1%}" if _num(model.get("wacc")) else "", "valued": bool(model),
            "news": [{"when": _day(n.get("when")), "kind": n.get("kind") or "", "title": n.get("title") or "",
                      "url": _safe(n.get("url"))} for n in (d.get("news") or [])[:NEWS]]}
    return out
