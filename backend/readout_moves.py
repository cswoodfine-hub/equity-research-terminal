"""How far a share is likely to move on a Phase 2 or 3 result, from what similar shares did.

The terminal showed one figure for this: the change in the model's own value a share when a
readout moves the odds, over the price. That is a change in our value, not a forecast of the
share. On 18 results since the call log began it read a median 0.05% against a 3.1% actual
move, and at four companies it showed a loss of more than the whole price.

This module reads the share's move from the record instead: ``data/readout_moves.csv``, 748
announcements that a study passed or missed, each with the two-session move net of its sector
fund. For a company with a result ahead it gives two ranges, one if the study passes and one if
it misses. Each runs from the 10th to the 90th percentile, so about eight results in ten should
land inside. It is not a valuation and nothing in a valuation reads it.

The method (docs/research/2026-12-28-readout-moves.md has the tests):

- Passes and misses are fitted apart, and so are companies under and over $25bn: a miss at a
  small company takes a median 37% and at a large one 1%.
- How wide: a ridge regression of the log size of past moves on what was known the day before.
  Under $25bn that is the market cap, the share's volatility over the last 21 sessions, how
  many drugs the company has in Phase 2 and 3, its sales against its market cap, and whether
  the study is a Phase 3. Over $25bn, the volatility and the market cap.
- What shape: the percentiles of the past moves, each divided by its own predicted size. So the
  skew is the record's own, and a miss reaches much further than a pass.
- Honest width: the ranges are widened until, over the past years taken one at a time and
  predicted from the years before them, eight in ten held.

``evaluate`` repeats that test for 2021 on, so the coverage a page states is computed from the
register and never typed. An exact move cannot be predicted: what is known before a result
explains about a tenth of its size.

A range is not given, and the reason is, for a company whose market cap cannot be worked out,
or is under $100mm (the record holds none), or with too few closes to read a volatility.
"""

from __future__ import annotations

import csv
import math
import re
from functools import lru_cache

import numpy as np

import db
import extension_studies
import implied_record

REGISTER = db.BACKEND_DIR.parent / "data" / "readout_moves.csv"
METHOD = "2026-12-28"            # the method's version, on every range recorded with it
LARGE_MUSD = 25_000.0            # the line between the two groups, and between XBI and PPH
SMALLEST_MUSD = 100.0            # the record holds no company smaller
QS = (.05, .10, .25, .50, .75, .90, .95)
LOW, MID, HIGH = 1, 3, 5         # the places in QS a range is printed from
SMALL_INPUTS = ("cap", "vol", "drugs", "sales", "phase3")
LARGE_INPUTS = ("vol", "cap")
RIDGE = 2.0
FLOOR = .005                     # a move smaller than this is read as this when sizes are fitted
MIN_ROWS = 12                    # fewer past results of a kind than this and nothing is fitted
FIRST_CHECK_YEAR = 2019
FIRST_TEST_YEAR = 2021
VOL_SESSIONS = 21
DRUGS_IF_UNKNOWN = 2             # the record's middle count
OPEN_STATUSES = ("Recruiting", "Active not recruiting", "Not yet recruiting",
                 "Enrolling by invitation")
TRIAL_PHASES = ("Phase 1/2", "Phase 2", "Phase 2/3", "Phase 3")
OUTCOMES = ("pass", "miss")


# --- the register ---------------------------------------------------------------------------
def _float(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def load(path=None) -> list:
    """The register's rows, oldest first, with their figures as numbers."""
    path = path or REGISTER
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(line for line in handle if not line.startswith("#")))
    for r in rows:
        for key in ("market_cap_musd", "vol_21d", "drugs_in_trials", "sales_to_cap",
                    "share_move", "net_move"):
            r[key] = _float(r[key])
        r["phase"] = int(r["phase"])
        r["year"] = int(r["announced"][:4])
        r["large"] = r["market_cap_musd"] >= LARGE_MUSD
    return sorted(rows, key=lambda r: (r["announced"], r["ticker"]))


