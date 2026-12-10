"""Asset events written by rule, with no model (step 5 of the news-to-valuation plan).

Three kinds of news change an input by arithmetic the book can do itself, so no model
sizes them (docs/plans/2026-12-08-news-to-valuation.md, the event catalogue):

- **A new quarter of product revenue** (``rule:revenue_rebase``). A marketed product's
  ``base_revenue`` is set to its trailing four quarters as filed, once the newest of them
  is on file (``asset_revenue``, the earnings exhibits and filing tables). Only where four
  consecutive quarters of that product are on file, each as a quarter; otherwise a
  recorded nil with what is missing. Only where the base is the product's own filed
  revenue (it equals a full year on file, or this rule set it), since a base struck on
  another definition (two lines summed, a region) is a person's and the rule cannot
  restate it.
- **A delay** (``rule:launch_delay``). An extended review (``regulatory_events``, kind
  ``review_extended``) or a registry slip of a Phase 3 study's primary completion into a
  later calendar year (the diff engine's ``changes``) moves an unlaunched drug's
  ``forecast_start_year`` to the year of the first decision its launch now waits on,
  never earlier and at most ``MAX_YEARS`` later. Further than that waits for a person.
  The launch cannot come before the first pending late-stage gate of the drug, so that
  gate's year is the floor; the model does not size a delay the rule has decided.
- **Generic entry or a patent settlement** (``rule:loe``). ``loe_year`` is set to the year
  of the stated date. The hook is ``loe_events``: ``regulatory_events`` rows of kind
  ``generic_entry`` or ``patent_settlement`` whose ``decision_date`` is the stated entry
  date. No reader writes those kinds yet, so the rule waits for one.

Every write goes through ``forecast_view.save_assumptions`` (``assumptions.save``, which
runs ``validate.refuse_if_bad`` for a rule), with its ``rule_id``, the event and the
reason, priced before and after, and is recorded in ``input_changes`` so it shows on the
review list and the News to value page. A value a person set after the news stands: the
rule's proposal waits for them. A rule a person has reversed too often
(``review.demoted``) holds every proposal. Each event is decided once (a marker in
``input_changes``). Unlike the sizer the rules call no model, so both books reach the
same answer: they run on the scheduled run as well, after the Mac's decisions are applied
(one_writer.py), and the content key keeps an event from being decided twice.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re

import db
import events

STEP_FROM = "2026-12-08"
VERSION = "2026-12-09"
REBASE, DELAY, LOE = "rule:revenue_rebase", "rule:launch_delay", "rule:loe"
MAX_YEARS = 3
# A quarter is 84 to 98 days on a 52/53 week calendar and 90 to 92 on a calendar one.
QUARTER_DAYS = (75, 106)
# How close a base must sit to a filed full year to count as that year's revenue.
SAME_BASE = 0.005
LATE_TYPES = ("PDUFA", "regulatory decision", "regulatory submission")
LATE_PHASES = ("Phase 3", "Phase 2/3")
SEED_REASONS = ("initial_seed", "seed_correction", "seed_retraction")
_FILED = re.compile(r"filed (\d{4}-\d{2}-\d{2})")
_ACCESSION = re.compile(r"\b(\d{10}-\d{2}-\d{6})\b")


# --------------------------------------------------------------------------- shared
def _marker(event_id, rule_id, ticker, asset_id, key) -> str:
    return f"{event_id}|{rule_id}|{ticker}|asset:{asset_id}|{key}"


def decided(conn, event_id: str, rule_id: str | None = None) -> bool:
    """Whether a rule has decided this event (written, held or a recorded nil)."""
    sql = "SELECT 1 FROM input_changes WHERE event_id = ? AND rule_id LIKE 'rule:%'"
    args = [event_id]
    if rule_id:
        sql, args = sql + " AND rule_id = ?", args + [rule_id]
    return conn.execute(sql, args).fetchone() is not None


def _record(conn, ev: dict, rule_id: str, key: str, status: str, old, new, reason: str) -> None:
    """One decision in input_changes. A nil carries key '*' so the feed reads it as the
    reason nothing moved and the review list leaves it out; the marker keeps the input."""
    conn.execute(
        """INSERT OR IGNORE INTO input_changes (change_key, event_id, rule_id, rule_version,
               ticker, asset_name, catalyst_id, key, old_value, new_value, status, reason,
               created_at, decided_at, decided_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'rule')""",
        (_marker(ev["event_id"], rule_id, ev["ticker"], ev["asset_id"], key), ev["event_id"],
         rule_id, VERSION, ev["ticker"], ev.get("asset_name"), ev.get("catalyst_id"),
         "*" if status == "nil" else key, old, new, status, (reason or "")[:900],
         events.now(), events.now()))


def _seen(conn, ev: dict, rule_id: str, key: str) -> bool:
    return conn.execute("SELECT 1 FROM input_changes WHERE change_key = ?",
                        (_marker(ev["event_id"], rule_id, ev["ticker"], ev["asset_id"], key),)
                        ).fetchone() is not None


def _row(conn, asset_id: int, key: str) -> dict | None:
    """The drug-level base row of one input."""
    got = conn.execute(
        """SELECT * FROM assumptions WHERE asset_id = ? AND key = ? AND scenario = 'base'
             AND indication_id IS NULL AND year IS NULL""", (asset_id, key)).fetchone()
    return dict(got) if got else None


def person_since(conn, asset_id: int, key: str, day: str | None) -> str | None:
    """The day a person last set this input, where that is on or after ``day``."""
    if not day:
        return None
    last = conn.execute(
        """SELECT changed_at, reason, COALESCE(origin, 'person') AS origin FROM assumption_edits
            WHERE asset_id = ? AND key = ? AND scenario = 'base' AND indication_id IS NULL
              AND year IS NULL ORDER BY id DESC LIMIT 1""", (asset_id, key)).fetchone()
    if (last is not None and last["origin"] == "person" and last["reason"] not in SEED_REASONS
            and str(last["changed_at"] or "")[:10] >= str(day)[:10]):
        return str(last["changed_at"])[:10]
    return None


def _asset(conn, asset_id: int) -> dict | None:
    got = conn.execute(
        """SELECT a.id, a.is_marketed, COALESCE(a.brand_name, a.generic_name) AS name,
                  c.ticker, c.reporting_currency FROM assets a
             JOIN companies c ON c.id = a.owner_company_id WHERE a.id = ?""",
        (asset_id,)).fetchone()
    return dict(got) if got else None


def _mode(conn, asset_id: int) -> str:
    row = _row(conn, asset_id, "therapy_mode")
    if not row:
        return ""
    return str(row.get("text_value") or row.get("value") or "").strip().lower()


def decide(db_path, conn, ev: dict, rule_id: str, key: str, old, new, *, reason: str,
           why: str, source: str, unit: str | None, region: str | None,
           person_after: str | None, out: dict) -> None:
    """Hold, or write and record, one proposal the rule has checked. ``conn`` is closed
    by the caller after this returns; the write opens its own."""
    import review
    held = None
    who = person_since(conn, ev["asset_id"], key, person_after)
    if who:
        held = (f"a person set {key} on {who}, after the news; their value stands. "
                f"The rule would set {old} to {new}: {why}")
    elif review.demoted(conn, rule_id):
        held = (f"this rule is demoted: a person reversed too many of its writes. "
                f"It would set {key} {old} to {new}: {why}")
    if held:
        _record(conn, ev, rule_id, key, "held", old, new, held)
        conn.commit()
        out["held"] += 1
        return
    conn.commit()
    import forecast_view
    import validate
    try:
        saved = forecast_view.save_assumptions(
            db_path, ev["ticker"], ev["asset_id"],
            [{"indication_id": None, "region": region or "US", "scenario": "base",
              "key": key, "year": None, "value": new, "unit": unit or "",
              "source": source[:600], "note": why[:600]}],
            reason=reason, rationale=why, changed_by="rule", event_id=ev["event_id"],
            rule_id=rule_id)
    except validate.Refused as exc:
        _record(conn, ev, rule_id, key, "nil", old, new, f"refused by the checks: {exc}")
        conn.commit()
        out["nil"] += 1
        return
    if saved is None:
        _record(conn, ev, rule_id, key, "nil", old, new,
                "the asset is not the company's to write, so nothing was written")
        conn.commit()
        out["nil"] += 1
        return
    effect = ""
    if saved.get("rnpv_before") is not None and saved.get("rnpv_after") is not None:
        effect = f"; rNPV {saved['rnpv_before']:,.0f} to {saved['rnpv_after']:,.0f}"
    _record(conn, ev, rule_id, key, "applied", old, new, why + effect)
    events.mark_applied(conn, ev["event_id"])
    conn.commit()
    out["applied"] += 1
    out["lines"].append(f"{ev['ticker']} {ev.get('asset_name') or ''}: {key} {old:g} to "
                        f"{new:g} ({rule_id})" if isinstance(old, (int, float))
                        else f"{ev['ticker']} {ev.get('asset_name') or ''}: {key} set to "
                        f"{new:g} ({rule_id})")


def _nil(conn, ev, rule_id, key, why, out, old=None, new=None) -> None:
    _record(conn, ev, rule_id, key, "nil", old, new, why)
    conn.commit()
    out["nil"] += 1


def _tally() -> dict:
    return {"events": 0, "applied": 0, "held": 0, "nil": 0, "lines": [], "errors": []}


# --------------------------------------------------------------------------- (a) revenue
def _day(text) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def filed_on(q: dict, conn=None) -> str | None:
    """The day the quarter's filing was made: where its row says ("filed 2026-07-31"), or
    the filing list's date for the accession it names ("filing table 0001551152-26-000026").
    Never the row's ``updated_at``, which every refresh rewrites."""
    for field in ("note", "source"):
        found = _FILED.search(str(q.get(field) or ""))
        if found:
            return found.group(1)
    if conn is not None:
        for field in ("source", "note"):
            found = _ACCESSION.search(str(q.get(field) or ""))
            if found:
                row = conn.execute("SELECT filed_date FROM filings WHERE accession = ?",
                                   (found.group(1),)).fetchone()
                if row and row[0]:
                    return str(row[0])[:10]
    return None


