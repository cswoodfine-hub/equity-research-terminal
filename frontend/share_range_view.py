"""How far the share is likely to move on a readout, drawn.

The Catalysts tab's other figures are the change in our own value a share when a readout
moves the odds. This is a different thing and is kept apart from them: the range the share
itself is likely to move in over the two sessions after a pass, and after a miss, from past
results at similar companies (backend/readout_moves.py).

Pure functions of the ``ranges`` block of ``GET /companies/{t}/catalysts/view``. A company
with no range prints why; nothing is estimated here.
"""

from __future__ import annotations

import catalysts_view as CV
from catalysts_view import MINUS, NO_DATA, esc, dmy

REVISION = 1

BAR_W, BAR_H, ROW_H = 230, 8, 18
OUTCOMES = (("pass", "up", "If it passes"), ("miss", "dn", "If it misses"))


def move(v) -> str:
    """"+61%", "−19%", "+3.6%": a tenth of a point under 10%, none above."""
    v = CV._num(v)
    if v is None:
        return NO_DATA
    size = abs(v) * 100
    text = f"{size:.1f}" if size < 9.95 else f"{size:.0f}"
    if float(text) == 0:
        return "0%"
    return ("+" if v > 0 else MINUS) + text + "%"


# How big an event is, by how far it usually moves the share, whichever way it goes: the
# least move at each size. One rule for every page that ranks a readout by its size.
SIZES = ((.25, "Huge"), (.10, "Big"), (.04, "Medium"), (.015, "Small"), (0.0, "Minor"))


def event_size(shares=None, ours=None) -> dict | None:
    """The size of a readout or a decision: {"step": 1 to 5, "word", "move", "by"}.

    ``shares`` is the share's usual move on a result like it (the ranges' ``typical``) and
    ``ours`` the move in our own value on this one, as a share of the price: its two sides
    weighed by their odds. The larger sets the size, because the record knows the company and
    the phase but not the drug. ``by`` says which it was. None where neither is on file."""
    held = [(v, by) for v, by in ((shares, "shares"), (ours, "ours")) if CV._num(v) is not None]
    if not held:
        return None
    move_, by = max(held, key=lambda x: x[0])
    n = next(i for i, (least, _) in enumerate(SIZES) if move_ >= least)
    return {"step": len(SIZES) - n, "word": SIZES[n][1], "move": round(move_, 4), "by": by}


def span_words(r) -> str:
    return f'{move(r["low"])} to {move(r["high"])}' if r else NO_DATA


def _groups(rng) -> list:
    """[(the phases in words, their ranges)] for the results ahead, two phases that print
    the same range as one: over $25bn the phase does not move it."""
    out = []
    for phase in (rng or {}).get("ahead") or []:
        got = (rng.get("by_phase") or {}).get(str(phase))
        if not got:
            continue
        said = tuple(span_words(got.get(o)) for o, _, _ in OUTCOMES)
        if out and out[-1][2] == said:
            out[-1] = (f"Phase {phase} or {out[-1][0][6:]}", out[-1][1], said)
        else:
            out.append((f"Phase {phase}", got, said))
    return [(words, got) for words, got, _ in out]


def _scale(ranges) -> tuple:
    """(k, zero) placing a move on a bar ``BAR_W`` wide that holds every range given."""
    ends = [r[k] for got in ranges for o, _, _ in OUTCOMES if (r := got.get(o))
            for k in ("low", "high")]
    low, high = min(ends + [0.0]), max(ends + [0.0])
    k = (BAR_W - 4) / ((high - low) or 1.0)
    return k, 2 - low * k


def _bar(r, tone, k, x0) -> str:
    y = (ROW_H - BAR_H) / 2
    a, b, m = (x0 + r[p] * k for p in ("low", "high", "mid"))
    return (f'<svg class="sr-bar" viewBox="0 0 {BAR_W} {ROW_H}" width="{BAR_W}" height="{ROW_H}" '
            f'role="img" aria-label="{esc(span_words(r))}, middle {esc(move(r["mid"]))}">'
            f'<line class="z" x1="{x0:.1f}" x2="{x0:.1f}" y1="0" y2="{ROW_H}"/>'
            f'<rect class="{tone}" x="{a:.1f}" y="{y:.1f}" width="{max(b - a, 1):.1f}" height="{BAR_H}"/>'
            f'<line class="md" x1="{m:.1f}" x2="{m:.1f}" y1="{y - 2:.1f}" y2="{y + BAR_H + 2:.1f}"/></svg>')


