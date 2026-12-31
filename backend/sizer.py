"""The model sizes the move a piece of news makes to an asset's inputs, and the code checks it.

Decided by the analyst on 2026-12-08: the model sets the size of a move, and anything
that changes an asset's value is written without waiting for a person at launch, a
person reviewing after (docs/plans/2026-12-08-news-to-valuation.md). This is that step.

For each event on a modelled asset that no stated legs priced:

1. **Context.** The event (its kind, outcome, quoted sentence and the document), the
   asset's current inputs with their sources, its catalysts, its stated legs, and the
   options market's priced move for the catalyst where one is on record.
2. **Proposal.** ``llm.judge`` (Opus, high effort, a fixed schema) returns proposals:
   the input, the new value, the figures it rests on and its reasoning. Or a nil with
   its reason: no basis is a nil, never an estimate.
3. **Checks, in code.** The input is one this kind of event may move; the value is in
   bounds (validate.py); the direction agrees with the event (a miss never raises the
   odds); every figure it rests on is found in the document or the book; the step is
   within the largest this kind may take (``BOUNDS``). A step past its bound is held for
   a person with the reasoning, not refused, so a genuinely large move still reaches
   the book.
4. **Second read.** A different model (``llm.SIZER_CHECK_MODEL``) is shown the evidence
   and the proposal and must agree. Disagreement holds.
5. **Write.** Through ``forecast_view.save_assumptions``, priced before and after, with
   the rule (``sizer:<kind>``) and the event on the ledger row, recorded in
   ``input_changes`` and placed on the review list (review.py) with a notification.

Every reply is stored (read_log), so the same event on the same inputs gives the same
answer on a re-run and the replay reads it for nothing. Your own numbers come first:
where stated legs priced the event the stepper used them, and a value a person edited
after the model's last write stands (the proposal is held).
"""
from __future__ import annotations

import json
import re
import sqlite3

import db
import events
import quote_match
import validate

STEP_FROM = "2026-12-08"
RULE_PREFIX = "sizer"
VERSION = "2026-12-08"

# The inputs a kind of event may move, the largest automatic step for each, and the
# direction the event allows. Points for odds (0 to 1); a share of the current value for
# a population or a peak share; years for a launch. Starting bounds, the analyst's to change.
BOUNDS = {
    "readout_final": {"pos": ("abs", 1.0), "penetration_peak_pct": ("rel", 0.5)},
    "readout_partial": {"pos": ("abs", 0.15)},
    "phase2": {"pos": ("abs", 0.15)},
    "approval": {"pos": ("abs", 1.0), "forecast_start_year": ("years", 3),
                 "eligible_pct": ("rel", 0.5)},
    "crl": {"pos": ("abs", 0.40), "forecast_start_year": ("years", 3)},
    "filing_accepted": {"pos": ("abs", 0.10), "forecast_start_year": ("years", 3)},
    "delay": {"forecast_start_year": ("years", 3)},
    "safety": {"pos": ("abs", 0.20), "penetration_peak_pct": ("rel", 1 / 3)},
    "class": {"pos": ("abs", 0.05)},
    # A CHMP positive opinion (step 9): an approval-stage move with a bound of its own,
    # since the European Commission still decides and the book's odds may be the FDA's.
    "positive_opinion": {"pos": ("abs", 0.25), "forecast_start_year": ("years", 2)},
}
# Which way each kind may move an input: +1 up only, -1 down only.
DIRECTION = {
    ("readout_final", "positive"): {"pos": +1}, ("readout_final", "negative"): {"pos": -1},
    ("readout_partial", "positive"): {"pos": +1}, ("readout_partial", "negative"): {"pos": -1},
    ("phase2", "positive"): {"pos": +1}, ("phase2", "negative"): {"pos": -1},
    ("approval", None): {"pos": +1},
    ("crl", None): {"pos": -1, "forecast_start_year": +1},
    ("filing_accepted", None): {"pos": +1},
    ("delay", None): {"forecast_start_year": +1},
    ("safety", None): {"pos": -1, "penetration_peak_pct": -1},
    # Class read-through (class_readthrough.py): a positive result for a drug of the
    # same mechanism raises the odds, a negative one lowers them.
    ("class", "positive"): {"pos": +1}, ("class", "negative"): {"pos": -1},
    # Odds up only; a launch earlier only, where Europe would now be the first market.
    ("positive_opinion", None): {"pos": +1, "forecast_start_year": -1},
}
REASON = {"readout_final": "readout", "readout_partial": "readout", "phase2": "readout",
          "approval": "label_change", "crl": "regulatory", "filing_accepted": "regulatory",
          "delay": "trial_delay", "safety": "regulatory", "class": "readout",
          "positive_opinion": "regulatory"}
