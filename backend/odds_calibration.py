"""Whether the book's gate odds are calibrated, and so whether a stake can be read as an
edge (roadmap R7, audit W2-09 and W7-04).

A stake is the book's arithmetic: the odds times what passing is worth, against what
failing leaves. It is an edge only where the odds say more than anyone could without the
book. So this sets the book's odds on every gate that has resolved beside two plain
alternatives:

- a constant: the share of these same gates that passed, the best single number in
  hindsight (its Brier score is that share times one less it);
- the published table: the all-indication transition for the gate (BIO / Informa / QLS
  2011-2020, ``data/pos_transitions.csv``), where the book's odds start before any area,
  cut or stated leg. A stated-leg gate names no transition: an FDA decision takes the
  NDA/BLA step and a readout the step of the phase its title leads with; a gate with
  neither is scored on the book's own odds there and counted (``table_basis``).

Each gate is scored on the last call the book made strictly before its event, attributed
by the catalyst that resolved or by the gate's own study and nothing else
(``call_log.scored_gates``). The report gives n, each Brier score, the AUC (the chance a
gate that passed carried higher odds than one that failed, ties counted half) and seeded
bootstrap 95% intervals for the book's Brier less each alternative's, the constant refit
on every draw.

``edge_shown`` is True only where the book's Brier is below the constant's, the whole
interval of the difference is below nought, at least ``MIN_GATES`` gates stand behind
it (a handful of gates can put a bootstrap interval below nought by chance), and the
book still beats the constant whichever way the silent windows went. Until then
every stake is the model's arithmetic and is labelled so (``line``), and no list orders
gates by the gap between the book's odds and the price's.

Three things the first report could not say (audit OG-5, 2026-12-28):

- **By basis** (``by_basis``). A gate's odds are a regulator's decision's, the analyst's
  stated legs, an indication layer's or a derived placement's, and one Brier over all
  four hides which of them is being tested. Rows whose odds are the table's own rate are
  marked (``table_equal``): on those, the book against the table is the table against
  itself. Three of the first thirteen scored gates were layer gates at the
  all-indications 0.578.
- **A decision is scored against the first cycle.** A met or missed PDUFA is approval or a
  letter at that decision, so the table's alternative for it is the NDA/BLA rate times
  CDER's first-cycle share (``approval_tree``), not the eventual rate.
- **Silent windows** (``silent``). A gate the book called whose readout window then closed
  with nothing seen is in no score, and failures are announced less often than wins. The
  report counts them and gives the Brier and pass rate if every one had failed and if
  every one had passed: the truth lies between, and a claim that survives only one of
  the two is not shown. A window on an extension or a safety study
  (``extension_studies.not_registrational``) is counted and left out of the bounds, since
  it could not have read out a pass or a fail.

The interval a page prints beside published odds is the sampling error of the published
counts alone (``odds_display``). It says nothing of whether that table's level fits this
book's gates; ``interval_basis`` says so in the report, beside the record that would.

Computed on read, with no table of its own; held per book version in the process.

Not the readout record: the 113 announced Phase 3 readouts behind the audit's Brier of
0.202 against 0.151 for a constant lean positive (failures are announced less, W7-21), so
the odds are not recalibrated on them. This reads only what the book said beforehand.
"""

from __future__ import annotations

import re
import threading

import db

DRAWS = 10_000
SEED = 20261224
LEVEL = 0.95
MIN_GATES = 20
TABLE = ("area", "All indications")
_REGULATORY = re.compile(r"pdufa|decision|approval|regulatory|filing", re.I)
_TITLE_PHASE = re.compile(r"^\s*Phase\s+(2/3|3|2)\b", re.I)
_PHASE_GATE = {"3": "p3_to_nda", "2/3": "p3_to_nda", "2": "p2_to_p3"}

_held: dict = {}
_lock = threading.Lock()


def _minus(value: float) -> str:
    return ("−" if value < 0 else "+") + f"{abs(value):.2f}"


