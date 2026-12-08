"""The Strategy lab: drafts, tries, the register and what is firing today.

The lab is where an idea is written, tested and either kept or dropped. The measurement is
``signal_test``'s and the events are ``lab_blocks``'; this module keeps the lab's own
state and enforces the rules that keep a hunt for signals from turning into a search for
noise.

- **Every test is a try, and every try is kept.** ``ledger/lab_tries.ndjson`` gets one line
  a test, appended and never changed, keyed by the rule's hash. Changing any field of a
  rule makes it a different rule and a new try. The count is what a survivor is weighed
  against: one rule that passes after forty tries is one in forty.
- **Tested before written down is searched.** A rule tested before it was put on the
  register enters it as ``searched`` and needs ``signal_test.T_SEARCHED``; only a rule
  written down before its first test is ``written_first``.
- **Nothing is ranked by its backtest.** The firing list is ordered by date, and a rule's
  status sits beside it. A list sorted by best result picks noise.

Where things are kept, and why there:

- Drafts are the analyst's working notes, changed freely, in ``backend/cache/
  lab_drafts.json`` (``ER_TOOL_LAB_DRAFTS`` moves it), the way ``desk_layout`` keeps
  boards: outside ``data/`` so a save moves no stamp.
- Tries are in ``ledger/`` beside the thesis log for the same reason, and because a record
  of what was tried belongs in the repository with the register it qualifies.
- A rule put on the register is a row in ``data/signals.csv``. That does move the cache's
  stamp, once a registration, which is rare and right: ``/signals`` reads that file.

A read on one company is not kept here. Put on the record, it goes to ``thesis_log``.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
import pathlib
import re
import statistics
import threading
import uuid

import benchmark_series
import db
import lab_blocks
import signal_test

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAX_DRAFTS = 200
MAX_TEXT = 2000
READ_FIELDS = ("ticker", "side", "horizon_days", "claim", "rests_on", "wrong_if")
FIRING_DAYS = 30
FORWARD_ONLY = ("gate_ahead",)
LIVE = ("registered", "passed")

_lock = threading.Lock()
_memo: dict = {"key": None, "value": None}


def drafts_path() -> pathlib.Path:
    return pathlib.Path(os.getenv("ER_TOOL_LAB_DRAFTS")
                        or db.BACKEND_DIR / "cache" / "lab_drafts.json")


def tries_path() -> pathlib.Path:
    return pathlib.Path(os.getenv("ER_TOOL_LAB_TRIES")
                        or ROOT / "ledger" / "lab_tries.ndjson")


def register_path() -> pathlib.Path:
    """The register the harness reads (``signal_test.REGISTER``, moved by
    ``ER_TOOL_SIGNALS``), read at call time so a test can move it."""
    return pathlib.Path(os.getenv("ER_TOOL_SIGNALS") or signal_test.REGISTER)


# --- what a test reads, held against the book's stamp --------------------------------------
def _stamp(db_path) -> tuple:
    path = str(db_path or db.DB_PATH)
    out = [path]
    for p in (path, path + "-wal"):
        try:
            out.append(os.stat(p).st_mtime_ns)
        except OSError:
            out.append(0)
    return tuple(out)


def inputs(db_path=None) -> dict:
    """Prices, XBI, today's engines and dated share counts, read once and held until the
    book changes, so a test costs the measurement and not a full read."""
    key = _stamp(db_path)
    with _lock:
        if _memo["key"] == key:
            return _memo["value"]
    conn = db.get_connection(db_path)
    try:
        bars = benchmark_series.series(conn)
        value = {"prices": signal_test.load_prices(conn),
                 "bench": ([d for d, _ in bars], [c for _, c in bars]),
                 "engines": lab_blocks.engine_of(conn, db_path),
                 "shares": lab_blocks.diluted_shares(conn),
                 "tickers": {r["id"]: (r["ticker"], r["name"]) for r in conn.execute(
                     "SELECT id, ticker, name FROM companies")}}
    finally:
        conn.close()
    with _lock:
        _memo.update(key=key, value=value)
    return value


def _events(db_path, spec, held) -> dict:
    conn = db.get_connection(db_path)
    try:
        return lab_blocks.events(conn, spec, held["prices"], engines_now=held["engines"],
                                 shares=held["shares"])
    finally:
        conn.close()


# --- tries ----------------------------------------------------------------------------------
def tries(path=None) -> list:
    """Every test the lab has run, oldest first. A line that cannot be read is skipped and
    counted, never rewritten."""
    file = pathlib.Path(path) if path else tries_path()
    if not file.exists():
        return []
    out = []
    for line in file.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("hash"):
            out.append(row)
    return out


def _append_try(row: dict, path=None) -> None:
    file = pathlib.Path(path) if path else tries_path()
    file.parent.mkdir(parents=True, exist_ok=True)
    with _lock, file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True) + "\n")


# --- the register ---------------------------------------------------------------------------
def registered(path=None) -> dict:
    """{hash: register row} for every rule on the register that carries a spec."""
    out = {}
    for row in signal_test.register(path or register_path()):
        if row.get("spec"):
            try:
                out[lab_blocks.spec_hash(row["spec"])] = row
            except ValueError:
                continue
    return out


def register_rule(spec, *, note: str = "", today: dt.date | None = None,
                  register=None, tries_file=None) -> dict:
    """Put a rule on the register. Written first if it has never been tested, searched if
    it has. A rule already there is refused, so a row cannot be written twice."""
    s = lab_blocks.normalise(spec)
    h = lab_blocks.spec_hash(s)
    file = pathlib.Path(register) if register else register_path()
    held = registered(file)
    if h in held:
        raise ValueError(f"this rule is already on the register as {held[h]['name']}")
    tested = sum(1 for t in tries(tries_file) if t["hash"] == h)
    basis = "searched" if tested else "written_first"
    day = (today or dt.date.today()).isoformat()
    name = f"lab_{s['block']}_{h[:6]}"
    note = re.sub(r"\s+", " ", str(note or "")).strip()[:MAX_TEXT]
    written = (f"Written in the Strategy lab on {day}"
               + (f" after {tested} test{'s' if tested != 1 else ''} of this exact rule, so "
                  f"it is searched and needs t of {signal_test.T_SEARCHED:.0f}"
                  if tested else ", before any test of it"))
    row = {"name": name, "rule": lab_blocks.words(s), "side": s["side"],
           "horizon_days": s["horizon"], "basis": basis, "written": day,
           "status": "registered", "note": f"{written}. {note}".strip(),
           "spec": json.dumps(s, sort_keys=True, separators=(",", ":"))}
    text = file.read_text(encoding="utf-8") if file.exists() else ""
    with _lock, file.open("a", encoding="utf-8", newline="") as handle:
        if text and not text.endswith("\n"):
            handle.write("\n")
        csv.writer(handle, lineterminator="\n").writerow(
            [row[k] for k in ("name", "rule", "side", "horizon_days", "basis", "written",
                              "status", "note", "spec")])
    return dict(row, hash=h, tests_before=tested)


# --- a test ---------------------------------------------------------------------------------
def _brief(result: dict) -> dict:
    net = result.get("over_placebo_net") or {}
    return {k: v for k, v in (
        ("measured", result.get("measured")),
        ("median_against_xbi", result.get("median_against_xbi")),
        ("on_side_of_xbi", result.get("on_side_of_xbi")),
        ("placebo_on_side_of_xbi", result.get("placebo_on_side_of_xbi")),
        ("companies", net.get("companies")), ("months", net.get("months")),
        ("t_by_month", net.get("t_by_month")), ("t_by_company", net.get("t_by_company")),
        ("passes_backtest", result.get("passes_backtest"))) if v is not None}


def run_test(spec, db_path=None, *, register=None, tries_file=None,
         now: dt.datetime | None = None) -> dict:
    """Measure one rule and keep the try. The answer leads with the path of the excess
    and carries every count ``signal_test.measure`` gives, the floors and the other
    horizons, and how many times this rule and the lab have been tested."""
    s = lab_blocks.normalise(spec)
    h = lab_blocks.spec_hash(s)
    block = lab_blocks.BLOCKS[s["block"]]
    reg = registered(register).get(h)
    before = tries(tries_file)
    basis = reg["basis"] if reg else "searched"
    written = reg["written"] if reg else None
    held = inputs(db_path)
    found = _events(db_path, s, held)
    floor = s["filters"]["min_dollar_volume"]
    common = dict(side=s["side"], basis=basis, written=written)
    if not held["bench"][0]:
        result = {"verdict": "no XBI series on file to measure against", "measured": 0}
        figure, floors, horizons = [], [], {}
    elif not block["testable"]:
        result = {"verdict": f"forward only: {block['note']}", "measured": 0}
        figure, floors, horizons = [], [], {}
    else:
        events = found["events"]
        result = signal_test.measure(held["prices"], held["bench"], events,
                                     horizon=s["horizon"], min_dollar_volume=floor, **common)
        figure = signal_test.path(held["prices"], held["bench"], events, side=s["side"],
                                  horizon=s["horizon"], min_dollar_volume=floor)
        floors = [dict(_brief(signal_test.measure(
            held["prices"], held["bench"], events, horizon=s["horizon"],
            min_dollar_volume=level, **common)), floor=level)
            for level in signal_test.FLOORS]
        horizons = {label: _brief(signal_test.measure(
            held["prices"], held["bench"], events, horizon=days,
            min_dollar_volume=floor, **common))
            for label, days in signal_test.HORIZONS if days != s["horizon"]}
    stamp = (now or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds")
    _append_try({"at": stamp, "hash": h, "spec": s, "words": lab_blocks.words(s),
                 "registered": reg["name"] if reg else None,
                 "verdict": result.get("verdict"), **_brief(result)}, tries_file)
    this_rule = sum(1 for t in before if t["hash"] == h) + 1
    warning = None if reg else (
        f"Not on the register, so this counts as searched: to pass it needs t of "
        f"{signal_test.T_SEARCHED:.0f}. Write a rule down before its first test and it "
        f"needs {signal_test.T_WRITTEN_FIRST:.0f}.")
    return {"spec": s, "hash": h, "words": lab_blocks.words(s),
            "registered": reg["name"] if reg else None, "basis": basis,
            "t_needed": (signal_test.T_WRITTEN_FIRST if basis == "written_first"
                         else signal_test.T_SEARCHED),
            "result": result, "path": figure, "by_liquidity_floor": floors,
            "other_horizons": horizons, "found": found["found"],
            "left_out": found["left_out"], "notes": found["notes"],
            "tries": {"this_rule": this_rule, "lab": len(before) + 1,
                      "rules": len({t["hash"] for t in before} | {h})},
            "warning": warning, "benchmark": benchmark_series.BENCHMARK}


# --- what is firing -------------------------------------------------------------------------
def _rules_on_file(register=None) -> list:
    """Every register row the lab can find events for, with how."""
    out = []
    for row in signal_test.register(register or register_path()):
        if row.get("spec"):
            out.append(dict(row, how="spec"))
        elif row["name"] in signal_test.SOURCES:
            out.append(dict(row, how="source"))
        else:
            out.append(dict(row, how=None))
    return out


def _row_events(db_path, row, held) -> list:
    if row["how"] == "spec":
        return _events(db_path, row["spec"], held)["events"]
    conn = db.get_connection(db_path)
    try:
        return signal_test.SOURCES[row["name"]](conn)
    finally:
        conn.close()


def firing(db_path=None, *, days: int = FIRING_DAYS, today: dt.date | None = None,
           register=None, include_dropped: bool = False) -> dict:
    """Where each live rule fired in the last ``days`` days, newest first, and where the
    forward-only blocks fire. A rule with no way to find its events is listed apart."""
    today = today or dt.date.today()
    since = (today - dt.timedelta(days=days)).isoformat()
    held = inputs(db_path)
    rows, unbuilt = [], []
    for row in _rules_on_file(register):
        if row["status"] not in LIVE and not include_dropped:
            continue
        if row["how"] is None:
            unbuilt.append({"name": row["name"], "rule": row["rule"],
                            "status": row["status"]})
            continue
        for e in _row_events(db_path, row, held):
            if since <= e["day"] <= today.isoformat():
                ticker, company = held["tickers"].get(e["company_id"], (None, None))
                rows.append({"day": e["day"], "ticker": ticker, "company": company,
                             "rule": row["name"], "words": row["rule"],
                             "status": row["status"], "basis": row["basis"],
                             "side": row["side"], "horizon_days": row["horizon_days"],
                             "kind": "rule"})
    for key in FORWARD_ONLY:
        spec = {"block": key, "horizon": 21}
        for e in _events(db_path, spec, held)["events"]:
            if since <= e["day"] <= today.isoformat():
                ticker, company = held["tickers"].get(e["company_id"], (None, None))
                rows.append({"day": e["day"], "ticker": ticker, "company": company,
                             "rule": key, "words": lab_blocks.words(spec),
                             "status": "forward only", "basis": None, "side": None,
                             "horizon_days": None, "kind": "forward_only"})
    rows.sort(key=lambda r: (r["day"], r["ticker"] or ""), reverse=True)
    return {"since": since, "today": today.isoformat(), "days": days, "rows": rows,
            "rules_live": sum(1 for r in _rules_on_file(register) if r["status"] in LIVE),
            "unbuilt": unbuilt,
            "reading": ("Ordered by date, never by a backtest. A rule's status is beside "
                        "each row: registered means written down and not yet passed.")}


def marks(ticker: str, db_path=None, *, register=None) -> dict:
    """Every day each rule on the register fired on one company, for the strip under its
    price chart. Dropped rules are included and say so."""
    held = inputs(db_path)
    ids = {t: cid for cid, (t, _) in held["tickers"].items()}
    cid = ids.get((ticker or "").upper())
    if cid is None:
        raise ValueError(f"no company with ticker {ticker!r}")
    out = []
    for row in _rules_on_file(register):
        if row["how"] is None:
            continue
        days = sorted({e["day"] for e in _row_events(db_path, row, held)
                       if e["company_id"] == cid and e["day"] <= dt.date.today().isoformat()})
        if days:
            out.append({"rule": row["name"], "words": row["rule"], "status": row["status"],
                        "days": days})
    return {"ticker": ticker.upper(), "rules": out}


# --- drafts ---------------------------------------------------------------------------------
def _text(value) -> str:
    return re.sub(r"[ \t]+", " ", str(value or "")).strip()[:MAX_TEXT]


def clean_draft(draft) -> dict:
    """A draft as kept: a rule's spec normalised, a read's fields trimmed. Raises
    ValueError for one that is neither."""
    if not isinstance(draft, dict):
        raise ValueError("a draft is an object")
    kind = draft.get("kind")
    out = {"id": str(draft.get("id") or uuid.uuid4().hex[:10])[:40],
           "kind": kind, "title": _text(draft.get("title"))[:120]}
    if kind == "rule":
        out["spec"] = lab_blocks.normalise(draft.get("spec") or {})
        out["title"] = out["title"] or lab_blocks.words(out["spec"])[:120]
    elif kind == "read":
        read = draft.get("read") or {}
        kept = {k: _text(read.get(k)) for k in READ_FIELDS}
        kept["ticker"] = kept["ticker"].upper()[:12]
        if kept["side"] and kept["side"] not in lab_blocks.SIDES:
            raise ValueError("side is outperform or underperform")
        try:
            kept["horizon_days"] = int(read.get("horizon_days") or 63)
        except (TypeError, ValueError):
            raise ValueError("horizon is a number of days")
        out["read"] = kept
        out["title"] = out["title"] or (kept["claim"][:120] or f"A read on {kept['ticker']}")
    else:
        raise ValueError("a draft is a rule or a read")
    return out


def drafts(path=None) -> list:
    file = pathlib.Path(path) if path else drafts_path()
    try:
        held = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for d in (held.get("drafts") if isinstance(held, dict) else None) or []:
        try:
            out.append(dict(clean_draft(d), updated=d.get("updated")))
        except ValueError:
            continue
    return out


def _write_drafts(rows: list, path=None) -> None:
    file = pathlib.Path(path) if path else drafts_path()
    file.parent.mkdir(parents=True, exist_ok=True)
    spare = file.with_name(file.name + ".writing")
    spare.write_text(json.dumps({"version": 1, "drafts": rows}, indent=1, sort_keys=True),
                     encoding="utf-8")
    os.replace(spare, file)


def save_draft(draft, path=None, *, now: dt.datetime | None = None) -> dict:
    kept = clean_draft(draft)
    kept["updated"] = (now or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds")
    with _lock:
        rows = [d for d in drafts(path) if d["id"] != kept["id"]]
        if len(rows) >= MAX_DRAFTS:
            raise ValueError(f"the lab keeps {MAX_DRAFTS} drafts; remove one first")
        rows.insert(0, kept)
        _write_drafts(rows, path)
    return kept


def remove_draft(draft_id, path=None) -> bool:
    with _lock:
        rows = drafts(path)
        kept = [d for d in rows if d["id"] != str(draft_id)]
        if len(kept) == len(rows):
            return False
        _write_drafts(kept, path)
    return True


def drafts_view(path=None, *, register=None, tries_file=None) -> list:
    """The drafts, each rule draft with its hash, whether it is on the register and under
    what basis, and how many times it has been tested: what the page must say before the
    analyst presses Test."""
    held = registered(register)
    counts: dict = {}
    for t in tries(tries_file):
        counts[t["hash"]] = counts.get(t["hash"], 0) + 1
    out = []
    for d in drafts(path):
        if d["kind"] == "rule":
            h = lab_blocks.spec_hash(d["spec"])
            reg = held.get(h)
            d = dict(d, hash=h, words=lab_blocks.words(d["spec"]), tests=counts.get(h, 0),
                     registered=({"name": reg["name"], "basis": reg["basis"],
                                  "status": reg["status"]} if reg else None))
        out.append(d)
    return out


def catalogue() -> dict:
    out = lab_blocks.catalogue()
    out["standard"] = {"t_written_first": signal_test.T_WRITTEN_FIRST,
                       "t_searched": signal_test.T_SEARCHED,
                       "min_events": signal_test.MIN_EVENTS,
                       "min_months": signal_test.MIN_MONTHS,
                       "min_companies": signal_test.MIN_COMPANIES}
    return out


# --- the Investment Portfolio (research/edge/portfolio.py, P1) -------------------------------
PORTFOLIO_KEEP = ("rank", "ticker", "name", "cohort", "weight", "score", "z", "close",
                  "price_date", "street_upside", "value_upside", "book_upside", "momentum",
                  "vol", "funding_why", "ranks", "neutral")
PORTFOLIO_NEXT = 5


def portfolio_dir() -> pathlib.Path:
    return pathlib.Path(os.getenv("ER_TOOL_PORTFOLIO_DIR") or ROOT / "research" / "edge")


def investment_portfolio() -> dict:
    """The newest P1 build as the page reads it: the holdings, the names just outside, the
    rule's settings and the record so far. Read from the file the build wrote; nothing is
    computed here, so the page shows what was logged."""
    folder = portfolio_dir()
    builds = sorted(folder.glob("portfolio_????-??-??.json"))
    if not builds:
        return {"run": None, "reason": "no build yet: research/edge/portfolio.py has not run"}
    got = json.loads(builds[-1].read_text())
    trim = lambda r: {k: r.get(k) for k in PORTFOLIO_KEEP}
    held = [trim(r) for r in got.get("holdings") or []]
    ranked = got.get("ranked") or []
    outside = [trim(r) for r in ranked if not r.get("weight")][:PORTFOLIO_NEXT]
    runs = set()
    ledger = folder / "portfolio_ledger.ndjson"
    if ledger.exists():
        for line in ledger.read_text().splitlines():
            if line.strip():
                runs.add(json.loads(line).get("run"))
    def median(rows, k):
        xs = [v for v in (r.get(k) for r in rows) if v is not None]
        return statistics.median(xs) if xs else None
    return {"run": got.get("run"), "registered": got.get("registered"),
            "eligible": got.get("eligible"), "refused": got.get("refused"),
            "signal_weights": got.get("weights"), "cohort_mix": got.get("cohort_mix"),
            "benchmark": got.get("benchmark"), "holdings": held, "outside": outside,
            "price_date": max((r.get("price_date") or "" for r in held), default=None),
            "medians": {k: {"held": median(held, k), "eligible": median(ranked, k)}
                        for k in ("street_upside", "value_upside", "momentum", "vol")},
            "builds": len(runs), "first_read": "2027-12-31",
            "doc": "docs/research/2026-12-07-investment-portfolio.md"}