def options_words(rng) -> str:
    """What the options price over the company's next event, in one sentence, or nothing."""
    o = (rng or {}).get("options")
    if not o:
        return ""
    day = dmy(str(o.get("quoted_at") or o.get("as_of"))[:10])
    if o.get("event_move") is None:
        return ""
    if o["event_move"] < .0005:
        said = f"no more than the share's ordinary days to {dmy(o['expiry'])}"
    else:
        size = move(o["event_move"]).lstrip("+")
        said = f"{size} either way by {dmy(o['expiry'])}, beyond the share's ordinary days"
    named = f" It covers everything due by then, and was read for: {o['title']}." if o.get("title") else ""
    return f"Options price {said} (quoted {day}).{named}"


def tested_words(rng) -> str:
    """How the method has done on results it had not seen, at the company's own size."""
    record = (rng or {}).get("record") or {}
    t = record.get("tested")
    if not t:
        return ""
    return (f'{t["inside"] * 100:.0f}% of {t["results"]} past results fell inside when tested, '
            f'against a target of 80%.')


def panel_html(rng) -> str:
    """The panel beside the tab's opening sentence: a bar a phase and outcome, on one scale."""
    if not rng:
        return ""
    head = ('<div class="sr-h"><span class="h">Likely share move on a result</span>'
            '<a class="sr-lk" data-more="rng" title="The past results behind these ranges, and '
            'how they have tested">how this is made</a></div>')
    groups = _groups(rng)
    if not groups:
        why = rng.get("why") or NO_DATA
        return f'<div class="sr">{head}<div class="sr-no">No range: {esc(why)}.</div></div>'
    k, x0 = _scale([got for _, got in groups])
    rows = []
    for words, got in groups:
        for o, tone, label in OUTCOMES:
            r = got.get(o)
            if not r:
                continue
            tip = (f'{label.replace("it", "a " + words + " study", 1)}: the share is '
                   f'likely to move between {move(r["low"])} and {move(r["high"])}, middle '
                   f'{move(r["mid"])}, over two sessions against its sector. From {r["n"]} results '
                   f'at {r["companies"]} companies.')
            lead = f"{words} {'passes' if o == 'pass' else 'misses'}"
            rows.append(f'<div class="sr-r" title="{esc(tip)}"><span class="l">{esc(lead)}</span>'
                        f'{_bar(r, tone, k, x0)}<span class="v m">{esc(span_words(r))}</span></div>')
    return (f'<div class="sr">{head}{"".join(rows)}<div class="sr-c">{esc(tested_words(rng))} '
            f'The tick is the middle one.</div></div>')


def phase_line_html(rng, phase, event_id=None) -> str:
    """One line for a readout's card: the two ranges at its phase, or why there is none.
    With ``event_id``, nothing for an event the ranges leave out, such as an extension or a
    safety study, which passes or misses nothing."""
    if not rng:
        return ""
    if event_id is not None and str(event_id) not in {
            str(e.get("catalyst_id")) for e in rng.get("events") or []}:
        return ""
    if phase not in (2, 3):
        said = "the ranges cover Phase 2 and 3 results only"
        return f'<div class="sr-ln"><span class="k">The share itself</span><span>{said}</span></div>'
    got = (rng.get("by_phase") or {}).get(str(phase))
    if not got:
        return (f'<div class="sr-ln"><span class="k">The share itself</span>'
                f'<span>No range: {esc(rng.get("why") or NO_DATA)}</span></div>')
    parts = [f'<span><b class="m {"up-t" if o == "pass" else "dn-t"}">{esc(span_words(got.get(o)))}</b> '
             f'{label.lower()}</span>' for o, _, label in OUTCOMES]
    return (f'<div class="sr-ln" title="Over two sessions against its sector, from past results at '
            f'similar companies. {esc(tested_words(rng))}"><span class="k">Likely share move, Phase '
            f'{phase}</span>{"".join(parts)}</div>')