def auc(odds: list, passed: list) -> float | None:
    """The chance a gate that passed carried higher odds than one that failed, ties
    counted half (Mann-Whitney). None where every gate went one way."""
    won = [p for p, y in zip(odds, passed) if y]
    lost = [p for p, y in zip(odds, passed) if not y]
    if not won or not lost:
        return None
    return sum((a > b) + 0.5 * (a == b) for a in won for b in lost) / (len(won) * len(lost))


def brier(odds: list, passed: list) -> float | None:
    if not passed:
        return None
    return sum((p - float(y)) ** 2 for p, y in zip(odds, passed)) / len(passed)


def _table_rates() -> dict:
    import odds_display
    return {gate: rate for (cut, group, gate), (rate, _n) in odds_display.transitions().items()
            if (cut, group) == TABLE}


def _first_cycle(rate):
    """The table's NDA/BLA rate as the chance of approval at the decision itself."""
    import approval_tree
    return None if rate is None else approval_tree.first_cycle(rate)


def table_odds(row: dict, rates: dict) -> tuple:
    """(the published table's odds for a scored gate, how they were read). A regulator's
    decision resolves on its first cycle, so the table's odds for it are the NDA/BLA
    rate times CDER's first-cycle share."""
    gate = row.get("gate")
    kind, title = row.get("catalyst_type") or "", row.get("title") or ""
    if _REGULATORY.search(kind) or gate == "nda_to_approval":
        return _first_cycle(rates.get("nda_to_approval")), "FDA decision, first cycle"
    if gate in rates:
        return rates[gate], "named gate"
    phase = _TITLE_PHASE.match(title)
    if phase and _PHASE_GATE.get(phase.group(1)) in rates:
        return rates[_PHASE_GATE[phase.group(1)]], "phase in the title"
    return row["p"], "the book's own odds"


def _interval(draws, level: float = LEVEL) -> dict:
    import numpy as np
    tail = (1.0 - level) / 2.0 * 100.0
    low, high = np.percentile(draws, [tail, 100.0 - tail])
    return {"low": round(float(low), 4), "high": round(float(high), 4)}


def _bootstrap(odds: list, passed: list, table: list, draws: int, seed: int) -> dict:
    """Seeded resamples of the scored gates: the book's Brier less the constant's (refit on
    each resample) and less the table's."""
    import numpy as np
    p, y, t = np.array(odds), np.array(passed, dtype=float), np.array(table)
    rng = np.random.Generator(np.random.PCG64(seed))
    index = rng.integers(0, len(y), size=(draws, len(y)))
    yb = y[index]
    book = ((p[index] - yb) ** 2).mean(axis=1)
    rate = yb.mean(axis=1)
    return {"constant": _interval(book - rate * (1.0 - rate)),
            "table": _interval(book - ((t[index] - yb) ** 2).mean(axis=1))}


def edge_shown(report: dict | None) -> bool:
    """True only where the book's gate odds beat the constant, the whole 95% interval of
    the difference is below nought, and MIN_GATES or more gates stand behind it."""
    r = report or {}
    scores = r.get("brier") or {}
    gap = ((r.get("difference") or {}).get("constant") or {})
    book, constant, high = scores.get("book"), scores.get("constant"), gap.get("high")
    if not (None not in (book, constant, high) and (r.get("n") or 0) >= MIN_GATES
            and book < constant and high < 0):
        return False
    # And it has to hold whichever way the silent windows went (audit OG-5): a score
    # that beats the constant only because unannounced results are left out is not one.
    quiet = r.get("silent") or {}
    for bound in ("if_all_failed", "if_all_passed"):
        scores = (quiet.get(bound) or {}).get("brier") or {}
        if scores and not scores["book"] < scores["constant"]:
            return False
    return True


def _silent_clause(report: dict) -> str:
    """What the line adds where called gates closed with nothing seen."""
    quiet = (report.get("silent") or {}).get("counted") or 0
    if not quiet:
        return ""
    return (f" {quiet} more called gate{'' if quiet == 1 else 's'} closed with nothing "
            "seen and are not in the score.")


def line(report: dict | None) -> str:
    """The one sentence a page shows beside a stake, from the report."""
    return _line(report) + _silent_clause(report or {})