def _inputs(r: dict) -> dict:
    """The regression's inputs from a row's or a live company's figures."""
    drugs = r.get("drugs_in_trials")
    return {"cap": math.log10(r["market_cap_musd"] / 1000.0),
            "vol": math.log(min(4.0, max(.1, r["vol_21d"]))),
            "drugs": math.log1p(min(30, max(0, DRUGS_IF_UNKNOWN if drugs is None else drugs))),
            "sales": min(r.get("sales_to_cap") or 0.0, .3) / .3,
            "phase3": 1.0 if r["phase"] == 3 else 0.0}


def _log_move(move: float) -> float:
    return math.log1p(max(move, -.98))


# --- the fit --------------------------------------------------------------------------------
def _fit(rows: list, names: tuple) -> dict | None:
    """The size regression and the shape of one kind of result in one size of company."""
    if len(rows) < MIN_ROWS:
        return None
    y = np.array([_log_move(r["net_move"]) for r in rows])
    x = np.array([[_inputs(r)[n] for n in names] for r in rows])
    mean, spread = x.mean(axis=0), x.std(axis=0, ddof=1)
    spread[spread == 0] = 1.0
    design = np.column_stack([np.ones(len(rows)), (x - mean) / spread])
    penalty = np.diag([0.0] + [RIDGE] * len(names))
    coef = np.linalg.solve(design.T @ design + penalty,
                           design.T @ np.log(np.maximum(np.abs(y), FLOOR)))
    shape = np.quantile(y / np.exp(design @ coef), QS)
    return {"names": names, "mean": mean, "spread": spread, "coef": coef, "shape": shape,
            "n": len(rows), "companies": len({r["ticker"] for r in rows})}


def _predict(fit: dict, r: dict):
    """The log-move percentiles (``QS``) for one company, before widening."""
    got = _inputs(r)
    x = np.array([got[n] for n in fit["names"]])
    size = math.exp(float(np.dot(np.append(1.0, (x - fit["mean"]) / fit["spread"]),
                                 fit["coef"])))
    return size * fit["shape"]


def _fits(rows: list) -> dict:
    return {large: _fit([r for r in rows if r["large"] is large],
                        LARGE_INPUTS if large else SMALL_INPUTS) for large in (False, True)}


def _widening(rows: list, years) -> float:
    """How much wider the ranges have to be for eight in ten of the results in ``years`` to
    have fallen inside, each year predicted from the ones before it. Never narrower."""
    reach = []
    for year in years:
        before = [r for r in rows if r["year"] < year]
        if len(before) < 20:
            continue
        fits = _fits(before)
        for r in rows:
            if r["year"] != year or fits[r["large"]] is None:
                continue
            q = _predict(fits[r["large"]], r)
            off = _log_move(r["net_move"]) - q[MID]
            side = (q[HIGH] if off >= 0 else q[LOW]) - q[MID]
            reach.append(off / side)
    return max(1.0, float(np.quantile(reach, .8))) if len(reach) >= 25 else 1.15


def _widen(q, by: float):
    return q[MID] + (q - q[MID]) * by


def _model(rows: list, years) -> dict:
    """{outcome: {"fits", "widening"}} from ``rows``."""
    out = {}
    for outcome in OUTCOMES:
        mine = [r for r in rows if r["outcome"] == outcome]
        out[outcome] = {"fits": _fits(mine), "widening": _widening(mine, years)}
    return out


def _percentiles(model: dict, outcome: str, r: dict):
    """The move's percentiles (``QS``) as shares of the price, or None where too few past
    results of the kind are on file."""
    fit = model[outcome]["fits"][r["market_cap_musd"] >= LARGE_MUSD]
    if fit is None:
        return None
    return np.expm1(_widen(_predict(fit, r), model[outcome]["widening"]))


def _stamp(path) -> int:
    return path.stat().st_mtime_ns


@lru_cache(maxsize=2)
def _held(path, _stamp_ns: int) -> dict:
    rows = load(path)
    last = max(r["year"] for r in rows)
    return {"rows": rows, "model": _model(rows, range(FIRST_CHECK_YEAR, last + 1))}


