"""M&A, licensing and collaboration deals, read from the filings that announce them.

A deal reshapes a portfolio more than almost anything else, but a US 8-K names only the
category of the event, "Material agreement signed", not the party or the price. Those
live in the press release the 8-K attaches; a foreign filer's 6-K carries the release in
its body; and a company can also fold several acquisitions into a line of its quarterly
earnings release. This reads them out, the same way the trial-readout and PDUFA
extractors read theirs.

The model is a reader, not a source. A deal counts only when the text announces the
company entering, agreeing, completing or terminating an acquisition, licence,
collaboration or divestiture with a named party, that party appears in the text, and the
sentence quoted for it appears too. A value is kept only when it appears verbatim, so no
number is ever invented. A filing that announces none is recorded as read so it is not
fetched again.

Without a model the module does nothing and says so; the note then simply has no deals,
which is the honest state rather than an invented one.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
import urllib.request

import db
import deal_terms
import therapeutic_areas
import llm
import pdufa                     # reuse strip_html, parse_reply and the fatal-error test

LOOKBACK_DAYS = 400              # a deal stays the story for a year, longer than a readout
# gemini-flash-latest thinks before it answers, and one filing can carry several deals, so
# the budget must cover the reasoning and a list. The reasoning is capped and the ceiling
# set well above it, so the whole list comes back rather than truncating mid-field.
MAX_TOKENS = 3072
THINKING_BUDGET = 512
_TIMEOUT_S = 30
MAX_PER_RUN = 300
_SLEEP_S = 0.3          # EDGAR asks for under ten requests a second

# A filing whose title could carry a deal: the US item-mapped titles for a material
# agreement or a completed acquisition, an other-events or an earnings 8-K (deals get
# folded into both), and the descriptive language a foreign 6-K uses. Broad on purpose;
# the text gate and the model decide, and a filing with no deal is marked read.
_DEAL_TITLE = re.compile(
    r"material agreement|acquisition or disposition|other events|results of operations|"
    r"\bacqui|\bmerger|tender offer|licen[sc]|collaborat|deal with|to acquire|divest|"
    r"takeover|to buy", re.I)
# A cheap local gate before the model: the text must read like a deal announcement.
HINT = re.compile(
    r"acqui|merger|to acquire|tender offer|licens|collaborat|definitive agreement|"
    r"per share|upfront|milestone|equity value|enterprise value|all-cash", re.I)
# Documents in a filing folder that are never the press release: the XBRL viewer renders,
# the index and header stubs, and the summary and metadata.
_SKIP_DOC = re.compile(r"^r\d+\.htm|index|headers|filingsummary|metalinks", re.I)

_DEAL_TYPES = ("acquisition", "licensing", "collaboration", "divestiture")

SYSTEM_PROMPT = """You read a company's filing or press release and list every \
business-development deal it ANNOUNCES: an acquisition, a licensing deal, a collaboration \
or a divestiture the company is entering, agreeing, completing or terminating. An \
earnings release can announce several at once, so return all of them.

Return JSON only, no prose:
{"deals": [{"deal_type": "acquisition" or "licensing" or "collaboration" or \
"divestiture", "counterparty": str, "value": str or null, "area": str or null, \
"announced_date": str or null, "quote": str, "rationale": str or null, \
"intended_use": str or null, "approval_scope": str or null, "expansion": str or null}]}
Return {"deals": []} when the text announces none.

Rules, in order of importance:
1. Include a deal ONLY when the text announces the company itself entering, agreeing, \
completing or terminating it with another NAMED party. A retrospective mention of a past \
deal, a routine supply, manufacturing, debt or financing agreement, a clinical result or \
a product launch is not a deal to include.
2. deal_type is "acquisition" when the company buys or merges with another company or its \
assets, "licensing" when it in-licenses or out-licenses a compound or technology, \
"collaboration" for a partnership or alliance, "divestiture" when it sells a business or \
asset.
3. counterparty is the other party, written exactly as the text writes it.
4. value is the single headline figure for that deal if the text states one, copied \
exactly and nothing more, for example "$7 billion" or "$72.50 per share"; null when the \
text states none for it. Never compute or estimate it.
5. area is a short phrase for what that deal is for: the target's focus, therapeutic \
area, asset or modality, taken from the text.
6. announced_date is the date the company announced this deal, taken from the text and \
written as YYYY-MM-DD; null when the text states no date for it. Do not infer or estimate \
a date.
7. quote is one sentence copied verbatim from the text that announces that deal.
8. The last four fields answer what a reader asks about a deal. Each is one short \
sentence in your own words, drawn ONLY from this text, or null where the text does not \
address it. Null is the right answer far more often than a guess: a three-line \
announcement carries one of these, not four.
   rationale: why the company did this deal. The strategic fit, the gap it fills, what \
the company says it gains.
   intended_use: what the company will do with what it bought. The programme it joins, \
the franchise it strengthens, who will sell or develop it.
   approval_scope: what any approval named in the text actually covers. The indication, \
the line of therapy, the patient population, the geography. Null when the text names no \
approval.
   expansion: what the company says comes next for it. Further indications, trials, \
filings or geographies. Null when the text states no forward plan."""


ASPECT_PROMPT = """You read a company's filing or press release about one \
business-development deal it has announced, and answer four questions about that deal.

Return JSON only, no prose:
{"rationale": str or null, "intended_use": str or null, "approval_scope": str or null, \
"expansion": str or null}

Each is ONE short sentence in your own words, drawn ONLY from this text, or null where \
the text does not address it. Null is the right answer far more often than a guess: most \
announcements answer one or two of these, not four. Never carry in what you know about \
the companies from elsewhere.
  rationale: why the company did this deal. The strategic fit, the gap it fills, what \
the company says it gains.
  intended_use: what the company will do with what it acquired. The programme it joins, \
the franchise it strengthens, who will sell or develop it.
  approval_scope: what any approval named in the text actually covers. The indication, \
the line of therapy, the patient population, the geography. Null when the text names no \
approval.
  expansion: what the company says comes next for it. Further indications, trials, \
