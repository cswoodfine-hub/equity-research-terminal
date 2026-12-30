"""What became of each catalyst, read back from what the book already knows.

Every catalyst on file was pending, and not because none had happened. A derived readout
is deleted by ``derive_readouts`` once its date passes; a PDUFA row stays pending for
ever; and nothing read the approvals table or the announced readouts back against the
calendar. Zilganersen was approved on 2026-09-03 and its PDUFA, due 2026-09-22, was still
pending. So ``call_log`` had scored no gate, the Brier calibration had never run, and
every gate-odds regime was an assertion. This is the keystone the rest hangs on, and it
runs inside the refresh before the derivation that would otherwise delete the evidence.

Four outcomes, and the rule for each is stated rather than inferred.

**met / missed, from the approvals table.** A regulatory catalyst resolves on an
approval row for its asset dated near its window: on or after the expected date less
``EARLY_DAYS``, since the FDA acts early, and no later than the window's end plus
``LATE_DAYS``. There is no free register of refusals, so a complete response letter is
not read here; a regulatory catalyst with no approval is ``unknown`` or ``slipped``, never
missed, because the absence of a row is not a letter.

**met / missed, from the announced readouts.** ``trial_readouts`` carries a signed
result the company itself announced, with the drug named and the phase stated. A data
readout resolves on one for the same company whose phase matches the catalyst's and
whose drug names the catalyst's asset or appears in its title, dated inside the window
widened by ``EARLY_DAYS`` before and ``LATE_DAYS`` after. The result's sign is the
outcome.

**slipped.** Two mechanics, because the register's rows have two identities. A PDUFA row
is its own row, keyed on the filing that announced it, so when the FDA extends the date a
new row arrives and the old one is superseded: it is marked slipped with its successor
named. Capricor's deramiocel was due 2026-08-22 on three rows and the extension to
2026-11-22 arrived as a fourth. A later row tied to another disease is another application
and supersedes nothing: BioMarin's Voxzogo has two decisions due, achondroplasia on
2027-02-28 and hypochondroplasia on 2027-05-30. A derived readout is updated in place by
``derive_readouts`` when the registry moves its completion date, so a terminal status
would block its own successor; the slip is logged as an event here and the row stays
pending at its new date.

**An announcement that fits several catalysts is read, not guessed.** A readout carries
no trial id and is matched on company, drug and phase, and a company runs several
studies of one drug: Novartis had six pending Rhapsido Phase 3s, GSK two Jemperli Phase
2s, and one announcement fitted all of them. Three tiers decide it, in order. The
announcement text, which is the stored filing body or, fetched once and cached, the
press release at its own SEC URL, is read for NCT numbers: one that is a pending
catalyst resolves that catalyst, and NCTs that are none of them mean the announced trial
was never in the register, which is logged as ``elsewhere`` and resolves nothing. Until
2026-11-08 that was the common case, not the edge: the derivation began at today and
withdrew a derived row the day after its date passed, so a trial that had completed was
gone from the calendar by the time its result was announced. ``derive_readouts`` now
reads two years back as well as forward and keeps a past-dated row pending for this
module to close, so an announced trial is "elsewhere" only when the book never held it
at all. Failing an NCT, the registry's own description of each
sibling, its conditions, MeSH terms and primary outcome, is scored against the text,
and a sibling that alone carries the announcement's words resolves: "dMMR/MSI-H",
"rectal" and "cCR12" belong to one of GSK's three. Failing that, the announcement is
logged as ``ambiguous`` and resolves nothing.

**unknown.** A window that closed ``GRACE_DAYS`` ago with nothing found. The row is kept
with that status rather than deleted, because a readout that was due and never announced
is itself a fact about the company, and because ``derive_readouts`` only withdraws
pending rows. It is not final: the record names the company's filings inside the window
that the reader found no result in, ``trial_readouts.reread`` reads those again with
their exhibits, and a result labelled later overturns the unknown to met or missed on
the next run. The unknown stays on the ledger beside the overturning row.

**A company's date outranks the registry's for the window.** The registry's primary
completion is the day the last primary measurement is taken; a company that has said
when it will report has named the day the result is public, and the two can be a
quarter apart. Where a readout carries a guided date (migration 110) its window is
that date's, so it is not closed unknown 45 days after a completion the company never
promised a result for, and a result announced in the guided period is matched inside
it. The registry date stays on the row and is still what a registry slip is read
against.

Dating is the market's, not the machine's. The register's ``updated_at`` is what
``call_log`` reads as the resolution date, so it is set to the approval date or the
announcement date, and the moment the resolver ran is kept separately in the audit.
"""

from __future__ import annotations

import datetime as dt
import re

import json
import sqlite3

import db
import events
import pdufa
import trial_readouts
from runway import date_window

REGULATORY = ("PDUFA", "regulatory decision", "regulatory submission", "AdCom")
READOUT = ("data readout",)

EARLY_DAYS = 120     # the FDA acts early; a Phase 3 can read out ahead of completion
LATE_DAYS = 45       # an announcement follows the data by weeks, not months
GRACE_DAYS = 45      # a window closed this long ago with nothing found is unknown
# After a primary completion that has happened. The 45 days above are for a registry
# estimate, which slips both ways; an actual date is the data lock, and the topline follows
# it by weeks to months: Amgen's dazodalibep study completed on 2026-07-23 and its result
# came on 2026-11-11, 111 days on, and was read against nothing.
LATE_ACTUAL_DAYS = 120


def late_days(conn, cat) -> int:
    """How long after its date a readout's result can come: LATE_ACTUAL_DAYS where its
    study's primary completion has happened (the registry says actual, or the study is
    completed), LATE_DAYS otherwise."""
    nct = str(cat.get("description") or "").split(" | ")[0]
    if not nct.startswith("NCT"):
        return LATE_DAYS
    try:
        row = conn.execute(
            "SELECT primary_completion_type, overall_status FROM trials WHERE nct_id = ?",
            (nct,)).fetchone()
        if row is not None:
            done = ((row["primary_completion_type"] or "").lower() == "actual"
                    or (row["overall_status"] or "") == "Completed")
            return LATE_ACTUAL_DAYS if done else LATE_DAYS
        if conn.execute("SELECT 1 FROM completed_trials WHERE nct_id = ?", (nct,)).fetchone():
            return LATE_ACTUAL_DAYS
    except sqlite3.Error:
        pass
    return LATE_DAYS

_PHASE = re.compile(r"\bPhase\s*(\d)", re.I)


# A guided date is the last day of the period the company names, and the confidence
# says how long that period is. "Mid-2027" is held as 2027-08-31 and read as May to
# August; "2027" as its last day and the whole year.
_GUIDED_MONTHS = {"month": 1, "quarter": 3, "half": 6, "mid": 4, "year": 12}


def window_of(cat) -> tuple[str, str] | None:
    """The first and last day a catalyst could fall due: the company's period where it
    has given one, else the window of the register's own date.

    "The first half of 2027" is held as 2027-06-30 with the confidence ``half``, so its
    window opens on 1 January; read as the one day it would refuse a result announced in
    February as too early."""
    guided = cat.get("guided_date")
    if not guided:
        return date_window(cat.get("expected_date"))
    window = date_window(guided)
    months = _GUIDED_MONTHS.get(cat.get("guided_confidence") or "")
    if window and months and len(str(guided)) >= 10:
        end = dt.date.fromisoformat(window[1])
        back = end.year * 12 + (end.month - 1) - (months - 1)
        return dt.date(back // 12, back % 12 + 1, 1).isoformat(), window[1]
    return window


def _shift(day: str, days: int) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(days=days)).isoformat()


def _phase_of(title: str | None) -> int | None:
    m = _PHASE.search(title or "")
    return int(m.group(1)) if m else None


def _names(conn, asset_id) -> list[str]:
    """Every name an asset goes by: brand, generic and the aliases on file of six
    characters or more. Without the aliases argenx's results on "efgartigimod SC" tied
    to nothing, while the alias joining it to Vyvgart Hytrulo sat in asset_aliases.
    Shorter aliases are left out: a code like "PH20" would be found inside other words."""
    if asset_id is None:
        return []
    row = conn.execute("SELECT brand_name, generic_name FROM assets WHERE id = ?",
                       (asset_id,)).fetchone()
    names = [n.lower() for n in (row["brand_name"], row["generic_name"]) if row and n] if row else []
    try:
        names += [r[0].lower() for r in conn.execute(
            "SELECT internal_code FROM asset_aliases WHERE asset_id = ?", (asset_id,))
            if r[0] and len(r[0].strip()) >= 6 and r[0].lower() not in names]
    except sqlite3.Error:
        pass
    return names


def _drug_matches(drug: str | None, names: list[str], title: str | None) -> bool:
    d = (drug or "").strip().lower()
    if len(d) < 4:
        return False
    hay = (title or "").lower()
    return any(d in n or n in d for n in names) or d in hay


# The result an evidence line cites: "readout <accession>: ...". The accession runs to
# the colon before a space, because a release's carries a colon of its own
# ("news:396"); read to the first colon it was "news", which events.for_readout took
# for a filing's accession and keyed a resolution to an event that is no event.
_READOUT_REF = re.compile(r"^readout (\S+):\s")


