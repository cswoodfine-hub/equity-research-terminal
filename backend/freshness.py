"""Freshness: is each input a value rests on as new as it should be, and who is told.

Every stall of December 2026 was silent. Read back on 2026-12-26 (accuracy swarm, FR-3,
FR-7, SM-4):

* 19 of the 20 runs from 160 to 179 read "abnormal", so the word said nothing. Two
  Nasdaq sources and the 13F reader, none of which a value reads, failed on every run
  and kept the alarm on, while the faults that mattered sat in the same line: FDA's
  feeds empty for 17 runs, the Paragraph IV list unreadable from 13 December, FRED
  refused on three runs with the discount rate held at the last one it had;
* nothing had an age it must not exceed. A rate, an exchange rate or a list of generic
  filings was current for as long as its last good row sat in the book;
* nothing reached a person. A partial run exits 0, so GitHub stays green, and the Mac's
  only notification was for a close or a step the watch made.

So one place decides, from what a run already knows and what the book already holds:

* **Tier A and Tier B** (``data/source_tiers.csv``). Tier A is a source a value reads,
  straight from its table or through a reader. Tier B is display only. The list was
  traced, not guessed: the tables a valuation of all 76 companies names, against the
  tables each fetcher writes.
* **Mutes with an end date** (``data/muted_sources.csv``). A source known to be dead is
  named, with why and until when. It stops counting until that day, and counts again,
  as a fault of its own, the day after.
* **Spells, not days.** A source is past its limit once it has erred and fetched nothing
  on ``FAIL_RUNS`` asked runs in a row, or returned nothing on as many runs as its row
  allows where an empty run is not ordinary for it. A run that did not ask (a TTL skip)
  neither extends a spell nor ends one.
* **Ages** for the inputs that are a newest row: prices, exchange rates, rates, the
  lists behind loss of exclusivity, and the Mac's travelled decisions.
* **Alerts are switched on one by one** (``data/freshness_alerts.csv``), by the owner.
  A check that is not switched on is still worked out, printed and shown; it fails no
  workflow step and sends no notification.

``document`` is pure over what it is handed. It never fetches a source.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import sys

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
TIERS_FILE = DATA / "source_tiers.csv"
MUTED_FILE = DATA / "muted_sources.csv"
ALERTS_FILE = DATA / "freshness_alerts.csv"

_STAMP = "%Y-%m-%d %H:%M:%S"                  # the shape of datetime('now'), always UTC
# The words refresh.went_quiet writes on a source that answered and returned nothing. It
# rides in the source's errors, and it is a quiet run, not a failed one.
QUIET_MARK = "returned no rows; the last run that reached it"
# Asked runs in a row on which a source erred and fetched nothing. One is a bad morning
# at the source: FRED, the registry and openFDA each had single failed runs in the
# autumn that healed by the next. Two is a fault.
FAIL_RUNS = 2
# How many runs back a spell is followed. The longest in the record to 2026-12-27 is 24.
LOOK_BACK = 40

# Ages, in the units each input moves in (FR-7). A business day here is a weekday: this
# module holds no exchange calendar, so a market holiday counts as a day.
PRICE_DAYS = 3           # the newest close, against today: a weekend and a holiday
FX_DAYS = 5
RATE_DAYS = 5            # the daily series: DGS10, BAMLC0A3CAEY, DFII10, T10YIE
# IRLTLT01 is monthly, dated the first of its month, and published late in the month
# after: on 2026-12-27 five of the six series were of 1 November (56 days) and Denmark's
# of 1 October (87). The finding asked for 75 days (FR-7), which the five would pass for
# a week or so every month before their next value lands. 100 lets one publication slip.
RATE_MONTHLY_DAYS = 100
MONTHLY_PREFIX = "IRLTLT01"
# The newest read that reached the source, in days, for the lists behind loss of
# exclusivity: (source, snapshot entity) -> limit.
LIST_DAYS = {("paragraph_iv", "fda"): 14, ("exclusivities", "orange_book"): 8}
# The Mac's decisions travel hourly. Past twelve hours the scheduled run stops waiting
# for the Mac and decides news itself (one_writer.BACKSTOP_HOURS), on a second read.
TRAVEL_HOURS = 12


# --- the three registers -----------------------------------------------------------

def _rows(path: pathlib.Path) -> list[dict]:
    """A register's rows. Lines that begin with # are notes."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    return [{k: (v or "").strip() for k, v in row.items() if k}
            for row in csv.DictReader(lines)]