# What a kind is, where its name alone does not say. Put in that kind's prompt only, so
# every other kind's prompt, and the reply stored against it, is unchanged.
KIND_NOTES = {
    # R7 (2026-12-24): a letter's generic effect is stepped by rule before the sizer reads
    # it (asset_rules.crl_branch), so the model sizes only what this letter adds.
    "crl": "a complete response letter: the regulator did not approve the application on "
           "this cycle. Where the odds' source names rule:crl_branch, the book has already "
           "moved them to the published chance of approval after a letter and the launch "
           "by the median delay to it, so do not lower them again for the letter as such. "
           "Move them further only for what this letter adds beyond a typical one: a new "
           "adequate and well-controlled study required (the drug is then back at the "
           "Phase 3 rate in the table under BOOK), a narrower population, or a safety "
           "finding. A letter on manufacturing or labelling alone adds nothing.",
    "positive_opinion": "a positive opinion of the EMA's committee (CHMP) recommending "
                        "approval in the EU. The European Commission's decision is still to "
                        "come. Move the odds toward approval only as far as the document and "
                        "the BOOK support, and the launch year only where Europe would be the "
                        "drug's first market.",
}
CONTEXT_KEYS = ("pos", "pos_success", "pos_failure", "penetration_peak_pct",
                "forecast_start_year", "eligible_pct", "list_price_per_patient",
                "base_revenue", "prevalence")

SYSTEM = """You size how one piece of news changes the inputs of a drug's revenue \
forecast in an equity research model. You are given the news (its kind, outcome, the \
sentence that states it and the document), the drug's current inputs with their sources, \
its catalysts, and any market or book evidence.

Return JSON only, in the schema. Rules, in order of importance:
1. Propose a change only to the inputs listed under ALLOWED, and only where the news bears \
on it. Leave everything else alone.
2. Every proposal rests on figures you can point to: copy into rests_on the exact phrases \
from the DOCUMENT or the BOOK that carry the numbers or facts you used. Never use a figure \
that appears in neither.
3. If neither the document nor the book gives you a basis for a size, return no proposals \
and say why in nil_reason. A missing basis is a nil, never an estimate.
4. Give each new value in the same unit as the current value shown (odds as a probability \
from 0 to 1; percentages as the current value writes them; years as a calendar year).
5. A partial result (an interim look, a cohort, a subgroup, a secondary endpoint) moves the \
odds less than a final primary result, unless the document says the trial stopped or will \
be filed on it.
6. reasoning is two or three plain sentences: what changed, why this size, what it rests on.
7. If the input shows a person edited it after the event, do not propose changing it.
8. An input marked [not read by the valuation] changes nothing; size the row the valuation \
reads instead (often the drug's own odds, which carry no indication).
9. A filing accepted, an approval or a final primary readout moves the drug to a new stage: \
its odds go to the published rate for the stage it now stands at, from the table under BOOK \
(a filing accepted: the Filed rate; an approval: 1.0), citing that table's line."""

SCHEMA = {
    "type": "object",
    "properties": {
        "proposals": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "key": {"type": "string"},
                "indication": {"type": ["string", "null"]},
                "new_value": {"type": "number"},
                "rests_on": {"type": "array", "items": {"type": "string"}},
                "reasoning": {"type": "string"},
            },
            "required": ["key", "indication", "new_value", "rests_on", "reasoning"],
            "additionalProperties": False}},
        "nil_reason": {"type": ["string", "null"]},
    },
    "required": ["proposals", "nil_reason"],
    "additionalProperties": False,
}

