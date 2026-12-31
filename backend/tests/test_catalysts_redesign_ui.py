"""The redesigned Catalysts tab (frontend/catalysts_readouts.py, the dated readout list;
catalysts_view.py, the shared builders and the gate's full detail; catalysts_page.py, the
catnav component and the switch in streamlit_app.py).

Four layers.

The builders are pure functions of the payload of ``GET /companies/{t}/catalysts/view``,
saved from the 2026-10-06 book as ``fixtures/catalysts/view_AZN.json``. They are run on it
and on copies with figures taken away: every block draws, a missing figure prints "no free
data" or is left off, and nothing missing is drawn as a zero. A company with no priced
stake still gets a page.

The house style of every string a reader sees. Registry titles are quoted verbatim in
hovers only, so <title> elements and title= attributes are left out of the check.

The switch: read out of the Streamlit script by name (it runs the whole app on import), so
every company provably takes the redesign, and today's tab, called as before, still draws
where the redesign's read fails.

Then the page itself in AppTest on the saved payload with the read replaced and the click
component stood in for by a reader's click, the gate dialog's facts drawn by the Forecast
tab's own builders (taken out of the script by name), and the app against an API, skipped
when none is up, like the other tab tests.
"""

from __future__ import annotations

import ast
import copy
import datetime as dt
import html
import json
import math
import os
import pathlib
import re
import sys
import types
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
APP = FRONTEND / "streamlit_app.py"
BUILDERS = FRONTEND / "catalysts_view.py"
CSS = FRONTEND / "assets" / "catalysts.css"
FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "catalysts" / "view_AZN.json"

if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import catalysts_view as CV  # noqa: E402

BASE = os.getenv("ER_API_BASE", "http://localhost:8000")
BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")
EM_DASH = "—"
HEX = re.compile(r"#[0-9A-Fa-f]{3,8}\b")


@pytest.fixture(scope="module")
def payload():
    return json.loads(FIXTURE.read_text())


def _blocks(p, gid=None):
    """Every block the page draws, by name, with ``gid`` the selected gate."""
    gid = CV.selected_gate(p, gid)
    return {"header": CV.header_html(p), "frame": CV.frame_html(p, gid),
            "card": CV.card_html(p, gid), "next": CV.next_html(p), "risks": CV.risks_html(p),
            "unpriced": CV.unpriced_html(p), "dialog": CV.dialog_html(p, gid),
            "notes": CV.notes_text(p), "legend": CV.timeline_legend()}


def _visible(markup: str) -> str:
    """What a reader sees without hovering: hovers (registry titles, verbatim) and tags
    gone."""
    markup = re.sub(r"<title>.*?</title>", " ", markup, flags=re.S)
    markup = re.sub(r'\stitle="[^"]*"', " ", markup)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _house_style(text: str) -> None:
    assert EM_DASH not in text, text[:200]
    low = text.lower()
    for word in BANNED:
        assert not re.search(rf"\b{word}", low), (word, text[:200])


def _stripped(p):
    """The payload with the figures a source can fail to give taken away."""
    q = copy.deepcopy(p)
    q["close"] = None
    for g in q["gates"]:
        g["success"] = g["swing"] = None
        g["development"] = None
        g["launch"] = {}
        g["trial"] = None
        g["held"] = None
        g["held_studies"] = g["open_studies"] = []
        g["move"] = None
        g["model"] = {}
    for c in q["cliffs"]:
        c["model_per_share"] = c["share_of_revenue"] = None
    for e in q["events"]:
        e["trial"] = None
        e["line_value"] = None
    q["crowding"] = None
    return q


def _no_stakes(p):
    """A company with no priced next gate: every event unpriced, no gate served."""
    q = copy.deepcopy(p)
    q["gates"] = []
    for e in q["events"]:
        e["priced"], e["per_share"], e["gate_asset"] = False, None, None
        e["reason"] = e.get("reason") or "no_gate"
    q["slips"] = [dict(s, gate_asset=None, gate_swing=None) for s in q["slips"]]
    return q


def _empty(p):
    q = {k: ([] if isinstance(v, list) else {} if isinstance(v, dict) else v)
         for k, v in p.items()}
    q["close"] = None
    return q


# ------------------------------------------------------------------------ the builders
def _imports(path) -> set:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(), feature_version=(3, 9))):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add((node.module or "").split(".")[0])
    return names


def test_the_builders_module_touches_no_streamlit_network_or_clock():
    tree = ast.parse(BUILDERS.read_text(), feature_version=(3, 9))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add((node.module or "").split(".")[0])
    # odds_text is the pages' pure formatter for a probability (R7), held to the same rule.
    assert names <= {"__future__", "datetime", "html", "math", "re", "odds_text"}, names
    assert _imports(FRONTEND / "odds_text.py") <= {"__future__", "math", "decimal"}
    source = BUILDERS.read_text()
    for call in ("date.today(", "datetime.now(", "time.time(", "open("):
        assert call not in source, call


def test_builders_are_pure_and_repeatable(payload):
    before = copy.deepcopy(payload)
    a, b = _blocks(payload), _blocks(payload)
    assert a == b and payload == before


def test_markdown_safe(payload):
    """No blank line inside a block (markdown would end the HTML there)."""
    for name, markup in _blocks(payload).items():
        assert "\n\n" not in markup, name


@pytest.mark.parametrize("variant", ["fixture", "stripped", "no_stakes", "empty"])
def test_house_style_of_every_visible_string(payload, variant):
    p = {"fixture": payload, "stripped": _stripped(payload),
         "no_stakes": _no_stakes(payload), "empty": _empty(payload)}[variant]
    gids = [g["asset_id"] for g in p.get("gates") or []] or [None]
    for gid in gids:
        for name, markup in _blocks(p, gid).items():
            text = _visible(markup)
            _house_style(text)
            assert "None" not in re.findall(r"\bNone\b", text), (variant, name)
            assert "nan" not in re.findall(r"\bnan\b", text), (variant, name)


def test_section_labels_are_sentence_case(payload):
    markup = "".join(_blocks(payload).values())
    labels = re.findall(r'class="sec-label">([^<]+)<', markup)
    assert {"Next 24 months, by therapy area", "What can move the share", "Next up",
            "Risk register"} <= set(labels), labels
    for label in labels:
        assert label[0].isupper() or label[0].isdigit(), label
        for word in label.split()[1:]:
            assert not word[:1].isupper() or word in ("AZN",), label


def test_the_lead_reads_its_gates(payload):
    t = CV.totals(payload)
    swing = sum(g["success"] - g["failure"] for g in payload["gates"])
    assert t["swing"] == pytest.approx(swing)
    assert t["n"] == len(payload["gates"])
    lead = _visible(CV.lead_sentence(payload))
    assert CV.usd(t["swing"]) in lead and CV.usd(t["swing12"]) in lead
    top = sorted(payload["gates"], key=lambda g: -(g["success"] - g["failure"]))[:2]
    pair = sum(g["success"] - g["failure"] for g in top)
    assert CV.usd(pair) in lead


def test_the_header_figures_are_the_sums_of_the_gates(payload):
    head = _visible(CV.header_html(payload))
    now = sum(g["now"] for g in payload["gates"])
    success = sum(g["success"] for g in payload["gates"])
    costs = [((g.get("development") or {}).get("gate") or {}).get("cost_per_share")
             for g in payload["gates"] if (g.get("development") or {}).get("ok")]
    assert CV.usd(now) in head and CV.usd(success) in head
    assert CV.usd(sum(c for c in costs if c is not None)) in head
    assert f"{sum(1 for c in costs if c is not None)} of {len(payload['gates'])} costed" in head


def test_null_is_never_drawn_as_zero(payload):
    p = _stripped(payload)
    blocks = _blocks(p)
    for name in ("header", "frame", "card", "dialog"):
        assert CV.NO_DATA in _visible(blocks[name]), name
    # No gate with no pass leg draws a pass bar, and none prints a zero for it.
    rng = CV.range_svg(p, "near")
    assert 'class="seg-up"' not in rng and 'class="seg-dn"' not in rng
    assert "$0.00" not in _visible(blocks["card"])
    head = _visible(blocks["header"])
    assert "of price" not in head and "against the" not in head
    # Exclusivity losses with no model value hang no bar.
    tl = CV.timeline_svg(p)
    assert not re.search(r'class="(sm|bio|unk)[^"]*"[^>]*height="0\.0"', tl)


def test_a_nil_leg_reads_nil(payload):
    gid = CV.default_gate(payload)
    r = next(g for g in CV.gate_rows(payload) if g["asset_id"] == gid)
    assert r["failure"] == 0.0
    fork = _visible(CV.fork_svg(r))
    assert "nil" in fork and "$0.00" not in fork
    assert "$0.00" not in _visible(CV.dialog_html(payload, gid))


def test_the_odds_chain_multiplies_every_step_from_the_gate(payload):
    """The dialog's chance chain read only "Phase 3 to NDA/BLA" out of a Phase 2 gate's
    basis and multiplied it by the PoS after a pass, printing 39.8% for AZD6793 against a
    PoS of 13.5%. Every step is printed now and the product is of the rates printed."""
    rows = {r["name"]: r for r in CV.gate_rows(payload)}
    p2 = rows["AZD6793"]
    assert [w for w, _r in CV.odds_steps(p2["basis"])] == [
        "pass Phase 2", "pass Phase 3", "filing to approval"]
    chain = _visible(CV._odds_chain(p2))
    assert chain.startswith("21.9% pass Phase 2 × 64.5% pass Phase 3 × 95.6% filing to "
                            "approval = 13.5% published"), chain
    for r in rows.values():
        steps = CV.odds_steps(r["basis"])
        text = _visible(CV._odds_chain(r))
        if len(steps) < 2:
            assert "=" not in text
            continue
        printed = [float(x) / 100 for x in re.findall(r"([\d.]+)% (?:pass|filing)", text)]
        product = float(re.search(r"= ([\d.]+)% published", text).group(1)) / 100
        assert abs(math.prod(round(x, 3) for x in printed) - product) < 0.0006, r["name"]
        if (r.get("evidence") or {}).get("p_gate") == "published":
            assert abs(product - r["pos_now"]) < 0.002, r["name"]


def test_the_standard_review_is_printed_with_its_own_study(payload):
    """The launch floor's standard review belongs to the study the floor governs from.
    Rilvegostomig's gate reads out Jan 2030 but its floor dates from an earlier Phase 3, so
    the card printed "earliest Sep 2030 · standard Jan 2030", a standard decision before
    the earliest one. It is now printed with the floor's own study, in the dialog."""
    rows = {r["name"]: r for r in CV.gate_rows(payload)}
    r = rows["Rilvegostomig"]
    assert r["launch"]["gate"]["same_as_governing"] is False
    ap = CV.approval_dates(r)
    assert ap["earliest"] == r["launch"]["gate"]["decision_date"] and ap["standard"] is None
    assert ap["floor"] == r["launch"]["decision_date"]
    assert ap["floor_standard"] == r["launch"]["standard"]["decision_date"]
    strip = _visible(CV.dates_svg(r, CV._today(payload)))
    assert "earliest Sep 2030" in strip and "standard" not in strip
    dialog = _visible(CV.dialog_html(payload, r["asset_id"]))
    assert "Standard review" not in dialog
    assert ("Asset's floor 3 Sep 2029 from NCT06109779, the earliest basis on file · "
            "standard review 3 Jan 2030") in dialog
    # where the gate is the floor's own study, the standard sits beside the earliest
    e = rows["Elecoglipron"]
    assert e["launch"]["gate"]["same_as_governing"] is True
    assert "earliest Dec 2028 · standard Apr 2029" in _visible(CV.dates_svg(e, CV._today(payload)))
    for row in rows.values():
        ap = CV.approval_dates(row)
        if ap["earliest"] and ap["standard"]:
            assert ap["standard"] > ap["earliest"], row["name"]


