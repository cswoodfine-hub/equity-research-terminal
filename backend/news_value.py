"""News to value: each event the watch read, what it moved and by how much a share, or
why nothing; and the two answers a person gives to an automatic write, it stands or it is
reversed.

Item 6 of docs/plans/2026-12-08-news-to-valuation.md. The sizer, the regulatory reader
and the company reader write without waiting (the analyst's decision of 2026-12-08), so
the book needs one place that shows every write beside the news that caused it, and one
button that undoes it. Nothing here reads a model or computes a value: the figures are the
ledger's (assumption_edits keeps the asset's rNPV on either side of every write) and the
divisor is the one the company's value is read with (forecast_view.share_count_pick).

An event is keyed as events.event_id keys it: ``filing:<accession>``, ``url:<sha1>``, or
``resolution:<id>`` where a close itself is what the sizer answered.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import sqlite3

import db
import events

DAYS = 14
ACTIONS = ("stands", "reverse")


# --- reading -------------------------------------------------------------------------

def _since(days: int) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _rows(conn, sql: str, args=()) -> list:
    try:
        return [dict(r) for r in conn.execute(sql, args)]
    except sqlite3.Error:                 # a book from before the migration that adds it
        return []


def _divisors(conn) -> dict:
    """{ticker: (shares, currency)} for the per-share figure, read once a call."""
    import forecast_view
    out = {}
    for c in conn.execute("SELECT id, ticker, reporting_currency FROM companies"):
        try:
            _metric, row, _scaled = forecast_view.share_count_pick(conn, c["id"])
        except Exception:                                           # noqa: BLE001
            row = None
        out[c["ticker"]] = ((row["value"] if row else None), c["reporting_currency"] or "USD")
    return out


def _ledger(conn, change: dict) -> list:
    """The assumption_edits rows one applied change wrote: same event, rule, key and
    company, the asset by name where the change names it, and the value it wrote."""
    rows = _rows(conn, """SELECT * FROM assumption_edits
                           WHERE event_id = ? AND rule_id = ? AND key = ? AND ticker = ?
                           ORDER BY id DESC""",
                 (change["event_id"], change["rule_id"], change["key"], change["ticker"]))
    if change.get("asset_name"):
        rows = [r for r in rows if r.get("asset_name") == change["asset_name"]] or rows
    if change.get("new_value") is not None:
        rows = [r for r in rows if r.get("new_value") == change["new_value"]] or rows
    return rows


def effect(conn, change: dict, divisors: dict) -> dict | None:
    """{rnpv_before, rnpv_after, per_share, currency} for one applied change, from the
    ledger. None where the ledger holds no valuation on either side of it."""
    rows = _ledger(conn, change)
    if not rows:
        return None
    before = rows[-1].get("rnpv_before")
    after = rows[0].get("rnpv_after")
    if before is None or after is None:
        return None
    shares, currency = divisors.get(change["ticker"], (None, "USD"))
    per = (after - before) * 1e6 / shares if shares else None
    return {"rnpv_before": before, "rnpv_after": after, "per_share": per,
            "currency": currency, "indication": rows[0].get("indication_name")}


def _at_write(rows: list, ticker, divisors: dict) -> dict | None:
    """The value on either side of the write, as the ledger recorded it then."""
    before, after = rows[-1].get("rnpv_before"), rows[0].get("rnpv_after")
    if before is None or after is None:
        return None
    shares, currency = divisors.get(ticker, (None, "USD"))
    return {"rnpv_before": before, "rnpv_after": after,
            "per_share": (after - before) * 1e6 / shares if shares else None,
            "currency": currency, "indication": rows[0].get("indication_name")}


def live_effect(conn, ticker, row: dict, divisors: dict, cache: dict) -> dict | None:
    """What the write is worth on today's model: the asset as it stands against the same
    asset with this one input back at its value before the write. The ledger's figures
    are the model of the day the write was made; Cosentyx's odds were written while its
    approved indication was dropped from the value, the model was mended the same night,
    and the ledger still said the write moved nothing. None where the input no longer
    holds what was written (a later edit replaced it) or the build cannot run."""
    import copy

    import assumptions as assumptions_module
    import exchange_basis
    import forecast
    if row.get("old_value") is None or row.get("new_value") is None or row.get("year") is not None:
        return None
    now = conn.execute(
        """SELECT value FROM assumptions WHERE asset_id = ? AND IFNULL(indication_id, 0) =
             IFNULL(?, 0) AND region = ? AND scenario = ? AND key = ? AND year IS NULL""",
        (row["asset_id"], row.get("indication_id"), row.get("region") or "US",
         row.get("scenario") or "base", row["key"])).fetchone()
    if now is None or now["value"] != row["new_value"]:
        return {"superseded": True}
    key = (row["asset_id"], row.get("scenario") or "base")
    try:
        if key not in cache:
            inputs = assumptions_module.load(conn, row["asset_id"], key[1])
            cache[key] = (inputs, forecast.build(inputs)["rnpv"])
        inputs, value_now = cache[key]
        trial = copy.deepcopy(inputs)
        if row.get("indication_id") is None:
            target = trial.setdefault("scalars", {})
        else:
            target = next((i.setdefault("scalars", {}) for i in trial.get("indications") or []
                           if i.get("indication_id") == row["indication_id"]), None)
        if target is None:
            return None
        # The ledger holds the value as it was stored; the inputs stand at today's rates.
        target[row["key"]] = exchange_basis.as_loaded(inputs, row.get("indication_id"),
                                                      row["key"], row["old_value"])
        without = forecast.build(trial)["rnpv"]
        part = None
        if row["key"] == "pos" and row.get("indication_id") is not None:
            # The odds of one indication multiply that indication's part of the value
            # only, so a step from 94.1% to 100% lifts that part by 6.3% and the drug by
            # that part's share of it: Gazyva's lupus layer is 17% of Gazyva, so the
            # approval moved the drug 1%. The part is the value with these odds at zero.
            target[row["key"]] = 0.0
            nil = forecast.build(trial)["rnpv"]
            part = {"name": row.get("indication_name"), "value": value_now - nil,
                    "share": (value_now - nil) / value_now if value_now else None}
    except Exception:                                               # noqa: BLE001
        return None
    shares, currency = divisors.get(ticker, (None, "USD"))
    return {"rnpv_now": value_now, "rnpv_without": without,
            "per_share": (value_now - without) * 1e6 / shares if shares else None,
            "currency": currency, "part": part}


def _head(conn, event_id: str) -> dict:
    """What the event was: the headline, link and times the ledger holds for it."""
    got = _rows(conn, "SELECT * FROM news_events WHERE event_id = ?", (event_id,))
    head = {"title": None, "url": None, "published_at": None, "first_seen_at": None,
            "source": None}
    if got:
        g = got[0]
        head.update(title=g.get("title"), url=g.get("url"), source=g.get("source"),
                    published_at=g.get("published_at"), first_seen_at=g.get("first_seen_at"))
    if event_id.startswith("resolution:"):
        res = _rows(conn, """SELECT r.event_date, r.resolved_at, r.outcome, r.evidence, c.title
                               FROM catalyst_resolutions r JOIN catalysts c ON c.id = r.catalyst_id
                              WHERE r.id = ?""", (event_id.split(":", 1)[1],))
        if res:
            r = res[0]
            head.update(title=f"{r['title']} read out ({r['outcome']})",
                        published_at=r.get("event_date"), source="readout")
    if event_id.startswith("filing:") and not head["title"]:
        acc = event_id.split(":", 1)[1]
        got = _rows(conn, """SELECT t.quote, t.event_date, t.source_url FROM trial_readouts t
                              WHERE t.accession = ? LIMIT 1""", (acc,))
        if got:
            head.update(title=(got[0]["quote"] or "")[:200], url=got[0]["source_url"],
                        published_at=got[0]["event_date"], source="filing")
    reg = _rows(conn, "SELECT * FROM regulatory_events WHERE event_key = ?", (event_id,))
    if reg:
        r = reg[0]
        head["title"] = head["title"] or (r.get("quote") or "")[:200]
        head["url"] = head["url"] or r.get("url")
        head["published_at"] = head["published_at"] or r.get("event_date")
    comp = _rows(conn, "SELECT * FROM company_events WHERE event_key = ?", (event_id,))
    if comp:
        head["url"] = head["url"] or comp[0].get("url")
    if head["url"] and not head["title"]:
        # A release the readers took from the news table before it had an event row.
        news = _rows(conn, "SELECT title, published_at, source FROM news WHERE url = ?"
                     " ORDER BY published_at LIMIT 1", (head["url"],))
        if news:
            head.update(title=news[0]["title"], source=head["source"] or news[0]["source"],
                        published_at=head["published_at"] or news[0]["published_at"])
    return head


def _why_nothing(conn, event_id: str, changes: list) -> list:
    """Each reader's reason for writing nothing on this event, in its own words."""
    out = []
    for c in changes:
        if c["key"] == "*" and c["status"] in ("nil", "held"):
            out.append({"rule": c["rule_id"], "why": c.get("reason") or ""})
    for r in _rows(conn, "SELECT * FROM regulatory_events WHERE event_key = ?", (event_id,)):
        if r.get("kind") == "none":
            out.append({"rule": "regulatory_events",
                        "why": "read: no regulatory decision in the document"})
        elif not r.get("asset_id"):
            out.append({"rule": "regulatory_events",
                        "why": f"{r.get('kind')} of {r.get('drug') or 'a drug'}: "
                               f"{r.get('asset_match') or 'no asset of the company matched'}"})
        elif not r.get("catalyst_id"):
            out.append({"rule": "regulatory_events",
                        "why": f"{r.get('kind')} of {r.get('drug')}: no pending gate of the "
                               "asset in the decision's window, so nothing closed"})
    for r in _rows(conn, "SELECT * FROM company_events WHERE event_key = ?", (event_id,)):
        if r.get("status") == "nil":
            out.append({"rule": "company_events", "why": r.get("reason") or ""})
    return out


