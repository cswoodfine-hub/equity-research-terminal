"""Where the book's trials are run, kept current from ClinicalTrials.gov.

The Footprint tab's registers (``footprint/trial_sites.csv``) hold every trial's sites as the
last load of all of them left them. A load is forty requests and a pull request. On a working day
52 to 192 of the book's 3,785 trials change at the registry (August to December 2026), so this
asks for those and for any trial new to the book, fifty at a time, and keeps what it reads in the
book beside the registers (migration 202612291900).

* **The guard is the registry's own date.** The trials fetcher has just stored when each record
  was last posted. A trial is asked for where the book has never read its sites, or where its
  record has been posted again since. On a day when none has, nothing is asked, forced or not.
* **A row is a change in the sites.** Most new versions of a record leave them as they were, and
  then the row on file takes the later date and nothing else.
* **Towns are placed as the registers place them** (``footprint_registry``): the points the
  registry gets wrong are put right, and a town with no point goes by its name.
* **Asked for: a site's state, town, postcode, country and point.** Never the hospital, an
  investigator or a contact.

A country ``footprint_places`` has no code for leaves its trial out and is named in the notes.
Display only: no value reads these tables.
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.parse
import urllib.request

import contact
import ctgov
import db
import footprint_registry as registry
from fetchers.base import BaseFetcher, RefreshResult

SOURCE = "trial_sites"
ENTITY_KEY = "ctgov"
TTL_SECONDS = 24 * 60 * 60

FIELDS = ("NCTId", "OverallStatus", "LastUpdatePostDate", "LocationStatus", "LocationCity",
          "LocationState", "LocationZip", "LocationCountry", "LocationGeoPoint")
AT_ONCE = 50                                # trials a request
BUDGET_S = 300                              # a slow registry is left for the next run
GONE = 5                                    # so few unanswered is a record taken down, not a fault
STOPPED = ("Terminated", "Withdrawn")       # the page leaves these out (footprint_trials)

_USER_AGENT = contact.product_agent()
_TIMEOUT_S = 60
_PAUSE_S = 0.2


def ask(trials: list) -> list:
    """The registry's studies for these registry numbers, sites and all."""
    studies, token = [], None
    while len(studies) < len(trials):
        query = {"filter.ids": ",".join(trials), "fields": "|".join(FIELDS), "pageSize": AT_ONCE}
        if token:
            query["pageToken"] = token
        request = urllib.request.Request(f"{ctgov.STUDIES_URL}?{urllib.parse.urlencode(query)}",
                                         headers={"User-Agent": _USER_AGENT})
        with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as answer:
            page = json.loads(answer.read().decode("utf-8"))
        studies += [s for s in page.get("studies") or [] if _number(s) in trials]
        token = page.get("nextPageToken")
        time.sleep(_PAUSE_S)
        if not token:
            break
    return studies


def wanted(conn, held: dict) -> list:
    """The book's trials to ask for: those never read, then those whose record has been posted
    again since, the longest waiting first. ``held`` is each trial's latest row."""
    marks = ",".join("?" * len(STOPPED))
    never, moved = [], []
    for nct_id, posted in conn.execute(
            "SELECT nct_id, MAX(COALESCE(last_update_posted, '')) FROM trials"
            f" WHERE COALESCE(overall_status, '') NOT IN ({marks}) GROUP BY nct_id", STOPPED):
        if nct_id not in held:
            never.append(nct_id)
        elif posted > held[nct_id]["updated"]:
            moved.append((posted, nct_id))
    return sorted(never) + [nct_id for _, nct_id in sorted(moved)]


