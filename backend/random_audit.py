"""The month's random audit: companies drawn without reference to value or price (R5).

The model audit of 2026-12-18 found that the book's defects were found mainly where a value
sat far from its share price (LEAD-02). A company whose value looked wrong against the price
was read again and one that looked right was not, so the defects found moved the book
towards the market and the ones that would have moved it away were never looked for. Every
Praxis revision after the 2026-12-05 size-gap review moved towards the price (W5-17).

The remedy is a sample the gap cannot choose. Each month three companies are drawn from the
universe by a rule fixed in advance and published:

- the month's seed is the first 16 hex digits of SHA-256 of the month, ``YYYY-MM``
  (``printf 2026-12 | shasum -a 256``);
- each company's key is SHA-256 of ``seed:TICKER``;
- the three companies with the smallest keys are drawn, in that order.

The draw reads one thing, the ``ticker`` column of ``data/companies_seed.csv``. It opens no
book, no price and no value, and it uses no random number generator, so anyone can repeat it
in any language and get the same three. Months are drawn independently: a company can come up
twice running and another can wait years, which is what makes it a sample. A company that
joins or leaves the universe changes a month's draw only where it is one of the three.

An audit of a drawn company reads every input of the company against its source, whatever
its value sits at against the price, and records each defect found with the way it moves the
value. Each change it makes is a revisit with the trigger ``random_audit`` (revisits.py), so
the random audits are the control the direction-blindness check compares the rest with.

The register, ``data/random_audits.csv``, has one row a company drawn: the month, its seed, a
digest of the universe it was drawn from, the ticker, when it was drawn, its status (``open``,
``done``, or ``dropped`` for a company that left the universe before its audit) and where the
findings are. A row is marked done in the change that carries the findings. The register is a
record, not an input: nothing the book values reads it, so the response cache's stamp and
both fingerprints leave it out (``response_cache.STAMP_LEFT_OUT``, ``fingerprint.
FILES_LEFT_OUT`` and ``CODE_LEFT_OUT``).

    python backend/random_audit.py draw [--month YYYY-MM]   # write the month's draw
    python backend/random_audit.py show [--month YYYY-MM]   # the month's draw and status
    python backend/random_audit.py check                    # every month against the rule

Standard library only, on purpose: the test that the draw reads no value or price reads this
module's imports.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import re
import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
UNIVERSE = DATA_DIR / "companies_seed.csv"
REGISTER = DATA_DIR / "random_audits.csv"

SIZE = 3                      # companies a month, decided by the owner on 2026-12-26
FIRST_MONTH = "2026-12"       # the register's first draw, decided the same day
COLUMNS = ("month", "seed", "universe", "ticker", "drawn_at", "status", "findings")
STATUSES = ("open", "done", "dropped")
_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def month_of(day: dt.date | None = None) -> str:
    """The month of a day, ``YYYY-MM``; today's in UTC by default."""
    day = day or dt.datetime.now(dt.timezone.utc).date()
    return f"{day.year:04d}-{day.month:02d}"


def _month(month) -> str:
    text = str(month or "").strip()
    if not _MONTH.match(text):
        raise ValueError(f"'{month}' is not a month: write it YYYY-MM")
    return text


def seed(month: str) -> str:
    """The month's published seed: the first 16 hex digits of SHA-256 of ``YYYY-MM``."""
    return hashlib.sha256(_month(month).encode("ascii")).hexdigest()[:16]


def key(month_seed: str, ticker: str) -> str:
    """A company's draw key for a month: SHA-256 of ``seed:TICKER``."""
    return hashlib.sha256(f"{month_seed}:{ticker}".encode("utf-8")).hexdigest()


def universe(path: Path | str | None = None) -> list[str]:
    """The tickers of ``data/companies_seed.csv``, and nothing else from it, sorted."""
    with open(path or UNIVERSE, newline="", encoding="utf-8") as handle:
        found = {(row.get("ticker") or "").strip().upper() for row in csv.DictReader(handle)}
    found.discard("")
    return sorted(found)