filings or geographies. Null when the text states no forward plan."""

# A quote is one sentence and cannot answer four questions. Below this much text beyond
# it there is nothing to read, and asking anyway would spend a model call to be told
# nothing, or tempt an answer the grounding then throws away.
_ASPECT_MIN_CHARS = 400
ASPECT_FIELDS = ("rationale", "intended_use", "approval_scope", "expansion")


def aspect_document(conn, deal: dict) -> str | None:
    """The best text on file about one deal, or None where there is not enough.

    The filing the deal was read from where its sections are stored, then the paragraph
    that stated the terms, then the announcing sentence. No network: a backfill reads
    what the database already holds, so it can be re-run without asking EDGAR again.
    """
    parts = []
    for row in conn.execute(
            "SELECT text FROM filing_sections WHERE accession = ?", (deal["accession"],)):
        parts.append(row["text"])
    for field in ("terms_evidence", "quote"):
        if deal.get(field):
            parts.append(deal[field])
    document = "\n\n".join(p for p in parts if p)
    quote_len = len(deal.get("quote") or "")
    return document if len(document) - quote_len >= _ASPECT_MIN_CHARS else None


def backfill_aspects(db_path=None, limit: int = 500, complete=None) -> dict:
    """Read the four reader questions for deals recorded before they were asked for.

    Only where a document exists to read them from, and only into rows that carry none of
    them, so the pass is idempotent and a second run costs nothing. A deal whose only text
    is its own headline is left alone and counted as skipped rather than sent to the model
    to have nulls confirmed.
    """
    if complete is None:
        if llm.provider() is None:
            return {"status": "no key", "read": 0, "filled": 0, "skipped": 0}
        complete = llm.complete
    conn = db.get_connection(db_path)
    read = filled = skipped = 0
    errors: list[str] = []
    try:
        rows = [dict(r) for r in conn.execute(
            """SELECT id, accession, counterparty, quote, terms_evidence
                 FROM deals
                WHERE deal_type IN ('acquisition', 'licensing', 'collaboration',
                                    'divestiture')
                  AND counterparty IS NOT NULL
                  AND rationale IS NULL AND intended_use IS NULL
                  AND approval_scope IS NULL AND expansion IS NULL
                ORDER BY event_date DESC""")]
        # The limit counts documents read, not rows considered. Most deals arrive from a
        # wire and carry only their own headline, and slicing the candidate list first
        # spent the whole budget skipping those before reaching one worth reading.
        for deal in rows:
            if read >= limit:
                break
            document = aspect_document(conn, deal)
            if not document:
                skipped += 1
                continue
            read += 1
            try:
                reply = complete(
                    ASPECT_PROMPT,
                    f"Deal counterparty: {deal['counterparty']}\n\n"
                    f"Text:\n{document[:pdufa._MAX_CHARS]}",
                    MAX_TOKENS, thinking_budget=THINKING_BUDGET)
                answers = parse_reply(reply) or {}
            except Exception as exc:                       # one deal must not stop the pass
                errors.append(f"{deal['counterparty']}: {exc}")
                continue
            haystack = _normalise(document)
            kept = {f: _grounded_prose(answers.get(f), haystack) for f in ASPECT_FIELDS}
            if not any(kept.values()):
                continue
            conn.execute(
                "UPDATE deals SET rationale = ?, intended_use = ?, approval_scope = ?,"
                "  expansion = ? WHERE id = ?",
                (kept["rationale"], kept["intended_use"], kept["approval_scope"],
                 kept["expansion"], deal["id"]))
            conn.commit()
            filled += 1
    finally:
        conn.close()
    return {"status": "ok", "read": read, "filled": filled, "skipped": skipped,
            "errors": errors[:5]}


# A deal's consideration read out of the acquirer's own earnings release. AbbVie's
# RemeGen licence and its West Pharmaceutical agreement both came back at $61,160mm of
# milestones, which is AbbVie's revenue for 2025: the terms reader found the biggest
# figure in an exhibit that was a results announcement rather than a deal announcement.
#
# The test is equality, not size. A real acquisition can approach or pass a year of the
# buyer's revenue, and AbbVie's own Allergan deal did, so a bound on size would refuse
# the deals worth reading most. A figure that lands exactly on a revenue the company
# reported is not a coincidence, it is that line.
_REVENUE_MATCH = 0.005


def is_own_revenue(conn, company_id: int, size: float | None) -> bool:
    """Whether a terms figure is really the company's own reported revenue."""
    if not size:
        return False
    for row in conn.execute(
            "SELECT value FROM financials WHERE company_id = ? AND metric = 'Revenues'"
            "  AND period_type = 'FY'", (company_id,)):
        reported = row["value"]
        if reported and abs(size - reported) <= reported * _REVENUE_MATCH:
            return True
    return False


def _get(url: str) -> str:
    user_agent = (os.getenv("SEC_USER_AGENT") or "").strip()
    if not user_agent:
        raise RuntimeError("SEC_USER_AGENT is not set; EDGAR blocks anonymous requests")
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as resp:
        return resp.read().decode("utf-8", "replace")


