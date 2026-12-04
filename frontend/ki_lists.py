"""Key insights' lists as clickable columns: a few rows, the rest under a small triangle.

The readouts, the losses of exclusivity and the key assets were markup with a closing
line ("32 more on Catalysts"). Each is now drawn through the click list the acquisitions
use (components/clicklist): the first rows as before, the rest in a fold that the same
small triangle opens, and every row opens its card. The rows' markup is the tab's own
(streamlit_app._ki_readout_row and its siblings), so a list looks as it did.

The click list is a frame and inherits none of the page's CSS, so the rules the rows need
are lifted out of research.css by class and handed in with the rows.
"""

from __future__ import annotations

import html
import pathlib
import re

_CSS_FILE = pathlib.Path(__file__).resolve().parent / "assets" / "research.css"
_CLASSES = (".ki-ka", ".ki-ro", ".ki-ex")

FOLD_CSS = """
#l *, #l *::before, #l *::after { box-sizing: border-box; }
#l > [data-id]:not([data-id="null"]), .ki-more [data-id] { cursor: pointer; }
#l > [data-id]:not([data-id="null"]):hover, .ki-more [data-id]:hover { background: var(--panel); }
#l > [data-id]:not([data-id="null"]):hover .n, .ki-more [data-id]:hover .n {
  text-decoration: underline; text-underline-offset: 3px; }
#l > [role="button"]:focus-visible, .ki-more [data-id]:focus-visible {
  outline: 2px solid var(--text); outline-offset: -2px; }
.ki-more { margin: 0; }
.ki-more > summary { list-style: none; display: flex; align-items: center; gap: 6px;
  height: 18px; cursor: pointer; color: var(--muted); font-size: 11.5px; }
.ki-more > summary::-webkit-details-marker { display: none; }
.ki-more > summary i { width: 0; height: 0; border-left: 4px solid transparent;
  border-right: 4px solid transparent; border-top: 5px solid var(--muted);
  transition: transform 120ms ease-out; }
.ki-more[open] > summary i { transform: rotate(180deg); }
.ki-more > summary:hover { color: var(--text); }
.ki-more > summary:hover i { border-top-color: var(--text); }
.ki-more > summary:focus-visible { outline: 2px solid var(--text); outline-offset: -2px; }
.ki-more[open] > summary { border-bottom: 1px solid var(--rule); }
.ki-x-note { color: var(--muted); font-size: 12px; padding: 3px 0; }
/* A section head inside a list (theme.py's .sec, .sec-label and .sec-basis), so two
   lists can share one frame under their own heads. */
.sec { display: flex; align-items: baseline; justify-content: flex-start;
  border-bottom: 1px solid var(--rule-strong); padding: 0 0 0.2rem; margin: 0; }
.ki-sec { margin: 10px 0 6px; min-width: 0; }
#l > .ki-plain:first-child > .ki-sec:first-child { margin-top: 4px; }
#l > :not(.ki-plain) + .ki-plain > .ki-ka-h { margin-top: 10px; }
.sec-label { font-size: 12.5px; font-weight: 700; letter-spacing: 0.055em;
  text-transform: uppercase; color: var(--text); flex: 0 0 auto; }
.sec-basis { font-family: var(--font-mono); font-size: 9.5px; font-weight: 600;
  letter-spacing: 0.08em; text-transform: uppercase; white-space: nowrap;
  color: var(--text); border: 1px solid var(--rule-strong); border-radius: 2px;
  padding: 1px 6px; margin-left: 0.6rem; flex: 0 0 auto; position: relative; top: -1px; }
.ki-empty { font-size: 12px; color: var(--muted); padding: 4px 0 12px; }
@media (prefers-reduced-motion: reduce) { .ki-more > summary i { transition: none; } }
"""