def feed(conn, days: int = DAYS) -> dict:
    """Every event read in the last ``days``, newest first, each with its writes (and
    their effect a share, and whether a person has read them) or why nothing moved."""
    since = _since(days)
    ids = set()
    for sql in ("SELECT DISTINCT event_id AS k FROM input_changes WHERE created_at >= ?",
                "SELECT DISTINCT event_key AS k FROM regulatory_events WHERE read_at >= ?",
                "SELECT DISTINCT event_key AS k FROM company_events WHERE read_at >= ?"):
        ids.update(r["k"] for r in _rows(conn, sql, (since,)) if r.get("k"))
    verdicts = {r["item_key"]: r for r in _rows(conn, "SELECT * FROM reviews")}
    cache: dict = {}
    divisors = _divisors(conn) if ids else {}
    out = []
    for event_id in ids:
        changes = _rows(conn, "SELECT * FROM input_changes WHERE event_id = ? ORDER BY created_at",
                        (event_id,))
        ledger = _rows(conn, "SELECT * FROM assumption_edits WHERE event_id = ? ORDER BY id",
                       (event_id,))
        used: set = set()
        items = []
        for c in changes:
            if c["key"] == "*" or c["status"] not in ("applied", "held", "reversed"):
                continue
            item_key = "change:" + c["change_key"]
            register = (c.get("rule_id") or "").startswith("company:")
            item = {"key": item_key, "type": "register" if register else "input",
                    "ticker": c["ticker"], "asset": c.get("asset_name"), "input": c["key"],
                    "old": c.get("old_value"), "new": c.get("new_value"),
                    "status": c["status"], "rule": c.get("rule_id"), "why": c.get("reason"),
                    "at": c.get("decided_at") or c.get("created_at"),
                    "review": (verdicts.get(item_key) or {}).get("verdict")}
            if register:
                row = _rows(conn, "SELECT row_json FROM company_events WHERE event_key = ?",
                            (event_id,))
                item["row"] = json.loads(row[0]["row_json"]) if row and row[0]["row_json"] else None
            elif c["status"] in ("applied", "reversed"):
                rows = _ledger(conn, c) if c.get("old_value") is not None else []
                if not rows:
                    # A step recorded without its values (the readout step lists its
                    # rule as legs_step, the ledger as readout_step): the ledger's row
                    # for this event and input is the write.
                    rows = [r for r in ledger if r["key"] == c["key"]
                            and r.get("ticker") == c["ticker"] and r["id"] not in used][-1:]
                if rows:
                    r = rows[0]
                    item.update(asset=item["asset"] or r.get("asset_name"),
                                old=r.get("old_value") if item["old"] is None else item["old"],
                                new=r.get("new_value") if item["new"] is None else item["new"])
                    used.update(x["id"] for x in rows)
                    item["effect"] = _at_write(rows, c["ticker"], divisors)
                    if c["status"] == "applied":
                        item["effect_now"] = live_effect(conn, c["ticker"], r, divisors, cache)
            items.append(item)
        # Every other write the ledger ties to this event: a correction by hand, or a
        # rule's step that keeps no row of its own. Shown, with no buttons: a person's
        # own edit is not reviewed here.
        for r in ledger:
            if r["id"] in used or r.get("op") == "delete":
                continue
            items.append({"key": f"edit:{r['id']}", "type": "edit", "ticker": r.get("ticker"),
                          "asset": r.get("asset_name"), "input": r["key"],
                          "old": r.get("old_value"), "new": r.get("new_value"),
                          "status": "applied",
                          "rule": r.get("rule_id") or "by hand",
                          "why": r.get("rationale"), "at": r.get("changed_at"),
                          "review": "by hand" if not r.get("rule_id") else None,
                          "effect": _at_write([r], r.get("ticker"), divisors),
                          "effect_now": live_effect(conn, r.get("ticker"), r, divisors, cache)})
        for r in _rows(conn, """SELECT r.id, r.catalyst_id, r.outcome, r.source, r.resolved_at,
                                       co.ticker, c.title, c.status
                                  FROM catalyst_resolutions r
                                  JOIN catalysts c ON c.id = r.catalyst_id
                                  JOIN companies co ON co.id = c.company_id
                                 WHERE r.event_id = ? AND r.automated = 1
                                   AND r.outcome IN ('met', 'missed')""", (event_id,)):
            item_key = f"resolution:{r['id']}"
            items.append({"key": item_key, "type": "close", "ticker": r["ticker"],
                          "asset": None, "input": "gate", "old": "pending", "new": r["outcome"],
                          "status": "applied" if r["status"] == r["outcome"] else "reversed",
                          "rule": r["source"], "why": r["title"], "at": r["resolved_at"],
                          "review": (verdicts.get(item_key) or {}).get("verdict")})
        nothing = _why_nothing(conn, event_id, changes)
        if not items and not nothing:
            continue
        live = [i for i in items if i["status"] == "applied" and i.get("review") != "reversed"]
        state = ("moved" if live else "waiting" if any(i["status"] == "held" for i in items)
                 else "reversed" if items else "nothing")
        tickers = sorted({i["ticker"] for i in items if i.get("ticker")}
                         | {c["ticker"] for c in changes if c.get("ticker")})
        if not tickers:
            for sql in ("SELECT ticker FROM regulatory_events WHERE event_key = ?",
                        "SELECT ticker FROM company_events WHERE event_key = ?"):
                tickers += [r["ticker"] for r in _rows(conn, sql, (event_id,)) if r.get("ticker")]
            tickers = sorted(set(tickers))
        head = _head(conn, event_id)
        out.append({"event_id": event_id, "tickers": tickers, **head, "state": state,
                    "items": items, "nothing": nothing,
                    "sort": head.get("first_seen_at") or head.get("published_at")
                    or max((i.get("at") or "" for i in items), default="")})
    out.sort(key=lambda e: str(e.get("sort") or ""), reverse=True)
    import review
    counts = {s: sum(1 for e in out if e["state"] == s)
              for s in ("moved", "reversed", "nothing")}
    # Counted by proposal, not by event: a held proposal can sit beside a write on the
    # same news (Wilserdly, 2026-12-08), and it waits for a person all the same.
    counts["waiting"] = sum(1 for e in out for i in e["items"]
                            if i["status"] == "held" and not i.get("review"))
    counts["unread"] = sum(1 for e in out for i in e["items"]
                           if not i.get("review") and i["status"] in ("applied", "held"))
    return {"days": days, "since": since, "events": out, "counts": counts,
            "rules": review.record(conn)}


