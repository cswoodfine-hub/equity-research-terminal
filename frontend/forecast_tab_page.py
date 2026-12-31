"""The Forecast tab, drawn: the company on one screen, and an asset's card over it.

``forecast_tab_view`` turns the terminal's own reads into the page's payload and one asset's
into its card; ``components/forecasttab`` draws both. This module fetches them, passes them
on and does what the page asks for: an asset opened, a slider moved, an input edited, a
workbook built.

A read that has not answered in a few seconds is left off the page, which says so in that
panel and asks again by itself. Nothing here computes a figure: a moved slider goes through
the same what-if read the page before it used, and an edit through the same editor.

The page it replaced on 2026-12-29 is drawn with ``ER_FORECAST_PAGE=0``, for a company with no
company forecast, and wherever this one cannot be built.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import traceback
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from html import escape

import streamlit as st
from streamlit.errors import StreamlitAPIException
from streamlit.runtime.scriptrunner import RerunException, add_script_run_ctx, get_script_run_ctx

import forecast_tab_view as V
import odds_text as OT
import revision

# Bumped when the page's layout changes, for a server that holds the module in memory.
REVISION = 1
READ_S = 180         # what any one read may take before it is given up
BOARD_S = 4          # what the page waits for its own reads before it is drawn without them
CARD_S = 1.5         # what an opened card waits for the reads behind its first figures
AGAIN_S = 5          # what either waits once it is asking again
FAILED = (urllib.error.URLError, OSError, ValueError)


def on() -> bool:
    return os.getenv("ER_FORECAST_PAGE", "1") != "0"


# ------------------------------------------------------------------------------- reads
class _Stale(Exception):
    """Carries an answer the API gave from before the book moved. An exception is never
    held, so it is shown once and asked for again."""

    def __init__(self, payload):
        super().__init__("an answer from before the book moved")
        self.payload = payload


@st.cache_data(ttl=300, show_spinner=False)
def _get(api_base: str, path: str, book=None):
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=READ_S) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
        if (resp.headers.get("x-cache") or "").lower() == "stale":
            raise _Stale(payload)
        return payload


def _together(api_base: str, paths: dict, seconds: float) -> tuple:
    """({name: answer}, names still to come) for the reads that came back in ``seconds``.
    One that failed is None. One still running is left out, and its answer is held for the
    next ask; one answered from before the book moved is given, and still to come."""
    context, book = get_script_run_ctx(), revision.current(api_base)

    def one(path):
        add_script_run_ctx(ctx=context)
        try:
            return _get(api_base, path, book), False
        except _Stale as exc:
            return exc.payload, True
        except FAILED:
            return None, False

    pool = ThreadPoolExecutor(max_workers=8)
    asked = {pool.submit(one, path): name for name, path in paths.items()}
    done, _ = wait(asked, timeout=seconds)
    pool.shutdown(wait=False, cancel_futures=True)
    got = {asked[f]: f.result() for f in done}
    return ({k: v for k, (v, _old) in got.items()},
            [k for k in paths if k not in got or got[k][1]])


def _company(ticker: str, read: str) -> str:
    return f"/companies/{urllib.parse.quote(ticker)}/{read}"


# --------------------------------------------------------------------------- the page
def board_payload(api_base: str, ticker: str, board: dict, others: list, kit,
                  seconds: float) -> dict:
    paths = {k: _company(ticker, v) for k, v in V.READS.items()}
    paths["catalysts"] = f"/catalysts?ticker={urllib.parse.quote(ticker)}&within_days=7300"
    got, late = _together(api_base, paths, seconds)
    return {**V.board(board, got, today=dt.date.today(), span=kit.lever_span, others=others),
            "late": late}


# --------------------------------------------------------------------- one asset's card
def _gate_html(verdict, dev, kit) -> str:
    """The Next gate block as the page before drew it, its picture left out: the card
    already draws the three figures the picture held."""
    summary = kit.gate_summary(verdict or {}, dev)
    if not summary:
        return ""
    lines = kit.gate_lines(summary) + [OT.caveat(summary.get("calibration"))]
    parts = [kit.gate_table_html(kit.gate_rows(summary)),
             "".join(f'<div class="byline">{escape(line)}</div>' for line in lines)]
    for title, html in (("After later trial costs", kit.gate_ladder_html(dev)),
                        ("Trials and sources", kit.gate_studies_html(dev))):
        if html:
            parts.append(f"<details><summary>{title}</summary>{html}</details>")
    return "".join(parts)


def _cik(api_base: str, ticker: str):
    try:
        rows = _get(api_base, "/companies", revision.current(api_base))
    except _Stale as exc:
        rows = exc.payload
    except FAILED:
        return None
    return next((r.get("cik") for r in rows or [] if r.get("ticker") == ticker), None)


def card_payload(api_base: str, ticker: str, want: dict, kit) -> dict:
    """The card for ``want`` ({id, scenario, moved, ...}), with whatever has answered."""
    asset, scenario = int(want["id"]), want.get("scenario") or "base"
    head = {"id": asset, "scenario": scenario}
    path = _company(ticker, f"forecast/{asset}")
    case = f"?scenario={scenario}"
    detail, late = _together(api_base, {"detail": path + case}, READ_S)
    detail = detail.get("detail")
    if not isinstance(detail, dict):
        return {**head, "failed": True}
    if want.get("quiet"):
        return {**head, **V.asset(detail, {}, scenario=scenario, cik=_cik(api_base, ticker))}
    paths = {"changes": f"/model-changes?asset_id={asset}&limit=40"}
    if detail.get("ok"):
        paths.update(verdict=f"{path}/verdict{case}", cash=f"{path}/cash-profile{case}",
                     price=f"{path}/sensitivity{case}&preset=price",
                     loe=f"{path}/sensitivity{case}&preset=loe", demand=f"{path}/demand",
                     dev=f"{path}/development")
    got, more = _together(api_base, paths, AGAIN_S if want.get("again") else CARD_S)
    out = V.asset(detail, got, scenario=scenario, cik=_cik(api_base, ticker),
                  gate_html=_gate_html(got.get("verdict"), got.get("dev"), kit),
                  medicare_html=(kit.medicare_html(got["demand"]) or ""
                                 if got.get("demand") else ""))
    out["late"] = late + more
    moved = want.get("moved") or {}
    if moved and detail.get("ok"):
        words = V.sent(moved, out["sliders"], detail["result"].get("net_price"))
        answer, slow = _together(api_base, {
            "whatif": f"{path}/whatif{case}&{urllib.parse.urlencode(words)}"}, READ_S)
        out["varied"] = {**(V.varied(answer.get("whatif"), out["shares"]) or {}), "for": moved}
        out["late"] += slow
    if want.get("ask"):
        out["open"] = want["ask"]
    return {**head, **out}


def _workbook(api_base: str, ticker: str, asset: int, scenario: str, nonce: str) -> dict:
    """The asset's forecast as the workbook the API builds, for the page to hand over."""
    path = _company(ticker, f"forecast/{asset}")
    try:
        with urllib.request.urlopen(api_base.rstrip("/") + f"{path}/export.xlsx"
                                    f"?scenario={scenario}", timeout=READ_S) as resp:
            body = base64.b64encode(resp.read()).decode("ascii")
        name = str(_together(api_base, {"d": f"{path}?scenario={scenario}"}, READ_S)[0]["d"]["name"])
    except (*FAILED, KeyError, TypeError):
        return {"nonce": nonce, "name": "", "b64": None}
    clean = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")
    return {"nonce": nonce, "name": f"{clean or 'asset'}_forecast.xlsx", "b64": body}


