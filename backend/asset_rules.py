"""Asset events written by rule, with no model (step 5 of the news-to-valuation plan).

Six kinds of news change an input by arithmetic the book can do itself, so no model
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
- **A regulator's decision on an unlaunched drug** (``rule:crl_branch``,
  ``rule:approval_step``; roadmap R7, 2026-12-24). A complete response letter (a missed
  PDUFA or regulatory decision gate, or a letter read on a drug with no gate on the
  calendar) moves the odds to the chance of approval after one and the launch a year
  later (``approval_tree``); an approval closing the gate moves them to one. Never where
  the odds were restated after the news by a person or a seed, never upward on a
  letter, and a letter before 2026-12-24 is not stepped (those were answered by hand).
  The sizer then reads what the letter adds. ``stale_decisions`` names every decision
  the odds have not caught up with, on Book and data and in the run's health.
  An approval of a drug with no decision on the calendar steps it too (2026-12-31): from
  the company's own release where it names the FDA, or from the FDA's own record, and only
  where it is the drug's first approval in the United States. Khondaya was approved on
  2026-12-14 with no gate to close and stood at 0.614 for two weeks.
- **A drug that has stopped, in part or in whole** (``rule:programme_ended``,
  ``rule:clinical_hold``, ``rule:stop_for_a_person``; 2026-12-31). A company that ends a
  drug's whole development takes its odds to nil. An FDA hold on all of an unlaunched
  drug's studies multiplies its odds by the share of holds after which the programme went
  on, 23 of 33, and moves the launch a year (the analyst's decision of 2026-12-30). Both
  need a second read by a different model to agree on the kind, the drug and the scope.
  Everything else waits for a person with its sentence: a stop that covers part of a drug,
  a pause the company called itself, a hold lifted and a plant problem have no published
  figure behind them, so the rule states none.
- **A result on an indication layer's own study** (``rule:layer_step``; audit OG-4,
  2026-12-28). An unapproved indication of a product on sale is carried in the value at
  its own odds, the indication's ``pos`` row. A met Phase 3 on that indication's own
  study moves them to what the published chain leaves after the readout (the filing
  rate of the chain the odds were written from), a met Phase 2 to the Phase 3 chain,
  and a miss to nil. Never downward on a met or upward on a miss, never where a person
  or a seed restated the layer after the news, and held for a person where another
  study at the same gate in the same indication has still to read out, or where the
  study is an extension or a safety study. Rhapsido's two hidradenitis studies both met
  on 2026-11-30 and the layer stood at its pre-readout 0.614 a month later: a layer had
  no route from its own resolution, only the sizer or a person.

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


def _record(conn, ev: dict, rule_id: str, key: str, status: str, old, new, reason: str,
            mark: str | None = None) -> None:
    """One decision in input_changes. A nil carries key '*' so the feed reads it as the
    reason nothing moved and the review list leaves it out; the marker keeps the input.
    ``mark`` is the marker's own key where one input is decided per indication."""
    conn.execute(
        """INSERT OR IGNORE INTO input_changes (change_key, event_id, rule_id, rule_version,
               ticker, asset_name, catalyst_id, key, old_value, new_value, status, reason,
               created_at, decided_at, decided_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'rule')""",
        (_marker(ev["event_id"], rule_id, ev["ticker"], ev["asset_id"], mark or key),
         ev["event_id"], rule_id, VERSION, ev["ticker"], ev.get("asset_name"), ev.get("catalyst_id"),
         "*" if status == "nil" else key, old, new, status, (reason or "")[:900],
         events.now(), events.now()))


def _seen(conn, ev: dict, rule_id: str, key: str) -> bool:
    return conn.execute("SELECT 1 FROM input_changes WHERE change_key = ?",
                        (_marker(ev["event_id"], rule_id, ev["ticker"], ev["asset_id"], key),)
                        ).fetchone() is not None or events.decided_before_a_merge(
                            conn, ev["event_id"], rule_id, ev["ticker"], key)


def _row(conn, asset_id: int, key: str) -> dict | None:
    """The drug-level base row of one input."""
    got = conn.execute(
        """SELECT * FROM assumptions WHERE asset_id = ? AND key = ? AND scenario = 'base'
             AND indication_id IS NULL AND year IS NULL""", (asset_id, key)).fetchone()
    return dict(got) if got else None


def person_since(conn, asset_id: int, key: str, day: str | None,
                 indication_id: int | None = None) -> str | None:
    """The day a person last set this input, where that is on or after ``day``: the
    drug-level row, or one indication's."""
    if not day:
        return None
    last = conn.execute(
        """SELECT changed_at, reason, COALESCE(origin, 'person') AS origin FROM assumption_edits
            WHERE asset_id = ? AND key = ? AND scenario = 'base' AND indication_id IS ?
              AND year IS NULL ORDER BY id DESC LIMIT 1""",
        (asset_id, key, indication_id)).fetchone()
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
           person_after: str | None, out: dict, indication_id: int | None = None,
           mark: str | None = None) -> None:
    """Hold, or write and record, one proposal the rule has checked. ``conn`` is closed
    by the caller after this returns; the write opens its own. ``indication_id`` writes
    one indication's row (a layer's odds), with ``mark`` as its marker key."""
    import functools
    import review
    record = functools.partial(_record, mark=mark)
    held = None
    who = person_since(conn, ev["asset_id"], key, person_after, indication_id)
    if who:
        held = (f"a person set {key} on {who}, after the news; their value stands. "
                f"The rule would set {old} to {new}: {why}")
    elif review.demoted(conn, rule_id):
        held = (f"this rule is demoted: a person reversed too many of its writes. "
                f"It would set {key} {old} to {new}: {why}")
    if held:
        record(conn, ev, rule_id, key, "held", old, new, held)
        conn.commit()
        out["held"] += 1
        return
    conn.commit()
    import forecast_view
    import validate
    try:
        saved = forecast_view.save_assumptions(
            db_path, ev["ticker"], ev["asset_id"],
            [{"indication_id": indication_id, "region": region or "US", "scenario": "base",
              "key": key, "year": None, "value": new, "unit": unit or "",
              "source": source[:600], "note": why[:600]}],
            reason=reason, rationale=why, changed_by="rule", event_id=ev["event_id"],
            rule_id=rule_id)
    except validate.Refused as exc:
        record(conn, ev, rule_id, key, "nil", old, new, f"refused by the checks: {exc}")
        conn.commit()
        out["nil"] += 1
        return
    if saved is None:
        record(conn, ev, rule_id, key, "nil", old, new,
               "the asset is not the company's to write, so nothing was written")
        conn.commit()
        out["nil"] += 1
        return
    effect = ""
    if saved.get("rnpv_before") is not None and saved.get("rnpv_after") is not None:
        effect = f"; rNPV {saved['rnpv_before']:,.0f} to {saved['rnpv_after']:,.0f}"
    record(conn, ev, rule_id, key, "applied", old, new, why + effect)
    events.mark_applied(conn, ev["event_id"])
    conn.commit()
    out["applied"] += 1
    out["lines"].append(f"{ev['ticker']} {ev.get('asset_name') or ''}: {key} {old:g} to "
                        f"{new:g} ({rule_id})" if isinstance(old, (int, float))
                        else f"{ev['ticker']} {ev.get('asset_name') or ''}: {key} set to "
                        f"{new:g} ({rule_id})")


