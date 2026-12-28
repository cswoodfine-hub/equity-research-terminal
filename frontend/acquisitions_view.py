"""A company's acquisitions on Key insights: the list, and the page behind one deal.

Pure builders over the payload of ``GET /companies/{ticker}/acquisitions``
(backend/deal_dossier.py). What can go wrong: a figure the ledger does not hold drawn as a
nought, a contingent maximum read as money paid, the book's value for the assets read as
what the deal was worth, or a deal that has not closed shown as owned.
"""

from __future__ import annotations

import html

# Bumped when a builder the page calls is added, for a server running from a worktree.
REVISION = 7
NO_DATA = "no free data"
STATUS = {"announced": "announced", "agreed": "agreed, not closed", "completed": "closed"}
KINDS = {"development": "development milestone", "regulatory": "regulatory milestone",
         "commercial": "sales milestone", "cvr": "contingent value right",
         "deferred": "deferred payment", "milestone": "milestone, kind not stated"}


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def money(musd) -> str:
    """Millions of dollars as the page says them: $7.5bn, $725mm."""
    if not _num(musd):
        return NO_DATA
    if abs(musd) >= 1000:
        return f"${musd / 1000:,.1f}bn"
    return f"${musd:,.0f}mm"


def short(text, limit: int = 60) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
ROWS = 5                 # as the expiries beside it: the newest five, the rest counted


def when(iso) -> str:
    """'24 Jun 2026', the way the expiries date a row."""
    text = str(iso or "")
    try:
        year, month, day = int(text[:4]), int(text[5:7]), int(text[8:10])
        return f"{day} {MONTHS[month - 1]} {year}"
    except (ValueError, IndexError):
        return text or "undated"


def figure(musd) -> str:
    """A deal's size as the list's figure: 7.5bn, 725mm. The chip names the dollar."""
    return money(musd).lstrip("$") if _num(musd) else ""


def split(deal: dict) -> tuple:
    """(paid, still to pay, not split) in $mm. Nothing is paid on a deal that has not
    closed: its upfront is owed with the rest. On a closed one the upfront is paid and
    what is left of the total, the contingent part at its most, may still follow. A
    closed deal the ledger gives one figure for, with no upfront and no contingent part,
    is not split: how much of it was paid is not on file."""
    total, upfront = deal.get("total_musd"), deal.get("upfront_musd")
    contingent = deal.get("contingent_musd")
    if not _num(total):
        return None, None, None
    if deal.get("status") != "completed":
        return 0.0, float(total), 0.0
    if not _num(upfront) and not _num(contingent):
        return 0.0, 0.0, float(total)
    paid = float(upfront) if _num(upfront) else max(float(total) - float(contingent), 0.0)
    return paid, max(float(total) - paid, 0.0), 0.0


def what(deal: dict) -> str:
    """The muted clause after the name: whether it has closed, then what came with it."""
    assets = deal.get("assets") or []
    modelled = sum(1 for a in assets if a.get("modelled"))
    if not assets:
        came = "no asset in the pipeline"
    elif modelled:
        came = f"{modelled} of {len(assets)} modelled" if len(assets) > 1 else "modelled"
    else:
        came = f'{len(assets)} in the pipeline, none modelled'
    return f'{STATUS.get(deal.get("status"), deal.get("status") or "")} · {came}'


