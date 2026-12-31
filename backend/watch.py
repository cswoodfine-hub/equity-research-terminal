"""The watch: what was announced since the last look, read between refreshes.

The refresh runs once a day, before any market opens, because of what it does to prices
(``pulse_refresh`` says why that hour cannot move). A result is announced when the
company chooses, which is usually seven in the morning in New York, an hour after the
refresh has finished. So a readout the whole calendar was waiting on sat unread for
most of a day, and the terminal's gate stayed open through the session that priced it.

This is the look in between. It asks two things and only two: each company's press feed,
and each SEC filer's filing list. (And, for a deal agreed and not completed, the
target's own filing list, for the 8-K that says it closed: deal_closings.py.) Those are where a result, an acceptance or an approval
is said first, each is one request a company, and neither touches a price. A run during
a session is safe for the reason the live price read is: nothing here goes near the
price history.

**Nothing new, nothing written.** Each answer is compared with what the book holds, by
the release's address and the filing's accession, and only a company with something new
is written to. A quiet hour, which is most of them, leaves the database file untouched.
That is the difference between this and running the fetchers on a short timer: a
fetcher's ``run`` writes a snapshot whether or not anything changed, and
``response_cache`` stamps every valuation with the database's modification time, so an
hourly snapshot would have every company revalued every hour to learn that nothing had
happened.

**Then the reading, and only then.** Where something new arrived the readers the refresh
already has are run over it, in the refresh's order: the filings and release bodies are
read for a result (``trial_readouts``, ``press_readouts``), a result tied to its study
is recorded (``landed_readouts``), the calendar is resolved (``catalyst_outcomes``), a
filing is read for a decision date (``pdufa``) and joined to its asset
(``applications``), and a submission is filed from its release (``submissions``). The
resolver runs a second time after the decision dates are read, because an acceptance
closes a filing gate and is only on file once ``pdufa`` has read it. Each reader keeps
its own ledger of what it has read, so the model is asked about the new documents and
no others.

What it leaves to the refresh: the registry, which moves by the day; the change feed's
row for a new filing, which the refresh's diff files; and everything about prices,
trials, labels and estimates. No ``refresh_runs`` row is opened, for the reason the
pulse pass gives: the top bar reads that table for "last refresh" and this is not one.

Every step is soft. A feed that does not answer costs that company this hour, a reader
that fails costs its own step, and the pass reports what it could not do.

Run as a process of its own (2026-12-08), not inside the API:

    backend/.venv/bin/python backend/watch.py --loop

``run.sh`` starts it beside the API and tells the API not to start its own timer
(``ER_TOOL_WATCH_EXTERNAL=1``). Inside ``uvicorn --reload`` a saved file under
backend/ killed a pass half way and restarted its clock, and a pass that had stored a
new filing and not yet read it left it unread until something else arrived. Every pass,
wherever it runs, appends one line to the pass log (``log_path``), outside the book so
it moves no cache stamp: that line is the heartbeat, and ``status`` reads the newest one.
A lock file keeps two passes, in two processes, from running at once, and a pass that
found something and did not finish reading it leaves a mark the next pass reads first.
One pass by hand:

    backend/.venv/bin/python backend/watch.py
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import pathlib
import threading
import time

import db
import events
import watch_files

DEFAULT_MINUTES = 60
# The first look comes this long after the API starts, not at once: in development the
# API restarts on every saved file, and a pass on each start would be a pass a minute.
FIRST_AFTER_S = 300
# Between companies. EDGAR asks for fewer than ten requests a second; this is five, and
# a company's own feed is asked once.
PAUSE_S = 0.2

_state = {"last": None, "running": False, "thread": None}
_lock = threading.Lock()

LOG_DIR = watch_files.LOG_DIR


def log_path() -> pathlib.Path | None:
    return watch_files.log_path()


def _side_file(name: str) -> pathlib.Path | None:
    return watch_files.side_file(name)


def last_logged() -> dict | None:
    """The newest pass in the log, from whichever process ran it."""
    log = log_path()
    if log is None or not log.exists():
        return None
    try:
        with log.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - 65536))
            lines = handle.read().decode("utf-8", "replace").strip().splitlines()
        return json.loads(lines[-1]) if lines else None
    except (OSError, ValueError):
        return None


def _append_log(result: dict) -> None:
    log = log_path()
    if log is None:
        return
    look_ = result.get("look") or {}
    line = {"started_at": result.get("started_at"),
            "finished_at": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "seconds": result.get("seconds"), "pid": os.getpid(),
            "book": db.version()[0], "asked": look_.get("asked", 0),
            "unchanged": look_.get("unchanged", 0),
            "new": look_.get("new") or {}, "skipped": result.get("skipped"),
            "read": bool(result.get("read")), "carried_over": result.get("carried_over"),
            "decisions": ((result.get("read") or {}).get("regulatory_events") or {}).get(
                "decisions", 0),
            "changed": _changes(result.get("read") or {}), "held": len(result.get("held") or []),
            "closed": result.get("closed") or [],
            "errors": (len(look_.get("errors") or [])
                       + len((result.get("read") or {}).get("errors") or [])),
            "sentence": sentence(result)}
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, default=str) + "\n")
    except OSError:
        pass


def minutes() -> int:
    """How often the API looks, from ``ER_TOOL_WATCH_MINUTES``. Zero is off."""
    try:
        return max(0, int(os.getenv("ER_TOOL_WATCH_MINUTES", str(DEFAULT_MINUTES))))
    except ValueError:
        return DEFAULT_MINUTES


def sources(conn) -> list:
    """(ticker, kind, fetcher factory) for every feed and filing list worth asking."""
    from fetchers.filings_edgar import FilingsEdgarFetcher
    from fetchers.news_fda import NewsFdaFetcher
    from fetchers.press_ir import PressIrFetcher
    # FDA's own press, drugs and safety feeds, once a pass for the whole book: the
    # regulator's announcement used to wait for the next morning's refresh (stage 3).
    out = [("FDA", "fda", lambda _ticker, path: NewsFdaFetcher(path))]
    # EMA's CHMP opinions and first EU authorisations, likewise (step 9).
    from fetchers.news_ema import NewsEmaFetcher
    out.append(("EMA", "ema", lambda _ticker, path: NewsEmaFetcher(path)))
    # A company with a result window open (a study past its primary completion, the
    # result owed within 120 days: readout_timing.open_windows) is asked first.
    import readout_timing
    first = {t: i for i, t in enumerate(readout_timing.window_companies(conn))}
    companies = sorted(conn.execute(
        "SELECT ticker, cik, is_sec_filer, ir_rss_url FROM companies ORDER BY ticker"),
        key=lambda c: (first.get(c["ticker"], len(first)), c["ticker"]))
    for c in companies:
        if (c["ir_rss_url"] or "").strip():
            out.append((c["ticker"], "press", PressIrFetcher))
        if c["is_sec_filer"] and c["cik"]:
            out.append((c["ticker"], "filings", FilingsEdgarFetcher))
    return out


def _unseen(conn, kind: str, rows: list) -> list:
    """The rows the book does not hold yet: a filing by its accession, a release by its
    address or, failing that, by its headline.

    The headline matters because a feed lists some releases at two addresses.
    AstraZeneca's carries a release and its social card as separate items, and
    ``press_releases.record`` keeps the first and refuses the second as the same release
    under another url. Asked by address alone, the second looked new on every pass, and
    a pass that thinks it found something writes a snapshot and runs every reader. So a
    release is put to the same test the write path will put it to.
    """
    column, table, key = (("url", "news", "url") if kind in ("press", "fda", "ema")
                          else ("accession", "filings", "accession"))
    keys = [r.get(key) for r in rows if r.get(key)]
    if not keys:
        return []
    held = set()
    # A release the book holds undated, which the feed now dates, is not held: it goes
    # to the write path, which dates it (press_releases.record).
    dated = {r[key] for r in rows if kind == "press" and r.get(key) and r.get("published")}
    for start in range(0, len(keys), 400):
        chunk = keys[start:start + 400]
        for r in conn.execute(
                f"SELECT {column}, {'published_at' if kind == 'press' else 'NULL'}"
                f" FROM {table} WHERE {column} IN ({','.join('?' * len(chunk))})", chunk):
            if not (r[1] is None and r[0] in dated):
                held.add(r[0])
    fresh = [r for r in rows if r.get(key) and r[key] not in held]
    if kind == "press" and fresh:
        import press_releases
        fresh = [r for r in fresh if not press_releases._held_under_another_url(conn, r)]
    return fresh


def look(db_path=None, make=None, pause: float = PAUSE_S, only=None) -> dict:
    """Ask every source and write what is new. {"asked", "new", "by_company", "errors"}.

    ``make`` builds a fetcher from (factory, ticker, db_path), so a test can hand in
    fetchers that answer from a fixture.
    """
    make = make or (lambda factory, ticker, path: factory(ticker, path))
    conn = db.get_connection(db_path)
    try:
        wanted = sources(conn)
    finally:
        conn.close()
    if only is not None:
        # The tripwire named these companies: their filing list and feed, nothing else.
        wanted = [w for w in wanted if w[0] in only]
    out = {"asked": 0, "new": {"press": 0, "filings": 0}, "by_company": {}, "errors": []}
    # Each feed's last ETag and Last-Modified (conditional.py): an unchanged feed answers
    # 304. A validator is kept only once its source's answer has reached the book.
    import conditional
    validators = conditional.store(db_path)
    for ticker, kind, factory in wanted:
        watch_files.beat()
        fetcher = make(factory, ticker, db_path)
        fetcher.validators = validators
        before = set(validators.held)
        try:
            rows = fetcher.normalise(fetcher.fetch())
            out["asked"] += 1
            conn = db.get_connection(db_path)
            try:
                fresh = _unseen(conn, kind, rows)
            finally:
                conn.close()
            if fresh:
                # The whole answer goes to the fetcher's own write path, which snapshots
                # and upserts as a refresh would and decides for itself what is a new
                # row: only the decision to write at all is made here.
                fetcher.snapshot(rows)
                fetcher.upsert(rows)
                out["new"][kind] = out["new"].get(kind, 0) + len(fresh)
                out["by_company"].setdefault(ticker, {})[kind] = len(fresh)
            validators.keep(set(validators.held) - before)
        except Exception as exc:                                # noqa: BLE001
            validators.drop(set(validators.held) - before)
            out["errors"].append(f"{ticker} {kind}: {type(exc).__name__}: {exc}"[:200])
        # The pause is EDGAR's (fewer than ten requests a second); a company's own feed
        # and the regulators' are each on a host of their own, asked once a pass.
        if pause and kind == "filings":
            time.sleep(pause)
    validators.save()
    out["unchanged"] = validators.unchanged
    return out


def read(db_path=None, today: dt.date | None = None) -> dict:
    """Run the readers and the resolver over what is on file, in the refresh's order.
    Each step is reported, and one that fails costs only itself."""
    import applications
    import asset_rules
    import catalyst_outcomes
    import company_events
    import ema_events
    import landed_readouts
    import pdufa
    import readout_timing
    import regulatory_events
    import press_readouts
    import sizer
    import stepper
    import submissions
    import study_outcomes
    import trial_readouts

    def resolved():
        got = catalyst_outcomes.resolve(db_path, today=today)
        return {k: v for k, v in got.items() if isinstance(v, int)}

    def joined():
        conn = db.get_connection(db_path)
        try:
            got = applications.resolve(conn)
            conn.commit()
            return got
        finally:
            conn.close()

    steps = (
        ("trial_readouts", lambda: trial_readouts.extract(db_path)),
        ("press_readouts", lambda: press_readouts.extract(db_path)),
        # A release naming several studies, read study by study (study_outcomes.py).
        ("study_outcomes", lambda: study_outcomes.extract(db_path, today=today)),
        ("landed_readouts", lambda: {k: v for k, v in landed_readouts.run(
            db_path, today=today).items() if isinstance(v, int)}),
        ("catalyst_outcomes", resolved),
        ("pdufa", lambda: pdufa.extract(db_path)),
        ("applications", joined),
        # Decisions the company announced, read the hour they are published.
        ("regulatory_events", lambda: regulatory_events.extract(db_path, today=today)),
        # And EMA's own opinions and decisions, from its feed with no model (step 9).
        ("ema_events", lambda: ema_events.read(db_path, today=today)),
        # Offerings, acquisitions and licences, written to the registers (company_events.py).
        ("company_events", lambda: company_events.extract(db_path, today=today)),
        # The company's stated timing for its readouts, from what arrived (readout_timing.py).
        ("readout_timing", lambda: readout_timing.extract(db_path, today=today)),
        # Again, now the decision dates are read: an acceptance closes a filing gate.
        ("catalyst_outcomes_after_pdufa", resolved),
        ("submissions", lambda: submissions.derive(db_path)),
        # Last: the step each close owes the model, whoever made the close (stepper.py).
        ("stepper", lambda: stepper.run(db_path)),
        # The asset events sized by rule, before the model (asset_rules.py).
        ("asset_rules", lambda: asset_rules.run(db_path)),
        # Then the model sizes what no stated legs priced (sizer.py).
        ("sizer", lambda: sizer.run(db_path)),
    )
    out, errors = {}, []
    for name, step in steps:
        watch_files.beat()
        try:
            out[name] = step()
        except Exception as exc:                                # noqa: BLE001
            errors.append(f"{name}: {type(exc).__name__}: {exc}"[:200])
    out["errors"] = errors
    return out


def _closed(db_path) -> dict:
    """Every catalyst closed met or missed, by (catalyst, outcome). Taken before the
    reading and after it, the difference is what this pass closed. The day a resolution
    was written cannot say that: it is a date, and the morning's refresh shares it."""
    conn = db.get_connection(db_path)
    try:
        return {(r["id"], r["outcome"]): dict(r) for r in conn.execute(
            """SELECT c.ticker, cat.id, cat.catalyst_type AS kind, cat.title, res.outcome,
                      res.event_date, res.source
                 FROM catalyst_resolutions res
                 JOIN catalysts cat ON cat.id = res.catalyst_id
                 JOIN companies c ON c.id = cat.company_id
                WHERE res.outcome IN ('met', 'missed')
                ORDER BY res.id""")}
    finally:
        conn.close()