def _nil(conn, ev, rule_id, key, why, out, old=None, new=None, mark=None) -> None:
    _record(conn, ev, rule_id, key, "nil", old, new, why, mark=mark)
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


# --------------------------------------------------------------------------- (d) decisions
# A regulator's decision on an unlaunched drug, stepped by the approval tree's own
# arithmetic (approval_tree.py; roadmap R7, 2026-12-24). Relutrigine's complete response
# letter was read and its gate closed within the hour on 2026-12-16, and its odds stayed at
# the filing's 0.867 for three days: the stated legs were tied to another catalyst, no rule
# knew what a letter does, and the sizer's step to 0.46 was held for being 0.007 past the
# 0.40 a letter may take alone. A letter now moves the odds to the chance of approval after
# one and the launch by the median delay to it, and the sizer reads what the letter adds.
CRL, APPROVAL = "rule:crl_branch", "rule:approval_step"
# A letter before the rule existed was answered by hand (relutrigine, deramiocel and
# ivonescimab, each by a seed correction days later): stepping it now would count it twice.
CRL_FROM = "2026-12-24"
# An approval left unstepped is stepped from the news pipeline's start: Glemway's (Novo's
# CagriSema, 2026-12-17) closed its gate and left the derived odds at 0.894.
APPROVAL_FROM = STEP_FROM
# A 'regulatory decision' row that is a decision to file is an acceptance, not a decision
# on approval: AMT-130's "BLA filing decision" closed met on the FDA's acceptance.
_FILING_DECISION = re.compile(r"\bfiling\b|\baccept", re.I)
SAME_LETTER_DAYS = 30


def _filing_decision(row) -> bool:
    """A 'regulatory decision' gate that is a decision to file. A PDUFA date is always an
    action on the application, whatever its title says about the filing."""
    return (row["catalyst_type"] == "regulatory decision"
            and bool(_FILING_DECISION.search(row["title"] or "")))


def decision_events(conn, outcome: str, since: str) -> list:
    """Standing closes of a decision gate (a PDUFA or a regulatory decision) with
    ``outcome`` recorded since ``since``, one event each, dated by the decision. For a
    missed gate, also the complete response letters read on a modelled asset that closed
    no gate (none was on the calendar), from the company or from FDA's own letters."""
    import approval_tree
    import catalyst_outcomes
    marks = ",".join("?" * len(approval_tree.DECISION_TYPES))
    out = []
    for r in conn.execute(
            f"""SELECT res.id, res.catalyst_id, res.event_id, res.event_date, res.resolved_at,
                       res.source, c.asset_id, c.title, c.catalyst_type, co.ticker
                  FROM catalyst_resolutions res JOIN catalysts c ON c.id = res.catalyst_id
                  JOIN companies co ON co.id = c.company_id
                 WHERE res.outcome = ? AND c.status = res.outcome AND c.asset_id IS NOT NULL
                   AND c.catalyst_type IN ({marks}) AND res.resolved_at >= ?
                   AND {catalyst_outcomes.standing('res')}
                 ORDER BY res.id""", (outcome, *approval_tree.DECISION_TYPES, since)):
        if _filing_decision(r):
            continue
        known = None
        if r["event_id"]:
            try:
                got = conn.execute("SELECT read_at FROM regulatory_events WHERE event_key = ?",
                                   (r["event_id"],)).fetchone()
                known = got[0] if got else None
            except Exception:                                      # noqa: BLE001
                known = None
        out.append({"event_id": r["event_id"] or f"resolution:{r['id']}",
                    "ticker": r["ticker"], "asset_id": r["asset_id"],
                    "catalyst_id": r["catalyst_id"],
                    "event_date": str(r["event_date"] or r["resolved_at"])[:10],
                    "known_at": known,
                    "what": f"{r['title']} closed {outcome} ({r['source']})"})
    if outcome == "met":
        return out + _first_approvals(conn, since, {ev["asset_id"] for ev in out})
    try:
        letters = conn.execute(
            """SELECT event_key, ticker, asset_id, event_date, read_at, quote
                 FROM regulatory_events
                WHERE kind = 'crl' AND asset_id IS NOT NULL AND catalyst_id IS NULL
                  AND read_at >= ? AND ticker IS NOT NULL""", (since,)).fetchall()
    except Exception:                                              # noqa: BLE001
        letters = []                 # a book from before migration 128
    for r in letters:
        out.append({"event_id": r["event_key"], "ticker": r["ticker"],
                    "asset_id": r["asset_id"], "catalyst_id": None,
                    "event_date": str(r["event_date"] or r["read_at"])[:10],
                    "known_at": r["read_at"],
                    "what": f"a complete response letter: {(r['quote'] or '')[:200]}"})
    return out


# The factors a composite probability is built from. An approval settles one of them, so a
# drug carried on them is a person's to restate (Casgevy's launch and payer odds).
FACTORS = ("pos_regulatory", "pos_launch", "pos_reimbursement", "pos_durability")
_BY_FDA = re.compile(r"\bFDA\b|\bFood (?:and|&) Drug Administration\b")