# For the host page: a column of the band is several blocks (markup, a list, markup, a
# list) and Streamlit puts 1rem between blocks, which made the tab 75px taller than the
# one block it replaced. Inside the band the gap is small, and a section's head after a
# list keeps the 16px the band gave it.
PAGE_CSS = (
    "<style>.st-key-ki_band3 [data-testid=\"stColumn\"] [data-testid=\"stVerticalBlock\"]"
    "{gap:4px}"
    ".st-key-ki_band3 iframe{display:block}"
    ".st-key-ki_band3 [data-testid=\"stMarkdownContainer\"]{margin-bottom:0 !important}"
    ".st-key-ki_band3 [data-testid=\"stElementContainer\"]{margin-top:0 !important}"
    ".st-key-ki_band3 [data-testid=\"stElementContainer\"] + [data-testid=\"stElementContainer\"]"
    " .ki-cell > .ki-sec:first-child{margin-top:0;padding-top:12px}"
    ".st-key-ki_band3 .ki-cell > .ki-sec:last-child{margin-bottom:0;padding-bottom:4px}</style>")


def lift(classes: tuple) -> str:
    """research.css's plain rules whose selector names one of ``classes``, for a frame."""
    try:
        return _lift(_CSS_FILE.read_text(), classes)
    except OSError:
        return ""


def _lift(text: str, classes: tuple = _CLASSES) -> str:
    """The plain rules of research.css whose selector names one of the lists' classes."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    keep = []
    for sel, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", text):
        sel = sel.strip()
        if any(c in sel for c in classes):
            keep.append(f"{sel} {{{body.strip()}}}")
    return "\n".join(keep)


try:
    CSS = _lift(_CSS_FILE.read_text()) + FOLD_CSS
except OSError:
    CSS = FOLD_CSS


def tag(markup: str, ident: int) -> str:
    """A row inside a fold carries its own id and focus, since the list tags only the rows
    it is handed directly."""
    return re.sub(r"^<div ", f'<div data-id="{ident}" tabindex="0" role="button" ',
                  markup, count=1)


def fold(rows: list, noun: str = "more") -> str:
    """The rest of a list under a small triangle. ``rows`` is [(id, markup)]."""
    if not rows:
        return ""
    inner = "".join(tag(m, i) for i, m in rows)
    n = len(rows)
    return (f'<details class="ki-more"><summary title="Show the other {n}">'
            f'<i></i><span>{n} {html.escape(noun)}</span></summary>{inner}</details>')


def listing(items: list, shown: int, row, noun: str = "more", start: int = 0) -> list:
    """[{id, html}] for the click list: the first ``shown`` items as rows, the rest in a
    fold. ``row`` draws one item; an item's id is ``start`` plus its place."""
    out = [{"id": start + i, "html": row(it)} for i, it in enumerate(items[:shown])]
    rest = [(start + shown + i, row(it)) for i, it in enumerate(items[shown:])]
    if rest:
        out.append({"id": None, "html": fold(rest, noun)})
    return out


def fit_listing(rows: list, shown: int, group: str, noun: str = "more") -> list:
    """The fitted copy's form of ``listing``: [{id, html}] where every row carries its own
    id and its group (``data-g``), and the group always has a fold, empty or not. The frame
    then moves rows between the list and its fold until the column ends where the page
    wants it (components/clicklist, ``fit``). ``rows`` is [(id, markup)], newest or largest
    first; ``shown`` is only where the frame starts from."""
    g = html.escape(group, quote=True)

    def mark(ident, markup):
        return re.sub(r"^<div ", f'<div data-g="{g}" ', tag(markup, ident), count=1)

    out = [{"id": None, "html": mark(i, m)} for i, m in rows[:shown]]
    rest = rows[shown:]
    inner = "".join(mark(i, m) for i, m in rest)
    n = len(rest)
    out.append({"id": None, "html": (
        f'<details class="ki-more" data-g="{g}" data-noun="{html.escape(noun, quote=True)}"'
        f'{"" if n else " hidden"}><summary title="Show the other {n}"><i></i>'
        f'<span>{n} {html.escape(noun)}</span></summary>{inner}</details>')})
    return out


# What the fitted copy's frames read on the host page: the foot they leave room for and
# the column of fixed parts whose rows take up the slack. ``gap`` is kept free under the
# foot, so News sits that much higher than the window's bottom edge.
FIT = {"foot": "ki_fit_foot", "gap": 28, "right": "ki-fit-right"}


def plain(markup: str) -> dict:
    """A line that is not a row: a head, a note. It takes no click. One wrapper, since the
    frame tags its rows by position and two elements in one row would shift every tag
    after them."""
    return {"id": None, "html": f'<div class="ki-plain">{markup}</div>'}