def tiers(path: pathlib.Path | None = None) -> dict:
    """{source: {"tier", "quiet_runs", "after_business_day", "why"}}.

    ``quiet_runs`` is how many asked runs in a row may return nothing before it counts;
    None where an empty run is ordinary for the source. ``after_business_day`` counts an
    empty run only where the day before it was a weekday: FDA publishes nothing over a
    weekend, so its feed is empty on a Sunday and on a Monday morning every week."""
    out = {}
    for row in _rows(path or TIERS_FILE):
        quiet = row.get("quiet_runs") or ""
        out[row["source"]] = {
            "tier": (row.get("tier") or "B").upper(),
            "quiet_runs": int(quiet) if quiet.isdigit() else None,
            "after_business_day": (row.get("after_business_day") or "").lower() == "yes",
            "why": row.get("why") or ""}
    return out


def muted(today: dt.date | None = None, path: pathlib.Path | None = None) -> dict:
    """{source: {"until", "why", "lapsed"}}. A mute holds through its ``until`` day."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    out = {}
    for row in _rows(path or MUTED_FILE):
        try:
            until = dt.date.fromisoformat(row.get("until") or "")
        except ValueError:
            continue                    # a mute with no end date is not a mute
        out[row["source"]] = {"until": until, "why": row.get("why") or "",
                              "lapsed": today > until}
    return out


CHANNELS = ("mac", "github")


def alerts(path: pathlib.Path | None = None) -> dict:
    """{check key: {"mac": bool, "github": bool}}, where the owner has switched each
    channel on: a notification on the Mac from the watch, and a red "Check freshness"
    step on GitHub. A key may end in ``*`` to cover every check that begins with it."""
    return {row["check"]: {c: (row.get(c) or "").lower() == "yes" for c in CHANNELS}
            for row in _rows(path or ALERTS_FILE) if row.get("check")}


def alerting(key: str, switches: dict, channel: str = "github") -> bool:
    """Whether the check's alert is on for the channel. An exact key wins over a
    pattern. A switch given as a plain True or False stands for both channels."""
    def on(value):
        return value if isinstance(value, bool) else bool((value or {}).get(channel))
    if key in switches:
        return on(switches[key])
    return any(on(value) for pattern, value in switches.items()
               if pattern.endswith("*") and key.startswith(pattern[:-1]))


def counts(source: str, today: dt.date | None = None, tiers_: dict | None = None,
           muted_: dict | None = None) -> bool:
    """Whether a fault at this source makes a run abnormal: a Tier A source, or one
    whose mute has lapsed. A source in no register counts, so a new source cannot fail
    unseen for want of a row."""
    tiers_ = tiers() if tiers_ is None else tiers_
    muted_ = muted(today) if muted_ is None else muted_
    mute = muted_.get(source)
    if mute is not None:
        return mute["lapsed"]
    return (tiers_.get(source) or {}).get("tier", "A") == "A"


# --- one source on one run ---------------------------------------------------------

def outcome(entry: dict) -> str:
    """What one source did on one run: ``ok``, ``empty``, ``failed`` or ``skipped``.

    ``entry`` is the source's row in the run's detail. ``skipped`` is a run that did not
    ask it (inside its TTL). ``failed`` is every attempt erring with nothing fetched;
    ``empty`` is an answer with no rows, which for many sources is a quiet day."""
    ran = int(entry.get("ran", 1) or 0)
    attempts = ran - int(entry.get("skipped_ttl") or 0)
    if attempts <= 0:
        return "skipped"
    if int(entry.get("rows_fetched") or 0) > 0:
        return "ok"
    real = [e for e in entry.get("errors") or [] if QUIET_MARK not in str(e)]
    return "failed" if len(real) >= attempts else "empty"


def _when(stamp) -> dt.datetime | None:
    if isinstance(stamp, dt.datetime):
        return stamp if stamp.tzinfo else stamp.replace(tzinfo=dt.timezone.utc)
    try:
        return dt.datetime.strptime(str(stamp)[:19], _STAMP).replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def _instant(stamp) -> dt.datetime | None:
    """A time as git or sqlite writes it, with or without an offset, as aware UTC."""
    if not stamp:
        return None
    if isinstance(stamp, dt.datetime):
        return _when(stamp)
    text = str(stamp).strip().replace("Z", "+00:00")
    try:
        got = dt.datetime.fromisoformat(text)
    except ValueError:
        return _when(text)
    return (got if got.tzinfo else got.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def after_business_day(stamp) -> bool:
    """Whether the day before the run began was a weekday (the run began Tuesday to
    Saturday, UTC)."""
    when = _when(stamp)
    return when is not None and (when.date() - dt.timedelta(days=1)).weekday() < 5


def _by_source(run: dict) -> dict:
    sources = run.get("sources")
    if isinstance(sources, dict):
        return sources
    return {s.get("source"): s for s in sources or [] if isinstance(s, dict)}


def spell(runs: list, source: str, rule: dict | None = None) -> dict | None:
    """The source's unbroken spell of bad runs ending at the newest run, or None.

    ``runs`` is oldest first, each ``{"id", "started_at", "sources"}``. Returns
    ``{"kind", "runs", "since", "since_run", "error"}``: ``kind`` is ``failed`` where any
    run in the spell failed, else ``empty``."""
    rule = rule or {}
    quiet_runs = rule.get("quiet_runs")
    kinds, since, since_run, error = [], None, None, None
    for run in reversed(runs[-LOOK_BACK:]):
        entry = _by_source(run).get(source)
        if entry is None:
            continue
        got = outcome(entry)
        if got == "skipped":
            continue
        if got == "ok":
            break
        if got == "empty":
            if quiet_runs is None:
                break                   # an empty answer is an answer: the source is up
            if rule.get("after_business_day") and not after_business_day(run.get("started_at")):
                continue
        kinds.append(got)
        since, since_run = run.get("started_at"), run.get("id")
        if got == "failed" and error is None:
            error = next((str(e) for e in entry.get("errors") or []
                          if QUIET_MARK not in str(e)), None)
    if not kinds:
        return None
    return {"kind": "failed" if "failed" in kinds else "empty", "runs": len(kinds),
            "since": since, "since_run": since_run, "error": error}


def _past_limit(found: dict, rule: dict) -> bool:
    limit = FAIL_RUNS
    if found["kind"] == "empty":
        limit = rule.get("quiet_runs") or FAIL_RUNS
    elif rule.get("quiet_runs"):
        limit = min(FAIL_RUNS, rule["quiet_runs"])
    return found["runs"] >= limit


def source_checks(runs: list, today: dt.date | None = None, tiers_: dict | None = None,
                  muted_: dict | None = None) -> list[dict]:
    """One check for each source that is in a bad spell, muted, or answering again
    while muted. A source with nothing to say has no check."""
    tiers_ = tiers() if tiers_ is None else tiers_
    if today is None and runs:
        newest = _when(runs[-1].get("started_at"))
        today = newest.date() if newest else None
    muted_ = muted(today) if muted_ is None else muted_
    names = sorted({name for run in runs[-LOOK_BACK:] for name in _by_source(run) if name}
                   | set(muted_))
    out = []
    for name in names:
        rule = tiers_.get(name) or {"tier": "A", "quiet_runs": None,
                                    "after_business_day": False, "why": "in no register"}
        mute = muted_.get(name)
        # A muted source is judged on failures and on empty runs alike: it was muted
        # because it says nothing, whichever way it says it.
        found = spell(runs, name, rule if mute is None else {**rule, "quiet_runs": 1})
        bad = found is not None and (_past_limit(found, rule) or mute is not None)
        check = {"key": f"source:{name}", "source": name, "tier": rule["tier"]}
        if found:
            check.update(kind=found["kind"], runs=found["runs"], since=found["since"],
                         since_run=found["since_run"], error=found["error"])
        if mute is not None and not mute["lapsed"]:
            if bad:
                check.update(state="muted", detail=(
                    f"{found['kind']} on {found['runs']} run"
                    f"{'s' if found['runs'] != 1 else ''}; muted until {mute['until']}: "
                    f"{mute['why']}"))
            else:
                check.update(state="warn", detail=(
                    f"muted until {mute['until']} and it answered on the newest run: "
                    "take the mute out"))
            check["until"] = mute["until"].isoformat()
            out.append(check)
            continue
        if not bad:
            continue
        words = (f"{'erred and fetched nothing' if found['kind'] == 'failed' else 'returned nothing'}"
                 f" on {found['runs']} run{'s' if found['runs'] != 1 else ''} in a row, "
                 f"since run {found['since_run']} ({str(found['since'])[:10]})")
        if found.get("error"):
            words += f": {found['error'][:160]}"
        if mute is not None:            # the mute has lapsed and the source still says nothing
            check.update(state="breach", tier="A", key=f"mute:{name}", detail=(
                f"its mute lapsed on {mute['until']} and it still {words}"))
        else:
            check.update(state="breach" if rule["tier"] == "A" else "warn", detail=words)
        out.append(check)
    return out


# --- ages of the inputs that are a newest row --------------------------------------

def business_days(start: dt.date, end: dt.date) -> int:
    """Weekdays after ``start`` up to and including ``end``."""
    if end <= start:
        return 0
    days = (end - start).days
    weeks, rest = divmod(days, 7)
    extra = sum(1 for i in range(1, rest + 1)
                if (start + dt.timedelta(days=weeks * 7 + i)).weekday() < 5)
    return weeks * 5 + extra


def _date(text) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def _age(key, label, newest, today, limit, unit="business days") -> dict:
    """A check on one newest date against its limit."""
    if newest is None:
        return {"key": key, "tier": "A", "state": "breach", "detail": f"{label}: none on file"}
    age = business_days(newest, today) if unit == "business days" else (today - newest).days
    return {"key": key, "tier": "A", "state": "ok" if age <= limit else "breach",
            "newest": newest.isoformat(), "age": age, "limit": limit, "unit": unit,
            "detail": f"{label} is of {newest}, {age} {unit} old (limit {limit})"}


def book_checks(conn, today: dt.date | None = None) -> list[dict]:
    """The ages a book can answer for by itself: prices, exchange rates, rates and the
    lists behind loss of exclusivity. Reads; never writes."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    out = []
    rows = conn.execute(
        "SELECT c.ticker, MAX(p.as_of) FROM companies c LEFT JOIN prices p"
        " ON p.company_id = c.id AND p.interval = '1d' GROUP BY c.ticker").fetchall()
    closes = {r[0]: _date(r[1]) for r in rows}
    newest = max((d for d in closes.values() if d), default=None)
    check = _age("prices", "the newest close", newest, today, PRICE_DAYS)
    behind = sorted(t for t, d in closes.items() if newest and (d is None or d < newest))
    if behind:
        check["state"] = "breach"
        check["behind"] = behind
        check["detail"] += (f"; {len(behind)} of {len(closes)} companies have no close for "
                            f"that day: {', '.join(behind[:8])}")
    out.append(check)
    fx = conn.execute("SELECT MAX(as_of) FROM fx_rates").fetchone()
    out.append(_age("fx", "the newest exchange rate", _date(fx[0] if fx else None), today,
                    FX_DAYS))
    for series, as_of in conn.execute(
            "SELECT series, MAX(as_of) FROM market_rates GROUP BY series ORDER BY series"):
        if series.startswith(MONTHLY_PREFIX):
            out.append(_age(f"rates:{series}", series, _date(as_of), today,
                            RATE_MONTHLY_DAYS, "days"))
        else:
            out.append(_age(f"rates:{series}", series, _date(as_of), today, RATE_DAYS))
    for (source, entity), limit in LIST_DAYS.items():
        row = conn.execute(
            "SELECT MAX(captured_at) FROM snapshots WHERE source = ? AND entity_key = ?"
            " AND json_extract(payload, '$.fetch_kind') = 'live'", (source, entity)).fetchone()
        out.append(_age(f"list:{source}", f"the last read of {source} ({entity})",
                        _date(row[0] if row else None), today, limit, "days"))
    return out