def _first_approvals(conn, since: str, gated: set) -> list:
    """First FDA approvals, on or after ``since``, of a drug whose decision was on no
    calendar, one a drug: the company's release where the book has read one, else the
    FDA's own record. A drug the FDA approved before is a new use, and is left out."""
    firsts = {r["asset_id"]: dict(r) for r in conn.execute(
        """SELECT asset_id, MIN(approval_date) AS day, application_number AS app
             FROM approvals WHERE region = 'US' AND agency = 'FDA'
              AND approval_date IS NOT NULL GROUP BY asset_id""")}
    out = []
    try:
        told = conn.execute(
            """SELECT event_key, ticker, asset_id, event_date, read_at, quote
                 FROM regulatory_events
                WHERE kind = 'approval' AND asset_id IS NOT NULL AND catalyst_id IS NULL
                  AND ticker IS NOT NULL AND event_date >= ? ORDER BY event_date""",
            (since,)).fetchall()
    except Exception:                                              # noqa: BLE001
        told = []                    # a book from before migration 128
    taken = set(gated)
    for r in told:
        first = (firsts.get(r["asset_id"]) or {}).get("day")
        if r["asset_id"] in taken or not _BY_FDA.search(r["quote"] or "") \
                or (first and str(first)[:10] < since):
            continue
        taken.add(r["asset_id"])
        out.append({"event_id": r["event_key"], "ticker": r["ticker"],
                    "asset_id": r["asset_id"], "catalyst_id": None, "first": True,
                    "event_date": str(r["event_date"])[:10], "known_at": r["read_at"],
                    "what": f"the FDA approved it: {(r['quote'] or '')[:200]}"})
    for asset_id, first in firsts.items():
        if asset_id in taken or str(first["day"])[:10] < since:
            continue
        who = _asset(conn, asset_id)
        if who is None:
            continue
        out.append({"event_id": f"approval:{first['app']}", "ticker": who["ticker"],
                    "asset_id": asset_id, "catalyst_id": None, "first": True,
                    "event_date": str(first["day"])[:10], "known_at": None,
                    "what": f"the FDA's record shows its first approval, {first['app']}, on "
                            f"{str(first['day'])[:10]}"})
    return out


def _stamp(text) -> str:
    """A UTC time as the ledger writes it ("2026-12-16 21:19:36"), from either shape."""
    return str(text or "").replace("T", " ").replace("Z", "")[:19]


def answered_since(conn, asset_id: int, key: str, day: str | None,
                   known_at: str | None = None, indication_id: int | None = None) -> str | None:
    """Who answered this input after the news: a person, or a seed file restated after
    it. A rule's own writes do not answer it. Relutrigine's letter of 2026-12-16 was
    answered by the seed correction of 2026-12-19; stepping the letter again from 0.46
    would have taken it to 0.21. A write on the day of the news counts only where it
    came after the book read the news (``known_at``): the morning's seed load is not an
    answer to an evening's letter."""
    if not day:
        return None
    last = conn.execute(
        """SELECT changed_at, reason, COALESCE(origin, 'person') AS origin FROM assumption_edits
            WHERE asset_id = ? AND key = ? AND scenario = 'base' AND indication_id IS ?
              AND year IS NULL ORDER BY id DESC LIMIT 1""",
        (asset_id, key, indication_id)).fetchone()
    if last is None:
        return None
    when = _stamp(last["changed_at"])
    if when[:10] < str(day)[:10]:
        return None
    if when[:10] == str(day)[:10] and not (known_at and when >= _stamp(known_at)):
        return None
    if last["reason"] in SEED_REASONS:
        return f"the seed file, on {str(last['changed_at'])[:10]}"
    if last["origin"] == "person":
        return f"a person, on {str(last['changed_at'])[:10]}"
    return None


def _legs_answered(conn, catalyst_id) -> bool:
    """The stated legs already stepped the odds on this catalyst (stepper.py)."""
    return bool(catalyst_id) and conn.execute(
        "SELECT 1 FROM assumption_edits WHERE trigger_ref = ? AND key = 'pos' LIMIT 1",
        (f"catalyst:{catalyst_id}",)).fetchone() is not None


def _pos_in_force(conn, asset_id: int) -> tuple:
    """(the odds the valuation reads, the drug-level row or None): the stated row, else
    what the engine builds (a derived placement)."""
    row = _row(conn, asset_id, "pos")
    if row and row.get("value") is not None:
        return float(row["value"]), row
    import assumptions as assumptions_module
    import forecast
    try:
        built = forecast.build(assumptions_module.load(conn, asset_id))
    except Exception:                                              # noqa: BLE001
        return None, None
    return built.get("pos"), None