# ----------------------------------------------------------------------- what is asked
def _act(api_base: str, ticker: str, asked, held: dict, kit) -> bool:
    """Do what the page asked for, once. True when there is something new to draw."""
    if not isinstance(asked, dict) or asked.get("nonce") in (None, held.get("nonce")):
        return False
    held["nonce"] = asked["nonce"]
    held.pop("file", None)
    held["again"] = bool(asked.get("again"))
    scenario = asked.get("scenario") if asked.get("scenario") in ("base", "bear", "bull") else "base"
    if asked.get("card") is not None:
        was = held.get("card") or {}
        same = was.get("id") == asked["card"] and was.get("scenario") == scenario
        held["card"] = {"id": asked["card"], "scenario": scenario, "quiet": asked.get("quiet"),
                        "again": asked.get("again"), "moved": was.get("moved") if same else None}
    elif isinstance(asked.get("vary"), dict):
        v = asked["vary"]
        held["card"] = {"id": v.get("id"), "scenario": v.get("scenario") or "base",
                        "moved": v.get("moved") or None}
    elif asked.get("edit") is not None:
        held["edit"] = {"id": asked["edit"], "scenario": scenario}
    elif asked.get("excel") is not None:
        held["file"] = _workbook(api_base, ticker, asked["excel"], scenario, asked["nonce"])
    elif asked.get("peers"):
        st.session_state[kit.open_key(ticker)] = {"more": "peers"}
    elif asked.get("old") is not None:
        st.session_state[kit.open_key(ticker)] = {"asset": asked["old"]}
        st.session_state[f"fc_pick_{ticker}"] = asked["old"]
    elif asked.get("closed"):
        held.pop("card", None)
    return True


