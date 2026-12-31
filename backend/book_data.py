"""Book and data: where each number comes from and whether the book reconciles, in one page.

The book runs its checks in many places. Which companies reach a value is in the call
log; which assets build is in each verdict; why a catalyst is unpriced is in the stakes;
revenue carried at nothing is in the sum of the parts; a run's erred and quiet sources are
in its detail; prices that were not closes are in ``price_record``; a book that has parted
from the committed record is in ``history``. Each was a page or a module away, so the
state of the book had no answer short of opening all of them.

This reads them and puts them in two shapes:

- **Sources, in lineage order.** What the last full refresh read from each family of
  sources, when, how often each normally refreshes, and which erred or went quiet.
- **Tiles.** Each check as a count over its whole, the list behind it, and a state: a
  tile that is not complete says so. A tile whose reads are not computed yet says that
  rather than counting nothing as none.

It values nothing. Company reads come from the response cache (``cached_json``), which the
API keeps warm, so the page never revalues seventy-five companies to draw itself.
"""

from __future__ import annotations

import json
from pathlib import Path

import db
import history
import price_record

# Families of sources, in the order the book is built from them, with how often each is
# normally refreshed (CLAUDE.md, "Freshness is per source"). A source the refresh names
# that is in no family is shown under "Other sources" rather than dropped.
LINEAGE = (
    {"key": "markets", "label": "Prices and markets",
     "from": "Yahoo, the ECB, FRED, Nasdaq", "cadence": "every run; live prices by the minute",
     "sources": ("prices", "prices_intraday", "prices_5m", "prices_60m", "benchmark", "fx",
                 "fred", "consensus_nasdaq", "earnings_nasdaq", "consensus_fmp")},
    {"key": "filings", "label": "Filings and financials",
     "from": "SEC EDGAR, ESEF, company workbooks", "cadence": "daily; the watch looks hourly",
     "sources": ("financials", "financials_esef", "financials_ir", "filings", "filing_text",
                 "product_revenue")},
    {"key": "trials", "label": "Trials", "from": "ClinicalTrials.gov", "cadence": "daily",
     "sources": ("trials", "trials_completed", "trial_results", "trial_sites")},
    {"key": "regulators", "label": "Regulators",
     "from": "openFDA, DailyMed, the EMA, the PMDA, the Federal Register", "cadence": "daily",
     "sources": ("approvals", "labels", "ndc_marketing", "pharmacology", "eu_medicines",
                 "jp_approvals", "adcomm", "regulatory_news", "brand_lookup")},
    {"key": "exclusivity", "label": "Exclusivity and patents",
     "from": "the Orange Book, the Purple Book, the USPTO", "cadence": "weekly",
     "sources": ("exclusivities", "paragraph_iv", "pte", "ob_use_codes")},
    {"key": "news", "label": "News, deals and policy",
     "from": "press feeds, Google News, the Federal Register, the daily pulse",
     "cadence": "daily; press feeds hourly",
     "sources": ("press_ir", "press_page", "deals_news", "policy", "pulse", "news")},
    {"key": "payers", "label": "Payers", "from": "CMS, Medicaid, RxNav",
     "cadence": "on each new release",
     "sources": ("rxnav_codes", "partd_prescribers", "partd_formulary", "medicaid_sdud",
                 "demand", "cms_mfp")},
    {"key": "holders", "label": "Holders and insiders", "from": "Form 4 and Form 13F",
     "cadence": "daily, capped; 13F quarterly",
     "sources": ("insiders", "holders_13f", "short_interest")},
)

VERDICT_PATH = "/companies/{t}/forecast-verdict"
STAKES_PATH = "/companies/{t}/catalysts/stakes"


def _last_full_run(conn) -> dict | None:
    """The latest refresh of the whole universe that read any source."""
    for row in conn.execute(
            "SELECT id, started_at, finished_at, status, detail FROM refresh_runs"
            " ORDER BY id DESC LIMIT 60"):
        try:
            detail = json.loads(row["detail"] or "{}")
        except ValueError:
            continue
        if detail.get("scope") == "all" and detail.get("sources"):
            return {"id": row["id"], "started_at": row["started_at"],
                    "finished_at": row["finished_at"], "status": row["status"],
                    "detail": detail}
    return None