def held() -> dict:
    """The register and the model fitted on all of it, read again when the file changes."""
    return _held(REGISTER, _stamp(REGISTER))


# --- a range for one company ----------------------------------------------------------------
def ranges(company: dict, model: dict | None = None) -> dict:
    """{"pass": {"low", "mid", "high", "n", "companies"}, "miss": ..., "typical"} for a
    company given as the register's own columns (``market_cap_musd``, ``vol_21d``,
    ``drugs_in_trials``, ``sales_to_cap``, ``phase``). ``typical`` is the middle size of the
    move whichever way the study goes, the two weighed by how often past studies passed."""
    now = held()
    model = model or now["model"]
    large = company["market_cap_musd"] >= LARGE_MUSD
    out, full = {}, {}
    for outcome in OUTCOMES:
        q = _percentiles(model, outcome, company)
        if q is None:
            out[outcome] = None
            continue
        fit = model[outcome]["fits"][large]
        full[outcome] = q
        out[outcome] = {"low": float(q[LOW]), "mid": float(q[MID]), "high": float(q[HIGH]),
                        "n": fit["n"], "companies": fit["companies"]}
    kin = [r["outcome"] == "pass" for r in now["rows"] if r["large"] is large]
    out["pass_share"] = sum(kin) / len(kin)
    out["typical"] = _typical(full, out["pass_share"])
    return out


def _typical(full: dict, passes: float):
    if set(full) != set(OUTCOMES):
        return None
    grid = np.linspace(.01, .99, 99)
    size = np.concatenate([np.abs(np.interp(grid, QS, full[o])) for o in OUTCOMES])
    weight = np.concatenate([np.full(99, passes / 99), np.full(99, (1 - passes) / 99)])
    order = np.argsort(size)
    return float(size[order][np.searchsorted(np.cumsum(weight[order]), .5)])


def nearest(company: dict, outcome: str, limit: int = 6) -> list:
    """The past results most like this one: the same outcome and size group, nearest on the
    inputs the range is fitted on, each input in its own spread, one a company. For a reader
    to check the range against, not a step in making it."""
    now = held()
    large = company["market_cap_musd"] >= LARGE_MUSD
    fit = now["model"][outcome]["fits"][large]
    if fit is None:
        return []
    mine = _inputs(company)

    def gap(r):
        theirs = _inputs(r)
        return sum(((mine[n] - theirs[n]) / s) ** 2 for n, s in zip(fit["names"], fit["spread"]))
    pool = [r for r in now["rows"] if r["outcome"] == outcome and r["large"] is large]
    out: dict = {}
    for r in sorted(pool, key=lambda r: (gap(r), r["announced"])):
        out.setdefault(r["ticker"], r)
    return [{k: r[k] for k in ("ticker", "announced", "phase", "market_cap_musd", "net_move",
                               "benchmark", "wording", "source_url")}
            for r in list(out.values())[:limit]]