def quarters(conn, asset_id: int) -> list:
    """The product's quarters on file, newest first, one a period end."""
    out, ends = [], set()
    for r in conn.execute(
            """SELECT fiscal_year, period, period_end, value, unit, source, note, updated_at
                 FROM asset_revenue WHERE asset_id = ? AND period IN ('Q1', 'Q2', 'Q3', 'Q4')
                  AND period_end IS NOT NULL AND value IS NOT NULL
                ORDER BY period_end DESC""", (asset_id,)):
        if r["period_end"] in ends or _day(r["period_end"]) is None:
            continue
        ends.add(r["period_end"])
        out.append(dict(r))
    return out


def trailing(qs: list) -> list | None:
    """The newest four quarters if they run back to back, else None."""
    if len(qs) < 4:
        return None
    four = qs[:4]
    for a, b in zip(four, four[1:]):
        gap = (_day(a["period_end"]) - _day(b["period_end"])).days
        if not QUARTER_DAYS[0] <= gap <= QUARTER_DAYS[1]:
            return None
    return four


def _label(q: dict) -> str:
    return f"{q['period']} {q['fiscal_year']}"


def _currency(unit: str | None) -> str | None:
    found = re.findall(r"\b[A-Z]{3}\b", str(unit or ""))
    return found[-1] if found else None