def sources(conn) -> dict:
    """{run, families}: each family's sources as the last full run read them."""
    run = _last_full_run(conn)
    if run is None:
        return {"run": None, "families": [], "reason": "no full refresh is on file"}
    detail = run["detail"]
    quiet = {q.get("source"): q for q in detail.get("went_quiet") or []}
    by_name = {s.get("source"): s for s in detail.get("sources") or []}
    placed = set()
    families = []
    for family in LINEAGE + ({"key": "other", "label": "Other sources", "from": None,
                              "cadence": None, "sources": None},):
        names = family["sources"]
        if names is None:
            names = tuple(n for n in by_name if n not in placed)
        rows = []
        for name in names:
            got = by_name.get(name)
            if got is None:
                continue
            placed.add(name)
            errors = len(got.get("errors") or [])
            fetched = int(got.get("rows_fetched") or 0)
            state = ("quiet" if name in quiet
                     else "failed" if errors and not fetched
                     else "erred" if errors
                     else "skipped" if got.get("skipped_ttl")
                     else "ok")
            rows.append({"source": name, "rows": fetched, "errors": errors,
                         "state": state, "error": (got.get("errors") or [None])[0],
                         "quiet_runs": (quiet.get(name) or {}).get("quiet_runs")})
        if not rows:
            continue
        bad = [r for r in rows if r["state"] in ("failed", "quiet", "erred")]
        families.append({
            "key": family["key"], "label": family["label"], "from": family["from"],
            "cadence": family["cadence"], "sources": rows,
            "rows": sum(r["rows"] for r in rows),
            "state": ("bad" if bad and len(bad) == len(rows)
                      else "warn" if bad else "ok"),
            "not_ok": [r["source"] for r in bad]})
    return {"run": {k: run[k] for k in ("id", "started_at", "finished_at", "status")},
            "families": families}


def _tile(key, label, count, whole, *, items=None, unit=None, note=None, missing=0,
          complete=None, value=None) -> dict:
    """One check. ``complete`` overrides count == whole where a tile's good state is
    something else (nothing left, say)."""
    if complete is None:
        complete = whole is not None and count == whole
    # A tile whose company reads are not all computed is pending, whatever it counts so
    # far: a total over part of the book is not the book's total.
    state = "pending" if missing else ("ok" if complete else "warn")
    return {"key": key, "label": label, "count": count, "whole": whole, "value": value,
            "unit": unit, "note": note, "state": state,
            "items": items or [], "not_computed": missing}


OPTIONS_STALE_DAYS = 3           # a weekend and a day: longer and the record has stopped


def _options_tile(conn, today=None) -> dict:
    import datetime as dt

    import implied_record
    today = today or dt.datetime.now(dt.timezone.utc).date()
    try:
        cov = implied_record.coverage(conn, today)
    except Exception as exc:                                      # noqa: BLE001
        return _tile("options", "events ahead with an options figure on file", None, None,
                     note=f"could not be read: {exc}")
    last = implied_record._day(cov.get("last_day"))
    fresh = last is not None and (today - last).days <= OPTIONS_STALE_DAYS
    if last is None:
        note = "nothing recorded yet: the scheduled run needs MARKETDATA_TOKEN"
    else:
        note = (f"last read {cov['last_day']}: {cov['asked']} asked for, "
                f"{cov['figures']} with a figure; {len(cov['never_asked'])} not asked "
                "for yet. Read by turns inside a daily credit budget")
        if not fresh:
            note += f"; no read in {(today - last).days} days"
    return _tile("options", "events ahead with an options figure on file",
                 cov["with_figure"], cov["events"], items=cov["never_asked"], note=note,
                 complete=fresh)


def _ndjson_last(path: Path, field: str):
    """The largest ``field`` in an NDJSON file, reading only its last few lines."""
    try:
        with open(path, "rb") as handle:
            handle.seek(0, 2)
            size = handle.tell()
            handle.seek(max(0, size - 65536))
            lines = handle.read().splitlines()[-200:]
    except OSError:
        return None
    best = None
    for line in lines:
        try:
            value = json.loads(line).get(field)
        except (ValueError, AttributeError):
            continue
        if value and (best is None or str(value) > best):
            best = str(value)
    return best


