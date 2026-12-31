"""The Footprint tab's front end: the frame's rules, its wrapper, and the tab in the app.

Every mark, label, figure and panel the frame draws is worked out in its scripts, and their
tests live beside their invented page in ``frontend/tests/footprint``. They run under
``node --test``, as the Comps frame's do. The same rules then run over the real page of every
company the registers name, with every plant, medicine, trial and step opened, because an
invented page cannot miss a key the real one lacks. A machine without node skips both. The app
tests need the API on localhost:8000 (or ER_API_BASE) and are skipped without it.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

import pytest

import footprint
from test_company_home import opens  # noqa: F401  (a fixture: the app, opened on a tab)
from test_footprint import conn, page, path  # noqa: F401  (fixtures: the pilot's small book)
from test_footprint_trials import book as trial_book  # noqa: F401  (a fixture: one with trials)

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
FRAME = FRONTEND / "components" / "footprint"
NODE = shutil.which("node")
TESTS = "frontend/tests/footprint/*.test.js"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import footprint_page as FP  # noqa: E402
from components import footprint as frame  # noqa: E402

needs_node = pytest.mark.skipif(NODE is None, reason="node not installed")


# --- the frame's rules --------------------------------------------------------------------

@needs_node
def test_the_frames_rules():
    assert list(ROOT.glob(TESTS)), f"no JavaScript tests match {TESTS}"
    result = subprocess.run([NODE, "--test", TESTS], cwd=ROOT, capture_output=True,
                            text=True, timeout=120)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]


@needs_node
def test_the_rules_run_over_every_real_page(page, trial_book, tmp_path):  # noqa: F811
    """Every view, medicine, trial and filter of every company with a site, and what each draws."""
    book = footprint.load()
    tickers = sorted({r["ticker"] for r in book["roles"]} & {c[1] for c in _companies()})
    assert {"BMRN", "KRYS", "LEGN", "VKTX", "REGN", "INCY"} <= set(tickers)
    pages = {t: page(t) for t in tickers + ["ZZNR"]}
    for day in ("2024-12-31", "2026-06-30"):          # before the tariff, and before most records
        pages |= {f"{t} on {day}": page(t, as_of=day) for t in tickers}
    for t in ("BMRN", "KRYS", "LEGN", "VKTX", "ZZNR", "JNJ"):
        pages[f"{t}, with trials"] = footprint.for_company(trial_book[0], t, root=trial_book[1])
    where = tmp_path / "pages.json"
    where.write_text(json.dumps(pages, allow_nan=False), encoding="utf-8")
    result = subprocess.run([NODE, "frontend/tests/footprint/real_pages.js", str(where)],
                            cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
    assert json.loads(result.stdout)["states"] > 200


def _companies():
    from test_footprint import COMPANIES
    return COMPANIES


# --- what the page hands the frame ----------------------------------------------------------

def test_every_token_the_sheet_reads_is_handed_across():
    """An iframe inherits no custom property, so one left out is a colour that never shows. What
    the sheet does not make itself comes from the terminal, or from a script that measures it."""
    sheet = (FRAME / "styles.css").read_text(encoding="utf-8")
    scripts = "\n".join(f.read_text(encoding="utf-8") for f in sorted(FRAME.glob("*.js")))
    made = set(re.findall(r"(?:^|[{;\s])--([a-z0-9-]+)\s*:", sheet))
    put = set(re.findall(r"--([a-z]+)(?::|\", )", scripts))
    read = set(re.findall(r"var\(--([a-z0-9-]+)", sheet))
    asked = read - made - put
    assert asked <= set(FP.FRAME_TOKENS), sorted(asked - set(FP.FRAME_TOKENS))
    assert not put - read, f"a script sets what no rule reads: {sorted(put - read)}"
    assert not put & set(FP.FRAME_TOKENS), "a script would paint over the terminal's own"
    assert all(FP.FRAME_TOKENS.values())


def test_the_frame_fetches_nothing_from_the_network():
    """It opens with no connection, and nothing about the reader leaves the machine."""
    for file in sorted(FRAME.rglob("*")):
        if file.suffix not in (".js", ".html", ".css") or "vendor" in file.parts:
            continue
        text = file.read_text(encoding="utf-8")
        loaded = re.findall(r"(?:src|href)=\"(https?:[^\"]+)|url\((https?:[^)]+)\)|"
                            r"(?:fetch|import)\(\s*[\"'`](https?:[^\"'`]+)", text)
        assert not loaded, (file.name, loaded)
    for name in re.findall(r"(?:src|href)=\"\./([^\"]+)", (FRAME / "index.html").read_text()):
        assert (FRAME / name).exists(), name


def test_the_wrapper_sends_strict_json_and_a_digest_of_it():
    assert frame.digest({"a": 1, "b": [2]}) == frame.digest({"b": [2], "a": 1})
    assert frame.digest({"a": 1}) != frame.digest({"a": 2})
    with pytest.raises(ValueError):
        frame.digest({"a": float("nan")})


# --- what a click asks for ------------------------------------------------------------------

@pytest.mark.parametrize("value, want", [
    ({"action": "open", "ticker": "INCY", "nonce": "1"},
     {"ticker": "INCY", "tab": "Footprint", "set": {}}),
    ({"action": "goto", "ticker": "BMRN", "tab": "Forecast", "asset": 93, "nonce": "1"},
     {"ticker": "BMRN", "tab": "Forecast",
      "set": {"fc_open_BMRN": {"asset": 93}, "fc_pick_BMRN": 93}}),
    ({"action": "goto", "ticker": "BMRN", "tab": "Portfolio", "asset": 93, "nonce": "1"},
     {"ticker": "BMRN", "tab": "Portfolio", "set": {"profile_asset": 93}}),
    ({"action": "goto", "ticker": "BMRN", "tab": "Holdings", "asset": 93, "nonce": "1"}, None),
    ({"action": "open", "ticker": "INCY", "nonce": "taken"}, None),   # acted on already
    ({"action": "open", "ticker": "INCY"}, None),
    (None, None),
])
def test_a_click_opens_one_place_once(value, want):
    assert FP.where_to(value, "taken") == want


def test_the_keys_a_click_sets_are_the_ones_the_app_reads():
    source = (FRONTEND / "streamlit_app.py").read_text(encoding="utf-8")
    assert 'return f"fc_open_{ticker}"' in source
    assert 'pick_key = f"fc_pick_{ticker}"' in source
    assert 'st.session_state.get("profile_asset")' in source


# --- the tab in the app ---------------------------------------------------------------------

def _api() -> str:
    return os.getenv("ER_API_BASE", "http://localhost:8000")


def _api_up() -> bool:
    try:
        with urllib.request.urlopen(_api() + "/health", timeout=3):
            pass
        with urllib.request.urlopen(_api() + "/companies/BMRN/footprint", timeout=20):
            return True
    except (urllib.error.URLError, OSError):
        return False


needs_api = pytest.mark.skipif(not _api_up(), reason="no API with this tab's read on 8000")


def _args(test) -> dict:
    found = [n for n in test.get("component_instance")
             if n.proto.component_name == "components.footprint.footprint"]
    assert len(found) == 1, f"{len(found)} footprint frames"
    return json.loads(found[0].proto.json_args,
                      parse_constant=lambda s: pytest.fail(f"{s} in the frame's args"))


@needs_api
def test_the_tab_draws_the_open_company_beside_its_portfolio(opens):  # noqa: F811
    test = opens(FP.TAB, ticker="BMRN")
    # The Portfolio tab holds tabs of its own, which count where every tab is drawn.
    beside = [t.label for t in test.tabs if t.label in ("Portfolio", FP.TAB, "Catalysts")]
    assert beside == ["Portfolio", FP.TAB, "Catalysts"]
    args = _args(test)
    assert args["page"]["ticker"] == "BMRN" and args["page"]["sites"]
    assert args["digest"] == frame.digest(args["page"])
    # A shared plant may link to any covered company, whichever engine it is on.
    assert {"AZN", "INCY", "KRYS", "VKTX"} <= set(args["openable"])


@needs_api
def test_a_past_date_reads_the_registers_as_they_stood(opens):  # noqa: F811
    test = opens(FP.TAB, {"asof_date": "2026-12-20"}, ticker="BMRN")
    past = _args(test)["page"]
    assert past["past"] is True and past["as_of"] == "2026-12-20"
    assert any("HISTORICAL MODE" in m.value for m in test.markdown)


@needs_api
def test_a_click_on_a_shared_plants_company_opens_it(opens):  # noqa: F811
    test = opens(FP.TAB, ticker="REGN")
    test.session_state["_uv_goto"] = {"ticker": "INCY", "tab": FP.TAB}
    test.run()
    assert not test.exception, test.exception
    assert test.session_state["company_pick"] == "INCY"
    assert _args(test)["page"]["ticker"] == "INCY"