def press_release_url(primary_url: str, get=_get) -> str | None:
    """The press-release document in the filing folder. It is preferred by name when one
    is called ex99, and otherwise is the largest content document, since a press release
    dwarfs the 8-K cover; the XBRL renders, index and metadata are skipped. This finds a
    release named descriptively, such as an earnings release, which a name match misses."""
    base = "/".join(primary_url.split("/")[:-1])
    primary_name = primary_url.split("/")[-1].lower()
    try:
        index = json.loads(get(base + "/index.json"))
    except Exception:
        return None
    largest, largest_size = None, -1
    for item in index.get("directory", {}).get("item", []):
        name = item.get("name", "")
        low = name.lower()
        if not low.endswith((".htm", ".html")) or low == primary_name or _SKIP_DOC.search(low):
            continue
        if re.search(r"ex.?99", low):
            return f"{base}/{name}"
        try:
            size = int(item.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        if size > largest_size:
            largest, largest_size = f"{base}/{name}", size
    return largest


def deal_text(filing: dict, get=_get) -> str:
    """The text most likely to carry the terms: for a US 8-K the press release it
    attaches, and for a foreign 6-K its own body, which is the release."""
    if filing["form_type"] == "8-K":
        release = press_release_url(filing["url"], get)
        if release:
            return pdufa.strip_html(get(release))
    return pdufa.strip_html(get(filing["url"]))


def candidates(db_path=None, lookback_days: int = LOOKBACK_DAYS, today=None) -> list[dict]:
    """Recent 8-K and 6-K filings whose title could carry a deal, not yet read."""
    today = today or dt.date.today()
    cutoff = (today - dt.timedelta(days=lookback_days)).isoformat()
    conn = db.get_connection(db_path)
    try:
        seen = {r["accession"] for r in conn.execute(
            "SELECT DISTINCT accession FROM deals")}
        rows = [dict(r) for r in conn.execute(
            """
            SELECT f.accession, f.form_type, f.filed_date, f.url, f.title, f.company_id
              FROM filings f
             WHERE f.form_type IN ('8-K', '6-K') AND f.filed_date >= ?
               AND f.url IS NOT NULL AND f.url <> ''
               AND f.filed_date <= date('now', '-2 days')
             ORDER BY f.filed_date DESC
            """, (cutoff,))]
    finally:
        conn.close()
    return [r for r in rows
            if r["accession"] not in seen and _DEAL_TITLE.search(r["title"] or "")]


def parse_reply(raw: str) -> dict | None:
    return pdufa.parse_reply(raw)


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _grounded_date(value, document: str) -> str | None:
    """A YYYY-MM-DD date the model returned, kept only when it appears in the filing in a
    common written form, so an announcement date is read from the text, never invented.
    Returns the ISO date or None."""
    try:
        date = dt.date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None
    month = date.strftime("%B")
    forms = (f"{month} {date.day}, {date.year}", f"{month} {date.day}",
             f"{date.day} {month} {date.year}", f"{date.day} {month}",
             date.isoformat(), f"{date.month}/{date.day}/{date.year}")
    low = document.lower()
    return date.isoformat() if any(form.lower() in low for form in forms) else None


def _party_key(counterparty: str) -> str:
    """The first significant word of a party, the stable handle for de-duplication."""
    tokens = re.findall(r"[a-z0-9]{3,}", (counterparty or "").lower())
    return tokens[0] if tokens else (counterparty or "").lower()


# A headline this route must not read as a deal, however plainly it reads as one.
#
# A roundup names three companies and pairs them wrongly: "Pharma M&A Roundup: Gilead
# Expands Collaboration with World Health Organization, Johnson & Johnson Enters
# Collaboration with Department of Health" put WHO against J&J.
#
# A marketing tie-up is not business development: "Johnson & Johnson Announces
# Collaboration with TIME to Introduce New Healthcare Champion of the Year Award".
#
# And a property transaction that mentions a company's address is somebody else's deal:
# "Rubicon Point Partners Acquires Shockwave Medical Headquarters Campus".
NOT_OUR_DEAL = re.compile(
    r"\broundup\b|\bround-up\b|\bdigest\b|\bin brief\b|\bbriefs\b|"
    r"\bthis week in\b|\bweekly\b|\bwrap[- ]?up\b|"
    r"\baward\b|\bprize\b|\bsponsors(?:hip)?\b|\bchampion of the year\b|"
    r"\bheadquarters\b|\bcampus\b|\breal estate\b|\blease\b|"
    # Philanthropy under a company's name: "Wabash Awarded $30.2 Million Grant from Lilly
    # Endowment to Fund a Collaboration with DePauw". The endowment is not the company.
    r"\bendowment\b|(?:million|billion) grant\b", re.I)


# The verbs that state a deal in a headline, with the type each implies. Ordered longest
# first so "agrees to acquire" is read before "acquire". ``prune_parties`` finds one in a
# stored headline to read who is doing the deal; the news fetcher keeps its own, longer
# list for new headlines, since fetchers and this module do not share one.
DEAL_VERBS = (
    (r"completes? (?:the )?acquisition of", "acquisition"),
    (r"agrees? to acquire", "acquisition"),
    (r"to acquire", "acquisition"),
    (r"acquires?", "acquisition"),
    (r"buys?", "acquisition"),
    (r"snaps? up", "acquisition"),
    (r"licen[sc]es?(?: rights)?(?: to| from)?", "licensing"),
    (r"licensing (?:deal|agreement|pact) with", "licensing"),
    (r"partners? with", "collaboration"),
    (r"collaborat(?:es?|ion) with", "collaboration"),
    (r"teams? up with", "collaboration"),
    (r"signs? (?:a )?(?:deal|agreement|pact) with", "collaboration"),
)


# --- who is doing the deal --------------------------------------------------------------

# A news search for a company returns every headline that mentions it, and a headline
# names a deal between two other parties as plainly as one of its own. "Azurity acquires
# Covis Pharma" came back on AstraZeneca's search, "Deal of the Year: Gilead Buys Kite
# Pharma" on Vertex's, "Roche to Buy Ignyta" on Bayer's and "Novo Holdings completes
# acquisition of Catalent" on Novo Nordisk's, and each was filed as that company's
# acquisition. So a headline counts only when the clause leading into its verb names the
# company as the one doing the deal.

# Words that say what kind of company a name is rather than which one. Dropped before the
# name is looked for, so "Gilead Sciences Inc" is found as "Gilead" and "Merck & Co" as
# "Merck".
_COMPANY_FORM = {
    "inc", "incorporated", "corp", "corporation", "co", "company", "and", "plc", "ag",
    "se", "sa", "nv", "bv", "ltd", "limited", "llc", "holding", "holdings", "group",
    "pharmaceuticals", "pharmaceutical", "pharma", "therapeutics", "sciences",
    "biosciences", "biotechnology", "biotherapeutics", "biopharma", "biotech", "bio",
    "medicine", "medicines",
}

# Where a headline's clauses break. The buyer is named in the clause the verb sits in,
# so "Double play: Thermo acquires Solventum filtration business and Sanofi facility"
# is Thermo's deal. A comma is not a break: "Biogen Bolsters Late-Stage Pipeline,
# Expands Immunology Portfolio with Agreement to Acquire" and "Pfizer, Arvinas ink
# licensing deal with Rigel" both name the buyer before one.
# "as" before a name starts another party's clause: "Novo Nordisk Receives Glemway Approval
# as AstraZeneca Acquires Rhythm" is AstraZeneca's deal.
_CLAUSE_BREAK = re.compile(r"[:;|]|\s[-\u2013\u2014]\s|\s[Aa]s\s(?=[A-Z])")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def buyer_aliases(name: str) -> set[str]:
    """Every way a headline names the company as a party.

    Its full name, its name without the words that only say what kind of company it is,
    and each distinctive word of that, which is how a headline says "Lilly" for Eli Lilly
    and Company and "Bristol-Myers" for Bristol-Myers Squibb. A word under five letters
    is only taken as the whole name, so "Novo" alone does not name Novo Nordisk and
    "Novo Holdings", a different company, is not read as it. A name with an ampersand
    also answers to its initials: J&J.
    """
    words = _words(name)
    core = [w for w in words if w not in _COMPANY_FORM and len(w) > 1]
    aliases = {" ".join(words), " ".join(core)}
    aliases |= {w for w in core if len(w) >= 5}
    if "&" in (name or ""):
        initials = [p.strip()[:1].lower() for p in name.split("&") if p.strip()]
        if len(initials) > 1:
            aliases.add("&".join(initials))
    return {a for a in aliases if a}


def names_buyer(clause: str, name: str, ticker: str | None = None) -> bool:
    """Whether the words leading into a deal verb name this company as the one doing it.

    Only the last clause is read, the one the verb belongs to. The ticker counts in
    capitals only, as a headline writes it, since a short ticker in lower case is a word.
    """
    clause = _CLAUSE_BREAK.split(clause or "")[-1]
    padded = f" {' '.join(_words(clause))} "
    squeezed = re.sub(r"\s+", "", clause.lower())
    for alias in buyer_aliases(name):
        if "&" in alias:
            if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", squeezed):
                return True
        elif f" {alias} " in padded:
            return True
    return bool(ticker) and bool(re.search(rf"\b{re.escape(ticker)}\b", clause))


def headline_buyer_named(headline: str, name: str, ticker: str | None = None):
    """Whether a stored headline names the company as the party doing its deal, or None
    where no deal verb can be found in it to say who that is."""
    for verb, _kind in DEAL_VERBS:
        match = re.search(rf"(?i:\b{verb})\s+[A-Z]", headline or "")
        if match:
            return names_buyer(headline[:match.start()], name, ticker)
    return None


# --- what counts as a counterparty ------------------------------------------------------

# A deal has two parties. Everything below was captured as one and is not, every case
# taken from a row this produced before the test existed.
#
# The thing being bought is not the party buying it: "Arrowhead licenses Clinical MASH
# Program Targeting PNPLA3 to Madrigal" names Madrigal, and "Axsome Acquires Selective
# PDE10A Inhibitor" names nobody. A building is not a company either: "Rubicon Point
# Partners Acquires Shockwave Medical Headquarters Campus" is a real-estate deal that
# mentions a covered company's address.
# Disqualifying on its own, whatever else the phrase contains: "Shockwave Medical
# Headquarters Campus" carries a corporate word and is a building.
_NOT_A_PARTY_WORD = re.compile(
    r"\b(?:program(?:me)?|inhibitor|antibod(?:y|ies)|candidate|compound|molecule|"
    r"asset|portfolio|pipeline|licen[sc]e|application|rights?|royalt(?:y|ies)|campus|"
    r"headquarters|facility|facilities|plant|building|stake|shares?|option|"
    r"agreement|collaboration|partnership|vouchers?|brands?)\b", re.I)
# A compound code on its own: "TQC3721", "SPR2015", "STX-478". The thing bought, not
# the party that sold it.
_COMPOUND_CODE = re.compile(r"^[A-Za-z]{1,6}-?\d{3,}[A-Za-z]?$")

# A single word that is a place, a public body or an ordinary noun. These reach the field
# when a headline's name runs on in lower case and the capital-letter match stops early:
# "acquire China rights", "Collaboration with Department of Health - Abu Dhabi".
_NOT_A_PARTY_ALONE = {
    "china", "japan", "india", "korea", "europe", "america", "africa", "asia", "brazil",
    "canada", "mexico", "australia", "germany", "france", "spain", "italy", "israel",
    "department", "ministry", "government", "commission", "agency", "authority",
    "university", "hospital", "institute", "foundation", "trust", "council", "board",
    "application", "programme", "program", "product", "products", "business", "unit",
    "division", "subsidiary", "company", "group", "holdings", "partners", "capital",
}

# A holder named instead of the party. "argenx SE to acquire BIOG portfolio company,
# Forte Biosciences" names the trust that owns Forte; the headline parser steps over the
# phrase now, and this clears what it wrote before it did.
_HOLDER_PHRASE = re.compile(
    r"\b(?:portfolio\s+compan(?:y|ies)|subsidiar(?:y|ies)|affiliate|spin-?out|"
    r"spin-?off|group compan(?:y|ies)|majority[- ]owned)\b", re.I)

# A corporate or scientific marker: enough on its own to make a phrase a party.
_ORGANISATION = re.compile(
    r"\b(?:inc|llc|l\.l\.c|ltd|limited|plc|ag|a/s|s\.?a|n\.?v|gmbh|k\.?k|co|corp|"
    r"corporation|company|holdings?|group|se|oyj|ab|bv|pte|therapeutics?|pharmaceuticals?|"
    r"pharma|biosciences?|bioscience|biotherapeutics?|biopharma|biopharmaceuticals?|"
    r"biologics?|medicines?|labs?|laboratories|sciences?|health|healthcare|medical|"
    r"oncology|genomics?|bio|technologies|systems|partners|ventures)\b\.?", re.I)

# Letters spaced out by the filer's HTML: "K YOWA K IRIN C O ., L TD ." A single capital
# followed by more capitals is one word broken apart, not two words.
_SPACED_OUT = re.compile(r"\b([A-Z])\s+(?=[A-Z])")


def unspace(name: str) -> str:
    """Rejoin a name the filing's HTML spaced out letter by letter.

    Only where the damage is unmistakable: three or more single-letter tokens in one name
    is a rendering artefact, and two is a person's initials.
    """
    singles = sum(1 for token in (name or "").split() if len(token.strip(".,")) == 1)
    if singles < 3:
        return name
    joined = _SPACED_OUT.sub(r"\1", name)
    return re.sub(r"\s+([.,])", r"\1", joined).strip()


def is_party(name: str) -> bool:
    """Whether this names an organisation the company did a deal with.

    Deliberately strict. A wrong party is worse than a missing one: it puts another
    company's transaction on this company's page, and the panel is read as a record of
    what the company did.
    """
    name = (name or "").strip()
    if len(name) < 2 or not any(c.isalpha() for c in name):
        return False
    words = [w for w in re.split(r"[\s,]+", name) if w]
    if len(words) == 1 and words[0].strip(".").lower() in _NOT_A_PARTY_ALONE:
        return False
    if _NOT_A_PARTY_WORD.search(name):
        return False
    if len(words) == 1 and _COMPOUND_CODE.match(words[0]):
        return False
    # A phrase of ordinary words with no corporate marker is a description, not a name.
    if _ORGANISATION.search(name):
        return True
    return all(w[0].isupper() or not w[0].isalpha() for w in words)


# The share of a summary's own words that must appear in the filing for it to count as
# drawn from it. These four fields are the model's sentences rather than the filer's, so
# they cannot be checked by substring the way a quote is, and a summary is allowed to
# join words the source keeps apart. What it is not allowed to do is introduce subject
# matter the source never mentions, and that is what this catches.
_PROSE_GROUND = 0.7
_PROSE_MAX = 300


def _grounded_prose(value, haystack: str) -> str | None:
    """A one-line summary kept only where its substance is in the document."""
    text = (value or "").strip()
    if not text or len(text) > _PROSE_MAX:
        return None
    words = [w for w in _normalise(text).split() if len(w) > 4]
    if not words:
        return None
    hit = sum(1 for w in words if w in haystack)
    return text if hit / len(words) >= _PROSE_GROUND else None


def _validate_one(deal: dict, haystack: str, document: str) -> dict | None:
    deal_type = (deal.get("deal_type") or "").strip().lower()
    if deal_type not in _DEAL_TYPES:
        return None
    counterparty = unspace((deal.get("counterparty") or "").strip())
    quote = (deal.get("quote") or "").strip()
    if not counterparty or _normalise(counterparty) not in haystack:
        return None
    if not is_party(counterparty):
        return None
    needle = _normalise(quote)
    if len(needle) < 25 or needle[:120] not in haystack:
        return None
    value = (deal.get("value") or "").strip() or None
    if value and _normalise(value) not in haystack:   # never keep an unverifiable price
        value = None
    area = (deal.get("area") or "").strip() or None
    # The model is asked for "value" and the table stores "announced_value": one name
    # for the model's reply, another for a number that is announced consideration and
    # never cash. The rename happens here, at the seam.
    return {"deal_type": deal_type, "counterparty": counterparty,
            "announced_value": value,
            "area": area, "announced_date": _grounded_date(deal.get("announced_date"),
                                                           document), "quote": quote,
            "rationale": _grounded_prose(deal.get("rationale"), haystack),
            "intended_use": _grounded_prose(deal.get("intended_use"), haystack),
            "approval_scope": _grounded_prose(deal.get("approval_scope"), haystack),
            "expansion": _grounded_prose(deal.get("expansion"), haystack)}


def validate(reply: dict | None, document: str) -> list[dict]:
    """The deals in the reply that are grounded in the document, de-duplicated on the
    party. A deal a filing does not support drops out; a name, price or date the model
    produced from its own knowledge cannot become an event."""
    if not reply or not isinstance(reply.get("deals"), list):
        return []
    haystack = _normalise(document)
    out, seen = [], set()
    for deal in reply["deals"]:
        valid = _validate_one(deal or {}, haystack, document)
        if not valid:
            continue
        key = _party_key(valid["counterparty"])
        if key not in seen:
            seen.add(key)
            out.append(valid)
    return out


def _classify(document: str, filing: dict, complete) -> list[dict]:
    user = (f"Company filing type: {filing['form_type']}\nFiled: {filing['filed_date']}\n\n"
            f"Filing text:\n{document[:pdufa._MAX_CHARS]}\n\n"
            "List every acquisition, licensing, collaboration or divestiture announced.")
    reply = complete(SYSTEM_PROMPT, user, MAX_TOKENS, thinking_budget=THINKING_BUDGET)
    return validate(parse_reply(reply), document)


def _store(conn, filing: dict, results: list[dict]) -> None:
    """One row per deal, or a single 'none' row so the filing is marked read. The
    accession is not unique, so a re-insert is prevented by the read-once guard in
    ``candidates`` rather than a conflict clause."""
    if not results:
        conn.execute(
            "INSERT INTO deals (accession, company_id, deal_type, event_date, source_url)"
            " VALUES (?, ?, 'none', ?, ?)",
            (filing["accession"], filing["company_id"], filing["filed_date"],
             filing["url"]))
        return
    for r in results:
        # A headline recorded this deal first, from the news source, which reads the
        # parties off a press release. The filing is the company's own account of the
        # same deal, so it replaces the headline rather than sitting beside it.
        if r["counterparty"]:
            conn.execute(
                "DELETE FROM deals WHERE accession IS NULL AND company_id = ?"
                "  AND LOWER(COALESCE(counterparty, '')) = LOWER(?)",
                (filing["company_id"], r["counterparty"]))
        # The announcement date read from the release when it is on or before the filing
        # date, otherwise the filing date. The market saw the deal on the earlier of the
        # two, and a date later than the filing is not the announcement.
        announced = r.get("announced_date")
        event_date = (announced if announced and announced <= filing["filed_date"]
                      else filing["filed_date"])
        conn.execute(
            """
            INSERT INTO deals
                (accession, company_id, deal_type, counterparty, announced_value,
                 announced_value_source, area, event_date, quote, source_url,
                 rationale, intended_use, approval_scope, expansion)
            VALUES (?, ?, ?, ?, ?,
                    CASE WHEN ? IS NULL THEN NULL ELSE 'filing' END, ?, ?, ?, ?,
                    ?, ?, ?, ?)
            """,
            (filing["accession"], filing["company_id"], r["deal_type"], r["counterparty"],
             r["announced_value"], r["announced_value"], r["area"], event_date,
             r["quote"], filing["url"],
             r.get("rationale"), r.get("intended_use"), r.get("approval_scope"),
             r.get("expansion")))


def extract(db_path=None, limit: int = MAX_PER_RUN, today=None) -> dict:
    """Read candidate filings and record the deals found. Idempotent: a filing already
    read is skipped, so a re-run costs only new filings."""
    if llm.provider() is None:
        return {"status": "no key", "read": 0, "deals": 0,
                "detail": "No model provider configured, so no deals were classified."}
    read = found = 0
    errors: list[str] = []
    for filing in candidates(db_path, today=today)[:limit]:
        try:
            document = deal_text(filing)
        except Exception as exc:
            errors.append(f"{filing['accession']}: {exc}")
            continue
        results: list[dict] = []
        if HINT.search(document):
            try:
                results = _classify(document, filing, llm.complete)
            except Exception as exc:
                if pdufa.is_fatal(exc):
                    errors.append(f"model: {exc}")
                    break
                continue
        conn = db.get_connection(db_path)
        try:
            _store(conn, filing, results)
            conn.commit()
        finally:
            conn.close()
        read += 1
        found += len(results)
        time.sleep(0.3)                # polite to EDGAR and under the model's rate limit
    return {"status": "ok", "read": read, "deals": found, "errors": errors}


# --- reading deals for the note and the Key insights tab -----------------
_DEAL_VERB = {"acquisition": "Acquired", "licensing": "Licensing deal with",
              "collaboration": "Collaboration with", "divestiture": "Divested to"}
# The headline figure inside a stored value, which sometimes carries the whole
# consideration clause; the reader wants the number, not the paragraph.
_VALUE_HEAD = re.compile(
    r"\$[\d.,]+\s*(?:billion|million|bn|mn|per\s*share|/\s*share)", re.I)


def short_value(value: str | None) -> str | None:
    if not value:
        return None
    match = _VALUE_HEAD.search(value)
    if match:
        return match.group(0)
    return value if len(value) <= 40 else None


_MAGNITUDE = {"billion": 1e9, "bn": 1e9, "b": 1e9,
              "million": 1e6, "mn": 1e6, "m": 1e6}
_AMOUNT = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)\s*(billion|bn|b|million|mn|m)\b", re.I)


