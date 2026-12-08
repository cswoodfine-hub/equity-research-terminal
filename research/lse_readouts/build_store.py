"""Gather every study's data into one research database for later backtests.

``STORE/research.db`` (SQLite), beside ``STORE/cache.db``, which keeps every raw answer
London Strategic Edge gave, keyed by its request, so any figure here can be rebuilt and any
new question asked of the same reads without spending a call. Both live under Application
Support, outside the repository and outside the book the sync publishes, because the
licence is personal use: the data may be stored and studied, never passed on or uploaded.
Results computed from it (statistics, charts) may be published, with "Data: London
Strategic Edge".

Rerun at any time: each table is rebuilt from the studies' JSON outputs, and a study not
yet run leaves its table empty. ``store.py`` reads it.

Tables (one row per):

- ``events``: clinical result since 2024-07-15 (panel.py): company, day, outcome, panel
  (A resolved calendar, B reader), phase, asset, drug, the book's base-rate odds and gate.
- ``book_gate_calls``: event with a gate call the book recorded before the news.
- ``timing``: event: the minute the price jumped (UTC and New York), its session, the
  last regular session before the news and the first after, the book's date error, the
  timing confidence (high, medium, low, none).
- ``reactions``: event: the share's return less XBI's from the pre-news close to the
  first close after, and whether a results date falls in that span.
- ``option_reads``: event: the expiries around the news, the at-the-money volatilities,
  the event-only move by both methods, the move to the first expiry, the two-outcome fit
  (q, jumps, F-test), and whether a results date falls in the option window. A move of
  nought is a negative event variance (no premium measured); the variances are kept.
- ``flow_daily``: event or placebo window and session: call and put premium and trade
  count, trades of at least $5,000 expiring within 60 days (flow.py).
- ``implied_history``: gate and session: the one standard deviation move to the first
  listed expiry on or after the event, its volatility, expiry, years and the share price
  (history.py), for past events and the events pending on 2026-12-03.
- ``insider_coverage``: company: the first and last insider filing the provider holds.
- ``results``: study and key: each derived figure the write-up quotes, as JSON.
- ``meta``: what was built when, from which files.
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import sys

from lse import ROOT, STORE

SCHEMA = """
DROP TABLE IF EXISTS events; DROP TABLE IF EXISTS book_gate_calls; DROP TABLE IF EXISTS timing;
DROP TABLE IF EXISTS reactions; DROP TABLE IF EXISTS option_reads; DROP TABLE IF EXISTS flow_daily;
DROP TABLE IF EXISTS implied_history; DROP TABLE IF EXISTS insider_coverage;
DROP TABLE IF EXISTS results; DROP TABLE IF EXISTS meta;
CREATE TABLE events (event_id INTEGER PRIMARY KEY, company_id INTEGER, ticker TEXT,
  underlying TEXT, day TEXT, outcome TEXT, panel TEXT, phase INTEGER, asset_id INTEGER,
  drug TEXT, title TEXT, nct TEXT, catalyst_ids TEXT, accessions TEXT, mixed INTEGER,
  date_source TEXT, base_gate TEXT, base_area TEXT, base_p REAL);
CREATE TABLE book_gate_calls (event_id INTEGER PRIMARY KEY, as_of TEXT, catalyst_id INTEGER,
  gate TEXT, p_gate REAL, per_share_now REAL, per_share_success REAL, per_share_failure REAL,
  price REAL);
CREATE TABLE timing (event_id INTEGER PRIMARY KEY, status TEXT, z REAL, move REAL,
  onset_utc TEXT, onset_ny TEXT, session TEXT, news_day TEXT, pre_session TEXT,
  react_session TEXT, book_lag_days INTEGER, confidence TEXT, bars INTEGER);
CREATE TABLE reactions (event_id INTEGER PRIMARY KEY, abnormal REAL, results_in_reaction INTEGER);
CREATE TABLE option_reads (event_id INTEGER PRIMARY KEY, spot REAL, e1 TEXT, e2 TEXT, e3 TEXT,
  t2 REAL, t3 REAL, iv2 REAL, iv3 REAL, to_expiry_move REAL, two_after_move REAL,
  two_after_base REAL, book_as_of TEXT, book_lead_sessions INTEGER, book_formula_move REAL,
  book_formula_iv1 REAL, book_formula_iv2 REAL, book_formula_why TEXT,
  fit_q REAL, fit_q_low REAL, fit_q_high REAL, fit_u REAL, fit_d REAL, fit_sigma REAL,
  fit_gap REAL, fit_f REAL, fit_p REAL, fit_kept INTEGER, fit_points INTEGER,
  fit_why TEXT, results_in_two_after INTEGER, results_in_book_formula INTEGER, why TEXT,
  two_after_variance REAL, book_formula_variance REAL);
CREATE TABLE flow_daily (event_id INTEGER, window TEXT, window_end TEXT, day TEXT,
  call_premium REAL, put_premium REAL, trades INTEGER,
  PRIMARY KEY (event_id, window, window_end, day));
CREATE TABLE implied_history (gate TEXT, ticker TEXT, underlying TEXT, event_day TEXT,
  day TEXT, expiry TEXT, iv REAL, years REAL, move REAL, spot REAL, PRIMARY KEY (gate, day));
CREATE TABLE insider_coverage (symbol TEXT PRIMARY KEY, first TEXT, last TEXT, rows INTEGER,
  officer_purchases_in_preview INTEGER);