# --- acting --------------------------------------------------------------------------

class Refused(ValueError):
    """The action cannot be taken as asked; the message says why."""


def act(key: str, action: str, by: str = "analyst", note: str | None = None,
        db_path=None, root: pathlib.Path | None = None) -> dict:
    """``stands``: the write is read and kept. ``reverse``: the write is undone (the
    input goes back to its value before, the register row comes out, the gate reopens),
    and the reversal counts against the rule (review.record), which is how a kind of
    event that is reversed too often goes back to waiting for a person."""
    import review
    if action not in ACTIONS:
        raise Refused(f"action is one of {', '.join(ACTIONS)}")
    if not key.startswith(("change:", "resolution:")):
        raise Refused(f"no automatic write {key!r}")
    if action == "stands":
        conn = db.get_connection(db_path)
        try:
            review.mark(conn, key, "stands", by, note)
            conn.commit()
        finally:
            conn.close()
        return {"key": key, "done": "marked as standing"}
    if key.startswith("resolution:"):
        done = _reverse_close(key, by, note, db_path)
    else:
        conn = db.get_connection(db_path)
        try:
            got = _rows(conn, "SELECT * FROM input_changes WHERE change_key = ?",
                        (key.split(":", 1)[1],))
        finally:
            conn.close()
        if not got:
            raise Refused(f"no automatic write {key!r}")
        change = got[0]
        if change["status"] == "reversed":
            raise Refused("this write is already reversed")
        if change["status"] == "held":
            raise Refused("a held change wrote nothing, so there is nothing to reverse; "
                          "mark it read to leave the book as it is")
        if (change.get("rule_id") or "").startswith("company:"):
            done = _reverse_register(change, by, db_path, root)
        elif change.get("rule_id") == "acquired:model":
            import acquired_models
            done = acquired_models.withdraw(change, by, note, db_path)
        else:
            done = _reverse_input(change, by, note, db_path)
    conn = db.get_connection(db_path)
    try:
        review.mark(conn, key, "reversed", by, note)
        if key.startswith("change:"):
            conn.execute("""UPDATE input_changes SET status = 'reversed', decided_at = ?,
                                   decided_by = ? WHERE change_key = ?""",
                         (events.now(), by, key.split(":", 1)[1]))
        conn.commit()
    finally:
        conn.close()
    return {"key": key, "done": done}


