"""The Catalysts tab as a dated readout list, drawn: one read, the builders, the frame and
the dialogs.

``catalysts_readouts`` builds the page as one string from the payload of
``GET /companies/{t}/catalysts/view``; this module is the Streamlit glue around it, kept
out of streamlit_app.py so the change there stays the switch and the calls. The page is
one ``catnav`` frame: the header, the list and the rail, filling the screen under the
app's chrome. The area filter works inside the frame, with no rerun. A row on a priced
gate, a readout's row or an index row comes back as a click, which sets the open dialog in
the session; the dialog is drawn on every run while it is set, so the record control's
arming rerun keeps it open, and closing it clears it.

The gate dialog prints the Next gate block's facts and tables with the Forecast tab's own
builders, passed in as ``kit`` (streamlit_app's ``_gate_*`` and ``_stake_*``), so the cost
to reach, the net, the launch floor and the two-click record control read and act the
same on both tabs. Every figure on the page comes from the payload or from those
builders; nothing here computes one.
"""

from __future__ import annotations

import html
import json
import urllib.error
import urllib.parse
import urllib.request

import streamlit as st

import revision

import catalysts_readouts as CR
import catalysts_view as CV
import watch_page
import watch_view as WV
from components import tokens as TK

try:                                    # the click component; the page draws without it
    from components import catnav as _catnav
except Exception:                       # pragma: no cover - a broken install only
    _catnav = None

# The token values the frame sets on its own root, for any rule that reads one before
# tokens.css has applied.
FRAME_TOKENS = {"ground": TK.GROUND, "panel": TK.PANEL, "rule": TK.RULE,
                "rule-strong": TK.RULE_STRONG, "text": TK.TEXT, "muted": TK.MUTED,
                "up": TK.UP, "down": TK.DOWN, "flag": TK.FLAG}


def _read(api_base: str, ticker: str) -> dict:
    path = f"/companies/{urllib.parse.quote(ticker)}/catalysts/view"
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


class _Incomplete(Exception):
    """Carries a read the API marked incomplete out of the cached function: an exception
    is never cached, so the read is used once and asked for again on the next run."""

    def __init__(self, payload: dict):
        super().__init__("incomplete read")
        self.payload = payload


@st.cache_data(ttl=300, show_spinner=False)
def _fetch_complete(api_base: str, ticker: str, revision=None) -> dict:
    payload = _read(api_base, ticker)
    if not payload.get("complete", True):
        raise _Incomplete(payload)
    return payload


def fetch(api_base: str, ticker: str) -> dict:
    """The tab's payload, held five minutes once it is complete. A read taken before the
    scorecard it embeds was warm is drawn as it is but never held."""
    try:
        return _fetch_complete(api_base, ticker, revision.current(api_base))
    except _Incomplete as exc:
        return exc.payload


def _md(markup: str) -> str:
    """Markup for st.markdown: a dollar sign is written as an entity, so a pair of them can
    never be read as a formula."""
    return markup.replace("$", "&#36;")


def _show(markup: str) -> None:
    if markup:
        st.markdown(_md(markup), unsafe_allow_html=True)


def _frame_css() -> str:
    """What the catnav frame needs to draw as the page would: the tokens, the research
    primitives and catalysts.css, the same text the page carries."""
    import theme
    return theme._TOKENS_CSS + "\n" + theme._RESEARCH_CSS + "\n" + theme._CATALYSTS_CSS


# ------------------------------------------------------------------- the gate's facts
def _summary(kit, r: dict, error=None) -> dict:
    """The Next gate block's summary of this gate, from the verdict's gate, the launch
    floor and the development row, through the Forecast tab's own builder. ``error`` is
    why the development view did not read, where it did not."""
    if kit is None or r is None:
        return {}
    verdict = {"gate": r.get("verdict_gate") or {}, "launch": r.get("launch") or {}}
    return kit.gate_summary(verdict, r.get("development"), error)


def fact_rows(kit, r: dict, error=None) -> list:
    """The Next gate rows the dialog's band prints as figures: chance, cost to reach, net,
    DiMasi's level and the earliest approval."""
    s = _summary(kit, r, error)
    return [x for x in kit.gate_rows(s) if x.get("k") in CV.CARD_FACTS] if s else []


