"""Completed studies that have reported, for the evidence behind a marketed product.

The pipeline fetch takes active studies only, because a pipeline is what is still
running. That leaves a product's own record out: an analyst opening Verzenio wants the
trials that read out and what they measured, and every one of those is completed and
therefore absent.

This asks the same registry a different question, keeps the answer in its own table so
nothing that counts the pipeline can pick it up, and stores the studies the registry
marks as having results. Sorted newest first and capped per company, so a sponsor with
two thousand finished studies costs a bounded number of requests and the most recent are
always the ones on file.

It also stores the studies that completed in the last RECENT_DAYS with nothing posted
yet. A sponsor posts results about a year after completion, and that year is when the
company announces the result: a study that had left the running list and was not yet on
this one had no place in the book, so ATTAIN-OSA, IDEAL, Tranquillo and the dazodalibep
and enicepatide studies were each announced with nothing for the release to tie to. The
study's own name (its acronym) is kept too, since that is how a release names it.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

import acquired_sponsors
import company_names
import ctgov
import db
import sponsor_attribution
import trial_mapping
from fetchers.base import BaseFetcher, RefreshResult
import contact

SOURCE = "trials_completed"
CTGOV_SOURCE = "clinicaltrials_v2"
TTL_SECONDS = 24 * 60 * 60

STUDIES_URL = ctgov.STUDIES_URL
PAGE_SIZE = 500
MAX_PAGES = 4               # 2000 studies per sponsor, newest first
# How far back a completed study with no results posted is kept, and how many pages of
# them are read: a sponsor's last two years of completions, results or not.
RECENT_DAYS = 730
RECENT_PAGES = 2
_TIMEOUT_S = 60
_POLITE_SLEEP_S = 0.3
_USER_AGENT = contact.product_agent()

FIELDS = "|".join((
    "protocolSection.identificationModule.nctId",
    "protocolSection.identificationModule.briefTitle",
    "protocolSection.identificationModule.acronym",
    "protocolSection.designModule.phases",
    "protocolSection.statusModule.completionDateStruct",
    "protocolSection.statusModule.primaryCompletionDateStruct",
    "protocolSection.designModule.enrollmentInfo",
    "protocolSection.conditionsModule.conditions",
    "protocolSection.armsInterventionsModule.interventions",
    "protocolSection.outcomesModule.primaryOutcomes",
    "protocolSection.sponsorCollaboratorsModule.leadSponsor.name",
))


def parse_studies(payload: dict) -> list[dict]:
    """Registry studies to table rows. Pure, so the parser is testable on a fixture."""
    rows = []
    for study in payload.get("studies") or []:
        section = study.get("protocolSection") or {}
        ident = section.get("identificationModule") or {}
        nct_id = ident.get("nctId")
        if not nct_id:
            continue
        design = section.get("designModule") or {}
        outcomes = (section.get("outcomesModule") or {}).get("primaryOutcomes") or []
        interventions = [
            i.get("name") for i in
            (section.get("armsInterventionsModule") or {}).get("interventions") or []
            if i.get("name")]
        rows.append({
            "nct_id": nct_id,
            "title": ident.get("briefTitle"),
            "acronym": (ident.get("acronym") or "").strip() or None,
            "phase": _phase(design.get("phases")),
            "conditions": json.dumps(
                (section.get("conditionsModule") or {}).get("conditions") or []),
            "completion_date": ((section.get("statusModule") or {})
                                .get("completionDateStruct") or {}).get("date"),
            "primary_completion_date": ((section.get("statusModule") or {})
                                        .get("primaryCompletionDateStruct") or {}).get("date"),
            "enrollment": (design.get("enrollmentInfo") or {}).get("count"),
            # The measure as the registry words it. The result itself is a separate,
            # much larger document; the endpoint is what says whether a readout is
            # worth opening, and the link goes to the rest.
            "primary_outcome": outcomes[0].get("measure") if outcomes else None,
            "interventions": interventions,
            "lead_sponsor": _lead_sponsor(study),
        })
    return rows


def _completed_on(study: dict) -> str | None:
    """The completion date the registry states for a study, or None."""
    return (((study.get("protocolSection") or {}).get("statusModule") or {})
            .get("completionDateStruct") or {}).get("date")


def _lead_sponsor(study: dict) -> str | None:
    """The lead sponsor the registry states for a study, or None."""
    return (((study.get("protocolSection") or {}).get("sponsorCollaboratorsModule")
             or {}).get("leadSponsor") or {}).get("name")


def _phase(phases) -> str | None:
    """The registry's phase array as one label, the way the pipeline writes it."""
    return ctgov.normalize_phase(phases)