def _reverse_input(change: dict, by: str, note: str | None, db_path) -> str:
    import forecast_view
    conn = db.get_connection(db_path)
    try:
        rows = _ledger(conn, change) if change.get("old_value") is not None else []
        if not rows:
            # A step whose record keeps no values: the ledger's row for the event.
            rows = [r for r in _rows(conn, "SELECT * FROM assumption_edits WHERE event_id = ?"
                                     " AND key = ? AND ticker = ? ORDER BY id DESC",
                                     (change["event_id"], change["key"], change["ticker"]))][:1]
        if not rows:
            raise Refused("the ledger holds no write for this change")
        restore = []
        for r in rows:
            now = conn.execute(
                """SELECT value FROM assumptions WHERE asset_id = ?
                     AND IFNULL(indication_id, 0) = IFNULL(?, 0) AND region = ? AND scenario = ?
                     AND key = ? AND IFNULL(year, 0) = IFNULL(?, 0)""",
                (r["asset_id"], r["indication_id"], r["region"], r["scenario"], r["key"],
                 r["year"])).fetchone()
            if now is None or now["value"] != r["new_value"]:
                raise Refused(f"{r['key']} is now {now['value'] if now else 'gone'}, not the "
                              f"{r['new_value']} the rule wrote: a later edit stands, so "
                              "change it on the drug's page instead")
            if r.get("old_value") is None and not r.get("old_text"):
                raise Refused("the rule added this input rather than changing it; remove it "
                              "on the drug's page")
            restore.append(r)
    finally:
        conn.close()
    for r in restore:
        why = (f"reversed the automatic write of {change['rule_id']} on {change['event_id']}"
               + (f": {note}" if note else ""))
        forecast_view.save_assumptions(
            db_path, change["ticker"], r["asset_id"],
            [{"indication_id": r["indication_id"], "region": r["region"],
              "scenario": r["scenario"], "key": r["key"], "year": r["year"],
              "value": r["old_value"], "text_value": r.get("old_text"),
              "unit": r.get("old_unit") or "", "source": r.get("old_source"),
              "note": r.get("old_note"),
              "evidence": r.get("old_evidence") if r.get("old_evidence_reviewed") else None}],
            scenario=r["scenario"], reason="correction", rationale=why,
            changed_by=by, event_id=change["event_id"])
    last = restore[0]
    return (f"{last['asset_name']} {last['key']} back to {last['old_value']} from "
            f"{last['new_value']}")