def test_a_colour_means_one_thing_across_the_tab(payload):
    """Orange and purple are small molecule and biologic on the timeline's exclusivity lane;
    the risk register drew every LOE bar orange and the crowding leader purple, and the
    unpriced reasons in the phase colours. Bars now stack by modality, the leader and the
    reasons are neutral, and only the FDA reason keeps the FDA colour."""
    loe = CV.loe_svg(payload)
    by = payload["loe_by_year"]
    for year, v in by.items():
        if CV._today(payload).year <= int(year) < CV._today(payload).year + 15:
            want = [CV._modality_class(q[2]) for q in v["products"] if q[1] > 0]
            got = re.findall(r'class="(sm|bio|unk)(?: dim| past)?"',
                             loe[loe.index(f"<title>{year}:"):].split("</g>")[0])
            assert got == want, year
    css = CSS.read_text()
    reasons = dict(re.findall(r"\.cx \.(u\d) \{ background: ([^;]+);", css))
    assert reasons["u3"] == "var(--phase-filed)"
    assert not any("phase" in v for k, v in reasons.items() if k != "u3")
    assert "purple-book" not in re.search(r"\.cr \.cr-lead \{[^}]*\}", css).group(0)
    assert "purple-book" not in re.search(r"\.cx-risk\.k-pool \{[^}]*\}", css).group(0)


def test_an_open_risk_card_says_each_row_once(payload):
    """The slips card listed every slip twice, in its chart and again as rows, and the
    loss of exclusivity card one product a row: both bodies ran past their 262 px and
    scrolled inside the rail. The chart names the slips it draws (rows only for any past
    them) and the wall's products sit two to a row."""
    cards = {c[0]: c for c in CV.risk_cards(payload)}
    slips = payload["slips"]
    assert len(slips) <= CV.SLIPS_DRAWN
    _k, _kick, _fig, _sub, vis, body = cards["slip"]
    assert vis.count('class="sl-n') == len(slips)
    assert 'class="cx-rr' not in body
    many = dict(payload, slips=slips * 2)
    body = {c[0]: c for c in CV.risk_cards(many)}["slip"][5]
    assert body.count('class="cx-rr') == len(slips) * 2 - CV.SLIPS_DRAWN
    _k, _kick, _fig, _sub, vis, body = cards["loe"]
    assert '<div class="cx-rr2">' in body and body.count('class="cx-rr yr"') >= 4


def test_next_up_names_the_year_where_it_turns(payload):
    """Next up prints day and month; 31 Dec followed by 4 Jan read as one year. A rule names
    the year where the list crosses into the next."""
    rows = CV.next_rows(payload)
    years = sorted({CV._d(e["date"]).year for e in rows} - {CV._today(payload).year})
    shown = re.findall(r'<div class="cx-ny m">(\d{4})</div>', CV.next_html(payload))
    assert [int(y) for y in shown] == years and years


def test_the_dialog_prints_the_clock_once_and_its_link_under_evidence(payload):
    """The dialog ran to 892 px for Elecoglipron, past a 900 px screen from its 44 px top;
    the clock source printed the letter's address in full above the same link under
    Evidence. The citation alone is printed; the link stays under Evidence."""
    gid = CV.default_gate(payload)
    d = CV.dialog_html(payload, gid)
    text = _visible(d)
    assert "PDUFA VII commitment letter FY2023-2027, pages 4 and 9" in text
    assert "https://" not in text
    assert 'href="https://www.fda.gov/media/151712/download"' in d


def test_a_company_with_no_priced_stakes_still_draws(payload):
    for p in (_no_stakes(payload), _empty(payload)):
        blocks = _blocks(p)
        assert "No pipeline line of" in _visible(blocks["header"])
        assert "no gate to select" in _visible(blocks["card"])
        assert "This gate is not on the book" in _visible(blocks["dialog"])
        assert "data-gate" not in blocks["frame"]
        assert CV.selected_gate(p, 123) is None
    events = _visible(CV.frame_html(_no_stakes(payload)))
    assert "Next 24 months, by therapy area" in events and "No pipeline line" in events


def test_every_gate_is_a_click_target_on_both_charts(payload):
    frame = CV.frame_html(payload, CV.default_gate(payload))
    rng = frame[frame.index('class="cx-rg-wrap"'):]
    tl = frame[:frame.index('class="cx-rg-wrap"')]
    ids = {str(g["asset_id"]) for g in payload["gates"]}
    near = {r["asset_id"] for r in CV.gate_rows(payload) if r["view"] == "near"}
    assert len(near) <= CV.VIEW_ROWS          # every near gate is drawn, none folded
    assert set(re.findall(r'class="gl-row[^"]*" data-gate="(\d+)"', rng)) == ids
    dated = {str(r["asset_id"]) for r in CV.gate_rows(payload) if r["d"] or r["fl"]}
    assert dated <= set(re.findall(r'data-gate="(\d+)"', tl))


_LABEL_SIZE = {"lbl": (10, False, True), "lvm": (9, True, False), "sl": (9, True, True),
               "lm": (9, False, False)}


def _gate_marks_under_names(svg: str) -> list:
    """Gate marks drawn before the names (so under them) whose circle reaches into a
    name's box, the box worked out as place_label works it out."""
    boxes = []
    for m in re.finditer(r'<text class="(lbl|lvm|sl|lm)" x="([\d.]+)" y="([\d.]+)" '
                         r'text-anchor="(\w+)">([^<]*)</text>', svg):
        size, mono, bold = _LABEL_SIZE[m.group(1)]
        w = CV._tw(html.unescape(m.group(5)), size, mono, bold)
        x, y = float(m.group(2)), float(m.group(3))
        x0 = {"start": x, "end": x - w, "middle": x - w / 2}[m.group(4)]
        boxes.append((x0, y - 8.2, x0 + w, y + 2.3, m.start()))
    out = []
    for m in re.finditer(r'<a data-gate="(\d+)"><title>[^<]*</title><circle class="(pf|due)[^"]*" '
                         r'cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', svg):
        x, y, r = float(m.group(3)), float(m.group(4)), float(m.group(5))
        for x0, y0, x1, y1, at in boxes:
            if at > m.start() and CV._circle_in_rect(x, y, r, (x0, y0, x1, y1), pad=-0.5):
                out.append(m.group(1))
    return out


def test_no_gate_sits_hidden_under_a_name(payload):
    """A small gate the lane has no clear room for was left under a name and could not be
    clicked (AZD5335 and Surovatamig on the 6 Oct book): the name moves, or the gate is
    drawn over it, or a name after the 24 months gives way."""
    for gid in (None, *(g["asset_id"] for g in payload["gates"][:6])):
        svg = CV.timeline_svg(payload, CV.selected_gate(payload, gid))
        assert _gate_marks_under_names(svg) == []
    css = CSS.read_text()
    assert re.search(r"\.cx-tl text \{[^}]*pointer-events: none", css)


def test_the_selected_gate_is_marked_on_both_charts(payload):
    gid = CV.default_gate(payload)
    frame = CV.frame_html(payload, gid)
    assert frame.count('class="sel"') == 1
    assert re.search(rf'class="gl-row on" data-gate="{gid}"', frame)
    other = next(g["asset_id"] for g in payload["gates"] if g["asset_id"] != gid)
    assert CV.selected_gate(payload, str(other)) == other
    assert CV.selected_gate(payload, "not a gate") == gid


def test_the_card_names_the_gate_its_legs_and_its_dates(payload):
    gid = CV.default_gate(payload)
    r = next(g for g in CV.gate_rows(payload) if g["asset_id"] == gid)
    card = _visible(CV.card_html(payload, gid, facts_html="<table>facts</table>",
                                 lines=["a line"]))
    assert r["name"] in card and CV.usd(r["now"]) in card and CV.usd(r["success"]) in card
    assert "facts" in card and "a line" in card
    if r.get("move"):
        assert f"{abs(r['move']['days'])} days" in card


def test_resolve_text_is_the_rows_own_note(payload):
    for r in CV.gate_rows(payload):
        if r.get("stake"):
            assert CV.resolve_text(r) == r["stake"]["resolve_note"]
        else:
            assert CV.resolve_text(r).startswith("No catalyst row on file")


def test_a_gate_dated_to_the_month_is_placed_not_undated(payload):
    """The registry dates some studies to the month ("2026-11"), and the gate carries that
    date as served. It reads as the month: placed, counted within 24 months, and printed
    without a day the registry never gave."""
    q = copy.deepcopy(payload)
    today = dt.date.fromisoformat(q["today"])
    g = q["gates"][0]
    g["floor"], g["due"], g["move"] = None, False, None
    m = today + dt.timedelta(days=60)
    g["date"] = f"{m.year}-{m.month:02d}"
    r = next(x for x in CV.gate_rows(q) if x["asset_id"] == g["asset_id"])
    assert r["d"] == dt.date(m.year, m.month, 1) and r["dmonth"]
    assert r["view"] == "near"
    assert CV.date_text(r)[0] == f"est. {CV.mon(r['d'])}"
    assert CV.day_text(r) == CV.mon(r["d"]) and CV._when_long(r) == f"est. {CV.mon(r['d'])}"
    assert f"{CV.mon(r['d'])} · " in CV.dialog_parts(q, g["asset_id"])["dates"]
    for bad in ("2026-13", "2026", None, ""):
        assert CV.day_or_month(bad) == (None, False)
    assert CV.day_or_month("2026-11-05") == (dt.date(2026, 11, 5), False)


def test_catalysts_css_is_tokens_only_and_reaches_the_page_and_the_frame():
    css = CSS.read_text()
    assert not HEX.findall(css), "a hex colour in catalysts.css"
    assert "rgb(" not in css and "hsl(" not in css
    used = set(re.findall(r"var\(\s*(--[\w-]+)", re.sub(r"/\*.*?\*/", "", css, flags=re.S)))
    defined = set()
    for f in (FRONTEND / "assets" / "tokens.css", FRONTEND / "assets" / "research.css", CSS):
        defined |= set(re.findall(r"(--[\w-]+)\s*:", f.read_text()))
    assert not used - defined, used - defined
    assert "@media (max-width: 1179.98px)" in css and "@media (max-width: 899.98px)" in css
    import theme
    page = theme.css()
    assert css in page and page.index(theme._RESEARCH_CSS) < page.index(css)
    import catalysts_page
    assert css in catalysts_page._frame_css()


def test_every_catalysts_rule_sits_under_a_cx_class():
    """The stylesheet is injected into every page of the app: a rule must start at the
    tab's root class, one of its .cx- classes, its keyed containers or its dialog, so it
    can never restyle another tab. .fork, .dates, .loe and five more did not."""
    css = re.sub(r"/\*.*?\*/", "", CSS.read_text(), flags=re.S)
    ok = (".cx", ".st-key-cx_", 'div[role="dialog"]:has(.cx-dlg)',
          '[data-testid="stElementContainer"]:has(')
    for block in re.findall(r"([^{}]+)\{[^{}]*\}", re.sub(r"@media[^{]+\{", "", css)):
        for sel in block.split(","):
            sel = sel.strip()
            if sel:
                assert sel.startswith(ok), sel