def _edit(api_base: str, ticker: str, held: dict, kit) -> None:
    """The asset's inputs, editable: the grid, the workbook coming back, and the two
    pickers a launch with no uptake of its own is drawn with."""
    want = held["edit"]
    asset, scenario = int(want["id"]), want["scenario"]

    def close():
        held.pop("edit", None)

    @st.dialog("Edit an input", width="large", on_dismiss=close)
    def _body():
        got, _late = _together(api_base, {
            "d": _company(ticker, f"forecast/{asset}") + f"?scenario={scenario}"}, READ_S)
        detail = got.get("d")
        if not isinstance(detail, dict):
            st.warning("The inputs did not load. Close this and try again.")
            return
        st.caption(f"{detail.get('name') or 'This asset'}, {scenario} case. A save is kept in "
                   "the change log.")
        rows, result = detail.get("assumptions") or [], detail.get("result") or {}
        before = _book(api_base)
        try:
            if not detail.get("ok"):
                kit.curve_shaper(api_base, ticker, asset, scenario, detail.get("missing") or [])
            elif str(result.get("curve_basis") or "").startswith("placeholder"):
                kit.curve_shaper(api_base, ticker, asset, scenario, [])
            if result.get("mode") == "franchise":
                kit.share_shaper(api_base, ticker, asset, scenario, result)
            kit.editor(api_base, ticker, asset, scenario, rows)
            kit.importer(api_base, ticker, asset, scenario, rows)
        except RerunException:
            # A save reruns the page and moves the book; a click inside only reruns.
            if _book(api_base) != before:
                close()
            raise

    _body()


def _book(api_base: str):
    """The book's revision as it stands this moment, never the held one."""
    try:
        with urllib.request.urlopen(f"{api_base.rstrip('/')}/book/revision", timeout=2) as resp:
            return json.loads(resp.read().decode("utf-8")).get("revision")
    except FAILED:
        return None


# ----------------------------------------------------------------------------- the tab
def render(api_base: str, ticker: str, ids: list, labels: dict, kit) -> bool:
    """Draw the tab for ``ticker``. False where there is no company forecast to draw or the
    page cannot be built from it, so the caller draws the page before this one."""
    from components import forecasttab
    held = st.session_state.setdefault(f"fc_tab_{ticker}", {})
    key = f"forecasttab_{ticker}"
    # What was asked is on the session before the page is drawn, so it is drawn once.
    _act(api_base, ticker, st.session_state.get(key), held, kit)
    got, late = _together(api_base, {"board": _company(ticker, "forecast-board")}, READ_S)
    board = got.get("board")
    if not isinstance(board, dict) or not board.get("ok"):
        return False
    kit.unit["currency"] = board.get("currency") or "USD"        # what the kit's tables print in
    listed = {a["asset_id"] for a in board.get("assets") or []}
    others = [{"id": i, "n": labels.get(i, str(i)).replace("  (start one)", "")}
              for i in ids if i not in listed]
    try:
        payload = board_payload(api_base, ticker, board, others, kit,
                                AGAIN_S if held.get("again") else BOARD_S)
    except Exception:                                       # the log says why; the old page draws
        traceback.print_exc()
        return False
    payload["late"] += late
    stamp = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    # Another tab asks for an asset by name (the Footprint's site list does): its card
    # opens here, or the older one where the asset has no forecast yet.
    want = st.session_state.get(kit.open_key(ticker))
    if isinstance(want, dict) and want.get("asset") in listed:
        st.session_state.pop(kit.open_key(ticker), None)
        held["opened"] = held.get("opened", 0) + 1
        held["card"] = {"id": want["asset"], "scenario": "base",
                        "ask": f"{want['asset']}-{held['opened']}"}
        want = None
    card = None
    if held.get("card"):
        try:
            card = card_payload(api_base, ticker, held["card"], kit)
        except Exception:
            traceback.print_exc()
            card = {"id": held["card"]["id"], "scenario": held["card"]["scenario"], "failed": True}
    held["round"] = held.get("round", 0) + 1
    asked = forecasttab.show(payload, card, held.get("file"), stamp=stamp,
                             round=held["round"], key=key)
    if _act(api_base, ticker, asked, held, kit):
        try:
            st.rerun(scope="fragment")
        except StreamlitAPIException:                       # asked before the page had finished
            st.rerun()

    if held.get("edit"):
        _edit(api_base, ticker, held, kit)
    elif isinstance(want, dict) and want.get("more") in kit.more_names:
        kit.more(api_base, ticker, want["more"])
    elif isinstance(want, dict) and want.get("asset") in ids:
        strip = board.get("strip") or {}
        kit.old_card(api_base, ticker, ids, labels, f"fc_pick_{ticker}",
                     {"close": strip.get("price"), "close_date": strip.get("close_date")})
    return True