def deal_area(deal: dict) -> str | None:
    """The therapeutic area a deal lands in, or None when its words name no disease.

    Read through the same classifier the trials use, so a deal and the pipeline it joins
    are described in one vocabulary rather than two. Both the stated area and the
    announcing sentence are given to it, since a headline often names the disease where
    the area names only the modality.

    A modality is not a disease: "in vivo CAR-T cell therapies" says how, not what, and
    comes back None rather than being guessed into oncology.
    """
    text = " ".join(str(deal.get(f) or "") for f in ("area", "quote")).strip()
    if not text:
        return None
    area = therapeutic_areas.classify([text])
    return None if area == therapeutic_areas.OTHER else area


def announced_usd(text: str | None) -> float | None:
    """The announced consideration as a number, or None when the text states none.

    Derived from the words, never a substitute for them: "up to $3.8 billion" becomes
    3.8e9 for sorting and totalling, and the "up to" survives in the text beside it. A
    per-share price is not a deal size, so it is left as None rather than read as one.
    """
    if not text or re.search(r"per\s*share|/\s*share", text, re.I):
        return None
    match = _AMOUNT.search(text)
    if not match:
        return None
    try:
        amount = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    return amount * _MAGNITUDE[match.group(2).lower()]


def short_party(counterparty: str | None) -> str:
    """The name trimmed of a trailing corporate structure, so "X, (Y Group), through its
    subsidiary Z" reads as the name it is known by. Only a long value is trimmed."""
    counterparty = (counterparty or "").strip()
    if len(counterparty) <= 50:
        return counterparty
    head = re.split(r"[,(]", counterparty, 1)[0].strip()
    return head or counterparty[:50]


