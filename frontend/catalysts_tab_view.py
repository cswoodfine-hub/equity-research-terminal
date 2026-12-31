"""What the Catalysts frame is given (docs/design/catalysts-tab.md).

``payload`` turns two reads of the API into one plain dict: ``/catalysts/view``, through the
builders the older page already draws from (``catalysts_readouts``, ``catalysts_view``,
``insights_view``, ``share_range_view``), and ``/catalysts/tab``, the studies, the earlier
trials, the results and the evidence read by hand. The dates and names are put in words here;
the frame lays them out. Nothing here changes a figure or works one out, except the odds of a
gate whose legs were stated without one, which are read back from the legs.
"""

from __future__ import annotations

import datetime as dt
import re

import catalysts_readouts as CR
import catalysts_view as CV
import insights_view as IV
import odds_text as OT
import share_range_view as SR
import watch_view as WV

SAME_RESULT_DAYS = 4          # a row of the readout record this near a listed result is that result
STUDIES_SHOWN = 9
PRESSED = "Recorded on this page that day. The day of the result is not on file."
_TAGS = re.compile(r"<[^>]+>")
# Why a report is held, in the words the older page's list used.
HELD = {"outcome_not_read": "Study certain, outcome not read", "not_tied": "Tied to no study",
        "awaiting_register": "Approval reported, register not yet updated", "held": "Held for a person",
        "unpriced": "Result on a modelled drug, no odds moved"}
COST_FACTS = {"cost to reach": "Cost to reach it, a share", "net": "Its odds times the win, less that cost",
              "at DiMasi's level": "Cost at the higher published estimate"}


def plain(markup) -> str:
    return _TAGS.sub("", str(markup or "")).replace("&middot;", "·").strip()