def _held(db_path, since: dt.datetime) -> list:
    """What this pass left for a person: [{ticker, name, reason}], once an event."""
    conn = db.get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT ticker, asset_name, MIN(reason) AS reason FROM input_changes
                WHERE status = 'held' AND created_at >= ?
                GROUP BY event_id, ticker, asset_name ORDER BY MIN(id)""",
            (since.strftime("%Y-%m-%dT%H:%M:%SZ"),)).fetchall()
        return [{"ticker": r["ticker"], "name": r["asset_name"], "reason": r["reason"]}
                for r in rows]
    except Exception:                                           # noqa: BLE001
        return []
    finally:
        conn.close()


def deals(db_path=None) -> dict:
    """Whether a pending acquisition has closed, from each target's own filing list
    (deal_closings.py). One request a pending target, and nothing written unless a
    completion is found, as the rest of the watch. Soft."""
    import deal_closings
    try:
        return deal_closings.check(db_path)
    except Exception as exc:                                    # noqa: BLE001
        return {"asked": 0, "found": [], "errors": [f"{type(exc).__name__}: {exc}"[:200]]}


def run(db_path=None, today: dt.date | None = None, make=None, pause: float = PAUSE_S,
        refresh_in_flight=None, only=None, deals_too: bool = True) -> dict:
    """One pass: look, and read if the look found anything.

    Stands aside while a refresh is running. The refresh asks the same sources and runs
    the same readers, and two of them over one book is the same work twice on the same
    rows.
    """
    started = dt.datetime.utcnow().replace(microsecond=0)
    out = {"started_at": started.isoformat() + "Z", "skipped": None}
    if refresh_in_flight is None:
        import refresh

        def refresh_in_flight():
            conn = db.get_connection(db_path)
            try:
                return refresh._in_flight(conn) is not None
            finally:
                conn.close()
    try:
        busy = refresh_in_flight()
    except Exception:                                           # noqa: BLE001
        busy = False
    if busy:
        out["skipped"] = "a refresh is running, and it reads these sources itself"
        return out
    with events.passing("watch"):
        out["look"] = look(db_path, make=make, pause=pause, only=only)
    out["only"] = sorted(only) if only is not None else None
    out["deals"] = deals(db_path) if deals_too else {}
    found = sum(out["look"]["new"].values())
    mark = _side_file("watch.unread")
    owed = mark is not None and mark.exists()
    if found and mark is not None:
        # Stored and not yet read: if this pass dies before the readers finish, the
        # next one reads first, whatever it finds.
        mark.write_text(out["started_at"])
    if found or owed:
        out["carried_over"] = owed and not found
        before = _closed(db_path)
        out["read"] = read(db_path, today=today)
        out["closed"] = [row for key, row in _closed(db_path).items() if key not in before]
        out["held"] = _held(db_path, started)
        if mark is not None:
            mark.unlink(missing_ok=True)
    out["seconds"] = round((dt.datetime.utcnow() - started).total_seconds(), 1)
    return out


def sentence(result: dict) -> str:
    """The pass in a line, for the API's log and the status route."""
    if result.get("skipped"):
        return f"watch stood aside: {result['skipped']}"
    look_ = result.get("look") or {}
    new = look_.get("new") or {}
    found = sum(new.values())
    read_ = result.get("read") or {}
    unchanged = look_.get("unchanged") or 0
    line = (f"watch asked {look_.get('asked', 0)} sources in {result.get('seconds')}s"
            + (f" ({unchanged} feeds answered unchanged)" if unchanged else "") + ": "
            + (f"{new.get('press', 0)} new releases and {new.get('filings', 0)} new filings"
               if found else "nothing new")
            + "".join(f" and {new[k]} from {k.upper()}" for k in ("fda", "ema") if new.get(k)))
    # A pass also reads what an older reader left. On 2026-12-31 one read 20 releases again
    # and took a drug to nil, and its line said "0 new releases and 0 new filings".
    news = read_.get("regulatory_events") or {}
    if news.get("read"):
        line += (f"; read {news['read']} announcements for a decision, "
                 f"{news.get('decisions', 0)} carried one")
    changed = _changes(read_)
    if changed:
        line += "; changed " + _few(changed)
    held = result.get("held") or []
    if held:
        line += f"; {len(held)} wait{'s' if len(held) == 1 else ''} for a person"
    closed = result.get("closed") or []
    if closed:
        line += "; closed " + ", ".join(
            f"{c['ticker']} {c['kind']} {c['outcome']}" for c in closed[:6])
    completed = (result.get("deals") or {}).get("found") or []
    if completed:
        line += "; deal completed " + ", ".join(
            f"{d['ticker']} buys {d['target']} ({d['closed_on']})" for d in completed)
    problems = (len(look_.get("errors") or []) + len(read_.get("errors") or [])
                + len((result.get("deals") or {}).get("errors") or []))
    return line + (f"; {problems} steps did not answer" if problems else "")