STAGES = ("logged", "terms read", "in the pipeline", "modelled")
# The rows are drawn inside the clickable list's frame, which inherits none of the page's
# stylesheet, so their rules travel with them. The form is the expiries list on Key
# insights (research.css, .ki-ex) with a bar before the figure.
ROW_CSS = """
.ki-aq { display: grid; gap: 0 10px; align-items: center; height: 24px;
  grid-template-columns: 80px minmax(0, 1fr) 96px 48px;
  border-bottom: 1px solid var(--rule); font-size: 12.5px; padding: 0 4px;
  transition: background-color 100ms linear; }
.ki-aq:hover { background: var(--panel); }
.ki-aq:hover .n { text-decoration: underline; text-underline-offset: 3px;
  text-decoration-color: var(--muted); }
#l > .ki-aq:focus-visible { outline: 2px solid var(--text); outline-offset: -2px; }
.ki-aq .d { font-family: var(--font-mono); font-size: 11.5px; color: var(--text);
  white-space: nowrap; font-variant-numeric: tabular-nums; }
.ki-aq .d.open { color: var(--flag); }
.ki-aq .n { color: var(--text); font-weight: 600; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
.ki-aq .w { display: none; color: var(--muted); font-size: 11.5px; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; text-align: right; }
.ki-aq .b { display: flex; height: 8px; align-items: stretch; }
.ki-aq .b i { display: block; box-sizing: border-box; height: 8px; }
.ki-aq .b .p { background: var(--text); }
.ki-aq .b .o { border: 1px solid var(--muted); border-left-width: 0; }
.ki-aq .b .o:first-child { border-left-width: 1px; }
.ki-aq .b .u { background: var(--rule-strong); }
.ki-aq .v { font-family: var(--font-mono); text-align: right; color: var(--text);
  font-variant-numeric: tabular-nums; }
.ki-aq .v.none { color: var(--muted); }
.ki-aq { cursor: pointer; }
.ki-aq[data-id]:focus-visible { outline: 2px solid var(--text); outline-offset: -2px; }
/* The fold under the newest rows: a small triangle that turns when it is open. */
#l > .ki-aq-more { cursor: default; }
.ki-aq-more > summary { list-style: none; display: flex; align-items: center;
  justify-content: center; gap: 7px; height: 20px; cursor: pointer; color: var(--muted);
  font-size: 11px; }
.ki-aq-more > summary::-webkit-details-marker { display: none; }
.ki-aq-more > summary i { width: 0; height: 0; border-left: 4px solid transparent;
  border-right: 4px solid transparent; border-top: 5px solid var(--muted);
  transition: transform 100ms linear; }
.ki-aq-more[open] > summary i { transform: rotate(180deg); }
.ki-aq-more > summary:hover { color: var(--text); }
.ki-aq-more > summary:hover i { border-top-color: var(--text); }
.ki-aq-more > summary:focus-visible { outline: 2px solid var(--text); outline-offset: -2px; }
.ki-aq-more[open] > summary { border-bottom: 1px solid var(--rule); }
@media (prefers-reduced-motion: reduce) { .ki-aq, .ki-aq-more > summary i { transition: none; } }
"""


def _bar(deal: dict, largest: float, cls: str = "b") -> tuple:
    """(the bar's markup, what it says in words). The bar is the deal against ``largest``:
    solid for what is paid, open for what is still to pay, grey where the ledger gives
    one figure and no parts."""
    paid, owed, unsplit = split(deal)
    if paid is None or not largest:
        return f'<span class="{cls}"></span>', "the ledger holds no figure for this deal"
    scale = 100.0 / largest
    parts = "".join(f'<i class="{c}" style="width:{amount * scale:.1f}%"></i>'
                    for c, amount in (("p", paid), ("o", owed), ("u", unsplit)) if amount > 0)
    if deal.get("status") != "completed":
        said = f"{money(owed)} to pay; the deal has not closed"
    elif unsplit:
        said = (f"{money(unsplit)} in all; the ledger does not say how much was paid and "
                "how much is contingent")
    elif owed:
        said = f"{money(paid)} paid, {money(owed)} still to pay at most"
    else:
        said = f"{money(paid)} paid; no contingent payment is stated"
    return f'<span class="{cls}">{parts}</span>', said


def _row(deal: dict, place: int, largest: float, inner: bool = False) -> str:
    """One deal as a row. ``place`` is its place in the payload, which a click returns.
    A row inside the fold carries its own place and its own focus, since the list only
    tags the rows it is handed directly."""
    bar, tip = _bar(deal, largest)
    value = figure(deal.get("total_musd"))
    own = f' data-id="{place}" tabindex="0" role="button"' if inner else ""
    return (
        f'<div class="ki-aq"{own} title="{esc(what(deal))}. {esc(tip)}. Open the deal.">'
        f'<span class="d{"" if deal.get("status") == "completed" else " open"}">'
        f'{esc(when(deal.get("event_date")))}</span>'
        f'<span class="n">{esc(short(deal.get("target"), 44))}</span>'
        f'<span class="w">{esc(what(deal))}</span>{bar}'
        f'<span class="v{"" if value else " none"}">{esc(value or "no figure")}</span>'
        '</div>')