def dialog_parts(kit, r: dict, error=None) -> tuple:
    """(cost table, ladder, studies) for the dialog, with the Forecast tab's builders."""
    s = _summary(kit, r, error)
    if not s:
        return "", "", ""
    rows = [x for x in kit.gate_rows(s)
            if x.get("k") in ("cost to reach", "net", "at DiMasi's level")]
    lines = "".join(f'<div class="cx-line">{html.escape(x)}</div>' for x in kit.gate_lines(s))
    dev = r.get("development")
    return (kit.gate_table_html(rows) + lines, kit.gate_ladder_html(dev),
            kit.gate_studies_html(dev))


def _resolvable(r, kit) -> bool:
    """Whether the gate's stake row takes a recorded outcome, by the At stake list's own
    rule: priced and marked resolvable by the back end."""
    stake = (r or {}).get("stake")
    return bool(kit is not None and stake and kit.stake_resolvable(stake))


def _record(api_base: str, ticker: str, r, kit) -> None:
    """The record control under the dialog's tabs: met and missed, two clicks each, in a
    popover, drawn only where the stake row takes a recorded outcome. The control is the
    At stake row's own (``kit.stake_row``); its first click arms and reruns the app, and
    the dialog, kept open in the session, is drawn again around it."""
    if _resolvable(r, kit):
        with st.container(key="cx_dlg_rec"), st.popover("Record the outcome"):
            kit.stake_row(st.container(), api_base, ticker, r["stake"])


# --------------------------------------------------------------------------- dialogs
def open_key(ticker: str) -> str:
    """The session key holding the open dialog: {"gate": asset id}, {"ev": event id} or
    {"more": key, "area": name or None}."""
    return f"cx_open_{ticker}"


def _close(ticker: str) -> None:
    st.session_state.pop(open_key(ticker), None)


def _take(ticker: str, clicked) -> None:
    """A click on the frame, once: a new nonce sets the dialog to open."""
    nkey = f"_cx_nonce_{ticker}"
    if not isinstance(clicked, dict) or clicked.get("nonce") == st.session_state.get(nkey):
        return
    st.session_state[nkey] = clicked.get("nonce")
    if clicked.get("gate") is not None:
        try:
            st.session_state[open_key(ticker)] = {"gate": int(clicked["gate"])}
        except (TypeError, ValueError):
            pass
    elif clicked.get("ev") is not None:
        st.session_state[open_key(ticker)] = {"ev": str(clicked["ev"])}
    elif clicked.get("more"):
        st.session_state[open_key(ticker)] = {"more": str(clicked["more"]),
                                              "area": clicked.get("area") or None}


def _gate_dialog(api_base: str, ticker: str, p: dict, gid, kit) -> None:
    r = next((x for x in p.get("gates") or [] if x.get("asset_id") == gid), None)

    @st.dialog(CV.dialog_title(p, gid), width="large", on_dismiss=lambda: _close(ticker))
    def _body():
        err = p.get("development_error")
        facts = fact_rows(kit, r, err) if kit is not None else []
        cost, ladder, studies = dialog_parts(kit, r, err)
        top, panes = CR.gate_dialog(p, gid, facts, cost, ladder, studies,
                                    can_record=_resolvable(r, kit))
        _show(top)
        if panes:
            for tab, (_label, markup) in zip(st.tabs([x[0] for x in panes]), panes):
                with tab:
                    _show(markup)
            _record(api_base, ticker, r, kit)

    _body()


def _readout_dialog(ticker: str, p: dict, ev_id) -> None:
    """A readout on no priced gate: the trial's card, and where the line has a priced gate,
    a button that opens the gate's own dialog in its place."""
    @st.dialog(CR.readout_title(p, ev_id), width="large", on_dismiss=lambda: _close(ticker))
    def _body():
        markup, gid = CR.readout_card(p, ev_id)
        _show(markup)
        if gid is not None and st.button("Open the line's gate", key=f"cx_ev_gate_{ticker}"):
            st.session_state[open_key(ticker)] = {"gate": gid}
            st.rerun()

    _body()


def _more_dialog(ticker: str, p: dict, key: str, area=None) -> None:
    @st.dialog(CR.more_title(key, area), width="large" if key == "cal" else "medium",
               on_dismiss=lambda: _close(ticker))
    def _body():
        _show(CR.more_dialog_html(p, key, area))

    _body()