def recent_rows(conn, cid: int, today=None, within_days: int = 400,
                limit: int = 6) -> list[dict]:
    """The company's recent deals, one per counterparty. A deal filed more than once
    (agreed, completed, recapped in earnings) is de-duplicated on the party, keeping the
    earliest date, when the market first saw it, and the announced value from whichever
    filing states it. That value is the consideration an announcement stated, milestones
    and all, and is never the cash the cash flow statement reports.

    Where the press release stated the structure, the four commitments ride along too, so
    a reader sees what is being paid now against what is contingent rather than one figure
    standing for both.
    """
    today = today or dt.date.today()
    cutoff = (today - dt.timedelta(days=within_days)).isoformat()
    rows = conn.execute(
        """
        SELECT deal_type, counterparty, announced_value, announced_value_source,
               area, event_date, event_date_source, source_url, article_url,
               upfront_usd, equity_usd, milestones_usd, option_usd, total_usd,
               headline_usd, terms_evidence,
               rationale, intended_use, approval_scope, expansion
          FROM deals
         WHERE company_id = ? AND deal_type IN
               ('acquisition', 'licensing', 'collaboration', 'divestiture')
               AND counterparty IS NOT NULL AND event_date IS NOT NULL
         ORDER BY event_date ASC
        """, (cid,)).fetchall()
    merged: dict = {}
    for r in rows:
        key = _party_key(r["counterparty"])
        deal = merged.get(key)
        if deal is None:
            merged[key] = {"deal_type": r["deal_type"],
                           "counterparty": short_party(r["counterparty"]),
                           "announced_value": r["announced_value"],
                           "announced_value_source": r["announced_value_source"],
                           "area": r["area"], "event_date": r["event_date"],
                           "event_date_source": r["event_date_source"],
                           "source_url": r["source_url"],
                           "article_url": r["article_url"],
                           "terms": {f: r[f + "_usd"] for f in deal_terms.FIELDS},
                           "headline_usd": r["headline_usd"],
                           "terms_evidence": r["terms_evidence"],
                           "rationale": r["rationale"],
                           "intended_use": r["intended_use"],
                           "approval_scope": r["approval_scope"],
                           "expansion": r["expansion"]}
        else:
            deal["article_url"] = deal["article_url"] or r["article_url"]
            if not deal["announced_value"] and r["announced_value"]:
                deal["announced_value"] = r["announced_value"]
                deal["announced_value_source"] = r["announced_value_source"]
            deal["area"] = deal["area"] or r["area"]
            # A wire says what was bought and for how much; the 8-K that follows says why
            # and what happens next. Whichever row carries an answer keeps it.
            for field in ("rationale", "intended_use", "approval_scope", "expansion"):
                deal[field] = deal.get(field) or r[field]
            # The filing that states the terms is often not the one that announced it:
            # a deal arrives on a wire and its structure lands with the 8-K.
            if not deal["headline_usd"] and r["headline_usd"]:
                deal["terms"] = {f: r[f + "_usd"] for f in deal_terms.FIELDS}
                deal["headline_usd"] = r["headline_usd"]
                deal["terms_evidence"] = r["terms_evidence"]
    kept = [d for d in merged.values() if (d["event_date"] or "") >= cutoff]
    for deal in kept:
        deal["announced_value"] = short_value(deal["announced_value"])
        deal["announced_usd"] = announced_usd(deal["announced_value"])
        deal["terms_summary"] = deal_terms.summary(deal["terms"])
        # The stated structure is the better figure where there is one: a wire's "$2.58
        # billion" is the option price, and the deal is also 785m of cash today.
        if deal["headline_usd"]:
            deal["announced_usd"] = deal["headline_usd"]
    kept.sort(key=lambda d: d["event_date"] or "", reverse=True)
    return kept[:limit]