class TrialSitesFetcher(BaseFetcher):
    source = SOURCE
    ttl_seconds = TTL_SECONDS

    def __init__(self, db_path=None, root=None, ask=ask, today: str | None = None):
        super().__init__(db_path)
        self._root = root or registry.ROOT
        self._ask = ask
        self._today = today or dt.datetime.now(dt.timezone.utc).date().isoformat()
        self._notes: list = []
        self._errors: list = []
        self._wanted: list = []

    @property
    def entity_key(self) -> str:
        return ENTITY_KEY

    def _within_ttl(self) -> bool:
        return False            # the registry's own dates are the guard, and hold under force

    # --- what is on file ----------------------------------------------------------------------
    def _file(self, name: str) -> list:
        return registry.rows(self._root / name)

    def _on_file(self, conn) -> tuple:
        """(towns, each trial's latest row), from the registers and the book together."""
        places = self._file(registry.PLACES)
        towns, since = registry.from_book(conn, places)
        return places + towns, registry.newest(self._file(registry.SITES) + since)

    # --- the contract -------------------------------------------------------------------------
    def fetch(self) -> list:
        conn = db.get_connection(self.db_path)
        try:
            self._wanted = wanted(conn, self._on_file(conn)[1])
        finally:
            conn.close()
        studies, began = [], time.monotonic()
        for start in range(0, len(self._wanted), AT_ONCE):
            left = len(self._wanted) - start
            if time.monotonic() - began > BUDGET_S:
                self._notes.append(f"{SOURCE}: {left} trials left for the next run after"
                                   f" {BUDGET_S} seconds")
                break
            try:
                studies += self._ask(self._wanted[start:start + AT_ONCE])
            except Exception as exc:
                if not studies:
                    raise
                self._errors.append(f"{SOURCE}: {left} trials not read: {exc}")
                break
        else:
            answered = {_number(s) for s in studies}
            gone = [n for n in self._wanted if n not in answered]
            if gone:
                self._notes.append(f"{SOURCE}: the registry returned nothing for"
                                   f" {', '.join(gone[:5])}{' and others' if gone[5:] else ''}")
        return studies

    def normalise(self, raw: list) -> list:
        """One row a site. A trial with a country the page has no code for is left out whole."""
        sites = [site for study in raw for site in registry.sites_of(study, self._today)]
        unknown = registry.unknown_countries(sites)
        for name, trials in sorted(unknown.items()):
            self._notes.append(f"{SOURCE}: no code for {name}, so {', '.join(sorted(trials))}"
                               " kept its last reading")
        left = set().union(*unknown.values()) if unknown else set()
        return [s for s in sites if s["nct_id"] not in left]

    def snapshot(self, rows: list) -> None:
        if not self._wanted:
            self._snapshot_cache()
            return
        self._write_snapshot({"asked": len(self._wanted),
                              "read": len({r["nct_id"] for r in rows}), "fetch_kind": "live"})

    def _snapshot_cache(self) -> None:
        self._write_snapshot({"asked": 0, "read": 0, "fetch_kind": "cache"})

    def _write_snapshot(self, payload: dict) -> None:
        conn = db.get_connection(self.db_path)
        try:
            conn.execute("INSERT INTO snapshots (source, entity_type, entity_key, payload,"
                         " refresh_run_id) VALUES (?, 'feed', ?, ?, ?)",
                         (self.source, ENTITY_KEY, json.dumps(payload), self.refresh_run_id))
            conn.commit()
        finally:
            conn.close()

    def upsert(self, rows: list) -> RefreshResult:
        if not self._wanted:
            return RefreshResult(SOURCE, 0, notes=[f"{SOURCE}: no record has changed, so nothing"
                                                   " was asked"], skipped_ttl=True)
        conn = db.get_connection(self.db_path)
        try:
            places, held = self._on_file(conn)
            book = registry.Places(places, self._file(registry.NAMES), registry.next_own(conn))
            read = registry.counted(rows, book, self._file(registry.WRONG))
            out = []
            for row in read:
                was = held.get(row["nct_id"])
                # The same sites under a later date: the row on file takes the date.
                out.append({**was, "updated": row["updated"]} if registry.same_list(was, row)
                           else row)
            changed = sum(1 for old, new in zip(read, out) if old is new)
            registry.keep(conn, book.rows[len(places):], out)
            conn.commit()
        finally:
            conn.close()
        if read:
            new = [f"{r['city']} ({r['country']})" for r in book.rows[len(places):] if r["lat"]]
            told = f" ({', '.join(new[:5])}{' and others' if new[5:] else ''})" if new else ""
            self._notes.append(f"{SOURCE}: {len(read)} trials read, {changed} new or with other"
                               f" sites, {len(new)} new towns{told}")
        elif len(self._wanted) > GONE and not self._errors:
            self._errors.append(f"{SOURCE}: the registry returned none of the {len(self._wanted)}"
                                " trials asked for")
        return RefreshResult(SOURCE, len(read), self._errors, notes=self._notes,
                             skipped_ttl=not read and not self._errors)


def _number(study: dict) -> str:
    return ((study.get("protocolSection") or {}).get("identificationModule") or {}).get("nctId")