# --- the company as it stands ---------------------------------------------------------------
def company_inputs(conn, company_id: int, ticker: str) -> dict:
    """What the ranges need to know of a company today, each from the book, and ``why`` where
    one that cannot be done without is missing."""
    import forecast_view
    import fx
    out = {"market_cap_musd": None, "vol_21d": None, "drugs_in_trials": None,
           "sales_to_cap": 0.0, "sales_basis": None, "close_date": None, "why": None}
    prices = implied_record.closes(conn, ticker)
    if len(prices) < VOL_SESSIONS + 1:
        out["why"] = f"fewer than {VOL_SESSIONS + 1} closes on file"
        return out
    out["close_date"] = prices[-1][0]
    last = [c for _, c in prices[-(VOL_SESSIONS + 1):]]
    steps = np.diff(np.log(last))
    out["vol_21d"] = round(float(steps.std(ddof=1) * math.sqrt(252)), 5)
    row = conn.execute("SELECT reporting_currency FROM companies WHERE id = ?",
                       (company_id,)).fetchone()
    currency = row["reporting_currency"] or "USD"
    path = conn.execute("PRAGMA database_list").fetchone()[2] or None
    rate = 1.0 if currency == "USD" else fx.latest_usd_rates(path).get(currency)
    try:
        shares = forecast_view._diluted_shares(conn, company_id)
    except Exception:  # noqa: BLE001  a company the model cannot count shares for has no range
        shares = None
    if not shares or not rate:
        out["why"] = ("no share count on file, so no market cap" if not shares else
                      f"no {currency} rate on file, so no market cap in dollars")
        return out
    cap = shares * last[-1] * rate / 1e6
    out["market_cap_musd"] = round(cap, 1)
    if cap < SMALLEST_MUSD:
        out["why"] = (f"a market cap of ${cap:,.0f}mm: the record holds no company under "
                      f"${SMALLEST_MUSD:,.0f}mm")
        return out
    out["drugs_in_trials"] = conn.execute(
        f"""SELECT COUNT(DISTINCT asset_id) FROM trials
             WHERE sponsor_company_id = ? AND asset_id IS NOT NULL
               AND phase IN ({','.join('?' * len(TRIAL_PHASES))})
               AND overall_status IN ({','.join('?' * len(OPEN_STATUSES))})""",
        (company_id, *TRIAL_PHASES, *OPEN_STATUSES)).fetchone()[0]
    sales = conn.execute(
        """SELECT value, unit, fiscal_year FROM financials
            WHERE company_id = ? AND metric = 'Revenues' AND period_type = 'FY'
              AND value IS NOT NULL ORDER BY fiscal_year DESC LIMIT 1""",
        (company_id,)).fetchone()
    if sales:
        unit = sales["unit"] or currency
        per = 1.0 if unit == "USD" else fx.latest_usd_rates(path).get(unit)
        if per:
            out["sales_to_cap"] = round(max(0.0, sales["value"] * per / 1e6) / cap, 5)
            out["sales_basis"] = f"FY{sales['fiscal_year']}"
    return out


def phase_of(text: str | None) -> int | None:
    """2 or 3 from "Phase 2", "Phase 2/3" or "Phase 3, Drug"; a Phase 2/3 is read as the
    Phase 3 its result decides. None for any other phase."""
    m = re.search(r"\bphase\s*([1-4](?:/[1-4])?)", text or "", re.I)
    return {"2": 2, "2/3": 3, "3": 3}.get(m.group(1)) if m else None


def study_of(conn, *texts) -> dict:
    """The registry's row for the first study number in ``texts``: a readout entered by hand
    names its study in its description ("HARMONi-3 (NCT05899608), ..."). {} for none."""
    for text in texts:
        m = re.search(r"NCT\d{8}", text or "")
        if m:
            row = conn.execute("SELECT nct_id, title, phase, primary_outcome FROM trials"
                               " WHERE nct_id = ?", (m.group(0),)).fetchone()
            if row:
                return dict(row)
    return {}


def pending(conn, company_id: int) -> list:
    """The company's readouts still to come that a range is given for: Phase 2 and 3 results,
    not a regulator's decision, and not an extension, follow-up or safety study."""
    out = []
    for r in conn.execute(
            """SELECT id, title, description, nct_id, expected_date, guided_date
                 FROM catalysts
                WHERE company_id = ? AND catalyst_type = 'data readout'
                  AND COALESCE(status, 'pending') = 'pending'
                ORDER BY COALESCE(guided_date, expected_date), id""",
            (company_id,)).fetchall():
        study = study_of(conn, r["nct_id"], r["description"])
        phase = phase_of(study.get("phase")) or phase_of(r["title"])
        if phase is None or extension_studies.not_registrational(
                study.get("title") or r["title"], study.get("primary_outcome")):
            continue
        out.append({"catalyst_id": r["id"], "title": r["title"], "phase": phase,
                    "date": r["guided_date"] or r["expected_date"]})
    return out