def travel_check(mac_at, now: dt.datetime | None = None) -> dict | None:
    """The age of the Mac's travelled decisions as the scheduled run found them.
    ``mac_at`` is when the ``mac-edits`` branch was last written; None where the run
    did not look, which is no check and not a fault."""
    when = _instant(mac_at)
    if when is None:
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    hours = (now - when).total_seconds() / 3600
    ok = hours <= TRAVEL_HOURS
    return {"key": "travel", "tier": "A", "state": "ok" if ok else "breach",
            "newest": when.strftime(_STAMP), "age": round(hours, 1), "limit": TRAVEL_HOURS,
            "unit": "hours",
            "detail": (f"the Mac's decisions last travelled {hours:.0f} hours ago"
                       + ("" if ok else f" (limit {TRAVEL_HOURS}): this run decided the"
                          " news itself wherever the Mac had not"))}


# --- the balance sheets (FR-2, from S2's register_renewal) --------------------------

def sheet_checks(registers: dict | None) -> list[dict]:
    """The companies valued on a balance sheet a filed report has overtaken, from
    ``register_renewal.health``'s ``stale_sheets`` (S2). On 26 Dec ten companies, 34% of
    the book's equity, were valued on sheets six or nine months old, and nothing checked
    (accuracy swarm FR-2). No check where the register gives no list: a build before it."""
    if not isinstance(registers, dict) or "stale_sheets" not in registers:
        return []
    stale = sorted(registers.get("stale_sheets") or [])
    out = [{"key": "balance_sheet", "tier": "A", "state": "breach" if stale else "ok",
            "count": len(stale), "companies": stale,
            "detail": (f"{len(stale)} compan{'y is' if len(stale) == 1 else 'ies are'} valued on a"
                       f" balance sheet a filed report has overtaken: {', '.join(stale)}"
                       " (python backend/register_renewal.py lists the filings to read)"
                       if stale else "every company is valued on its newest balance sheet")}]
    # A debt line more than 100 days older than the cash it is netted against: the bridge
    # nets debt from an older report than the cash (S2, register_renewal.stale_debt).
    if "stale_debt" in registers:
        debt = sorted(registers.get("stale_debt") or [])
        out.append({"key": "debt", "tier": "A", "state": "breach" if debt else "ok",
                    "count": len(debt), "companies": debt,
                    "detail": (f"{len(debt)} compan{'y nets' if len(debt) == 1 else 'ies net'} debt"
                               " from a report more than 100 days older than the cash: "
                               + ", ".join(debt) if debt
                               else "every company's debt is as new as its cash")})
    return out