def test_the_svgs_read_colour_from_the_stylesheet_only(payload):
    markup = "".join(_blocks(payload).values())
    for attr in ("fill=", "stroke=", "color:", "background:"):
        assert not re.search(rf'{attr}\s*"?\s*(#|rgb|hsl)', markup), attr
    assert not HEX.findall(re.sub(r"#\d+ of \d+", "", re.sub(
        r'url\(#[\w-]+\)|id="[\w-]+"|href="[^"]*"', "", markup)))


# ------------------------------------------------------------ the dated readout list
READOUTS = FRONTEND / "catalysts_readouts.py"
import catalysts_readouts as CR  # noqa: E402


def _list_blocks(p):
    """Every string the readout list and its dialogs draw."""
    rows = CR.readouts(p)
    out = {"page": CR.page_html(p)}
    for g in p.get("gates") or []:
        top, panes = CR.gate_dialog(p, g["asset_id"])
        out[f"gate {g['asset_id']}"] = top + "".join(m for _l, m in panes)
    for r in rows:
        if r["kind"] == "event" and r["gate"] is None:
            out[f"card {r['id']}"] = CR.readout_card(p, r["id"])[0]
    for key, *_ in CR.index_items(p, rows):
        out[f"more {key}"] = CR.more_dialog_html(p, key)
    for area, *_ in CR.area_counts(rows):
        out[f"cal {area}"] = CR.calendar_html(p, area)
    return out


def _window(p):
    today = dt.date.fromisoformat(p["today"])
    return today, today + dt.timedelta(days=731)


def _in_window(p, e):
    today, h24 = _window(p)
    d, month = CV.day_or_month(e.get("date"))
    if d is None:
        return False
    end = (dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1) - dt.timedelta(days=1)) if month else d
    return end >= today and d <= h24


def _near(p):
    return [g for g in CR.priced_gates(p) if g["in24"]]


def test_the_readout_builders_touch_no_streamlit_network_or_clock():
    tree = ast.parse(READOUTS.read_text(), feature_version=(3, 9))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add((node.module or "").split(".")[0])
    assert names <= {"__future__", "datetime", "re", "json", "catalysts_view",
                     "odds_text", "share_range_view"}, names
    assert _imports(FRONTEND / "share_range_view.py") <= {"__future__", "catalysts_view"}
    for call in ("date.today(", "datetime.now(", "time.time(", "open("):
        assert call not in READOUTS.read_text(), call


def test_every_readout_within_24_months_is_one_row_soonest_first(payload):
    rows = CR.readouts(payload)
    events = [str(e["id"]) for e in payload["events"] if _in_window(payload, e)]
    listed = [r["id"] for r in rows if r["kind"] == "event"]
    assert sorted(listed) == sorted(events) and len(set(listed)) == len(listed)
    groups = []
    for r in rows:
        if not groups or groups[-1] != r["group"]:
            groups.append(r["group"])
    assert len(groups) == len(set(groups))                  # each group once, together
    quarters = [g for g in groups if isinstance(g, tuple)]
    assert quarters == sorted(quarters)
    if CR.GROUP_OVERDUE in groups:
        assert groups[0] == CR.GROUP_OVERDUE
    if CR.GROUP_LATER in groups:
        assert groups[-1] == CR.GROUP_LATER
    for q in quarters:
        inside = [r for r in rows if r["group"] == q]
        assert [r["sort"] for r in inside] == sorted(r["sort"] for r in inside)
        for r in inside:
            assert CR._quarter(r["sort"][0]) == q
    assert CR.group_label((2027, 1)) == "Q1 2027"


def test_each_priced_gate_within_24_months_is_one_row_and_the_bars_add_up(payload):
    rows = CR.readouts(payload)
    near = _near(payload)
    on_rows = [r["gate"]["asset_id"] for r in rows if r["gate"] is not None and not r["later"]]
    assert sorted(on_rows) == sorted(g["asset_id"] for g in near)
    t = CR.totals(rows, payload)
    assert t["n_gates"] == len(near)
    assert t["gain"] == pytest.approx(sum(g["success"] - g["now"] for g in near))
    assert t["risk"] == pytest.approx(sum(g["now"] - g["failure"] for g in near))
    sc = CR.scale(rows)
    sc["close"], sc["tiers"] = t["close"], CR.tiers(rows)
    # one bar a gate in the list; the summary over it draws its five largest again
    assert CR.list_html(rows, sc, t).count('class="ca-bar cr-bar"') == len(near)
    markup = CR.page_html(payload)
    again = min(CR.TOP_ROWS, len(CR._priced_by_size(rows)))
    assert markup.count('class="ca-bar cr-bar"') == len(near) + again
    later = [g for g in CR.priced_gates(payload) if not g["in24"]]
    assert [r["gate"]["asset_id"] for r in rows if r["later"]] == [
        r["gate"]["asset_id"] for r in rows if r["group"] == CR.GROUP_LATER]
    assert sorted(r["gate"]["asset_id"] for r in rows if r["later"]) == sorted(g["asset_id"] for g in later)
    assert t["n_rows"] == len(rows) - len(later)
    # every gate is a click target that opens its dialog
    for g in CR.priced_gates(payload):
        assert f'data-gate="{g["asset_id"]}"' in markup


def test_a_gate_rides_on_its_own_studys_row(payload):
    """A gate whose study the calendar carries, on the same date, is that readout's row;
    an FDA decision sits at the floor the launch floor allows, on a row of its own."""
    rows = CR.readouts(payload)
    for r in rows:
        if r["kind"] == "event" and r["gate"] is not None:
            g = r["gate"]
            assert r["event"]["nct"] == g["trial"]["nct_id"]
            assert r["event"]["date"] == g["date"]
            assert not [x for x in rows if x["kind"] == "gate" and x["gate"]["asset_id"] == g["asset_id"]]
    fda = [r for r in rows if r["kind"] == "gate" and r["ph"] == "filed" and not r["later"]]
    assert fda
    for r in fda:
        assert r["ph_txt"] == "FDA" and r["when"].startswith("<i>≥</i>")
        assert r["group"] == CR._quarter(max(r["gate"]["fl"], dt.date.fromisoformat(payload["today"])))


def test_a_decision_the_fda_has_dated_is_one_row_on_that_date(payload):
    """Merck's sacituzumab tirumotecan was listed twice: on the FDA's day with no value, and
    valued with no day. The gate's stake names the row of the calendar it is priced on."""
    q = copy.deepcopy(payload)
    g = next(g for g in q["gates"] if g["gate"] == "nda_to_approval" and g["floor"] and not g["date"])
    q["events"].append({**q["events"][0], "id": 990001, "kind": "PDUFA", "date": g["floor"], "nct": None,
                        "asset_id": g["asset_id"], "asset": g["name"], "gate_asset": g["asset_id"],
                        "priced": True, "reason": None, "trial": None, "guided": None, "when": None})
    g["stake"] = {**(g["stake"] or {}), "id": 990001, "catalyst_type": "PDUFA"}
    rows, before = CR.readouts(q), CR.readouts(payload)
    assert [(r["kind"], r["id"]) for r in rows if r["gate"] and r["gate"]["asset_id"] == g["asset_id"]] == [
        ("event", "990001")]
    assert len(rows) == len(before)
    assert CR.totals(rows, q)["gain"] == pytest.approx(CR.totals(before, payload)["gain"])


def test_the_24_month_rule(payload):
    """A gate landing within 24 months counts, a due readout as landing now under Overdue;
    one later or undated is listed last and never summed."""
    q = copy.deepcopy(payload)
    today = dt.date.fromisoformat(q["today"])
    g0, g1, g2, g3 = q["gates"][:4]
    for g in (g0, g1, g2, g3):
        g["floor"], g["due"] = None, False
    g0["date"] = (today + dt.timedelta(days=700)).isoformat()            # inside
    g1["date"] = (today + dt.timedelta(days=800)).isoformat()            # later
    g2["date"] = None                                                    # undated
    g3["date"], g3["due"] = (today - dt.timedelta(days=60)).isoformat(), True   # due: now
    rows = CR.readouts(q)
    where = {r["gate"]["asset_id"]: r for r in rows if r["gate"] is not None}
    assert not where[g0["asset_id"]]["later"] and isinstance(where[g0["asset_id"]]["group"], tuple)
    assert where[g1["asset_id"]]["later"] and where[g2["asset_id"]]["later"]
    assert where[g3["asset_id"]]["group"] == CR.GROUP_OVERDUE
    t = CR.totals(rows, q)
    near = _near(q)
    assert {g0["asset_id"], g3["asset_id"]} <= {g["asset_id"] for g in near}
    assert not {g1["asset_id"], g2["asset_id"]} & {g["asset_id"] for g in near}
    assert t["gain"] == pytest.approx(sum(g["gain"] for g in near))
    markup = CR.page_html(q)
    later = markup[markup.index('<div class="cr-gh later"'):]
    for g in (g1, g2):
        assert f'data-gate="{g["asset_id"]}"' in later
    for g in (g0, g3):
        assert f'data-gate="{g["asset_id"]}"' not in later
    over = markup[markup.index('<div class="cr-gh od"'):markup.index('<div class="cr-gh q"')]
    assert f'data-gate="{g3["asset_id"]}"' in over


def test_a_readout_dated_to_the_month_is_listed_in_its_month(payload):
    q = copy.deepcopy(payload)
    today = dt.date.fromisoformat(q["today"])
    nxt = dt.date(today.year + (today.month == 12), today.month % 12 + 1, 1)
    last = dt.date(today.year - (today.month == 1), (today.month - 2) % 12 + 1, 1)
    ev = [e for e in q["events"] if not e["priced"]][:3]
    ev[0]["date"] = f"{nxt.year}-{nxt.month:02d}"
    ev[1]["date"] = f"{today.year}-{today.month:02d}"     # this month: not yet passed
    ev[2]["date"] = f"{last.year}-{last.month:02d}"       # last month: passed
    rows = CR.readouts(q)
    by_id = {r["id"]: r for r in rows}
    r0, r1 = by_id[str(ev[0]["id"])], by_id[str(ev[1]["id"])]
    assert str(ev[2]["id"]) not in by_id
    assert re.sub("<[^>]+>", "", r0["when"]) == f"in {CV.MON[nxt.month - 1]}"
    month = [r for r in rows if r["sort"][0].year == nxt.year and r["sort"][0].month == nxt.month
             and not r["later"]]
    assert month[-1]["sort"][1] == 32 and r0["sort"] == (nxt, 32)
    assert all(r["sort"][1] < 32 for r in month if r["id"] != r0["id"] and not r["when"].startswith("<i>in</i>"))
    assert r1["group"] == CR._quarter(today)
    card = CR.readout_card(q, ev[0]["id"])[0]
    assert f"{CV.mon(nxt)}, the registry gives the month" in _visible(card)