def _picker(p: dict, ticker: str) -> None:
    """Without the click component: one list of what the frame would open."""
    rows = CR.readouts(p)
    opts = {f"g{r['asset_id']}": f"{r.get('name')} · {r['glabel']}" for r in CV.gate_rows(p)}
    opts.update({f"e{r['id']}": f"{r['drug']} · {r['ph_txt']} · {CR.group_label(r['group'])}"
                 for r in rows if r["kind"] == "event" and r["gate"] is None})
    opts.update({f"m{k}": label for k, label, *_ in CR.index_items(p, rows)})

    def pick():
        v = st.session_state.get(f"cx_pick_{ticker}")
        if v and v.startswith("g"):
            st.session_state[open_key(ticker)] = {"gate": int(v[1:])}
        elif v and v.startswith("e"):
            st.session_state[open_key(ticker)] = {"ev": v[1:]}
        elif v:
            st.session_state[open_key(ticker)] = {"more": v[1:], "area": None}

    st.selectbox("Open the full detail of", list(opts), index=None, format_func=opts.get,
                 key=f"cx_pick_{ticker}", on_change=pick, placeholder="Open the full detail of")


# ------------------------------------------------------------------- the fragment
@st.fragment
def _body(api_base: str, ticker: str, p: dict, kit) -> None:
    markup = CR.page_html(p)
    with st.container(key="cx_body"):
        if _catnav is not None:
            _take(ticker, _catnav.cat_nav(markup, css=_frame_css(), tokens=FRAME_TOKENS,
                                          key=f"cx_nav_{ticker}"))
        else:
            _show(markup)
            _picker(p, ticker)
    want = st.session_state.get(open_key(ticker))
    if isinstance(want, dict) and want.get("gate") is not None:
        _gate_dialog(api_base, ticker, p, want["gate"], kit)
    elif isinstance(want, dict) and want.get("ev") is not None:
        _readout_dialog(ticker, p, want["ev"])
    elif isinstance(want, dict) and want.get("more"):
        _more_dialog(ticker, p, want["more"], want.get("area"))