CHECK_SYSTEM = """You check a proposed change to a drug forecast's input against the \
evidence it cites. Agree only if the evidence supports the direction and the size is \
reasonable given the evidence and the drug's current inputs. Disagree if a cited figure is \
misread, the direction is wrong, the size is far larger or smaller than the evidence \
supports, or the news is about a different drug or study. Return JSON in the schema."""

CHECK_SCHEMA = {"type": "object",
                "properties": {"agree": {"type": "boolean"}, "why": {"type": "string"}},
                "required": ["agree", "why"], "additionalProperties": False}

_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


# --------------------------------------------------------------------------- context
def inputs(conn, asset_id: int) -> list:
    """The asset's base inputs the sizer may read or move, with their sources and when
    they last changed and by whom."""
    marks = ",".join("?" * len(CONTEXT_KEYS))
    rows = [dict(r) for r in conn.execute(
        f"""SELECT a.key, a.value, a.text_value, a.unit, a.source, a.region, a.year,
                   a.indication_id, i.name AS indication
              FROM assumptions a LEFT JOIN indications i ON i.id = a.indication_id
             WHERE a.asset_id = ? AND a.scenario = 'base' AND a.key IN ({marks})
             ORDER BY a.key, i.name""", (asset_id, *CONTEXT_KEYS))]
    for r in rows:
        last = conn.execute(
            """SELECT changed_at, reason, COALESCE(origin, 'person') AS origin FROM assumption_edits
                WHERE asset_id = ? AND key = ? AND scenario = 'base'
                  AND IFNULL(indication_id, 0) = IFNULL(?, 0)
                ORDER BY id DESC LIMIT 1""", (asset_id, r["key"], r["indication_id"])).fetchone()
        r["last_change"] = dict(last) if last else None
    return rows


def reads(conn, asset_id: int, rows: list) -> list:
    """The rows among ``rows`` the asset's valuation reads: each is moved in a trial
    build, and the ones that change the value are kept. On 2026-12-08 the sizer wrote
    Wilserdly's breast-cancer odds to 1.0 while the launch build reads the drug's own
    odds, still 0.92, and the approval moved nothing. Asking the engine is the only
    test that cannot fall out of step with how the engine works. A build that cannot
    run reads as every row, so nothing is dropped on an error."""
    import copy

    import assumptions as assumptions_module
    import forecast
    try:
        base_inputs = assumptions_module.load(conn, asset_id)
        base = forecast.build(base_inputs)["rnpv"]
    except Exception:                                               # noqa: BLE001
        return rows
    out = []
    for r in rows:
        if r.get("year") is not None or r.get("value") is None:
            out.append(r)
            continue
        trial = copy.deepcopy(base_inputs)
        if r.get("indication_id") is None:
            target = trial.setdefault("scalars", {})
        else:
            entry = next((i for i in trial.get("indications") or []
                          if i.get("indication_id") == r["indication_id"]), None)
            if entry is None:
                continue
            target = entry.setdefault("scalars", {})
        value = float(r["value"])
        target[r["key"]] = (value + 1 if r["key"] == "forecast_start_year"
                            else value * 0.5 if value else 0.5)
        try:
            moved = abs(forecast.build(trial)["rnpv"] - base) > 1e-6
        except Exception:                                           # noqa: BLE001
            moved = True
        if moved:
            out.append(r)
    return out


