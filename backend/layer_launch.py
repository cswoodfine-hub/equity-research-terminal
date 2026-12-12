"""The year an unapproved layer on a selling product can first sell.

Every layer on a marketed product ramped from the forecast's first year, whatever its
readout: Datroway's AVANZAR and TROPION-Breast03 layers sold in 2026 though both read out
in 2027, and a Phase 2 layer sold years before a Phase 3 could even start. The risking at the
layer's own odds was right and its timing was not, so every unapproved layer was valued as
if it launched today (2026-12-11).

The approval is dated from what the book holds, the earliest evidence first:

- a pending FDA decision on the pairing (a PDUFA or regulatory-decision catalyst) is the
  approval date itself;
- else the earliest pending readout on the pairing, filed the day it lands (no free source
  measures the lag, as launch_timing.py says), plus the standard efficacy-supplement review
  from data/fda_review_clock.csv (10 months of receipt);
- a readout from a Phase 2 study needs a Phase 3 first: the Phase 3 duration for the area
  from data/development_costs.csv (Sertkaya 2024) is added before the filing;
- a readout already past its date counts from today, since the result has not been read.

The layer launches in the approval's year. Nothing is dated for an approved layer (pos 1)
or a layer with no pending catalyst on its pairing; both keep the forecast's first year,
and the second is said aloud so a missing catalyst is visible rather than read as a launch.
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib
import re

import development

CLOCK = pathlib.Path(__file__).resolve().parent.parent / "data" / "fda_review_clock.csv"
_PHASE = re.compile(r"^\s*Phase\s*([1-4](?:/[1-4])?)", re.I)
DECISIONS = ("PDUFA", "regulatory decision")


def review_months(path=None) -> int:
    """The standard efficacy-supplement clock, in months of receipt."""
    with (pathlib.Path(path) if path else CLOCK).open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle if not line.lstrip().startswith("#")):
            if row.get("pathway") == "efficacy_supplement" and row.get("review") == "standard":
                return int(row["months_on_clock"])
    raise ValueError("no standard efficacy-supplement clock in data/fda_review_clock.csv")


def _day(text) -> dt.date | None:
    """A date, or a month read as its middle day: the registry gives many completions to the
    month ("2027-10"), and unread they counted from today, pulling the launch forward a year
    (EMBER-4, 2026-12-11)."""
    text = str(text or "").strip()
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        pass
    try:
        year, month = text[:7].split("-")
        return dt.date(int(year), int(month), 15)
    except (TypeError, ValueError):
        return None


def phase3_months(area: str | None, table: dict | None = None) -> float:
    """Sertkaya's Phase 3 duration for the area, else its All column."""
    table = table or development.costs_table()
    source_area, _ = development.cost_area(area)
    return float(development._figure(table, source_area, "3", "duration_months")["value"])


FILED_ODDS = 0.85     # only the last step of the book's chain, filing to approval, reaches it