# The order a reader asks in: why, then what it cost, then what they will do with it,
# what the approval covers, and what comes next. The figure is already in the opening
# clause, so the rest follow it.
_DEAL_ASPECTS = (("rationale", "Why"), ("intended_use", "Use"),
                 ("approval_scope", "Approval"), ("expansion", "Next"))


def deal_line(deal: dict) -> str:
    """One deal as a sentence for the note.

    The structure where the filing gave one, because "for $2.58 billion" and "785m
    upfront of which 465m is equity, and 2.58bn only on the option" are different
    sentences about the same deal and only the second is one a reader can act on.
    """
    parts = [f"{_DEAL_VERB.get(deal['deal_type'], 'Deal with')} {deal['counterparty']}"]
    if deal.get("terms_summary"):
        parts.append(f"for {deal['terms_summary']}")
    elif deal.get("announced_value"):
        parts.append(f"for {deal['announced_value']}")
    if deal.get("area"):
        parts.append(f"({deal['area']})")
    return " ".join(parts) + f", {(deal['event_date'] or '')[:10]}." + deal_aspects(deal)


def deal_aspects(deal: dict) -> str:
    """The questions a reader has about a deal, in the order they ask them.

    Only the ones the announcement answered. A deal announced in three lines carries one
    of these and is not padded out to five, because a heading with nothing under it reads
    as a fact withheld rather than a fact absent.
    """
    said = [f" {label}: {deal[field].rstrip('.')}."
            for field, label in _DEAL_ASPECTS if deal.get(field)]
    return "".join(said)


def recent(db_path=None, ticker: str = "", today=None, within_days: int = 400,
           limit: int = 6) -> list[dict]:
    """Recent deals for a ticker, structured for the Key insights tab."""
    conn = db.get_connection(db_path)
    try:
        row = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                           (ticker.upper(),)).fetchone()
        return recent_rows(conn, row["id"], today, within_days, limit) if row else []
    finally:
        conn.close()


# --- the terms behind the headline -----------------------------------------------------

# How far either side of a deal's date to look for the filing that carries its terms. A
# news wire runs the headline the morning of the 8-K; a deal recapped in an earnings
# release can be a few days out.
TERMS_WINDOW_DAYS = 5

# The counterparty has to appear in the document, or the terms belong to another deal. J&J
# furnished two press releases with one 8-K on the same day, Firefly at 1bn and Sail at
# 2.58bn, and a match on the filing alone would have given each the other's numbers.
_PARTY_HEAD = re.compile(r"^[A-Za-z0-9&'\-\. ]+?(?=\s*(?:,|\(|Inc|LLC|Ltd|plc|AG|SE|N\.V|$))")


def party_head(counterparty: str) -> str:
    """The distinctive part of a party's name, for finding it in a document."""
    match = _PARTY_HEAD.match((counterparty or "").strip())
    head = (match.group(0) if match else counterparty or "").strip(" ,.")
    return head


def terms_documents(conn, company_id: int, event_date: str) -> list:
    """The stored filing text around a deal's date that could carry its terms.

    Reads what the filing-text fetcher already stored rather than going back to the
    network, so this costs nothing and runs whatever the refresh order.
    """
    if not event_date:
        return []
    day = (event_date or "")[:10]
    start = (dt.date.fromisoformat(day) - dt.timedelta(days=TERMS_WINDOW_DAYS)).isoformat()
    end = (dt.date.fromisoformat(day) + dt.timedelta(days=TERMS_WINDOW_DAYS)).isoformat()
    return [dict(r) for r in conn.execute(
        "SELECT accession, form_type, filed_date, section, text FROM filing_sections"
        "  WHERE company_id = ? AND (section LIKE 'exhibit%' OR section = 'body')"
        "    AND filed_date BETWEEN ? AND ? AND text IS NOT NULL"
        "  ORDER BY (section LIKE 'exhibit%') DESC, filed_date",
        (company_id, start, end))]


# How many press releases a run will fetch for deals whose text is not stored yet. The
# filing-text fetcher keeps the latest few current reports per company, which covers a
# month or two of an active filer; a deal from last summer needs its own release pulled.
MAX_LIVE_LOOKUPS = 40