# --- the product quarters (FR-1, from S3's asset_revenue) ---------------------------

def quarter_checks(rows: list | None) -> list[dict]:
    """The companies whose newest product quarter is older than the quarter of a results
    report they filed more than ten days ago, from ``asset_revenue.quarters_behind`` (S3,
    #100). On 26 Dec only 185 of 395 selling products reached Q3 2026 and twenty
    companies had none there, with each one's Q3 release in the book (FR-1). A breach
    names the companies with no product at that quarter; those with only some products
    behind are counted in the detail. No check where the run could not work it out."""
    if rows is None:
        return []
    whole = sorted(r["ticker"] for r in rows if r.get("company_behind"))
    part = sorted(r["ticker"] for r in rows if not r.get("company_behind"))
    detail = (f"{len(whole)} compan{'y has' if len(whole) == 1 else 'ies have'} no product at the"
              f" quarter their filed results cover: {', '.join(whole)}" if whole
              else "every company has a product at the quarter its filed results cover")
    if part:
        detail += f"; {len(part)} more have some products behind it"
    return [{"key": "product_quarters", "tier": "A", "state": "breach" if whole else "ok",
             "count": len(whole), "companies": whole, "partly": part, "detail": detail}]


# --- the document ------------------------------------------------------------------

def runs_from(conn, limit: int = LOOK_BACK) -> list:
    """The book's last whole-universe runs, oldest first, as ``spell`` reads them."""
    out = []
    for row in conn.execute(
            "SELECT id, started_at, detail FROM refresh_runs WHERE detail IS NOT NULL"
            " ORDER BY id DESC LIMIT ?", (limit * 3,)):
        try:
            detail = json.loads(row[2]) or {}
        except (TypeError, ValueError):
            continue
        if detail.get("scope") != "all" or not detail.get("sources"):
            continue
        out.append({"id": row[0], "started_at": row[1], "sources": detail["sources"]})
        if len(out) >= limit:
            break
    return out[::-1]