def _filed_base(conn, asset_id: int, base: float) -> bool:
    """Whether the base is the product's own filed revenue: a full year on file within
    half a percent, or a figure this rule wrote."""
    for r in conn.execute("SELECT value FROM asset_revenue WHERE asset_id = ? AND period = 'FY'"
                          " AND value IS NOT NULL", (asset_id,)):
        year = r[0] / 1e6
        if year and abs(year - base) / abs(year) <= SAME_BASE:
            return True
    last = conn.execute(
        """SELECT rule_id FROM assumption_edits WHERE asset_id = ? AND key = 'base_revenue'
             AND scenario = 'base' AND indication_id IS NULL ORDER BY id DESC LIMIT 1""",
        (asset_id,)).fetchone()
    return bool(last and last[0] == REBASE)


def _cliff_inside(conn, asset_id: int, four: list) -> str | None:
    """The loss of exclusivity on file (the record, or a stated ``loe_year``) where it falls
    inside the trailing four quarters. The forecast erodes from the LOE year unless the
    cliff is a full year behind its first year, so a base that already fell would be
    eroded twice: on 2026-12-09 Pomalyst's would have gone from 2,733mm to 1,539mm."""
    first = _day(four[-1]["period_end"]) - dt.timedelta(days=92)
    last = _day(four[0]["period_end"])
    import loe
    try:
        found = (loe.for_assets(conn, [asset_id], exclude_orphan=True).get(asset_id) or {})
    except Exception:                                              # noqa: BLE001
        found = {}
    day = _day(found.get("date"))
    if day and first <= day <= last:
        return f"{day.isoformat()} ({found.get('basis')})"
    stated = _row(conn, asset_id, "loe_year")
    if stated and stated.get("value") is not None and first.year <= int(stated["value"]) <= last.year:
        return f"{int(stated['value'])} (stated)"
    return None


