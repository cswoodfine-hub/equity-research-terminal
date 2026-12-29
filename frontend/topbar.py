"""The top bar: the company, the tabs, the engine and the last refresh on one line.

Until 2026-12-29 the bar and the tab strip were two rows of 107 pixels, with a search box, a
picker, a chip and a button all drawn differently. They are one row of 46 now. The tab strip
is still ``st.tabs`` where the page draws it; ``assets/topbar.css`` lifts it into the bar.

Each control is a label drawn here with the Streamlit widget laid over it, unseen until it is
opened: a select box cannot set a ticker, a name and a line under them, and the widget still
does the work, so the keyboard, the type-to-find list and the tests all reach it as before.

The builders are pure. The page (``streamlit_app.py``) owns the state.
"""
from __future__ import annotations

import datetime as dt
import html

REVISION = 1

# In the order the engine list and the company list run. "" is a company on no engine.
ENGINES = {"pharma": "Big pharma", "biotech": "Biotech", "cellgene": "Cell and gene"}
NONE = "Whole universe"          # what a company on no engine is read against
STRATEGY, DIAL = "strategy", "dial"
PLACES = {STRATEGY: "Strategy lab", DIAL: "Engine dial"}


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


# ------------------------------------------------------------------ the company
def in_order(companies: list) -> list:
    """Every company, in one order that does not move with the engine: the engines' own in
    turn, then those on none. The list opens at the company in hand, so its neighbours are
    its own engine's. A list that changed with the engine is another widget to Streamlit
    1.50, which opened it on its first company."""
    rank = {key: i for i, key in enumerate(ENGINES)}
    return sorted(companies, key=lambda c: rank.get(c.get("engine") or "", len(rank)))


def option(company: dict) -> str:
    """A line of the list. The ticker and the name are both in it, so typing finds either."""
    name = company.get("name") or ""
    return f"{company['ticker']} · {name}" if name else company["ticker"]


def filer(company: dict) -> str:
    """The form, not the nationality: GSK files with the SEC as a foreign private issuer, so
    "US filer" was wrong. Bayer files in the European Single Electronic Format and Roche
    publishes a workbook of its own."""
    if not company.get("is_sec_filer"):
        return "ESEF filer" if company.get("lei") else "not an SEC filer"
    return "20-F filer" if company.get("is_foreign_private_issuer") else "10-K filer"


def company(row: dict, currency: str | None) -> str:
    """The ticker, the name and the listing. The currency is the one the shares are quoted
    in, which for an ADR is not the one the accounts are in."""
    parts = [x for x in (row.get("primary_exchange"), filer(row)) if x]
    listing = " · ".join(parts + ([currency] if currency else []))
    said = " · ".join(parts + ([f"quoted in {currency}"] if currency else []))
    name = row.get("name") or row.get("ticker") or ""
    return (f'<div class="tb tb-co" title="{esc(name)} · {esc(said)}">'
            f'<b>{esc(row.get("ticker"))}</b><span><i>{esc(name)}</i>'
            f'<small>{esc(listing)}</small></span><em class="tb-v"></em></div>')


# ------------------------------------------------------------------- the engine
def engine_options(companies: list, engine: str) -> dict:
    """What the engine list offers, by key: the three with their companies counted, the
    company's own state where it is on none, the lab and the dial."""
    held = [c.get("engine") or "" for c in companies]
    out = {key: f"{label} · {held.count(key)}" for key, label in ENGINES.items()}
    if engine not in ENGINES:
        out = {"": f"{NONE} · {len(held)}", **out}
    return {**out, **PLACES}


def opening(companies: list, engine: str, last: str | None, default: str) -> str | None:
    """The company an engine opens on: the one last read there, else the house default where
    it is one of its own, else its first."""
    own = [c["ticker"] for c in companies if (c.get("engine") or "") == engine]
    return next((t for t in (last, default) if t in own), own[0] if own else None)


def engine(key: str) -> str:
    """The dial in small, its open wedge lit, beside the engine's name."""
    return (f'<div class="tb tb-en" data-engine="{esc(key or "none")}"><em class="tb-d"></em>'
            f'<span>{esc(ENGINES.get(key, NONE))}</span><em class="tb-v"></em></div>')


# ------------------------------------------------------------- the last refresh
def _when(stamp: str | None) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(stamp)[:19])
    except ValueError:
        return None


def _day(stamp: str | None) -> str:
    at = _when(stamp)
    return f"{at.day} {at:%b}, {at:%H:%M}" if at else str(stamp or "")


def run_state(run: dict | None) -> dict:
    """The last full refresh in the bar's few words: ``tone`` colours the dot, ``short`` is
    the time, ``word`` what the run came to where it was not clean. A run with no finish is
    one still going or one whose process died, and says which it was recorded as."""
    run = run or {}
    if run.get("finished_at"):
        status = run.get("status") or "unknown"
        return {"tone": {"complete": "ok", "partial": "part"}.get(status, "bad"),
                "short": _day(run["finished_at"]), "word": "" if status == "complete" else status,
                "said": f"Last full refresh finished {_day(run['finished_at'])} UTC"}
    if run.get("started_at"):
        status = run.get("status") or "running"
        return {"tone": "part", "short": _day(run["started_at"]), "word": status,
                "said": f"A full refresh has been {status} since {_day(run['started_at'])} UTC"}
    return {"tone": "bad", "short": "never", "word": "", "said": "No refresh run yet"}


def updated(run: dict | None) -> str:
    s = run_state(run)
    word = f'<small>{esc(s["word"])}</small>' if s["word"] else ""
    return (f'<div class="tb tb-up {s["tone"]}"><em class="tb-o"></em>'
            f'<span>{esc(s["short"])}</span>{word}<em class="tb-v"></em></div>')


def run_notes(run: dict | None, last_run: dict | None, error: str | None = None) -> str:
    """What the refresh panel says over its button. ``last_run`` is the answer to a refresh
    this page started, which carries each source's own words; a run read from the book does
    not, and the reader is told where to find them."""
    s = run_state(run)
    out = [f'<div class="tb-n"><b>{esc(s["said"])}</b>']
    if error:
        out.append(f'<p class="bad">The last refresh asked for from here failed: {esc(error)}</p>')
    if (last_run or {}).get("status") == "partial":
        sources = (last_run.get("detail") or {}).get("sources") or []
        failed = [x for x in sources if x.get("errors")]
        out.append(f"<p>Run {esc(last_run.get('id'))} finished partial. In each source's own "
                   "words:</p>")
        for x in failed:
            kept = (f'<small>{x["rows_fetched"]} rows kept</small>' if x.get("rows_fetched")
                    else "")
            more = len(x["errors"]) - 4
            out.append(f'<dl><dt>{esc(x["source"])}{kept}</dt>'
                       + "".join(f"<dd>{esc(e)}</dd>" for e in x["errors"][:4])
                       + (f"<dd>and {more} more</dd>" if more > 0 else "") + "</dl>")
        if not failed:
            out.append("<p>No source reported an error, so something outside the fetchers "
                       "marked it partial.</p>")
    elif s["word"] == "partial":
        out.append("<p>Partial means at least one source reported a problem. The run's log "
                   "names it, and so does a refresh started from here.</p>")
    out.append("<p>A full refresh asks every source about every company and takes a while."
               "</p></div>")
    return "".join(out)