def document(runs: list | None = None, conn=None, now: dt.datetime | None = None,
             mac_at=None, extra: list | None = None, tiers_: dict | None = None,
             muted_: dict | None = None, switches: dict | None = None) -> dict:
    """Every check, the ones past their limit, and one line to print.

    ``runs`` are the run records to follow spells through; ``conn`` a book to read ages
    from; ``mac_at`` when the Mac's decisions last travelled; ``extra`` checks worked
    out elsewhere (the balance-sheet and product-quarter checks). Any may be left out."""
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.date()
    switches = alerts() if switches is None else switches
    checks = list(source_checks(runs or [], today, tiers_, muted_))
    if conn is not None:
        checks += book_checks(conn, today)
    travel = travel_check(mac_at, now)
    if travel:
        checks.append(travel)
    checks += list(extra or [])
    for check in checks:
        check["alert"] = {c: alerting(check["key"], switches, c) for c in CHANNELS}
    breaches = [c for c in checks if c["state"] == "breach"]
    display = [c for c in checks if c["state"] == "warn"]
    quiet = [c for c in checks if c["state"] == "muted"]

    def names(found):
        return ", ".join(c["key"][len("source:"):] if c["key"].startswith("source:")
                         else c["key"] for c in found)
    line = ("freshness: " + (f"{len(breaches)} input{'s' if len(breaches) != 1 else ''} past "
                             f"{'their' if len(breaches) != 1 else 'its'} limit: "
                             + names(breaches) if breaches else "every value input is inside"
                             " its limit")
            + (f"; display only: {names(display)}" if display else "")
            + (f"; muted: {names(quiet)}" if quiet else ""))
    return {"as_of": now.strftime(_STAMP), "checks": checks, "line": line,
            "breaches": [c["key"] for c in breaches],
            "alerting": [c["key"] for c in breaches if c["alert"]["github"]],
            "alerting_mac": [c["key"] for c in breaches if c["alert"]["mac"]]}


