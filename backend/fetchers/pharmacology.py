"""What each drug is: its mechanism, its targets, its class and its boxed warning.

``assets.mechanism`` and ``assets.target`` were never filled (0 of 2,764 rows on
2026-09-29), so nothing could say that tirzepatide and retatrutide sit on the same
receptor or that a PD-1 antibody and a TIGIT antibody do not. Comparing every candidate
for one indication regardless of modality needs exactly that.

Two free, keyless sources:

- **ChEMBL** (EMBL-EBI) resolves a name to a molecule, and a molecule to its mechanisms
  of action and their targets. Covers the INNs and a good share of the research codes:
  LY3457263 resolves to nisotirostide.
- **openFDA drug labels** give the FDA's pharmacologic classes (mechanism and
  established class), the route and the boxed warning, for anything with a US label.

Matching is exact, never fuzzy. A name is looked up as a ChEMBL synonym, case-insensitive,
and taken only when it resolves to one molecule; a salt form is tried without its salt
word after the name as written. A name that matches nothing is left without a row and
the gap is counted, never filled with the nearest neighbour, because the wrong molecule
is worse than none.

Run for the big pharma companies only, on the assets a landscape shows: marketed, or in
Phase 2 and later, and not retired.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import db
from fetchers.base import BaseFetcher, RefreshResult
import contact

SOURCE = "pharmacology"
TTL_SECONDS = 7 * 24 * 60 * 60     # mechanisms change on a curator's schedule, not daily

CHEMBL = "https://www.ebi.ac.uk/chembl/api/data"
OPENFDA_LABEL = "https://api.fda.gov/drug/label.json"
_TIMEOUT_S = 60
_POLITE_SLEEP_S = 0.1
_USER_AGENT = contact.product_agent()

LATE = ("Phase 2", "Phase 2/3", "Phase 3")
BOXED_MAX = 1500                   # a boxed warning is read, not archived

# Salt and hydrate words a label's ingredient carries that the molecule's name does not.
# Only tried after the name as written found nothing.
_SALTS = {
    "hydrochloride", "dihydrochloride", "hcl", "sodium", "disodium", "potassium",
    "calcium", "magnesium", "mesylate", "dimesylate", "besylate", "maleate",
    "fumarate", "hemifumarate", "tartrate", "bitartrate", "citrate", "succinate",
    "sulfate", "phosphate", "acetate", "tosylate", "malate", "hydrobromide",
    "monohydrate", "dihydrate", "trihydrate", "hemihydrate", "anhydrous",
    "bromide", "chloride", "meglumine", "tromethamine", "lysine", "arginine",
    "dipropionate", "propionate", "furoate", "valerate", "hyclate", "pegol",
}


SERVER_RETRIES = 3
_RETRY_PAUSE_S = 2.0

# The time budget. A healthy lookup answers in well under a second. On Sunday 2026-12-27
# ChEMBL took 18 to 48 seconds a call and answered 504 to some. The fetch carried on drug
# by drug, as it is built to, and the weekly every-source run was still inside its fetch
# stage three and a half hours in, heading for GitHub's six-hour kill with nothing
# published. One slow source must cost a run minutes, never the day's book.
#
# Three rules, each on what one refresh run has spent asking this source, summed over its
# companies. Any one of them leaves the source alone for the rest of that run:
#
# - SLOW_BUDGET_S in lookups of SLOW_CALL_S or more. That morning's speed: a dozen
#   lookups, about three minutes of the run's wall time on its four workers. A burst of
#   quick 500s, retried inside ``get_json``, stays under SLOW_CALL_S and is not counted.
# - a mean of SLOW_MEAN_S or more once MEAN_AFTER lookups are in. By 10:12Z the same day
#   ChEMBL was answering in 4 to 8 seconds: under SLOW_CALL_S every time, and still ten
#   times a healthy lookup, which is hours on a book of some 9,000 lookups.
# - RUN_BUDGET_S in all. Whatever the first two miss costs at most this: two and a half
#   hours summed is about 37 minutes on four workers, against 26 on the last ordinary
#   Sunday (104 summed minutes, 2026-12-20).
#
# Once a rule is met every lookup raises at once, and the base fetcher records a failed
# fetch for the company. Nothing of that company's is replaced, so its drugs keep the
# rows of their last fetch. A failed fetch is not a live one, so the TTL has still lapsed
# and the next run asks again, with a budget of its own.
SLOW_CALL_S = 10.0
SLOW_BUDGET_S = 300.0
SLOW_MEAN_S = 3.0
MEAN_AFTER = 40
RUN_BUDGET_S = 9000.0


class SourceTooSlow(RuntimeError):
    """This run's time budget for the source is spent: it is not asked again."""