def rebase_events(conn, since: str) -> list:
    """Each marketed product whose newest quarter of revenue arrived on or after ``since``."""
    out = []
    for r in conn.execute(
            """SELECT b.asset_id FROM assumptions b
                WHERE b.key = 'base_revenue' AND b.scenario = 'base'
                  AND b.indication_id IS NULL AND b.year IS NULL AND b.value IS NOT NULL"""):
        aid = r[0]
        if _mode(conn, aid) != "marketed":
            continue
        qs = quarters(conn, aid)
        if not qs:
            continue
        newest = qs[0]
        # When the quarter reached the book: its filing's day, else the day it closed
        # (earlier than any filing of it, so an old quarter is never taken for news).
        seen = filed_on(newest, conn) or newest["period_end"]
        if seen < since:
            continue
        asset = _asset(conn, aid)
        if asset is None:
            continue
        out.append({"event_id": f"revenue:{aid}:{newest['period_end']}", "asset_id": aid,
                    "ticker": asset["ticker"], "asset_name": asset["name"],
                    "event_date": seen,
                    "quarters": qs, "currency": asset["reporting_currency"]})
    return out


def revenue_rebase(db_path=None, since: str = STEP_FROM) -> dict:
    out = _tally()
    conn = db.get_connection(db_path)
    try:
        todo = [ev for ev in rebase_events(conn, since)
                if not _seen(conn, ev, REBASE, "base_revenue")]
    finally:
        conn.close()
    for ev in todo:
        out["events"] += 1
        conn = db.get_connection(db_path)
        try:
            _rebase_one(db_path, conn, ev, out)
        except Exception as exc:                                     # noqa: BLE001
            out["errors"].append(f"{ev['ticker']} {ev['asset_name']}: {type(exc).__name__}: {exc}"[:200])
        finally:
            conn.close()
    return out


def _rebase_one(db_path, conn, ev: dict, out: dict) -> None:
    key = "base_revenue"
    base = _row(conn, ev["asset_id"], key)
    old = base["value"]
    qs = ev["quarters"]
    four = trailing(qs)
    if four is None:
        on_file = ", ".join(_label(q) for q in qs[:4])
        _nil(conn, ev, REBASE, key, f"four back-to-back quarters of {ev['asset_name']}'s revenue "
             f"are not on file (on file, newest first: {on_file}), so the base stays "
             f"{old:,.1f}", out, old=old)
        return
    units = {q["unit"] for q in four}
    held_in = _currency(base.get("unit")) or ev.get("currency")
    if len(units) != 1 or next(iter(units)) != held_in:
        _nil(conn, ev, REBASE, key, f"the quarters are filed in {', '.join(sorted(map(str, units)))}"
             f" and the base is held in {held_in}, so the rule cannot add them", out, old=old)
        return
    if not _filed_base(conn, ev["asset_id"], float(old)):
        _nil(conn, ev, REBASE, key, f"the base, {old:,.1f}mm, is not {ev['asset_name']}'s filed "
             "revenue for any year on file, so it was struck on another definition; a person "
             "restates it", out, old=old)
        return
    span = f"{_label(four[-1])} to {_label(four[0])}"
    cliff = _cliff_inside(conn, ev["asset_id"], four)
    if cliff:
        _nil(conn, ev, REBASE, key, f"the loss of exclusivity on file, {cliff}, falls inside the "
             f"trailing four quarters ({span}): the base would carry part of a cliff the "
             "forecast applies again, so a person restates it", out, old=old)
        return
    new = round(sum(q["value"] for q in four) / 1e6, 1)
    parts = " + ".join(f"{q['value'] / 1e6:,.1f}" for q in reversed(four))
    if abs(new - float(old)) < 0.05:
        _nil(conn, ev, REBASE, key, f"the base, {old:,.1f}mm, is already the trailing four "
             f"quarters ({span})", out, old=old, new=new)
        return
    filed = sorted({filed_on(q, conn) or q["source"] or "" for q in four})
    why = (f"{ev['asset_name']}'s trailing four quarters as filed, {span}: {parts} = "
           f"{new:,.1f}mm {held_in}, against a base of {old:,.1f}mm")
    source = (f"trailing four quarters as filed, {span}, {parts} = {new:,.1f}mm {held_in} "
              f"(asset_revenue; filed {', '.join(f for f in filed if f)}); rule:revenue_rebase")
    decide(db_path, conn, ev, REBASE, key, old, new, reason="revenue_rebase", why=why,
           source=source, unit=base.get("unit"), region=base.get("region"),
           person_after=ev["event_date"], out=out)