def _same_letter(conn, rule_id: str, ev: dict) -> str | None:
    """Another event this rule decided on the same drug within SAME_LETTER_DAYS: the
    company's release and FDA's own published letter are one decision."""
    since = (dt.datetime.utcnow() - dt.timedelta(days=SAME_LETTER_DAYS)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    got = conn.execute(
        """SELECT event_id FROM input_changes WHERE rule_id = ? AND change_key LIKE ?
             AND event_id != ? AND created_at >= ? LIMIT 1""",
        (rule_id, f"%|{rule_id}|{ev['ticker']}|asset:{ev['asset_id']}|%", ev["event_id"],
         since)).fetchone()
    return got[0] if got else None


def _decisions(db_path, rule_id: str, outcome: str, since: str, one) -> dict:
    out = _tally()
    conn = db.get_connection(db_path)
    try:
        todo = []
        for ev in decision_events(conn, outcome, since):
            asset = _asset(conn, ev["asset_id"])
            if asset is None:
                continue
            ev.setdefault("asset_name", asset["name"])
            if not _seen(conn, ev, rule_id, "pos"):
                todo.append((ev, asset))
    finally:
        conn.close()
    for ev, asset in todo:
        out["events"] += 1
        conn = db.get_connection(db_path)
        try:
            one(db_path, conn, ev, asset, out)
        except Exception as exc:                                     # noqa: BLE001
            out["errors"].append(f"{ev['ticker']} {ev['asset_name']}: {type(exc).__name__}: {exc}"[:200])
        finally:
            conn.close()
    return out


def crl_branch(db_path=None, since: str = CRL_FROM) -> dict:
    """A complete response letter on an unlaunched drug: the odds go to the chance of
    approval after a letter, the launch moves by the median delay to it."""
    return _decisions(db_path, CRL, "missed", max(since, CRL_FROM), _crl_one)


def approval_step(db_path=None, since: str = APPROVAL_FROM) -> dict:
    """An approval that closed an unlaunched drug's decision gate: the odds go to one."""
    return _decisions(db_path, APPROVAL, "met", since, _approval_one)


def _on_sale(conn, ev, asset) -> bool:
    return bool(asset["is_marketed"]) or _mode(conn, ev["asset_id"]) in ("marketed", "franchise")


def _crl_one(db_path, conn, ev: dict, asset: dict, out: dict) -> None:
    import approval_tree
    if _on_sale(conn, ev, asset):
        _nil(conn, ev, CRL, "pos", f"{asset['name']} is on sale: a letter on a new "
             "indication is the sizer's to read", out)
        return
    same = _same_letter(conn, CRL, ev)
    if same:
        _nil(conn, ev, CRL, "pos", f"the same letter as {same}, already stepped", out)
        return
    tree = (f"{approval_tree.SOURCE}; P(approval | CRL) = p(1 - s)/(1 - p s), "
            f"s = {approval_tree.FIRST_CYCLE_SHARE:.3f}")
    p_now, _row_now = _pos_in_force(conn, ev["asset_id"])
    who = answered_since(conn, ev["asset_id"], "pos", ev["event_date"], ev.get("known_at"))
    if who:
        _nil(conn, ev, CRL, "pos", f"{ev['what']}; the odds were restated after it by {who}, "
             "so the letter is already in them", out)
    elif _legs_answered(conn, ev.get("catalyst_id")):
        _nil(conn, ev, CRL, "pos", f"{ev['what']}; the stated failure leg already stepped "
             "the odds", out)
    elif p_now is None:
        _nil(conn, ev, CRL, "pos", f"{ev['what']}; the asset's odds cannot be read", out)
    else:
        new = approval_tree.after_crl(p_now)
        if new >= p_now - 1e-9:
            _nil(conn, ev, CRL, "pos", f"{ev['what']}; at {p_now:g} a letter cannot lower "
                 "the odds further, and it never raises them", out, old=p_now, new=new)
        else:
            new = round(new, 6)
            why = (f"{ev['what']}: a complete response letter leaves the chance of approval "
                   f"after one, {p_now:g} to {new:g}")
            decide(db_path, conn, ev, CRL, "pos", round(p_now, 6), new, reason="regulatory",
                   why=why, source=f"{ev['what']} ({ev['event_id']}); {tree}; rule:crl_branch",
                   unit=(_row_now or {}).get("unit") or "probability",
                   region=(_row_now or {}).get("region"), person_after=ev["event_date"],
                   out=out)
    key = "forecast_start_year"
    row = _row(conn, ev["asset_id"], key)
    if not row or row.get("value") is None:
        _nil(conn, ev, CRL, key, f"{asset['name']} has no launch year on file to move", out)
        return
    who = answered_since(conn, ev["asset_id"], key, ev["event_date"], ev.get("known_at"))
    if who:
        _nil(conn, ev, CRL, key, f"{ev['what']}; the launch was restated after it by {who}",
             out)
        return
    old = int(row["value"])
    new = old + approval_tree.launch_move_years()
    why = (f"{ev['what']}: approvals after a letter come a median "
           f"{approval_tree.CRL_DELAY_YEARS:g} years later, so the launch moves from {old} "
           f"to {new}")
    decide(db_path, conn, ev, CRL, key, old, new, reason="regulatory", why=why,
           source=f"{ev['what']} ({ev['event_id']}); {approval_tree.SOURCE}; rule:crl_branch",
           unit=row.get("unit") or "year", region=row.get("region"),
           person_after=ev["event_date"], out=out)


def _approval_one(db_path, conn, ev: dict, asset: dict, out: dict) -> None:
    # The refresh marks a drug as marketed when the FDA's record lists it, days before a
    # model is rebuilt on sales, so on a first approval only the model says it is on sale.
    if (_mode(conn, ev["asset_id"]) in ("marketed", "franchise") if ev.get("first")
            else _on_sale(conn, ev, asset)):
        _nil(conn, ev, APPROVAL, "pos", f"{asset['name']} is on sale already; its odds are "
             "the product's", out)
        return
    p_now, row = _pos_in_force(conn, ev["asset_id"])
    who = answered_since(conn, ev["asset_id"], "pos", ev["event_date"], ev.get("known_at"))
    if who:
        _nil(conn, ev, APPROVAL, "pos", f"{ev['what']}; the odds were restated after it by "
             f"{who}", out)
        return
    if _legs_answered(conn, ev.get("catalyst_id")):
        _nil(conn, ev, APPROVAL, "pos", f"{ev['what']}; the stated success leg already "
             "stepped the odds", out)
        return
    if p_now is None:
        _nil(conn, ev, APPROVAL, "pos", f"{ev['what']}; the asset's odds cannot be read", out)
        return
    if p_now >= 1.0 - 1e-9:
        _nil(conn, ev, APPROVAL, "pos", f"{ev['what']}; the odds are already one", out,
             old=p_now, new=1.0)
        return
    why = f"{ev['what']}: the regulator approved it, so no step is left and the odds are one"
    built_on = [k for k in FACTORS if _row(conn, ev["asset_id"], k)]
    if built_on:
        _record(conn, ev, APPROVAL, "pos", "held", round(p_now, 6), 1.0,
                f"{why}. The odds are built from {', '.join(built_on)}, which an approval "
                "settles only in part, so a person restates them")
        conn.commit()
        out["held"] += 1
        return
    decide(db_path, conn, ev, APPROVAL, "pos", round(p_now, 6), 1.0, reason="regulatory",
           why=why, source=f"{ev['what']} ({ev['event_id']}); rule:approval_step",
           unit=(row or {}).get("unit") or "probability", region=(row or {}).get("region"),
           person_after=ev["event_date"], out=out)


# --------------------------------------------------------------------------- (e) stops
ENDED, HOLD, STOP = ("rule:programme_ended", "rule:clinical_hold",
                     "rule:stop_for_a_person")
# The share of cell and gene therapy holds placed 2020 to 2022 after which the programme
# went on: 26 of 33 lifted, 3 of those stopped soon after. The analyst's decision of
# 2026-12-30 for every hold, stated first on rese-cel's own seed.
HOLD_WENT_ON = 23 / 33
HOLD_YEARS = 1
HOLD_SOURCE = ("Wills CA et al., Mol Ther Methods Clin Dev 2023 "
               "(doi:10.1016/j.omtm.2023.101125): 23 of 33 programmes went on after a hold")
_STOP_WORDS = {"trial_paused": "the company paused it",
               "manufacturing_problem": "a problem at a plant that makes it",
               "hold_lifted": "a clinical hold was lifted",
               "programme_ended": "development was stopped",
               "clinical_hold": "the regulator placed a clinical hold"}


def stop_events(conn, since: str = STEP_FROM) -> list:
    """Every stop read on an asset of the book (regulatory_events.STOPS)."""
    import regulatory_events
    marks = ",".join("?" * len(regulatory_events.STOPS))
    try:
        rows = conn.execute(
            f"""SELECT event_key, ticker, asset_id, kind, event_date, read_at, quote, scope,
                       agreed FROM regulatory_events
                 WHERE kind IN ({marks}) AND asset_id IS NOT NULL AND ticker IS NOT NULL
                   AND event_date >= ? ORDER BY event_date, read_at""",
            (*regulatory_events.STOPS, since)).fetchall()
    except Exception:                                              # noqa: BLE001
        return []                    # a book from before the scope column
    return [{"event_id": r["event_key"], "ticker": r["ticker"], "asset_id": r["asset_id"],
             "kind": r["kind"], "scope": r["scope"], "agreed": r["agreed"],
             "event_date": str(r["event_date"] or r["read_at"])[:10], "known_at": r["read_at"],
             "what": f"{_STOP_WORDS[r['kind']]}: \"{(r['quote'] or '')[:300]}\""}
            for r in rows]


def _stop_rule(ev: dict) -> str:
    return {"programme_ended": ENDED, "clinical_hold": HOLD}.get(ev["kind"], STOP)


def stops(db_path=None, since: str = STEP_FROM) -> dict:
    """A drug that has stopped: to nil, by the hold record, or to a person."""
    out = _tally()
    conn = db.get_connection(db_path)
    try:
        todo = []
        for ev in stop_events(conn, since):
            asset = _asset(conn, ev["asset_id"])
            if asset is None:
                continue
            ev.setdefault("asset_name", asset["name"])
            if not _seen(conn, ev, _stop_rule(ev), "pos"):
                todo.append((ev, asset))
    finally:
        conn.close()
    for ev, asset in todo:
        out["events"] += 1
        conn = db.get_connection(db_path)
        try:
            _stop_one(db_path, conn, ev, asset, out)
        except Exception as exc:                                     # noqa: BLE001
            out["errors"].append(
                f"{ev['ticker']} {ev['asset_name']}: {type(exc).__name__}: {exc}"[:200])
        finally:
            conn.close()
    return out


def _stop_one(db_path, conn, ev: dict, asset: dict, out: dict) -> None:
    rule, what = _stop_rule(ev), ev["what"]

    def hold(why, old=None, new=None):
        _record(conn, ev, rule, "pos", "held", old, new, f"{asset['name']}: {what}. {why}")
        conn.commit()
        out["held"] += 1
        out["lines"].append(f"{ev['ticker']} {asset['name']} waits for you: "
                            f"{_STOP_WORDS[ev['kind']]}")

    gone = conn.execute("SELECT stopped_on FROM retired_programmes WHERE asset_id = ?",
                        (ev["asset_id"],)).fetchone()
    if gone:
        _nil(conn, ev, rule, "pos", f"{what}; {asset['name']} is on the register of stopped "
             "programmes, so nothing of it is valued", out)
        return
    if not conn.execute("SELECT 1 FROM assumptions WHERE asset_id = ? AND scenario = 'base'"
                        " LIMIT 1", (ev["asset_id"],)).fetchone():
        _nil(conn, ev, rule, "pos", f"{what}; the book does not value {asset['name']}", out)
        return
    same = _same_letter(conn, rule, ev)
    if same:
        _nil(conn, ev, rule, "pos", f"{what}; the same news as {same}, already decided", out)
        return
    if _on_sale(conn, ev, asset):
        hold(f"{asset['name']} is on sale, so this is a use or a supply of it, not the drug: "
             "a person says what it changes")
        return
    p_now, row = _pos_in_force(conn, ev["asset_id"])
    if p_now is None:
        hold("the asset's odds cannot be read")
        return
    who = answered_since(conn, ev["asset_id"], "pos", ev["event_date"], ev.get("known_at"))
    if who:
        _nil(conn, ev, rule, "pos", f"{what}; the odds were restated after it by {who}, so "
             "it is already in them", out, old=p_now)
        return
    p_now = round(p_now, 6)
    if rule == STOP:
        cut = conn.execute(
            """SELECT old_value FROM input_changes WHERE rule_id = ? AND status = 'applied'
                 AND ticker = ? AND change_key LIKE ? ORDER BY created_at DESC LIMIT 1""",
            (HOLD, ev["ticker"], f"%|asset:{ev['asset_id']}|pos")).fetchone()
        hold({"trial_paused": "A pause the company called has no published record to size it "
                              "by, so no figure is proposed",
              "manufacturing_problem": "No published record sizes a plant problem before a "
                                       "decision, so no figure is proposed",
              "hold_lifted": (f"The odds before the hold were {cut[0]:g}; a person puts them "
                              "and the launch year back" if cut else
                              "A person takes the hold's cut back out of the odds and the "
                              "launch year")}[ev["kind"]], old=p_now)
        return
    if ev["scope"] != "drug":
        hold("It covers part of the drug or does not say how much, so a person says which "
             "part of the value it touches", old=p_now)
        return
    if not ev["agreed"]:
        hold("A second reader did not agree on what was stopped and how much of it, so "
             "nothing is written", old=p_now,
             new=0.0 if rule == ENDED else round(p_now * HOLD_WENT_ON, 6))
        return
    region, unit = (row or {}).get("region"), (row or {}).get("unit") or "probability"
    if rule == ENDED:
        alone = conn.execute("SELECT 1 FROM assumptions WHERE asset_id = ? AND key = 'layer_pos'"
                             " AND scenario = 'base' LIMIT 1", (ev["asset_id"],)).fetchone()
        if alone:
            hold("A use of it is valued at odds of its own, which these do not reach: enter "
                 "the drug in data/discontinued_programmes.csv", old=p_now, new=0.0)
            return
        decide(db_path, conn, ev, ENDED, "pos", p_now, 0.0, reason="regulatory",
               why=f"{what}: the company ended all development of {asset['name']}, so the "
                   "odds are nil. Enter it in data/discontinued_programmes.csv to take it "
                   "off the calendar and the pipeline too",
               source=f"{what} ({ev['event_id']}); rule:programme_ended", unit=unit,
               region=region, person_after=ev["event_date"], out=out)
        return
    new = round(p_now * HOLD_WENT_ON, 6)
    decide(db_path, conn, ev, HOLD, "pos", p_now, new, reason="regulatory",
           why=f"{what}: a hold on all of {asset['name']}'s studies, {p_now:g} x 23/33 = "
               f"{new:g}. Enter the studies in data/clinical_holds.csv so the calendar says "
               "they are stopped",
           source=f"{what} ({ev['event_id']}); {HOLD_SOURCE}; rule:clinical_hold", unit=unit,
           region=region, person_after=ev["event_date"], out=out)
    key = "forecast_start_year"
    start = _row(conn, ev["asset_id"], key)
    if not start or start.get("value") is None:
        return
    who = answered_since(conn, ev["asset_id"], key, ev["event_date"], ev.get("known_at"))
    if who:
        _nil(conn, ev, HOLD, key, f"{what}; the launch was restated after it by {who}", out)
        return
    old = int(start["value"])
    decide(db_path, conn, ev, HOLD, key, old, old + HOLD_YEARS, reason="regulatory",
           why=f"{what}: a hold runs a median 5 months and a mean 6, so the launch moves from "
               f"{old} to {old + HOLD_YEARS}",
           source=f"{what} ({ev['event_id']}); {HOLD_SOURCE}; rule:clinical_hold",
           unit=start.get("unit") or "year", region=start.get("region"),
           person_after=ev["event_date"], out=out)


# --------------------------------------------------------------------------- layer results
LAYER = "rule:layer_step"
# The resolution ledger's first day. A result that happened since then on a layer's own
# study is owed its step: Rhapsido's hidradenitis studies met on 2026-11-30. An older
# result recorded late (a backfill) is not: the research wrote the layer's odds knowing
# it. Imfinzi's ovarian layer is a judgement of 0.35 that cites DUO-O's 2023 result, and
# stepping it to the filing rate on a close made by hand in November would undo it.
LAYER_FROM = "2026-11-08"
# The gate a study of this phase decides (forecast_view._LAYER_GATE_PHASES).
_STUDY_GATES = {"Phase 3": "p3_to_nda", "Phase 2/3": "p3_to_nda", "Phase 2": "p2_to_p3"}
def not_pivotal(title: str | None, primary_outcome: str | None = None) -> bool:
    """Whether a study passes or fails nothing: an extension, a rollover, a long-term
    follow-up or a safety study, by its registry title and first primary outcome
    (``extension_studies.not_registrational``, the one test of it)."""
    import extension_studies
    return extension_studies.not_registrational(title, primary_outcome)


def _layer_row(conn, asset_id: int, indication_id: int) -> dict | None:
    """One indication's base ``pos`` row: the odds the value carries the layer at."""
    got = conn.execute(
        """SELECT * FROM assumptions WHERE asset_id = ? AND indication_id = ? AND key = 'pos'
             AND scenario = 'base' AND year IS NULL""", (asset_id, indication_id)).fetchone()
    return dict(got) if got else None


def layer_events(conn, since: str = LAYER_FROM) -> list:
    """Standing met and missed closes of a data readout on an unapproved indication the
    value carries as a layer (the indication has its own ``pos`` row), one event for each
    indication the readout decides, dated by the result. Only results that happened on or
    after ``since``: an older one recorded late was known when the odds were written."""
    import catalyst_outcomes
    import forecast_view
    out = []
    for r in conn.execute(
            f"""SELECT res.id, res.catalyst_id, res.outcome, res.event_id, res.event_date,
                       res.resolved_at, res.source, c.asset_id, c.asset_indication_id,
                       c.title, c.description, c.source_url, co.ticker
                  FROM catalyst_resolutions res JOIN catalysts c ON c.id = res.catalyst_id
                  JOIN companies co ON co.id = c.company_id
                 WHERE res.outcome IN ('met', 'missed') AND c.status = res.outcome
                   AND c.asset_id IS NOT NULL AND c.catalyst_type = 'data readout'
                   AND res.resolved_at >= ? AND {catalyst_outcomes.standing('res')}
                   AND substr(COALESCE(res.event_date, res.resolved_at), 1, 10) >= ?
                 ORDER BY res.id""", (since, since)).fetchall():
        row = dict(r)
        pairs = ([row["asset_indication_id"]] if row["asset_indication_id"]
                 else forecast_view._one_population_legs(conn, row))
        nct, trial = forecast_view._catalyst_trial(conn, row)
        for pair_id in pairs:
            pair = conn.execute("SELECT asset_id, indication_id, phase FROM asset_indications"
                                " WHERE id = ?", (pair_id,)).fetchone()
            if pair is None or pair["asset_id"] != row["asset_id"] \
                    or _layer_row(conn, pair["asset_id"], pair["indication_id"]) is None:
                continue
            name = conn.execute("SELECT name FROM indications WHERE id = ?",
                                (pair["indication_id"],)).fetchone()
            out.append({
                "event_id": row["event_id"] or f"resolution:{row['id']}",
                "ticker": row["ticker"], "asset_id": row["asset_id"],
                "catalyst_id": row["catalyst_id"], "outcome": row["outcome"],
                "indication_id": pair["indication_id"], "pair_id": pair_id,
                "indication": name[0] if name else None, "nct": nct,
                "study_phase": (trial or {}).get("phase") or pair["phase"],
                "layer_phase": pair["phase"],
                "study_title": (trial or {}).get("title") or row["title"],
                "study_outcome": (trial or {}).get("primary_outcome"),
                "event_date": str(row["event_date"] or row["resolved_at"])[:10],
                "known_at": row["resolved_at"],
                "what": (f"{row['title']}" + (f" ({nct})" if nct else "")
                         + f" closed {row['outcome']} ({row['source']})")})
    return out


def _others_open(conn, ev: dict, gate: str) -> list:
    """Other pending readouts at the same gate in the same indication, by catalyst id:
    a second pivotal study the first one's result does not settle."""
    import forecast_view
    out = []
    for r in conn.execute(
            """SELECT c.id, c.asset_id, c.asset_indication_id, c.title, c.description,
                      c.source_url FROM catalysts c
                WHERE c.asset_indication_id = ? AND c.status = 'pending'
                  AND c.catalyst_type = 'data readout' AND c.id != ?""",
            (ev["pair_id"], ev["catalyst_id"])).fetchall():
        _nct, trial = forecast_view._catalyst_trial(conn, dict(r))
        if not_pivotal((trial or {}).get("title") or r["title"],
                       (trial or {}).get("primary_outcome")):
            continue
        phase = (trial or {}).get("phase") or (r["title"] or "").split(",")[0].strip()
        if _STUDY_GATES.get(phase) == gate:
            out.append(r["id"])
    return out


def layer_step(db_path=None, since: str = LAYER_FROM) -> dict:
    """A met or missed result on an indication layer's own study steps that layer's odds."""
    out = _tally()
    conn = db.get_connection(db_path)
    try:
        todo = []
        for ev in layer_events(conn, min(since, LAYER_FROM)):
            asset = _asset(conn, ev["asset_id"])
            if asset is None:
                continue
            ev.setdefault("asset_name", asset["name"])
            if not _seen(conn, ev, LAYER, f"pos@{ev['indication_id']}"):
                todo.append((ev, asset))
    finally:
        conn.close()
    for ev, asset in todo:
        out["events"] += 1
        conn = db.get_connection(db_path)
        try:
            _layer_one(db_path, conn, ev, asset, out)
        except Exception as exc:                                     # noqa: BLE001
            out["errors"].append(
                f"{ev['ticker']} {ev['asset_name']}: {type(exc).__name__}: {exc}"[:200])
        finally:
            conn.close()
    return out


def _layer_written_since(conn, ev: dict) -> str | None:
    """Who wrote the layer's odds after the result, other than this rule: a person, a seed
    file, the sizer or a backfill. Any of them wrote knowing the result (Icotyde's Crohn's
    layer was stepped by the Phase 1 backfill on the result's own sentence), so the rule
    has nothing to add. A write on the day of the result counts only after the book read
    it, as for a decision (``answered_since``)."""
    last = conn.execute(
        """SELECT changed_at, reason, COALESCE(origin, 'person') AS origin, changed_by, rule_id
             FROM assumption_edits
            WHERE asset_id = ? AND key = 'pos' AND scenario = 'base' AND indication_id = ?
              AND year IS NULL ORDER BY id DESC LIMIT 1""",
        (ev["asset_id"], ev["indication_id"])).fetchone()
    if last is None or last["rule_id"] == LAYER:
        return None
    when, day = _stamp(last["changed_at"]), str(ev["event_date"])[:10]
    if when[:10] < day:
        return None
    if when[:10] == day and not (ev.get("known_at") and when >= _stamp(ev["known_at"])):
        return None
    who = ("the seed file" if last["reason"] in SEED_REASONS
           else "a person" if last["origin"] == "person"
           else (last["changed_by"] or last["origin"]))
    return f"{who}, on {when[:10]}"


def _layer_one(db_path, conn, ev: dict, asset: dict, out: dict) -> None:
    import assumptions as assumptions_module
    import forecast_view
    import pos_granular
    mark = f"pos@{ev['indication_id']}"
    where = f"{asset['name']} in {ev['indication'] or 'this indication'}"

    def nil(why, old=None, new=None):
        _nil(conn, ev, LAYER, "pos", f"{ev['what']}; {why}", out, old=old, new=new, mark=mark)

    def hold(why, old, new):
        _record(conn, ev, LAYER, "pos", "held", old, new,
                f"{ev['what']}; {why}", mark=mark)
        conn.commit()
        out["held"] += 1

    if not _on_sale(conn, ev, asset):
        nil(f"{asset['name']} is not on sale: a layer on a drug not yet approved is carried "
            "at its odds given the lead, which are the research's to restate")
        return
    row = _layer_row(conn, ev["asset_id"], ev["indication_id"])
    # The same test the forecast applies before it adds a layer: the label does not
    # cover the indication, and its overlap and its odds are stated. An indication the
    # label covers carries a pos of one for its approved business, which no study's
    # result steps.
    p_now, why_not, _keys = forecast_view._layer_value_odds(
        assumptions_module.load(conn, ev["asset_id"]), ev["indication_id"])
    if row is None or p_now is None:
        nil(f"the value carries no unapproved layer for {where}: {why_not}")
        return
    if p_now >= 1.0 - 1e-9:
        nil(f"{where} is carried at odds of one, as approved business, which no study's "
            "result steps", old=p_now)
        return
    who = _layer_written_since(conn, ev)
    if who:
        nil(f"the layer's odds were written after it by {who}, so the result is already "
            "in them", old=p_now)
        return
    gate = _STUDY_GATES.get(ev.get("study_phase") or "")
    if gate is None:
        nil(f"a {ev.get('study_phase') or 'study of no stated phase'} result decides no "
            "gate of the layer", old=p_now)
        return
    table = pos_granular.transitions()
    chain = forecast_view._layer_chain(table, gate, p_now,
                                       forecast_view._report_area(conn, ev["asset_id"]))
    if chain is None:
        nil("the published table has no chain for this gate", old=p_now)
        return
    named, _rate, after = chain
    past = forecast_view._layer_past(table, p_now, after)
    if ev["outcome"] == "met":
        new = round(after, 6)
        if past:
            nil(f"the layer is already at {p_now:g}, at or past the {after:g} a positive "
                "readout leaves", old=p_now, new=new)
            return
        why = (f"{ev['what']}: the layer's own study met, so {where} moves from {p_now:g} "
               f"to {new:g}, what the published {named} chain leaves after the readout")
    else:
        new = 0.0
        if p_now <= 1e-9:
            nil("the layer is already at nil", old=p_now, new=new)
            return
        why = (f"{ev['what']}: the layer's own study missed, so {where} moves from "
               f"{p_now:g} to nil: an indication that misses its pivotal readout does not "
               "launch")
    # From here the result would move the odds. Each doubt the rule cannot settle waits
    # for a person with the step it would make, and shows on the review list.
    waits = f"the step from {p_now:g} to {new:g} waits for a person"
    if ev["outcome"] == "met" and p_now <= 1e-9:
        hold(f"the research wrote this layer to nil, and a result does not revive it by "
             f"rule; {waits}", p_now, new)
        return
    if ev["outcome"] == "missed" and past:
        hold(f"the layer is already past this gate on an earlier result, so a miss in "
             f"another study does not take it to nil by rule; {waits}", p_now, new)
        return
    if (ev.get("study_phase") or "") == "Phase 2/3":
        hold(f"a Phase 2/3 study reads out in parts, and the close does not say which part "
             f"this is; {waits}", p_now, new)
        return
    if _STUDY_GATES.get(ev.get("layer_phase") or "") != gate:
        hold(f"the study is {ev.get('study_phase')} and the layer is carried as "
             f"{ev.get('layer_phase') or 'no stated phase'}; {waits}", p_now, new)
        return
    if not_pivotal(ev.get("study_title"), ev.get("study_outcome")):
        hold("the study reads as an extension, a long-term follow-up or a safety study, "
             f"which passes or fails nothing; {waits}", p_now, new)
        return
    others = _others_open(conn, ev, gate)
    if others:
        hold(f"another study at the same gate in {ev['indication'] or 'the indication'} has "
             f"still to read out (catalyst {', '.join(str(i) for i in others)}); {waits}",
             p_now, new)
        return
    decide(db_path, conn, ev, LAYER, "pos", round(p_now, 6), new, reason="readout",
           why=why, source=f"{ev['what']} ({ev['event_id']}); the published {named} "
                           f"transitions (data/pos_transitions.csv); rule:layer_step",
           unit=row.get("unit") or "probability", region=row.get("region"),
           person_after=ev["event_date"], out=out, indication_id=ev["indication_id"],
           mark=mark)


def stale_decisions(conn, today: dt.date | None = None, grace_days: int = 1) -> list:
    """Unlaunched drugs whose decision gate closed more than ``grace_days`` ago and whose
    odds were not written after it: by this book's rules, a person or a seed. The audit's
    W5-04: relutrigine sat at the filing's odds for three days after its letter, and no
    view said so. Each row names the decision and whether a step waits for a person."""
    import approval_tree
    import catalyst_outcomes
    today = today or dt.date.today()
    cutoff = (today - dt.timedelta(days=grace_days)).isoformat()
    marks = ",".join("?" * len(approval_tree.DECISION_TYPES))
    out = []
    for r in conn.execute(
            f"""SELECT res.id, res.catalyst_id, res.outcome, res.event_id, res.event_date,
                       res.resolved_at, c.asset_id, c.title, c.catalyst_type, co.ticker,
                       COALESCE(a.brand_name, a.generic_name) AS name, a.is_marketed
                  FROM catalyst_resolutions res JOIN catalysts c ON c.id = res.catalyst_id
                  JOIN companies co ON co.id = c.company_id
                  JOIN assets a ON a.id = c.asset_id
                 WHERE res.outcome IN ('met', 'missed') AND c.status = res.outcome
                   AND c.catalyst_type IN ({marks}) AND res.resolved_at >= ?
                   AND COALESCE(res.event_date, res.resolved_at) <= ?
                   AND {catalyst_outcomes.standing('res')}
                 ORDER BY res.id""", (*approval_tree.DECISION_TYPES, STEP_FROM, cutoff)):
        if r["is_marketed"] or _filing_decision(r):
            continue
        if _mode(conn, r["asset_id"]) in ("marketed", "franchise"):
            continue
        if not conn.execute("SELECT 1 FROM assumptions WHERE asset_id = ? AND scenario = 'base'"
                            " LIMIT 1", (r["asset_id"],)).fetchone():
            continue                 # no model: nothing carries the odds
        day = str(r["event_date"] or r["resolved_at"])[:10]
        known = None
        if r["event_id"]:
            try:
                got = conn.execute("SELECT read_at FROM regulatory_events WHERE event_key = ?",
                                   (r["event_id"],)).fetchone()
                known = _stamp(got[0]) if got and got[0] else None
            except Exception:                                      # noqa: BLE001
                known = None
        # Written after the book read the decision; with no time on file, on its day.
        written = conn.execute(
            """SELECT 1 FROM assumption_edits WHERE asset_id = ? AND key = 'pos'
                 AND scenario = 'base' AND indication_id IS NULL AND year IS NULL
                 AND REPLACE(REPLACE(changed_at, 'T', ' '), 'Z', '') >= ? LIMIT 1""",
            (r["asset_id"], known or day)).fetchone()
        if written:
            continue
        rule = CRL if r["outcome"] == "missed" else APPROVAL
        event_id = r["event_id"] or f"resolution:{r['id']}"
        decided = conn.execute(
            "SELECT status, reason FROM input_changes WHERE event_id = ? AND rule_id = ?"
            " AND change_key LIKE ? ORDER BY created_at DESC LIMIT 1",
            (event_id, rule, "%|pos")).fetchone()
        if decided is not None and decided["status"] == "nil":
            continue                 # the rule said why nothing moves (already at one, nil odds)
        out.append({"ticker": r["ticker"], "asset_id": r["asset_id"], "name": r["name"],
                    "catalyst_id": r["catalyst_id"], "outcome": r["outcome"], "day": day,
                    "held": bool(decided is not None and decided["status"] == "held"),
                    "why": (f"{r['title']} closed {r['outcome']} on {day} and the odds were "
                            "not written after it"
                            + ("; the step waits for a person"
                               if decided is not None and decided["status"] == "held"
                               else ""))})
    return out


# --------------------------------------------------------------------------- the pass
def run(db_path=None, since: str = STEP_FROM) -> dict:
    """Every rule over what owes it, on either book: a rule gives one answer to one event."""
    parts = {}
    for name, rule in (("revenue_rebase", revenue_rebase), ("launch_delay", launch_delay),
                       ("loe", loss_of_exclusivity), ("crl_branch", crl_branch),
                       ("approval_step", approval_step), ("stops", stops),
                       ("layer_step", layer_step)):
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