def test_a_readout_on_no_priced_gate_reads_muted(payload):
    rows = CR.readouts(payload)
    sc = CR.scale(rows)
    for r in rows:
        markup = CR.row_html(r, sc)
        if r["gate"] is None:
            assert "no priced gate" in _visible(markup) and "ca-bar" not in markup
            assert f'data-ev="{r["id"]}"' in markup and "data-gate" not in markup
        elif not r["later"]:
            text = _visible(markup)
            assert CR._sgn_usd(r["gate"]["gain"]) in text and pct_in(r, text)


def pct_in(r, text):
    return CV.pct(r["gate"].get("p_gate")) in text


def test_the_group_headings_sum_their_gates(payload):
    rows = CR.readouts(payload)
    t = CR.totals(rows, payload)
    gain = risk = 0.0
    for grp in dict.fromkeys(r["group"] for r in rows):
        inside = [r for r in rows if r["group"] == grp]
        gates = [r["gate"] for r in inside if r["gate"] is not None and not r["later"]]
        st = CR._group_stats(inside)
        assert st["*"][0] == len(inside) and st["*"][1] == len(gates)
        if gates:
            assert st["*"][2] == CR._sgn_usd(sum(g["gain"] for g in gates))
            assert st["*"][3] == CR._sgn_usd(-sum(g["risk"] for g in gates))
        gain += sum(g["gain"] for g in gates)
        risk += sum(g["risk"] for g in gates)
        for area in {r["area"] for r in inside}:
            assert st[area][0] == sum(1 for r in inside if r["area"] == area)
    assert gain == pytest.approx(t["gain"]) and risk == pytest.approx(t["risk"])


def test_the_area_filter_counts_the_list(payload):
    rows = CR.readouts(payload)
    t = CR.totals(rows, payload)
    counts = CR.area_counts(rows)
    assert sum(c[1] for c in counts) == t["n_rows"]
    assert sum(c[2] for c in counts) == t["n_gates"]
    assert [c[1] for c in counts] == sorted((c[1] for c in counts), reverse=True)
    chips = CR.chips_html(rows)
    assert f'data-af="*" title="Every area">All <b class="m">{t["n_rows"]}</b>' in chips
    for area, n, *_ in counts:
        assert f'data-af="{html.escape(area)}"' in chips
        assert sum(1 for r in rows if r["area"] == area and not r["later"]) == n
    markup = CR.page_html(payload)
    assert len(re.findall(r'class="cr-row[ "]', markup)) == len(rows)
    assert len(re.findall(r'class="cr-row[^"]*" data-(?:gate|ev)="[^"]+" data-area="', markup)) == len(rows)


def test_the_footnote_says_what_the_bars_count(payload):
    rows = CR.readouts(payload)
    t = CR.totals(rows, payload)
    note = CR.footnote(t)
    assert f"Totals sum the {t['n_gates']} priced gates landing within 24 months, one row each" in note
    assert "an overdue readout counts as landing now" in note
    assert f"{t['n_later']} later or undated gates are listed last, not in the totals" in note
    assert "adds to the count, not the value" in note
    assert html.escape(note) in CR.page_html(payload)


def test_the_header_prints_the_sums(payload):
    rows = CR.readouts(payload)
    t = CR.totals(rows, payload)
    text = _visible(CR.header_html(payload, t))
    assert CR._sgn_usd(t["gain"]) in text and CR._sgn_usd(-t["risk"]) in text
    assert f"if all {t['n_gates']} priced gates pass" in text
    assert f"a lone study miss takes {CV.usd(t['risk'] - t['held'])}" in text
    assert f"{t['n_rows']} readouts next 24 months · {t['n_gates']} priced · {t['n_overdue']} overdue" in text
    assert "Upcoming readouts" in text and "soonest first" in text


def test_the_list_never_draws_a_null_as_zero(payload):
    q = _stripped(payload)
    rows = CR.readouts(q)
    t = CR.totals(rows, q)
    assert t["gain"] == 0 and len(t["missing"]) == t["n_gates"]
    text = _visible(CR.page_html(q))
    assert "no free data" in text
    assert "None" not in re.findall(r"\bNone\b", text) and "nan" not in text.split()
    for r in rows:
        if r["gate"] is not None and not r["later"]:
            bar = CR.bar_svg(r["gate"], CR.scale(rows))
            assert NO_DATA_TEXT in bar and 'class="up"' not in bar


NO_DATA_TEXT = "no free data"


@pytest.mark.parametrize("variant", ["fixture", "stripped", "no_stakes", "empty"])
def test_the_list_house_style_and_markdown_safe(payload, variant):
    p = {"fixture": payload, "stripped": _stripped(payload),
         "no_stakes": _no_stakes(payload), "empty": _empty(payload)}[variant]
    for name, markup in _list_blocks(p).items():
        assert "\n\n" not in markup, name
        text = _visible(markup)
        _house_style(text)
        assert "None" not in re.findall(r"\bNone\b", text), (variant, name)
        for attr in ("fill=", "stroke=", "color:", "background:"):
            assert not re.search(rf'{attr}\s*"?\s*(#|rgb|hsl)', markup), attr


def test_a_company_with_no_priced_gate_is_counted_not_valued(payload):
    q = _no_stakes(payload)
    rows = CR.readouts(q)
    t = CR.totals(rows, q)
    text = _visible(CR.page_html(q))
    assert "none to gain no priced gate within 24 months" in text
    assert t["n_rows"] == sum(1 for e in q["events"] if _in_window(q, e)) and not t["n_gates"]
    assert "ca-bar" not in CR.page_html(q)
    assert text.count("no priced gate") >= t["n_rows"]


def test_a_readouts_card_says_why_it_carries_no_price(payload):
    rows = CR.readouts(payload)
    gated = next(r for r in rows if r["kind"] == "event" and r["gate"] is None
                 and r["event"].get("gate_asset") in {g["asset_id"] for g in CR.priced_gates(payload)})
    markup, gid = CR.readout_card(payload, gated["id"])
    e = gated["event"]
    assert gid == e["gate_asset"]
    text = _visible(markup)
    for part in ("The trial", "Why it carries no price", e["nct"], e["why"], "The line's gate",
                 f"{e['trial']['enrollment']:,}", "Line in the model"):
        assert part in text, part
    assert f'href="{html.escape(e["url"])}"' in markup
    bare = next(r for r in rows if r["kind"] == "event" and r["gate"] is None
                and not r["event"].get("gate_asset"))
    assert CR.readout_card(payload, bare["id"])[1] is None
    assert CR.readout_title(payload, bare["id"]).startswith(bare["drug"])
    assert "not on file" in _visible(CR.readout_card(payload, "no-such-id")[0])


def test_the_calendar_draws_the_lists_rows(payload):
    rows = CR.readouts(payload)
    cal = CR.calendar_rows(rows)
    text = _visible(CR.calendar_html(payload))
    assert f"Every area: {len(cal)} readouts" in text
    area, n, *_ = CR.area_counts(rows)[0]
    inside = sum(1 for r in cal if r["area"] == area)
    assert f"{area}: {inside} readouts" in _visible(CR.calendar_html(payload, area))
    assert CR.more_title("cal", area) == f"Calendar, 24 months · {area}"
    assert CR.more_title("cal", "*") == "Calendar, 24 months"


def test_the_gate_dialog_keeps_the_full_detail(payload):
    gid = CV.default_gate(payload)
    top, panes = CR.gate_dialog(payload, gid)
    assert [lab for lab, _m in panes] == list(CR.PANES)
    assert 'class="cx-svg fork"' in top
    whole = top + "".join(m for _l, m in panes)
    for part in ("Legs at the gate", "Chance of passing", "Cost to reach the gate",
                 "Record the outcome", "Dates", "Market and model", "Evidence", "Sources"):
        assert part in whole, part
    parts = CV.dialog_parts(payload, gid)
    assert parts["legs"] in panes[0][1] and parts["dates"] in panes[2][1]
    assert CR.gate_dialog(payload, -1) == (CV.DIALOG_NONE, [])


# ------------------------------------------------------------------------- the switch
@pytest.fixture(scope="module")
def switch():
    tree = ast.parse(APP.read_text(), feature_version=(3, 9))
    keep = [n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "_catalysts_redesigned"]
    import os
    space: dict = {"os": os}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(APP), "exec"), space)
    return space


def test_every_company_takes_the_redesign(switch):
    """It was the eighteen big pharma companies; a biotech and a cell and gene name read
    the same /catalysts/view, so they take the same tab."""
    on = switch["_catalysts_redesigned"]
    for t in ("LLY", "SNY", "DYN", "CAPR", "CRSP", "ABEO", "ADAPY"):
        assert on(t)
    assert "_REDESIGN_TICKERS" not in APP.read_text()


def test_the_older_tab_can_be_switched_back_on(switch, monkeypatch):
    monkeypatch.setenv("ER_CATALYSTS_REDESIGN", "0")
    assert not switch["_catalysts_redesigned"]("LLY")


def _tab_block():
    """The statements under ``with catalysts_tab:``: the pick of the tab body, then the
    calendar fold."""
    tree = ast.parse(APP.read_text(), feature_version=(3, 9))
    for node in ast.walk(tree):
        if (isinstance(node, ast.With) and len(node.items) == 1
                and getattr(node.items[0].context_expr, "id", "") == "catalysts_tab"):
            return node.body
    raise AssertionError("no catalysts_tab block")


@pytest.mark.parametrize("ticker,drawn,want", [
    ("CRSP", True, ["redesign"]), ("DYN", True, ["redesign"]),
    ("AZN", True, ["redesign"]), ("LLY", True, ["redesign"]),
    ("AZN", False, ["redesign", "today"]), ("CRSP", False, ["redesign", "today"])])
@pytest.mark.parametrize("new", ["drawn", "cannot", "off"])
def test_todays_tab_draws_only_where_the_redesign_cannot(switch, ticker, drawn, want, new):
    calls = []
    frame = types.SimpleNamespace(          # the one-screen page, tests/test_catalysts_tab_page.py
        on=lambda: new != "off",
        render=lambda api_base, t, kit, moved: calls.append("frame") or new == "drawn")
    page = types.SimpleNamespace(
        render=lambda api_base, t, kit: calls.append("redesign") or drawn,
        landed_block=lambda api_base, t: calls.append("proposals"))
    space = {"ticker": ticker, "api_base": "http://api.invalid", "feed": [],
             "_catalysts_redesigned": switch["_catalysts_redesigned"],
             "catalysts_page": page, "_CATALYSTS_KIT": object(),
             "catalysts_tab_page": frame, "api_get": types.SimpleNamespace(clear=None),
             "_catalysts_today": lambda a, t, f: calls.append("today")}
    pick = _tab_block()[:3]
    exec(compile(ast.Module(body=pick, type_ignores=[]), str(APP), "exec"), space)
    # The one-screen page carries its own results, so nothing is drawn beside it. Where it is
    # off or cannot be read, the proposals block draws first and for every company: which of
    # the older views wins is not its business.
    if new == "drawn":
        assert calls == ["frame"]
    else:
        assert calls == (["frame"] if new == "cannot" else []) + ["proposals"] + want


def test_the_calendar_fold_is_drawn_only_where_the_area_page_is_not():
    """The readout list's calendar is a click on its index, so the fold under the tab is
    drawn for every company the page does not draw, and only for those."""
    body = _tab_block()
    fold = body[3]
    assert isinstance(fold, ast.If) and ast.unparse(fold.test) == "not drawn"
    assert "st.expander(calendar_view.expander_label" in ast.unparse(fold)
    assert len(body) == 4, "the switch, the older page, today's tab, the fold"