def for_company(conn, ticker: str) -> dict | None:
    """The ranges for a Phase 2 and for a Phase 3 result, the phases the company has results
    ahead in, the inputs behind them, the past results most like it, what the options price
    now, and how the method has done. ``why`` says what is missing where there is no range,
    or that no result is ahead. None for an unknown ticker."""
    known = conn.execute("SELECT id, ticker, name FROM companies WHERE ticker = ?",
                         ((ticker or "").upper(),)).fetchone()
    if known is None:
        return None
    events = pending(conn, known["id"])
    inputs = company_inputs(conn, known["id"], known["ticker"])
    out = {"ticker": known["ticker"], "name": known["name"], "method": METHOD,
           "inputs": inputs, "events": events, "by_phase": {},
           "ahead": sorted({e["phase"] for e in events}, reverse=True),
           "why": inputs["why"], "record": record_line(inputs),
           "options": implied_record.nearest_price(conn, known["ticker"])}
    if inputs["why"]:
        return out
    for phase in (3, 2):
        company = {**inputs, "phase": phase}
        got = ranges(company)
        got["like"] = {o: nearest(company, o) for o in OUTCOMES}
        out["by_phase"][str(phase)] = got
    if not events:
        out["why"] = "no Phase 2 or 3 result ahead on the calendar"
    return out


# --- how it has done ------------------------------------------------------------------------
def evaluate(rows: list | None = None) -> dict:
    """The method on results it had not seen: each year from ``FIRST_TEST_YEAR`` predicted
    from the years before it, inputs, shape and widening all. For each size group and
    outcome: results, companies, the share inside the range, the range's middle width, and
    the average miss of its middle against one fixed range for every company."""
    rows = rows or held()["rows"]
    seen = []
    for year in range(FIRST_TEST_YEAR, max(r["year"] for r in rows) + 1):
        before = [r for r in rows if r["year"] < year]
        model = _model(before, range(FIRST_CHECK_YEAR, year))
        for r in rows:
            if r["year"] != year:
                continue
            q = _percentiles(model, r["outcome"], r)
            if q is None:
                continue
            fixed = math.expm1(float(np.median(
                [_log_move(b["net_move"]) for b in before if b["outcome"] == r["outcome"]])))
            seen.append({"ticker": r["ticker"], "large": r["large"], "outcome": r["outcome"],
                         "move": r["net_move"], "low": float(q[LOW]), "mid": float(q[MID]),
                         "high": float(q[HIGH]), "fixed": fixed})
    out = {"first_year": FIRST_TEST_YEAR, "groups": []}
    for large in (None, False, True):
        for outcome in (None, *OUTCOMES):
            mine = [s for s in seen if (large is None or s["large"] is large)
                    and (outcome is None or s["outcome"] == outcome)]
            if mine:
                out["groups"].append({"large": large, "outcome": outcome, **_scored(mine)})
    return out


def _scored(mine: list) -> dict:
    return {"results": len(mine), "companies": len({s["ticker"] for s in mine}),
            "inside": round(sum(s["low"] <= s["move"] <= s["high"] for s in mine) / len(mine), 4),
            "width": round(float(np.median([s["high"] - s["low"] for s in mine])), 4),
            "miss_by": round(float(np.mean([abs(s["move"] - s["mid"]) for s in mine])), 4),
            "miss_by_fixed": round(float(np.mean([abs(s["move"] - s["fixed"])
                                                  for s in mine])), 4)}


@lru_cache(maxsize=2)
def _tested(_stamp_ns: int) -> dict:
    return evaluate()


def record_line(inputs: dict) -> dict:
    """The register's size and the test's result for the company's own size group."""
    now = held()
    cap = inputs.get("market_cap_musd")
    large = None if cap is None else cap >= LARGE_MUSD
    group = next(g for g in _tested(_stamp(REGISTER))["groups"]
                 if g["large"] is large and g["outcome"] is None)
    return {"results": len(now["rows"]), "companies": len({r["ticker"] for r in now["rows"]}),
            "first": now["rows"][0]["announced"], "last": now["rows"][-1]["announced"],
            "large": large, "tested": group, "tested_from": FIRST_TEST_YEAR}