# --------------------------------------------------------------------------- (b) delay
def _year(text) -> int | None:
    found = re.match(r"(\d{4})", str(text or ""))
    return int(found.group(1)) if found else None


def delay_events(conn, since: str) -> list:
    """Extended reviews and Phase 3 registry slips into a later year, each on an asset."""
    out = []
    try:
        for r in conn.execute(
                """SELECT event_key, ticker, asset_id, event_date, decision_date, quote
                     FROM regulatory_events
                    WHERE kind = 'review_extended' AND asset_id IS NOT NULL
                      AND decision_date IS NOT NULL AND read_at >= ?""", (since,)):
            out.append({"event_id": r["event_key"], "ticker": r["ticker"],
                        "asset_id": r["asset_id"], "event_date": r["event_date"],
                        "new_date": r["decision_date"], "nct": None,
                        "what": f"the review was extended to {r['decision_date']}"})
    except Exception:                                              # noqa: BLE001
        pass                         # a book from before migration 128
    for r in conn.execute(
            """SELECT ch.id, ch.entity_key AS nct, ch.old_value, ch.new_value, ch.detected_at,
                      t.phase FROM changes ch LEFT JOIN trials t ON t.nct_id = ch.entity_key
                WHERE ch.entity_type = 'trial' AND ch.field = 'primary_completion_date'
                  AND ch.change_type = 'date_slip' AND ch.detected_at >= ?""", (since,)):
        old_y, new_y = _year(r["old_value"]), _year(r["new_value"])
        if not old_y or not new_y or new_y <= old_y or r["phase"] not in LATE_PHASES:
            continue
        # A marketed drug's study slipping is a label expansion running late, not a launch:
        # left out here rather than recorded as a nil on every such slip.
        gates = conn.execute(
            """SELECT DISTINCT c.asset_id, co.ticker FROM catalysts c
                 JOIN companies co ON co.id = c.company_id
                 JOIN assets a ON a.id = c.asset_id AND COALESCE(a.is_marketed, 0) = 0
                WHERE c.asset_id IS NOT NULL AND COALESCE(c.status, 'pending') = 'pending'
                  AND c.catalyst_type = 'data readout' AND COALESCE(c.is_curated, 0) = 0
                  AND c.guided_date IS NULL AND (c.nct_id = ? OR c.description = ?)""",
            (r["nct"], r["nct"])).fetchall()
        for g in gates:
            out.append({"event_id": f"registry:{r['nct']}:{r['new_value']}", "ticker": g["ticker"],
                        "asset_id": g["asset_id"], "event_date": str(r["detected_at"])[:10],
                        "new_date": r["new_value"], "nct": r["nct"],
                        "what": f"{r['nct']} ({r['phase']}) moved its primary completion from "
                                f"{r['old_value']} to {r['new_value']}"})
    return out