def test_todays_tab_is_drawn_as_before():
    source = APP.read_text()
    body = source[source.index("def _catalysts_today("):]
    body = body[:body.index("\n\n\n")]
    assert body.index("_drivers_and_risks(api_base, ticker, feed)") < body.index(
        'section("At stake", basis="rNPV swing, ranked by size")')
    for call in ('_stake_split(stakes["priced"])',
                 "_stake_row(stake_box, api_base, ticker, row)", "more at stake"):
        assert call in body, call
    assert "catalysts_page" not in body and "catalysts_view" not in body


def test_the_kit_hands_the_forecast_tabs_own_builders():
    tree = ast.parse(APP.read_text(), feature_version=(3, 9))
    kit = next(n for n in tree.body if isinstance(n, ast.Assign)
               and getattr(n.targets[0], "id", "") == "_CATALYSTS_KIT")
    given = {k.arg: k.value.id for k in kit.value.keywords}
    assert given == {"gate_summary": "_gate_summary", "gate_rows": "_gate_rows",
                     "gate_table_html": "_gate_table_html", "gate_lines": "_gate_lines",
                     "gate_ladder_html": "_gate_ladder_html",
                     "gate_studies_html": "_gate_studies_html",
                     "stake_resolvable": "_stake_resolvable", "stake_row": "_stake_row",
                     "stake_resolved_note": "_stake_resolved_note"}


# ------------------------------------------------------------- the page, offline
KIT_NAMES = {"_stake_leg", "_stake_resolvable", "_stake_title", "_stake_row_html",
             "_stake_split", "_stake_resolved_note", "_stake_row", "_gate_attr", "_gate_ps",
             "_gate_mm", "_gate_pct", "_gate_when", "_gate_programme", "_gate_summary",
             "_gate_breakeven", "_gate_rows", "_gate_table_html", "_gate_steps",
             "_gate_head", "_gate_lines", "_gate_ladder_html", "_gate_studies_html",
             "_launch_flag", "_launch_flagged", "_ki_month", "_ki_day", "html_escape",
             "api_post_json", "api_get", "_STAKE_SHOWN", "_STAKE_TITLE_CHARS",
             "_GATE_EVIDENCE", "_GATE_PRICES", "_GATE_FAILED", "_GATE_LADDER",
             "_LAUNCH_TONES", "_KI_MONTHS"}


def kit():
    """The Forecast tab's builders, taken out of the script by name, as _CATALYSTS_KIT
    hands them to the page."""
    import streamlit as st
    tree = ast.parse(APP.read_text(), feature_version=(3, 9))
    keep = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in KIT_NAMES:
            keep.append(n)
        elif isinstance(n, ast.Assign) and any(getattr(t, "id", "") in KIT_NAMES
                                               for t in n.targets):
            keep.append(n)
    import urllib as _urllib
    import odds_text
    space = {"st": st, "re": re, "json": json, "urllib": _urllib, "html": html,
             "OT": odds_text}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(APP), "exec"), space)
    return types.SimpleNamespace(**{k.lstrip("_"): space[k] for k in (
        "_gate_summary", "_gate_rows", "_gate_table_html", "_gate_lines", "_gate_ladder_html",
        "_gate_studies_html", "_stake_resolvable", "_stake_row", "_stake_resolved_note")})


_PAGE = '''
import json, sys, types
sys.path.insert(0, {frontend!r})
sys.path.insert(0, {tests!r})
import streamlit as st
import catalysts_page
import test_catalysts_redesign_ui as T
from components import catnav
catalysts_page._catnav = catnav      # the module outlives a test: undo the last one's stand-in
payload = json.loads(open({fixture!r}).read())
{tweak}
catalysts_page.fetch = lambda api_base, ticker: payload
ok = catalysts_page.render("http://api.invalid", "AZN", T.kit())
st.caption(f"rendered {{ok}}")
'''
RESOLVABLE = ("gid = catalysts_page.CV.default_gate(payload)\n"
              "for g in payload['gates']:\n"
              "    if g['asset_id'] == gid:\n"
              "        g['stake']['resolvable'] = True\n")
# The click component stands in for a reader: it hands back one click, the same nonce on
# every run, as the real frame does until the next click.
CLICK = ("catalysts_page._catnav = types.SimpleNamespace(cat_nav=lambda markup, **kw: "
         "dict({click}, nonce=1))\n")


def _page(tweak="", state=None):
    from streamlit.testing.v1 import AppTest
    test = AppTest.from_string(_PAGE.format(frontend=str(FRONTEND), fixture=str(FIXTURE),
                                            tests=str(pathlib.Path(__file__).parent),
                                            tweak=tweak), default_timeout=60)
    for k, v in (state or {}).items():
        test.session_state[k] = v
    test.run()
    assert not test.exception, test.exception
    return test


def _md(test):
    return "".join(str(m.value) for m in test.markdown)


def _walk(block):
    for child in getattr(block, "children", {}).values():
        yield child
        yield from _walk(child)


def _popovers(test):
    return [b for b in _walk(test._tree) if getattr(b, "type", "") == "popover"]


def _gid():
    return CV.default_gate(json.loads(FIXTURE.read_text()))


def test_page_draws_the_list_and_the_rail_in_one_frame():
    seen = []
    tweak = ("catalysts_page._catnav = types.SimpleNamespace(cat_nav=lambda markup, **kw: "
             "st.session_state.__setitem__('_frame', markup))\n")
    test = _page(tweak)
    assert "rendered True" in [c.value for c in test.caption]
    markup = test.session_state["_frame"]
    seen.append(markup)
    payload = json.loads(FIXTURE.read_text())
    assert markup == CR.page_html(payload)
    assert 'class="cx ca-page cr-page"' in markup and 'class="cr-list"' in markup
    assert "By area" in markup and "More detail" in markup
    assert not test.tabs and not _md(test)          # nothing drawn outside the frame


def test_a_gate_click_opens_its_dialog_with_four_panes():
    gid = _gid()
    test = _page(CLICK.format(click=f"{{'gate': {gid}}}"))
    assert test.session_state["cx_open_AZN"] == {"gate": gid}
    md = _md(test)
    assert 'class="cx cx-dlg gd"' in md and "Legs at the gate" in md
    assert "Cost to reach the gate" in md and "Market and model" in md
    assert [t.label for t in test.tabs] == list(CR.PANES)


def test_a_closed_dialog_stays_closed_until_the_next_click():
    gid = _gid()
    test = _page(CLICK.format(click=f"{{'gate': {gid}}}"))
    assert 'class="cx cx-dlg gd"' in _md(test)
    del test.session_state["cx_open_AZN"]           # what closing the dialog does
    test.run()
    assert 'class="cx cx-dlg' not in _md(test)


def test_an_index_click_opens_its_own_dialog():
    payload = json.loads(FIXTURE.read_text())
    n = sum(1 for r in CR.calendar_rows(CR.readouts(payload)) if r["area"] == "Oncology")
    test = _page(CLICK.format(click="{'more': 'cal', 'area': 'Oncology'}"))
    md = _md(test)
    assert 'class="cx cx-dlg md ca-cal"' in md and f"Oncology: {n} readouts" in md
    test = _page(state={"cx_open_AZN": {"more": "slip", "area": None}})
    assert 'class="cx cx-dlg md"' in _md(test) and "days" in _md(test)


def test_the_record_control_is_drawn_only_where_the_row_is_resolvable():
    gid = _gid()
    payload = json.loads(FIXTURE.read_text())
    note = next(g for g in payload["gates"] if g["asset_id"] == gid)["stake"]["resolve_note"]
    # Recording a derived outcome is switched off: the Cost pane says why, no control.
    test = _page(state={"cx_open_AZN": {"gate": gid}})
    assert html.escape(note) in _md(test) or note in _md(test)
    assert not _popovers(test)
    test = _page(RESOLVABLE, state={"cx_open_AZN": {"gate": gid}})
    (pop,) = _popovers(test)
    assert pop.proto.popover.label == "Record the outcome"
    assert [b.label for b in _walk(pop) if getattr(b, "type", "") == "button"] == ["met", "missed"]
    md = _md(test)
    assert "If you record met" in md and "Record it with Record the outcome under the tabs" in md


def test_arming_the_record_keeps_the_dialog_open():
    """The first click arms and reruns the whole app, which closes a dialog; the open
    dialog is held in the session, so it is drawn again with the control armed."""
    gid = _gid()
    test = _page(RESOLVABLE, state={"cx_open_AZN": {"gate": gid}})
    next(b for b in test.button if b.label == "met").click().run()
    assert not test.exception, test.exception
    assert 'class="cx cx-dlg gd"' in _md(test)
    assert "sure?" in [b.label for b in test.button]


def _readout(gated=True):
    """A readout on no priced gate from the fixture, whose line has a priced gate or not."""
    payload = json.loads(FIXTURE.read_text())
    ids = {g["asset_id"] for g in payload["gates"]}
    return next(r for r in CR.readouts(payload) if r["kind"] == "event" and r["gate"] is None
                and (r["event"].get("gate_asset") in ids) == gated)


def test_a_readout_click_opens_its_card_and_its_lines_gate():
    r = _readout()
    test = _page(CLICK.format(click=f"{{'ev': '{r['id']}'}}"))
    assert test.session_state["cx_open_AZN"] == {"ev": r["id"]}
    md = _md(test)
    assert 'class="cx cx-dlg rd"' in md and "Why it carries no price" in md
    (open_gate,) = [b for b in test.button if b.label == "Open the line's gate"]
    open_gate.click().run()
    assert not test.exception, test.exception
    assert test.session_state["cx_open_AZN"] == {"gate": r["event"]["gate_asset"]}
    assert 'class="cx cx-dlg gd"' in _md(test)


def test_a_readout_with_no_gate_on_its_line_offers_none():
    r = _readout(gated=False)
    test = _page(state={"cx_open_AZN": {"ev": r["id"]}})
    assert 'class="cx cx-dlg rd"' in _md(test)
    assert not [b for b in test.button if b.label == "Open the line's gate"]


def test_page_without_the_component_draws_inline_and_opens_by_list():
    test = _page("catalysts_page._catnav = None")
    md = _md(test)
    assert 'class="cx ca-page cr-page"' in md
    gid = _gid()
    test.selectbox(key="cx_pick_AZN").set_value(f"g{gid}").run()
    assert not test.exception, test.exception
    assert test.session_state["cx_open_AZN"] == {"gate": gid}
    assert 'class="cx cx-dlg gd"' in _md(test)
    r = _readout()
    test.selectbox(key="cx_pick_AZN").set_value(f"e{r['id']}").run()
    assert test.session_state["cx_open_AZN"] == {"ev": r["id"]}
    assert 'class="cx cx-dlg rd"' in _md(test)


def test_a_model_not_read_hands_back_to_todays_tab():
    test = _page("payload['model_ok'] = False\ncatalysts_page._catnav = None")
    assert "rendered False" in [c.value for c in test.caption]
    assert 'class="cx' not in _md(test)


def test_a_company_with_no_priced_stakes_renders_the_page():
    tweak = ("payload['gates'] = []\nfor e in payload['events']: e['priced'] = False\n"
             "catalysts_page._catnav = None")
    test = _page(tweak)
    md = _md(test)
    assert "rendered True" in [c.value for c in test.caption]
    assert "no priced gate within 24 months" in md and '<span class="cr-np">no priced gate' in md
    assert "ca-bar" not in md