def context(conn, event: dict) -> str:
    """The BOOK section of the prompt: what the book holds about this asset."""
    asset = conn.execute(
        "SELECT a.id, a.brand_name, a.generic_name, a.is_marketed, c.ticker, c.name"
        " FROM assets a JOIN companies c ON c.id = a.owner_company_id WHERE a.id = ?",
        (event["asset_id"],)).fetchone()
    lines = [f"Company: {asset['name']} ({asset['ticker']})",
             f"Drug: {asset['brand_name'] or ''} {asset['generic_name'] or ''}".strip(),
             f"Marketed: {'yes' if asset['is_marketed'] else 'no'}", "", "Current inputs:"]
    rows = inputs(conn, event["asset_id"])
    used = {(r["key"], r["indication_id"]) for r in reads(conn, event["asset_id"], rows)}
    for r in rows:
        who = (r["last_change"] or {}).get("origin")
        r["unit"] = (r["unit"] or "") + ("" if (r["key"], r["indication_id"]) in used
                                         else " [not read by the valuation]")
        when = (r["last_change"] or {}).get("changed_at")
        val = r["value"] if r["value"] is not None else r["text_value"]
        lines.append(f"- {r['key']}{' [' + r['indication'] + ']' if r['indication'] else ''}"
                     f" = {val} {r['unit'] or ''} (source: {(r['source'] or '')[:160]};"
                     f" last set {when} by {who})")
    lines += ["", "Catalysts:"]
    for c in conn.execute(
            "SELECT id, catalyst_type, title, expected_date, status FROM catalysts"
            " WHERE asset_id = ? ORDER BY expected_date LIMIT 12", (event["asset_id"],)):
        lines.append(f"- {c['catalyst_type']}: {c['title']} due {c['expected_date']}"
                     f" ({c['status']})")
    if event.get("catalyst_id"):
        try:
            move = conn.execute(
                "SELECT * FROM implied_moves WHERE catalyst_id = ? ORDER BY rowid DESC LIMIT 1",
                (event["catalyst_id"],)).fetchone()
            if move is not None:
                m = dict(move)
                shown = {k: m[k] for k in m if k in ("implied_move", "move_pct", "event_only",
                                                     "quoted_at", "as_of") and m[k] is not None}
                if shown:
                    lines += ["", f"Options market before the event: {shown}"]
        except sqlite3.Error:
            pass
    lines += stage_rates(conn, event["asset_id"])
    return "\n".join(lines)


STAGES = ("Phase 2", "Phase 2/3", "Phase 3", "Filed")
# The stage a kind of news puts a drug at. A move to exactly that stage's published rate
# is the move the news makes, whatever its size, so the step limit does not hold it:
# Litfulo in vitiligo, 0.614 at Phase 3 to 0.941 filed, is past the 0.10 a filing may
# otherwise take alone.
STAGE_OF_KIND = {"filing_accepted": "Filed"}


def _is_stage_rate(conn, asset_id: int, stage: str, value) -> bool:
    import assumptions as assumptions_module
    try:
        inputs = assumptions_module.load(conn, asset_id)
    except Exception:                                               # noqa: BLE001
        return False
    row = (inputs.get("pos_by_area") or {}).get((inputs.get("therapeutic_area"), stage))
    return bool(row) and value is not None and abs(float(row["pos"]) - float(value)) < 1e-6


def stage_rates(conn, asset_id: int) -> list:
    """The book's own published odds of approval from each late stage, for the drug's
    therapeutic area (data/pos_by_area.csv, the BIO/Informa/QLS study). On 2026-12-08 the
    FDA accepted Litfulo's vitiligo filing and the sizer moved nothing, saying no source
    gave a size: the size was in the book, the filed-stage rate, and the prompt did not
    carry it. A filing accepted or a readout met moves the odds to the rate of the stage
    the drug now stands at, and this is where that rate comes from."""
    import assumptions as assumptions_module
    try:
        inputs = assumptions_module.load(conn, asset_id)
    except Exception:                                               # noqa: BLE001
        return []
    area, table = inputs.get("therapeutic_area"), inputs.get("pos_by_area") or {}
    rows = [(stage, table.get((area, stage))) for stage in STAGES]
    rows = [(stage, r) for stage, r in rows if r and r.get("pos") is not None]
    if not area or not rows:
        return []
    out = ["", f"Published odds of approval from each stage, {area} "
               "(BIO, Informa Pharma Intelligence and QLS Advisors, Clinical Development "
               "Success Rates 2011-2020; data/pos_by_area.csv):"]
    for stage, r in rows:
        extra = "; ".join(x for x in (r.get("sample_size"), r.get("note")) if x)
        out.append(f"- {area}, {stage}: {r['pos']}" + (f" ({extra})" if extra else ""))
    return out


