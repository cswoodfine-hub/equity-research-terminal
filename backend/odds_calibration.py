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
interval of the difference is below nought, and at least ``MIN_GATES`` gates stand behind
it: a handful of gates can put a bootstrap interval below nought by chance. Until then
every stake is the model's arithmetic and is labelled so (``line``), and no list orders
gates by the gap between the book's odds and the price's.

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


def table_odds(row: dict, rates: dict) -> tuple:
    """(the published table's odds for a scored gate, how they were read)."""
    gate = row.get("gate")
    if gate in rates:
        return rates[gate], "named gate"
    kind, title = row.get("catalyst_type") or "", row.get("title") or ""
    if _REGULATORY.search(kind):
        return rates.get("nda_to_approval"), "FDA decision"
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
    return bool(None not in (book, constant, high) and (r.get("n") or 0) >= MIN_GATES
                and book < constant and high < 0)


def line(report: dict | None) -> str:
    """The one sentence a page shows beside a stake, from the report."""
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


def _scored(conn) -> list:
    """call_log's scored gates with the resolved catalyst's type and title beside each."""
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
    return rows


def build(conn, draws: int = DRAWS, seed: int = SEED) -> dict:
    """The report from an open connection. See the module docstring."""
    rows = _scored(conn)
    as_of = conn.execute("SELECT MAX(as_of) FROM gate_calls").fetchone()[0]
    rates = _table_rates()
    basis: dict = {}
    for r in rows:
        r["table_odds"], how = table_odds(r, rates)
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
        "rows": [{k: r.get(k) for k in (
            "ticker", "asset_name", "gate", "gate_catalyst_id", "resolved_catalyst_id",
            "attributed_by", "trial", "study", "called_on", "event_date", "p",
            "table_odds", "passed", "source")} for r in rows],
        "method": ("each resolved gate on the last call strictly before its event, "
                   "attributed by the resolved catalyst or the gate's own study; Brier "
                   "against the in-sample pass rate and the all-indication published "
                   f"transition; AUC with ties half; {draws:,} seeded bootstrap draws"),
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