def candidate_filings(conn, company_id: int, event_date: str) -> list:
    """Current reports around a deal's date, for a deal whose text is not stored."""
    if not event_date:
        return []
    day = (event_date or "")[:10]
    start = (dt.date.fromisoformat(day) - dt.timedelta(days=TERMS_WINDOW_DAYS)).isoformat()
    end = (dt.date.fromisoformat(day) + dt.timedelta(days=TERMS_WINDOW_DAYS)).isoformat()
    return [dict(r) for r in conn.execute(
        "SELECT accession, form_type, filed_date, url FROM filings"
        "  WHERE company_id = ? AND form_type IN ('8-K', '6-K') AND url IS NOT NULL"
        "    AND filed_date BETWEEN ? AND ? ORDER BY filed_date",
        (company_id, start, end))]


def enrich(db_path=None, limit: int = MAX_LIVE_LOOKUPS, get=None) -> dict:
    """Fill in the payment structure of every deal that has none.

    A deal caught from a news headline arrives with a counterparty and nothing else, and
    the press release furnished with the same day's 8-K states what it pays. Two ways to
    reach that text, in order: the stored filing sections, which cost nothing, and then a
    live fetch of the release itself for a deal the stored sections do not cover. The
    second is bounded per run and cached by accession, since one 8-K can carry the terms of
    two deals and a company files several a quarter.

    Either way the party's name has to appear in the document. J&J furnished two releases
    with one 8-K, Firefly at 1bn and Sail at 2.58bn, and a match on the filing alone would
    have given each the other's numbers.
    """
    conn = db.get_connection(db_path)
    fetch = get or _get
    filled = looked_up = 0
    errors: list = []
    seen: dict = {}
    try:
        cleared = clear_misread_terms(conn)
        pending = conn.execute(
            "SELECT id, company_id, counterparty, event_date FROM deals"
            "  WHERE headline_usd IS NULL AND counterparty IS NOT NULL"
            "  ORDER BY event_date DESC").fetchall()
        for deal in pending:
            head = party_head(deal["counterparty"])
            if len(head) < 3:
                continue
            texts = [(d["accession"], d["text"])
                     for d in terms_documents(conn, deal["company_id"],
                                              deal["event_date"])]
            if not any(head.lower() in (t or "").lower() for _a, t in texts):
                for filing in candidate_filings(conn, deal["company_id"],
                                                deal["event_date"]):
                    if filing["accession"] in seen:
                        texts.append((filing["accession"], seen[filing["accession"]]))
                        continue
                    if looked_up >= limit:
                        break
                    looked_up += 1
                    try:
                        body = deal_text(filing, fetch)
                    except Exception as exc:
                        errors.append(f"{filing['accession']}: {exc}")
                        body = ""
                    seen[filing["accession"]] = body
                    texts.append((filing["accession"], body))
                    time.sleep(_SLEEP_S)

            for accession, text in texts:
                if head.lower() not in (text or "").lower():
                    continue
                terms = deal_terms.parse(text, party=head)
                size = deal_terms.headline(terms)
                if size is None:
                    continue
                if is_own_revenue(conn, deal["company_id"], size):
                    continue
                conn.execute(
                    "UPDATE deals SET upfront_usd = ?, equity_usd = ?, milestones_usd = ?,"
                    "  option_usd = ?, total_usd = ?, headline_usd = ?,"
                    "  terms_evidence = ?, terms_source = ? WHERE id = ?",
                    (terms["upfront"], terms["equity"], terms["milestones"],
                     terms["option"], terms["total"], size, terms["evidence"],
                     accession, deal["id"]))
                filled += 1
                break
        conn.commit()
    finally:
        conn.close()
    return {"filled": filled, "fetched": looked_up, "errors": errors,
            "cleared": cleared}


def clear_misread_terms(conn) -> int:
    """Unfill every parsed terms row whose evidence sentence names no part of the party,
    so the next pass reads it again under the rule ``deal_terms.parse`` now applies.

    Until 2026-11-27 the parser took figures from anywhere in a document that mentioned
    the party. Lilly's earnings releases name each acquisition in a bullet, so nine
    acquisitions carried Boehringer Ingelheim's Jardiance milestone or the guidance raise
    as their terms, and a filled ``headline_usd`` kept them from ever being read again.
    A row whose total is below its own upfront or milestones was misread too, whatever its
    sentence names: Amgen's $7.1bn Soufflé deal was stored with a total of $200m, the top of
    its equity investment. A curated row is an analyst's and is left alone. Returns the rows
    cleared.
    """
    cleared = 0
    rows = conn.execute(
        "SELECT id, counterparty, terms_evidence, total_usd,"
        "       MAX(COALESCE(upfront_usd, 0), COALESCE(milestones_usd, 0)) AS largest"
        "  FROM deals"
        "  WHERE headline_usd IS NOT NULL AND terms_source IS NOT NULL"
        "    AND COALESCE(is_curated, 0) = 0").fetchall()
    for row in rows:
        words = deal_terms.party_words(party_head(row["counterparty"]))
        evidence = (row["terms_evidence"] or "").lower()
        impossible = row["total_usd"] is not None and row["total_usd"] < row["largest"]
        if (not impossible and words
                and any(re.search(r"\b" + re.escape(w), evidence) for w in words)):
            continue
        conn.execute(
            "UPDATE deals SET upfront_usd = NULL, equity_usd = NULL, milestones_usd = NULL,"
            "  option_usd = NULL, total_usd = NULL, headline_usd = NULL,"
            "  terms_evidence = NULL, terms_source = NULL WHERE id = ?", (row["id"],))
        cleared += 1
    if cleared:
        conn.commit()
    return cleared


def prune_parties(db_path=None) -> dict:
    """Drop deals whose counterparty is not one, and rejoin the names a filer spaced out.

    The party test guards new rows; this clears the ones written before it existed and
    keeps clearing them, so a rule tightened later reaches the whole table rather than
    only what arrives after it.
    """
    conn = db.get_connection(db_path)
    dropped = fixed = 0
    try:
        for row in conn.execute(
                "SELECT d.id, d.counterparty, d.quote, d.event_date_source, d.accession,"
                "       d.is_curated, c.name AS company, c.ticker"
                "  FROM deals d LEFT JOIN companies c ON c.id = d.company_id"
                " WHERE d.counterparty IS NOT NULL"
                "  AND d.deal_type IN ('acquisition', 'licensing', 'collaboration',"
                "                      'divestiture')").fetchall():
            tidy = unspace(row["counterparty"].strip())
            # For a news-sourced row the quote is the headline, so the rule that stops a
            # roundup or an award being read as a deal also clears the rows written
            # before it existed. It is not applied to a filing's quote: that is prose,
            # and a sentence about an acquisition will mention a headquarters or an award
            # in passing without being about either.
            from_news = (row["event_date_source"] or "") == "news" or not row["accession"]
            quote = row["quote"] or ""
            # A holder named where the party should be. The phrase sits right after the
            # captured name in the headline, which is how it is told from a company that
            # genuinely has subsidiaries.
            holder = bool(re.search(re.escape(tidy) + r"\W+" + _HOLDER_PHRASE.pattern,
                                    quote, re.I)) if from_news else False
            # A headline whose deal is done by someone else: "Azurity acquires Covis
            # Pharma" on AstraZeneca's page. Only a row the news route wrote, not a
            # filing's row that a headline redated, since a filing's quote is prose
            # ("the Company entered into"); only where the headline has a deal verb to
            # say who is doing it; and never an analyst's row.
            someone_else = (not row["accession"] and not row["is_curated"]
                            and row["company"]
                            and headline_buyer_named(quote, row["company"],
                                                     row["ticker"]) is False)
            # A merger agreement calls the buyer "Parent" and names it once, so the reader took
            # Biogen as the company Biogen bought. A company is not its own counterparty.
            itself = (not row["is_curated"] and row["company"]
                      and _party_key(tidy) == _party_key(row["company"]))
            if not is_party(tidy) or holder or someone_else or itself or (
                    from_news and NOT_OUR_DEAL.search(quote)):
                conn.execute("DELETE FROM deals WHERE id = ?", (row["id"],))
                dropped += 1
            elif tidy != row["counterparty"]:
                conn.execute("UPDATE deals SET counterparty = ? WHERE id = ?",
                             (tidy, row["id"]))
                fixed += 1
        conn.commit()
    finally:
        conn.close()
    return {"dropped": dropped, "fixed": fixed}


