"""What the Comps board is given (docs/design/comps-tab.md): the terminal's own reads, cut to
the fields the frame draws. No figure is worked out here but counts. The companies come with
every payload; the other pages' figures are parts, each asked for by name when its page is
opened: ``index``, ``ind:<id>``, ``score:<id>``, ``end:<id>:<key>``, ``areas`` and ``pipe``.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse

# The diseases whose best drugs run across the top of the Indications page, by the registry's
# own heading: the most contested here, one for each area the companies meet in.
LEADING = ("Carcinoma, Non-Small-Cell Lung", "Obesity", "Breast Neoplasms", "Prostatic Neoplasms",
           "Colitis, Ulcerative", "Dermatitis, Atopic", "Multiple Myeloma", "Asthma",
           "Alzheimer Disease", "Arthritis, Rheumatoid", "Lupus Erythematosus, Systemic")

REVISION = ("metric", "period", "value", "first_value", "first_as_of", "as_of", "n")
GAIN = ("asset_id", "name", "ticker", "nct_id", "phase", "weeks", "arm", "n", "value", "placebo",
        "reference_kind", "reference_arm", "benefit", "proven", "estimate", "ci", "flags")
SAFETY = ("asset_id", "name", "ticker", "trials", "control_kind", "participants",
          "placebo_participants", "serious_rate", "withdrawn_rate", "placebo_serious_rate",
          "placebo_withdrawn_rate")
MODEL = ("per_share", "pos", "peak_revenue", "peak_year", "currency")
REGIMEN = ("participants", "dose", "form", "frequency", "duration")
METHOD = ("efficacy", "safety", "evidence", "overall", "uncertainty", "caveat")
_PART = re.compile(r"(index|areas|pipe)|(ind|score):(\d+)|end:(\d+):(.+)", re.S)


def pick(row, keys) -> dict:
    row = row or {}
    return {k: row.get(k) for k in keys}


def stamp(value) -> str:
    """A digest of strict JSON: a figure that is not finite raises here, not in the frame."""
    text = json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def companies(payload: dict) -> dict:
    """``/comps/valuation`` without what the board never draws. ``payload`` is left alone."""
    out = {k: v for k, v in payload.items() if k not in ("companies", "scorecard")}
    rows = []
    for c in payload.get("companies") or []:
        row = {k: v for k, v in c.items() if k not in ("history", "screen_extras", "detail")}
        row["detail"] = {"revisions": [pick(r, REVISION) for r in (c.get("detail") or {}).get("revisions") or []]}
        row["market"] = {k: v for k, v in (c.get("market") or {}).items() if k != "spark_90d"}
        rows.append(row)
    card = dict(payload.get("scorecard") or {})
    card["companies"] = {t: {k: v for k, v in (s or {}).items() if k != "facts"}
                         for t, s in (card.get("companies") or {}).items()}
    return {**out, "companies": rows, "scorecard": card}


def usable(payload: dict) -> bool:
    """Whether the ranked board can be drawn: some companies, and a scorecard with a cohort."""
    card = (payload or {}).get("scorecard") or {}
    return bool((payload or {}).get("companies") and card.get("companies") and card.get("cohorts")
                and (card.get("method") or {}).get("pillars"))


def index(rows: list) -> dict:
    at = {r["name"]: r["id"] for r in rows}
    return {"index": [pick(r, ("id", "name", "companies", "tickers")) for r in rows],
            "leading": [at[n] for n in LEADING if n in at]}


def _drug(a: dict) -> dict:
    e, s, v = a.get("efficacy") or {}, a.get("safety") or {}, a.get("evidence") or {}
    return {"id": a["asset_id"], "n": a["name"], "t": a["ticker"], "st": a["stage"],
            "bx": bool(a.get("boxed")), "o": a.get("overall"), "e": e.get("score"),
            "s": s.get("score"), "v": v.get("score"), "rk": a.get("rank"),
            "rr": a.get("rank_range"), "pl": bool(a.get("placed")),
            "reg": pick(a.get("regimen"), REGIMEN), "tr": a.get("trials_with_results"),
            "li": [*(e.get("lines") or []), *(s.get("lines") or [])], "care": s.get("read_with_care"),
            "why": a.get("why_not")}


def scored(overview: dict) -> list:
    """The drugs a disease's scorecard placed, for the tile that names its best."""
    return [pick(_drug(a), ("id", "n", "t", "o", "rk", "pl"))
            for a in overview["scorecard"]["assets"] if a.get("placed")]


def end(overview: dict) -> dict | None:
    """One shared measure and every drug's gain over its own control on it."""
    e = overview.get("endpoint")
    if not e:
        return None
    return {"key": e.get("key"), "title": e.get("title"), "measure": e.get("measure"),
            "units": e.get("units"), "rows": [pick(r, GAIN) for r in overview.get("ranked") or []]}


def _candidate(c: dict) -> dict:
    return {"id": c["asset_id"], "n": c["name"], "t": c["ticker"], "st": c["stage"],
            "mk": bool(c.get("is_marketed")), "br": (c.get("brands") or [None])[0],
            "me": (c.get("mechanisms") or [{}])[0].get("value"), "bx": bool(c.get("boxed_warning")),
            "tr": len(c.get("trials") or []), "wr": c.get("with_results"),
            "m": pick(c["model"], MODEL) if c.get("model") else None}


def disease(overview: dict, landscape: dict, klass: dict | None) -> dict:
    first, card = end(overview), overview["scorecard"]
    out = {"id": overview["indication"]["id"], "name": overview["indication"]["name"],
           "measures": [pick(e, ("key", "measure", "drugs")) for e in overview.get("endpoints") or []],
           "ends": [first] if first else [], "assets": [_drug(a) for a in card["assets"]],
           "method": pick(card.get("method"), METHOD),
           "cands": [_candidate(c) for c in landscape.get("candidates") or []],
           "safety": [pick(s, SAFETY) for s in landscape.get("safety") or []]}
    if klass and klass.get("series"):
        out["cls"] = {k: klass.get(k) for k in ("label", "series", "pool", "outside")}
    return out


def area(slug: str, page: dict) -> dict:
    out = {k: v for k, v in page.items() if k != "method_long"}
    out["companies"] = [{**c, "clinical": {**(c.get("clinical") or {}),
                                           "drugs": ((c.get("clinical") or {}).get("drugs") or [])[:5]}}
                        for c in page.get("companies") or []]
    return {**out, "slug": slug}


def pipelines(rows: list, productivity: dict) -> dict:
    return {"pipe": [{"ticker": r["ticker"], "c": r["compounds"]} for r in rows],
            "rd": {"placed": (productivity or {}).get("placed") or []}}


def part(name: str, get):
    """One named part, read through ``get(path)`` and cut to size. ValueError on a name the
    board does not use: the name comes from the browser."""
    m = _PART.fullmatch(str(name))
    if not m:
        raise ValueError(f"no such part: {name!r}")
    if m[1] == "index":
        return index(get("/indications"))
    if m[1] == "areas":
        return [area(a["slug"], get(f"/areas/{urllib.parse.quote(a['slug'])}")) for a in get("/areas")]
    if m[1] == "pipe":
        return pipelines(get("/pipeline"), get("/productivity/scorecard"))
    if m[4]:
        return end(get(f"/indications/{m[4]}/overview?endpoint={urllib.parse.quote(m[5], safe='')}"))
    overview = get(f"/indications/{m[3]}/overview")
    if m[2] == "score":
        return scored(overview)
    klass = get(f"/indications/{m[3]}/class") if overview["indication"].get("class_view") else None
    return disease(overview, get(f"/indications/{m[3]}/landscape"), klass)
