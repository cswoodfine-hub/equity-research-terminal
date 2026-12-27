"""Results a company's own 10-Q or 10-K says it announced, whose study the book still
holds as a pending readout (2026-12-26).

AbbVie's AFFIRM (met, announced 2026-03-02) and CERVINO (met, 2026-09-03) sat pending
for months, priced as gates still to come, until a person read them and entered both by
hand (PR #76). AbbVie put both results on its newsroom and filed no 8-K for either, and
the book read its investor feed until 2026-12-11. Its 10-Qs said so plainly, under "Significant
Programs and Developments": "In September 2026, AbbVie announced positive topline
results from the Phase 3 CERVINO trial ...". Nothing read a 10-Q for results:
``trial_readouts`` reads the 8-Ks a company files under Regulation FD or Other events,
and ``press_readouts`` reads the releases whose headline carries a result.

This reads the MD&A the book already stores (``filing_sections``, section ``mdna``) of
each filer's newest 10-K and every 10-Q filed after it. The newest 10-Q alone is not
enough: many companies' 10-Qs tell only their own quarter, and Bristol's first-quarter
10-Q was the only one to carry its alpha-thalassemia result of February.

- A sentence counts where it says, in the past tense, that a result was announced,
  reported or presented, or that a study met or did not meet its primary endpoint
  (``states_result``). A statement of timing ("we expect topline data in 2027") does not.
- The study is named as the resolver names one (``catalyst_outcomes.studies_named``): by
  registry number, by the registry's acronym written in capitals or as registered, or by
  a name in ``data/study_names.csv``. In the sentence, or, where the sentence points back
  ("The study did not meet its primary endpoint"), in the sentence before it.
- Named: each such study whose data readout is pending, with no standing met or missed
  resolution, no result entered by hand in ``data/announced_readouts.csv`` and no reading
  of a person in ``data/settled_results.csv`` that answers this filing (``_accounted``).

It is a lead, like a pulse item (``results_check.unconfirmed``): it closes nothing and
moves no value. It points a person to the filing's sentence, which gives the month of
the company's own release; the release is what a result is entered from. A false lead is
answered on ``data/settled_results.csv`` with the filing as the release and the sentence
as the quote, so the next 10-Q repeating it stays answered. A sentence about part of a
study (an interim look, a cohort, a dose-escalation portion; ``catalyst_outcomes.PARTIAL``)
is still named, and says so.

Reads; never writes, and never fetches.

    backend/.venv/bin/python backend/filed_results.py [TICKER ...]          # the leads
    backend/.venv/bin/python backend/filed_results.py --all [TICKER ...]    # every result
"""

from __future__ import annotations

import re

import catalyst_outcomes as C

FORMS = ("10-K", "10-Q")

# Past tense only: a 10-Q's MD&A says what the company expects as often as what it did.
# "Announced the initiation", "announced the submission" and "reported net revenues"
# carry no result or name no study.
_SAID = re.compile(
    r"\b(?:announced|reported|presented|shared|disclosed|released)\b[^.;]{0,80}?"
    r"\b(?:results?|data|read-?outs?)\b"
    r"|\b(?:met|achieved|reached|missed)\b[^.;]{0,40}?\bprimary\b"
    r"|\b(?:did not|didn't|failed to)\s+(?:meet|achieve|reach|demonstrate|show)\b"
    r"|\b(?:demonstrated|showed|achieved)\b[^.;]{0,60}?\bstatistically significant\b"
    r"|\b(?:was|were) not statistically significant\b",
    re.I)
# A plan between the verb and the result is a plan: "announced plans to present data".
_PLANNED = re.compile(r"\b(?:plans?|expects?|intends?|anticipates?|will|would|to "
                      r"(?:present|report|share|announce|release))\b", re.I)
# Read before the positive words, which a miss carries too: Exelixis's STELLAR-303 showed
# "a non-statistically significant trend in OS".
_NEGATIVE = re.compile(
    r"\b(?:did not|didn't|failed to)\s+(?:meet|achieve|reach|demonstrate|show)\b|\bmissed\b"
    r"|\b(?:not|no|non)[- ]statistically significant\b", re.I)
_POSITIVE = re.compile(r"\bpositive\b|\bmet\b|\bachieved\b|\bstatistically significant\b"
                       r"|\bsuccessful(?:ly)?\b", re.I)
