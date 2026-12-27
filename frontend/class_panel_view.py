"""The class against one population, drawn: pure builders on ``/indications/{id}/class``'s
answer, the Class view of the Comps tab's indication landscape.

Three blocks under one heading. The class's revenue by year, marketed and pipeline, with
the pipeline's success case beyond its odds hatched, and the outside forecasts beside it,
each against the book's own figure on the same scope. Then the pool: the patients the
class holds on drug each year against the population every member draws on. Then the
members, each with its basis for being in the pool or the reason it is not.

The outside forecasts are a cross-check and never a bound (backend/class_view.py). No
figure here is computed: every number is the API's.
"""

from __future__ import annotations

import html

from components import charts
from components import tokens as TK

NO_DATA = "no free data"
YEARS_SHOWN = (2026, 2030, 2035, 2040)
# The register's price bases, in words.
BASIS_WORDS = {"labelled_year_net": "a labelled year of CMS Part D spend, net of its maker's "
                                    "filed US gross-to-net",
               "per_beneficiary": "CMS Part D spend a beneficiary, halved",
               "self_pay": "the maker's self-pay price"}


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def bn(value_musd, dp: int = 0) -> str:
    """Millions of dollars as billions: '$287bn'."""
    if not _num(value_musd):
        return NO_DATA
    return f"${value_musd / 1e3:,.{dp}f}bn"


def mm(patients, dp: int = 1) -> str:
    return f"{patients / 1e6:,.{dp}f}mm" if _num(patients) else NO_DATA


def pct(value, dp: int = 0) -> str:
    return f"{value * 100:.{dp}f}%" if _num(value) else NO_DATA


def _row(series: list, year: int) -> dict:
    return next((s for s in series if s.get("year") == year), {})


def headline(p: dict) -> str:
    """The class in 2035 in one line: what it comes to, risked and not, and the share of
    the population on drug, against the outside base case."""
    s35 = _row(p.get("series") or [], 2035)
    occ = _row((p.get("pool") or {}).get("by_year") or [], 2035)
    outside = next((o for o in p.get("outside") or [] if o.get("year") == 2035), None)
    parts = [f"The class comes to {bn(s35.get('risked'))} risked and "
             f"{bn(s35.get('unrisked'))} unrisked in 2035"]
    if occ:
        parts.append(f"with {pct(occ.get('share'))} of US adults with obesity on drug that year")
    line = esc(", ".join(parts))
    if outside and _num(outside.get("base")):
        span = (f", range ${outside['low']:,.0f}bn to ${outside['high']:,.0f}bn"
                if _num(outside.get("low")) and _num(outside.get("high")) else "")
        line += (f". {esc(outside['publisher'])} puts the market at "
                 f"${outside['base']:,.0f}bn{esc(span)}, a cross-check that never binds")
    return line


def revenue_svg(p: dict, width: int = 900) -> str:
    series = p.get("series") or []
    if not series:
        return ""
    labels = [str(s["year"]) for s in series]
    marketed = [s.get("marketed") for s in series]
    risked = [s.get("pipeline_risked") for s in series]
    rest = [(s.get("pipeline") or 0.0) - (s.get("pipeline_risked") or 0.0) for s in series]
    outside = {o["year"]: o for o in p.get("outside") or []
               if o.get("base") is not None and "obesity" not in (o.get("note") or "")}
    reference = {"name": "outside base case (never binds)",
                 "values": [(outside[int(lab)]["base"] * 1e3 if int(lab) in outside else None)
                            for lab in labels],
                 "colour": TK.FLAG}
    return charts.stacked_columns(
        labels,
        [{"name": "marketed", "values": marketed, "colour": TK.PHASE_RAMP["approved"]},
         {"name": "pipeline at its odds", "values": risked, "colour": TK.PHASE_RAMP["Phase 3"]},
         {"name": "pipeline success case beyond its odds", "values": rest,
          "colour": TK.PHASE_RAMP["Phase 2"], "hatched": True}],
        width=width, height=280, value_fmt=lambda v: f"{v / 1e3:,.0f}",
        reference=reference if any(v is not None for v in reference["values"]) else None)


