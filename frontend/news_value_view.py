"""News to value, drawn: each event the watch read, what it moved and by how much a
share, or why nothing; each automatic write with its two answers, it stands or reverse it.

Pure builders on ``/news/value``'s answer, then ``render``, which adds the buttons. No
figure here is computed: the per-share effect is the API's (backend/news_value.py, from
the ledger's value on either side of each write).
"""
from __future__ import annotations

import hashlib
import html
import json
import urllib.error

import streamlit as st

DAY_CHOICES = (7, 14, 30)
SHARE_KEYS = {"pos": "odds", "eligible_pct": "eligible share",
              "penetration_peak_pct": "peak share", "forecast_start_year": "launch year"}
STATUS = {"applied": ("written", "ok"), "held": ("waiting for you", "warn"),
          "reversed": ("reversed", "bad")}
REVIEW = {"stands": "read: stands", "reversed": "read: reversed"}
REGISTERS = {"pending_acquisitions.csv": "pending acquisitions",
             "pending_takeovers.csv": "pending takeovers",
             "issued_after_balance_sheet.csv": "shares issued after the balance sheet",
             "deal_payments.csv": "deal payments", "watch_events.csv": "what to watch"}


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


def _short(text, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def value_text(key: str | None, value) -> str:
    """An input's value as the drug page states it: odds and shares as percentages, a
    year as a year."""
    if value is None or value == "":
        return "none"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if key in ("pos", "eligible_pct"):
        return f"{number * 100:.1f}%".replace(".0%", "%")
    if key == "forecast_start_year":
        return str(int(number))
    return f"{number:,.4g}"


def effect_text(effect: dict | None) -> str:
    """What the write did to the asset's value, a share and in total."""
    if not effect:
        return "no value recorded either side of the write"
    per, cur = effect.get("per_share"), effect.get("currency") or ""
    before, after = effect.get("rnpv_before"), effect.get("rnpv_after")
    span = (f"rNPV {before:,.0f}m to {after:,.0f}m"
            if before is not None and after is not None else "")
    if per is None:
        return span or "no share count to divide by"
    if abs(per) < 0.0005:
        return f"the value did not move ({span}): the valuation does not read this input"
    return f"{per:+.3f} {cur} a share ({span})"


def worth_text(item: dict) -> str:
    """What the write is worth on today's model, and, where it differs, what the ledger
    recorded on the day it was made."""
    now, then = item.get("effect_now"), item.get("effect")
    if now and now.get("superseded"):
        return "a later edit replaced this value, so it no longer counts"
    if not now or now.get("per_share") is None:
        return effect_text(then)
    per, cur = now["per_share"], now.get("currency") or ""
    if abs(per) < 0.0005:
        text = ("worth nothing on today's model: the valuation does not read this input "
                f"(rNPV {now['rnpv_now']:,.0f}m either way)")
    else:
        text = (f"{per:+.3f} {cur} a share on today's model (rNPV {now['rnpv_without']:,.0f}m "
                f"without it, {now['rnpv_now']:,.0f}m with it)")
    if then and then.get("per_share") is not None and abs(then["per_share"] - per) >= 0.0005:
        text += f"; when written: {then['per_share']:+.3f} {cur}"
    part = now.get("part") or {}
    if part.get("value") and part.get("share") is not None and now.get("rnpv_now"):
        text += (f". These odds apply to {part.get('name') or 'this indication'} only, "
                 f"worth {part['value']:,.0f}m of the drug's {now['rnpv_now']:,.0f}m "
                 f"({part['share']:.0%}), so the step moves the drug by that share of it")
    return text


def _chip(text: str, tone: str) -> str:
    return f'<span class="nv-chip {tone}">{esc(text)}</span>'


def item_lead(item: dict) -> str:
    """The one line saying what the write was."""
    kind = item.get("type")
    if kind == "register":
        row = item.get("row") or {}
        reg = REGISTERS.get(item.get("input"), item.get("input"))
        party = (row.get("target") or row.get("acquirer") or row.get("what")
                 or row.get("ticker") or "")
        terms = (row.get("terms") or row.get("amount_text") or row.get("proceeds_usd")
                 or row.get("outcome") or row.get("date") or "")
        return (f'<b>{esc(item.get("ticker"))}</b> {esc(reg)}: {esc(party)}'
                + (f', {esc(_short(terms, 80))}' if terms else ""))
    if kind == "close":
        return (f'<b>{esc(item.get("ticker"))}</b> {esc(_short(item.get("why"), 120))} '
                f'closed {esc(item.get("new"))}')
    key = item.get("input")
    effect = item.get("effect") or {}
    if kind == "edit":
        who = "corrected by hand" if item.get("rule") == "by hand" else f"stepped by {item.get('rule')}"
        return (f'<b>{esc(item.get("asset") or item.get("ticker"))}</b> '
                f'{esc(SHARE_KEYS.get(key, key))}: <span class="nv-v">'
                f'{esc(value_text(key, item.get("old")))} → {esc(value_text(key, item.get("new")))}'
                f'</span> <span class="nv-rule">{esc(who)}</span>')
    where = f', {esc(effect["indication"])}' if effect.get("indication") else ""
    return (f'<b>{esc(item.get("asset") or item.get("ticker"))}</b> '
            f'{esc(SHARE_KEYS.get(key, key))}{where}: '
            f'<span class="nv-v">{esc(value_text(key, item.get("old")))} → '
            f'{esc(value_text(key, item.get("new")))}</span>')


def item_html(item: dict) -> str:
    status, tone = STATUS.get(item.get("status"), (item.get("status") or "", "m"))
    if item.get("status") == "held" and item.get("review"):
        status, tone = "left as is", "m"
    chips = _chip(status, tone)
    if item.get("review") and item.get("type") != "edit":
        chips += _chip(REVIEW.get(item["review"], item["review"]), "m")
    tail = ""
    if item.get("type") in ("input", "edit") and item.get("status") != "held":
        tail = f'<div class="nv-fx">{esc(worth_text(item))}</div>'
    why = item.get("why") or ""
    if item.get("type") == "register":
        why = ""
    return (f'<div class="nv-item"><div class="nv-lead">{item_lead(item)} {chips}</div>'
            f'{tail}'
            + (f'<div class="nv-why">{esc(_short(why, 320))}'
               f' <span class="nv-rule">{esc(item.get("rule"))}</span></div>' if why else
               f'<div class="nv-why"><span class="nv-rule">{esc(item.get("rule"))}</span></div>')
            + '</div>')


def head_html(event: dict) -> str:
    """The event: whose, when, and the headline linked to its source."""
    when = str(event.get("published_at") or event.get("first_seen_at") or "")[:10]
    title = esc(_short(event.get("title") or event.get("event_id"), 150))
    url = str(event.get("url") or "")
    if url.startswith("http"):
        title = f'<a href="{esc(url)}" target="_blank" rel="noopener">{title}</a>'
    who = " ".join(esc(t) for t in event.get("tickers") or [])
    return (f'<div class="nv-head nv-{esc(event.get("state"))}"><span class="nv-tk">{who}</span>'
            f'<span class="nv-when">{esc(when)}</span><span class="nv-title">{title}</span></div>')


def counts_html(counts: dict, days: int) -> str:
    cells = (("moved the book", counts.get("moved", 0), "ok"),
             ("waiting for you", counts.get("waiting", 0), "warn"),
             ("reversed", counts.get("reversed", 0), "bad"),
             ("read, nothing moved", counts.get("nothing", 0), "m"),
             ("writes not yet read by you", counts.get("unread", 0),
              "warn" if counts.get("unread") else "ok"))
    return ('<div class="nv-counts">' + "".join(
        f'<div class="nv-count {tone}"><div class="nv-n">{n:,}</div>'
        f'<div class="nv-k">{esc(label)}</div></div>' for label, n, tone in cells)
        + f'</div><div class="nv-sub">events the watch read in the last {days} days</div>')


def nothing_html(events: list) -> str:
    rows = []
    for e in events:
        when = str(e.get("published_at") or "")[:10]
        reasons = "; ".join(_short(n.get("why"), 200) for n in e.get("nothing") or [])
        title = esc(_short(e.get("title") or e.get("event_id"), 110))
        url = str(e.get("url") or "")
        if url.startswith("http"):
            title = f'<a href="{esc(url)}" target="_blank" rel="noopener">{title}</a>'
        rows.append(f'<li><b>{" ".join(esc(t) for t in e.get("tickers") or [])}</b> '
                    f'<span class="nv-when">{esc(when)}</span> {title}'
                    f'<div class="nv-why">{esc(reasons)}</div></li>')
    return f'<ul class="nv-nothing">{"".join(rows)}</ul>'


def rules_html(rules: dict) -> str:
    if not rules:
        return '<div class="nv-sub">no automatic write on record yet</div>'
    rows = []
    for name in sorted(rules):
        r = rules[name]
        flag = _chip("demoted: waits for you", "bad") if r.get("demoted") else ""
        rows.append(f'<tr><td class="nv-rule">{esc(name)}</td><td>{r.get("applied", 0):,}</td>'
                    f'<td>{r.get("reviewed", 0):,}</td><td>{r.get("reversed", 0):,}</td>'
                    f'<td>{flag}</td></tr>')
    return ('<table class="nv-rules"><tr><th>rule</th><th>written</th><th>read</th>'
            f'<th>reversed</th><th></th></tr>{"".join(rows)}</table>')


# --- the page ------------------------------------------------------------------------

def _wkey(prefix: str, key: str) -> str:
    return f"nv_{prefix}_{hashlib.sha1(key.encode()).hexdigest()[:12]}"


def _act(api_base: str, post, key: str, action: str, note: str | None, after) -> None:
    try:
        got = post(api_base, "/news/value", {"key": key, "action": action, "note": note})
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("detail")
        except Exception:                                           # noqa: BLE001
            detail = str(exc)
        st.session_state["nv_flash"] = ("warn", f"Not done: {detail}")
    except (urllib.error.URLError, OSError) as exc:
        st.session_state["nv_flash"] = ("warn", f"The API did not answer: {exc}")
    else:
        st.session_state["nv_flash"] = ("ok", f"Done: {got.get('done')}")
        if after:
            after()
    st.rerun()


def _buttons(api_base: str, post, item: dict, after) -> None:
    key = item["key"]
    stands, reverse = st.columns(2)
    if item["status"] == "held":
        with stands:
            if st.button("Leave as is", key=_wkey("leave", key), width="stretch",
                         help="Mark it read; the book stays as it is"):
                _act(api_base, post, key, "stands", None, after)
        return
    # Two steps, in place: Reverse asks for the reason and a confirmation under the row.
    # A popover was tried first and does not open inside this app's column layout.
    pending = st.session_state.get("nv_confirm") == key
    with stands:
        if st.button("Stands", key=_wkey("stand", key), width="stretch",
                     help="Mark it read and keep it", disabled=pending):
            _act(api_base, post, key, "stands", None, after)
    with reverse:
        if not pending and st.button("Reverse", key=_wkey("ask", key), width="stretch",
                                     help="Undo this write"):
            st.session_state["nv_confirm"] = key
            st.rerun()
    if pending:
        why = st.text_input("Why", key=_wkey("why", key), placeholder="what the reader got wrong",
                            label_visibility="collapsed")
        st.caption("Puts the input back, takes the row out of its register or reopens the "
                   "gate, and counts against the rule.")
        go, back = st.columns(2)
        with go:
            if st.button("Confirm reverse", key=_wkey("rev", key), type="primary",
                         width="stretch"):
                st.session_state.pop("nv_confirm", None)
                _act(api_base, post, key, "reverse", why or None, after)
        with back:
            if st.button("Cancel", key=_wkey("back", key), width="stretch"):
                st.session_state.pop("nv_confirm", None)
                st.rerun()


def render(api_base: str, get, post, section, note, state, after=None) -> None:
    """The view. ``get`` and ``post`` are the app's JSON transport; ``after`` clears the
    app's read caches once the book has changed."""
    days = st.segmented_control("Window", DAY_CHOICES, default=14,
                                format_func=lambda d: f"{d} days", key="nv_days",
                                label_visibility="collapsed") or 14
    try:
        feed = get(api_base, f"/news/value?days={int(days)}")
    except Exception as exc:                                        # noqa: BLE001
        state("News to value unavailable", f"the API did not answer: {esc(exc)}", error=True)
        return
    flash = st.session_state.pop("nv_flash", None)
    if flash:
        (st.success if flash[0] == "ok" else st.warning)(flash[1])
    events = feed.get("events") or []
    st.markdown(counts_html(feed.get("counts") or {}, int(days)), unsafe_allow_html=True)
    acted = [e for e in events if e.get("state") != "nothing"]
    quiet = [e for e in events if e.get("state") == "nothing"]

    section("What the news moved", count=len(acted), basis="newest first")
    if not acted:
        st.markdown('<div class="nv-sub">Nothing the watch read in this window moved the '
                    'book or waits for you.</div>', unsafe_allow_html=True)
    for e in acted:
        st.markdown(head_html(e), unsafe_allow_html=True)
        for item in e.get("items") or []:
            open_ = (item.get("type") != "edit" and not item.get("review")
                     and item.get("status") in ("applied", "held"))
            if not open_:
                st.markdown(item_html(item), unsafe_allow_html=True)
                continue
            body, acts = st.columns([5, 2], vertical_alignment="center")
            with body:
                st.markdown(item_html(item), unsafe_allow_html=True)
            with acts:
                _buttons(api_base, post, item, after)
        if e.get("nothing"):
            st.markdown('<div class="nv-why nv-also">Also read: '
                        + esc("; ".join(_short(n.get("why"), 160) for n in e["nothing"]))
                        + '</div>', unsafe_allow_html=True)

    section("Read, nothing moved", count=len(quiet), basis="with each reader's reason")
    if quiet:
        with st.expander(f"{len(quiet)} events", expanded=False):
            st.markdown(nothing_html(quiet), unsafe_allow_html=True)

    section("Each rule's record", basis="a rule reversed too often waits for you")
    st.markdown(rules_html(feed.get("rules") or {}), unsafe_allow_html=True)
    note("Each write is shown with the asset's value on either side of it, from the ledger "
         "the write went into, divided by the share count the company's value is read "
         "with, in its reporting currency. A write the valuation does not read moves "
         "nothing and says so. Reverse puts the input back to its value before, takes a "
         "register row out, or reopens a gate; a later edit by hand is never overwritten. "
         "A rule reversed at least twice and in more than a fifth of what was read stops "
         "writing and waits for you.")