def tiles(conn, db_path=None, cached=None, history_dir: Path | None = None) -> list:
    """Every check as a tile. ``cached`` reads a company's warm response by path; tests
    pass their own."""
    if cached is None:
        import response_cache
        cached = response_cache.cached_json
    tickers = [r["ticker"] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
    out = []

    # 1. Companies with a fair value, on the last day the call log recorded one.
    day = conn.execute("SELECT MAX(as_of) FROM model_calls").fetchone()[0]
    valued = {r["ticker"] for r in conn.execute(
        "SELECT ticker FROM model_calls WHERE as_of = ? AND fair_value IS NOT NULL",
        (day,))} if day else set()
    verdicts, stakes = {}, {}
    for t in tickers:
        verdicts[t] = cached(VERDICT_PATH.format(t=t))
        stakes[t] = cached(STAKES_PATH.format(t=t))
    no_value = []
    for t in tickers:
        if t in valued:
            continue
        sotp = (verdicts.get(t) or {}).get("sotp") or {}
        why = "; ".join(sotp.get("missing") or []) or (
            "no product is modelled" if verdicts.get(t) and not verdicts[t].get("modelled")
            else "not read yet" if verdicts.get(t) is None else "no value reached")
        no_value.append({"ticker": t, "why": why})
    out.append(_tile("valued", "companies with a fair value", len(valued), len(tickers),
                     items=no_value, note=f"recorded {day}" if day else None))

    # 2. Assets priced: models that build and count, over every model on file.
    priced, models, refused, missing = 0, 0, [], 0
    for t in tickers:
        v = verdicts.get(t)
        if v is None:
            missing += 1
            continue
        for row in v.get("modelled") or []:
            models += 1
            if row.get("counted", True):
                priced += 1
            else:
                refused.append({"ticker": t, "name": row.get("name"),
                                "why": "drawn on a placeholder curve, not counted"})
        for row in v.get("refused") or []:
            models += 1
            refused.append({"ticker": t, "name": row.get("name"),
                            "why": "missing " + ", ".join(row.get("missing") or [])})
    out.append(_tile("assets", "asset models that build and count", priced, models,
                     items=refused, missing=missing))

    # 3. Pending catalysts priced, the rest by the reason published for each.
    p_count, u_rows, s_missing = 0, [], 0
    for t in tickers:
        s = stakes.get(t)
        if s is None:
            s_missing += 1
            continue
        p_count += len(s.get("priced") or [])
        for row in s.get("unpriced") or []:
            u_rows.append({"ticker": t, "name": row.get("asset_name") or row.get("label"),
                           "reason": row.get("reason"), "why": row.get("why")})
    reasons: dict = {}
    for row in u_rows:
        reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1
    out.append(_tile("catalysts", "pending catalysts priced", p_count,
                     p_count + len(u_rows), items=u_rows, missing=s_missing,
                     note=", ".join(f"{n} {r.replace('_', ' ')}" for r, n in
                                    sorted(reasons.items(), key=lambda x: -x[1])[:4])))

    # Phase 3 readouts due inside a year on a valued drug, by what dates them: an agency's
    # day, the company's period, or "no timing given" with the day it was checked. One
    # left on the registry's estimate unchecked is the gap (readout_timing.coverage).
    try:
        import readout_timing
        cov = readout_timing.coverage(conn)
        out.append(_tile("readout_dates", "Phase 3 readouts within a year dated or checked",
                         cov["whole"] - len(cov["neither"]), cov["whole"], items=cov["neither"],
                         note=(f"{cov['company']} company period, {cov['agency']} agency day, "
                               f"{cov['checked']} no timing given")))
    except Exception:                                                # noqa: BLE001
        pass                                    # a book before migration 132

    # 4. Revenue on the books and worth nothing in them.
    lines, total, r_missing = [], 0.0, 0
    for t in tickers:
        v = verdicts.get(t)
        if v is None:
            r_missing += 1
            continue
        for u in ((v.get("sotp") or {}).get("not_valued") or []):
            revenue = u.get("revenue") or 0.0
            total += revenue
            lines.append({"ticker": t, "name": u.get("name"), "revenue_musd": revenue})
    lines.sort(key=lambda r: -(r["revenue_musd"] or 0))
    out.append(_tile("unmodelled", "revenue carried at nothing", None, None,
                     value=total, unit="musd", items=lines, missing=r_missing,
                     complete=total == 0,
                     note=f"{len(lines)} products" if lines else None))

    # 4a. Values resting on the street's own figures: revenue a broker's, an aggregator's
    # or the consensus's figure sets carries more than a quarter of the size of equity,
    # so the company is not rated and is no view of the street (provenance.py, R5).
    resting, judged, p_missing = [], 0, 0
    for t in tickers:
        v = verdicts.get(t)
        if v is None:
            p_missing += 1
            continue
        prov = (v.get("sotp") or {}).get("provenance") or {}
        if prov.get("c_share") is None and not prov.get("gated"):
            continue
        judged += 1
        if prov.get("gated"):
            largest = (prov.get("c_parts") or [{}])[0]
            share = prov.get("c_share")
            resting.append({"ticker": t, "c_share": share,
                            "why": ("more than the whole of its equity" if share is None
                                    or share >= 1 else f"{share:.0%} of its equity's size")
                                   + (f"; largest, {largest.get('name')}"
                                      if largest.get("name") else "")})
    resting.sort(key=lambda r: -(r["c_share"] if r["c_share"] is not None else 99))
    out.append(_tile("rests_on_street", "values resting on the street's own figures",
                     len(resting), judged, items=resting, missing=p_missing,
                     complete=not resting,
                     note="not rated; over a quarter of equity set by broker figures"
                     if resting else None))

    # 4b. Growing lines the ceiling rule holds at 2.5 times their run rate until a
    # sourced ceiling or a population build is entered (forecast.ceiling_rule, R5).
    held, h_missing, lines_read = [], 0, 0
    for t in tickers:
        v = verdicts.get(t)
        if v is None:
            h_missing += 1
            continue
        for row in v.get("modelled") or []:
            rule = row.get("ceiling_rule") or {}
            if not rule:
                continue
            lines_read += 1
            if rule.get("status") == "held":
                held.append({"ticker": t, "name": row.get("name"),
                             "why": (f"{rule.get('ratio') or 0:.1f}x its run rate "
                                     f"({rule.get('run_rate_label')}); held at "
                                     f"{rule.get('held_at') or 0:,.0f}mm")})
    out.append(_tile("ceiling_rule", "growing lines held by the ceiling rule", len(held),
                     lines_read, items=held, missing=h_missing, complete=not held,
                     note="research owed: a sourced ceiling or a population build"
                     if held else None))

    # 4c. This month's random audit: three companies drawn by a hash of the month, never
    # by value or price (random_audit.py, R5; audit LEAD-02 and W5-17).
    out.append(_random_audit_tile())

    # 5. The last full refresh's sources.
    src = sources(conn)
    rows = [r for f in src["families"] for r in f["sources"]]
    bad = [{"source": r["source"], "why": r["state"] + (f": {r['error']}" if r.get("error")
                                                      else "")}
           for r in rows if r["state"] in ("failed", "quiet", "erred")]
    out.append(_tile("sources", "sources read cleanly last run", len(rows) - len(bad),
                     len(rows), items=bad,
                     note=f"run {src['run']['id']}, {src['run']['started_at']} UTC"
                     if src.get("run") else None))

    # 5a. Seed rows left out of the book: files that load nothing and corrections the
    # book keeps (seed_check.py). Amber on one the registers do not list.
    out.append(_seeds_tile(conn))

    # 6. Recorded prices that were not closes: a record kept, not a fault to clear.
    pr = price_record.summary(db_path)
    out.append(_tile("prices", "recorded prices that were not closes", pr.get("rows") or 0,
                     None, complete=True, items=[
                         {"name": kind.replace("_", " "), "count": n}
                         for kind, n in (pr.get("by_kind") or {}).items()],
                     note=(f"{pr.get('sessions')} sessions, {pr.get('first')} to "
                           f"{pr.get('last')}; left as written and scored both ways")
                     if pr.get("rows") else "none on file"))

    # 6a. Broker targets in one share unit (consensus.target_reader).
    out.append(_targets_tile(conn))

    # 6b. The options record: how much of the calendar ahead has a figure on file, and
    # whether the last read is recent. Amber when it has stopped: a token refused or a
    # day's credits gone shows here and not only in a run's log line.
    out.append(_options_tile(conn))

    # 6c. Whether each result the book heard of moved something (results_check.py):
    # results that closed no study, pulse results no company source carried, and press
    # feeds that have gone quiet. Amber while any holds anything.
    try:
        import results_check
        check = results_check.build(conn)
        out.append(_tile("results", "results that closed no study",
                         len(check["unapplied"]), None,
                         items=check["unapplied"], complete=not check["unapplied"],
                         note=f"results read in the last {results_check.RESULT_DAYS} days "
                              "that no catalyst resolution cites"))
        out.append(_tile("leads", "pulse results no company source carried",
                         len(check["unconfirmed"]), None,
                         items=check["unconfirmed"], complete=not check["unconfirmed"],
                         note=f"pulse readouts and decisions of the last "
                              f"{results_check.LEAD_DAYS} days with nothing from the "
                              f"company's own sources within {results_check.CONFIRM_DAYS} days"))
        # A study whose result the company's own 10-Q or 10-K says it announced, still a
        # pending readout (filed_results.py): a lead to the company's release, which
        # closes nothing. AbbVie's AFFIRM and CERVINO sat pending for months this way.
        filed = check.get("filed") or {}
        leads = filed.get("items") or []
        out.append(_tile("filed", "results a 10-Q or 10-K states, readout still pending",
                         len(leads), None, items=leads,
                         complete=not leads and not filed.get("error"),
                         note=(f"could not check: {filed['error']}" if filed.get("error")
                               else "the MD&A of each filer's newest 10-K and the 10-Qs "
                                    "after it; a lead to the company's release, which "
                                    "closes nothing")))
        quiet, in_fact = check["quiet"], check.get("quiet_in_fact") or []
        out.append(_tile("feeds", "companies with a live press feed",
                         check["companies"] - len(quiet), check["companies"],
                         items=quiet + in_fact,
                         note=f"newest release within {results_check.QUIET_DAYS} days"
                              + (f", or quiet in fact on data/quiet_feeds.csv ({len(in_fact)})"
                                 if in_fact else "")))
    except Exception as exc:                                      # noqa: BLE001
        out.append(_tile("results", "results that closed no study", None, None,
                         complete=False, note=f"could not check: {exc}"))

    # 7. The book against the committed record.
    try:
        standing = history.standing(db_path, history_dir)
    except Exception as exc:                                      # noqa: BLE001
        standing = {"error": str(exc)}
    parted = standing.get("parted") or {}
    items = [{"name": table, "why": ", ".join(
        f"{got[k]:,} {k}" for k in ("different", "renumbered", "missing") if got.get(k))}
        for table, got in parted.items()]
    note = ("another book from the committed record" if standing.get("another_book")
            else None)
    if standing.get("runs_behind"):
        note = ((note + "; ") if note else "") + (
            f"{standing['runs_behind']} runs in the record are not in the book")
    if standing.get("error"):
        note = "could not compare: " + standing["error"]
    whole = len(history.HISTORY_TABLES)
    out.append(_tile("record", "history tables in step with the record",
                     whole - len(parted), whole, items=items, note=note,
                     complete=not parted and not standing.get("runs_behind")
                     and not standing.get("error")))

    # 8. The call log against the record it syncs from.
    in_dir = Path(history_dir) if history_dir else history.DEFAULT_DIR
    calls = []
    for table in ("model_calls", "gate_calls"):
        book = conn.execute(f"SELECT MAX(as_of) FROM {table}").fetchone()[0]
        record = _ndjson_last(in_dir / f"{table}.ndjson", "as_of")
        calls.append({"name": table, "book": book, "record": record,
                      "why": ("current" if book and record and book >= record
                              else f"the record runs to {record}, the book to {book}")})
    synced = sum(1 for c in calls if c["why"] == "current")
    out.append(_tile("calls", "call tables current with the record", synced, len(calls),
                     items=calls, note=f"book through {calls[0]['book']}"
                     if calls[0]["book"] else None))

    # 9. The fast path and the swap, which until 2026-12-08 failed without a word.
    out.append(_watch_tile())
    out.append(_sync_tile())
    out.append(_latency_tile(conn))
    out.append(_review_tile(conn))
    out.append(_decisions_tile(conn))
    out.append(_held_tile(conn))
    out.append(_silent_tile(conn))
    out.append(_sites_tile(conn))
    return out


def _targets_tile(conn) -> dict:
    """Companies whose newest broker target is in dollars per US-listed share. The feed
    averages targets set for a home share with those set for the US one, and until 2026-12-31
    GSK's mean of the two was shown as it came."""
    import consensus
    read = consensus.target_reader(conn)
    newest = {r["ticker"]: r for r in conn.execute(
        """SELECT c.ticker, e.* FROM consensus_estimates e
             JOIN companies c ON c.id = e.company_id
            WHERE e.metric = 'PriceTarget' ORDER BY e.as_of, e.id""")}
    withheld = [t for t in sorted(newest) if read(t, newest[t]) is None]
    return _tile("targets", "broker targets in one share unit", len(newest) - len(withheld),
                 len(newest), items=[{"ticker": t, "why": consensus.TARGET_WITHHELD}
                                     for t in withheld],
                 note="each target of a company named here belongs in data/target_units.csv"
                 if withheld else None)


def _random_audit_tile(today=None, path=None, universe_path=None) -> dict:
    """This month's random audit and whether each drawn company's audit is done, with any
    earlier one still open (random_audit.py). Reads the register and the universe file only:
    the tile shows no value, price or gap, since the draw is the one list the gap may not
    reach. Amber until every audit of the month and before it is done."""
    import random_audit
    label = "this month's random audits done"
    try:
        got = random_audit.status(today, path=path, universe_path=universe_path)
    except Exception as exc:                                       # noqa: BLE001
        return _tile("random_audit", label, None, None, complete=False,
                     note=f"could not be read: {type(exc).__name__}: {exc}"[:200])
    if not got["started"]:
        return _tile("random_audit", label, None, None, complete=True,
                     note=f"the first draw is {got['first_month']}")
    words = {"open": "open", "not recorded": "drawn, not in the register yet"}
    items = [{"ticker": c["ticker"],
              "why": (f"{c['status']}: {c['findings']}" if c["findings"]
                      else words.get(c["status"], c["status"]))}
             for c in got["companies"]]
    items += [{"ticker": e["ticker"], "why": f"{e['month']} draw, still open"}
              for e in got["earlier_open"]]
    if got["recorded"]:
        note = (f"{got['month']}, seed {got['seed']}: the smallest SHA-256 of seed:ticker, "
                "drawn without reference to value or price")
    else:
        note = (f"{got['month']} is not in the register: "
                "python backend/random_audit.py draw")
    if got["earlier_open"]:
        note += f"; {len(got['earlier_open'])} from earlier months still open"
    return _tile("random_audit", label, got["done"], got["whole"], items=items, note=note,
                 complete=(got["recorded"] and got["done"] == got["whole"]
                           and not got["earlier_open"]))


def _seeds_tile(conn) -> dict:
    """The last full refresh's seed files that load nothing and corrections withheld,
    against their registers (``seed_check``). Known ones are listed; a new one is amber.
    Until 2026-12-27 the refresh kept only the count it wrote, and ten files (236 rows)
    and seven corrections were left out of the book with nothing to say so."""
    run = _last_full_run(conn)
    seeds = (((run or {}).get("detail") or {}).get("health") or {}).get("seeds")
    if not seeds:
        return _tile("seeds", "seed rows left out of the book, none new", None, None,
                     note="no refresh since seeds were checked")
    new_files, new_rows = seeds.get("new_orphans") or [], seeds.get("new_withheld") or []
    items = ([{"file": f, "why": "loads nothing", "new": f in new_files}
              for f in seeds.get("orphans") or []]
             + [{"row": f"{w.get('ticker')} {w.get('asset')} {w.get('key')}"
                        + (f" {w.get('year')}" if w.get("year") else ""),
                 "why": f"withheld: the file says {w.get('file')}, the book keeps {w.get('book')}",
                 "new": False} for w in seeds.get("withheld") or []])
    new = len(new_files) + len(new_rows)
    files, rows = len(seeds.get("orphans") or []), len(seeds.get("withheld") or [])
    note = (f"run {run['id']}: {files} file{'s' if files != 1 else ''} "
            f"({seeds.get('orphan_rows') or 0} rows) load{'s' if files == 1 else ''} nothing, "
            f"{rows} correction{'s' if rows != 1 else ''} withheld"
            + (f"; new: {', '.join(new_files + new_rows)}" if new else "; all listed in the"
               " registers (data/unloaded_seed_files.txt, data/withheld_seed_rows.csv)"))
    return _tile("seeds", "seed rows left out of the book, none new", new, None, items=items,
                 note=note, complete=not new, value=len(items))


def _decisions_tile(conn) -> dict:
    """Regulators' decisions on unlaunched drugs whose odds have not moved since
    (asset_rules.stale_decisions; R7, the audit's W5-04). Relutrigine held the filing's
    odds for three days after its letter of 2026-12-16 and no view said so."""
    import asset_rules
    try:
        stale = asset_rules.stale_decisions(conn)
    except Exception as exc:                                       # noqa: BLE001
        return _tile("decisions", "decisions reached the odds", 0, 1,
                     note=f"could not be read: {type(exc).__name__}: {exc}"[:200])
    note = (f"{len(stale)} decision(s) older than a day still at the odds before them"
            if stale else "every decision since 2026-12-08 has reached the odds")
    return _tile("decisions", "decisions reached the odds", 0 if stale else 1, 1,
                 items=[{"name": f"{r['ticker']} {r['name']}", "why": r["why"]}
                        for r in stale], note=note, complete=not stale)


HELD_DAYS = 2            # a hold older than this has waited too long for its answer


def _held_tile(conn, today=None) -> dict:
    """How long the results held for a person have waited (catalyst_outcomes.held_queue;
    audit OG-4). A hold is the reader finding a result and leaving the tie to a person,
    so it is only as good as the day somebody answers it: tulisokibart's own study sat in
    the queue for twelve days beside seventeen correct holds, and no view gave an age."""
    import catalyst_outcomes
    try:
        queue = catalyst_outcomes.held_queue(conn, today)
    except Exception as exc:                                       # noqa: BLE001
        return _tile("held_results", "held results answered", 0, 1,
                     note=f"could not be read: {type(exc).__name__}: {exc}"[:200])
    if not queue:
        return _tile("held_results", "held results answered", 1, 1,
                     note="no result is held for a person")
    ages = sorted(r["age_days"] for r in queue)
    late = [r for r in queue if r["age_days"] > HELD_DAYS]
    median = ages[len(ages) // 2] if len(ages) % 2 else (
        ages[len(ages) // 2 - 1] + ages[len(ages) // 2]) / 2
    note = (f"{len(queue)} result(s) held for a person; the oldest has waited {ages[-1]} "
            f"day(s), the median {median:g}; {len(late)} for more than {HELD_DAYS} days")
    return _tile("held_results", "held results answered", len(queue) - len(late), len(queue),
                 value=ages[-1], unit="days",
                 items=[{"name": f"{r['ticker']} {r['name'] or ''}".strip(),
                         "why": (f"held {r['held_at']}, {r['age_days']} day(s): "
                                 f"{r['title']} (catalyst {r['catalyst_id']}); {r['basis']}")}
                        for r in queue], note=note, complete=not late)
def _silent_tile(conn) -> dict:
    """Readout windows that closed with nothing seen on a drug not yet approved, the ones
    at the drug's own gate counted (silent_windows.py; audit FR-8). The calendar reads
    silence as no result and the odds stay where they were; until 2026-12-28 nobody was
    asked. Each item carries the value on the drug's odds and any sentence the company
    has since filed that states a result for the drug."""
    try:
        import silent_windows
        got = silent_windows.build(conn)
    except Exception as exc:                                       # noqa: BLE001
        return _tile("silent_windows", "readout windows closed with nothing seen", None,
                     None, complete=False,
                     note=f"could not be read: {type(exc).__name__}: {exc}"[:200])
    items = got["items"]
    led = sum(1 for i in items if i["leads"])
    note = (f"{len(items)} window(s) on {got['drugs']} unapproved drug(s) closed silently and "
            f"are unanswered; {got['at_gate']} at the drug's own gate; {led} where a filing "
            "since states a result for the drug" if items
            else "no readout window on an unapproved drug has closed unanswered")
    return _tile("silent_windows", "readout windows closed with nothing seen",
                 got["at_gate"], None, complete=not got["at_gate"], note=note,
                 items=[{"name": f"{i['ticker']} {i['name']}", "why": i["why"],
                         "url": (i["leads"][0]["url"] if i["leads"] else None)}
                        for i in sorted(items, key=lambda i: (not (i["at_gate"] and i["pivotal"]),
                                                              -(i["rnpv"] or 0.0)))])


def _sites_tile(conn, root=None, today=None) -> dict:
    """Companies whose site records are as new as their last report, and the outside registers
    due to be read again (footprint_upkeep.py). The Footprint tab's records are read by hand, so
    without this a new report makes them old and nothing says so."""
    import footprint_upkeep
    label = "companies whose site records are current"
    try:
        got = footprint_upkeep.standing(conn, root=root, today=today)
    except Exception as exc:                                       # noqa: BLE001
        return _tile("sites", label, None, None, complete=False,
                     note=f"could not be read: {type(exc).__name__}: {exc}"[:200])
    lists = got["lists"]
    note = (f"{len(lists)} of {got['registers']} outside registers are due to be read again"
            if lists else f"all {got['registers']} outside registers read on time")
    return _tile("sites", label, got["companies"] - len(got["due"]), got["companies"],
                 items=[{"name": r["source"], "why": r["why"]} for r in lists] + got["due"],
                 note=f"{note}; python backend/footprint_upkeep.py says what to read",
                 complete=not got["due"] and not lists)


def _review_tile(conn) -> dict:
    """Automatic closes and steps no person has read yet (review.py)."""
    import review
    items = review.unreviewed(conn)
    rules = review.record(conn)
    demoted = [r for r, v in rules.items() if v.get("demoted")]
    note = (f"{len(items)} automatic write(s) since {review.SINCE} wait for a person"
            if items else "every automatic write has been read")
    if demoted:
        note += "; demoted for reversals: " + ", ".join(demoted)
    return _tile("review", "automatic writes read by a person", 0 if items else 1, 1,
                 items=[{"name": f"{i['ticker']} {i['kind']}", "why": i["what"]}
                        for i in items[:40]], note=note, complete=not items and not demoted)


LATENCY_DAYS = 14
LATENCY_TARGET_H = 1.0          # a filing in the book within the hour of its acceptance


def _latency_tile(conn) -> dict:
    """How long news took to reach the book: the median and 90th percentile of
    acceptance to first sight for filings, over the last two weeks (events.latency).
    Measured from migration 125 on, so it starts empty."""
    import datetime as dt

    import events
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=LATENCY_DAYS)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    got = events.latency(conn, since)
    filing = (got.get("filing") or {}).get("published_to_seen") or {}
    if not filing.get("n"):
        return _tile("latency", "filings in the book within the hour", None, None,
                     note="no filing timed yet: first sight is recorded from 8 December 2026")
    parts = [f"filings: median {filing['median_h']:.1f} h, 90th percentile "
             f"{filing['p90_h']:.1f} h from acceptance to first sight (n={filing['n']})"]
    for kind, stage in (("filing", "seen_to_read"), ("release", "seen_to_read")):
        sp = (got.get(kind) or {}).get(stage) or {}
        if sp.get("n"):
            parts.append(f"{kind}s read a median {sp['median_h']:.1f} h after first sight")
    ok = filing["median_h"] <= LATENCY_TARGET_H
    return _tile("latency", "filings in the book within the hour", int(ok), 1,
                 note="; ".join(parts) + f"; last {LATENCY_DAYS} days", complete=ok)


SYNC_LAST = Path.home() / "Library" / "Application Support" / "NovatalisLens" / "book" / \
    "sync_last.json"


def _watch_tile(status=None) -> dict:
    """Minutes since the watch last finished a pass, from its log. Amber past two
    intervals: a watch that is down looks like a quiet day otherwise, since a quiet pass
    writes nothing to the book."""
    import watch
    got = status if status is not None else watch.status()
    every = got.get("every_minutes") or watch.DEFAULT_MINUTES
    since = got.get("minutes_since_last")
    if since is None:
        return _tile("watch", "watch passes on time", 0, 1, complete=False,
                     note="no pass on record: start it with run.sh, or "
                          "backend/watch.py --loop")
    fresh = since <= 2 * every
    note = (f"last pass {since:.0f} minutes ago, every {every} minutes"
            + ("" if fresh else "; overdue")
            + (f": {got['last_sentence']}" if got.get("last_sentence") else ""))
    return _tile("watch", "watch passes on time", int(fresh), 1, note=note, complete=fresh)


def _sync_tile(path: Path | None = None) -> dict:
    """Whether the Mac's book followed the published one on the last sync, and why not."""
    import json
    try:
        last = json.loads(Path(path or SYNC_LAST).read_text())
    except (OSError, ValueError):
        return _tile("sync", "book synced to the published one", None, None,
                     note="no sync recorded on this machine yet")
    ok = bool(last.get("swapped")) or "already on the book published" in str(last.get("line"))
    note = f"{last.get('kind')} sync at {last.get('at')}: {last.get('line') or 'no line'}"
    return _tile("sync", "book synced to the published one", int(ok), 1, note=note,
                 complete=ok)


def build(db_path=None, cached=None, history_dir: Path | None = None) -> dict:
    """The page: {sources, tiles}. Reads; never writes."""
    conn = db.get_connection(db_path)
    try:
        return {"sources": sources(conn),
                "tiles": tiles(conn, db_path, cached=cached, history_dir=history_dir)}
    finally:
        conn.close()
