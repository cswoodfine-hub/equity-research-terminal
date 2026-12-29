"""The Forecast tab's widgets, driven server-side through Streamlit's AppTest.

The what-if sliders are the app's first interactive recompute surface, and a browser
cannot reliably drive a BaseWeb slider with synthetic input, so the widget logic is
tested where it runs: the app script executed in-process, the slider set by key, and
the rendered markdown inspected for the tiles the variation should produce.

Needs the API on localhost:8000 (or ER_API_BASE); skipped when it is not up, so the
suite stays green on a machine that has not started the server.
"""

import functools
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
APP = FRONTEND / "streamlit_app.py"


def _api_up() -> bool:
    base = os.getenv("ER_API_BASE", "http://localhost:8000")
    try:
        with urllib.request.urlopen(base + "/health", timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


pytestmark = pytest.mark.skipif(not _api_up(), reason="API not running on 8000")


@pytest.fixture(scope="module", autouse=True)
def the_older_page():
    """These drive the page ``forecast_tab_page`` replaced, which still stands behind its
    switch and draws a company with no company forecast."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("ER_FORECAST_PAGE", "0")
        yield


@functools.lru_cache(maxsize=None)
def _asset_id(name: str) -> int:
    """Vertex's own id for a product, read from the book rather than written down here.

    These were constants, and rebuilding the database moved them: Casgevy's row went
    from 371 to 423 and 371 became a Merck vaccine, so the fixture handed the picker an
    id Vertex does not offer and the page died formatting it. A row id is the database's
    to choose, so the test asks for it by the name a reader would use. Called inside a
    fixture or a test, never at import, so a machine with no API still collects.
    """
    base = os.getenv("ER_API_BASE", "http://localhost:8000")
    with urllib.request.urlopen(base + "/companies/VRTX/forecast", timeout=10) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    for group in ("pickable", "partnered"):
        for row in payload.get(group) or []:
            if (row.get("name") or "").strip().lower() == name.lower():
                return row["asset_id"]
    raise AssertionError(f"{name} is not in Vertex's forecast picker")


def _patch_button_group_serialisation():
    """Work around a Streamlit AppTest defect, not an app one.

    ButtonGroup.indices iterates ``self.value``, and for a single-select
    segmented_control the session value is a plain string, so it iterates characters
    and every rerun dies on the first segmented control in the app. Rebuilt here to
    treat a scalar as one value and to compare against the option protos' content,
    which is what the real frontend sends.
    """
    from streamlit.testing.v1 import element_tree

    def indices(self):
        values = self.value
        if values is None:
            return []
        if not isinstance(values, (list, tuple)):
            values = [values]
        labels = [getattr(o, "content", o) for o in self.options]
        out = []
        for v in values:
            label = self.format_func(v) if self.format_func else v
            label = getattr(label, "content", label)
            if label in labels:
                out.append(labels.index(label))
        return out

    element_tree.ButtonGroup.indices = property(indices)


@pytest.fixture(scope="module")
def app():
    from streamlit.testing.v1 import AppTest

    _patch_button_group_serialisation()
    if str(FRONTEND) not in sys.path:
        sys.path.insert(0, str(FRONTEND))
    test = AppTest.from_file(str(APP), default_timeout=120)
    test.query_params["ticker"] = "VRTX"
    test.run()
    # Pick Casgevy explicitly. Vertex used to have one modelled asset and now has four,
    # so whichever the picker defaults to is not something these assertions should rest
    # on: they are about the sliders, not about the ordering of a list.
    # Set the widget's real value rather than driving the picker. AppTest reports a
    # selectbox's formatted labels as its options and hands whatever is selected straight
    # back to format_func, so both set_value("Casgevy") and select_index raise KeyError
    # against a format function keyed on asset ids. Session state holds what the app
    # itself holds, which is the id.
    test.session_state["fc_pick_VRTX"] = _asset_id("Casgevy")
    # The workbench is the asset's card, opened from a row of the page; the session key a
    # click sets is set here.
    test.session_state["fc_open_VRTX"] = {"asset": _asset_id("Casgevy")}
    test.run()
    return test


# Casgevy. Vertex used to have one modelled asset and now has four, so which one the
# picker defaults to is not something these assertions should rest on.


def _slider(app, name):
    key = f"fc_wi_{name}_VRTX_{_asset_id('Casgevy')}"
    matches = [s for s in app.slider if s.key == key]
    assert matches, f"slider {key} not rendered"
    return matches[0]


def _base_rnpv(app) -> str:
    """The base rNPV as the tab prints it. Read from the page rather than pinned: the
    discount rate is the market's on the day (fetchers/rates_fred.py), so a figure
    written into a test would fail every time the ten-year Treasury moved."""
    import re
    body = " ".join(str(m.value) for m in app.markdown)
    found = re.search(r"([1-9][0-9,]*\.[0-9])", body)
    assert found, "no valuation on the tiles"
    return found.group(1)


def test_the_tab_renders_the_sliders_at_base_values(app):
    assert not app.exception
    assert _slider(app, "volume").value == 1.0
    wacc = _slider(app, "wacc").value
    assert 5.0 < wacc < 20.0                         # a percent, at the market's rate
    assert _slider(app, "pos").value == pytest.approx(0.8075, abs=1e-4)
    body = " ".join(str(m.value) for m in app.markdown)
    assert _base_rnpv(app)                           # a valuation on the tiles
    assert "vs base" not in body            # no delta badge at rest


def test_a_product_with_a_verdict_never_says_it_has_none(app):
    """The "No verdict" state hung off the granular success-rate test rather than the
    verdict, so every product without a granular rate printed it under its own drivers."""
    body = " ".join(str(m.value) for m in app.markdown)
    assert "What it rests on".lower() in body.lower() or "rests on" in body
    assert "No verdict" not in body


def test_moving_the_volume_slider_retells_the_page_itself(app):
    """No separate section: the revenue chart and the valuation tiles are the display,
    and a moved slider changes them, base kept as a muted reference line."""
    _slider(app, "volume").set_value(0.7)
    app.run()
    assert not app.exception
    body = " ".join(str(m.value) for m in app.markdown)
    # Less volume is less value, and the tab says by how much against the base.
    assert "vs base" in body and "-" in body
    charts = " ".join(str(m.value) for m in app.markdown if "svg" in str(m.value))
    assert "varied" in charts and "base" in charts  # overlay on the top chart


def test_the_reset_button_returns_the_tab_to_rest(app):
    key = f"fc_wi_reset_VRTX_{_asset_id('Casgevy')}"
    buttons = [b for b in app.button if b.key == key]
    assert buttons
    buttons[0].click()
    app.run()
    assert not app.exception
    assert _slider(app, "volume").value == 1.0
    body = " ".join(str(m.value) for m in app.markdown)
    assert _base_rnpv(app)
    assert "vs base" not in body


def test_the_catalysts_tab_prices_the_casgevy_readout(app):
    """Read-only: the tab's own read holds Casgevy's gate, and its fork prints both legs.

    Until 2026-12-29 this looked for "0.95" and "0.40" anywhere on the page. The tab prints
    them as percentages; what it found was a font size in the stylesheet and a figure in
    the Financials table."""
    import catalysts_view as CV
    body = " ".join(str(m.value) for m in app.markdown)
    assert "At stake" in body or "AT STAKE" in body
    assert "swing" in body
    base = os.getenv("ER_API_BASE", "http://localhost:8000")
    with urllib.request.urlopen(base + "/companies/VRTX/catalysts/view", timeout=30) as resp:
        rows = CV.gate_rows(json.loads(resp.read().decode("utf-8")))
    gate = next(r for r in rows if r["asset_id"] == _asset_id("Casgevy"))
    fork = CV.fork_svg(gate)
    assert gate["pos_failure"] < gate["pos_success"]
    assert CV.prob(gate["pos_success"]) in fork and CV.prob(gate["pos_failure"]) in fork


# --- The franchise handle ---------------------------------------------------
#
# Alyftrek and Trikafta are one pool. Every number on either is read off a filing except
# one: the share Alyftrek settles at once the switch is done. That is the only judgement
# in the pair, so the tab gives it a slider and nothing else.



@pytest.fixture(scope="module")
def franchise_app():
    from streamlit.testing.v1 import AppTest

    _patch_button_group_serialisation()
    if str(FRONTEND) not in sys.path:
        sys.path.insert(0, str(FRONTEND))
    test = AppTest.from_file(str(APP), default_timeout=120)
    test.query_params["ticker"] = "VRTX"
    test.run()
    test.session_state["fc_pick_VRTX"] = _asset_id("Alyftrek")
    test.session_state["fc_open_VRTX"] = {"asset": _asset_id("Alyftrek")}
    test.run()
    return test


def _plateau(app):
    key = f"share_plateau_VRTX_{_asset_id('Alyftrek')}"
    matches = [s for s in app.slider if s.key == key]
    assert matches, f"slider {key} not rendered"
    return matches[0]


def test_a_franchise_member_gets_a_settling_share_slider(franchise_app):
    assert not franchise_app.exception
    assert _plateau(franchise_app).value == pytest.approx(90.0)


def test_the_first_year_does_not_move_with_the_plateau(franchise_app):
    """FY2026 is guided and half reported. The slider re-solves the ramp around it rather
    than through it, so the one year the model already knows stays put."""
    body = " ".join(str(m.value) for m in franchise_app.markdown)
    assert "2,308" in body or "2,309" in body
    _plateau(franchise_app).set_value(60.0).run()
    moved = " ".join(str(m.value) for m in franchise_app.markdown)
    assert "2,308" in moved or "2,309" in moved
    _plateau(franchise_app).set_value(90.0).run()


def test_a_product_that_is_not_in_a_franchise_has_no_such_slider(app):
    assert not [s for s in app.slider if s.key == f"share_plateau_VRTX_{_asset_id('Casgevy')}"]


# --- The page ---------------------------------------------------------------
#
# Two parts, the company and its assets, as charts the reader changes. The workbench is
# not on the page until a row is clicked.


@pytest.fixture(scope="module")
def page():
    from streamlit.testing.v1 import AppTest

    _patch_button_group_serialisation()
    if str(FRONTEND) not in sys.path:
        sys.path.insert(0, str(FRONTEND))
    test = AppTest.from_file(str(APP), default_timeout=120)
    test.query_params["ticker"] = "VRTX"
    test.run()
    return test


def _sections(app) -> list:
    import re
    body = " ".join(str(m.value) for m in app.markdown)
    return re.findall(r'class="sec-label">([^<]+)<', body)


def test_the_page_shows_one_view_at_a_time_and_no_workbench(page):
    """The company or its assets, chosen at the head of the page, and neither scrolled
    past to reach the other. The workbench is on neither until a row is clicked."""
    assert not page.exception
    labels = _sections(page)
    for want in ("The company over time", "What the value is made of",
                 "What it depends on"):
        assert want in labels, (want, labels)
    assert "Assets compared" not in labels and "Assets over time" not in labels
    assert not [s for s in page.slider if (s.key or "").startswith("fc_wi_")]
    assert "Levers" not in labels

    part = next(c for c in page.button_group if c.key == "fcb_part_VRTX")
    part.set_value("assets").run()
    assert not page.exception
    labels = _sections(page)
    assert "Assets compared" in labels and "Assets over time" in labels
    assert "The company over time" not in labels
    assert not [s for s in page.slider if (s.key or "").startswith("fc_wi_")]
    body = " ".join(str(m.value) for m in page.markdown)
    assert "assets valued" in body and "next gate" in body

    # the chart beside the ranked rows switches to two measures against each other
    chart = next(c for c in page.button_group if c.key == "fcb_aview_VRTX")
    chart.set_value("pair").run()
    assert not page.exception
    assert any("against" in label for label in _sections(page))
    next(c for c in page.button_group if c.key == "fcb_aview_VRTX").set_value("time").run()
    next(c for c in page.button_group if c.key == "fcb_part_VRTX").set_value("company").run()
    assert "The company over time" in _sections(page)


def test_a_choice_redraws_the_company_chart(page):
    def chart():
        return next(str(m.value) for m in page.markdown
                    if "the company over time" in str(m.value))

    before = chart()
    assert "Products on sale" in before and "Launches the research buys" in before
    control = next(c for c in page.button_group if c.key == "fcb_measure_VRTX")
    control.set_value("capex").run()
    assert not page.exception
    after = chart()
    assert after != before and "Plant upkeep" in after
    control = next(c for c in page.button_group if c.key == "fcb_measure_VRTX")
    control.set_value("revenue").run()


def test_a_block_that_left_the_page_opens_as_a_card(page):
    button = next(b for b in page.button if b.key == "fcb_more_range_VRTX")
    button.click().run()
    assert not page.exception
    assert "Fair value range" in _sections(page)
    page.session_state["fc_open_VRTX"] = None
    page.run()
    assert "Fair value range" not in _sections(page)