def _reverse_register(change: dict, by: str, db_path, root: pathlib.Path | None) -> str:
    import company_events
    root = root or company_events.ROOT
    conn = db.get_connection(db_path)
    try:
        got = _rows(conn, "SELECT * FROM company_events WHERE event_key = ?",
                    (change["event_id"],))
        if not got or not got[0].get("row_json"):
            raise Refused("the company reader's record of this row is missing")
        row, register = json.loads(got[0]["row_json"]), got[0]["register"]
    finally:
        conn.close()
    path = root / register
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    header, kept, removed = None, [], 0
    for line in lines:
        if line.startswith("#") or not line.strip():
            kept.append(line)
            continue
        if header is None:
            header = next(csv.reader([line]))
            kept.append(line)
            continue
        values = next(csv.reader([line]))
        parsed = dict(zip(header, values))
        wanted = {k: ("" if row.get(k) is None else str(row.get(k))) for k in header}
        if not removed and parsed == wanted:
            removed += 1
            continue
        kept.append(line)
    if not removed:
        raise Refused(f"the row is no longer in {register}")
    path.write_text("".join(kept), encoding="utf-8")
    conn = db.get_connection(db_path)
    try:
        conn.execute("UPDATE company_events SET status = 'reversed' WHERE event_key = ?",
                     (change["event_id"],))
        conn.commit()
    finally:
        conn.close()
    return f"the row came out of {register}"


def _reverse_close(key: str, by: str, note: str | None, db_path) -> str:
    import catalyst_outcomes
    conn = db.get_connection(db_path)
    try:
        got = _rows(conn, "SELECT catalyst_id FROM catalyst_resolutions WHERE id = ?",
                    (key.split(":", 1)[1],))
    finally:
        conn.close()
    if not got:
        raise Refused(f"no resolution {key!r}")
    try:
        catalyst_outcomes.reopen(db_path, got[0]["catalyst_id"],
                                 note or "reversed on the news to value page", by)
    except ValueError as exc:
        raise Refused(str(exc)) from exc
    return f"catalyst {got[0]['catalyst_id']} reopened"