class _Tally:
    """What one run has spent asking this source, and why it stopped, once it has."""

    __slots__ = ("lookups", "seconds", "slow", "why")

    def __init__(self):
        self.lookups, self.seconds, self.slow, self.why = 0, 0.0, 0.0, None

    def add(self, took: float) -> None:
        self.lookups += 1
        self.seconds += took
        if took >= SLOW_CALL_S:
            self.slow += took
        # A latch: a quick answer that lands after a rule is met does not reopen the source.
        if self.why is None:
            self.why = self._met()

    def _met(self) -> str | None:
        if self.slow >= SLOW_BUDGET_S:
            return (f"{self.slow:.0f} s lost to lookups of {SLOW_CALL_S:.0f} s or more"
                    f" (budget {SLOW_BUDGET_S:.0f} s)")
        if self.lookups >= MEAN_AFTER and self.seconds / self.lookups >= SLOW_MEAN_S:
            return (f"{self.lookups} lookups averaged {self.seconds / self.lookups:.1f} s"
                    f" (limit {SLOW_MEAN_S:.0f} s)")
        if self.seconds >= RUN_BUDGET_S:
            return f"lookups took {self.seconds:.0f} s in all (budget {RUN_BUDGET_S:.0f} s)"
        return None


_clock = time.monotonic
_tally_lock = threading.Lock()
_tallies: dict = {}                # refresh run id -> what that run has spent here
_RUNS_KEPT = 4                     # a long-lived process forgets the runs before these


def tally(run_id) -> _Tally:
    """The refresh run's tally for this source, shared by every company's fetcher on it."""
    with _tally_lock:
        if run_id not in _tallies:
            _tallies[run_id] = _Tally()
            for old in [k for k in _tallies if k != run_id][:-(_RUNS_KEPT - 1)]:
                del _tallies[old]
        return _tallies[run_id]


def _note(spent: _Tally, took: float) -> str | None:
    """Add one lookup to a tally. Returns the reason where this lookup is the one that
    met a rule, so the caller says so once."""
    with _tally_lock:
        before = spent.why
        spent.add(took)
        return spent.why if before is None else None


def _say_left_alone(why: str) -> None:
    """One line on stdout at the moment the source is left alone, with the time on it, so
    the job's log says so when it happens and not only in the run's summary at the end."""
    print(f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S} UTC  {SOURCE}: too slow,"
          f" {why}; not asked again on this run, and the drugs not reached keep the rows"
          " of their last fetch", flush=True)