def prompt(conn, event: dict) -> str:
    allowed = BOUNDS.get(event["kind"], {})
    read_through = ""
    if event.get("read_through"):
        import class_readthrough
        read_through = class_readthrough.prompt_lines(event)
    note = KIND_NOTES.get(event["kind"])
    return (f"KIND: {event['kind']}\n" + (f"KIND NOTE: {note}\n" if note else "")
            + f"OUTCOME: {event.get('outcome') or 'n/a'}\n"
            f"ALLOWED: {', '.join(allowed)}\n\n{read_through}"
            f"NEWS SENTENCE: {event.get('quote') or ''}\n\n"
            f"BOOK:\n{context(conn, event)}\n\n"
            f"DOCUMENT:\n{(event.get('document') or event.get('quote') or '')[:40000]}")


# --------------------------------------------------------------------------- checks
def _current(conn, asset_id: int, key: str, indication: str | None) -> list:
    rows = [r for r in inputs(conn, asset_id) if r["key"] == key]
    if indication:
        rows = [r for r in rows if _norm(r["indication"] or "") == _norm(indication)] or rows
    return rows


def check(conn, event: dict, proposal: dict, sources: str) -> tuple:
    """(verdict, reason, rows) for one proposal: 'apply', 'hold' or 'refuse'."""
    key = proposal.get("key")
    bound = BOUNDS.get(event["kind"], {}).get(key)
    if bound is None:
        return "refuse", f"{event['kind']} may not move {key}", []
    rows = _current(conn, event["asset_id"], key, proposal.get("indication"))
    if not rows:
        return "refuse", f"the asset holds no {key} to move", []
    read = reads(conn, event["asset_id"], rows)
    if not read:
        return "refuse", f"the valuation reads none of this asset's {key} rows, so moving one changes nothing", rows
    if len(read) < len(rows):
        rows = read                  # the row the value is built on, whatever was named
    if len(rows) > 1 and not proposal.get("indication"):
        return "hold", f"{key} is held for {len(rows)} indications and none was named", rows
    rows = rows[:1]
    new = proposal.get("new_value")
    why = validate.check(conn, event["asset_id"], {"key": key, "value": new,
                                                   "indication_id": rows[0]["indication_id"]})
    if why:
        return "refuse", why, rows
    # A person who has already set this input since the news broke has answered it:
    # their value stands and the proposal waits for them.
    last = rows[0]["last_change"] or {}
    if (last.get("origin") == "person"
            and last.get("reason") not in ("initial_seed", "seed_correction", "seed_retraction")
            and event.get("event_date") and str(last.get("changed_at") or "")[:10]
            >= str(event["event_date"])[:10]):
        return "hold", "a person set this input after the news; their value stands", rows
    old = rows[0]["value"]
    if old is None:
        return "refuse", f"{key} has no current value to step from", rows
    want = DIRECTION.get((event["kind"], event.get("outcome")), DIRECTION.get(
        (event["kind"], None), {})).get(key)
    if want and (new - old) * want < 0:
        return "refuse", f"the event cannot move {key} that way ({old} to {new})", rows
    for phrase in proposal.get("rests_on") or []:
        # The words and figures, not the spacing: Saphnelo's lupus win of 2026-12-22 was
        # refused for a non-breaking space in the filing (quote_match.py).
        if not quote_match.states(sources, phrase, least=1):
            return "refuse", f"it rests on words found in neither the document nor the book: {phrase[:120]}", rows
    if not proposal.get("rests_on"):
        return "refuse", "it rests on nothing it cited", rows
    kind_, limit = bound
    step = abs(new - old)
    over = (step > limit + 1e-9 if kind_ in ("abs", "years")
            else (old and step / abs(old) > limit + 1e-9))
    if over and key == "pos" and event["kind"] in STAGE_OF_KIND and _is_stage_rate(
            conn, event["asset_id"], STAGE_OF_KIND[event["kind"]], new):
        over = False         # the published rate of the stage the news puts the drug at
    if over:
        return "hold", f"a step of {step:g} on {key} is past the {limit:g} this kind may take alone", rows
    return "apply", None, rows