class TrialsCompletedFetcher(BaseFetcher):
    """One company's completed, reported studies."""

    source = SOURCE
    ttl_seconds = TTL_SECONDS

    def __init__(self, ticker: str, db_path=None):
        super().__init__(db_path)
        self.ticker = ticker.upper()

    @property
    def entity_key(self) -> str:
        return self.ticker

    def _company(self, conn):
        return conn.execute(
            "SELECT id, name FROM companies WHERE ticker = ?", (self.ticker,)).fetchone()

    def fetch(self) -> dict:
        conn = db.get_connection(self.db_path)
        try:
            company = self._company(conn)
        finally:
            conn.close()
        if company is None:
            return {"studies": [], "company_id": None}

        acquired = acquired_sponsors.for_company(self.db_path, self.ticker)
        studies = []
        own = company_names.source_name(
            self.ticker, "ctgov_sponsor",
            ctgov.SPONSOR_LEAD.get(self.ticker, company["name"]), self.db_path)
        own = own if isinstance(own, list) else [own]
        # Every study is tested against the lead sponsor the registry states, the
        # company's own included. The own-name query was once taken on trust, and it
        # returns partners' studies: Pfizer's search brought back Orexigen's
        # naltrexone/bupropion trials, and Lilly's brought back Pfizer's tanezumab.
        own_names = sponsor_attribution.own_names(self.ticker, self.db_path)
        self._sponsor_names = (own_names, acquired)
        errors = []
        for index, sponsor in enumerate(own + acquired):
            is_own = index < len(own)
            verify = (own_names, []) if is_own else ([], acquired)
            try:
                studies.extend(self._studies_for(sponsor, verify))
                studies.extend(self._studies_for(sponsor, verify, recent=True))
            except Exception as exc:
                if is_own:
                    raise          # the company's own sponsor failing is a real failure
                errors.append(f"{sponsor}: {exc}")
        return {"studies": studies, "company_id": company["id"],
                "sponsor_errors": errors}

    def _studies_for(self, sponsor: str, verify_against, recent: bool = False) -> list:
        """One sponsor's completed studies, kept only where the registry's own lead
        sponsor belongs to ``verify_against``, an (own names, acquired names) pair.
        With ``recent``, the ones with no results posted that completed in the last
        RECENT_DAYS instead of the ones with results."""
        import datetime as dt
        since = (dt.date.today() - dt.timedelta(days=RECENT_DAYS)).isoformat()
        studies, token = [], None
        for _page in range(RECENT_PAGES if recent else MAX_PAGES):
            params = {
                # The lead sponsor, by the registry's own name for the company. Its
                # legal name returns almost nothing: AstraZeneca PLC found zero
                # completed studies where AstraZeneca finds thousands. query.lead
                # rather than query.spons, so a study this company only collaborated
                # on is not filed as its own record.
                "query.lead": sponsor,
                "filter.overallStatus": "COMPLETED",
                "aggFilters": "results:without" if recent else "results:with",
                "fields": FIELDS,
                "pageSize": PAGE_SIZE,
                "sort": "CompletionDate:desc",
            }
            if token:
                params["pageToken"] = token
            request = urllib.request.Request(
                STUDIES_URL + "?" + urllib.parse.urlencode(params),
                headers={"User-Agent": _USER_AGENT})
            with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response:
                payload = json.loads(response.read().decode("utf-8"))
            page = payload.get("studies") or []
            found = [s for s in page
                     if sponsor_attribution.belongs(_lead_sponsor(s), *verify_against)]
            if recent:
                found = [s for s in found if str(_completed_on(s) or "") >= since]
            studies.extend(found)
            token = payload.get("nextPageToken")
            if not token or (recent and page and str(_completed_on(page[-1]) or "") < since):
                break
            time.sleep(_POLITE_SLEEP_S)
        return studies

    def normalise(self, raw) -> list[dict]:
        company_id = raw.get("company_id")
        if company_id is None:
            return []
        rows = parse_studies({"studies": raw["studies"]})
        # Bound to the same assets the pipeline uses, by the same rule, so a product's
        # finished studies and its running ones are attributed the same way.
        conn = db.get_connection(self.db_path)
        try:
            names = trial_mapping._asset_names(conn, company_id)
        finally:
            conn.close()
        for row in rows:
            row["sponsor_company_id"] = company_id
            row["asset_id"] = next(
                (a for a in (trial_mapping.match_intervention(
                    trial_mapping.normalise(name), names)
                    for name in row["interventions"]) if a), None)
        return rows

    def snapshot(self, rows: list[dict]) -> None:
        """The live write, and it has to say so.

        ``BaseFetcher._last_live_fetch_at`` finds the TTL's starting point in a
        snapshot whose payload carries ``fetch_kind = 'live'``. The cache path below
        has always stamped its own kind and this one never did, so there was no last
        live fetch, ``_within_ttl`` was always false, and the registry was asked for
        two thousand studies per sponsor on every run whatever the daily TTL said.
        Measured on refresh run 114: seventy snapshots from this source, every one
        with a null fetch_kind.
        """
        conn = db.get_connection(self.db_path)
        try:
            self._write_snapshot(conn, {"source": CTGOV_SOURCE, "completed": len(rows),
                                        "mapped": sum(1 for r in rows if r["asset_id"]),
                                        "fetch_kind": "live"})
            conn.commit()
        finally:
            conn.close()

    def _write_snapshot(self, conn, payload) -> None:
        conn.execute(
            "INSERT INTO snapshots (source, entity_type, entity_key, payload,"
            " refresh_run_id) VALUES (?, 'source', ?, ?, ?)",
            (self.source, self.entity_key, json.dumps(payload), self.refresh_run_id))

    def _snapshot_cache(self) -> None:
        conn = db.get_connection(self.db_path)
        try:
            company = self._company(conn)
            if company is None:
                return
            n = conn.execute(
                "SELECT COUNT(*) FROM completed_trials WHERE sponsor_company_id = ?",
                (company["id"],)).fetchone()[0]
            if n:
                self._write_snapshot(conn, {"source": CTGOV_SOURCE, "completed": n,
                                            "fetch_kind": "cache"})
                conn.commit()
        finally:
            conn.close()

    def upsert(self, rows: list[dict]) -> RefreshResult:
        conn = db.get_connection(self.db_path)
        try:
            for row in rows:
                conn.execute(
                    """
                    INSERT INTO completed_trials
                        (nct_id, sponsor_company_id, asset_id, title, phase, conditions,
                         completion_date, enrollment, primary_outcome, lead_sponsor,
                         acronym, primary_completion_date, fetched_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                    ON CONFLICT(nct_id) DO UPDATE SET
                        sponsor_company_id = excluded.sponsor_company_id,
                        asset_id = excluded.asset_id, title = excluded.title,
                        phase = excluded.phase, conditions = excluded.conditions,
                        completion_date = excluded.completion_date,
                        enrollment = excluded.enrollment,
                        primary_outcome = excluded.primary_outcome,
                        lead_sponsor = excluded.lead_sponsor,
                        acronym = COALESCE(excluded.acronym, completed_trials.acronym),
                        primary_completion_date = COALESCE(excluded.primary_completion_date,
                                                           completed_trials.primary_completion_date),
                        fetched_at = datetime('now')
                    """,
                    (row["nct_id"], row["sponsor_company_id"], row["asset_id"],
                     row["title"], row["phase"], row["conditions"],
                     row["completion_date"], row["enrollment"],
                     row["primary_outcome"], row.get("lead_sponsor"), row.get("acronym"),
                     row.get("primary_completion_date")))
                # The drugs are stored, not just matched and thrown away. A name that
                # matches nothing today matches once the cleaner improves, and without
                # the names on file the only way to try again is to fetch it all again.
                conn.execute("DELETE FROM trial_interventions WHERE nct_id = ?",
                             (row["nct_id"],))
                # A study can list one drug twice, once per arm, and the table holds
                # one row per name.
                for name in dict.fromkeys(row.get("interventions") or []):
                    conn.execute(
                        "INSERT OR IGNORE INTO trial_interventions"
                        "  (nct_id, name, norm, kind) VALUES (?, ?, ?, 'DRUG')",
                        (row["nct_id"], name, trial_mapping.normalise(name)))
            misfiled = self._drop_misfiled(conn, rows)
            conn.commit()
        finally:
            conn.close()
        mapped = sum(1 for r in rows if r["asset_id"])
        notes = ([f"{len(rows) - mapped} completed studies name no product on file"]
                 if len(rows) > mapped else [])
        if misfiled:
            notes.append(f"{misfiled} studies led by another company taken off "
                         f"{self.ticker}")
        return RefreshResult(self.source, len(rows), [], False, 0, notes=notes)

    def _drop_misfiled(self, conn, rows) -> int:
        """Take off this company the studies on file whose lead sponsor names another.

        Verifying what is fetched stops a new mistake; this clears the old ones, which
        nothing else would, since a study this fetch no longer returns is never written
        again. Only rows with a stated lead sponsor are judged, by the same names the
        fetch verified against, and only after a live fetch has supplied those names.
        A study that belongs to another company in the universe is refiled under it by
        that company's own fetch.
        """
        names = getattr(self, "_sponsor_names", None)
        if not names or not any(names) or not rows:
            return 0
        company_id = rows[0]["sponsor_company_id"]
        stale = [r["nct_id"] for r in conn.execute(
            "SELECT nct_id, lead_sponsor FROM completed_trials"
            " WHERE sponsor_company_id = ? AND lead_sponsor IS NOT NULL", (company_id,))
            if not sponsor_attribution.belongs(r["lead_sponsor"], *names)]
        for nct_id in stale:
            conn.execute("DELETE FROM completed_trials WHERE nct_id = ?", (nct_id,))
            # The drug names go with it, unless the pipeline table still holds the study.
            conn.execute(
                "DELETE FROM trial_interventions WHERE nct_id = ?"
                "   AND NOT EXISTS (SELECT 1 FROM trials t WHERE t.nct_id = ?)",
                (nct_id, nct_id))
        return len(stale)