def test_an_incomplete_read_is_drawn_once_and_never_held(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("catalysts_page_fetch_test",
                                                  FRONTEND / "catalysts_page.py")
    CP = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(CP)
    reads = []

    def read(api_base, ticker):
        reads.append(ticker)
        return {"complete": len(reads) > 1, "n": len(reads)}

    monkeypatch.setattr(CP, "_read", read)
    CP._fetch_complete.clear()
    try:
        assert CP.fetch("http://api.invalid", "AZN")["n"] == 1
        assert CP.fetch("http://api.invalid", "AZN")["n"] == 2
        assert CP.fetch("http://api.invalid", "AZN")["n"] == 2
        assert len(reads) == 2
    finally:
        CP._fetch_complete.clear()


# ------------------------------------------------------------------- the app, live API
def _api_up() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/health", timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


needs_api = pytest.mark.skipif(not _api_up(), reason=f"API not running at {BASE}")


def _catalysts_markdown(ticker):
    from streamlit.testing.v1 import AppTest
    test = AppTest.from_file(str(APP), default_timeout=600)
    test.query_params["ticker"] = ticker
    before = os.environ.get("ER_CATALYSTS_PAGE")
    os.environ["ER_CATALYSTS_PAGE"] = "0"             # the page before the one-screen frame
    try:
        test.run()
    finally:
        os.environ.pop("ER_CATALYSTS_PAGE")
        if before is not None:
            os.environ["ER_CATALYSTS_PAGE"] = before
    assert not test.exception, test.exception
    tab = next(t for t in test.tabs if t.label == "Catalysts")
    return "".join(str(n.value) for n in _walk(tab) if getattr(n, "type", "") == "markdown")


@needs_api
def test_live_app_azn_draws_the_redesign():
    md = _catalysts_markdown("AZN")
    assert "Drivers and risks" not in md and "Calendar, 24 months" not in md


@needs_api
def test_live_app_a_cell_and_gene_company_draws_the_redesign_too():
    md = _catalysts_markdown("CRSP")
    assert "Drivers and risks" not in md and "Calendar, 24 months" not in md


# --- the repeat dates, which are not gaps -------------------------------------------

def test_a_repeat_date_is_not_counted_as_an_event_with_no_price(payload):
    """The same event on a second date was being listed beside genuine gaps, which read
    as work outstanding. It is named apart and left out of the heading's count."""
    p = dict(payload)
    p["unpriced_reasons"] = {"needs_layer": 3, "in_the_base": 2}
    p["repeat_dates"] = 4
    text = _visible(CV.unpriced_html(p))
    assert "Why 5 events carry no price" in text
    assert "4 more dates belong to events already priced" in text
    _house_style(text)


def test_with_no_repeats_the_block_says_nothing_about_them(payload):
    p = dict(payload)
    p["unpriced_reasons"] = {"needs_layer": 3}
    p["repeat_dates"] = 0
    text = _visible(CV.unpriced_html(p))
    assert "belong to events already priced" not in text


def test_a_repeat_dates_row_reads_as_the_same_event(payload):
    assert CV._why_short({"priced": False, "priced_on": 41,
                          "reason": "same_gate_later"}) == "same event, priced earlier"
    # And a genuine gap keeps its own words.
    assert CV._why_short({"priced": False, "reason": "needs_layer"}) == \
        "an expansion with no pool on file"


# --- what moves the price stands out -----------------------------------------------------
def _stake(aid, gain, risk, later=False):
    return {"gate": {"asset_id": aid, "gain": gain, "risk": risk}, "later": later,
            "sort": (aid,), "drug": f"d{aid}"}


def test_a_priced_gate_is_ranked_inside_its_own_company():
    """A share of the price left Lilly with no major row: its largest move is 1.5% of a
    $1,354 stock. The rank is by the company's own stakes, so the largest is always major."""
    # 50, 20, 15, 10, 5 of 100: the first carries half, the next two reach 85%
    rows = [_stake(1, 50.0, 3.0), _stake(2, 4.0, 20.0), _stake(3, 15.0, None),
            _stake(4, 10.0, 1.0), _stake(5, 5.0, 5.0)]
    got = CR.tiers(rows)
    assert got[1] == ("major", 1, 5)
    assert got[2] == ("notable", 2, 5) and got[3] == ("notable", 3, 5)   # the larger move decides
    assert got[4] == ("minor", 4, 5) and got[5] == ("minor", 5, 5)
    # one priced gate is major whatever its size; an even spread has several majors
    assert CR.tiers([_stake(1, 0.02, 0.01)])[1][0] == "major"
    even = CR.tiers([_stake(i, 1.0, 1.0) for i in range(1, 5)])
    assert [even[i][0] for i in range(1, 5)] == ["major", "major", "notable", "notable"]
    # a gate later than 24 months, or with no move on file, is not ranked
    assert CR.tiers([_stake(1, 5.0, 5.0, later=True), _stake(2, None, None)]) == {}
    assert CR.share_of_price({"gain": 6.0, "risk": 2.0}, 100.0) == 0.06
    assert CR.share_of_price({"gain": 6.0, "risk": 2.0}, None) is None


def test_every_company_with_a_priced_gate_has_a_major_row(payload):
    rows = CR.readouts(payload)
    ranked = CR.tiers(rows)
    markup = CR.page_html(payload)
    if ranked:
        assert "major" in {v[0] for v in ranked.values()}
        assert ' t-major"' in markup or " t-major " in markup


def test_the_biggest_moves_lead_the_page_and_each_opens_its_card(payload):
    rows = CR.readouts(payload)
    close = CR.totals(rows, payload)["close"]
    top = CR.top_moves(rows, close)
    priced = [r for r in rows if r["gate"] is not None and not r["later"]
              and CR.move_size(r["gate"]) is not None]
    assert len(top) == min(CR.TOP_MOVES, len(priced))
    sizes = [CR.move_size(r["gate"]) for r in top]
    assert sizes == sorted(sizes, reverse=True)
    if priced:
        assert sizes[0] == max(CR.move_size(r["gate"]) for r in priced)
    strip = CR.top_html(rows, close)
    for r in top:
        assert f'data-gate="{r["gate"]["asset_id"]}"' in strip
    assert (strip == "") == (not top)


def test_the_tab_opens_on_the_summary_and_the_list_is_one_click_behind_it(payload):
    rows = CR.readouts(payload)
    markup = CR.page_html(payload)
    n_priced = sum(1 for r in rows if r["gate"] is not None)
    assert 'class="cx ca-page cr-page" data-view="top"' in markup
    # the summary first, then the list's own header, both in the one page
    assert 0 < markup.index('class="cs-sum"') < markup.index('class="ca-hd cr-hd"')
    # the list's switch leads back to the summary, from every company's list
    for q in (payload, _no_stakes(payload)):
        switch = CR.view_html(CR.readouts(q), {})
        assert switch.index('data-vw="top"') < switch.index('data-vw="all"')
    if 0 < n_priced < len(rows):
        assert f'data-vw="priced"' in markup and f'data-vw="all"' in markup
        assert f"{len(rows) - n_priced} more read out with no price move" in _visible(markup)
    # every row is still in the markup: the switch hides, it does not drop
    assert len(re.findall(r'class="cr-row[ "]', markup)) == len(rows)


def test_a_readout_on_no_priced_gate_says_why(payload):
    rows = CR.readouts(payload)
    sc = CR.scale(rows)
    for r in rows:
        if r["gate"] is None:
            markup = CR.row_html(r, sc)
            assert 'class="cr-row np"' in markup
            why = CR.REASON_SHORT.get(CR._reason_key(r["event"] or {}))
            if why:
                assert why in _visible(markup)



# --- the summary the tab opens on ---------------------------------------------------------
def _sum_row(aid, gain, risk, group=(2027, 1), when="<i>in</i> Mar", day=32, ph="p3",
             ind="Obesity", d=None, held=0.0):
    first = dt.date(group[0], 3 * group[1] - 2, 1) if isinstance(group, tuple) else dt.date(2026, 11, 1)
    return {"gate": {"asset_id": aid, "gain": gain, "risk": risk, "held_part": held, "d": d,
                     "p_gate": 0.5, "name": f"Drug {aid}", "glabel": "Phase 3 readout"},
            "later": False, "group": group, "sort": (first, day), "when": when,
            "drug": f"Drug {aid}", "ph": ph, "ph_txt": "Ph3", "ind": ind}


def _sum_totals(rows, close=100.0, n_rows=None):
    gates = [r["gate"] for r in rows]
    return {"gain": sum(g["gain"] or 0 for g in gates), "risk": sum(g["risk"] or 0 for g in gates),
            "held": sum(g["held_part"] for g in gates), "n_gates": len(gates),
            "n_rows": len(rows) if n_rows is None else n_rows,
            "n_overdue": sum(1 for r in rows if r["group"] == CR.GROUP_OVERDUE), "n_fda": 0,
            "n_later": 0, "close": close,
            "missing": [g["name"] for g in gates if g["gain"] is None or g["risk"] is None]}


def _said(markup: str) -> str:
    """The lead as read: ``_visible`` puts a space where a tag closed, and the name the
    sentence sets in bold is followed by a colon."""
    return _visible(markup).replace(" :", ":")


def test_the_lead_sentence_is_the_totals_in_words(payload):
    rows = CR.readouts(payload)
    t = CR.totals(rows, payload)
    text = _said(CR.lead_html(rows, t))
    assert text.startswith(f"{t['n_gates']} priced readouts in the next 24 months:")
    assert f"our value changes by {CR._sgn_usd(t['gain'])} a share if every one passes" in text
    assert f"{CR._sgn_usd(-t['risk'])} if every one fails" in text
    assert f"against a {CV.usd(t['close'])} share" in text
    assert f"A lone study miss takes {CV.usd(t['risk'] - t['held'])}" in text
    # it is the page's opening words
    assert _visible(CR.page_html(payload)).startswith(text[:60])


def test_the_lead_names_one_readout_only_where_it_is_half_of_the_total():
    """On Lilly one overdue Phase 3 was 20.34 of the 29.23 at risk and sat in the list's
    third row. Half or more of a total and the sentence names it; under half, naming one
    would be the page's opinion, and it gives the largest as the largest and no more."""
    big = _sum_row(1, 0.4, 20.0, group=CR.GROUP_OVERDUE, when="Nov 2026", d=dt.date(2026, 11, 1))
    rows = [big, _sum_row(2, 3.0, 5.0), _sum_row(3, 1.0, 0.6)]
    text = _said(CR.lead_html(rows, _sum_totals(rows)))
    assert "Drug 1 is $20.00 of that risk: Phase 3, Obesity, overdue since Nov 2026." in text
    # the one overdue readout is the one already named, so it is not counted a second time
    assert "past the registry date" not in text
    even = [_sum_row(1, 2.0, 3.0), _sum_row(2, 2.0, 3.0), _sum_row(3, 2.0, 2.9, when="12 Feb", day=12)]
    text = _said(CR.lead_html(even, _sum_totals(even)))
    assert "The largest single change is Drug 1: Phase 3, Obesity, in Mar 2027." in text
    assert "of that risk" not in text and "of that gain" not in text
    gain = [_sum_row(1, 9.0, 1.0, when="<i>est.</i> 30 Sep", day=30), _sum_row(2, 1.0, 1.0),
            _sum_row(3, 1.0, 1.0)]
    text = _said(CR.lead_html(gain, _sum_totals(gain)))
    assert "Drug 1 is $9.00 of that gain: Phase 3, Obesity, estimated for 30 Sep 2027." in text
    one = [_sum_row(7, 2.0, 1.0, when="<i>≥</i> 12 Feb", day=12)]
    text = _said(CR.lead_html(one, _sum_totals(one)))
    assert text.startswith("1 priced readout in the next 24 months:")
    assert "if it passes" in text and "if it fails" in text
    assert "It is Drug 7: Phase 3, Obesity, no earlier than 12 Feb 2027." in text


def test_the_lead_counts_the_overdue_it_has_not_named():
    od = lambda aid, risk: _sum_row(aid, 0.1, risk, group=CR.GROUP_OVERDUE, when="Aug 2026",  # noqa: E731
                                    d=dt.date(2026, 8, 1))
    rows = [od(1, 9.0), od(2, 0.2), _sum_row(3, 0.3, 0.3)]
    text = _said(CR.lead_html(rows, _sum_totals(rows)))
    assert "Drug 1 is $9.00 of that risk" in text
    assert "1 other is also past the registry date with no result on file." in text
    rows = [_sum_row(1, 4.0, 4.0), od(2, 0.2), od(3, 0.3)]
    text = _said(CR.lead_html(rows, _sum_totals(rows)))
    assert "2 readouts are past the registry date with no result on file." in text


def test_a_sum_of_nothing_is_not_a_nought(payload):
    q = _stripped(payload)
    rows = CR.readouts(q)
    t = CR.totals(rows, q)
    text = _said(CR.lead_html(rows, t))
    assert "no free data on what a pass adds" in text
    assert "$0.00" not in text and "against a" not in text
    assert f"{len(t['missing'])} of them have a leg with no free data" in text
    none = [_sum_row(1, None, None), _sum_row(2, None, None)]
    text = _said(CR.lead_html(none, _sum_totals(none, close=None)))
    assert "no free data on what a pass adds" in text and "no free data on what a miss takes" in text
    assert "$" not in text


def test_a_company_with_no_priced_gate_is_told_so_in_the_lead(payload):
    q = _no_stakes(payload)
    rows = CR.readouts(q)
    t = CR.totals(rows, q)
    text = _said(CR.lead_html(rows, t))
    assert text == (f"No priced readout lands in the next 24 months. {t['n_rows']} readouts are "
                    f"dated and none is valued.")
    assert CR.top_rows_html(rows, t) == ""
    # with nothing to rank, the soonest dated readouts take the rows' place: each says
    # why it carries no price and opens its trial's card
    block = CR.next_rows_html(rows)
    dated = [r for r in rows if not r["later"]]
    assert re.findall(r'<a class="cs-row np" data-ev="([^"]+)"', block) == [
        r["id"] for r in dated[:CR.TOP_ROWS]]
    for r in dated[:CR.TOP_ROWS]:
        why = CR.REASON_SHORT.get(CR._reason_key(r["event"] or {}), "not priced")
        assert f"no priced gate · {why}" in _visible(block)
    assert f"{len(dated) - CR.TOP_ROWS} more dated readouts" in _visible(block)
    assert 'class="ca-bar' not in block and block in CR.summary_html(q, rows, t)
    # and where a readout is priced, they are not drawn at all
    priced_rows = CR.readouts(payload)
    assert "The next readouts" not in CR.summary_html(payload, priced_rows,
                                                      CR.totals(priced_rows, payload))
    strip = CR.strip_html(rows, q)
    assert 'class="cs-mk' not in strip and 'class="cs-tk"' in strip
    assert 'class="cs-plot flat"' in strip
    assert f"The ticks are the {t['n_rows']} dated readouts, none of them priced." in _visible(strip)
    assert "click a mark" not in _visible(strip)
    empty = _empty(payload)
    rows = CR.readouts(empty)
    assert _said(CR.lead_html(rows, CR.totals(rows, empty))) == (
        "No dated readout is on file for the next 24 months.")
    assert CR.strip_html(rows, empty) == ""
    assert 'class="cs-sum"' in CR.page_html(empty)


def test_the_five_largest_moves_are_rows_and_each_opens_its_card(payload):
    rows = CR.readouts(payload)
    t = CR.totals(rows, payload)
    priced = CR._priced_by_size(rows)
    block = CR.top_rows_html(rows, t)
    got = re.findall(r'<a class="cs-row" data-gate="(\d+)"', block)
    assert got == [str(r["gate"]["asset_id"]) for r in priced[:CR.TOP_ROWS]]
    sizes = [CR.move_size(r["gate"]) for r in priced[:CR.TOP_ROWS]]
    assert sizes == sorted(sizes, reverse=True)
    assert re.findall(r'<span class="n m">(\d)</span>', block) == [str(i) for i in range(1, len(got) + 1)]
    text = _visible(block)
    for r in priced[:CR.TOP_ROWS]:
        assert r["drug"] in text and _visible(CR.when_full(r)) in text
        # a row standing on its own carries its year; the list leaves it to the quarter
        assert re.search(r"\d{4}", CR.when_full(r)) or "no free data" in CR.when_full(r)
    rest = priced[CR.TOP_ROWS:]
    if rest:
        gain = sum(r["gate"]["gain"] for r in rest if r["gate"]["gain"] is not None)
        risk = sum(r["gate"]["risk"] for r in rest if r["gate"]["risk"] is not None)
        assert (f"{len(rest)} more priced readouts, {CR._sgn_usd(gain)} to gain and "
                f"{CR._sgn_usd(-risk)} at risk between them") in text
        assert 'class="cs-more cr-vw" data-vw="priced"' in block
    # every priced gate in the window is in the five or in what the line under them sums
    assert len(priced) == len(got) + len(rest)


def _strip_marks(strip):
    return [(int(g), float(x), float(u), float(d), n) for g, x, u, d, _h, n in re.findall(
        r'<a class="cs-mk(?: top)?" data-gate="(\d+)" title="[^"]*" style="left:([\d.]+)%;'
        r'--u:([\d.]+);--d:([\d.]+);--h:([\d.]+)"><i class="u"></i><i class="dn"></i>'
        r'(?:<b class="m">(\d)</b>)?</a>', strip)]


def test_the_part_of_a_miss_other_studies_hold_is_drawn_pale_on_the_strip(payload):
    """The bars hatch what a lone miss leaves standing. A stem all one red said the lone
    miss takes the lot: Biogen's litifilimab, 10.40 at risk of which a lone miss takes
    0.28."""
    rows = CR.readouts(payload)
    strip = CR.strip_html(rows, payload)
    held = {m[0]: float(m[1]) for m in re.findall(r'data-gate="(\d+)"[^>]*--h:([\d.]+)"', strip)}
    win = [r["gate"] for r in rows if r["gate"] is not None and not r["later"]]
    for g in win:
        want = (min(g["held_part"] / g["risk"], 1.0)
                if g["risk"] and g["held_part"] > 0.004 else 0.0)
        assert held[str(g["asset_id"])] == pytest.approx(want, abs=0.001)
    said = "The pale part of a miss is held while other Phase 3s run." in _visible(strip)
    assert said == any(v > 0 for v in held.values())


def test_the_strip_has_one_mark_a_priced_readout_at_its_date(payload):
    rows = CR.readouts(payload)
    strip = CR.strip_html(rows, payload)
    marks = _strip_marks(strip)
    win = [r for r in rows if r["gate"] is not None and not r["later"]]
    assert sorted(m[0] for m in marks) == sorted(r["gate"]["asset_id"] for r in win)
    by = {r["gate"]["asset_id"]: r for r in win}
    # one linear scale for both stems: a dollar up is as tall as a dollar down, and the
    # tallest on each side reaches the room the line leaves it or stops short of it
    axis, k, vmax = CR.strip_scale(rows)
    assert f'class="cs-plot" style="--ax:{axis:.3f}"' in strip
    assert CR.STRIP_AXIS_MIN <= axis <= CR.STRIP_AXIS_MAX
    assert max(u for _g, _x, u, _d, _n in marks) <= axis + 0.001
    assert max(d for _g, _x, _u, d, _n in marks) <= 1 - axis + 0.001
    assert (max(u for _g, _x, u, _d, _n in marks) == pytest.approx(axis, abs=0.001)
            or max(d for _g, _x, _u, d, _n in marks) == pytest.approx(1 - axis, abs=0.001))
    assert vmax == max(v for r in win for v in (r["gate"]["gain"], r["gate"]["risk"]) if v is not None)
    for gid, x, u, d, _n in marks:
        g = by[gid]["gate"]
        for got, leg in ((u, g["gain"]), (d, g["risk"])):
            want = 0.0 if not leg or leg <= 0 else max(leg * k, CR.STRIP_FLOOR)
            assert got == pytest.approx(want, abs=0.001)
        # the overdue stand left of today, everything dated from today on
        if by[gid]["group"] == CR.GROUP_OVERDUE:
            assert 0 < x < CR.STRIP_GUTTER
        else:
            assert CR.STRIP_GUTTER <= x <= 99.6
    # the five rows carry their number on their mark, and nothing else carries one
    top = [str(r["gate"]["asset_id"]) for r in CR._priced_by_size(rows)[:CR.TOP_ROWS]]
    assert {str(g): n for g, _x, _u, _d, n in marks if n} == {g: str(i) for i, g in enumerate(top, 1)}
    # no two dated marks on one another, in date order
    today = CV._today(payload)
    dated = sorted((r for r in win if r["group"] != CR.GROUP_OVERDUE),
                   key=lambda r: (r["sort"], r["drug"].lower()))
    xs = [next(x for g, x, *_ in marks if g == r["gate"]["asset_id"]) for r in dated]
    assert all(b - a >= CR.STRIP_GAP - 0.011 for a, b in zip(xs, xs[1:]) if b < 99.6)
    assert xs[0] >= CR._strip_x(CR._row_day(dated[0]), today) - 0.006
    text = _visible(strip)
    assert f"the tallest is {CV.usd(vmax)}" in text
    unpriced = sum(1 for r in rows if r["gate"] is None and not r["later"])
    assert f"The small ticks are the {unpriced} readouts with no value on file." in text
    assert "today" in text and "Q1 2027" in text


def test_the_strips_line_sits_where_the_largest_pass_and_miss_put_it():
    """Half way up, a Lilly strip was empty above the line: one miss takes 20.34 and the
    best pass adds 3.14. The line follows the two, inside limits that keep the small side
    readable, and the scale stays one for both."""
    lop = [_sum_row(1, 3.14, 20.34), _sum_row(2, 1.0, 0.5)]
    axis, k, vmax = CR.strip_scale(lop)
    assert axis == CR.STRIP_AXIS_MIN and vmax == 20.34
    assert 20.34 * k == pytest.approx(1 - axis) and 3.14 * k < axis
    even = [_sum_row(1, 4.0, 4.0)]
    axis, k, _ = CR.strip_scale(even)
    assert axis == 0.5 and 4.0 * k == pytest.approx(0.5)
    only_up = [_sum_row(1, 4.0, None)]
    axis, k, _ = CR.strip_scale(only_up)
    assert axis == CR.STRIP_AXIS_MAX and 4.0 * k == pytest.approx(axis)
    assert CR.strip_scale([_sum_row(1, None, None)]) == (0.5, 0.0, 0.0)


def test_the_strip_places_a_date_by_its_share_of_24_months():
    today = dt.date(2026, 10, 6)
    assert CR._strip_x(today, today) == CR.STRIP_GUTTER
    assert CR._strip_x(today + dt.timedelta(days=CR.WINDOW_DAYS), today) == CR.STRIP_END
    half = CR._strip_x(today + dt.timedelta(days=CR.WINDOW_DAYS // 2), today)
    assert half == pytest.approx((CR.STRIP_GUTTER + CR.STRIP_END) / 2, abs=0.07)
    # a month the registry gives without a day sits at its middle
    assert CR._row_day({"sort": (dt.date(2027, 3, 1), 32)}) == dt.date(2027, 3, 15)
    assert CR._row_day({"sort": (dt.date(2027, 3, 1), 30)}) == dt.date(2027, 3, 28)


def test_everything_else_is_one_link_from_the_summary(payload):
    rows = CR.readouts(payload)
    links = CR.links_html(payload, rows)
    n_priced = sum(1 for r in rows if r["gate"] is not None)
    assert f'data-vw="priced"' in links and f"Priced readouts {n_priced}" in _visible(links)
    assert f'data-vw="all"' in links and f"All readouts {len(rows)}" in _visible(links)
    for key, label, *_ in CR.index_items(payload, rows):
        assert f'data-more="{key}"' in links and label in _visible(links)
    # where every readout is unpriced the two lists are one, and one link is offered
    q = _no_stakes(payload)
    links = CR.links_html(q, CR.readouts(q))
    assert 'data-vw="priced"' not in links and 'data-vw="all"' in links


def test_the_summary_is_shown_and_hidden_by_the_frame_and_never_without_it():
    """The show and hide rules read data-on, which only the frame's script sets. Drawn
    inline with no click component, nothing is hidden and the list is still there."""
    css = re.sub(r"/\*.*?\*/", "", CSS.read_text(), flags=re.S)
    assert '.cx.cr-page[data-on="top"] .ca-body { display: none; }' in css.replace(
        '.cx.cr-page[data-on="top"] .cr-hd, .cx.cr-page[data-on="top"] .cr-top, ', "")
    assert '.cx.cr-page[data-on="priced"] .cs-sum, .cx.cr-page[data-on="all"] .cs-sum { display: none; }' in css
    hidden = re.findall(r"([^{}]+)\{[^{}]*display:\s*none[^{}]*\}", css)
    for sel in hidden:
        if ".cs-sum" in sel or ".ca-body" in sel or ".cr-hd" in sel:
            assert "[data-on=" in sel, sel
    frame = (FRONTEND / "components" / "catnav" / "index.html").read_text()
    assert 'page.setAttribute("data-on", view)' in frame
    assert 'page.getAttribute("data-view")' in frame



# ------------------------------------------------- the company's date beside the registry's
GUIDED_NOTE = "Topline data are expected in the fourth quarter of 2026."


def _guided(p, asset_id=1826, date="2026-12-31", confidence="quarter"):
    """The payload with one due gate given a company's date: AZD7798's study passed its
    registry date on 2026-08-10 with no result on file."""
    p = copy.deepcopy(p)
    g = next(g for g in p["gates"] if g["asset_id"] == asset_id)
    assert g["due"] and g["date"] == "2026-08-10"
    said = {"date": date, "confidence": confidence, "url": "https://www.sec.gov/x.htm",
            "note": GUIDED_NOTE}
    today = dt.date.fromisoformat(p["today"])
    g.update(registry_date=g["date"], date=date, guided=said,
             due=dt.date.fromisoformat(date) < today)
    return p, g


def test_a_guided_gate_leaves_overdue_and_prints_both_dates_in_the_list(payload):
    """The registry date passed in August; the company says the fourth quarter. The row is
    filed under that quarter, not under Overdue, and its date cell names both."""
    before = next(r for r in CR.readouts(payload) if r["gate"] and r["gate"]["asset_id"] == 1826)
    assert before["group"] == CR.GROUP_OVERDUE
    p, _g = _guided(payload)
    rows = CR.readouts(p)
    row = next(r for r in rows if r["gate"] and r["gate"]["asset_id"] == 1826)
    assert row["group"] == (2026, 4)
    assert _visible(row["when"]) == "co. Q4 · reg. 10 Aug"
    assert CV.OVERDUE_RULE in row["when_tip"] and "sec.gov" in row["when_tip"]
    assert "was 10 Aug 2026" in row["when_tip"]
    listed = CR.row_html(row, CR.scale(rows))
    assert 'class="c-date m two"' in listed
    assert CR.totals(rows, p)["n_overdue"] == CR.totals(CR.readouts(payload), payload)["n_overdue"] - 1
    _house_style(_visible(listed) + " " + row["when_tip"])


def test_the_summary_row_the_lead_and_the_strip_carry_both_dates(payload):
    p, _g = _guided(payload)
    rows = CR.readouts(p)
    row = next(r for r in rows if r["gate"] and r["gate"]["asset_id"] == 1826)
    full = _visible(CR.when_full(row))
    assert full == "company Q4 2026 · registry 10 Aug 2026"
    words = CR._when_words(row)
    assert words == "dated by the company to Q4 2026, by the registry to 10 Aug 2026"
    strip = CR.strip_html(rows, p)
    assert strip.count('class="cs-rg"') == 1
    assert "dashed tail" in strip and "overdue is judged on the company's" in _visible(strip)
    # The plain payload draws no tail and says nothing of one.
    plain = CR.strip_html(CR.readouts(payload), payload)
    assert "cs-rg" not in plain and "dashed tail" not in plain
    _house_style(_visible(strip))


def test_the_gates_card_names_both_dates_and_which_one_overdue_uses(payload):
    p, _g = _guided(payload)
    d = CV.dialog_parts(p, 1826)
    dates = _visible(d["dates"])
    assert "Company's date" in dates and "Q4 2026" in dates
    assert "Registry date" in dates and "10 Aug 2026" in dates and "passed" in dates
    assert CV.OVERDUE_RULE in dates
    assert 'href="https://www.sec.gov/x.htm"' in d["dates"] and GUIDED_NOTE in d["dates"]
    r = CV._gate(p, 1826)
    svg = CV.dates_svg(r, CV._today(p))
    assert 'class="co-ln"' in svg and "company Q4 2026" in svg and "registry 10 Aug" in svg
    assert CV.date_text(r) == ("co. Q4 2026", "")
    _house_style(dates)


def test_once_the_companys_own_date_passes_the_readout_is_overdue_again(payload):
    p, g = _guided(payload, date="2026-09-30", confidence="quarter")
    assert g["due"] is True
    rows = CR.readouts(p)
    row = next(r for r in rows if r["gate"] and r["gate"]["asset_id"] == 1826)
    assert row["group"] == CR.GROUP_OVERDUE
    assert "overdue" in _visible(CR.when_full(row)) and "company Q3 2026" in _visible(CR.when_full(row))
    assert row["when_tip"].startswith("Past the company's own date")
    late = [r for r in rows if r["group"] == CR.GROUP_OVERDUE]
    assert "or the company's own where it gave one" in _visible(CR._group_head(CR.GROUP_OVERDUE, late))
    plain = [r for r in CR.readouts(payload) if r["group"] == CR.GROUP_OVERDUE]
    assert "company" not in _visible(CR._group_head(CR.GROUP_OVERDUE, plain))
    assert CV.date_text(CV._gate(p, 1826)) == ("co. Q3 2026", "due")


def test_a_readout_on_no_priced_gate_shows_both_dates_on_its_row_and_card(payload):
    p = copy.deepcopy(payload)
    today = dt.date.fromisoformat(p["today"])
    e = next(e for e in p["events"] if e.get("nct") and not e.get("priced")
             and CV.day_or_month(e.get("date"))[0] and CV.day_or_month(e["date"])[0] > today)
    e.update(registry_date="2026-09-27", date="2026-12-31", confidence="month",
             guided={"date": "2026-12-31", "confidence": "month",
                     "url": "https://www.sec.gov/y.htm", "note": GUIDED_NOTE})
    row = next(r for r in CR.readouts(p) if r["kind"] == "event" and r["id"] == str(e["id"]))
    assert "co." in row["when"] and "Dec" in row["when"] and "27 Sep" in row["when"]
    card, _offer = CR.readout_card(p, e["id"])
    seen = _visible(card)
    assert "Company's date" in seen and "Dec 2026" in seen
    assert "Registry date" in seen and "27 Sep 2026" in seen and CV.OVERDUE_RULE in seen
    _house_style(seen)


def test_a_companys_period_prints_as_the_period_it_named():
    period = lambda d, c, **k: CV.guided_period({"date": d, "confidence": c}, **k)  # noqa: E731
    assert period("2026-12-31", "month") == "Dec 2026"
    assert period("2026-12-31", "quarter") == "Q4 2026"
    assert period("2027-06-30", "half") == "H1 2027"
    assert period("2027-12-31", "half", year=False) == "H2"
    assert period("2027-08-31", "mid") == "mid-2027" and period("2027-12-31", "year") == "2027"
    assert period("2027-03-10", "confirmed") == "10 Mar 2027"
    assert CV.registry_day("2026-10") == "Oct 2026" and CV.registry_day("2026-09-27") == "27 Sep 2026"
    assert CV.both_dates({"registry_date": "2026-09-27"}) == ""


# ------------------------------------------------------------- odds and the calibration line
CALIBRATION = {"edge_shown": False,
               "line": "Not an edge: on 13 resolved gates the book's gate odds scored Brier "
                       "0.20 against 0.18 for a constant (2026-12-24)."}


def test_the_value_at_stake_is_shown_with_the_calibration_line(payload):
    """R7: a stake is the model's arithmetic until the book's gate odds are shown to beat
    a constant, and every place the tab sums or ranks stakes says so in one line."""
    p = {**payload, "calibration": CALIBRATION}
    assert CALIBRATION["line"] in _visible(CV.header_html(p))
    rows, t = CR.readouts(p), None
    t = CR.totals(rows, p)
    assert CALIBRATION["line"] in _visible(CR.header_html(p, t))
    if CR.top_rows_html(rows, t):
        assert CALIBRATION["line"] in _visible(CR.summary_html(p, rows, t))
    # A payload with no record still never reads as an edge.
    bare = {k: v for k, v in payload.items() if k != "calibration"}
    assert "Not an edge" in _visible(CV.header_html(bare))


def test_odds_print_to_two_figures_and_a_pair_sums_to_a_hundred():
    assert CV.prob(0.46036) == "46%" and CV.prob(0.0533) == "5.3%"
    assert CV.prob(None) == CV.NO_DATA
    for p, pair in ((0.96, ("96%", "4%")), (0.578, ("58%", "42%")), (0.053, ("5.3%", "94.7%")),
                    (0.995, ("100%", "0%")), (None, (CV.NO_DATA, CV.NO_DATA))):
        assert CV.odds_pair(p) == pair, p
    described = {"p_gate": 0.531, "p_gate_odds": {"short": "53% (47-60%)"}}
    assert CV.gate_odds(described) == "53% (47-60%)"
    assert CV.gate_odds({"p_gate": 0.531}) == "53%"
