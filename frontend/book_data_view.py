"""Book and data, drawn: pure builders on ``/book/data``'s answer.

Two blocks. The sources, as cards in the order the book is built from them, each with what
the last full refresh read, when, how often it normally refreshes and which of its sources
erred or went quiet. Then the checks, as tiles: a count over its whole, amber where it is
not complete, muted where its reads are not computed yet, and the list behind it one click
away. No figure here is computed: every number is the API's.
"""

from __future__ import annotations

import html

NO_DATA = "no free data"
STATE_WORDS = {"ok": "complete", "warn": "not complete", "pending": "still computing"}
SOURCE_STATE = {"ok": "read", "skipped": "inside its refresh interval", "erred": "erred",
                "failed": "fetched nothing and erred", "quiet": "returned nothing"}
ITEM_LIMIT = 60


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def count(value) -> str:
    return f"{value:,.0f}" if _num(value) else NO_DATA


def musd(value) -> str:
    """Millions of dollars, as a reader says them."""
    if not _num(value):
        return NO_DATA
    if abs(value) >= 1000:
        return f"${value / 1000:,.1f}bn"
    return f"${value:,.0f}m"


def source_cards(payload: dict | None) -> str:
    """The families of sources in lineage order, as a row of cards."""
    src = (payload or {}).get("sources") or {}
    families = src.get("families") or []
    if not families:
        return ""
    run = src.get("run") or {}
    out = ['<div class="bd-cards">']
    for i, f in enumerate(families):
        n = len(f.get("sources") or [])
        not_ok = f.get("not_ok") or []
        out.append(
            f'<div class="bd-card {esc(f.get("state") or "ok")}">'
            + ('<span class="bd-arrow">&rsaquo;</span>' if i else "")
            + f'<div class="bd-h"><span class="bd-dot"></span>{esc(f.get("label"))}</div>'
            f'<div class="bd-l">{n} source{"s" if n != 1 else ""} · {count(f.get("rows"))} '
            f'rows read</div>'
            + (f'<div class="bd-l">From {esc(f.get("from"))}</div>' if f.get("from") else "")
            + f'<div class="bd-l">Read in run {esc(run.get("id"))}, '
              f'{esc(str(run.get("started_at") or NO_DATA)[:10])}</div>'
            + (f'<div class="bd-l bd-m">Refreshed {esc(f.get("cadence"))}</div>'
               if f.get("cadence") else "")
            + (f'<div class="bd-l bd-w">Not clean: {esc(", ".join(not_ok))}</div>'
               if not_ok else "")
            + _source_list(f) + "</div>")
    out.append("</div>")
    return "".join(out)


def _source_list(family: dict) -> str:
    rows = family.get("sources") or []
    if not rows:
        return ""
    items = "".join(
        f'<li><span class="bd-src">{esc(r.get("source"))}</span> '
        f'{count(r.get("rows"))} rows, {esc(SOURCE_STATE.get(r.get("state"), r.get("state")))}'
        + (f': {esc(_short(r.get("error"), 90))}' if r.get("error") else "")
        + "</li>" for r in rows)
    return f'<details class="bd-more"><summary>Each source</summary><ul>{items}</ul></details>'


def run_line(payload: dict | None, watch: dict | None = None) -> str:
    run = ((payload or {}).get("sources") or {}).get("run") or {}
    if not run:
        return '<div class="byline">No full refresh is on file.</div>'
    text = (f'Last full refresh: run {run.get("id")}, started {run.get("started_at")} UTC, '
            f'{run.get("status") or "status unknown"}.')
    last = (watch or {}).get("last") or {}
    if last.get("started_at"):
        new = ((last.get("look") or {}).get("new") or {})
        text += (f' The watch last looked at {str(last["started_at"])[:16].replace("T", " ")}'
                 f' UTC and found {new.get("press", 0)} new releases and '
                 f'{new.get("filings", 0)} new filings.')
    return f'<div class="byline">{esc(text)}</div>'


def _short(text, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _figure(tile: dict) -> str:
    if tile.get("unit") == "musd":
        return esc(musd(tile.get("value")))
    if tile.get("whole") is None:
        return esc(count(tile.get("count")))
    return (f'{esc(count(tile.get("count")))}<span class="bd-of">/'
            f'{esc(count(tile.get("whole")))}</span>')


def _item(item: dict) -> str:
    """One row of the list behind a tile, from whichever fields it carries."""
    head = " ".join(esc(item[k]) for k in ("ticker", "name", "source") if item.get(k))
    if _num(item.get("revenue_musd")):
        tail = musd(item["revenue_musd"])
    elif _num(item.get("count")):
        tail = count(item["count"])
    elif item.get("book") is not None or item.get("record") is not None:
        tail = f'book {item.get("book") or NO_DATA}, record {item.get("record") or NO_DATA}'
    else:
        tail = item.get("why") or item.get("reason") or ""
    reason = item.get("reason")
    if reason and item.get("why"):
        tail = f'{reason.replace("_", " ")}: {item["why"]}'
    return f'<li><b>{head}</b> {esc(_short(tail, 160))}</li>'


def tiles_html(payload: dict | None) -> str:
    """Each check as a tile; the list behind it opens under it."""
    tiles = (payload or {}).get("tiles") or []
    if not tiles:
        return ""
    out = ['<div class="bd-tiles">']
    for t in tiles:
        items = t.get("items") or []
        pending = t.get("not_computed") or 0
        note = t.get("note") or ""
        if pending:
            note = (note + "; " if note else "") + (
                f"{pending} companies' reads not computed yet")
        body = ("".join(_item(i) for i in items[:ITEM_LIMIT])
                + (f'<li class="bd-m">and {len(items) - ITEM_LIMIT:,} more</li>'
                   if len(items) > ITEM_LIMIT else ""))
        tile = (f'<div class="bd-fig">{_figure(t)}</div>'
                f'<div class="bd-lab">{esc(t.get("label"))}</div>'
                + (f'<div class="bd-note">{esc(_short(note, 140))}</div>' if note else ""))
        state = t.get("state") or "ok"
        if items:
            out.append(f'<details class="bd-tile {esc(state)}" title="{esc(STATE_WORDS.get(state, ""))}">'
                       f'<summary>{tile}</summary><ul class="bd-list">{body}</ul></details>')
        else:
            out.append(f'<div class="bd-tile {esc(state)}" title="{esc(STATE_WORDS.get(state, ""))}">'
                       f'{tile}</div>')
    out.append("</div>")
    return "".join(out)