# --- China-linked business development -------------------------------------------
# The first pipeline-sourcing question an analyst asks of this universe, and it needs no
# new source: these headlines are already parsed and stored, including the "acquire
# China rights" shape the party parsers step over.

_CHINA = re.compile(
    r"\b(china|chinese|hong kong|shanghai|beijing|suzhou|hangzhou|chengdu)\b", re.I)

# Words that appear in half the company names in this universe and in half the
# headlines about anybody. Matching on one of them put "US lawmakers reveal policy to
# curb collaboration with Chinese biotech" on Krystal Biotech.
_GENERIC_NAME_WORDS = {
    "biotech", "biotechnology", "pharma", "pharmaceutical", "pharmaceuticals", "bio",
    "therapeutics", "sciences", "science", "medicines", "laboratories", "labs",
    "health", "holdings", "group", "inc", "inc.", "corp", "corp.", "co", "co.",
    "plc", "ltd", "ltd.", "limited", "the", "a/s", "sa", "ag", "nv", "and", "&",
}


def _own_words(name: str) -> list[str]:
    """The distinctive leading words of a company's name, generic ones removed."""
    words = re.split(r"[\s,\-]+", (name or "").lower())
    return [w for w in words if w and w not in _GENERIC_NAME_WORDS][:2]


def _one_per_day(rows: list[dict]) -> list[dict]:
    """One deal per company per day, because a news lane carries a deal once per story.

    Novartis and Argo arrived twice on 2025-09-03, as "Novartis licenses RNA drugs in
    deal with China-based Argo" and "Novartis signs up to $5.2 billion licensing deal
    with China's biotech Argo". GSK and Sino Biopharmaceutical arrived twice on
    2026-05-11, once under the abbreviation SBP Group. The counterparty cannot dedupe
    them, because it is "RNA" on one of those rows and "China's" on another: both are
    the party parser stopping early, which is the same weakness that put China in the
    field in the first place.

    The survivor is the row carrying an announced value, then the one from a filing,
    then the lowest id. Taking the priced row matters: it is the difference between a
    deal counted at nothing and one counted at $5.2 billion.
    """
    best: dict = {}
    for row in rows:
        key = (row["ticker"], row["event_date"])
        held = best.get(key)
        if held is None:
            best[key] = row
            continue
        rank = (lambda r: (0 if r.get("headline_usd") else 1,
                           0 if r.get("announced_value") else 1,
                           0 if r.get("accession") else 1, r["id"]))
        if rank(row) < rank(held):
            best[key] = row
    return list(best.values())


def china_linked(conn, ticker: str | None = None) -> dict:
    """Deals whose own stored text names a China connection, counted and valued.

    Two gates, both measured against the 1,115 stored rows before being written. A row
    is kept where its quote or counterparty names China, and then only where the row is
    genuinely about this company: a filing-sourced row already is, and a news-sourced
    one has to name the company in the headline. Twenty-one rows mention China and six
    of them are about somebody else entirely, including two copies of "Amoytop Acquires
    Skyline" filed under BioMarin and Regenxbio and a Novartis deal filed under
    Alnylam. A divestiture is dropped, since it is rights going the other way.

    The direction is not asserted, and that is a finding rather than a shortcut. A
    headline does not reliably state it: Alnylam's "Exclusive Agreement with BeOne
    Medicines for Commercialization of AMVUTTRA in China" is Alnylam licensing out, and
    Arrowhead's Visirna row is Arrowhead selling, yet both read as agreements with a
    Chinese party. So this counts China-linked business development and shows the
    quote, and anyone wanting the direction reads the sentence the company wrote.

    ``announced_value_total`` is the sum of the parsed figures, and only where every
    kept row carries one. Where any does not it is None, because a partial sum of
    announced consideration reads as a total and is not one. Two of the thirteen
    currently carry a figure, so the universe total is None and says so.
    """
    sql = ["""SELECT d.id, c.ticker, c.name, d.deal_type, d.counterparty, d.area,
                     d.event_date, d.quote, d.announced_value, d.announced_value_source,
                     d.headline_usd, d.accession, d.article_url, d.source_url
                FROM deals d JOIN companies c ON c.id = d.company_id"""]
    args: list = []
    if ticker:
        sql.append("WHERE c.ticker = ?")
        args.append(ticker.upper())
    rows = [dict(r) for r in conn.execute(" ".join(sql), args)]

    kept, refused = [], []
    for row in rows:
        haystack = f"{row['quote'] or ''} {row['counterparty'] or ''}"
        if not _CHINA.search(haystack):
            continue
        if (row["deal_type"] or "") == "divestiture":
            refused.append({**row, "why": "a divestiture, so rights go the other way"})
            continue
        named = any(w in (row["quote"] or "").lower()
                    for w in _own_words(row["name"]))
        if not row["accession"] and not named:
            refused.append({**row,
                            "why": "the headline does not name this company"})
            continue
        kept.append({**row, "evidence": "filing" if row["accession"] else "headline"})

    kept = _one_per_day(kept)
    kept.sort(key=lambda r: (r["event_date"] or "", r["id"]), reverse=True)
    # headline_usd is the announced consideration as a number. announced_value is the
    # phrase the release used, and is often a phrase and nothing more: Novartis and
    # Argo is stored as "up to $5.2 billion" with no figure parsed from it. The count
    # of deals stating a figure is the parsed one, because that is what can be summed.
    values = [r["headline_usd"] for r in kept]
    every_priced = bool(values) and all(v for v in values)
    return {"ticker": ticker.upper() if ticker else None,
            "count": len(kept),
            "companies": sorted({r["ticker"] for r in kept}),
            "announced_value_total": sum(values) if every_priced else None,
            "priced": sum(1 for v in values if v),
            "deals": kept, "refused": refused,
            "direction_stated": False}