def _get_json(api_base: str, path: str, timeout: int = 60) -> dict:
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post_json(api_base: str, path: str, body: dict, timeout: int = 300) -> dict:
    request = urllib.request.Request(
        api_base.rstrip("/") + path, method="POST",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def watch_block(api_base: str, ticker: str) -> None:
    """What to watch, at the head of the tab: what has just happened, then the next twelve
    months in four signals (watch_view.company_html). Drawn only where its read answers."""
    try:
        got = watch_page.fetch(api_base, f"/companies/{urllib.parse.quote(ticker)}/calendar")
    except (urllib.error.URLError, OSError, ValueError):
        return
    _show(WV.company_html(got, watch_page.day(got)))


def landed_block(api_base: str, ticker: str) -> None:
    """What has landed for this company, and what was reported and is held.

    Two lists, and they are different things. A readout that has landed was tied to its
    study by registry number or by the study's own name, its outcome is in the source's
    words, and it is recorded: the row gives the sentence, the page and what it did to
    the gate. A report that is held is one the rules would not record, with why: the
    study is certain and no rule reads the outcome, or a result names no study the book
    holds. Nothing is matched to a gate by an asset's name.

    Drawn only where there is something to say. A held report whose study is certain
    takes an outcome from the reader; one tied to no study cannot, and is settled in
    data/set_aside_reports.csv or by naming the study in data/study_names.csv.
    """
    try:
        got = _get_json(
            api_base,
            f"/companies/{urllib.parse.quote(ticker)}/readout-reports")
    except (urllib.error.URLError, OSError, ValueError):
        return
    landed, reported = got.get("landed") or [], got.get("reported") or []
    if landed:
        st.markdown('<div class="sec"><span class="sec-label">Readouts landed</span>'
                    f'<span class="sec-count">{len(landed)}</span></div>'
                    + "".join(landed_html(x) for x in landed), unsafe_allow_html=True)
    if not reported:
        return
    st.markdown('<div class="sec"><span class="sec-label">Reported, not recorded</span>'
                f'<span class="sec-count">{len(reported)}</span></div>',
                unsafe_allow_html=True)
    for x in reported:
        certain = x.get("state") == "outcome_not_read" and x.get("nct_id")
        row, met, missed = st.columns([6, 1, 1], vertical_alignment="center")
        with row:
            st.markdown(reported_html(x), unsafe_allow_html=True)
        if not certain:
            continue
        for col, outcome in ((met, "met"), (missed, "missed")):
            with col:
                if st.button(f"Record {outcome}", key=f"cx_rep_{ticker}_{x.get('id')}_{outcome}",
                             width="stretch"):
                    try:
                        _post_json(api_base, f"/readout-reports/{x['id']}/record",
                                   {"outcome": outcome})
                    except (urllib.error.URLError, OSError, ValueError) as exc:
                        st.warning(f"The outcome was not recorded: {exc}")
                    else:
                        _fetch_complete.clear()      # the book moved: read it again
                        st.rerun()


def _study_words(x: dict) -> str:
    """ "TroFuse-015 (NCT06356311)", the number alone, or nothing where no study is tied."""
    name, nct = x.get("study"), x.get("nct_id")
    return f"{name} ({nct})" if name and nct else (nct or "")


def _source_link(x: dict) -> str:
    url = str(x.get("url") or "")
    if not url.startswith("http"):
        return ""
    host = urllib.parse.urlparse(url).netloc.replace("www.", "")
    return f' <a href="{html.escape(url)}" target="_blank" rel="noopener">{html.escape(host)} ›</a>'


def landed_html(x: dict) -> str:
    """One readout that has landed: the asset and its study, the outcome and the day it
    was announced, the sentence that states it with its page, and what it did to the gate."""
    esc = html.escape
    said = "met its primary endpoint" if x.get("outcome") == "met" else "did not meet its primary endpoint"
    how = ("entered by hand" if not x.get("automated") else
           f"read from the source and tied to the study by its {x['tied_by']}"
           if x.get("tied_by") else "read from the source")
    effect = f' &nbsp;·&nbsp; {esc(str(x["effect"]))}' if x.get("effect") else ""
    return (
        f'<div class="prop-lead"><b>{esc(str(x.get("asset") or "A study"))}</b> '
        f'{esc(_study_words(x))} {esc(said)} &nbsp;·&nbsp; announced '
        f'{esc(str(x.get("event_date") or ""))}</div>'
        f'<div class="byline">&ldquo;{esc(str(x.get("sentence") or "")[:260])}&rdquo;'
        f'{_source_link(x)}</div>'
        f'<div class="byline">{esc(how)}{effect}</div>')


def reported_html(x: dict) -> str:
    """One report the rules held: what the source said, and why it is not recorded."""
    esc = html.escape
    kind = {"outcome_not_read": "study certain, outcome not read",
            "not_tied": "tied to no study",
            "awaiting_register": "approval reported, register not yet updated",
            "held": "held for a person",
            "unpriced": "result on a modelled drug, no odds moved"}.get(
                x.get("state"), "held")
    study = _study_words(x)
    who = esc(str(x.get("asset") or "")) + (f" {esc(study)}" if study else "")
    return (
        f'<div class="prop-lead"><b>{who or "A report"}</b> &nbsp;·&nbsp; {esc(kind)}'
        f' &nbsp;·&nbsp; {esc(str(x.get("published_at") or ""))}</div>'
        f'<div class="byline">&ldquo;{esc(str(x.get("sentence") or "")[:260])}&rdquo;'
        f'{_source_link(x)}</div>'
        f'<div class="byline">Not recorded because {esc(str(x.get("reason") or "no rule reads it"))}.</div>')


def render(api_base: str, ticker: str, kit=None) -> bool:
    """Draw the tab body for ``ticker``. False when the payload cannot be read or the
    model was not, so the caller can draw today's tab instead of an empty one."""
    resolved = st.session_state.pop(f"cat_resolved_{ticker}", None)
    if resolved is not None:
        _fetch_complete.clear()          # a resolve moved the book: read it again
        _close(ticker)
    try:
        p = fetch(api_base, ticker)
    except (urllib.error.URLError, OSError, ValueError):
        return False
    if not p or not p.get("model_ok"):
        return False
    said = kit.stake_resolved_note(resolved) if (kit is not None and resolved is not None) else ""
    if said:
        st.toast(said)
    _body(api_base, ticker, p, kit)
    return True