def for_layer(conn, asset_id: int, indication_id: int, area: str | None,
              today: dt.date | None = None, *, clock_months: int | None = None,
              table: dict | None = None, odds: float | None = None) -> tuple:
    """(launch year, basis) for one unapproved layer, or (None, why)."""
    today = today or dt.date.today()
    rows = conn.execute(
        """SELECT c.catalyst_type, c.expected_date, c.title, c.nct_id
             FROM catalysts c JOIN asset_indications ai ON ai.id = c.asset_indication_id
            WHERE ai.asset_id = ? AND ai.indication_id = ? AND c.status = 'pending'
              AND c.expected_date IS NOT NULL
            ORDER BY c.expected_date""", (asset_id, indication_id)).fetchall()
    months = clock_months if clock_months is not None else review_months()
    if not rows:
        if odds is not None and odds >= FILED_ODDS:
            # The research placed it at filing: only data/pos_by_area.csv's filing-to-
            # approval rates reach these odds. Jideytro's ROS1 TKI-naive layer, 92% on a
            # registrational Phase 1/2, was dated as needing a Phase 2 and a Phase 3 (2035).
            approval = development.add_months(today, months)
            return approval.year, (f"no catalyst on the pairing and odds of {odds:.0%}, which "
                                   f"only filing to approval reaches: a decision within the "
                                   f"standard {months}-month review")
        return _without_pending(conn, asset_id, indication_id, area, today, months, table)
    decisions = [r for r in rows if r[0] in DECISIONS]
    if decisions:
        day = max(_day(decisions[0][1]) or today, today)
        return day.year, f"the FDA decision on file, {decisions[0][1]} ({decisions[0][2]})"
    kind, when, title, _nct = next((r for r in rows if r[0] == "data readout"), rows[0])
    read = max(_day(when) or today, today)
    phase = (_PHASE.match(title or "") or [None, ""])[1]
    words = f"the readout of {title} on {when}"
    if phase.startswith("2") and phase != "2/3":
        p3 = phase3_months(area, table)
        read = development.add_months(read, p3)
        words += f", a Phase 3 of {p3:.0f} months for the area (Sertkaya 2024)"
    approval = development.add_months(read, months)
    return approval.year, (f"{words}, filed on the day and reviewed in the standard "
                           f"{months} months, so approved {approval.isoformat()[:7]}")


def _without_pending(conn, asset_id, indication_id, area, today, months, table) -> tuple:
    """A layer with no pending catalyst: a met readout already on the pairing is filed the
    day it landed and reviewed; otherwise the pairing's own phase says what is still to
    run, a Phase 2 programme a Phase 3 and a Phase 1 a Phase 2 and a Phase 3, each at the
    area's duration, from today. A pairing with neither keeps the first year."""
    met = conn.execute(
        """SELECT COALESCE(c.resolved_event_date, c.expected_date), c.title
             FROM catalysts c JOIN asset_indications ai ON ai.id = c.asset_indication_id
            WHERE ai.asset_id = ? AND ai.indication_id = ? AND c.status = 'met'
            ORDER BY 1 DESC LIMIT 1""", (asset_id, indication_id)).fetchone()
    if met and _day(met[0]):
        approval = development.add_months(_day(met[0]), months)
        approval = max(approval, today)
        return approval.year, (f"the met readout of {met[1]} on {str(met[0])[:10]}, filed on "
                               f"the day and reviewed in the standard {months} months")
    row = conn.execute("SELECT phase FROM asset_indications WHERE asset_id = ? AND indication_id = ?",
                       (asset_id, indication_id)).fetchone()
    phase = (row[0] or "") if row else ""
    if phase.strip() in ("Phase 3", "Phase 2/3"):
        # A pivotal study is running with no readout on file: it reads out no earlier than
        # today, so the approval is at least a review away (launch_timing's lenient floor).
        approval = development.add_months(today, months)
        return approval.year, (f"no catalyst on the pairing, which is at {phase}: a readout no "
                               f"earlier than today, then the standard {months}-month review")
    still = {"Phase 1": ("2", "3"), "Phase 1/2": ("2", "3"), "Phase 2": ("3",)}.get(phase.strip())
    if not still:
        return None, (f"no pending catalyst and the pairing's phase ({phase or 'none'}) dates "
                      f"nothing, so the layer keeps the first year")
    table = table or development.costs_table()
    source_area, _ = development.cost_area(area)
    day, parts = today, []
    for step in still:
        m = float(development._figure(table, source_area, step, "duration_months")["value"])
        day = development.add_months(day, m)
        parts.append(f"a Phase {step} of {m:.0f} months")
    approval = development.add_months(day, months)
    return approval.year, (f"no catalyst on the pairing, which is at {phase}: "
                           f"{' and '.join(parts)} for the area (Sertkaya 2024) from today, "
                           f"then the standard {months}-month review")