CREATE TABLE results (study TEXT, key TEXT, value TEXT, PRIMARY KEY (study, key));
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""


def _load(name):
    p = STORE / name
    return json.loads(p.read_text()) if p.exists() else None


def main(book: str):
    db = sqlite3.connect(STORE / "research.db")
    db.executescript(SCHEMA)
    panel = _load("panel.json") or []
    for e in panel:
        db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            e["id"], e["company_id"], e["ticker"], e["underlying"], e["day"], e["outcome"],
            e["panel"], e["phase"], e["asset_id"], e.get("drug"), e.get("title"), e.get("nct"),
            json.dumps(e["catalyst_ids"]), json.dumps(e["accessions"]), int(e["mixed"]),
            e.get("date_source"), e.get("base_gate"), e.get("base_area"), e.get("base_p")))
        g = e.get("book_gate")
        if g:
            db.execute("INSERT INTO book_gate_calls VALUES (?,?,?,?,?,?,?,?,?)", (
                e["id"], g["as_of"], g["catalyst_id"], g["gate"], g["p_gate"],
                g["per_share_now"], g["per_share_success"], g["per_share_failure"], g["price"]))
    for k, t in (_load("timing.json") or {}).items():
        db.execute("INSERT INTO timing VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            int(k), t.get("status"), t.get("z"), t.get("move"), t.get("onset_utc"),
            t.get("onset_ny"), t.get("session"), t.get("news_day"), t.get("pre_session"),
            t.get("react_session"), t.get("book_lag_days"), t.get("confidence"), t.get("bars")))
    if panel and (STORE / "implied.json").exists():
        from analyze_implied import load
        for r in load(book):
            db.execute("INSERT INTO reactions VALUES (?,?,?)",
                       (r["id"], r["reaction"], int(r["results_in_reaction"])))
            i = r["implied"]
            two = i.get("two_outcomes") or {}
            bf = i.get("book_formula") or {}
            qi = two.get("q_interval") or (None, None)
            db.execute("INSERT INTO option_reads VALUES (" + ",".join("?" * 35) + ")", (
                r["id"], i.get("spot"), i.get("e1"), i.get("e2"), i.get("e3"), i.get("t2"),
                i.get("t3"), i.get("iv2"), i.get("iv3"), i.get("to_expiry_move"),
                i.get("two_after_move"), i.get("two_after_base"), i.get("book_as_of"),
                i.get("book_lead_sessions"), i.get("book_formula_move"), bf.get("iv1"),
                bf.get("iv2"), bf.get("why") or i.get("book_formula_why"), two.get("q"),
                qi[0], qi[1], two.get("u"), two.get("d"), two.get("sigma"), two.get("gap"),
                two.get("f"), two.get("p_value"),
                None if two.get("kept") is None else int(two["kept"]), two.get("points"),
                two.get("why"), int(r["results_in_two_after"]),
                int(r["results_in_book_formula"]), i.get("why"),
                i.get("two_after_variance"), bf.get("variance")))
    for k, f in (_load("flow.json") or {}).items():
        for label, end, sums in ([("event", f.get("pre_session"), f.get("event"))]
                                 + [("placebo", p["end"], p["sums"]) for p in f.get("placebos") or []]):
            for day, v in (sums or {}).items():
                db.execute("INSERT OR REPLACE INTO flow_daily VALUES (?,?,?,?,?,?,?)",
                           (int(k), label, end, day, v["call"], v["put"], v["n"]))
    for gate, h in (_load("history.json") or {}).items():
        for row in (h.get("rows") if isinstance(h.get("rows"), list) else []):
            db.execute("INSERT OR REPLACE INTO implied_history VALUES (?,?,?,?,?,?,?,?,?,?)", (
                gate, h["ticker"], h["underlying"], h["event_day"], row["day"], row["expiry"],
                row["iv"], row["years"], row["move"], row["spot"]))
    ins = _load("insiders.json") or {}
    for sym, c in (ins.get("companies") or {}).items():
        db.execute("INSERT INTO insider_coverage VALUES (?,?,?,?,?)", (
            sym, c.get("first"), c.get("last"), c.get("rows"), c.get("officer_purchases_in_preview")))
    for study, name in (("implied", "results_implied.json"), ("values", "results_values.json"),
                        ("flow", "results_flow.json"), ("drift", "drift.json"),
                        ("timing_check", "timing_check.json"), ("straddles", "results_straddles.json"),
                        ("history", "results_history.json")):
        data = _load(name)
        if data is None:
            continue
        items = data.items() if isinstance(data, dict) else [("all", data)]
        for key, value in items:
            db.execute("INSERT INTO results VALUES (?,?,?)", (study, key, json.dumps(value, default=str)))
    db.execute("INSERT INTO meta VALUES ('built_at', ?)", (dt.datetime.now().isoformat(timespec="seconds"),))
    db.execute("INSERT INTO meta VALUES ('book', ?)", (book,))
    db.execute("INSERT INTO meta VALUES ('licence', 'London Strategic Edge, personal use: local only, never uploaded or published; results may be published with Data: London Strategic Edge')",)
    db.commit()
    for t in ("events", "book_gate_calls", "timing", "reactions", "option_reads", "flow_daily",
              "implied_history", "insider_coverage", "results"):
        print(t, db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    db.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