def rows(payload: dict | None, limit: int = ROWS) -> list:
    """The company's deals as the clickable list takes them, [{id, html}], newest first:
    the date, the target, what stands, a bar and the figure, as Key insights lists its
    expiries. The newest ``limit`` are rows; the rest sit under them in a fold that a
    small triangle opens, so the whole ledger is one click away and the block stays five
    rows tall until asked. ``id`` is a deal's place in the payload, which is what a
    click returns. Every bar is on one scale, the largest deal on file, so opening the
    fold does not move the bars already drawn."""
    deals = list((payload or {}).get("deals") or [])
    largest = max([d["total_musd"] for d in deals if _num(d.get("total_musd"))] or [0.0])
    out = [{"id": i, "html": _row(d, i, largest)} for i, d in enumerate(deals[:limit])]
    rest = deals[limit:]
    if rest:
        inner = "".join(_row(d, limit + i, largest, inner=True) for i, d in enumerate(rest))
        out.append({"id": None, "html": (
            f'<details class="ki-aq-more"><summary title="Show the other {len(rest)}">'
            f'<i></i><span>{len(rest)} more</span></summary>{inner}</details>')})
    return out


def key_html() -> str:
    """What the bar's three fills mean, said once under the list."""
    # Each fill and its words in one span, so a narrow column breaks the key between
    # items, never inside one.
    return ('<div class="ki-aq-key"><span><i class="p"></i>paid</span>'
            '<span><i class="o"></i>still to pay, contingent payments at their most</span>'
            '<span><i class="u"></i>not split on the ledger</span></div>')


# --- the page behind one deal ---------------------------------------------------------------
def lede(deal: dict) -> str:
    """The deal in a sentence: whether it has closed, what is paid and what may follow."""
    day, total = when(deal.get("event_date")), deal.get("total_musd")
    paid, owed, unsplit = split(deal)
    if deal.get("status") == "completed":
        if paid is None:
            return f"Closed on {day}. The ledger holds no figure for the price."
        if unsplit:
            return (f"Closed on {day} for {money(total)}. The ledger does not split that "
                    "into what was paid and what is contingent.")
        if owed:
            return f"Closed on {day}. {money(paid)} is paid, and up to {money(owed)} may follow."
        return f"Closed on {day} for {money(paid)}, with no contingent payment stated."
    price = f"for {money(total)}" if _num(total) else "at a price the ledger does not hold"
    if deal.get("status") == "agreed":
        return (f"Agreed on {day} {price} and not closed: nothing is paid, and the "
                "acquirer does not own it yet.")
    return f"Announced on {day} {price}. No agreement or completion is on file."


def _steps(deal: dict) -> str:
    """How far the book has got with the deal, as the four stages in order."""
    at = STAGES.index(deal["stage"]) if deal.get("stage") in STAGES else -1
    spans = "".join(
        f'<span class="{"on" if i == at else "done" if i < at else "todo"}">{esc(s)}</span>'
        for i, s in enumerate(STAGES))
    wait = (f'<span class="dq-wait">waiting on {esc(deal["waiting_on"])}</span>'
            if deal.get("waiting_on") else "")
    return f'<div class="dq-steps" aria-label="How far the book has got">{spans}{wait}</div>'


