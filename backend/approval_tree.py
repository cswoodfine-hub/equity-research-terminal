"""The regulator's branch of the approval tree (roadmap R7 of the 2026-12-18 audit).

The book's probability of approval from a filing is the published NDA/BLA-to-approval
rate (BIO, Informa and QLS 2011-2020), which counts an application approved after a
complete response letter as approved: it is an eventual rate. The launch year beside it
was the first cycle's. The audit (W2-06) asked for the two branches apart: approval on
the first cycle, at the launch the forecast gives, and approval after a complete
response, later. The eventual probability is unchanged; what a CRL changes is the
timing of the approvals that survive it, and what the odds should be once one arrives.

Parameters, chosen with the analyst on 2026-12-24:

- **First-cycle share of eventual approvals**: CDER's own record of novel approvals,
  2021 to 2025, 193 of 238 (0.811), from FDA's annual reports
  (``data/first_cycle_approvals.csv``, each year with its sentence). The audit's tree used
  Sacks et al., JAMA 2014;311(4):378-384 (151 of 222 eventual approvals of new molecular
  entities filed 2000-2012 came on the first cycle, 0.680); the recent record is what the
  next decisions face. The share is of approvals, so it cannot give the chance of
  approval after a letter by itself: that follows from it and the eventual rate.
- **Delay to approval after a letter**: a median 1.28 years (interquartile range
  0.87 to 1.81) from the letter to approval for 43 new molecular entities approved
  2020-2024 after a publicly released letter (Dilek S, Woods RH, Ballreich J, Moore TJ,
  Alexander GC, Ther Innov Regul Sci 2026;60(3):837-846, doi:10.1007/s43441-026-00921-3,
  read from the abstract). Sacks reported 435 days for 2000-2012.

``asset_rules`` steps a drug's inputs with it when a letter arrives; the engine prices
the branch before one does. No database and no engine here: the one register is read
once and cached.
"""
from __future__ import annotations

import csv
import functools
import pathlib

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
FIRST_CYCLE_FILE = DATA_DIR / "first_cycle_approvals.csv"
# The calendar years of CDER's record the share is taken over.
WINDOW = (2021, 2025)
CRL_DELAY_YEARS = 1.28
CRL_DELAY_DAYS = round(CRL_DELAY_YEARS * 365.25)
DELAY_SOURCE = ("Dilek et al., Ther Innov Regul Sci 2026;60(3):837-846: a median 1.28 years "
                "from a complete response letter to approval for 43 new molecular entities "
                "approved 2020-2024")
# The catalyst types that are a regulator's decision on an application.
DECISION_TYPES = ("PDUFA", "regulatory decision")


@functools.lru_cache(maxsize=4)
def first_cycle_record(path: str | None = None, window: tuple = WINDOW) -> dict:
    """{"first_cycle", "approvals", "share", "years"} over ``window`` from the register.
    A year with no first-cycle count read from FDA's own report is left out."""
    source = pathlib.Path(path) if path else FIRST_CYCLE_FILE
    first = approvals = 0
    years = []
    with source.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle if not line.lstrip().startswith("#")):
            year = int(row["year"])
            if not window[0] <= year <= window[1] or not (row.get("first_cycle") or "").strip():
                continue
            first += int(row["first_cycle"])
            approvals += int(row["novel_approvals"])
            years.append(year)
    if not approvals:
        raise ValueError(f"no first-cycle record for {window[0]}-{window[1]} in {source}")
    return {"first_cycle": first, "approvals": approvals, "share": first / approvals,
            "years": years}


_RECORD = first_cycle_record()
FIRST_CYCLE_SHARE = _RECORD["share"]
SOURCE = (f"CDER's novel approvals {WINDOW[0]}-{WINDOW[1]}, {_RECORD['first_cycle']} of "
          f"{_RECORD['approvals']} on the first cycle (FDA's annual reports, "
          f"data/first_cycle_approvals.csv); {DELAY_SOURCE}")


def after_crl(pos: float | None, first_cycle_share: float = FIRST_CYCLE_SHARE) -> float | None:
    """The chance of eventual approval once a complete response letter has arrived.

    Before the decision the eventual odds ``pos`` split into first-cycle approval,
    pos * s, and a letter, 1 - pos * s, after which pos * (1 - s) of the applications are
    still approved: P(approval | CRL) = pos (1 - s) / (1 - pos s). With s = 193/238 a
    drug at the Neurology filed rate of 0.867 goes to 0.55. A letter never raises the
    odds: the result is at most ``pos``."""
    if pos is None:
        return None
    pos = min(max(float(pos), 0.0), 1.0)
    s = min(max(float(first_cycle_share), 0.0), 1.0)
    rest = 1.0 - pos * s
    # rest is nil only where approval on the first cycle was certain: a letter then
    # leaves nothing.
    return min(pos, pos * (1.0 - s) / rest) if rest > 0 else 0.0


def first_cycle(pos: float | None, first_cycle_share: float = FIRST_CYCLE_SHARE) -> float | None:
    """The chance the decision ahead is an approval: the first cycle's share of pos."""
    if pos is None:
        return None
    return min(max(float(pos), 0.0), 1.0) * min(max(float(first_cycle_share), 0.0), 1.0)


def launch_move_years(delay_years: float = CRL_DELAY_YEARS) -> int:
    """Whole years a letter moves a launch the forecast gives as a calendar year: the
    median delay rounded, so 1.28 years is one year."""
    return max(1, int(round(delay_years)))