def second_read(conn, event: dict, proposal: dict, ask) -> tuple:
    import llm
    user = (f"EVIDENCE:\n{prompt(conn, event)}\n\nPROPOSAL:\n{json.dumps(proposal)}")
    got = json.loads(ask(CHECK_SYSTEM, user, CHECK_SCHEMA, llm.SIZER_CHECK_MODEL))
    return bool(got.get("agree")), str(got.get("why") or "")[:400]


# --------------------------------------------------------------------------- the pass
def _marker(event: dict) -> str:
    return (f"{event['event_id']}|{RULE_PREFIX}:{event['kind']}|{event['ticker']}"
            f"|asset:{event['asset_id']}|*")


def _record(conn, event, key, status, old, new, reason, suffix=None) -> None:
    change_key = _marker(event) if key == "*" else (
        f"{event['event_id']}|{RULE_PREFIX}:{event['kind']}|{event['ticker']}"
        f"|asset:{event['asset_id']}|{key}{suffix or ''}")
    conn.execute(
        """INSERT OR IGNORE INTO input_changes (change_key, event_id, rule_id, rule_version,
               ticker, asset_name, catalyst_id, key, old_value, new_value, status, reason,
               created_at, decided_at, decided_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'sizer')""",
        (change_key, event["event_id"], f"{RULE_PREFIX}:{event['kind']}", VERSION,
         event["ticker"], event.get("asset_name"), event.get("catalyst_id"), key, old, new,
         status, (reason or "")[:900], events.now(), events.now()))


def size(db_path, event: dict, ask=None) -> dict:
    """Size one event. Returns {"applied", "held", "refused", "nil"}. ``ask`` is
    llm.judge's signature (system, user, schema, model) for tests."""
    import forecast_view
    import llm
    import review
    ask = ask or (lambda system, user, schema, model=None: llm.judge(system, user, schema, model))
    out = {"applied": [], "held": [], "refused": [], "nil": None}
    conn = db.get_connection(db_path)
    try:
        if conn.execute("SELECT 1 FROM input_changes WHERE change_key = ?",
                        (_marker(event),)).fetchone() or events.decided_before_a_merge(
                            conn, event["event_id"], f"{RULE_PREFIX}:{event['kind']}",
                            event["ticker"], "*"):
            return out
        if review.demoted(conn, f"{RULE_PREFIX}:{event['kind']}"):
            _record(conn, event, "*", "held", None, None,
                    "this kind of event is demoted: a person reversed too many of its writes")
            conn.commit()
            out["nil"] = "demoted"
            return out
        user = prompt(conn, event)
    finally:
        conn.close()
    reply = json.loads(ask(SYSTEM, user, SCHEMA, None))
    proposals = reply.get("proposals") or []
    conn = db.get_connection(db_path)
    try:
        if not proposals:
            out["nil"] = reply.get("nil_reason") or "no input moves"
            _record(conn, event, "*", "nil", None, None, out["nil"])
            conn.commit()
            return out
        writes, records = [], []
        for p in proposals:
            verdict, why, rows = check(conn, event, p, user)
            old = rows[0]["value"] if rows else None
            if verdict == "apply":
                agree, said = second_read(conn, event, p, ask)
                if not agree:
                    verdict, why = "hold", f"the second read disagreed: {said}"
            if verdict == "apply":
                writes.append((p, rows[0]))
            else:
                bucket = "held" if verdict == "hold" else "refused"
                out[bucket].append({"key": p.get("key"), "why": why, "value": p.get("new_value")})
                # One record a proposal, not a key: on 2026-12-08 a held proposal for
                # Wilserdly's odds took the key, and the write made for the named
                # indication beside it was never recorded, so no review list showed it.
                records.append((p.get("key") or "?", "held" if verdict == "hold" else "nil",
                                old, p.get("new_value"),
                                f"{why}. The model's reasoning: {p.get('reasoning')}",
                                f"|for:{p.get('indication') or 'unnamed'}"))
        # Recorded once every second read is in: a record written before the next
        # proposal's second read held the book's write lock through that model call.
        for key, status, old, new, reason, suffix in records:
            _record(conn, event, key, status, old, new, reason, suffix=suffix)
        _record(conn, event, "*", "sized", None, None,
                f"{len(writes)} to write, {len(out['held'])} held, {len(out['refused'])} refused")
        conn.commit()
    finally:
        conn.close()
    for p, row in writes:
        saved = forecast_view.save_assumptions(
            db_path, event["ticker"], event["asset_id"],
            [{"indication_id": row["indication_id"], "region": row["region"], "scenario": "base",
              "key": p["key"], "year": row["year"], "value": p["new_value"],
              "unit": row["unit"],
              "source": f"sized by the model on {event['kind']} ({event['event_id']}): "
                        + "; ".join(p.get("rests_on") or [])[:400],
              "note": p.get("reasoning")}],
            reason=REASON.get(event["kind"], "readout"), rationale=p.get("reasoning"),
            trigger_ref=(f"catalyst:{event['catalyst_id']}" if event.get("catalyst_id") else None),
            changed_by="sizer", event_id=event["event_id"],
            rule_id=f"{RULE_PREFIX}:{event['kind']}")
        conn = db.get_connection(db_path)
        try:
            effect = ""
            if saved and saved.get("rnpv_before") is not None and saved.get("rnpv_after") is not None:
                effect = f"; rNPV {saved['rnpv_before']:,.0f} to {saved['rnpv_after']:,.0f}"
            _record(conn, event, p["key"], "applied", row["value"], p["new_value"],
                    f"{p.get('reasoning')}{effect}", suffix=f"|ind:{row['indication_id']}")
            events.mark_applied(conn, event["event_id"])
            conn.commit()
        finally:
            conn.close()
        out["applied"].append({"key": p["key"], "from": row["value"], "to": p["new_value"],
                               "why": p.get("reasoning")})
    return out