def _payment(deal: dict) -> str:
    paid, owed, unsplit = split(deal)
    if paid is None:
        return ('<div class="dq-none">No figure for this deal has been read from a filing, '
                'so there is nothing to draw.</div>')
    bar, _said = _bar(deal, float(deal["total_musd"]), cls="dq-bar")
    closed = deal.get("status") == "completed"
    cells = []
    if paid:
        cells.append(("p", "Paid", money(paid)))
    if owed:
        cells.append(("o", "Still to pay, at most" if closed else "To pay on closing and after",
                      money(owed)))
    if unsplit:
        cells.append(("u", "Not split on the ledger", money(unsplit)))
    cells.append(("", "Total", money(deal.get("total_musd"))))
    key = "".join(f'<div class="dq-fig"><span class="k">'
                  + (f'<i class="{c}"></i>' if c else "")
                  + f'{esc(label)}</span><span class="v">{esc(value)}</span></div>'
                  for c, label, value in cells)
    return f'{bar}<div class="dq-figs">{key}</div>'


SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£"}


def local(amount, currency) -> str:
    """Millions in the filer's own currency: £7.4bn, €275mm, CHF 1.2bn."""
    if not _num(amount):
        return NO_DATA
    sign = SYMBOL.get(currency or "USD")
    text = money(amount).lstrip("$")
    return f"{sign}{text}" if sign else f"{currency} {text}"


def _in_value(deal: dict) -> str:
    """One line on how the price paid stands in the company's value today."""
    got = deal.get("in_value")
    if not got:
        return ""
    sheet = when(got.get("balance_sheet_as_of"))
    if got.get("how") == "netted":
        amount = local(got.get("amount"), got.get("currency"))
        rate = (f", the ledger's dollar figure at the rate of {when(got['rate_as_of'])}"
                if got.get("currency") not in (None, "USD") and got.get("rate_as_of") else "")
        return (f'<div class="dq-net"><b>{esc(amount)} off net cash</b>{esc(rate)}. The value '
                f'stands on a balance sheet dated {esc(sheet)}, before this deal closed, so '
                'the book takes the upfront off until a later one arrives.</div>')
    return (f'<div class="dq-net">Paid before the balance sheet the value stands on '
            f'({esc(sheet)}), so the filing already carries it.</div>')


def _with_deal(deal: dict) -> str:
    """For a deal agreed and not completed: the value as the book states it, the deal held
    at its price, and the value with its assets at the book's own figure, side by side."""
    got = deal.get("with_deal")
    if not got or not _num(got.get("without")) or not _num(got.get("with")):
        return ""
    sign = SYMBOL.get(got.get("currency") or "USD") or f'{got.get("currency")} '

    def ps(x):
        return f"{sign}{x:,.2f}" if _num(x) else NO_DATA
    parts = []
    if _num(got.get("assets")):
        own = (f" ({ps(got['assets_rnpv'])} at their own risk-adjusted value, the rest "
               "through the future pipeline and growth charge they size)"
               if _num(got.get("assets_rnpv")) and abs(got["assets"] - got["assets_rnpv"]) >= 0.01
               else "")
        parts.append(f"its assets add {ps(got['assets'])} a share{own}")
    if _num(got.get("price")):
        rate = (f", the dollar price at the rate of {when(got['rate_as_of'])}"
                if got.get("currency") not in (None, "USD") and got.get("rate_as_of") else "")
        parts.append(f"the price takes {ps(got['price'])}{rate}")
    both = "; ".join(parts)
    both = f" {both[:1].upper()}{both[1:]}." if both else ""
    several = (" That counts every deal the company has agreed."
               if got.get("several") else "")
    return (f'<div class="dq-net"><b>{esc(ps(got["without"]))} a share, with the deal '
            f'held at its price until it closes.</b> At the book\'s own value of what it '
            f'buys, less the price, the company would be worth {esc(ps(got["with"]))}.'
            f'{esc(both)}'
            f'{esc(several)}</div>')


def _terms(deal: dict) -> str:
    lines = [("Upfront", money(deal.get("upfront_musd"))),
             ("Contingent, up to", money(deal.get("contingent_musd"))
              if _num(deal.get("contingent_musd")) else "none stated"),
             ("Total", money(deal.get("total_musd"))),
             ("Status", STATUS.get(deal.get("status"), deal.get("status") or NO_DATA)),
             ("Booked as", deal.get("accounting") or "not stated"),
             ("Phase at the deal", deal.get("phase_at_deal") or "not stated")]
    rows_ = "".join(f'<div class="dq-row"><span class="k">{esc(k)}</span>'
                    f'<span class="v">{esc(v)}</span></div>' for k, v in lines)
    said = (f'<p class="dq-meta">As announced: {esc(deal["announced_value"])}.</p>'
            if deal.get("announced_value") else "")
    return f'<div class="dq-h" role="heading" aria-level="3">Terms</div><div class="dq-dl">{rows_}</div>{said}'