def external() -> bool:
    """Whether the watch runs as its own process (run.sh), not on the API's timer."""
    return os.getenv("ER_TOOL_WATCH_EXTERNAL", "0") == "1"


def minutes_since_last() -> float | None:
    """Minutes since the newest pass in the log finished, from any process."""
    when = (last_logged() or {}).get("finished_at")
    if not when:
        return None
    try:
        then = dt.datetime.fromisoformat(str(when).rstrip("Z"))
    except ValueError:
        return None
    return round((dt.datetime.utcnow() - then).total_seconds() / 60.0, 1)


def status() -> dict:
    """What the timer is set to and what its last pass found. The pass log is read as
    well as this process's memory, so the status is right when the watch runs apart."""
    with _lock:
        last, running = _state["last"], _state["running"]
    logged = last_logged()
    return {"every_minutes": minutes(), "on": minutes() > 0 or external(),
            "external": external(), "running": running,
            "last": last, "last_sentence": (sentence(last) if last
                                            else (logged or {}).get("sentence")),
            "last_logged": logged, "minutes_since_last": minutes_since_last()}


def run_once(db_path=None, **kw) -> dict:
    """One pass under the lock, kept as the last result. A pass already running is not
    joined by a second."""
    with _lock:
        if _state["running"]:
            return {"skipped": "a watch pass is already running"}
        _state["running"] = True
    held = None
    try:
        held = _take_file_lock()
        if held is False:
            result = {"started_at": dt.datetime.utcnow().isoformat() + "Z",
                      "skipped": "a watch pass is running in another process"}
        else:
            try:
                result = run(db_path, **kw)
            except Exception as exc:                            # noqa: BLE001
                result = {"started_at": dt.datetime.utcnow().isoformat() + "Z",
                          "skipped": None, "seconds": 0,
                          "look": {"asked": 0, "new": {},
                                   "errors": [f"{type(exc).__name__}: {exc}"]}}
            _append_log(result)
    finally:
        if held not in (None, False):
            held.close()
        with _lock:
            _state["running"] = False
    with _lock:
        _state["last"] = result
    return result