def _first_seen(conn, event: dict) -> str | None:
    """When the news was first seen, else its date: what the backstop's age is read from."""
    try:
        got = conn.execute("SELECT first_seen_at FROM news_events WHERE event_id = ?",
                           (event["event_id"],)).fetchone()
    except sqlite3.Error:
        got = None
    return (got[0] if got and got[0] else None) or event.get("event_date")


def run(db_path=None, ask=None, since: str = STEP_FROM) -> dict:
    """Size every event that owes it. Returns counts and one line a write.

    One writer: the model's answer to the same event need not be the same twice, so this
    Mac sizes (where the watch reads first) and the scheduled run sizes only as the 12 hour
    backstop for an event the Mac has not decided (one_writer.py)."""
    import one_writer
    import sizer_events
    conn = db.get_connection(db_path)
    try:
        todo = sizer_events.pending(conn, since)
        # The scheduled run decides only what the Mac has not, and only once the event
        # is BACKSTOP_HOURS old (one_writer.py); the Mac's decisions, applied first,
        # have already put their markers in, so those events are not pending here.
        held_back = [e for e in todo if not one_writer.may_decide(_first_seen(conn, e))]
        todo = [e for e in todo if e not in held_back]
        # A delay is sized by rule (asset_rules.launch_delay), not by the model: an event
        # the rule has decided is not sized a second time.
        import asset_rules
        todo = [e for e in todo if e.get("kind") != "delay"
                or not asset_rules.decided(conn, e["event_id"], asset_rules.DELAY)]
    finally:
        conn.close()
    got = {"events": len(todo), "applied": 0, "held": 0, "nil": 0, "lines": [], "errors": []}
    for event in todo:
        try:
            res = size(db_path, event, ask)
        except Exception as exc:                                     # noqa: BLE001
            # The model or the forecast did not answer: decided nothing, asked again next pass.
            got["errors"].append(f"{event['ticker']} {event['kind']}: {type(exc).__name__}: {exc}"[:200])
            continue
        got["applied"] += len(res["applied"])
        got["held"] += len(res["held"])
        got["nil"] += bool(res["nil"])
        for a in res["applied"]:
            got["lines"].append(f"{event['ticker']} {event.get('asset_name') or ''}: {a['key']} "
                                f"{a['from']:g} to {a['to']:g} ({event['kind']})")
    return got


if __name__ == "__main__":
    import env  # noqa: F401  the model key
    print(json.dumps(run(), indent=1, default=str))
