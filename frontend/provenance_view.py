"""What sets a value's revenue level, as a page shows it (roadmap R5, backend/provenance.py).

Pure builders over the fair-value payload's ``provenance`` block and an asset forecast's
``provenance`` parts, so the company card and the Forecast tab say the same thing in the
same words. A class is named in words, never by its letter alone.
"""

from __future__ import annotations

import html

ORDER = ("A", "B", "C", "D", "E")


def _e(text) -> str:
    return html.escape(str(text if text is not None else ""))


def _pct(value) -> str:
    return f"{value:.0%}" if isinstance(value, (int, float)) else "n/a"


def strip_html(prov: dict | None, money=None) -> str:
    """One line under the fair value range: the share of the parts' value each class sets,
    then, where the value rests on the street's own figures, why it is not rated and which
    parts carry most of it. Empty where the payload has no provenance."""
    if not prov or not prov.get("classes"):
        return ""
    money = money or (lambda v: f"{v:,.2f}")
    classes = prov["classes"]
    shares = " · ".join(f"{_e(classes[c]['words'])} {_pct(classes[c].get('share'))}"
                        for c in ORDER if c in classes)
    c_share = prov.get("c_share")
    size = ("" if c_share is None else
            f" Revenue set by brokers', aggregators' or the consensus's figures carries "
            f"{_pct(c_share)} of the size of equity.")
    lead = (f'<div class="byline">What sets the revenue the parts are valued on: {shares}.'
            f'{_e(size)}</div>')
    if not prov.get("gated"):
        return lead
    parts = []
    for p in prov.get("c_parts") or []:
        name = p.get("name") or ""
        part = p.get("part")
        label = name if part in (None, "", "base") else f"{name}, {part}"
        value = p.get("per_share")
        parts.append(f"{_e(label)} {_e(money(value)) if value is not None else ''}".strip())
    gate = prov.get("words") or ""
    return (lead + f'<div class="byline">Not rated, and no comparison with the street: '
            f'{_e(gate)}.' + (f' Largest such parts, a share: {"; ".join(parts)}.'
                              if parts else "") + "</div>")


def parts_html(parts: list | None, rule: dict | None = None) -> str:
    """The parts of one product's revenue with what sets each one's level, and the ceiling
    rule's reading of a marketed line. Empty where there are none."""
    if not parts:
        return ""
    rows = "".join(
        f'<tr><td class="rs-k">{_e("approved business" if p.get("part") == "base" else p.get("part"))}</td>'
        f'<td class="rs-v">{_e(_pct(p.get("weight")))}</td>'
        f'<td class="rs-k">{_e(p.get("words"))}</td>'
        f'<td class="rs-k">{_e(p.get("why") or "")}</td></tr>'
        for p in parts)
    table = ('<table class="rs"><thead><tr><th>part</th><th>of value</th>'
             '<th>what sets its level</th><th>read from</th></tr></thead>'
             f'<tbody>{rows}</tbody></table>')
    note = ""
    if rule and rule.get("status") == "held":
        note = (f'<div class="byline">{_e(rule.get("note") or "")}.</div>')
    elif rule and rule.get("run_rate_note"):
        note = f'<div class="byline">Ceiling rule: {_e(rule["run_rate_note"])}.</div>'
    return ('<div class="byline">What sets each part of the revenue (roadmap R5): '
            'bottom-up, company guidance, broker or consensus, extrapolation or a '
            'proxy.</div>' + table + note)