# A sentence that points back to the study the one before it names.
_BACK = re.compile(r"^\W*(?:the|this|that|these|both|each|its|it)\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'\u201c\u2022\u25cf\u25e6\u25aa])")
_BROKEN = re.compile(r"\n[\n \t]*(?=[a-z(])")
_BULLET = re.compile(r"^[\u2022\u25cf\u25e6\u25aa\u25a0]\s*")
_NCT = re.compile(r"NCT\d{8}")
CTGOV = "https://clinicaltrials.gov/study/"


def clean(text: str | None) -> str:
    """The MD&A as the sentences are read from it: a line broken inside a sentence is
    joined (Vertex's MD&A breaks lines mid-sentence), and the non-breaking hyphen and
    space a filing uses are made plain, so "SUCCESSOR\u20111" is the registry's
    SUCCESSOR-1."""
    text = ((text or "").replace("\u2011", "-").replace("\u2010", "-")
            .replace("\xa0", " "))
    return _BROKEN.sub(" ", text)


def states_result(sentence: str) -> bool:
    """Whether the sentence says a result was announced, or that a study met or missed
    its primary endpoint, and not that one is planned."""
    if re.match(r"\W*if\b", sentence, re.I):
        return False
    return any(not _PLANNED.search(m.group(0)) for m in _SAID.finditer(sentence))


def reading(passage: str) -> str | None:
    """"negative", "positive", or None where the words do not say."""
    if _NEGATIVE.search(passage):
        return "negative"
    if _POSITIVE.search(passage):
        return "positive"
    return None


def statements(text: str, names=None):
    """(sentence, the sentence before it, the sentence after it where that one points
    back to it) for each sentence that states a result, paragraph by paragraph. A bullet
    is a paragraph: the sentence before is never another bullet's. Given ``names``
    (lower-cased), only a sentence that carries one, or whose sentence before does."""
    return _statements(clean(text), names)


def _statements(text: str, names=None):
    for para in text.split("\n"):
        if names is not None and not _carries(para, names):
            continue
        parts = [_BULLET.sub("", re.sub(r"\s+", " ", s).strip())
                 for s in _SENTENCE.split(para) if s.strip()]
        parts = [s for s in parts if s]
        for i, s in enumerate(parts):
            before = parts[i - 1] if i else ""
            if names is not None and not (_carries(s, names) or _carries(before, names)):
                continue
            if not states_result(s):
                continue
            after = parts[i + 1] if i + 1 < len(parts) and _BACK.match(parts[i + 1]) else ""
            yield s, before, after


def _carries(text: str, names) -> bool:
    low = text.lower()
    return any(n in low for n in names)


def documents(conn, company_id: int) -> list[dict]:
    """The MD&A of the company's newest 10-K and of every 10-Q filed after it (every
    10-Q on file where no 10-K is), newest first."""
    rows = [dict(r) for r in conn.execute(
        """SELECT s.accession, s.form_type, s.filed_date, s.text, f.url
             FROM filing_sections s LEFT JOIN filings f ON f.accession = s.accession
            WHERE s.company_id = ? AND s.section = 'mdna' AND s.form_type IN (?, ?)
            ORDER BY s.filed_date DESC, s.id DESC""", (company_id, *FORMS))]
    annual = next((r for r in rows if r["form_type"] == "10-K"), None)
    keep = [r for r in rows if r["form_type"] == "10-Q"
            and (annual is None or (r["filed_date"] or "") > (annual["filed_date"] or ""))]
    if annual is not None:
        keep.append(annual)
    for r in keep:
        r["url"] = r["url"] or f"edgar:{r['accession']}"
    return sorted(keep, key=lambda r: r["filed_date"] or "", reverse=True)


def gates(conn, company_id: int) -> dict:
    """{registry number: [pending data readouts of the company]}. A derived readout is
    keyed on its trial; a curated one names its study in its description, and one that
    names two studies is left out, since it cannot say which."""
    out: dict = {}
    for r in conn.execute(
            """SELECT id, title, description, source_url, expected_date, guided_date
                 FROM catalysts
                WHERE company_id = ? AND catalyst_type = 'data readout'
                  AND COALESCE(status, 'pending') = 'pending'""", (company_id,)):
        ncts = set(_NCT.findall(f"{r['description'] or ''} {r['source_url'] or ''}"))
        if len(ncts) == 1:
            out.setdefault(ncts.pop(), []).append(dict(r))
    return out