def _owed(o: dict | None) -> str:
    """How the company sum stands a tranche (deal_owed.py), in one line: what it takes
    off the value, or why it takes nothing. Empty where the forecast is cold."""
    if not o:
        return ""
    status = o.get("status")
    if status == "owed":
        pv = o.get("pv")
        cur = o.get("currency") or "USD"
        figure = (f"{local(pv, cur)}" if _num(pv) else money(o.get("pv_musd")))
        odds = f'{o["probability"]:.0%}' if _num(o.get("probability")) else "the asset's odds"
        return (f"in the value: {figure} off the equity, at {odds} odds, "
                f"paid in {o.get('year')} on the model")
    if status == "lapsed":
        return f"in the value at nothing: {o.get('reason')}"
    if status == "not reached":
        return f"in the value at nothing: {o.get('reason')}"
    return f"not in the value: {o.get('reason')}"


def _tranches(deal: dict) -> str:
    payments = deal.get("payments") or []
    out = '<div class="dq-h" role="heading" aria-level="3">What is still to pay</div>'
    if payments:
        names = {a.get("asset_id"): a.get("name") for a in deal.get("assets") or []}
        for p in payments:
            amount = " · ".join(x for x in (
                money(p.get("amount_musd")) if _num(p.get("amount_musd")) else "",
                p.get("amount_text") or "") if x)
            by = f'by {when(p["deadline"])}' if p.get("deadline") else "no deadline stated"
            rides = (f'rides on {names.get(p["asset_id"]) or "asset " + str(p["asset_id"])}'
                     if p.get("asset_id") else "on a programme the book does not hold")
            stands = _owed(p.get("owed"))
            out += (f'<div class="dq-tr"><span class="n">{esc(KINDS.get(p.get("kind"), p.get("kind")))}'
                    f'</span><span class="v">{esc(amount)}</span>'
                    f'<span class="w">on {esc(p.get("trigger"))} · {esc(by)} · {esc(rides)}</span>'
                    + (f'<span class="w dq-owed">{esc(stands)}</span>' if stands else "")
                    + '</div>')
        notes = list(dict.fromkeys(p.get("note") for p in payments if p.get("note")))
        if notes:
            out += f'<p class="dq-meta">{esc(" ".join(notes))}</p>'
    elif _num(deal.get("contingent_musd")):
        out += ('<p class="dq-meta">Up to ' + esc(money(deal["contingent_musd"]))
                + ' may follow. The ledger holds that total and not its parts: which '
                'milestone, how much and by when are in the filing.</p>')
    elif deal.get("status") != "completed" and _num(deal.get("total_musd")):
        out += ('<p class="dq-meta">The whole price, since the deal has not closed. No '
                'contingent part is stated.</p>')
    else:
        out += '<p class="dq-meta">Nothing: no contingent payment is stated.</p>'
    return out


def _bought(deal: dict) -> str:
    assets = deal.get("assets") or []
    out = '<div class="dq-h" role="heading" aria-level="3">What came with it</div>'
    if deal.get("asset_text"):
        out += f'<p class="dq-meta">The ledger names {esc(deal["asset_text"])}.</p>'
    if not assets:
        return out + ('<p class="dq-meta">None of the target\'s assets is in the acquirer\'s '
                      'pipeline in the book. They arrive through the target\'s registered '
                      'studies, so either none is active or the target registers under '
                      'another name.</p>')
    for a in assets:
        stage = "marketed" if a.get("marketed") else (", ".join(a.get("phases") or [])
                                                      or "no phase on file")
        nxt = a.get("next") or {}
        ahead = (f'{nxt["expected_date"]} · {short(nxt.get("title"), 46)}'
                 if nxt.get("expected_date") else "no dated event")
        value = a.get("value") or {}
        if not a.get("modelled"):
            fig, cls = "not modelled", " none"
        elif _num(value.get("rnpv_share")):
            fig, cls = money(value["rnpv_share"]), ""
        else:
            fig, cls = "not read yet", " none"
        out += (f'<div class="dq-as"><span class="n">{esc(a.get("name"))}</span>'
                f'<span class="w">{esc(stage)}</span><span class="w">{esc(ahead)}</span>'
                f'<span class="v{cls}">{esc(fig)}</span></div>')
    out += ('<p class="dq-meta">The figure is the book\'s risk-adjusted value for the '
            'acquirer\'s share of the asset.</p>')
    return out