def _money(musd) -> str:
    v = CV._num(musd)
    if v is None:
        return NO_DATA
    return f"${v / 1000:,.1f}bn" if v >= 1000 else f"${v:,.0f}mm"


def _like_html(got, o, label) -> str:
    r = got.get(o)
    if not r:
        return ""
    rows = "".join(
        f'<tr><td>{esc(x["ticker"])}</td><td class="m">{dmy(x["announced"])}</td>'
        f'<td>Ph{x["phase"]}</td><td class="m r">{_money(x["market_cap_musd"])}</td>'
        f'<td class="m r {"up-t" if x["net_move"] > 0 else "dn-t"}">{move(x["net_move"])}</td>'
        f'<td><a href="{esc(x["source_url"])}" target="_blank" rel="noopener">source ›</a></td></tr>'
        for x in (got.get("like") or {}).get(o) or [])
    return (f'<div><div class="cx-dh2">{esc(label)}: {esc(span_words(r))}, middle '
            f'{esc(move(r["mid"]))}</div><div class="cx-p mut">From {r["n"]} past results at '
            f'{r["companies"]} companies. The most similar:</div><table class="sr-t"><tr><th>Company'
            f'</th><th>Announced</th><th>Phase</th><th class="r">Market cap</th>'
            f'<th class="r">Share move</th><th></th></tr>{rows}</table></div>')


def dialog_html(rng) -> str:
    """The ranges in full: the past results most like this company, what sets the width, how
    the method has tested, and what the options price."""
    if not rng:
        return f'<div class="cx cx-dlg md"><div class="cx-empty">{NO_DATA}</div></div>'
    record, inputs = rng.get("record") or {}, rng.get("inputs") or {}
    tested = record.get("tested") or {}
    size = ("at every size of company" if record.get("large") is None else
            "at companies of $25bn and over" if record["large"] else "at companies under $25bn")
    said = []
    if tested:
        said.append(f'On {tested["results"]} results {size} since {record["tested_from"]}, each '
                    f'predicted only from the years before it, {tested["inside"] * 100:.0f}% fell '
                    f'inside, against a target of 80%. The middle of the range was off by '
                    f'{tested["miss_by"] * 100:.1f} points on average, so read the range and not '
                    f'its middle.')
    said.append("A range is the share's move over the two sessions from the last close before the "
                "announcement, less its sector fund's. It is not a valuation, and no value in the "
                "model uses it.")
    if inputs.get("why"):
        said.insert(0, f"No range: {inputs['why']}.")
    facts = [CV._kv("Market cap", _money(inputs.get("market_cap_musd"))),
             CV._kv("Volatility, 21 days",
                    f'{inputs["vol_21d"] * 100:.0f}% a year' if inputs.get("vol_21d") else NO_DATA),
             CV._kv("Drugs in Ph2, Ph3", str(inputs["drugs_in_trials"])
                    if inputs.get("drugs_in_trials") is not None else NO_DATA),
             CV._kv("Sales to cap", f'{inputs["sales_to_cap"] * 100:.0f}%'
                    if inputs.get("sales_to_cap") is not None else NO_DATA)]
    blocks = []
    ahead = rng.get("ahead") or [3]
    for words, got in _groups({**rng, "ahead": ahead}):
        blocks.append(f'<div class="sr-ph">{esc(words)} result</div><div class="gd-2">'
                      + "".join(_like_html(got, o, label) for o, _, label in OUTCOMES) + '</div>')
    opts = options_words(rng)
    foot = (f'<div class="gd-2"><div><div class="cx-dh2">How well it works</div>'
            f'{"".join(f"""<div class="cx-p">{esc(x)}</div>""" for x in said)}</div>'
            f'<div><div class="cx-dh2">What sets the width</div>{"".join(facts)}'
            + (f'<div class="cx-dh2">What the options say</div><div class="cx-p">{esc(opts)}</div>'
               if opts else "") + '</div></div>')
    return f'<div class="cx cx-dlg md sr-d">{"".join(blocks)}{foot}</div>'