def report(doc: dict) -> list[str]:
    """The document as lines for a log: the summary, then each check that is not ok."""
    out = [doc["line"]]
    for check in doc["checks"]:
        if check["state"] == "ok":
            continue
        on = [c for c in CHANNELS if (check.get("alert") or {}).get(c)]
        out.append(f"  {check['state']:6s} {check['key']}: {check.get('detail', '')}"
                   + ("" if check["state"] != "breach"
                      else f" [alert on: {', '.join(on)}]" if on
                      else " [alert not switched on]"))
    return out


# --- on the Mac: the watch loop tells a person -------------------------------------

CHECK_EVERY_S = 3600          # the watch works the document out once an hour
TELL_AGAIN_H = 24             # a breach that lasts is told again once a day
TRAVEL_PUSH_HOURS = 2         # the Mac's own pushes failing this long is a breach (FR-5)
TOLD_FILE = "freshness_told.json"


def note_travel(state: dict, line: str | None, now: float) -> None:
    """Keep what the watch's travel push said (``one_writer.maybe_push``): when it last
    pushed, and since when it has failed without a push in between."""
    if not line:
        return
    if line.startswith("travel: pushed"):
        state.pop("travel_failing_since", None)
        state.pop("travel_error", None)
        state["travel_pushed_at"] = now
    elif line.startswith("travel: not pushed"):
        state.setdefault("travel_failing_since", now)
        state["travel_error"] = line[len("travel: not pushed: "):][:200]


def push_check(state: dict, now: float) -> dict | None:
    """The Mac's travel push as the watch saw it: a breach once it has failed for
    TRAVEL_PUSH_HOURS with no push in between. None where it has not failed."""
    since = state.get("travel_failing_since")
    if since is None:
        return None
    hours = (now - since) / 3600
    ok = hours < TRAVEL_PUSH_HOURS
    return {"key": "travel_push", "tier": "A", "state": "ok" if ok else "breach",
            "age": round(hours, 1), "limit": TRAVEL_PUSH_HOURS, "unit": "hours",
            "detail": (f"the Mac's decisions have not travelled for {hours:.1f} hours: "
                       f"{state.get('travel_error') or 'the push failed'}")}


