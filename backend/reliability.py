"""Which companies' values can carry a call, and the call a page shows (roadmap R11a).

The model audit of 2026-12-18 graded every company in the book on whether its value can
support a directional call. The register is ``data/company_reliability.csv``, curated from
the audit package and read here; nothing reads the audit folder at run time.

- Tier 1, indicative with stated limitations: 4 companies (JNJ, KRYS, NVO, ROG).
- Tier 2, restricted, indicative only pending remediation: 25.
- Tier 3, exclude from directional signals: 47, every clinical-stage company and 11
  commercial ones (loss-making companies the model shows profitable, values half or more
  anchored on broker figures, non-positive equity, a lead whose failure raises equity).

Two rules follow, and neither moves a value.

- **A Tier 3 company is not rated.** No Strong buy, Buy, Hold or Sell: its value and range
  are still shown, with the tier and the audit's reasons beside them. A company the
  register does not carry has not been graded and is not rated either.
- **A dead band.** The model's own call (``fair_value.rating``) is read against the central
  value, so a close 0.76% under Neurocrine's value was a Buy that a -$3.44 correction made
  a Hold (audit W1-10). On Tier 1 and Tier 2 a call other than Hold needs the close at
  least 15% from the value either way; inside that the call is Hold. The audit asks for a
  band no narrower than the measured correction uncertainty and at least 15% on Tier 2.
  It gives no single figure for Tier 1: W1's corrections and timing effects on the four
  Tier 1 names are each under 5% (one lever at a time, and they do not add), and the
  currency effect on Novo and Roche is not measured. So Tier 1 takes 15% too.

The call the model makes from its own range is kept beside the shown one as
``model_rating``. That is what ``call_log`` records, so the dated record means what it
meant before this rule; the shown call is worked out from a recorded row's value and price
(``shown_call``) wherever the record is read for a page.

A third rule came with roadmap R5 (2026-12-26): **a value resting on the street's own
figures is not rated**, whatever its tier. Where revenue set by a broker's, an aggregator's
or the consensus's figure (provenance class C, ``provenance.py``) carries more than a
quarter of the size of equity, a call would restate the street's view as the book's
(audit W3-01, W3-02). ``shown`` takes the company's split; ``shown_call`` takes the share a
recorded row carries (``model_calls.c_share``, from migration 137; a row written before it
has none and is shown as it was).
"""

from __future__ import annotations

import csv
import math
import os
import pathlib
import threading

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "company_reliability.csv"
AUDIT = "2026-12-18"

# A tier's words are the audit's own. ``band`` is the share of the value the close has to
# be away from it, either way, before a call other than Hold is shown; None is no call.
TIERS = {
    1: {"grade": "indicative with stated limitations", "band": 0.15},
    2: {"grade": "restricted, indicative only pending remediation", "band": 0.15},
    3: {"grade": "exclude from directional signals", "band": None},
}
CALLS = ("Strong buy", "Buy", "Hold", "Sell")
# A close a hair inside the edge from rounding is at the edge: 85.0 against 100.0 is 15%.
_EDGE = 1e-9

_lock = threading.Lock()
_held: dict = {}


def _read(source: pathlib.Path) -> dict[str, dict]:
    with source.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(line for line in handle
                                   if not line.lstrip().startswith("#")))
    out: dict[str, dict] = {}
    for row in rows:
        ticker = (row.get("ticker") or "").strip().upper()
        try:
            tier = int((row.get("tier") or "").strip())
        except ValueError:
            continue
        # A tier the code does not define is skipped, so a typo cannot rate a company on a
        # band nobody chose: the company reads as not graded, and is not rated.
        if not ticker or tier not in TIERS:
            continue
        out[ticker] = {"ticker": ticker, "tier": tier,
                       "grade": (row.get("grade") or "").strip() or TIERS[tier]["grade"],
                       "reason": (row.get("reason") or "").strip()}
    return out


def load(path=None) -> dict[str, dict]:
    """{ticker: {ticker, tier, grade, reason}}, read again only when the file changes."""
    source = pathlib.Path(path) if path else DATA
    try:
        stamp = os.stat(source).st_mtime_ns
    except OSError:
        return {}
    key = str(source)
    with _lock:
        held = _held.get(key)
        if held and held[0] == stamp:
            return held[1]
    rows = _read(source)
    with _lock:
        _held[key] = (stamp, rows)
    return rows