def clip(text, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def cap(text):
    return text[:1].upper() + text[1:] if text else text


def _disease(name) -> str:
    """The disease in Key insights' plain words, an abbreviation never repeated as itself."""
    if not name:
        return ""
    # A bracket with a comma in it is cut away whole when nothing else would be left:
    # "IgA nephropathy (glomerulonephritis, IgA)" came out blank.
    said = IV.disease(name) or IV.disease(re.sub(r"\s*\([^)]*\)", "", name))
    return re.sub(r"^(.+) \(\1\)$", r"\1", cap(said))


def words(iso) -> str | None:
    """"13 Aug 2026", or "Aug 2026" where the date is a month alone."""
    day, month = CV.day_or_month(str(iso or "")[:10])
    if day is None:
        return None
    return f"{'' if month else f'{day.day} '}{CV.MON[day.month - 1][:3]} {day.year}"


def month_of(iso) -> str | None:
    """A registry date as its month: it is an estimate, and never shown as a day."""
    day, _ = CV.day_or_month(str(iso or "")[:10])
    return None if day is None else f"{CV.MON[day.month - 1][:3]} {day.year}"


def last_day(iso) -> str | None:
    """The day an axis places a date on: a month alone stands at its last day."""
    day, month = CV.day_or_month(str(iso or "")[:10])
    if day is None:
        return None
    if month:
        day = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return day.isoformat()


def link(url) -> str | None:
    return url if str(url or "").startswith(("http://", "https://")) else None


def short_phase(phase) -> str:
    return (phase or "").replace("Phase ", "Ph ").strip()


# ------------------------------------------------------------------------- one readout
def _odds(g: dict) -> tuple:
    """(the odds, as printed, their range). Legs stated without odds carry them all the same:
    today's value sits between the two legs in proportion."""
    told = g.get("p_gate_odds") or {}
    shown = str(told.get("display") or "")
    p, now, win, lose = CV._num(g.get("p_gate")), g.get("now"), g.get("success"), g.get("failure")
    if p is None and None not in (now, win, lose) and win != lose and shown and "no free" not in shown:
        p = (now - lose) / (win - lose)
    if p is None:
        return None, None, ""
    return p, str(told.get("short") or CR.prob(p)).split(" ")[0], re.sub(r"^\S+ ?", "", shown)


def _facts(kit, gate: dict, error) -> list:
    """The cost to reach the gate and what is left of its value after it, from the Forecast
    tab's own builder, as [name, figure, note, tip]."""
    if kit is None:
        return []
    told = kit.gate_summary({"gate": gate.get("verdict_gate") or {}, "launch": gate.get("launch") or {}},
                            gate.get("development"), error)
    return [[COST_FACTS[x["k"]], x.get("v"), x.get("note") or "", x.get("tip") or ""]
            for x in (kit.gate_rows(told) if told else []) if x.get("k") in COST_FACTS]


def _gate(g: dict, tier: tuple, close, fda: bool, kit, error) -> dict:
    p, odds, spread = _odds(g)
    dev, model, launch = g.get("development") or {}, g.get("model") or {}, g.get("launch") or {}
    at, stake = dev.get("gate") or {}, g.get("stake") or {}
    behind = [s for stage in dev.get("stages") or [] for s in stage.get("studies") or []]
    out = {
        "gain": g["gain"], "risk": g["risk"], "held": g["held_part"],
        "heldNote": (g.get("held") or {}).get("note") if g["held_part"] > .004 else None,
        "p": p, "odds": odds, "range": spread, "now": g["now"], "pass": g["success"], "fail": g["failure"],
        "tier": tier[0], "rank": tier[1], "of": tier[2],
        "appr": g.get("pos_now_display"), "apprPass": g.get("pos_success_display"),
        "apprFail": g.get("pos_failure_display"), "basis": g.get("basis"), "stated": g.get("legs_basis") == "stated",
        "peak": model.get("peak_revenue"), "peakYear": model.get("peak_year"), "loe": model.get("loe_year"),
        "cost": at.get("cost_usd_mm"), "costNote": at.get("basis"), "facts": _facts(kit, g, error),
        "launch": words(launch.get("decision_date")), "launchYear": launch.get("seed_year"),
        "studies": [{"nct": s["nct_id"], "title": s["title"], "done": words(s["primary_completion"])}
                    for s in behind[:STUDIES_SHOWN]],
        "steps": [{"k": s["label"], "p": s["p"], "v": s.get("value_if_passed_per_share")}
                  for s in (dev.get("ladder") or {}).get("rows") or []],
    }
    if kit is not None and stake and kit.stake_resolvable(stake):
        out["rec"] = stake["id"]
    else:
        out["recNo"] = CV.resolve_text(g)
    return out


def _size(row: dict, moves: dict, close) -> str | None:
    """The one word Key insights gives the same readout (``share_range_view.event_size``)."""
    size = getattr(SR, "event_size", None)
    if size is None:
        return None
    g, ours = row.get("g"), None
    if g and g["p"] is not None and close:
        ours = (g["p"] * abs(g["gain"]) + (1 - g["p"]) * abs(g["risk"])) / close
    typical = ((moves.get("phases") or {}).get(row["phase"]) or {}).get("typical") if row["phase"] else None
    got = size(typical, ours)
    return got["word"] if got else None


def reading(extra: dict, asset_id, stage: str, nct) -> dict | None:
    """The evidence read by hand for this very readout: the same drug, the same stage, and the
    same study where the reading names one. A reading for a study that has since reported, or
    for another of the drug's trials, is not shown on this one."""
    for e in (extra.get("evidence") or {}).get("rows") or []:
        if asset_id in e["asset_ids"] and e["stage"] == stage and (not e.get("nct") or e["nct"] == nct):
            return e
    return None


def _row(r: dict, extra: dict, slips: dict, tiers: dict, close, kit, error) -> dict:
    g, e = r["gate"], r["event"] or {}
    if g and (g["gain"] is None or g["risk"] is None or _odds(g)[0] is None):
        g = None                                      # a side or the odds have no figure: nothing to draw
    nct = e.get("nct") or r.get("nct")
    study = (extra.get("studies") or {}).get(nct) or {}
    asset = (g or {}).get("asset_id") or e.get("asset_id") or e.get("gate_asset")
    fda = r["ph"] == "filed" or e.get("kind") in ("PDUFA", "EMA decision", "AdCom")
    stake = (g or {}).get("stake") or {}
    disease = r["ind"]
    if not disease and g:
        told = re.search(r"PDUFA,?\s*(?:treatment of\s*)?(.+)$",
                         stake.get("title") or e.get("title") or "") if fda else None
        disease = told[1] if told else (extra.get("indications") or {}).get(str(asset))
    if not disease and e.get("curated") and ", " in (e.get("title") or "") and not e.get("nct"):
        disease = e["title"].rsplit(", ", 1)[1]           # an event entered by hand ends on its disease
    when = (e.get("when") if r["event"] else (g or {}).get("when")) or {}
    guided = r.get("guided")
    basis = ("FDA date" if when.get("basis") == "agency" else
             "company" if guided or when.get("basis") == "company" else "registry")
    if fda and e.get("kind") != "PDUFA" and g and g.get("fl"):
        basis = "earliest"
    said = CV.guided_period(guided) if guided else re.sub(r"^(in|est\.|overdue) ", "", plain(CR.when_full(r)))
    day = None if r["sort"][0].year == dt.MAXYEAR else r["sort"][0]
    stage = "FDA" if fda else re.sub(r"^Ph(?=\d)", "Ph ", r["ph_txt"] or "")
    last = re.sub(r"\D.*", "", (r["ph_txt"] or "").replace("Ph", "").strip().split("/")[-1]) if not fda else ""
    row = {
        "id": str(r["id"]) if r["kind"] == "event" else f"g{r['id']}", "q": CR.group_label(r["group"]),
        "od": r["group"] == CR.GROUP_OVERDUE, "later": r["later"],
        "day": [day.isoformat()[:7], r["sort"][1]] if day else None, "at": day.isoformat() if day else None,
        "when": said.strip() if day else "no date", "est": basis if day else None, "drug": cap(r["drug"]), "ph": stage,
        "mk": bool(e.get("marketed") or ((g or {}).get("model") or {}).get("is_marketed")),
        "ind": _disease(disease), "area": r["area"], "n": r["n"], "nct": nct,
        "aid": asset, "url": link(e.get("url")) or (link(stake.get("source_url")) if fda else None),
        "study": study.get("name") or None, "title": study.get("title") or e.get("title"), "end": study.get("measures"),
        "design": study.get("design"), "status": study.get("status"), "start": words(study.get("start")),
        "reg": words(study.get("done")), "t0": last_day(study.get("start")), "t1": last_day(study.get("done")),
        "window": when.get("label"), "phase": last if last in ("2", "3") else None,
    }
    moved = slips.get(nct) or ((e.get("slip") or {}) if (e.get("slip") or {}).get("days") else None)
    if moved:
        row["slip"] = {"days": moved["days"], "old": words(moved["old"]), "new": words(moved["new"])}
    if guided:
        row["said"] = {"note": clip(guided.get("note"), 260), "url": link(guided.get("url"))}
    if g:
        row["g"] = _gate(g, tiers.get(g["asset_id"], (None, None, None)), close, fda, kit, error)
        if fda and stake.get("description"):
            row["said"] = {"note": clip(stake["description"], 300), "url": link(stake.get("source_url"))}
        row["ev"] = reading(extra, g["asset_id"], stage, nct)
        if row["ev"]:
            row["ev"] = {k: _with_odds(v, row["g"]["odds"]) for k, v in row["ev"].items() if k != "asset_ids"}
    elif r["gate"]:
        row["why"] = "no figure for one side or the odds"
        row["whyLong"] = "We value this drug, but one side of this readout, or its odds, has no figure on file."
    else:
        key = CR._reason_key(e)
        other = {"stated_elsewhere": "priced once, on another study",
                 "no_forecast": "not valued"}.get(e.get("reason"), "no value of its own")
        row["why"] = CR.REASON_SHORT.get(key, other)
        row["whyLong"] = e.get("why") or CR.REASON_LONG.get(key)
    near = (extra.get("elsewhere") or {}).get(nct)
    if near:
        row["same"], row["sameN"] = [_other(x) for x in near["rows"]], near["n"]
    priced = next((x for x in extra.get("options") or [] if r["event"] and x["title"] == e.get("title")
                   and x["date"] in (e.get("date"), e.get("registry_date"))), None)
    if priced:
        row["opt"] = {"m": priced["move"], "exp": words(priced["expiry"]), "q": words(priced["quoted"])}
    return row


def _with_odds(value, odds):
    """A reading's text with the book's odds put in as they stand on the day."""
    if isinstance(value, str):
        return value.replace("{odds}", odds or "no")
    if isinstance(value, list):
        return [_with_odds(v, odds) for v in value]
    return {k: _with_odds(v, odds) for k, v in value.items()} if isinstance(value, dict) else value


def _other(x: dict) -> dict:
    return {"t": x["t"], "drug": cap(x["drug"]), "ph": short_phase(x["phase"]), "dis": _disease(x["disease"]),
            "when": CV.guided_period(x["guided"]) if x.get("guided") else month_of(x["date"])}


# ------------------------------------------------------------------------ what is behind
def _sentence(text) -> str:
    """What the source said, without the key the resolver files it under and a trailing link
    (the row is itself the link)."""
    text = re.sub(r"^readout \S+: ", "", str(text or ""))
    return cap(clip(re.sub(r"\s*\(https?://[^)]*\)\s*$", "", text), 240))


def _effect(text) -> str:
    """What recording it did to our value, without the steps in which it was filed."""
    text = re.sub(r"^recorded against the study(; no priced gate moved: )?", "", str(text or ""))
    return "" if text == "already on file with this outcome" else cap(text)


def _results(extra: dict) -> list:
    """Every result in, the newest first: the recorded ones, and the company's rows of the
    readout record that none of them is."""
    reports = extra.get("reports") or {}
    landed = {(x["nct_id"], x["event_date"]): x for x in reports.get("landed") or []}
    out, days = [], []
    for x in extra.get("results") or []:
        told = landed.get((x["nct"], x["date"])) or {}
        days.append(x["date"])
        did = [_effect(told.get("effect")), "Entered by hand" if told and not told.get("automated") else ""]
        out.append({"d": x["date"], "when": words(x["date"]), "drug": cap(x["drug"]),
                    "ph": "FDA" if x["kind"] == "FDA" else f"Ph {x['phase']}" if x["phase"] else "",
                    "study": told.get("study") or x["study"], "ind": _disease(x["disease"]),
                    "won": x["met"], "move": x["move"], "quote": _sentence(told.get("sentence")) or (PRESSED if x.get("pressed") else ""),
                    "did": " ".join(f"{s.rstrip('.')}." for s in did if s),
                    "url": link(told.get("url")) or link(x["url"])})
    days += [x["published_at"] for x in reports.get("reported") or [] if x.get("published_at")]
    known = [d for d in (CV._d(str(d)[:10]) for d in days) if d]
    for x in extra.get("past") or []:
        day = CV._d(x["date"])
        if day and not any(abs((day - k).days) < SAME_RESULT_DAYS for k in known):
            out.append({"d": x["date"], "when": words(x["date"]), "drug": cap(x["drug"]) if x.get("drug") else f"Phase {x['phase']} result",
                        "ph": f"Ph {x['phase']}" if x.get("drug") else "",
                        "won": x["met"], "move": x["move"], "url": link(x["url"]), "quote": "", "did": ""})
    return sorted(out, key=lambda x: x["d"], reverse=True)


def _reported(extra: dict) -> list:
    return [{"id": x.get("id"), "drug": cap(x.get("asset") or "A report"), "when": words(x.get("published_at")),
             "study": x.get("study") or x.get("nct_id"), "say": clip(x.get("sentence"), 260),
             "why": x.get("reason") or "no rule reads it", "state": HELD.get(x.get("state"), HELD["held"]),
             "rec": x.get("state") == "outcome_not_read" and bool(x.get("nct_id")), "url": link(x.get("url"))}
            for x in (extra.get("reports") or {}).get("reported") or []]


def _book(extra: dict, assets: set) -> dict:
    """{asset id: the drug's earlier trials}, for the drugs on the page."""
    out = {}
    for aid, x in (extra.get("drugs") or {}).items():
        if int(aid) not in assets:
            continue
        out[aid] = {
            "n": x["n"],
            "t": [{"name": t["name"], "url": f"https://clinicaltrials.gov/study/{t['nct']}", "ph": t["phase"],
                   "d": month_of(t["ended"]) or "", "n": t["n"], "cond": ", ".join(t["conditions"]),
                   "m": t.get("measures"), "p": t.get("p"), "win": t.get("beat"), "v": t.get("gap"),
                   "lo": t.get("low"), "hi": t.get("high"), "pt": t.get("gap_is")} for t in x["trials"]],
            "a": [{"d": month_of(a["date"]) or "", "ph": a["phase"], "ok": a["met"], "q": a["quote"],
                   "url": link(a["url"])} for a in x["said"]]}
    return out


# ------------------------------------------------------------------------- the page
def _ranges(p: dict, moves: dict) -> dict:
    """The likely share move by phase, with how the method has tested and what lies behind."""
    rng = p.get("ranges")
    groups = [[name, {k: ([got[k]["low"], got[k]["mid"], got[k]["high"], SR.span_words(got[k]), got[k]["n"],
                          got[k]["companies"]] if got.get(k) else None) for k in ("pass", "miss")}]
              for name, got in (SR._groups(rng) if rng else [])]
    priced = (rng or {}).get("options") or {}
    return {"phases": moves["phases"], "groups": groups, "tested": SR.tested_words(rng),
            "why": (rng or {}).get("why") or moves["why"], "like": moves["like"],
            "opt": {"m": priced["event_move"], "exp": words(priced.get("expiry")), "title": priced.get("title"),
                    "q": words(str(priced.get("quoted_at") or priced.get("as_of"))[:10])}
            if priced.get("event_move") is not None else None}


def _cliff(c: dict) -> dict:
    year_only = str(c["loe"])[5:] == "12-31"
    return {"a": cap(c["asset"]), "when": str(c["loe"])[:4] if year_only else words(c["loe"]), "b": c["loe_basis"],
            "s": c["share_of_revenue"], "v": c["model_per_share"], "past": c["passed"]}


def payload(p: dict, extra: dict | None, kit=None, failed: str = "", calendar=None) -> dict:
    """The frame's page for one company. ``extra`` empty costs the studies, the earlier trials
    and the results, and ``failed`` names them; the readouts and their values stand.
    ``calendar`` holds the dated events that are not readouts of the company's own."""
    extra = extra or {}
    rows, close, error = CR.readouts(p), CV._close(p), p.get("development_error")
    totals, tiers = CR.totals(rows, p), CR.tiers(rows)
    slips = {s["nct"]: s for s in p.get("slips") or []}
    moves = IV.share_moves(p.get("ranges"))
    out = [_row(r, extra, slips, tiers, close, kit, error) for r in rows]
    for row in out:
        row["size"] = _size(row, moves, close)
    wide, seen = [], set()
    for row in out:
        for x in [] if row["later"] else row.get("same") or []:
            if (x["t"], x["drug"]) not in seen:
                seen.add((x["t"], x["drug"]))
                wide.append(x)
    crowd = p.get("crowding") or {}
    pool = crowd.get("company_pool") or {}
    record = p.get("calibration") or {}
    return {
        "t": p["ticker"], "name": p["name"], "cur": "$" if p["currency"] == "USD" else f"{p['currency']} ",
        "close": close, "today": p["today"],
        "tot": {k: totals[k] for k in ("gain", "risk", "n_gates", "n_rows", "n_overdue")},
        "areas": [[a, n, priced, gain] for a, n, priced, gain, _ in CR.area_counts(rows)], "rows": out,
        "rng": _ranges(p, moves), "res": _results(extra), "reported": _reported(extra),
        "past": [{"d": words(x["date"]), "won": x["met"], "ph": x["phase"], "m": x["move"], "url": link(x["url"])}
                 for x in extra.get("past") or []],
        "slips": [{"drug": cap(s["asset"] or s["nct"]), "ph": short_phase(s["phase"]), "old": words(s["old"]),
                   "new": words(s["new"]), "days": s["days"], "gate": bool(s.get("gate_asset"))}
                  for s in p.get("slips") or []],
        "cliffs": [_cliff(c) for c in p.get("cliffs") or []],
        "crowd": {"ind": crowd["indication"], "pool": crowd.get("pool") or {},
                  **{k: pool.get(k) for k in ("share_of_claims", "rank", "of_companies", "keeps")}} if crowd else None,
        "reg": [{"when": words(x["date"]), "k": x["kind"], "drug": x["asset"], "h": x["headline"], "url": link(x.get("url"))}
                for x in p.get("regulatory") or []],
        "watch": WV.for_company(calendar, dt.date.fromisoformat(p["today"][:10]),
                                [r["drug"] for r in out]),
        "wide": wide, "book": _book(extra, {r["aid"] for r in out if r["aid"]}),
        "src": {k: v for k, v in ((extra.get("evidence") or {}).get("sources") or {}).items() if link(v[1])},
        "line": OT.caveat(record), "scored": record.get("n"), "edge": OT.edge_shown(record), "failed": failed,
    }
