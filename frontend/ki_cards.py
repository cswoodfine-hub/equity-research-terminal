"""The card a row on Key insights opens: a readout, a loss of exclusivity, a key asset.

Drawn in the deal page's own parts (research.css, .dq): a sentence that says what the row
is, the figures that matter in a strip, then the rest as a short list, and where to read
more. Every figure is the row's own, as the tab computed it; a card adds no number the
list did not already hold, and says "not on file" where the row has none.
"""

from __future__ import annotations

import datetime as dt
import html
import re

NO_DATA = "not on file"
_NCT = re.compile(r"NCT\d{8}")


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def dollars(v) -> str:
    return f"${v:,.2f}" if _num(v) else NO_DATA


def signed(v) -> str:
    """A change in dollars a share: +$31.86, \u2212$21.20."""
    return f"{'+' if v >= 0 else chr(0x2212)}${abs(v):,.2f}" if _num(v) else ""


def pct(v) -> str:
    return f"{v:.0%}" if _num(v) else NO_DATA


def _figs(cells: list) -> str:
    cells = [(k, v) for k, v in cells if v]
    if not cells:
        return ""
    return '<div class="dq-figs">' + "".join(
        f'<div class="dq-fig"><span class="k">{esc(k)}</span><span class="v">{esc(v)}</span></div>'
        for k, v in cells) + "</div>"


def _rows(title: str, lines: list) -> str:
    lines = [(k, v) for k, v in lines if v]
    if not lines:
        return ""
    body = "".join(f'<div class="dq-row"><span class="k">{esc(k)}</span>'
                   f'<span class="v" style="text-align:left;white-space:normal">{v}</span></div>'
                   for k, v in lines)
    return (f'<div class="dq-h" role="heading" aria-level="3">{esc(title)}</div>'
            f'<div class="dq-dl">{body}</div>')


def _trial(text) -> str:
    """A registry id as a link to its record, the rest of the words as they are."""
    found = _NCT.search(str(text or ""))
    if not found:
        return ""
    nct = found.group(0)
    return (f'<a href="https://clinicaltrials.gov/study/{nct}" target="_blank" '
            f'rel="noopener">{nct}</a>')


def _more(where: str) -> str:
    return f'<p class="dq-meta">The whole record is on {esc(where)}.</p>'


def _stated(url) -> str:
    """Where the company gave the date, linked where the page is on file."""
    said = "stated by the company"
    return (f'<a href="{esc(url)}" target="_blank" rel="noopener">{said}</a>'
            if str(url or "").startswith(("https://", "http://")) else said)


def readout_card(r: dict) -> str:
    """A readout or a regulatory date."""
    if not r:
        return ""
    event = r.get("event") or "readout"
    about = r.get("indication") or r.get("area")
    day = re.match(r"\d{1,2} ", str(r.get("when") or ""))
    when = (f"expected {'on' if day else 'in'} {r.get('when')}, the company's own timing"
            if r.get("guided")
            else f"expected about {r.get('when')}, a registry estimate" if r.get("estimated")
            else f"on {r.get('when')}")
    lede = f"{r.get('asset')}: {event}{f' in {about}' if about else ''}, {when}."
    title = re.sub(r"\s*·\s*NCT\d{8}.*$", "", str(r.get("tip") or "")).strip()
    return ('<div class="dq">'
            f'<p class="dq-lede">{esc(lede)}</p>'
            + _figs([("Date", r.get("date_text") or r.get("when")),
                     ("Event", r.get("short")),
                     ("Compound", "in the pipeline" if r.get("pipeline")
                      else "approved, a new use"),
                     ("Odds", r.get("odds") or ""),
                     ("Shares, if it works", r.get("works") or ""),
                     ("Shares, if it fails", r.get("fails") or ""),
                     ("Our value, if it works", signed(r.get("up"))),
                     ("Our value, if it fails", signed(r.get("down")))])
            + _rows("What is read out", [
                ("Indication", esc(about) if about else ""),
                ("Study", esc(title) if title else ""),
                ("Registry", _trial(r.get("tip"))),
                ("Date", _stated(r.get("guided_url")) if r.get("guided")
                 else "estimated from the registry" if r.get("estimated") else "confirmed"),
                ("A miss", esc(r["note"]) if r.get("note") else "")])
            + _more("Catalysts") + "</div>")