def universe_digest(tickers) -> str:
    """The first 16 hex digits of SHA-256 of the sorted tickers, one a line: which universe
    a month was drawn from, so a later change to it is told from a wrong draw."""
    pool = sorted({str(t).strip().upper() for t in tickers if str(t).strip()})
    return hashlib.sha256("\n".join(pool).encode("utf-8")).hexdigest()[:16]


def draw(month: str, tickers=None, size: int = SIZE) -> list[str]:
    """The month's companies: the ``size`` smallest keys over the universe, in that order."""
    month_seed = seed(month)
    pool = sorted({str(t).strip().upper() for t in (universe() if tickers is None else tickers)
                   if str(t).strip()})
    return sorted(pool, key=lambda t: key(month_seed, t))[:size]


# --- the register --------------------------------------------------------------------------

def register(path: Path | str | None = None) -> list[dict]:
    """The register's rows, in file order; none where there is no file."""
    path = Path(path or REGISTER)
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return [{c: (row.get(c) or "").strip() for c in COLUMNS}
                for row in csv.DictReader(handle)]


def record(month: str | None = None, *, path: Path | str | None = None,
           universe_path: Path | str | None = None, now: dt.datetime | None = None) -> dict:
    """Append a month's draw to the register, each company ``open``.

    A month already there with the same companies is left as it is; one there with other
    companies is refused, because a draw is made once and a second, different one is a
    choice."""
    month = _month(month or month_of())
    path = Path(path or REGISTER)
    pool = universe(universe_path)
    drawn = draw(month, pool)
    held = [r["ticker"] for r in register(path) if r["month"] == month]
    if held:
        if sorted(held) != sorted(drawn):
            raise ValueError(f"{month} is in the register as {', '.join(held)}, and the rule "
                             f"now draws {', '.join(drawn)}: check the universe, do not redraw")
        return {"month": month, "seed": seed(month), "tickers": held, "written": 0}
    stamp = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    fresh = not path.exists() or path.stat().st_size == 0
    if not fresh and not path.read_bytes().endswith(b"\n"):
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n")
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        if fresh:
            writer.writerow(COLUMNS)
        for ticker in drawn:
            writer.writerow([month, seed(month), universe_digest(pool), ticker, stamp, "open",
                             ""])
    return {"month": month, "seed": seed(month), "tickers": drawn, "written": len(drawn)}


def check(path: Path | str | None = None, universe_path: Path | str | None = None,
          repo: Path | None = None) -> list[dict]:
    """Every month in the register against the rule. Empty when all hold.

    A month drawn from the universe as it stands is drawn again and must give the same
    companies. A month drawn from another universe (a company has joined or left since) can
    only be checked against the file of its day, so its seed is checked and the rest is said.
    A status is one of ``STATUSES``; a done or dropped row says where its findings or its
    reason are, and a findings path in the repository must exist."""
    repo = Path(repo) if repo else DATA_DIR.parent
    pool = universe(universe_path)
    today = universe_digest(pool)
    problems, months = [], {}
    for row in register(path):
        months.setdefault(row["month"], []).append(row)
    for month, rows in months.items():
        try:
            want_seed = seed(month)
        except ValueError as exc:
            problems.append({"month": month, "why": str(exc)})
            continue
        tickers = [r["ticker"] for r in rows]
        if any(r["seed"] != want_seed for r in rows):
            problems.append({"month": month, "why": f"seed is not {want_seed}"})
        if len(set(tickers)) != len(tickers):
            problems.append({"month": month, "why": "a company is drawn twice"})
        if len({r["universe"] for r in rows}) != 1:
            problems.append({"month": month, "why": "rows name different universes"})
        if rows[0]["universe"] == today:
            want = draw(month, pool)
            if sorted(tickers) != sorted(want):
                problems.append({"month": month, "why": f"the rule draws {', '.join(want)}, "
                                                        f"the register holds {', '.join(tickers)}"})
        else:
            problems.append({"month": month, "kind": "universe", "why": (
                f"drawn from universe {rows[0]['universe']}, not today's {today}: check it "
                "against data/companies_seed.csv as it stood on "
                f"{rows[0]['drawn_at'][:10]}")})
        for r in rows:
            if r["status"] not in STATUSES:
                problems.append({"month": month, "ticker": r["ticker"],
                                 "why": f"status '{r['status']}' is not one of "
                                        f"{', '.join(STATUSES)}"})
            elif r["status"] != "open" and not r["findings"]:
                problems.append({"month": month, "ticker": r["ticker"],
                                 "why": f"{r['status']} with no findings"})
            elif r["findings"] and not r["findings"].startswith(("http://", "https://")) \
                    and r["status"] == "done" and not (repo / r["findings"]).exists():
                problems.append({"month": month, "ticker": r["ticker"],
                                 "why": f"findings {r['findings']} is not in the repository"})
    return problems