def _compare(deal: dict) -> str:
    paid, book = deal.get("total_musd"), deal.get("book_value_musd")
    out = '<div class="dq-h" role="heading" aria-level="3">The price against the book</div>'
    if _num(paid) and _num(book) and paid > 0:
        top = max(paid, book)
        for label, amount, cls in (("Price", paid, "p"), ("Book's value", book, "k")):
            out += (f'<div class="dq-cmp"><span class="k">{esc(label)}</span>'
                    f'<span class="t"><i class="{cls}" style="width:{amount / top * 100:.1f}%">'
                    f'</i></span><span class="v">{esc(money(amount))}</span></div>')
        words = (f'The book values what it models from this deal at {book / paid:.0%} of '
                 'the price, contingent payments at their most.')
    elif not _num(book):
        why = ("no asset from the deal carries a forecast"
               if not any(a.get("modelled") for a in deal.get("assets") or [])
               else "the company's forecast has not been read since the app started")
        words = f'The book has no value to set against the price: {why}.'
    else:
        words = (f'The book values the modelled assets at {money(book)}. The ledger holds '
                 'no figure for the price.')
    return out + (f'<p class="dq-meta">{esc(words)} A comparison and nothing more: the '
                  'price is not netted from the company\'s value, and the contingent '
                  'payments are not in any forecast.</p>')


def _source(deal: dict) -> str:
    out = ""
    if deal.get("quote"):
        out += f'<blockquote class="dq-quote">{esc(short(deal["quote"], 640))}</blockquote>'
    for p in deal.get("pending") or []:
        out += (f'<p class="dq-meta">Held in the acquirer\'s name while pending, out of '
                f'its value: {esc(p.get("asset"))}, on {esc(p.get("terms"))}.</p>')
    if deal.get("note"):
        out += f'<p class="dq-meta">{esc(deal["note"])}</p>'
    return ('<div class="dq-h" role="heading" aria-level="3">In the filing\'s words</div>' + out) if out else ""


def _where(deal: dict) -> str:
    """Where the deal's figures are said, straight under the sentence that states them.
    It is the page's one link, and the first thing a keyboard reaches: at the foot it
    took the focus as the page opened and the page opened scrolled to it."""
    ref = deal.get("source") or ""
    if deal.get("source_url"):
        label = " ".join(x for x in (deal.get("source_form"), ref) if x) or "the source"
        return (f'<p class="dq-meta dq-src">From <a href="{esc(deal["source_url"])}" '
                f'target="_blank" rel="noopener">{esc(short(label, 90))}</a></p>')
    return f'<p class="dq-meta dq-src">From {esc(ref)}</p>' if ref else ""


def dossier_html(deal: dict | None) -> str:
    """Everything on one deal, in the order a reader asks: what happened, how the money
    divides, what was agreed and what is owed, what came with it, how that sits against
    the book, and where it is said. The dialog's own title is the target's name."""
    if not deal:
        return ""
    return ('<div class="dq">'
            f'<p class="dq-lede">{esc(lede(deal))}</p>' + _where(deal)
            + _payment(deal) + _in_value(deal) + _with_deal(deal) + _steps(deal)
            + f'<div class="dq-cols"><div>{_terms(deal)}</div><div>{_tranches(deal)}</div></div>'
            + _bought(deal) + _compare(deal) + _source(deal) + '</div>')