def late_gates(conn, asset_id: int, on_or_after: str, leave_out: str | None = None) -> list:
    """[(due, title)] for the drug's pending late-stage gates dated on or after a day:
    decisions, filings, and Phase 3 or Phase 2/3 readouts."""
    out = []
    for r in conn.execute(
            """SELECT c.catalyst_type, c.title, c.nct_id, c.description,
                      COALESCE(c.guided_date, c.expected_date) AS due, t.phase
                 FROM catalysts c LEFT JOIN trials t ON t.nct_id = COALESCE(c.nct_id, c.description)
                WHERE c.asset_id = ? AND COALESCE(c.status, 'pending') = 'pending'
                  AND COALESCE(c.guided_date, c.expected_date) >= ?""", (asset_id, on_or_after)):
        if leave_out and leave_out in (r["nct_id"], r["description"]):
            continue
        late = r["catalyst_type"] in LATE_TYPES or (
            r["catalyst_type"] == "data readout"
            and (r["phase"] in LATE_PHASES or str(r["title"] or "").startswith(LATE_PHASES)))
        if late:
            out.append((str(r["due"]), r["title"]))
    return sorted(out)


def launch_delay(db_path=None, since: str = STEP_FROM, extra: list | None = None) -> dict:
    out = _tally()
    conn = db.get_connection(db_path)
    try:
        todo = []
        for ev in delay_events(conn, since) + list(extra or []):
            asset = _asset(conn, ev["asset_id"])
            if asset is None:
                continue
            ev.setdefault("asset_name", asset["name"])
            if not _seen(conn, ev, DELAY, "forecast_start_year"):
                todo.append((ev, asset))
    finally:
        conn.close()
    for ev, asset in todo:
        out["events"] += 1
        conn = db.get_connection(db_path)
        try:
            _delay_one(db_path, conn, ev, asset, out)
        except Exception as exc:                                     # noqa: BLE001
            out["errors"].append(f"{ev['ticker']} {ev['asset_name']}: {type(exc).__name__}: {exc}"[:200])
        finally:
            conn.close()
    return out


def _delay_one(db_path, conn, ev: dict, asset: dict, out: dict) -> None:
    key = "forecast_start_year"
    if asset["is_marketed"] or _mode(conn, ev["asset_id"]) in ("marketed", "franchise"):
        _nil(conn, ev, DELAY, key, f"{asset['name']} is marketed: its {key} is the valuation's "
             "first year, not a launch, so a delay does not move it", out)
        return
    row = _row(conn, ev["asset_id"], key)
    if not row or row.get("value") is None:
        _nil(conn, ev, DELAY, key, f"{asset['name']} has no launch year on file to move", out)
        return
    old = int(row["value"])
    new_y = _year(ev.get("new_date"))
    if new_y is None:
        _nil(conn, ev, DELAY, key, f"{ev['what']}, with no date to read a year from", out)
        return
    others = late_gates(conn, ev["asset_id"], str(ev["event_date"])[:10], ev.get("nct"))
    floor = min([new_y] + [_year(d) for d, _t in others if _year(d)])
    first = (f"{ev['what']}; the first decision the launch now waits on falls in {floor}"
             + (f" (also pending: {others[0][1]} due {others[0][0]})" if others else ""))
    if floor <= old:
        _nil(conn, ev, DELAY, key, f"{first}, and the launch is already modelled in {old}, so "
             "it does not move", out, old=old, new=old)
        return
    if floor - old > MAX_YEARS:
        _record(conn, ev, DELAY, key, "held", old, floor,
                f"{first}: {floor - old} years later than the {old} launch, past the "
                f"{MAX_YEARS} this rule may move it alone")
        conn.commit()
        out["held"] += 1
        return
    why = f"{first}, so the launch moves from {old} to {floor}"
    decide(db_path, conn, ev, DELAY, key, old, floor, reason="trial_delay", why=why,
           source=f"{ev['what']} ({ev['event_id']}); launch no earlier than {floor}; "
                  "rule:launch_delay",
           unit=row.get("unit"), region=row.get("region"), person_after=ev["event_date"],
           out=out)


# --------------------------------------------------------------------------- (c) LOE
LOE_KINDS = ("generic_entry", "patent_settlement")