def pool_svg(p: dict, width: int = 900) -> str:
    pool = p.get("pool") or {}
    rows = pool.get("by_year") or []
    if not rows or not _num(pool.get("population")):
        return ""
    labels = [str(r["year"]) for r in rows]
    return charts.stacked_columns(
        labels,
        [{"name": "on marketed incretins", "values": [r.get("incumbents") for r in rows],
          "colour": TK.PHASE_RAMP["approved"]},
         {"name": "on the pipeline at its odds", "values": [r.get("pipeline") for r in rows],
          "colour": TK.PHASE_RAMP["Phase 3"]}],
        width=width, height=240, value_fmt=lambda v: f"{v / 1e6:,.0f}",
        reference={"name": "US adults with obesity", "values": [pool["population"]] * len(rows),
                   "colour": TK.MUTED})


def outside_table(p: dict) -> str:
    """Each outside forecast against the book's figure on its own scope: the whole class
    for a diabetes and obesity market, the obesity lines for an obesity one."""
    series = p.get("series") or []
    rows = []
    for o in p.get("outside") or []:
        s = _row(series, o["year"])
        obesity_only = "obesity only" in (o.get("note") or "") or \
            "anti-obesity" in (o.get("scope") or "")
        if s:
            book = (f"{bn(s.get('obesity_risked'))} risked, {bn(s.get('obesity'))} unrisked "
                    f"(obesity lines)" if obesity_only else
                    f"{bn(s.get('risked'))} risked, {bn(s.get('unrisked'))} unrisked")
        else:
            book = "before the panel's first year"
        span = (f" (${o['low']:,.0f}bn to ${o['high']:,.0f}bn)"
                if _num(o.get("low")) and _num(o.get("high")) else "")
        treated = (f"; {pct(o['us_treated_pct'])} of the obese or diabetic US population "
                   f"treated" if _num(o.get("us_treated_pct")) else "")
        rows.append(
            f'<tr><td>{esc(o.get("publisher"))}, {esc(o.get("published"))}</td>'
            f'<td class="num">{o["year"]}</td>'
            f'<td class="num">${o["base"]:,.0f}bn{esc(span)}</td>'
            f'<td class="num">{esc(book)}</td>'
            f'<td>{esc(o.get("scope"))}{esc(treated)}. '
            f'<a href="{esc(o.get("url"))}" target="_blank" rel="noopener">Public summary</a>, '
            f'read {esc(o.get("read_on"))}</td></tr>')
    if not rows:
        return ""
    return ('<table class="cls-table"><thead><tr><th>Outside forecast</th><th>Year</th>'
            '<th>Figure</th><th>The book, same scope</th><th>Scope and source</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def _cell(value) -> str:
    """A member's revenue in a year: blank before it sells, the figure after."""
    if _num(value) and value == 0:
        return ""
    return bn(value, 1)


def members_table(p: dict) -> str:
    rows = []
    for m in p.get("members") or []:
        rev = m.get("revenue") or {}
        if m.get("kind") == "marketed":
            if m.get("in_pool"):
                words = BASIS_WORDS.get(m.get("price_basis"), m.get("price_basis"))
                share = m.get("pool_share")
                counted = (f", counting {pct(share, 1)} of its patients, those with obesity"
                           if _num(share) and share < 1 else "")
                basis = (f"in the pool at ${m['price']:,.0f} a patient-year, {esc(words)}"
                         f"{esc(counted)}: {esc(m.get('price_source'))}")
            else:
                basis = f"out of the pool: {esc(m.get('price_source') or m.get('missing'))}"
        else:
            kept = [c.get("kept") for c in m.get("claims") or [] if _num(c.get("kept"))]
            basis = (f"pipeline claimant, keeps {pct(min(kept))} of its forecast once the pool "
                     f"is counted once" if kept else "pipeline claimant")
            if m.get("missing"):
                basis = esc(m["missing"])
        # The API's JSON carries the years as strings; a direct build carries them as ints.
        cells = "".join(f'<td class="num">{_cell(rev.get(y, rev.get(str(y))))}</td>'
                        for y in YEARS_SHOWN)
        odds = (f'{m["pos"]:.0%}' if _num(m.get("pos")) and m.get("kind") != "marketed"
                else "")
        rows.append(f'<tr><td>{esc(m.get("ticker"))}</td><td>{esc(m.get("name"))}</td>'
                    f'<td>{esc(m.get("label"))}</td><td class="num">{odds}</td>{cells}'
                    f'<td class="basis">{basis}</td></tr>')
    for e in p.get("excluded") or []:
        rows.append(f'<tr class="muted"><td>{esc(e.get("ticker"))}</td><td>{esc(e.get("name"))}</td>'
                    f'<td>{esc(e.get("label"))}</td><td></td>'
                    + "".join('<td class="num"></td>' for _ in YEARS_SHOWN)
                    + f'<td class="basis">not in the class: '
                      f'{esc(e.get("price_source") or e.get("missing"))}</td></tr>')
    head = "".join(f'<th>{y}</th>' for y in YEARS_SHOWN)
    return ('<table class="cls-table cls-members"><thead><tr><th></th><th>Asset</th>'
            f'<th>Sold on</th><th>Odds</th>{head}<th>In the pool</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def panel_html(p: dict | None) -> str:
    """The whole block, or a line saying why there is none."""
    if not p or not p.get("series"):
        return ('<div class="cls"><h3>Obesity and incretins against one population</h3>'
                f'<p class="muted">{NO_DATA}: the class panel did not load.</p></div>')
    pool = p.get("pool") or {}
    rule = ("Patients on drug leave the population at its own exit rate, as the untreated do"
            if pool.get("conserved") else "The population is not conserved in this pool")
    short = (f"The pool ran short in {pool.get('rationed_years')} years, and every claimant "
             f"was cut by the same factor" if pool.get("rationed_years")
             else "The pool never runs short, so no claimant is rationed; the bound works by "
                  "drawing down the untreated pool the pipeline starts from")
    return (
        '<div class="cls">'
        '<h3>Obesity and incretins against one population</h3>'
        f'<p class="cls-lead">{headline(p)}.</p>'
        f'<div class="cls-fig">{revenue_svg(p)}</div>'
        '<p class="muted">Revenue in $bn a year, every member\'s whole forecast at the book\'s '
        'rate. The outside forecasts are drawn beside the total and never bound it: used as '
        'the bound they would make every member\'s revenue a broker\'s figure.</p>'
        f'{outside_table(p)}'
        f'<div class="cls-fig">{pool_svg(p)}</div>'
        f'<p class="muted">Patients in millions on drug each year, against the '
        f'{mm(pool.get("population"))} US adults with obesity every member draws on. A marketed '
        f'product\'s patients are its US revenue over a labelled year of its price net of its '
        f'maker\'s filed US gross-to-net (data/pool_incumbents.csv); a diabetes brand counts only '
        f'its patients with obesity, 58% of diagnosed diabetics (CDC). {esc(rule)}. '
        f'{esc(short)}.</p>'
        f'{members_table(p)}'
        f'<p class="muted">{esc(p.get("basis"))}.</p>'
        '</div>')


CSS = """
.cls { margin: 28px 0 8px; }
.cls h3 { font-size: 15px; margin: 0 0 6px; }
.cls .cls-lead { font-size: 13px; margin: 0 0 10px; }
.cls .muted, .cls tr.muted td { color: var(--muted); font-size: 11.5px; }
.cls .cls-fig { margin: 6px 0; }
.cls .cls-table { border-collapse: collapse; width: 100%; font-size: 11.5px; margin: 8px 0 14px; }
.cls .cls-table th, .cls .cls-table td { border-bottom: 1px solid var(--rule); padding: 4px 6px;
  text-align: left; vertical-align: top; }
.cls .cls-table td.num { text-align: right; white-space: nowrap; }
.cls .cls-members td.basis { color: var(--muted); max-width: 520px; }
"""