def _line(report: dict | None) -> str:
    r = report or {}
    when = f" ({r['as_of']})" if r.get("as_of") else ""
    n = r.get("n") or 0
    scores = r.get("brier") or {}
    if not n or scores.get("book") is None:
        return ("Not an edge: no resolved gate has been scored against the book's odds "
                f"yet{when}.")
    gates = f"{n} resolved gate{'' if n == 1 else 's'}"
    said = (f"the book's gate odds scored Brier {scores['book']:.2f} against "
            f"{scores['constant']:.2f} for a constant")
    gap = (r.get("difference") or {}).get("constant") or {}
    span = (f"{_minus(gap['low'])} to {_minus(gap['high'])}"
            if gap.get("low") is not None else None)
    if edge_shown(r):
        return f"On {gates} {said}, the difference {span}{when}."
    if scores["book"] >= scores["constant"]:
        return f"Not an edge: on {gates} {said}{when}."
    if n < MIN_GATES:
        return (f"Not an edge yet: on {gates} {said}, too few gates to show one (at least "
                f"{MIN_GATES}){when}.")
    return (f"Not an edge yet: on {gates} {said}, and the interval of the difference "
            f"({span}) includes nought{when}.")


BASES = ("decision", "stated", "layer", "derived")
# How close odds must sit to the table's to be the table's own rate.
TABLE_EQUAL = 5e-4


def _basis(conn, catalyst_type, catalyst_id, named: bool) -> str:
    """What a gate's odds rest on: a regulator's decision (the approval tree), the
    analyst's stated legs (no named rate on the call), an indication layer (a named rate
    on a product on sale) or a derived placement (a named rate on a drug not yet
    approved). The product is the catalyst's as the book holds it today, through its
    study where it has one: an old call's own asset id can name another asset since
    (lutikizumab's calls of October carry an id a generic antibiotic now has)."""
    if _REGULATORY.search(catalyst_type or ""):
        return "decision"
    if not named:
        return "stated"
    selling = conn.execute(
        """SELECT a.is_marketed FROM catalysts c
             LEFT JOIN trials t ON t.nct_id = substr(c.description, 1, 11)
             JOIN assets a ON a.id = COALESCE(t.asset_id, c.asset_id)
            WHERE c.id = ?""", (catalyst_id,)).fetchone() if catalyst_id else None
    return "layer" if selling and selling[0] else "derived"


def _named(conn, catalyst_id, as_of) -> bool:
    """Whether the call carried a named gate rate (``gate_calls.p_gate``)."""
    got = conn.execute("SELECT p_gate FROM gate_calls WHERE catalyst_id IS ? AND as_of = ?"
                       " ORDER BY id DESC LIMIT 1", (catalyst_id, as_of)).fetchone()
    return bool(got) and got[0] is not None


def _scored(conn) -> list:
    """call_log's scored gates with the resolved catalyst's type and title, and what the
    odds rested on, beside each."""
    import call_log
    rows = call_log.scored_gates(conn)
    ids = sorted({r["resolved_catalyst_id"] for r in rows})
    about = {}
    if ids:
        marks = ",".join("?" * len(ids))
        about = {r["id"]: (r["catalyst_type"], r["title"]) for r in conn.execute(
            f"SELECT id, catalyst_type, title FROM catalysts WHERE id IN ({marks})", ids)}
    for r in rows:
        r["catalyst_type"], r["title"] = about.get(r["resolved_catalyst_id"], (None, None))
        r["basis"] = _basis(conn, r["catalyst_type"], r["gate_catalyst_id"],
                            _named(conn, r["gate_catalyst_id"], r["called_on"]))
    return rows