def _names(conn, company_id: int, ncts: set) -> set:
    """Lower-cased words any of these studies of the company can be named by, to pass
    over a document or a sentence that names none of them before the resolver's own
    matching (``studies_named``) is asked. A superset: an acronym that spells the
    disease is here, and the resolver refuses it."""
    import landed_readouts
    curated = landed_readouts.curated_names()
    names = {n.lower() for n in ncts}
    for r in conn.execute(
            """SELECT nct_id, acronym FROM trials WHERE sponsor_company_id = ?
                  OR asset_id IN (SELECT id FROM assets WHERE owner_company_id = ?)
               UNION ALL
               SELECT nct_id, acronym FROM completed_trials WHERE sponsor_company_id = ?
                  OR asset_id IN (SELECT id FROM assets WHERE owner_company_id = ?)""",
            (company_id,) * 4):
        if r["nct_id"] in ncts and r["acronym"]:
            names.add(r["acronym"].lower())
            names.add(re.split(r"[\s-]", r["acronym"].strip())[0].lower())
    for n in ncts:
        names.update(c.lower() for c in curated.get(n, []))
    return {n for n in names if len(n) >= 4}


def _norm(text: str | None) -> str:
    return re.sub(r"\s+", " ", clean(text)).strip().lower()


def _accounted(conn, nct: str, labels: set, url: str, quote: str, hand: dict,
               settled: list) -> str | None:
    """Why the study's result needs no lead, or None.

    - a standing met or missed resolution of its readout (``results_check._closed_by``);
    - a result entered by hand (``data/announced_readouts.csv``);
    - a person's reading on ``data/settled_results.csv`` of this filing: a row naming
      the study (or none, for the filing as a whole) with the filing as its release, or
      with this sentence as its quote, which a later 10-Q repeating the sentence still
      carries. A row about another release says nothing of this one, whatever it
      settled: a no_result row read a release that named the study before its result,
      and a told_before or not_gated row beside a readout still pending is the very
      thing this check is for.
    """
    import results_check
    if results_check._closed_by(conn, nct):
        return "a standing resolution"
    if nct in hand:
        return "entered by hand"
    said = _norm(quote)
    for row in settled:
        study = (row.get("study") or "").upper()
        if study and study not in labels:
            continue
        mine = _norm(row.get("quote"))
        if row.get("release_url") == url or (study and mine and (mine in said or said in mine)):
            return "read by a person"
    return None


def found(conn, company_id: int, ncts=None):
    """Each (document, quote, reading, part, study named, its pending readouts) the
    company's 10-K and 10-Qs state a result of, newest document first. ``ncts`` limits
    the studies to those registry numbers (the pending readouts' by default)."""
    pending = gates(conn, company_id)
    wanted = set(pending) if ncts is None else set(ncts)
    if not wanted:
        return
    names = _names(conn, company_id, wanted)
    for doc in documents(conn, company_id):
        # The names first: a 10-K runs to thousands of sentences and a few name a study.
        text = clean(doc["text"])
        low = text.lower()
        present = [n for n in names if n in low]
        if not present:
            continue
        for sentence, before, after in _statements(text, present):
            named = C.studies_named(conn, company_id, sentence)
            quote = sentence
            if not named and before and _BACK.match(sentence):
                named = C.studies_named(conn, company_id, before)
                quote = f"{before} {sentence}"
            for n in named:
                if n.get("nct_id") not in wanted:
                    continue
                part = (C.PARTIAL.search(sentence) or C._PART_CASED.search(sentence))
                yield {"doc": doc, "quote": quote,
                       "reading": reading(f"{sentence} {after}"),
                       "part": part.group(0) if part else None, "study": n,
                       "gates": pending.get(n["nct_id"], [])}