def expiry_card(r: dict) -> str:
    """A product's loss of exclusivity."""
    if not r:
        return ""
    basis = r.get("kind") or "exclusivity"
    lede = f"{r.get('asset')} loses its {basis} protection {r.get('when')}."
    return ('<div class="dq">'
            f'<p class="dq-lede">{esc(lede)}</p>'
            + _figs([("Date", r.get("when")),
                     ("Of revenue", r.get("share_text") or (pct(r["share"]) if _num(r.get("share"))
                                                            else "")),
                     ("Value a share", dollars(r["value"]) if _num(r.get("value")) else "")])
            + _rows("What lapses", [
                ("Basis", esc(r.get("tip") or basis)),
                ("Value", "" if _num(r.get("value")) else
                 "the model holds no separate value for this product")])
            + _more("Portfolio") + "</div>")


def _gate(gate) -> str:
    """The event an asset waits on, "Phase 3 readout, Jun 2027": the tab hands it over as
    its name and its month, and either can be missing."""
    if not isinstance(gate, dict):
        return str(gate or "")
    try:
        month = dt.date.fromisoformat(f"{gate.get('month')}-01").strftime("%b %Y")
    except ValueError:
        month = ""
    return ", ".join(p for p in (str(gate.get("label") or ""), month) if p)


def asset_card(r: dict) -> str:
    """A key asset: a marketed product or a compound in trials."""
    if not r:
        return ""
    name = r.get("name")
    pipeline = r.get("kind") == "pipeline"
    # Not modelled, a product's figure is its share of revenue ("12%"), not dollars.
    share_figure = str(r.get("text") or "").endswith("%")
    valued = _num(r.get("value")) and not share_figure
    if valued and pipeline and _num(r.get("pos")):
        lede = (f"{name} is worth {dollars(r['value'])} a share after its {pct(r['pos'])} "
                f"chance of approval.")
    elif valued:
        lede = f"{name} is worth {dollars(r['value'])} a share in the model."
    elif share_figure:
        lede = f"{name} is {r['text']} of revenue."
    elif pipeline and r.get("text"):
        lede = f"{name} is in {r['text']}."
    else:
        lede = f"{name}."
    when_label = "Next readout" if pipeline else "Loss of exclusivity"
    figs = [("Value a share", dollars(r["value"]) if valued else ""),
            ("Chance of approval", pct(r["pos"]) if _num(r.get("pos")) else ""),
            ("If the gate passes", dollars(r["success"]) if _num(r.get("success")) else ""),
            ("If it fails", dollars(r["failure"]) if _num(r.get("failure")) else ""),
            ("Of revenue", pct(r["share"]) if _num(r.get("share")) else ""),
            ("Sales", (r.get("sales") or ("",))[0]), ("Peak sales", (r.get("peak") or ("",))[0]),
            (when_label, r.get("meta") or "")]
    # The tooltip's parts the strip and the rows above already say are not said again.
    said = ("exclusivity:", "chance of approval", "next readout", "of revenue")
    tip_parts = [p for p in str(r.get("tip") or "").split(" · ")
                 if p and p != name and p != r.get("launch")
                 and not any(x in p for x in said)]
    return ('<div class="dq">'
            f'<p class="dq-lede">{esc(lede)}</p>'
            + _figs(figs)
            + _rows("What the value rests on", [
                ("Next gate", esc(_gate(r.get("gate")))),
                ("Exclusivity", esc(r.get("basis")) if r.get("basis") else ""),
                ("Registry", _trial(r.get("nct") or r.get("tip"))),
                ("Launch", esc(r.get("launch")) if r.get("launch") else ""),
                ("Sales cover", esc(r["sales"][1]) if r.get("sales") else ""),
                ("Peak sales", esc(r["peak"][1]) if r.get("peak") else ""),
                ("Notes", esc(" · ".join(tip_parts)) if tip_parts else "")])
            + _more("Forecast" if pipeline else "Portfolio") + "</div>")