def grade(ticker: str, path=None) -> dict:
    """The tier a page labels a value with: {tier, label, grade, reason, audit}. ``tier``
    is None for a company the register does not carry, which is not rated."""
    row = load(path).get((ticker or "").strip().upper())
    if row is None:
        return {"tier": None, "label": "not graded",
                "grade": f"not graded by the model audit of {AUDIT}",
                "reason": "no row in data/company_reliability.csv", "audit": AUDIT}
    return {"tier": row["tier"], "label": f"Tier {row['tier']}", "grade": row["grade"],
            "reason": row["reason"], "audit": AUDIT}


def band(tier) -> float | None:
    """The dead band for a tier, or None where the tier allows no call."""
    return (TIERS.get(tier) or {}).get("band")


def not_rated(tag: dict) -> str:
    """Why a company carries no call, in the audit's words."""
    if tag.get("tier") is None:
        return (f"Not rated: {tag.get('grade') or 'not graded'}, so no call is read off its "
                "value.")
    reason = f" Its reasons: {tag['reason']}." if tag.get("reason") else ""
    return (f"Not rated: {tag['label']} in the model audit of {tag['audit']}, "
            f"{tag['grade']}. The value and its range are shown; no call is read off them."
            + reason)


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def _inside(value: float, close: float, width: float) -> bool:
    return abs(close / value - 1.0) + _EDGE < width


def shown_call(call, value, close, ticker: str, path=None, c_share=None) -> str | None:
    """The call a page shows for the model's own ``call`` on ``value`` against ``close``:
    None where the tier allows no call, where the row's ``c_share`` says the value rests on
    the street's own figures (roadmap R5) or the value is at or below nil, Hold where the
    close is inside the tier's band, else the model's call. For a recorded row as well as
    a fresh one, since the band reads only the value and the price."""
    import provenance
    width = band(grade(ticker, path)["tier"])
    if width is None or call not in CALLS or not _finite(value) or not _finite(close):
        return None
    if provenance.gated_share(c_share):
        return None
    if value <= 0 or close <= 0:
        return None
    return "Hold" if _inside(value, close, width) else call


def shown(rated: dict, ticker: str, path=None, provenance=None) -> dict:
    """``fair_value.rating``'s answer with the call a page shows.

    ``rating`` becomes the shown call and ``model_rating`` keeps the model's own. Beside
    them: ``tier`` (``grade``), ``rated`` (whether a call is shown), ``not_rated`` (why not,
    in the audit's words), ``band`` with ``band_low`` and ``band_high`` (the value less and
    plus the band), ``banded`` (the band turned the model's call into Hold), and ``gated``
    with ``c_share`` (``provenance``, the company's split, says the value rests on the
    street's own figures, roadmap R5). No figure changes.
    """
    import provenance as provenance_module
    rated = dict(rated or {})
    tag = grade(ticker, path)
    width = band(tag["tier"])
    model = rated.get("rating")
    gate = provenance_module.words(provenance) if provenance else None
    out = {**rated, "rating": model, "tier": tag, "model_rating": model,
           "rated": width is not None and gate is None, "not_rated": None, "band": width,
           "band_low": None, "band_high": None, "banded": False,
           "gated": gate is not None,
           "c_share": (provenance or {}).get("c_share") if provenance else None}
    if width is None:
        out["not_rated"] = not_rated(tag) + (
            f" And {gate}." if gate else "")
        if rated.get("ok"):
            out["rating"] = None
            out["reason"] = out["not_rated"]
        return out
    if gate:
        out["not_rated"] = f"Not rated: {gate}."
        if rated.get("ok"):
            out["rating"] = None
            out["reason"] = out["not_rated"]
        return out
    if not rated.get("ok"):
        return out
    value, close = rated.get("value_today"), rated.get("close")
    if not _finite(value) or not _finite(close) or value <= 0:
        if model is not None:
            out["rating"] = None
            out["reason"] = "the value is at or below nil, so no call is read against it"
        return out
    out["band_low"], out["band_high"] = value * (1.0 - width), value * (1.0 + width)
    call = shown_call(model, value, close, ticker, path)
    out["rating"] = call
    out["banded"] = call == "Hold" and model not in (None, "Hold")
    if model is not None and rated.get("basis"):
        out["basis"] = (rated["basis"] + f"; a call other than Hold needs the price at least "
                        f"{width:.0%} from today's value either way ({tag['label']}, "
                        f"{out['band_low']:,.2f} to {out['band_high']:,.2f})")
    return out