def readout_like(accession: str) -> str:
    """The LIKE pattern for evidence citing exactly this result. The colon ends the
    accession: "readout news:3%" also matched the evidence of news:396."""
    return f"readout {accession}:%"


def cite_event(conn, catalyst_id: int, outcome: str, evidence: str | None,
               key: str | None) -> None:
    """Put the event's content key on the resolution just written (migration 125), and
    stamp the event applied when the resolution closes the catalyst."""
    if not key:
        return
    try:
        conn.execute("UPDATE catalyst_resolutions SET event_id = ? WHERE catalyst_id = ?"
                     " AND outcome = ? AND dedupe = ?",
                     (key, catalyst_id, outcome, evidence or ""))
    except sqlite3.OperationalError:
        return                                   # a book before migration 125
    if outcome in ("met", "missed"):
        events.mark_applied(conn, key)


def _record(conn, catalyst_id: int, outcome: str, source: str, evidence: str | None,
            basis: str, event_date: str | None, today: dt.date) -> bool:
    if outcome in ("met", "missed") and held_open(conn, catalyst_id, event_date):
        return False
    cur = conn.execute(
        """INSERT OR IGNORE INTO catalyst_resolutions
               (catalyst_id, outcome, event_date, resolved_at, source, evidence, basis, dedupe)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (catalyst_id, outcome, event_date, today.isoformat(), source, evidence, basis,
         evidence or ""))
    if cur.rowcount == 1:
        ref = _READOUT_REF.match(evidence or "")
        if ref:
            cite_event(conn, catalyst_id, outcome, evidence, events.for_readout(conn, ref.group(1)))
    return cur.rowcount == 1


def _close(conn, catalyst_id: int, status: str, event_date: str | None, today: dt.date,
           by_hand: bool = False):
    # held_open guards a rule against the result a person overturned. A person entering
    # the outcome themselves is the ruling it waits for, so a hand close is not held.
    if status in ("met", "missed") and not by_hand and held_open(conn, catalyst_id, event_date):
        return
    conn.execute("UPDATE catalysts SET status = ?, updated_at = ? WHERE id = ?",
                 (status, event_date or today.isoformat(), catalyst_id))


# A result about one cohort of a study that is still running. PepGen's 8-K of 2026-11-10
# reported "positive topline results from the 10 mg/kg multiple ascending dose cohort of
# the ongoing Phase 2 FREEDOM2-DM1 trial"; it named the study, so it closed FREEDOM2's
# readout as met and stepped the drug to its success odds while the trial ran on to its
# 2027 completion. A cohort is not the study, as a part is not (landed_readouts.PART).
COHORT = re.compile(r"\bcohorts?\b[^.;]{0,80}\bongoing\b|\bongoing\b[^.;]{0,80}\bcohorts?\b",
                    re.I)


# A result about part of a study, read from the sentence that states it. COHORT above is
# the narrow case PepGen taught; on 2026-12-08 a read of 28 automated closures against
# their studies found five more of this class among the landed reports (an interim look,
# a subgroup, a dose cohort), so any one of these words holds the close for a person.
# Holding a final result that happens to use one of them costs a click; closing on part
# of a study cost PepGen a stated step that stood 14 days.
PARTIAL = re.compile(
    r"\binterim\b|\bsub-?groups?\b|\bsub-?populations?\b|\bcohorts?\b|\bongoing\b"
    r"|\bdose[- ]escalation\b|\bpost[- ]hoc\b|\bexploratory analys[ie]s\b", re.I)
_PART_CASED = re.compile(r"\bPart\s+(?:[A-D]|[1-4])\b")
HELD = "held"
WINDOW_BASIS = ("an announced result for the same company, phase and drug inside the "
                "window, held for a person: the window rule ties by date and drug, not by "
                "the study's name")
_OPENING_CHARS = 1500


def _words(text: str | None) -> set:
    """Lower-case words, hyphenated ones kept whole: "non-squamous" is not "squamous"."""
    return set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", (text or "").lower()))


def gate_names_part(cat_title: str | None, part_words) -> bool:
    """Whether the gate is itself the part a result reports: every partial word the
    result carries ("cohort", "interim") is in the gate's own title. HARMONi-3's squamous
    cohort analysis is a gate of its own in the book (2026-12-08), and a cohort result
    is that gate's whole answer, not a part of it."""
    title = _words(cat_title)
    words = {w.lower() for w in part_words if w}
    return bool(title and words) and all(
        any(t == w or t.startswith(w.rstrip("s")) for t in title) for w in words)


def hold_reason(conn, company_id: int, quote: str | None, opening: str | None = None,
                own_nct=None, phase: int | None = None,
                cat_title: str | None = None) -> str | None:
    """Why an automatic close must wait for a person, or None where it may stand.

    The one guard every path that closes a readout calls (stage 0 of
    docs/plans/2026-12-08-backend-for-news-pipeline.md):

    - the sentence reports part of a study (PARTIAL, or a "Part A" the way
      landed_readouts.PART reads it);
    - the sentence or the release's opening names a registered study of the company
      other than the catalyst's own. Five of ten window and word-match closures read on
      2026-12-08 quoted a sentence about a different study.

    Read from the sentence and the first part of the opening only: a release's
    background routinely lists the rest of a programme, and the opening is where the
    result is put.
    """
    q = quote or ""
    m = PARTIAL.search(q) or _PART_CASED.search(q)
    if m and not gate_names_part(cat_title, [x.group(0) for x in PARTIAL.finditer(q)]
                                 + [x.group(0) for x in _PART_CASED.finditer(q)]):
        return f"the result is stated for part of a study ('{m.group(0)}')"
    text = " ".join(filter(None, (q, (opening or "")[:_OPENING_CHARS])))
    if company_id is None or not text.strip():
        return None
    own = {own_nct} if isinstance(own_nct, str) or own_nct is None else set(own_nct)
    others = [s for s in studies_named(conn, company_id, text, None, phase)
              if s["nct_id"] not in own]
    if others:
        names = ", ".join(s["acronym"] or s["nct_id"] for s in others[:3])
        return f"the announcement names another study of the company ({names})"
    return None


_PARTS_OF = {"interim": "an interim analysis", "part": "one part of a study run in parts",
             "cohort": "one cohort or dose group", "subgroup": "a subgroup"}


def tie_hold(conn, company_id: int, row: dict, own_nct=None, phase: int | None = None,
             cat_title: str | None = None) -> str | None:
    """The one test a result passes before it may close a study (stage 2 of
    docs/plans/2026-12-08-backend-for-news-pipeline.md). None where it may close; else
    why it is held for a person. ``row`` is a trial_readouts row: its quote and opening,
    and what the reader said the result is (migration 126).

    Only a final, primary, whole-study result that names no other study may close:
    - the reader says it is an interim look, a part, a cohort or a subgroup;
    - the quoted endpoint is not the primary one;
    - a non-inferiority endpoint missed (that says the drug is not as good as another
      drug, not that it fails: CagriSema's REDEFINE 4);
    - the document reports other trials' results as well (Biogen's release carried a
      win and two misses, and the reader records one outcome a document; a release
      read study by study is put to this test one study at a time, ``study_tie``);
    - a Phase 2 result from a Phase 2/3 study, whose Phase 3 part goes on (ICONIC-CD);
    - the study the reader names is not this catalyst's;
    - and everything hold_reason reads from the words.
    """
    analysis = row.get("analysis")
    if analysis in _PARTS_OF and not gate_names_part(cat_title, [analysis]):
        return f"the reader reports {_PARTS_OF[analysis]}, not the study's final result"
    if row.get("endpoint_role") in ("secondary", "other"):
        return f"the quoted result is a {row['endpoint_role']} endpoint, not the primary"
    if row.get("design") == "non_inferiority" and row.get("outcome") == "negative":
        return "a non-inferiority endpoint missed, which is not a failure of the drug"
    if "other result" in str(row.get("asset_match") or ""):
        return "the document reports other trials' results as well"
    if cat_title and _SEAMLESS.search(cat_title) and str(row.get("phase") or "") == "2":
        return "a Phase 2 result from a Phase 2/3 study whose Phase 3 part goes on"
    named = (row.get("study_named") or "").strip()
    if named:
        own = {own_nct} if isinstance(own_nct, str) or own_nct is None else set(own_nct)
        mine = [s for s in studies_named(conn, company_id, named, None, None)]
        if mine and not any(s["nct_id"] in own for s in mine):
            return f"the reader names {named}, which is not this catalyst's study"
    return hold_reason(conn, company_id, row.get("quote"), row.get("lead"), own_nct, phase,
                       cat_title)


# A resolution a person has read and found wrong. Met and missed are never reopened by a
# rule (catalysts.py), and the ledger is append-only history that travels with
# data/history, so a wrong one is not deleted or edited: a person appends a ``reopened``
# row naming the resolution it overturns and why, and the catalyst goes back to pending.
# The overturned row stays on the ledger, still spends its evidence (no rule takes the
# same announcement again), and no rule closes the catalyst again on a result dated on or
# before the one overturned (``held_open``). The reopened row's event_date is that
# result's day, which is what the guard reads.
REOPENED = "reopened"
REOPEN_BASIS = ("a person read the evidence and found it was not this catalyst's result; "
                "the resolution it overturns stays on the ledger")


def tied_by_window(cat_alias: str = "cat") -> str:
    """SQL: the catalyst under ``cat_alias`` stands met or missed on the window rule or a
    tie by words alone, the two ties that are held for a person since 2026-12-08. Such a
    close made before then is not evidence for derived odds (pos_granular) until a
    person has read it: the newest standing met or missed resolution decides."""
    return (f"EXISTS (SELECT 1 FROM catalyst_resolutions w_ WHERE w_.catalyst_id = "
            f"{cat_alias}.id AND w_.outcome IN ('met', 'missed') AND w_.source = "
            f"'trial_readouts' AND (w_.basis LIKE 'an announced result for the same "
            f"company%' OR w_.basis LIKE '%singled out by tokens%') AND w_.id = (SELECT "
            f"MAX(x_.id) FROM catalyst_resolutions x_ WHERE x_.catalyst_id = {cat_alias}.id"
            f" AND x_.outcome IN ('met', 'missed')))")


def standing(alias: str = "res") -> str:
    """SQL: the resolution under ``alias`` has not been overturned by a later reopening."""
    return (f"NOT EXISTS (SELECT 1 FROM catalyst_resolutions o_ WHERE o_.catalyst_id = "
            f"{alias}.catalyst_id AND o_.outcome = '{REOPENED}' AND o_.id > {alias}.id)")


def held_queue(conn, today=None) -> list:
    """Results held for a person that nobody has answered, the oldest first.

    A hold is a result the reader found and would not tie to the gate by itself. It is
    answered when the catalyst is later closed met or missed or reopened, when a person
    marks it on the review list, or when the release it came from has since been read
    study by study (``review._read_per_study``). On 2026-12-26 the queue held 21 rows, 18
    of them more than two weeks old, and one was the gated study's own result
    (tulisokibart's ATLAS-UC, held 2026-12-16): nothing showed how long any had waited.
    Each row: {id, ticker, catalyst_id, title, basis, held_at, age_days}."""
    import datetime as dt

    import review
    today = today or dt.datetime.utcnow().date()
    out = []
    try:
        rows = conn.execute(
            f"""SELECT res.id, res.catalyst_id, res.basis, res.evidence, res.resolved_at,
                       res.event_date, co.ticker, c.title, c.description,
                       COALESCE(a.brand_name, a.generic_name) AS name
                  FROM catalyst_resolutions res JOIN catalysts c ON c.id = res.catalyst_id
                  JOIN companies co ON co.id = c.company_id
                  LEFT JOIN assets a ON a.id = c.asset_id
                 WHERE res.outcome = '{HELD}'
                   AND NOT EXISTS (SELECT 1 FROM catalyst_resolutions o
                                    WHERE o.catalyst_id = res.catalyst_id AND o.id > res.id
                                      AND o.outcome IN ('met', 'missed', '{REOPENED}'))
                 ORDER BY res.resolved_at, res.id""").fetchall()
    except sqlite3.Error:
        return []
    for r in rows:
        try:
            if conn.execute("SELECT 1 FROM reviews WHERE item_key = ?",
                            (f"resolution:{r['id']}",)).fetchone():
                continue
            if review._read_per_study(conn, r):
                continue
        except sqlite3.Error:
            pass
        try:
            held = dt.date.fromisoformat(str(r["resolved_at"])[:10])
        except ValueError:
            continue
        out.append({"id": r["id"], "ticker": r["ticker"], "catalyst_id": r["catalyst_id"],
                    "name": r["name"], "title": r["title"], "basis": r["basis"],
                    "event_date": r["event_date"], "held_at": str(r["resolved_at"])[:10],
                    "age_days": (today - held).days})
    return out


def held_open(conn, catalyst_id: int, event_date: str | None) -> bool:
    """True where a person reopened this catalyst and a rule now offers a result dated on
    or before the one they overturned. A result with no day (unknown, a slip) is not held:
    the window can still close on nothing."""
    if not event_date:
        return False
    row = conn.execute(
        "SELECT MAX(event_date) AS through FROM catalyst_resolutions"
        " WHERE catalyst_id = ? AND outcome = ?", (catalyst_id, REOPENED)).fetchone()
    through = row["through"] if row else None
    return bool(through) and str(event_date)[:10] <= str(through)[:10]


def reopen_row(conn, catalyst_id: int, evidence: str, event_date: str | None,
               today: dt.date, by_hand: bool = True) -> bool:
    """Append the reopening and put the catalyst back to pending. The suffix a resolve
    wrote on the description goes, so the registry number is the description again and a
    later result naming the study can find it. False where it was already reopened."""
    cur = conn.execute(
        """INSERT OR IGNORE INTO catalyst_resolutions
               (catalyst_id, outcome, event_date, resolved_at, source, evidence, basis,
                automated, dedupe)
           VALUES (?, ?, ?, ?, 'hand', ?, ?, 0, ?)""",
        (catalyst_id, REOPENED, event_date, today.isoformat(), evidence, REOPEN_BASIS,
         evidence))
    if cur.rowcount != 1:
        return False
    desc = conn.execute("SELECT description FROM catalysts WHERE id = ?",
                        (catalyst_id,)).fetchone()["description"]
    conn.execute("UPDATE catalysts SET status = 'pending', updated_at = ?, description = ?"
                 " WHERE id = ?",
                 (today.isoformat(), (desc or "").split(" | resolved ")[0] or None,
                  catalyst_id))
    return True


def reopen(db_path, catalyst_id: int, why: str, changed_by: str | None = None,
           today: dt.date | None = None) -> dict:
    """Overturn the standing met or missed on one catalyst, by hand, and undo the step it
    made to the asset's odds. Raises ValueError where there is nothing to reopen."""
    today = today or dt.date.today()
    why = (why or "").strip()
    if not why:
        raise ValueError("say why the resolution was wrong")
    conn = db.get_connection(db_path)
    try:
        cat = conn.execute("SELECT id, status, asset_id FROM catalysts WHERE id = ?",
                           (catalyst_id,)).fetchone()
        if cat is None:
            raise ValueError(f"no catalyst {catalyst_id}")
        if cat["status"] not in ("met", "missed"):
            raise ValueError(f"catalyst {catalyst_id} is {cat['status']}; only a met or "
                             "missed resolution is reopened")
        res = conn.execute(
            f"""SELECT * FROM catalyst_resolutions res WHERE catalyst_id = ?
                  AND outcome = ? AND {standing()} ORDER BY id DESC LIMIT 1""",
            (catalyst_id, cat["status"])).fetchone()
        if res is None:
            raise ValueError(f"catalyst {catalyst_id} has no standing {cat['status']} "
                             "resolution on the ledger")
        evidence = (f"{why} (overturns the {res['outcome']} read from "
                    f"{(res['evidence'] or res['source'] or '')[:240]})")
        reopen_row(conn, catalyst_id, evidence, res["event_date"], today)
        restored = undo_step(conn, catalyst_id, cat["asset_id"], why, changed_by,
                             res["event_id"] if "event_id" in res.keys() else None)
        conn.commit()
    finally:
        conn.close()
    return {"catalyst_id": catalyst_id, "overturned": dict(res), "evidence": evidence,
            "pos": restored}


def undo_step(conn, catalyst_id: int, asset_id, why: str, changed_by: str | None = None,
              event_key: str | None = None) -> dict | None:
    """Put back the odds a resolution's step replaced, where the asset still holds the
    stepped value. The step is found by the event it acted on (migration 125) or by the
    catalyst it resolved, so a step carried from the other book, which keeps both since
    2026-12-08, is undone as well as one made here. None where there is nothing to undo."""
    import assumptions as assumptions_module
    if asset_id is None:
        return None
    step = None
    if event_key:
        try:
            step = conn.execute(
                """SELECT old_value, old_source, old_note, new_value FROM assumption_edits
                    WHERE asset_id = ? AND key = 'pos' AND scenario = 'base'
                      AND indication_id IS NULL AND year IS NULL AND event_id = ?
                      AND reason = 'readout' ORDER BY id DESC LIMIT 1""",
                (asset_id, event_key)).fetchone()
        except sqlite3.OperationalError:
            step = None
    if step is None:
        step = conn.execute(
            """SELECT old_value, old_source, old_note, new_value FROM assumption_edits
                WHERE asset_id = ? AND key = 'pos' AND scenario = 'base'
                  AND indication_id IS NULL AND year IS NULL AND trigger_ref = ?
                  AND reason = 'readout' ORDER BY id DESC LIMIT 1""",
            (asset_id, f"catalyst:{catalyst_id}")).fetchone()
    if step is None or step["old_value"] is None:
        return None
    held = conn.execute(
        """SELECT value, source, region FROM assumptions WHERE asset_id = ? AND scenario = 'base'
              AND key = 'pos' AND indication_id IS NULL AND year IS NULL""",
        (asset_id,)).fetchone()
    if not held or not str(held["source"] or "").startswith(f"catalyst {catalyst_id} resolved "):
        return None
    assumptions_module.save(
        conn, asset_id,
        [{"indication_id": None, "region": held["region"], "scenario": "base", "key": "pos",
          "year": None, "value": step["old_value"],
          "source": step["old_source"] or f"catalyst {catalyst_id} reopened",
          "note": f"restored when catalyst {catalyst_id} was reopened: {why}"}],
        changed_by=changed_by, reason="correction",
        trigger_ref=f"catalyst:{catalyst_id}", event_id=event_key,
        rationale=f"catalyst {catalyst_id} reopened by hand: {why}")
    return {"from": held["value"], "to": step["old_value"]}


# A gate on whether the agency takes the filing, as distinct from whether it approves it.
# Read off the title, which is where the curated register says what a row is waiting on.
FILING_GATE = re.compile(r"\bfiling (?:decision|acceptance)\b|\bacceptance decision\b", re.I)
_ACCESSION = re.compile(r"/(\d{10})(\d{2})(\d{6})/")


def _accepted(conn, cat, lo: str) -> dict | None:
    """The decision date set for this asset on or after ``lo``, which is the acceptance.

    The FDA sets a PDUFA target action date when it files an application, and not
    before: a company that reports the date is reporting that the filing was taken.
    ``pdufa.py`` reads that sentence out of the filing and writes the PDUFA row with the
    filing as its source, so the row is the evidence and the filing's date is the day
    the market knew. The day is the filing's own (``pdufa_reads``), never the day the
    reader got to it: uniQure's acceptance was filed on 2026-11-02 and read on the 23rd.
    """
    for row in conn.execute(
            """SELECT id, expected_date, description, source_url, created_at FROM catalysts
                WHERE asset_id = ? AND catalyst_type = 'PDUFA' AND id <> ?
                  AND source_url IS NOT NULL AND expected_date > ?
                ORDER BY expected_date""",
            (cat["asset_id"], cat["id"], cat["expected_date"])):
        match = _ACCESSION.search(row["source_url"] or "")
        filed = None
        if match:
            read = conn.execute(
                "SELECT filed_date FROM pdufa_reads WHERE accession = ?",
                ("-".join(match.groups()),)).fetchone()
            filed = read["filed_date"] if read else None
        day = (filed or str(row["created_at"] or ""))[:10]
        if day and day >= lo:
            return {"id": row["id"], "decision_date": row["expected_date"], "day": day,
                    "dated_by": "the filing" if filed else "the day the row was read",
                    "url": row["source_url"], "sentence": row["description"]}
    return None


def _regulatory(conn, cat, window, today) -> str | None:
    lo, hi = _shift(window[0], -EARLY_DAYS), _shift(window[1], LATE_DAYS)
    approval = conn.execute(
        """SELECT approval_date, application_number, agency FROM approvals
            WHERE asset_id = ? AND approval_date BETWEEN ? AND ?
            ORDER BY approval_date LIMIT 1""", (cat["asset_id"], lo, hi)).fetchone()
    if approval:
        ev = f"{approval['agency'] or 'FDA'} approval {approval['application_number']} on {approval['approval_date']}"
        _record(conn, cat["id"], "met", "approvals", ev,
                f"an approval row for the asset between {lo} and {hi}", approval["approval_date"], today)
        _close(conn, cat["id"], "met", approval["approval_date"], today)
        return "met"
    if FILING_GATE.search(cat["title"] or ""):
        # The gate is the acceptance, and an acceptance is a fact a filing states. No
        # upper bound on the day: an agency that takes a filing late has still taken it.
        accepted = _accepted(conn, cat, lo)
        if accepted:
            ev = (f"{accepted['url']}: {accepted['sentence']}" if accepted["sentence"]
                  else accepted["url"])
            _record(conn, cat["id"], "met", "pdufa", ev,
                    f"the filing was accepted: a target action date of "
                    f"{accepted['decision_date']} was set for the asset (catalyst "
                    f"{accepted['id']}), dated by {accepted['dated_by']}",
                    accepted["day"], today)
            _close(conn, cat["id"], "met", accepted["day"], today)
            return "met"
    # Only a row that could be the same application: a drug can have two under review at once.
    successor = conn.execute(
        """SELECT later.id, later.expected_date FROM catalysts later
             JOIN catalysts this ON this.id = ?
            WHERE later.asset_id = ? AND later.catalyst_type = ? AND later.id <> this.id
              AND later.status = 'pending' AND later.expected_date > ?
              AND (this.asset_indication_id IS NULL OR later.asset_indication_id IS NULL
                   OR later.asset_indication_id = this.asset_indication_id)
            ORDER BY later.expected_date LIMIT 1""",
        (cat["id"], cat["asset_id"], cat["catalyst_type"], cat["expected_date"])).fetchone()
    if successor:
        ev = f"superseded by catalyst {successor['id']} at {successor['expected_date']}"
        _record(conn, cat["id"], "slipped", "calendar", ev,
                "a later pending row of the same kind for the same asset, and no other disease",
                None, today)
        _close(conn, cat["id"], "slipped", None, today)
        return "slipped"
    if _shift(window[1], GRACE_DAYS) < today.isoformat():
        _record(conn, cat["id"], "unknown", "calendar", None,
                f"no approval row and no successor {GRACE_DAYS} days after the window closed",
                None, today)
        _close(conn, cat["id"], "unknown", None, today)
        return "unknown"
    return None


_NCT = re.compile(r"NCT\d{8}")
_WORD = re.compile(r"[a-z][a-z0-9/-]{3,}")
# Words every trial description carries, which decide nothing between siblings.
_STOP = {"study", "trial", "phase", "participants", "patients", "adult", "adults",
         "efficacy", "safety", "tolerability", "evaluate", "assess", "versus", "with",
         "treatment", "placebo", "randomized", "none", "number", "neoplasms", "diseases",
         "disease", "cancer", "carcinoma", "compared", "investigate", "double-blind"}
MIN_SCORE = 2.0             # a sibling must carry this much weighted evidence
LEAD_RATIO = 2.0            # and twice the runner-up's, or the words did not decide it
RARE_DF = 40                # a word in this many trials or fewer counts in full
COMMON_WEIGHT = 0.25        # a word in more than that counts a quarter


def announcement_text(conn, readout: dict, fetch: bool = True, get=None) -> str:
    """The announcement's own words: its quote, plus the filing body stored for it or,
    fetched once and cached under section 'readout', the press release at its URL.

    A fetch is made with nothing pending on ``conn``: what the caller has written is
    committed first, and the page is committed as it is kept. The resolver holds one
    connection for its whole pass and writes from near its start (a standing hold's
    INSERT OR IGNORE opens the transaction even when it adds nothing), and the study
    reader cached page after page before its model reads; so each fetch, from EDGAR or a
    company's page through the reader service (up to two minutes), ran with the book's
    write lock held, and an edit in the terminal waited behind it (2026-12-25)."""
    parts = [readout.get("quote") or ""]
    body = conn.execute(
        "SELECT text FROM filing_sections WHERE accession = ? ORDER BY section = 'readout' DESC",
        (readout["accession"],)).fetchone()
    if body and body["text"]:
        parts.append(body["text"])
    elif fetch and readout.get("source_url"):
        if conn.in_transaction:
            conn.commit()
        try:
            form = conn.execute("SELECT form_type FROM filings WHERE accession = ?",
                                (readout["accession"],)).fetchone()
            if readout.get("source") == "press" and get is None:
                # A company release, not a filing: fetched the way the press reader
                # fetches it. The EDGAR agent is refused by astrazeneca.com, and a
                # refused fetch left the tie-break reading the quoted sentence alone,
                # which is why one AstraZeneca release fitted eleven catalysts.
                import press_readouts
                text = press_readouts._get(readout["source_url"])[:pdufa._MAX_CHARS]
            else:
                text, _read_from = trial_readouts.readout_text(
                    {"url": readout["source_url"],
                     "form_type": form["form_type"] if form else None},
                    get or trial_readouts._get)
        except Exception:                                      # noqa: BLE001
            text = ""
        if text:
            conn.execute(
                """INSERT OR IGNORE INTO filing_sections
                       (company_id, accession, form_type, filed_date, section, char_count, text)
                   VALUES (?, ?, ?, ?, 'readout', ?, ?)""",
                (readout.get("company_id"), readout["accession"],
                 form["form_type"] if form else None, readout.get("event_date"),
                 len(text), text))
            conn.commit()
            parts.append(text)
    return " ".join(parts)


def trial_tokens(trial) -> set:
    """The words that describe one trial and might distinguish it from its siblings."""
    if not trial:
        return set()
    text = " ".join(str(trial[k] or "") for k in ("title", "conditions", "primary_outcome")
                    if k in trial.keys())
    try:
        mesh = json.loads(trial["mesh_terms"] or "{}") if "mesh_terms" in trial.keys() else {}
        text += " " + " ".join(m.get("term", "") for m in (mesh.get("meshes") or []))
    except (ValueError, TypeError, AttributeError):
        pass
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


def _rare(conn, words: set) -> set:
    """The words that appear in RARE_DF trials or fewer across the whole register.

    "rectal" and "dmmr/msi-h" name a study; "advanced", "survival" and "review" are in
    hundreds of them and decide nothing, so a hit on one of those is worth a quarter."""
    rare = set()
    for w in words:
        n = conn.execute(
            "SELECT COUNT(*) FROM trials WHERE lower(title || ' ' || COALESCE(conditions, '')"
            " || ' ' || COALESCE(primary_outcome, '')) LIKE ?", (f"%{w}%",)).fetchone()[0]
        if n <= RARE_DF:
            rare.add(w)
    return rare


# Twins: two studies of one drug run in parallel and reported as one result. More than
# two, or two due a season apart, is a programme list, not a pair: AstraZeneca's Saphnelo
# release of 2025-09-17 named five studies due between 2025 and 2028, and the first twin
# rule closed all five met on it.
MAX_TWINS = 2
TWIN_DAYS = 90


def _days_apart(first: str, last: str) -> int:
    """Days between two registry dates, a month-only date read as its first day; two
    dates that cannot be read are treated as far apart, which is the cautious reading."""
    try:
        a = dt.date.fromisoformat(first if len(first) >= 10 else first + "-01")
        b = dt.date.fromisoformat(last if len(last) >= 10 else last + "-01")
    except ValueError:
        return TWIN_DAYS + 1
    return abs((b - a).days)


def _due_on(sibling: dict, day: str | None) -> bool:
    """Whether the announcement's day falls in this sibling's own window, widened as the
    readout tier widens it."""
    window = date_window(sibling.get("expected_date")) if sibling.get("expected_date") else None
    if not window or not day:
        return False
    return _shift(window[0], -EARLY_DAYS) <= day[:10] <= _shift(window[1], LATE_DAYS)


def disambiguate(conn, siblings: list, text: str, event_date: str | None = None) -> tuple:
    """(winning catalyst ids, how, evidence) for an announcement fitting several.

    NCT first: a named trial that is a pending sibling wins outright, and where the
    announcement names several siblings they all do. Phase 3 programmes are commonly
    run as twins and announced as one result: Novartis's REMODEL-1 and REMODEL-2 read
    out in a single release, and an announcement carrying one outcome for the trials it
    names is a result for each of them. Named trials that are none of the siblings mean
    the announcement is about something else. Then the
    registry's words. A word two siblings share cannot tell them apart, so any word in
    more than one sibling is dropped, not only the words in all of them: GSK's rectal
    and head-and-neck studies both say "locally advanced" and "dostarlimab", and keeping
    those let the runner-up score eight against the winner's twelve. What is left is
    weighted by rarity across the register, and a sibling must reach MIN_SCORE and
    LEAD_RATIO times the runner-up, or nothing is decided.
    """
    low = text.lower()
    named = set(_NCT.findall(text))
    if named:
        hits = [s for s in siblings if s["nct"] in named]
        if len(hits) > 1:
            dates = sorted(str(h.get("expected_date") or "") for h in hits)
            if len(hits) > MAX_TWINS or _days_apart(dates[0], dates[-1]) > TWIN_DAYS:
                due = [h for h in hits if _due_on(h, event_date)]
                if len(due) == 1:
                    return [due[0]["id"]], "nct", (f"the announcement names {len(hits)} of the drug's "
                                                   f"studies; only {due[0]['nct']} was due when it was made")
                return [], "ambiguous", (f"the announcement names {len(hits)} of the drug's studies, "
                                         f"due across {dates[0]} to {dates[-1]}, and {len(due)} of them "
                                         f"were due when it was made")
        if hits:
            listed = ", ".join(sorted(h["nct"] for h in hits))
            together = ", read out together" if len(hits) > 1 else ""
            return [h["id"] for h in hits], "nct", f"the announcement names {listed}{together}"
        return [], "elsewhere", (f"the announcement names {', '.join(sorted(named))}, "
                                 f"none of them a pending catalyst")
    counts: dict = {}
    for s in siblings:
        for w in s["tokens"]:
            counts[w] = counts.get(w, 0) + 1
    shared = {w for w, n in counts.items() if n > 1}
    candidates = {w for s in siblings for w in s["tokens"] - shared if w in low}
    rare = _rare(conn, candidates) if candidates else set()
    scored = []
    for s in siblings:
        found = sorted(w for w in s["tokens"] - shared if w in low)
        weight = sum(1.0 if w in rare else COMMON_WEIGHT for w in found)
        scored.append((weight, s, [w for w in found if w in rare] + [w for w in found if w not in rare]))
    scored.sort(key=lambda x: -x[0])
    top = scored[0] if scored else None
    runner = scored[1][0] if len(scored) > 1 else 0.0
    if top and top[0] >= MIN_SCORE and top[0] >= LEAD_RATIO * max(runner, COMMON_WEIGHT):
        return [top[1]["id"]], "tokens", (f"the announcement carries {', '.join(top[2][:6])}, "
                                          f"which of the {len(siblings)} fit only {top[1]['nct']}")
    return [], "ambiguous", (f"the announcement's words fit {len(siblings)} pending "
                             f"catalysts and single out none")


def _sibling_rows(conn, cat, phase) -> list:
    """The pending catalysts an announcement for this drug and phase could fit, and the
    row under test itself whatever its status: on the second pass that row is unknown,
    and judging the announcement against its future siblings alone, as the first
    version did, left argenx's ADAPT OCULUS result fitting five studies and settling
    none, with the one it was for not even in the set."""
    out = []
    for r in conn.execute(
            """SELECT c.id, c.description AS nct, c.status, c.title AS cat_title,
                      COALESCE(c.guided_date, c.expected_date) AS expected_date, t.title,
                      t.conditions, t.primary_outcome, t.mesh_terms
                 FROM catalysts c LEFT JOIN trials t ON t.nct_id = c.description
                WHERE c.company_id = ? AND c.asset_id IS ? AND c.catalyst_type = 'data readout'
                  AND (c.status = 'pending' OR c.id = ?)""",
            (cat["company_id"], cat["asset_id"], cat["id"])):
        # The phase is the catalyst's own title ("Phase 3, Vyvgart Hytrulo"); the trial's
        # registry title rarely states one, and reading it there admitted a Phase 2
        # study to the siblings of a Phase 3 result.
        if _phase_of(r["cat_title"]) in (phase, None):
            row = dict(r)
            row["tokens"] = trial_tokens(r)
            out.append(row)
    return out


def _siblings(conn, cat, phase) -> int:
    """How many pending catalysts the company has for the same asset at the same phase.

    A readout is matched on company, drug and phase and carries no trial id, so where
    the company runs two Phase 2 studies of one drug the announcement fits both. GSK
    had three pending Jemperli Phase 2 readouts and one announced result. Resolving all
    three on it would be wrong twice; resolving one at random would be wrong in a way no
    one could see. So an announcement that fits more than one pending catalyst resolves
    none, and the ambiguity is left for the registry move or the grace period.
    """
    n = 0
    for r in conn.execute(
            """SELECT title FROM catalysts WHERE company_id = ? AND asset_id IS ?
                  AND catalyst_type = 'data readout' AND (status = 'pending' OR id = ?)""",
            (cat["company_id"], cat["asset_id"], cat["id"])):
        if _phase_of(r["title"]) == phase:
            n += 1
    return n


def _read_blank(conn, cat, lo, hi) -> tuple:
    """(count, first accessions) of the company's filings inside the window that the
    reader has on file as stating no Phase 2 or 3 result. They cannot score the
    catalyst, but they are where its result would be if it was announced, so the record
    names them: a person can check one, and ``trial_readouts.reread`` reads them again
    with their exhibits, which is how an unknown is later overturned."""
    rows = [r["accession"] for r in conn.execute(
        """SELECT accession FROM trial_readouts
            WHERE company_id = ? AND COALESCE(outcome, '') NOT IN ('positive', 'negative')
              AND event_date BETWEEN ? AND ? ORDER BY event_date""",
        (cat["company_id"], lo, hi))]
    return len(rows), rows[:3]


def _readout(conn, cat, window, today, fetch=True, get=None, announced_only=False) -> list | None:
    """The outcomes recorded for this catalyst's turn, one per row closed, or None.

    A list rather than one value because an announcement that names twin studies closes
    both at once, and each is a scored call. ``announced_only`` is the second pass over
    rows already closed unknown: only an announced result can overturn one, so the
    registry and grace tiers are skipped."""
    late = late_days(conn, cat)
    lo, hi = _shift(window[0], -EARLY_DAYS), _shift(window[1], late)
    # A result the source pins to this trial by its NCT id, the registry's own record
    # of a stop for futility, needs no matching on drug or phase and no window: it is
    # about this study and nothing else.
    if cat["description"] and str(cat["description"]).startswith("NCT"):
        for r in conn.execute(
                """SELECT * FROM trial_readouts
                    WHERE nct_id = ? AND outcome IN ('positive', 'negative')
                    ORDER BY event_date LIMIT 1""", (cat["description"],)):
            if COHORT.search(r["quote"] or "") or held_open(conn, cat["id"], r["event_date"]):
                break
            outcome = "met" if r["outcome"] == "positive" else "missed"
            # The registry's own record of a stop is the trial's end, an interim stop for
            # futility included: it is not part of a study, and it names no other.
            why = None if r["source"] == "registry" else tie_hold(
                conn, cat["company_id"], dict(r), cat["description"].split(" | ")[0],
                _phase_of(cat["title"]), cat["title"])
            if why:
                if _record(conn, cat["id"], HELD, f"trial_readouts:{r['source']}",
                           f"readout {r['accession']}: {outcome}, held: {why}",
                           "a result the source pins to this trial, held for a person: "
                           + why, r["event_date"], today):
                    return [HELD]
                return None
            _record(conn, cat["id"], outcome, f"trial_readouts:{r['source']}",
                    f"readout {r['accession']}: {(r['quote'] or '')[:160]}",
                    "a result the source pins to this trial by its registry id; dated by "
                    "the source's own record, which can follow the event", r["event_date"], today)
            _close(conn, cat["id"], outcome, r["event_date"], today)
            return [outcome]
    phase = _phase_of(cat["title"])
    names = _names(conn, cat["asset_id"])
    ambiguous = cat["asset_id"] is not None and _siblings(conn, cat, phase) > 1
    for r in conn.execute(
            """SELECT * FROM trial_readouts
                WHERE company_id = ? AND outcome IN ('positive', 'negative')
                  AND event_date BETWEEN ? AND ? ORDER BY event_date""",
            (cat["company_id"], lo, hi)):
        if phase is not None and r["phase"] is not None and int(r["phase"]) != phase:
            continue
        if not _drug_matches(r["drug"], names, cat["title"]):
            continue
        if COHORT.search(r["quote"] or "") or held_open(conn, cat["id"], r["event_date"]):
            continue
        # One announcement is one result. Once it has closed a catalyst, or been read
        # and found to fit none, it is spent: the sibling left pending after twins were
        # named must not take it as its own on a later turn.
        already = conn.execute(
            "SELECT 1 FROM catalyst_resolutions WHERE evidence LIKE ? LIMIT 1",
            (readout_like(r['accession']),)).fetchone()
        if already:
            continue
        if ambiguous:
            siblings = _sibling_rows(conn, cat, phase)
            text = announcement_text(conn, dict(r, company_id=cat["company_id"]), fetch, get)
            winners, how, why = disambiguate(conn, siblings, text, r["event_date"])
            if announced_only and winners and cat["id"] not in winners:
                # The second pass asks one question, whether this closed row's result
                # was announced. An announcement that fits a pending sibling better is
                # that sibling's to take on its own turn, when its window has closed;
                # closing it from here settled a 2027 study on a 2025 release.
                continue
            if not winners:
                _record(conn, cat["id"], how, "trial_readouts",
                        f"readout {r['accession']}: {why}",
                        "an announced result read against the pending catalysts it could "
                        "fit, by the trial numbers it names and then by the registry's own "
                        "words for each", r["event_date"], today)
                # Recorded, and passed over: a window can hold two results for one
                # drug, and argenx's October CIDP release fitting six Vyvgart studies
                # must not stop the February ADAPT OCULUS release, this row's own,
                # from being read.
                continue
            outcome = "met" if r["outcome"] == "positive" else "missed"
            basis = ("one of several pending catalysts, singled out by " + how
                     if len(winners) == 1 else
                     "several pending catalysts named together in one announcement, "
                     "which carries one result for all of them")
            # Singled out by the registry's words, not by a name: the weakest tie, so it
            # is recorded and held for a person (2026-12-08). By number, it still closes
            # unless the guard holds it.
            hold = ("the announcement was matched to this study by its words, not by "
                    "its name or registry number" if how == "tokens" else
                    tie_hold(conn, cat["company_id"], {**dict(r), "lead": text},
                             {s["nct"] for s in siblings if s["id"] in winners},
                             phase, cat["title"]))
            if hold:
                for winner in winners:
                    _record(conn, winner, HELD, "trial_readouts",
                            f"readout {r['accession']}: {outcome}, held: {hold}",
                            basis + "; held for a person: " + hold, r["event_date"], today)
                return [HELD] * len(winners)
            for winner in winners:
                _record(conn, winner, outcome, "trial_readouts",
                        f"readout {r['accession']}: {r['drug']} Phase {r['phase']} {r['outcome']} "
                        f"on {r['event_date']}; {why}", basis, r["event_date"], today)
                _close(conn, winner, outcome, r["event_date"], today)
            # The outcomes are the winners' whichever sibling's turn found them: the loop
            # skips a row closed earlier in the run, so each is counted exactly once here.
            return [outcome] * len(winners)
        # The window rule: the same company, phase and drug inside the study's window,
        # with no name tying the result to this study. Until 2026-12-08 it closed the
        # catalyst; a read of its closures against their studies found half quoted a
        # sentence about a different study, so it now records what it would have done
        # and holds it for a person. A result that names its study is closed by the
        # named path (_named_results), whatever the window.
        outcome = "met" if r["outcome"] == "positive" else "missed"
        ev = (f"readout {r['accession']}: {r['drug']} Phase {r['phase']} {r['outcome']} "
              f"on {r['event_date']}; would close {outcome}, held")
        if _record(conn, cat["id"], HELD, "trial_readouts", ev, WINDOW_BASIS,
                   r["event_date"], today):
            return [HELD]
        return None
    if announced_only:
        return None
    # A result held for a person is waiting on a ruling: the window has an announcement
    # in it, so it is not closed unknown for want of one.
    if conn.execute("SELECT 1 FROM catalyst_resolutions WHERE catalyst_id = ? AND outcome = ?"
                    " LIMIT 1", (cat["id"], HELD)).fetchone():
        return None
    # The registry moved the date: an event on a row that stays pending.
    if cat["description"] and str(cat["description"]).startswith("NCT"):
        trial = conn.execute(
            "SELECT primary_completion_date, overall_status FROM trials WHERE nct_id = ?",
            (cat["description"],)).fetchone()
        due = trial["primary_completion_date"] if trial else None
        if due and str(due)[:10] > window[1]:
            ev = f"registry primary completion moved to {str(due)[:10]}"
            if _record(conn, cat["id"], "slipped", "registry", ev,
                       "the trial's completion date now sits past the catalyst's window", None, today):
                return ["slipped"]
            return None
    if _shift(window[1], max(GRACE_DAYS, late)) < today.isoformat():
        n_blank, first = _read_blank(conn, cat, lo, hi)
        if n_blank:
            more = f" and {n_blank - len(first)} more" if n_blank > len(first) else ""
            ev = (f"{n_blank} of the company's filings inside the window were read and "
                  f"state no Phase 2 or 3 result: {', '.join(first)}{more}")
            basis = ("the company filed inside the window and the reader found no "
                     "result in what it read; a second reading with the exhibit can "
                     "still overturn this")
        else:
            ev = None
            basis = (f"no announced result and no registry move {GRACE_DAYS} days after "
                     f"the window closed")
        _record(conn, cat["id"], "unknown", "calendar", ev, basis, None, today)
        _close(conn, cat["id"], "unknown", None, today)
        return ["unknown"]
    return None


# A result that names its study is read against that study whatever the registry's date
# for it (_named_results). Looked for among the results of the last two months, and taken
# up to a year after the study's window, never before the study started.
# As far back as a completed study is gated (catalysts.COMPLETED_GATE_DAYS): a study
# first gated after it completed must still find the result announced before its gate
# existed. At 60 days SHASTA-3, SHASTA-4 and Lp(a)HORIZON, gated on 2026-12-09, were
# closed unknown with their August and September results unread.
NAMED_LOOKBACK_DAYS = 180
NAMED_LATE_DAYS = 365
_SEAMLESS = re.compile(r"\bPhase\s*2\s*/\s*3\b", re.I)


def _acronym_found(acronym: str, text: str) -> bool:
    """Whether the announcement names the study by its acronym. Matched whole, and only
    where the announcement writes it in capitals or as the registry does: "Empassion" is
    registered and "EMPASSION" announced, while a study called RECLAIM must not be
    found in the word "reclaim"."""
    acr = (acronym or "").strip()
    if len(acr) < 4:
        return False
    # A hyphen may be spaced: Arrowhead's page reads "SHASTA -3 and SHASTA -4".
    pattern = re.escape(acr).replace(r"\-", r"\s*-\s*")
    for m in re.finditer(rf"(?<![A-Za-z0-9-]){pattern}(?!-?[A-Za-z0-9])", text, re.I):
        found = m.group(0)
        letters = re.sub(r"[^A-Za-z]", "", found)
        if re.sub(r"\s+", "", found) == re.sub(r"\s+", "", acr) or (letters and letters.isupper()):
            return True
    return False


def studies_named(conn, company_id: int, text: str, drug: str | None = None,
                  phase: int | None = None) -> list[dict]:
    """The company's registered studies an announcement names, by NCT number or by
    acronym, with a numbered sibling the book does not hold counted as one more: a
    release on RECHARGE-1 and RECHARGE-2 names two studies even where only RECHARGE-2
    is registered here. Given ``drug``, only that drug's studies: argenx's EMPASSION
    release names ARDA+ in its background, a study of another drug, and that is not a
    second result."""
    named, seen = [], set()
    ncts = set(_NCT.findall(text or ""))
    import landed_readouts
    curated = landed_readouts.curated_names()
    for t in conn.execute(
            # Completed studies too: a release follows the primary completion by weeks,
            # often after the registry has closed the study, and SHASTA-3 or ATTAIN-OSA
            # named in a headline matched nothing while only running studies were read.
            """SELECT t.nct_id, t.acronym, t.asset_id, t.title, t.phase FROM trials t
                WHERE t.sponsor_company_id = ?
                   OR t.asset_id IN (SELECT id FROM assets WHERE owner_company_id = ?)
               UNION ALL
               SELECT ct.nct_id, ct.acronym, ct.asset_id, ct.title, ct.phase
                 FROM completed_trials ct
                WHERE (ct.sponsor_company_id = ?
                       OR ct.asset_id IN (SELECT id FROM assets WHERE owner_company_id = ?))
                  AND NOT EXISTS (SELECT 1 FROM trials t2 WHERE t2.nct_id = ct.nct_id)""",
            (company_id, company_id, company_id, company_id)):
        if phase is not None and t["phase"]:
            # A study at a lower phase than the result is background, not a second
            # result: EMPASSION's release names ARDA+, empasiprubart's Phase 2 extension.
            top = max((int(x) for x in re.findall(r"\d", t["phase"])), default=None)
            if top is not None and top < phase:
                continue
        if drug is not None and not (t["asset_id"] is not None and _drug_matches(
                drug, _names(conn, t["asset_id"]), t["title"])):
            continue
        # The registry's acronym, or a name the company uses that the registry does not
        # carry (data/study_names.csv): GSK's B-Well 1 and 2 have no acronym registered.
        # Not an acronym that spells the disease from the study's own title: Summit's
        # NCT06928389 is registered as "NSCLC", so every ivonescimab lung release named it
        # and the release of 2026-09-22 was held as naming six studies.
        import study_outcomes
        registered = t["acronym"]
        if registered and study_outcomes.descriptive(registered, t["title"]):
            registered = None
        called = [registered] + curated.get(t["nct_id"], [])
        hit = next((c for c in called if c and _acronym_found(c, text or "")), None)
        if t["nct_id"] in ncts or hit:
            if t["nct_id"] not in seen:
                seen.add(t["nct_id"])
                named.append({"nct_id": t["nct_id"], "acronym": registered or hit,
                              "asset_id": t["asset_id"]})
    extra = []
    for t in named:
        acr = (t["acronym"] or "").strip()
        # The stem before the number, whether joined by a hyphen or a space ("B-Well 1"):
        # left with its space, "B-Well 1" read as a second study called "B-WELL -1".
        stem = re.sub(r"[-\s]*\d+$", "", acr).strip()
        if stem and stem != acr:
            for m in re.finditer(rf"(?<![A-Za-z0-9]){re.escape(stem)}[-\s]?(\d+)\b",
                                 text or "", re.I):
                label = f"{stem}-{m.group(1)}".upper()
                if _bare(label) != _bare(acr) and label not in extra and not any(
                        _bare(n["acronym"] or "") == _bare(label) for n in named):
                    extra.append(label)
    return named + [{"nct_id": None, "acronym": e, "asset_id": None} for e in extra]


def _bare(name: str) -> str:
    """A study name without case, spaces or hyphens: "B-Well 1" and "B-WELL-1" are one."""
    return re.sub(r"[\s-]", "", name or "").upper()


def _hold_several(conn, r: dict, named: list, today: dt.date) -> list:
    """Hold for a person each study a release names, where it names several.

    The reader records one outcome a release, so a release on several studies cannot
    close them: Arrowhead's of 2026-08-30 reported SHASTA-3 and SHASTA-4 and named MUIR-3,
    and Biogen's carried a win and two misses. Skipped silently, as they were, the three
    Arrowhead readouts were closed unknown by the window rule once they were gated.
    Held, each is on the review list (review.py) with the release that names it, and a
    person records which it settled. Only the drug's own studies with a gate open."""
    labels = ", ".join(n["acronym"] or n["nct_id"] for n in named if n.get("nct_id")
                       or n.get("acronym"))
    outcome = "met" if r["outcome"] == "positive" else "missed"
    held = []
    for n in named:
        if not n.get("nct_id"):
            continue
        cat = conn.execute(
            "SELECT id, asset_id, title FROM catalysts WHERE company_id = ?"
            " AND catalyst_type = 'data readout' AND description = ?"
            " AND status IN ('pending', 'unknown')",
            (r["company_id"], n["nct_id"])).fetchone()
        if cat is None or not _drug_matches(r["drug"], _names(conn, cat["asset_id"]),
                                            cat["title"]):
            continue
        if held_open(conn, cat["id"], r["event_date"]):
            continue
        if _record(conn, cat["id"], HELD, "trial_readouts",
                   f"readout {r['accession']}: {outcome}, held: the release names "
                   f"{len(named)} studies ({labels})",
                   "an announcement that names several studies of the drug; the reader "
                   "records one outcome a release, so a person says which it settles",
                   r["event_date"], today):
            held.append(HELD)
    return held


def _named_gate(conn, r: dict, cat: dict, quote: str | None) -> bool:
    """Whether a result that names this gate's study may be put to the tie at all: its
    drug, not an ongoing cohort, not a result a person overturned, not a lower phase,
    not the Phase 2 part of a Phase 2/3 study, inside a year of the window and not
    before the study started. The same tests for one study named or for each of several."""
    if not _drug_matches(r["drug"], _names(conn, cat["asset_id"]), cat["title"]):
        return False
    if COHORT.search(quote or "") or held_open(conn, cat["id"], r["event_date"]):
        return False
    phase = _phase_of(cat["title"])
    if r["phase"] is not None and phase is not None and int(r["phase"]) < phase:
        return False
    if _SEAMLESS.search(cat["title"] or "") and r["phase"] is not None and int(r["phase"]) == 2:
        return False
    window = window_of(cat)
    if window and r["event_date"] > _shift(window[1], NAMED_LATE_DAYS):
        return False
    started = conn.execute("SELECT start_date FROM trials WHERE nct_id = ?",
                           (cat["description"],)).fetchone()
    if started and started["start_date"] and r["event_date"] < started["start_date"]:
        return False
    return True


def study_tie(conn, r: dict, row: dict, own: set, phase: int | None,
              cat_title: str | None) -> str | None:
    """``tie_hold`` for one study of a release read study by study: the study's own
    sentence is the quote, its own read the analysis, endpoint and design, and the
    studies stated with the same outcome are its own. The release's opening and its
    count of other results are left out, since they are about the release, not the
    study. None where it may close."""
    return tie_hold(conn, r["company_id"],
                    {**r, "quote": row.get("quote"), "lead": None, "asset_match": None,
                     "outcome": row.get("outcome"), "study_named": row.get("study"),
                     "analysis": row.get("analysis"),
                     "endpoint_role": row.get("endpoint_role"), "design": row.get("design")},
                    own, phase, cat_title)


def stated_alike(per_study: dict, outcome: str | None) -> set:
    """The registered studies a release states with this outcome."""
    return {p["nct_id"] for p in per_study.values()
            if p["status"] == "stated" and p.get("nct_id") and p["outcome"] == outcome}


PER_STUDY_BASIS = ("an announced result read study by study: the release names several "
                   "studies of the drug and states this one's result in a sentence that "
                   "names it, and a second read by a different model agrees")


def _settle_several(conn, r: dict, named: list, per_study: dict, today: dt.date) -> list:
    """Each study a release names, settled on its own read (study_outcomes.py).

    A study whose result the release states, in a sentence that names it, with the
    second read agreeing, is put to the same tie a single result passes (``tie_hold``,
    with the sentence that names it as the quote) and closes. A study the release names
    without a result, or only in a restatement, closes nothing and is held for no one.
    Anything else is held for a person, study by study, with the reason. The studies
    another sentence of the release names with the same outcome are this one's company
    in the tie, so "A and B met" does not hold A for naming B."""
    label_of = {n.get("nct_id") or n.get("acronym"): (n.get("acronym") or n.get("nct_id"))
                for n in named}
    out = []
    for n in named:
        if not n.get("nct_id"):
            continue
        cat = conn.execute(
            """SELECT id, company_id, asset_id, title, description, expected_date,
                      guided_date, guided_confidence, status
                 FROM catalysts WHERE company_id = ? AND catalyst_type = 'data readout'
                  AND description = ? AND status IN ('pending', 'unknown')""",
            (r["company_id"], n["nct_id"])).fetchone()
        if cat is None:
            continue
        cat = dict(cat)
        row = per_study.get(n["nct_id"])
        label = label_of.get(n["nct_id"]) or n["nct_id"]
        if row is None:
            why = f"the release was read study by study and {label} was not among them"
        elif row["status"] in ("not_stated", "restated"):
            continue
        elif row["status"] != "stated":
            why = row.get("reason") or "the per-study read is held"
        else:
            why = None
        sentence = (row or {}).get("quote") or r["quote"]
        if not _named_gate(conn, r, cat, sentence):
            continue
        phase = _phase_of(cat["title"])
        outcome = ("met" if row and row.get("outcome") == "positive" else
                   "missed" if row and row.get("outcome") == "negative" else
                   (row or {}).get("outcome") or "unread")
        if why is None:
            why = study_tie(conn, r, row,
                            stated_alike(per_study, row["outcome"]) | {n["nct_id"]}, phase,
                            cat["title"])
        if why:
            if _record(conn, cat["id"], HELD, "trial_readouts",
                       # The outcome first, as every held readout writes it: the sizer
                       # reads ": met" and ": missed" there (sizer_events.py).
                       f"readout {r['accession']}: {outcome}, held: {label}: {why}",
                       "an announced result read study by study, held for a person: " + why,
                       r["event_date"], today):
                out.append(HELD)
            continue
        _record(conn, cat["id"], outcome, "trial_readouts",
                f"readout {r['accession']}: {r['drug']} Phase {r['phase']} {row['outcome']} "
                f"for {label} on {r['event_date']}; per study: {sentence[:160]}",
                PER_STUDY_BASIS, r["event_date"], today)
        _close(conn, cat["id"], outcome, r["event_date"], today)
        out.append(outcome)
    return out


def _named_results(conn, today: dt.date, fetch: bool = True, get=None) -> list:
    """Close the study a recent result names, whatever the registry's date for it.

    The window rule waits for a study's registry date to pass and then looks for a
    result from 120 days before it to 45 after. Registry dates are estimates, and a
    result outside them was never read: Novartis's RECHARGE-2 read out six months before
    its date, argenx's EMPASSION two months after, and both sat pending. So each result
    of the last two months is also read from the other side: where it names exactly one
    study of its own drug, by NCT number or acronym, that study is closed.

    By name only. Matching the announcement's words to a study, as the window rule does
    among a drug's siblings, was tried here first and closed four studies wrongly on
    2026-12-04: outside the window the words of a release's background are enough to
    pick a study, so a kidney result closed Vera's myasthenia gravis study and Summit's
    HARMONi-3 release closed HARMONi-7 and HARMONi-GI3. The window is what made the
    words safe, and a name is what makes a result safe without it.

    Where the announcement names several studies, each is settled on its own read
    (study_outcomes.py, ``_settle_several``): the reader records one outcome a release,
    Biogen's carried a win and two misses, so the release is read again study by study
    and a study closes only on a sentence that names it and states its result, with a
    second read agreeing. A release not yet read that way is held whole, as before
    (``_hold_several``). Held, and left to the results check (results_check.py) to name,
    where a Phase 2 result comes from a Phase 2/3 study, whose Phase 3 part goes on
    (J&J's ICONIC-CD).
    """
    import study_outcomes
    since = (today - dt.timedelta(days=NAMED_LOOKBACK_DAYS)).isoformat()
    out = []
    for r in [dict(x) for x in conn.execute(
            """SELECT * FROM trial_readouts
                WHERE outcome IN ('positive', 'negative') AND event_date >= ?
                ORDER BY event_date""", (since,))]:
        per_study = study_outcomes.rows_for(conn, r["accession"])
        # A release read study by study can close several studies, each on its own
        # sentence, so one closed is not the release spent: its siblings still open are
        # read on this turn too, and a closed one is passed by its own status.
        if not per_study and conn.execute(
                "SELECT 1 FROM catalyst_resolutions WHERE evidence LIKE ?"
                " AND outcome IN ('met', 'missed') LIMIT 1",
                (readout_like(r['accession']),)).fetchone():
            continue
        text = announcement_text(conn, r, fetch, get)
        named = studies_named(conn, r["company_id"], text, r["drug"] or "",
                              int(r["phase"]) if r["phase"] is not None else None)
        if len(named) > 1:
            out += (_settle_several(conn, r, named, per_study, today) if per_study
                    else _hold_several(conn, r, named, today))
            continue
        if not named or not named[0]["nct_id"]:
            continue
        cats = [dict(c) for c in conn.execute(
            """SELECT id, company_id, asset_id, title, description, expected_date,
                      guided_date, guided_confidence, status
                 FROM catalysts WHERE company_id = ? AND catalyst_type = 'data readout'
                  AND status IN ('pending', 'unknown')""", (r["company_id"],))]
        pick = [c for c in cats if c["description"] == named[0]["nct_id"]]
        how = (f"the announcement names {named[0]['acronym'] or named[0]['nct_id']} "
               "and no other study of the drug")
        if not pick:
            continue
        cat = pick[0]
        if not _named_gate(conn, r, cat, r["quote"]):
            continue
        phase = _phase_of(cat["title"])
        outcome = "met" if r["outcome"] == "positive" else "missed"
        why = tie_hold(conn, r["company_id"], {**r, "lead": r["lead"] or text},
                       cat["description"].split(" | ")[0], phase, cat["title"])
        if why:
            if _record(conn, cat["id"], HELD, "trial_readouts",
                       f"readout {r['accession']}: {outcome}, held: {why}",
                       "an announced result that names this study, held for a person: "
                       + why, r["event_date"], today):
                out.append(HELD)
            continue
        _record(conn, cat["id"], outcome, "trial_readouts",
                f"readout {r['accession']}: {r['drug']} Phase {r['phase']} {r['outcome']} "
                f"on {r['event_date']}; {how}",
                "an announced result that names this study, read whatever the registry's "
                "date for it, since registry dates are estimates", r["event_date"], today)
        _close(conn, cat["id"], outcome, r["event_date"], today)
        out.append(outcome)
    return out


def rekey_release_events(conn) -> int:
    """Give a resolution that cites a press release the release's own event.

    Until 2026-12-11 the reference pattern stopped at the first colon, so a close or hold
    cited to ``readout news:396:`` was keyed on "news": 13 resolutions carried the event
    ``filing:news`` and 11 none at all, so none of the 24 led back to the release it was
    read from. The pattern is fixed; this puts the rows already written on the right event,
    once, wherever the event is blank or that bogus key. It changes no outcome, date or
    value, and a reference no release in this book answers to is left as it is.
    """
    import events
    bogus = events.event_id(accession="news")
    fixed = 0
    for row in conn.execute(
            "SELECT id, evidence FROM catalyst_resolutions WHERE evidence LIKE 'readout news:%'"
            " AND (event_id IS NULL OR event_id = ?)", (bogus,)).fetchall():
        ref = _READOUT_REF.match(row["evidence"] or "")
        key = events.for_readout(conn, ref.group(1)) if ref else None
        if key:
            conn.execute("UPDATE catalyst_resolutions SET event_id = ? WHERE id = ?",
                         (key, row["id"]))
            fixed += 1
    return fixed


def resolve(db_path=None, today: dt.date | None = None, fetch: bool = True, get=None) -> dict:
    """Resolve every pending catalyst whose window has closed. Returns counts by outcome."""
    today = today or dt.date.today()
    counts = {"met": 0, "missed": 0, "slipped": 0, "unknown": 0, "open": 0, "overturned": 0,
              "named": 0, HELD: 0}
    # ``fetch`` lets the resolver read an announcement at its SEC URL where no body is
    # stored, once, and cache it; off in tests and anywhere a network call is unwanted.
    conn = db.get_connection(db_path)
    try:
        rekey_release_events(conn)            # once; changes no outcome (see its note)
        # First the results that name their study, whatever its registry date.
        for outcome in _named_results(conn, today, fetch, get):
            counts[outcome] += 1
            # A close by name; a study held for a person is counted as held alone.
            counts["named"] += outcome != HELD
        rows = [dict(r) for r in conn.execute(
            """SELECT id, company_id, asset_id, catalyst_type, expected_date, title,
                      description, guided_date, guided_confidence FROM catalysts
                WHERE status = 'pending' AND expected_date IS NOT NULL
                ORDER BY expected_date""")]
        for cat in rows:
            # A sibling resolved by an earlier announcement this run is closed already.
            if conn.execute("SELECT status FROM catalysts WHERE id = ?",
                            (cat["id"],)).fetchone()["status"] != "pending":
                continue
            window = window_of(cat)
            if not window or window[1] >= today.isoformat():
                continue
            if cat["catalyst_type"] in REGULATORY:
                got = [_regulatory(conn, cat, window, today)]
            elif cat["catalyst_type"] in READOUT:
                got = _readout(conn, cat, window, today, fetch, get)
            else:
                got = None
            for outcome in got or [None]:
                counts[outcome or "open"] += 1
        # Unknown is the one resolution that is not an observation: the window closed
        # with nothing read. A result labelled later, when the reader went back to the
        # filing with its exhibit, is the observation, and it overturns the unknown.
        # The unknown stays on the ledger beside it; the register's status moves.
        for cat in [dict(r) for r in conn.execute(
                """SELECT id, company_id, asset_id, catalyst_type, expected_date, title,
                          description, guided_date, guided_confidence FROM catalysts
                    WHERE status = 'unknown' AND catalyst_type IN ('data readout')
                      AND expected_date IS NOT NULL ORDER BY expected_date""")]:
            # (A registry termination also reaches here: an unknown row whose trial the
            # registry later shows stopped for futility is overturned to missed.)
            if conn.execute("SELECT status FROM catalysts WHERE id = ?",
                            (cat["id"],)).fetchone()["status"] != "unknown":
                continue
            window = window_of(cat)
            if not window:
                continue
            got = _readout(conn, cat, window, today, fetch, get, announced_only=True)
            for outcome in got or []:
                counts[outcome] += 1
                counts["overturned"] += outcome in ("met", "missed")
        conn.commit()
    finally:
        conn.close()
    return counts


def ledger(db_path=None, limit: int = 200) -> list[dict]:
    """The resolutions, newest first, each joined to its catalyst and company."""
    conn = db.get_connection(db_path)
    try:
        return [dict(r) for r in conn.execute(
            """SELECT r.*, c.catalyst_type, c.expected_date, c.title, c.status, co.ticker
                 FROM catalyst_resolutions r
                 JOIN catalysts c ON c.id = r.catalyst_id
                 JOIN companies co ON co.id = c.company_id
                ORDER BY r.resolved_at DESC, r.id DESC LIMIT ?""", (limit,))]
    finally:
        conn.close()