def status(today: dt.date | None = None, *, path: Path | str | None = None,
           universe_path: Path | str | None = None) -> dict:
    """This month's draw and how far its audits are, with any earlier audit still open.

    Where the month is not in the register yet the companies are the rule's, marked not
    recorded. Reads the register and the universe file and nothing else."""
    month = month_of(today)
    rows = register(path)
    if month < FIRST_MONTH:
        return {"month": month, "started": False, "first_month": FIRST_MONTH}
    this = [r for r in rows if r["month"] == month]
    if this:
        companies = [{"ticker": r["ticker"], "status": r["status"], "findings": r["findings"],
                      "drawn_at": r["drawn_at"]} for r in this]
    else:
        companies = [{"ticker": t, "status": "not recorded", "findings": "", "drawn_at": ""}
                     for t in draw(month, universe(universe_path))]
    earlier = [{"month": r["month"], "ticker": r["ticker"], "drawn_at": r["drawn_at"]}
               for r in rows if r["month"] < month and r["status"] == "open"]
    dropped = sum(1 for c in companies if c["status"] == "dropped")
    return {"month": month, "started": True, "seed": seed(month), "recorded": bool(this),
            "companies": companies, "earlier_open": earlier,
            "done": sum(1 for c in companies if c["status"] == "done"),
            "whole": len(companies) - dropped}


def _main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="The month's random audit draw (R5).")
    parser.add_argument("action", choices=("draw", "show", "check"))
    parser.add_argument("--month", help="YYYY-MM; this month in UTC by default")
    args = parser.parse_args(argv)
    try:
        return _act(args)
    except (ValueError, OSError) as exc:
        print(f"random_audit.py {args.action}: {exc}", file=sys.stderr)
        return 2


def _act(args) -> int:
    if args.action == "draw":
        got = record(args.month)
        print(f"{got['month']}, seed {got['seed']}: {', '.join(got['tickers'])}"
              + ("" if got["written"] else " (already in the register)"))
        return 0
    if args.action == "check":
        problems = check()
        for p in problems:
            print(f"{p['month']}{' ' + p['ticker'] if p.get('ticker') else ''}: {p['why']}")
        print("every month holds" if not problems else f"{len(problems)} to look at")
        return 1 if any(p.get("kind") != "universe" for p in problems) else 0
    month = _month(args.month) if args.month else None
    day = dt.date(int(month[:4]), int(month[5:7]), 1) if month else None
    got = status(day)
    if not got["started"]:
        print(f"the first draw is {got['first_month']}")
        return 0
    print(f"{got['month']}, seed {got['seed']}"
          + ("" if got["recorded"] else ", not in the register yet") + ":")
    for c in got["companies"]:
        print(f"  {c['ticker']:6s} {c['status']}" + (f": {c['findings']}" if c["findings"] else ""))
    for e in got["earlier_open"]:
        print(f"  {e['ticker']:6s} open from {e['month']}")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