def _told(path: pathlib.Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def due(told: dict, doc: dict, now: dt.datetime) -> list[dict]:
    """The alerting breaches to tell now: new since the last time each was told, or told
    TELL_AGAIN_H ago. A check that has cleared is forgotten, so it is told at once if it
    comes back. ``told`` ({key: when}) is updated in place."""
    alerting = {c["key"]: c for c in doc["checks"]
                if c["state"] == "breach" and (c.get("alert") or {}).get("mac")}
    for key in [k for k in told if k not in alerting]:
        del told[key]
    out = []
    for key, check in alerting.items():
        last = _when(told.get(key))
        if last is None or (now - last).total_seconds() >= TELL_AGAIN_H * 3600:
            told[key] = now.strftime(_STAMP)
            out.append(check)
    return out


BOOK_DIR = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "book"
BOOK_HOURS = 26               # a book published every morning; past this, none has been taken


def sync_checks(now: dt.datetime, book_dir: pathlib.Path | None = None) -> list[dict]:
    """The Mac's book against the published one (FR-4): held for its code, or older than
    BOOK_HOURS. Read from the sync's own files; nothing where it has never synced."""
    folder = pathlib.Path(book_dir or BOOK_DIR)
    out = []
    try:
        held = json.loads((folder / "sync_held.json").read_text())
    except (OSError, ValueError):
        held = None
    if held:
        out.append({"key": "sync", "tier": "A", "state": "breach",
                    "detail": (f"the book published {held.get('asset_updated_at')} is held: "
                               f"{held.get('why')}. Fast-forward the live checkout first")})
        return out
    try:
        state = json.loads((folder / "sync.json").read_text())
    except (OSError, ValueError):
        return out
    published = _instant(state.get("asset_updated_at"))
    if published is None:
        return out
    hours = (now - published).total_seconds() / 3600
    ok = hours <= BOOK_HOURS
    out.append({"key": "sync", "tier": "A", "state": "ok" if ok else "breach",
                "newest": published.strftime(_STAMP), "age": round(hours, 1),
                "limit": BOOK_HOURS, "unit": "hours",
                "detail": (f"this Mac's book was published {hours:.0f} hours ago"
                           + ("" if ok else f" (limit {BOOK_HOURS}): no newer book has been"
                              " taken"))})
    return out


def watch_tick(state: dict, db_path=None, now: float | None = None, send=None,
               log_dir: pathlib.Path | None = None,
               book_dir: pathlib.Path | None = None) -> list[str]:
    """Once an hour from the watch loop: the document for this Mac's book, a
    notification for each alerting breach that is due (``due``), and a line for the
    log when the set of breaches changes. Lines for the log; never raises."""
    import time
    now = time.time() if now is None else now
    if "freshness_at" not in state:
        state["freshness_at"] = now     # the first look is an hour after the watch starts
        return []
    if now - state["freshness_at"] < CHECK_EVERY_S:
        return []
    state["freshness_at"] = now
    import db
    if send is None:
        import notify
        send = notify.send
    if log_dir is None:
        import watch_files
        log_dir = watch_files.LOG_DIR
    at = dt.datetime.fromtimestamp(now, dt.timezone.utc)
    conn = db.get_connection(db_path)
    try:
        extra = [c for c in [push_check(state, now)] if c] + sync_checks(at, book_dir)
        doc = document(runs_from(conn), conn, now=at, extra=extra)
    finally:
        conn.close()
    lines = []
    breaches = sorted(doc["breaches"])
    if breaches != state.get("freshness_breaches"):
        state["freshness_breaches"] = breaches
        lines.append(doc["line"])
    path = pathlib.Path(log_dir) / TOLD_FILE
    told = _told(path)
    tell = due(told, doc, at)
    for check in tell:
        send("Novatalis Lens: an input is past its limit",
             f"{check['key']}: {check.get('detail', '')}")
        lines.append(f"freshness: told {check['key']}")
    try:
        path.write_text(json.dumps(told, indent=1))
    except OSError:
        pass
    return lines


def main(argv: list) -> int:
    """``freshness.py check [DB]``: print the document for a book and its runs. Exits 1
    where a check whose GitHub alert is switched on is past its limit, so a workflow step
    can turn red; ``--strict`` exits 1 on any breach, switched on or not."""
    import db
    if not argv or argv[0] != "check":
        print("usage: freshness.py check [DB] [--strict] [--json] [--mac-at STAMP]")
        return 64
    rest = [a for a in argv[1:] if not a.startswith("--")]
    mac_at = None
    if "--mac-at" in argv:
        mac_at = argv[argv.index("--mac-at") + 1]
        rest = [a for a in rest if a != mac_at]
    path = rest[0] if rest else None
    conn = db.get_connection(path)
    try:
        runs = runs_from(conn)
        # Ages are taken as of the newest run's start, as that run took them itself, so
        # this says what the run said however much later it is asked.
        doc = document(runs, conn, now=_when(runs[-1]["started_at"]) if runs else None,
                       mac_at=mac_at)
    finally:
        conn.close()
    if "--json" in argv:
        print(json.dumps(doc, indent=1, default=str))
    else:
        stamp = dt.datetime.now(dt.timezone.utc).strftime(_STAMP)
        for line in report(doc):
            print(f"{stamp} UTC  {line}", flush=True)
    failing = doc["breaches"] if "--strict" in argv else doc["alerting"]
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