def silent_gates(conn) -> list:
    """Gates the book called whose readout window then closed with nothing seen: the
    catalyst stands "unknown" with no met or missed since, and a call was made before
    the day it closed. Each on its last such call, with whether the study could have
    read out a pass or a fail at all."""
    import call_log
    import catalyst_outcomes
    import extension_studies
    out = []
    try:
        closed = conn.execute(
            f"""SELECT c.id, c.catalyst_type, c.title, c.asset_id, c.description,
                       c.source_url, co.ticker, res.source, res.resolved_at
                  FROM catalysts c JOIN companies co ON co.id = c.company_id
                  JOIN catalyst_resolutions res ON res.catalyst_id = c.id
                 WHERE c.status = 'unknown' AND res.outcome = 'unknown'
                   AND res.id = (SELECT MAX(o.id) FROM catalyst_resolutions o
                                  WHERE o.catalyst_id = c.id AND o.outcome = 'unknown')
                   AND NOT EXISTS (SELECT 1 FROM catalyst_resolutions o
                                    WHERE o.catalyst_id = c.id AND o.id > res.id
                                      AND o.outcome IN ('met', 'missed',
                                                        '{catalyst_outcomes.REOPENED}'))
                 ORDER BY res.resolved_at, c.id""").fetchall()
    except Exception:                                              # noqa: BLE001
        return out
    for c in closed:
        day = str(c["resolved_at"])[:10]
        call = conn.execute(
            """SELECT id, as_of, ticker, catalyst_id, asset_id, asset_name, gate, trial,
                      p_gate, pos_now, pos_success, pos_failure FROM gate_calls
                WHERE catalyst_id = ? AND as_of < ? ORDER BY as_of DESC, id DESC LIMIT 1""",
            (c["id"], day)).fetchone()
        if call is None:
            continue
        p = call_log.p_in_force(call)
        if p is None:
            continue
        nct = call["trial"] or next(iter(re.findall(
            r"NCT\d{8}", f"{c['description'] or ''} {c['source_url'] or ''}")), None)
        study = conn.execute("SELECT title, primary_outcome FROM trials WHERE nct_id = ?",
                             (nct,)).fetchone() if nct else None
        out.append({
            "ticker": c["ticker"], "asset_name": call["asset_name"], "gate": call["gate"],
            "gate_catalyst_id": c["id"], "trial": nct, "called_on": call["as_of"],
            "closed_on": day, "source": c["source"], "p": p,
            "basis": _basis(conn, c["catalyst_type"], c["id"], call["p_gate"] is not None),
            "registrational": not (study and extension_studies.not_registrational(
                study["title"], study["primary_outcome"]))})
    return out


def _with_silent(odds: list, passed: list, silent: list, outcome: bool) -> dict:
    """The score if every silent gate had gone one way."""
    all_odds = odds + [r["p"] for r in silent]
    all_passed = passed + [outcome] * len(silent)
    n = len(all_passed)
    rate = sum(all_passed) / n if n else None
    return {"n": n, "pass_rate": rate,
            "brier": {"book": brier(all_odds, all_passed),
                      "constant": (rate * (1.0 - rate)) if n else None},
            "auc": auc(all_odds, all_passed)}


def _silent_report(conn, odds: list, passed: list) -> dict:
    rows = silent_gates(conn)
    could = [r for r in rows if r["registrational"]]
    return {"n": len(rows), "not_registrational": len(rows) - len(could),
            "counted": len(could),
            "mean_odds": (sum(r["p"] for r in could) / len(could)) if could else None,
            "if_all_failed": _with_silent(odds, passed, could, False) if could else None,
            "if_all_passed": _with_silent(odds, passed, could, True) if could else None,
            "rows": rows}


def _by_basis(rows: list) -> dict:
    out = {}
    for name in BASES:
        mine = [r for r in rows if r["basis"] == name]
        if not mine:
            continue
        odds, passed = [r["p"] for r in mine], [bool(r["passed"]) for r in mine]
        out[name] = {"n": len(mine), "passed": sum(passed),
                     "pass_rate": sum(passed) / len(mine),
                     "mean_odds": sum(odds) / len(mine),
                     "brier": {"book": brier(odds, passed),
                               "table": brier([r["table_odds"] for r in mine], passed)},
                     "table_equal": sum(1 for r in mine if r["table_equal"])}
    return out


INTERVAL_BASIS = ("The interval printed beside published odds is the sampling error of the "
                  "published counts (2011 to 2020) and nothing more. Whether that table's "
                  "level fits this book's gates is what this record tests, and it is too "
                  "short to say.")