def get_json(url: str, params: dict | None = None) -> dict:
    """GET a JSON document. Module level so a test can stand a fixture in for it.

    A server error is tried again after a pause: ChEMBL answered 500 to dozens of
    ordinary lookups across one run on 2026-09-29 and answered them the next minute."""
    full = url + ("?" + urllib.parse.urlencode(params) if params else "")
    request = urllib.request.Request(full, headers={"User-Agent": _USER_AGENT,
                                                    "Accept": "application/json"})
    for attempt in range(SERVER_RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # openFDA answers "no match" with a 404, and ChEMBL refuses a name it cannot
            # parse with a 400. Neither is the source being down.
            if exc.code in (400, 404):
                return {}
            if exc.code >= 500 and attempt + 1 < SERVER_RETRIES:
                time.sleep(_RETRY_PAUSE_S * (attempt + 1))
                continue
            raise
    return {}


# --- pure parsers -----------------------------------------------------------------
def parse_molecules(payload: dict) -> list[dict]:
    """ChEMBL molecule search results, as (id, name, type)."""
    return [{"chembl_id": m.get("molecule_chembl_id"), "name": m.get("pref_name"),
             "molecule_type": m.get("molecule_type")}
            for m in (payload or {}).get("molecules") or []
            if m.get("molecule_chembl_id")]


def parse_mechanisms(payload: dict) -> list[dict]:
    """ChEMBL mechanisms for one molecule."""
    out = []
    for m in (payload or {}).get("mechanisms") or []:
        if not m.get("mechanism_of_action"):
            continue
        out.append({"mechanism": m["mechanism_of_action"],
                    "action_type": m.get("action_type"),
                    "target_chembl_id": m.get("target_chembl_id")})
    return out


def parse_target(payload: dict) -> dict | None:
    if not payload or not payload.get("pref_name"):
        return None
    return {"name": payload["pref_name"], "organism": payload.get("organism"),
            "target_type": payload.get("target_type")}


def parse_label(payload: dict) -> dict | None:
    """The first label openFDA returns: classes, route, boxed warning and set id."""
    results = (payload or {}).get("results") or []
    if not results:
        return None
    label = results[0]
    fda = label.get("openfda") or {}
    boxed = " ".join(label.get("boxed_warning") or []).strip()
    return {"moa": sorted(set(fda.get("pharm_class_moa") or [])),
            "epc": sorted(set(fda.get("pharm_class_epc") or [])),
            "route": sorted(set(fda.get("route") or [])),
            "boxed": _clip(boxed) if boxed else None,
            "set_id": label.get("set_id")}


def _clip(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= BOXED_MAX else text[:BOXED_MAX].rsplit(" ", 1)[0] + " ..."


def names_for(asset: dict) -> list[str]:
    """The names an asset can be looked up by, most specific first.

    The ingredients a label lists, then the generic name, the internal code and the
    brand. Each is tried as written, then without a salt word. Duplicates dropped.
    """
    ingredients = []
    raw = asset.get("active_ingredients")
    if raw:
        try:
            ingredients = [i for i in json.loads(raw) if isinstance(i, str)]
        except (TypeError, ValueError):
            ingredients = [raw]
    names = []
    for name in ingredients + [asset.get("generic_name"), asset.get("internal_code"),
                               asset.get("brand_name")]:
        if not name or not name.strip() or ";" in name:
            continue
        name = name.strip()
        # A code named with its dose or its study part ("AZD9291 80 mg/40 mg",
        # "LY4515100 via SAD", "TOUR006 - 20 MG") is looked up by the code alone too.
        code = re.match(r"^([A-Z]{2,6}-?\d{3,}[A-Z]?)\b(?=\s)", name)
        if code and code.group(1) != name:
            names.append(code.group(1))
        # An application number is how openFDA filed the product, not a drug name.
        if re.fullmatch(r"(NDA|BLA|ANDA)\s*\d+", name, re.I):
            continue
        names.append(name)
        bare = _without_salt(name)
        if bare and bare != name:
            names.append(bare)
    return list(dict.fromkeys(names))


def _without_salt(name: str) -> str | None:
    words = name.split()
    kept = [w for w in words if w.lower().strip(",") not in _SALTS]
    return " ".join(kept) if kept and len(kept) < len(words) else None


def ingredient_names(asset: dict) -> list[str]:
    """The ingredients of a combination, each to be resolved on its own. Empty for a
    single-ingredient product. A generic name that joins its ingredients with a
    semicolon ("Ethinyl Estradiol; Norethindrone Acetate") is a combination too."""
    raw = asset.get("active_ingredients")
    try:
        items = [i for i in json.loads(raw) if isinstance(i, str)] if raw else []
    except (TypeError, ValueError):
        items = []
    if len(items) <= 1:
        for name in (asset.get("generic_name"), *(items or [])):
            parts = [p.strip() for p in (name or "").split(";") if p.strip()]
            if len(parts) > 1:
                return parts
    return items if len(items) > 1 else []


class PharmacologyFetcher(BaseFetcher):
    """One company's drugs, looked up in ChEMBL and the openFDA labels."""

    source = SOURCE
    ttl_seconds = TTL_SECONDS

    def __init__(self, ticker: str, db_path=None):
        super().__init__(db_path)
        self.ticker = ticker.upper()
        self._targets: dict = {}
        self._molecules: dict = {}
        self._own = _Tally()         # the tally of a fetch that is part of no refresh run

    @property
    def entity_key(self) -> str:
        return self.ticker

    # --- the time budget ----------------------------------------------------------
    def _spent(self) -> _Tally:
        """The tally this fetch counts against: the refresh run's, shared by every
        company's fetcher on it, or this fetcher's own where it runs outside one."""
        return self._own if self.refresh_run_id is None else tally(self.refresh_run_id)

    def _ask(self, url: str, params: dict | None = None) -> dict:
        """One lookup through ``get_json``, timed against the run's budget. Raises
        ``SourceTooSlow`` without asking once the budget is spent."""
        spent = self._spent()
        if spent.why:
            raise SourceTooSlow(f"too slow on this run: {spent.why}; not asked again this"
                                " run, the last fetch's rows are kept")
        started = _clock()
        try:
            return get_json(url, params)
        finally:
            why = _note(spent, _clock() - started)
            if why:
                _say_left_alone(why)

    def _assets(self, conn) -> list[dict]:
        return [dict(r) for r in conn.execute(
            f"""SELECT a.id, a.generic_name, a.brand_name, a.internal_code,
                       a.active_ingredients, a.is_marketed
                  FROM assets a JOIN companies c ON c.id = a.owner_company_id
                 WHERE c.ticker = ?
                   AND a.id NOT IN (SELECT asset_id FROM retired_programmes)
                   AND (a.is_marketed = 1
                        OR EXISTS (SELECT 1 FROM asset_indications ai WHERE ai.asset_id = a.id
                                      AND ai.phase IN ({",".join("?" * len(LATE))}))
                        -- An asset the landscape reaches through its trials alone:
                        -- 'AZD9291 80 mg/40 mg' has no pipeline row, only a Phase 3.
                        OR EXISTS (SELECT 1 FROM trials t WHERE t.asset_id = a.id
                                      AND t.phase IN ({",".join("?" * len(LATE))}))
                        OR EXISTS (SELECT 1 FROM completed_trials t WHERE t.asset_id = a.id
                                      AND t.phase IN ({",".join("?" * len(LATE))})))""",
            (self.ticker, *LATE, *LATE, *LATE))]

    # --- lookups ------------------------------------------------------------------
    def _molecule(self, name: str) -> dict | None:
        """The one ChEMBL molecule this exact name names, or None."""
        key = name.lower()
        if key in self._molecules:
            return self._molecules[key]
        found = parse_molecules(self._ask(f"{CHEMBL}/molecule.json", {
            "molecule_synonyms__molecule_synonym__iexact": name, "limit": 3,
            "only": "molecule_chembl_id,pref_name,molecule_type"}))
        if not found:
            found = parse_molecules(self._ask(f"{CHEMBL}/molecule.json", {
                "pref_name__iexact": name, "limit": 3,
                "only": "molecule_chembl_id,pref_name,molecule_type"}))
        time.sleep(_POLITE_SLEEP_S)
        # Two molecules for one name is an ambiguity, and an ambiguity is not a match.
        hit = found[0] if len(found) == 1 else None
        self._molecules[key] = hit
        return hit

    def _target(self, chembl_id: str) -> dict | None:
        if chembl_id not in self._targets:
            self._targets[chembl_id] = parse_target(
                self._ask(f"{CHEMBL}/target/{chembl_id}.json"))
            time.sleep(_POLITE_SLEEP_S)
        return self._targets[chembl_id]

    def _resolve(self, asset: dict) -> list[dict]:
        """Every ChEMBL molecule the asset is made of: one per ingredient of a
        combination, else the first name that resolves."""
        combo = ingredient_names(asset)
        if combo:
            hits = []
            for ingredient in combo:
                for name in names_for({"active_ingredients": json.dumps([ingredient])}):
                    hit = self._molecule(name)
                    if hit:
                        hits.append({**hit, "matched_on": name})
                        break
            return hits
        for name in names_for(asset):
            hit = self._molecule(name)
            if hit:
                return [{**hit, "matched_on": name}]
        return []

    def _label(self, asset: dict, molecules: list[dict]) -> dict | None:
        """The US label for the molecule, by its generic name. A class and a boxed
        warning belong to the molecule, so any sponsor's label carries them."""
        for name in [m["name"] for m in molecules if m.get("name")] + names_for(asset)[:2]:
            params = {"search": f'openfda.generic_name:"{name}"', "limit": 1}
            key = os.getenv("OPENFDA_API_KEY")
            if key:
                params["api_key"] = key
            got = parse_label(self._ask(OPENFDA_LABEL, params))
            time.sleep(_POLITE_SLEEP_S)
            if got:
                return got
        return None

    # --- contract -----------------------------------------------------------------
    def fetch(self) -> dict:
        conn = db.get_connection(self.db_path)
        try:
            assets = self._assets(conn)
        finally:
            conn.close()
        out, errors, failed = [], [], []
        for asset in assets:
            try:
                molecules = self._resolve(asset)
                mechanisms = []
                for m in molecules:
                    mech = parse_mechanisms(self._ask(f"{CHEMBL}/mechanism.json", {
                        "molecule_chembl_id": m["chembl_id"], "limit": 50}))
                    time.sleep(_POLITE_SLEEP_S)
                    for x in mech:
                        x["molecule"] = m["chembl_id"]
                        x["target"] = (self._target(x["target_chembl_id"])
                                       if x.get("target_chembl_id") else None)
                    mechanisms.extend(mech)
                # The label only where the drug is on sale somewhere or has a name a
                # label could carry: a code-named Phase 2 asset has none.
                label = (self._label(asset, molecules)
                         if asset["is_marketed"] or molecules else None)
                out.append({"asset_id": asset["id"], "molecules": molecules,
                            "mechanisms": mechanisms, "label": label})
            except SourceTooSlow:
                # The budget is the run's, not the drug's. Stop here: the base fetcher
                # records a failed fetch, and nothing of this company's is replaced.
                raise
            except Exception as exc:     # one drug's lookup failing is not the run's
                errors.append(f"{asset.get('generic_name') or asset.get('brand_name')}: {exc}")
                failed.append(asset["id"])
        return {"assets": out, "errors": errors[:20], "asked": len(assets),
                "answered": [a["asset_id"] for a in out], "failed": failed}

    def normalise(self, raw) -> list[dict]:
        rows = []
        for a in raw.get("assets") or []:
            aid = a["asset_id"]
            for m in a["molecules"]:
                url = f"https://www.ebi.ac.uk/chembl/compound_report_card/{m['chembl_id']}/"
                # The molecule itself, one row each: a combination of two small molecules
                # kept only its first under a key on (asset, kind, value) when the row's
                # value was the type, which is how Invokamet lost its metformin.
                rows.append({"asset_id": aid, "kind": "molecule",
                             "value": m.get("name") or m["chembl_id"],
                             "detail": m.get("molecule_type"), "ref": m["chembl_id"],
                             "source": "chembl", "source_url": url})
                rows.append({"asset_id": aid, "kind": "molecule_type",
                             "value": m.get("molecule_type") or "unknown",
                             "detail": m.get("name"), "ref": m["chembl_id"],
                             "source": "chembl", "source_url": url})
            for x in a["mechanisms"]:
                url = f"https://www.ebi.ac.uk/chembl/compound_report_card/{x['molecule']}/"
                rows.append({"asset_id": aid, "kind": "mechanism", "value": x["mechanism"],
                             "detail": x.get("action_type"), "ref": x.get("target_chembl_id"),
                             "source": "chembl", "source_url": url})
                if x.get("target"):
                    rows.append({"asset_id": aid, "kind": "target",
                                 "value": x["target"]["name"],
                                 "detail": x["target"].get("organism"),
                                 "ref": x.get("target_chembl_id"), "source": "chembl",
                                 "source_url": url})
            label = a.get("label")
            if label:
                url = (f"https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={label['set_id']}"
                       if label.get("set_id") else None)
                for kind, values in (("moa_class", label["moa"]), ("epc_class", label["epc"]),
                                     ("route", label["route"])):
                    for v in values:
                        rows.append({"asset_id": aid, "kind": kind, "value": v,
                                     "detail": None, "ref": label.get("set_id"),
                                     "source": "openfda_label", "source_url": url})
                if label.get("boxed"):
                    rows.append({"asset_id": aid, "kind": "boxed_warning",
                                 "value": label["boxed"], "detail": None,
                                 "ref": label.get("set_id"), "source": "openfda_label",
                                 "source_url": url})
        self._summary = {"asked": raw.get("asked", 0),
                         "resolved": sum(1 for a in raw.get("assets") or [] if a["molecules"]),
                         "errors": raw.get("errors") or [],
                         "answered": raw.get("answered")}
        return rows

    def snapshot(self, rows: list[dict]) -> None:
        conn = db.get_connection(self.db_path)
        try:
            summary = getattr(self, "_summary", {})
            self._write_snapshot(conn, {"source": SOURCE, "rows": len(rows),
                                        "asked": summary.get("asked"),
                                        "resolved": summary.get("resolved"),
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
            n = conn.execute(
                "SELECT COUNT(*) FROM asset_pharmacology p JOIN assets a ON a.id = p.asset_id"
                " JOIN companies c ON c.id = a.owner_company_id WHERE c.ticker = ?",
                (self.ticker,)).fetchone()[0]
            self._write_snapshot(conn, {"source": SOURCE, "rows": n, "fetch_kind": "cache"})
            conn.commit()
        finally:
            conn.close()

    def upsert(self, rows: list[dict]) -> RefreshResult:
        """Replace the company's rows with this fetch's. A mechanism ChEMBL withdrew
        should not outlive the withdrawal, and the snapshot above keeps the count."""
        summary = getattr(self, "_summary", {})
        conn = db.get_connection(self.db_path)
        try:
            # Only the drugs this run actually answered for are replaced. A drug whose
            # lookup failed keeps what it had: replacing the company wholesale cost AbbVie
            # 203 rows on a run where ChEMBL answered 500 to a few dozen of its drugs.
            ids = summary.get("answered")
            if ids is None:
                ids = [r[0] for r in conn.execute(
                    "SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id"
                    " WHERE c.ticker = ?", (self.ticker,))]
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                conn.execute(f"DELETE FROM asset_pharmacology WHERE asset_id IN "
                             f"({','.join('?' * len(chunk))})", chunk)
            for r in rows:
                conn.execute(
                    "INSERT OR IGNORE INTO asset_pharmacology"
                    " (asset_id, kind, value, detail, ref, source, source_url)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (r["asset_id"], r["kind"], r["value"], r["detail"], r["ref"],
                     r["source"], r["source_url"]))
            conn.commit()
        finally:
            conn.close()
        notes = []
        if summary.get("asked"):
            missed = summary["asked"] - summary.get("resolved", 0)
            if missed:
                notes.append(f"{missed} of {summary['asked']} drugs match no ChEMBL "
                             "molecule by exact name")
        return RefreshResult(self.source, len(rows), summary.get("errors") or [], False,
                             0, notes=notes)