def leads(conn, hand: dict | None = None, settled: list | None = None,
          tickers=None) -> list[dict]:
    """Every pending readout whose study a filing says has read out, once a readout,
    from the newest filing that says it. Each as a tile item (ticker, name, why, url)
    with the filing, the sentence and the readout."""
    import results_check
    hand = results_check._hand_results() if hand is None else hand
    settled = results_check.settled_rows() if settled is None else settled
    out, done = [], set()
    query = "SELECT id, ticker FROM companies"
    args: tuple = ()
    if tickers:
        query += f" WHERE ticker IN ({','.join('?' * len(tickers))})"
        args = tuple(tickers)
    for co in conn.execute(query + " ORDER BY ticker", args).fetchall():
        for hit in found(conn, co["id"]):
            n, doc = hit["study"], hit["doc"]
            label = n.get("acronym") or n["nct_id"]
            labels = {n["nct_id"].upper(), label.upper()}
            for gate in hit["gates"]:
                # One lead a readout, from the newest filing whose sentence no one has
                # answered: an older filing saying something else is read on.
                if gate["id"] in done or _accounted(conn, n["nct_id"], labels, doc["url"],
                                                    hit["quote"], hand, settled):
                    continue
                done.add(gate["id"])
                part = hit["part"]
                if part and C.gate_names_part(gate["title"], [part]):
                    part = None
                said = {"positive": "positive", "negative": "negative"}.get(
                    hit["reading"], "a result")
                why = (f"{said} per the {doc['form_type']} of {doc['filed_date']}"
                       + (f", for part of the study ('{part}')" if part else "")
                       + f"; readout still pending: {hit['quote']}")
                # A readout entered by hand is often one part of its study (Dyne's
                # ACHIEVE expansion cohort, Vertex's AMPLITUDE interim): its own title
                # says which, so the lead is read against it.
                own = (gate["description"] or "").strip() == n["nct_id"]
                out.append({"ticker": co["ticker"],
                            "name": label if own else (gate["title"] or label), "why": why,
                            "url": doc["url"], "nct_id": n["nct_id"],
                            "catalyst_id": gate["id"], "form": doc["form_type"],
                            "filed": doc["filed_date"], "quote": hit["quote"],
                            "reading": hit["reading"], "part": part,
                            "expected_date": gate["guided_date"] or gate["expected_date"]})
    return out


def _every(conn, tickers=None) -> list[dict]:
    """Every result the filings state of a study the company registers, with what the
    book holds for it: for an audit of what the leads leave out."""
    import results_check
    hand, settled = results_check._hand_results(), results_check.settled_rows()
    rows = []
    for co in conn.execute("SELECT id, ticker FROM companies ORDER BY ticker").fetchall():
        if tickers and co["ticker"] not in tickers:
            continue
        ncts = [r[0] for r in conn.execute(
            """SELECT nct_id FROM trials WHERE sponsor_company_id = ?
                  OR asset_id IN (SELECT id FROM assets WHERE owner_company_id = ?)
               UNION SELECT nct_id FROM completed_trials WHERE sponsor_company_id = ?
                  OR asset_id IN (SELECT id FROM assets WHERE owner_company_id = ?)""",
            (co["id"],) * 4)]
        for hit in found(conn, co["id"], ncts):
            n = hit["study"]
            held = [r["status"] for r in conn.execute(
                "SELECT COALESCE(status, 'pending') AS status FROM catalysts"
                " WHERE company_id = ? AND catalyst_type = 'data readout'"
                "   AND (description = ? OR source_url = ? OR description LIKE ?)",
                (co["id"], n["nct_id"], CTGOV + n["nct_id"], f"%{n['nct_id']}%"))]
            labels = {n["nct_id"].upper(), (n.get("acronym") or "").upper()} - {""}
            rows.append({"ticker": co["ticker"], "study": n.get("acronym") or n["nct_id"],
                         "nct_id": n["nct_id"], "form": hit["doc"]["form_type"],
                         "filed": hit["doc"]["filed_date"], "reading": hit["reading"],
                         "part": hit["part"], "book": ",".join(sorted(set(held))) or "no readout",
                         "accounted": _accounted(conn, n["nct_id"], labels,
                                                 hit["doc"]["url"], hit["quote"], hand,
                                                 settled),
                         "quote": hit["quote"]})
    return rows


if __name__ == "__main__":
    import sys

    import db
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    conn = db.get_connection()
    if "--all" in sys.argv:
        for r in _every(conn, args or None):
            print(f"{r['ticker']:6} {r['study'][:18]:<18} {r['book']:<10} "
                  f"{r['reading'] or '-':<8} {r['form']} {r['filed']} "
                  f"{r['accounted'] or ''}\n       {r['quote'][:240]}")
    else:
        for item in leads(conn, tickers=args or None):
            print(f"{item['ticker']:6} {item['name']:<18} readout {item['catalyst_id']}:"
                  f" {item['why']}\n       {item['url']}")