def build(conn, draws: int = DRAWS, seed: int = SEED) -> dict:
    """The report from an open connection. See the module docstring."""
    rows = _scored(conn)
    as_of = conn.execute("SELECT MAX(as_of) FROM gate_calls").fetchone()[0]
    rates = _table_rates()
    basis: dict = {}
    for r in rows:
        r["table_odds"], how = table_odds(r, rates)
        r["table_equal"] = (r["table_odds"] is not None
                            and abs(r["p"] - r["table_odds"]) <= TABLE_EQUAL)
        basis[how] = basis.get(how, 0) + 1
    odds = [r["p"] for r in rows]
    passed = [bool(r["passed"]) for r in rows]
    table = [r["table_odds"] for r in rows]
    n = len(rows)
    rate = (sum(passed) / n) if n else None
    out = {
        "as_of": as_of, "n": n, "passed": sum(passed), "pass_rate": rate,
        "mean_odds": (sum(odds) / n) if n else None,
        "brier": {"book": brier(odds, passed),
                  "constant": (rate * (1.0 - rate)) if n else None,
                  "table": brier(table, passed)},
        "auc": auc(odds, passed),
        "difference": ({"constant": None, "table": None} if not n else None),
        "draws": draws, "seed": seed, "level": LEVEL, "min_gates": MIN_GATES,
        "table_basis": basis,
        "by_basis": _by_basis(rows),
        "table_equal": sum(1 for r in rows if r["table_equal"]),
        "silent": _silent_report(conn, odds, passed),
        "interval_basis": INTERVAL_BASIS,
        "rows": [{k: r.get(k) for k in (
            "ticker", "asset_name", "gate", "gate_catalyst_id", "resolved_catalyst_id",
            "attributed_by", "trial", "study", "called_on", "event_date", "p",
            "table_odds", "passed", "source", "basis", "table_equal")} for r in rows],
        "method": ("each resolved gate on the last call strictly before its event, "
                   "attributed by the resolved catalyst or the gate's own study; Brier "
                   "against the in-sample pass rate and the all-indication published "
                   "transition (a regulator's decision against that rate at CDER's "
                   f"first-cycle share); AUC with ties half; {draws:,} seeded bootstrap "
                   "draws; gates whose window closed with nothing seen are counted apart "
                   "and scored both ways"),
    }
    if n:
        gaps = _bootstrap(odds, passed, table, draws, seed)
        scores = out["brier"]
        out["difference"] = {
            "constant": {"point": round(scores["book"] - scores["constant"], 4),
                         **gaps["constant"]},
            "table": {"point": round(scores["book"] - scores["table"], 4),
                      **gaps["table"]}}
    out["edge_shown"] = edge_shown(out)
    out["line"] = line(out)
    return out


def report(db_path=None, conn=None) -> dict:
    """The calibration report for a book, held per book version (``db.version``)."""
    if conn is not None:
        return build(conn)
    key = (db.version(db_path), DRAWS, SEED)
    with _lock:
        if key in _held:
            return _held[key]
    connection = db.get_connection(db_path)
    try:
        got = build(connection)
    finally:
        connection.close()
    with _lock:
        _held.clear()
        _held[key] = got
    return got


def summary(db_path=None) -> dict:
    """What a page that shows a stake carries: the line, whether an edge is shown and the
    figures behind it. Never raises: a record that cannot be read is said, and no edge is
    shown."""
    try:
        got = report(db_path)
    except Exception as exc:  # noqa: BLE001  a caveat must never take a page down
        return {"edge_shown": False, "n": None, "as_of": None,
                "line": ("Not an edge: the record of resolved gates could not be read "
                         f"({type(exc).__name__})."),
                "brier_book": None, "brier_constant": None, "auc": None}
    scores = got.get("brier") or {}
    return {"edge_shown": got["edge_shown"], "n": got["n"], "as_of": got["as_of"],
            "line": got["line"], "brier_book": scores.get("book"),
            "brier_constant": scores.get("constant"), "brier_table": scores.get("table"),
            "auc": got.get("auc")}