def _take_file_lock():
    """An open file holding an exclusive lock, False where another process holds it, or
    None where there is no lock to take (the log is off). The book swap takes the same
    lock (deploy/sync_book.py), so a pass is never split across two books."""
    path = _side_file("watch.lock")
    if path is None:
        return None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open("a")
    except OSError:
        return None
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False
    return handle


# Each source at its own pace (stage 3). EDGAR's latest-filings feed every minute while
# EDGAR is open; the full look (company feeds, filing lists, FDA's feeds, deal targets)
# every fifteen minutes in the two windows most filings arrive in, hourly otherwise;
# the registry's daily delta once a day after it publishes. Half of material filings
# are accepted between 11:00 and 14:00 UTC and a third after the US close.
TICK_S = 60
BUSY_UTC = ((5, 0, 8, 30), (11, 0, 14, 30), (20, 30, 22, 30))
BUSY_MINUTES = 15


def full_every(now: dt.datetime | None = None) -> int:
    """Minutes between full looks at this moment."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.weekday() < 5:
        hm = now.hour * 60 + now.minute
        for h0, m0, h1, m1 in BUSY_UTC:
            if h0 * 60 + m0 <= hm < h1 * 60 + m1:
                return BUSY_MINUTES
    return minutes() or DEFAULT_MINUTES


WAITS = "waits for you"          # asset_rules' words on a line for a person
TOLD_FILE = "news_told.json"
TOLD_DAYS = 30


def _untold(lines: list) -> list:
    """The lines not told before: a page that will not open is tried again every pass and
    is told once. Kept beside the log, so a watch restarted on new code does not repeat."""
    path = _side_file(TOLD_FILE)
    try:
        told = json.loads(path.read_text(encoding="utf-8")) if path is not None else {}
    except (OSError, ValueError):
        told = {}
    today = dt.date.today()
    fresh = [line for line in dict.fromkeys(lines) if line not in told]
    if fresh and path is not None:
        since = (today - dt.timedelta(days=TOLD_DAYS)).isoformat()
        told = {k: d for k, d in told.items() if d >= since}
        told.update({line: today.isoformat() for line in fresh})
        try:
            path.write_text(json.dumps(told, indent=1), encoding="utf-8")
        except OSError:
            pass
    return fresh


def _changes(read_: dict) -> list:
    """What the readers wrote to the book, a line each; not what waits for a person."""
    return [line for name in ("stepper", "sizer", "asset_rules", "company_events")
            for line in ((read_.get(name) or {}).get("lines") or []) if WAITS not in line]


def _few(lines: list, shown: int = 3) -> str:
    more = f"; and {len(lines) - shown} more" if len(lines) > shown else ""
    return "; ".join(lines[:shown]) + more


def _tell(result: dict) -> None:
    """A notification for what a pass did (notify.py), each kind on its own: what it wrote,
    what it holds for a person, and what it read and could not use. Until 2026-12-31 only
    the first was told: Cabaletta's clinical hold and Glemway's approval were read on the
    day and thrown away by a check, and nobody was told."""
    import notify
    closed = result.get("closed") or []
    read_ = result.get("read") or {}
    steps = _changes(read_)
    if closed or steps:
        text = "; ".join([f"{c['ticker']} {c['kind']} {c['outcome']}" for c in closed[:4]]
                         + steps[:3])
        notify.send("Novatalis Lens: the watch moved the book", text + " (unreviewed)")
    held = result.get("held") or []
    if held:
        name = lambda h: " ".join(x for x in (h["ticker"], h["name"]) if x)      # noqa: E731
        # The phone gets the drug and no figure: the reason can quote the book's odds.
        notify.send("Novatalis Lens: an event waits for you",
                    _few([f"{name(h)}: {h['reason']}" for h in held]),
                    phone=_few([name(h) for h in held]) + ". Nothing was changed.")
    news = read_.get("regulatory_events") or {}
    lost = _untold([*(news.get("dropped") or []),
                    *(f"{line} (the page would not open)" for line in news.get("unread") or []),
                    *(f"{line} (no drug of the book's matched)"
                      for line in news.get("unmatched") or [])])
    if lost:
        notify.send("Novatalis Lens: news read and not used", _few(lost), phone=_few(lost))


def tick(db_path=None, state: dict | None = None, now: dt.datetime | None = None,
         feed=None, delta=None, leads=None) -> list:
    """One minute of the schedule. Returns the passes run, as sentences. ``state`` keeps
    when the full look and the delta last ran; ``feed``, ``delta`` and ``leads`` (the
    pulse's, ``pulse_tripwire.leads``) are for tests."""
    import edgar_feed
    import pulse_tripwire
    import registry_delta
    state = state if state is not None else {}
    now = now or dt.datetime.now(dt.timezone.utc)
    said = []
    due = state.get("full_at") is None or (
        (now - state["full_at"]).total_seconds() >= full_every(now) * 60)
    if due:
        state["full_at"] = now
        result = run_once(db_path)
        _tell(result)
        said.append(sentence(result))
    elif edgar_feed.is_open(now):
        try:
            conn = db.get_connection(db_path)
            try:
                hits = edgar_feed.tripped(conn, (feed or edgar_feed.fetch)())
            finally:
                conn.close()
        except Exception as exc:                                # noqa: BLE001
            hits = {}
            said.append(f"edgar feed: {type(exc).__name__}: {exc}"[:200])
        tickers = {t for t in hits if t != edgar_feed.DEALS}
        if tickers or edgar_feed.DEALS in hits:
            result = run_once(db_path, only=tickers, deals_too=edgar_feed.DEALS in hits)
            _tell(result)
            said.append("tripwire " + ", ".join(sorted(hits)) + ": " + sentence(result))
    # The pulse as a tripwire (pulse_tripwire.py): a covered company's event the pulse
    # names and no primary source has carried gets a full look now. A lead, never a
    # source: the look reads only the company's and the regulators' own documents.
    if pulse_tripwire.due(state, now):
        state["pulse_at"] = now
        try:
            fresh = pulse_tripwire.check(db_path, state, now, leads_of=leads)
        except Exception as exc:                                # noqa: BLE001
            fresh = []
            said.append(f"pulse tripwire: {type(exc).__name__}: {exc}"[:200])
        if fresh and not due:           # a full look this minute has just asked them all
            result = run_once(db_path, only=pulse_tripwire.sources_for(fresh), deals_too=False)
            _tell(result)
            said.append(pulse_tripwire.sentence(fresh) + ": " + sentence(result))
        pulse_tripwire.tell(db_path, fresh, now, leads_of=leads)
    if registry_delta.due(state, now):
        try:
            said.append(registry_delta.sentence((delta or registry_delta.run)(db_path)))
        except Exception as exc:                                # noqa: BLE001
            said.append(f"registry delta: {type(exc).__name__}: {exc}"[:200])
        state["delta_on"] = now.date()
    return said


CODE_CHANGED = 3        # the exit status that asks run.sh for a fresh watch


def _say(line: str) -> None:
    """A line for the watch's log, with the time on it. The travel lines had none, so a
    push that failed for days could not be dated from the log (FR-5)."""
    print(f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S} UTC  {line}", flush=True)


def code_stamp(root: pathlib.Path | None = None) -> float:
    """The newest modification time among the backend's own modules. The API reloads
    itself when one is saved; the watch has no reloader, and left alone it read the
    news with the code of the day it was started."""
    root = root or pathlib.Path(__file__).resolve().parent
    newest = 0.0
    for pattern in ("*.py", "fetchers/*.py"):
        for path in root.glob(pattern):
            try:
                newest = max(newest, path.stat().st_mtime)
            except OSError:
                continue
    return newest


def loop(db_path=None, every_minutes: float | None = None, first_after: float = 0,
         ticks: int | None = None) -> int:
    """The watch as a process of its own: one tick a minute until the backend's code
    changes, then CODE_CHANGED, between passes and never in one, so the supervisor in
    run.sh starts it again on the new code."""
    time.sleep(first_after)
    state: dict = {}
    started = code_stamp()
    done = 0
    while ticks is None or done < ticks:
        watch_files.beat()
        for line in tick(db_path, state):
            _say(line)
        try:
            import one_writer
            sent = one_writer.maybe_push(state, time.time())
        except Exception as exc:                                     # noqa: BLE001
            sent = f"travel: {type(exc).__name__}: {exc}"
        if sent:
            _say(sent)
        # Each value input against its limit, once an hour, and a notification for an
        # alert the owner has switched on (freshness.py). Never the reason the loop stops.
        try:
            import freshness
            freshness.note_travel(state, sent, time.time())
            for line in freshness.watch_tick(state, db_path):
                _say(line)
        except Exception as exc:                                     # noqa: BLE001
            _say(f"freshness: {type(exc).__name__}: {exc}"[:200])
        # The book follows the published one on state: the live head where the sync can
        # read it, and a quiet look for a newer book every half hour (sync_watch.py).
        try:
            import sync_watch
            sync_watch.keep_head(state)
            for line in sync_watch.look(state, time.time()):
                _say(line)
        except Exception as exc:                                     # noqa: BLE001
            _say(f"sync look: {type(exc).__name__}: {exc}"[:200])
        done += 1
        if code_stamp() > started:
            print("watch: the backend's code changed; stopping for a fresh start",
                  flush=True)
            return CODE_CHANGED
        time.sleep(TICK_S)
    return 0


def start(db_path=None, first_after: float = FIRST_AFTER_S) -> bool:
    """Start the timer thread, once a process. False where the watch is off."""
    every = minutes()
    if every <= 0 or external():
        return False
    with _lock:
        if _state["thread"] is not None and _state["thread"].is_alive():
            return True

        def loop():
            time.sleep(first_after)
            while True:
                print(sentence(run_once(db_path)), flush=True)
                time.sleep(every * 60)
        thread = threading.Thread(target=loop, name="watch", daemon=True)
        _state["thread"] = thread
        thread.start()
    return True


if __name__ == "__main__":
    import sys

    import env  # noqa: F401  the SEC User-Agent and the model key, from .env
    if "--loop" in sys.argv[1:]:
        sys.exit(loop())
    else:
        print(sentence(run_once()))