def loe_events(conn, since: str) -> list:
    """The reader hook: a generic launch or a patent settlement with its stated entry date
    (``decision_date``), on an asset, read into ``regulatory_events``. Nothing writes these
    kinds yet: the regulatory reader's schema does not offer them."""
    marks = ",".join("?" * len(LOE_KINDS))
    try:
        rows = conn.execute(
            f"""SELECT event_key, ticker, asset_id, kind, event_date, decision_date, quote, url
                  FROM regulatory_events WHERE kind IN ({marks}) AND asset_id IS NOT NULL
                   AND decision_date IS NOT NULL AND read_at >= ?""", (*LOE_KINDS, since))
        return [{"event_id": r["event_key"], "ticker": r["ticker"], "asset_id": r["asset_id"],
                 "kind": r["kind"], "event_date": r["event_date"], "date": r["decision_date"],
                 "quote": r["quote"]} for r in rows]
    except Exception:                                              # noqa: BLE001
        return []


def loss_of_exclusivity(db_path=None, since: str = STEP_FROM, extra: list | None = None) -> dict:
    out = _tally()
    conn = db.get_connection(db_path)
    try:
        todo = []
        for ev in loe_events(conn, since) + list(extra or []):
            asset = _asset(conn, ev["asset_id"])
            if asset is None:
                continue
            ev.setdefault("asset_name", asset["name"])
            if not _seen(conn, ev, LOE, "loe_year"):
                todo.append(ev)
    finally:
        conn.close()
    for ev in todo:
        out["events"] += 1
        conn = db.get_connection(db_path)
        try:
            _loe_one(db_path, conn, ev, out)
        except Exception as exc:                                     # noqa: BLE001
            out["errors"].append(f"{ev['ticker']} {ev['asset_name']}: {type(exc).__name__}: {exc}"[:200])
        finally:
            conn.close()
    return out


def _loe_one(db_path, conn, ev: dict, out: dict) -> None:
    key = "loe_year"
    new = _year(ev.get("date"))
    if new is None:
        _nil(conn, ev, LOE, key, f"no date stated for the {ev['kind']}", out)
        return
    row = _row(conn, ev["asset_id"], key)
    old = int(row["value"]) if row and row.get("value") is not None else None
    what = "generic entry" if ev["kind"] == "generic_entry" else "a patent settlement"
    if old == new:
        _nil(conn, ev, LOE, key, f"{what} dated {ev['date']}; the loss of exclusivity is "
             f"already {old}", out, old=old, new=new)
        return
    import loe
    record = (loe.for_assets(conn, [ev["asset_id"]], exclude_orphan=True).get(ev["asset_id"])
              or {})
    held = f"; the book's record read {record['date'][:4]} ({record.get('basis')})" if record.get("date") else ""
    why = f"{what} dated {ev['date']}, so the loss of exclusivity is {new}" + (
        f" rather than {old}" if old else held)
    decide(db_path, conn, ev, LOE, key, old, new, reason="loss_of_exclusivity", why=why,
           source=f"{ev.get('quote') or what} ({ev['event_id']}); rule:loe",
           unit=(row or {}).get("unit") or "year", region=(row or {}).get("region"),
           person_after=ev["event_date"], out=out)


# --------------------------------------------------------------------------- the pass
def run(db_path=None, since: str = STEP_FROM) -> dict:
    """Every rule over what owes it, on either book: a rule gives one answer to one event."""
    parts = {}
    for name, rule in (("revenue_rebase", revenue_rebase), ("launch_delay", launch_delay),
                       ("loe", loss_of_exclusivity)):
        try:
            parts[name] = rule(db_path, since)
        except Exception as exc:                                     # noqa: BLE001
            # One rule failing costs only itself, as each reader in the refresh.
            parts[name] = {**_tally(), "errors": [f"{name}: {type(exc).__name__}: {exc}"[:200]]}
    return {**parts,
            "lines": [line for part in parts.values() for line in part["lines"]],
            "errors": [err for part in parts.values() for err in part["errors"]]}


if __name__ == "__main__":
    import sys
    print(json.dumps(run(since=sys.argv[1] if len(sys.argv) > 1 else STEP_FROM), indent=1,
                     default=str))
