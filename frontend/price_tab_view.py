"""What the Price tab's chart is given, built from the API's answers. Pure: no Streamlit
and no network, so each piece is tested on its own (backend/tests/test_price_tab.py).

The drawing is ``components/companypage/price.js``. The words that say how far a price can
be trusted (a session still open, a stored series that stops short of the live one) are
``price_chart``'s, which the Trading tab's price panel uses too.
"""

from __future__ import annotations

import datetime as dt

import price_chart
from price_chart import _moment, live_daily_applies, live_gap, live_gap_words, merge_live


def rows(bars, places: int = 4) -> list[list]:
    """Bars as ``[stamp, open, high, low, close, volume]``, short enough to send by the
    thousand. A bar with no close is left out."""
    out = []
    for bar in bars or []:
        if bar.get("close") is None or not bar.get("as_of"):
            continue
        out.append([bar["as_of"]]
                   + [None if bar.get(k) is None else round(bar[k], places)
                      for k in ("open", "high", "low", "close")]
                   + [bar.get("volume")])
    return out


def daily(prices: dict, live: dict) -> tuple[list[dict], dict | None]:
    """The stored daily bars with the live session over them, and that session's bar where
    it was laid on."""
    stored = (prices or {}).get("points") or []
    today = (live or {}).get("live_daily")
    if not live_daily_applies(stored, today, (prices or {}).get("last_fetch_at")):
        today = None
    return merge_live(stored, [today] if today else []), today


def _day_words(day: str) -> str:
    d = dt.date.fromisoformat(str(day)[:10])
    return f"{d.day} {d:%b %Y}"


def _exchange_city(market: dict) -> str:
    """'America/New_York' as 'New York'."""
    return (str(market.get("exchange_timezone") or "").split("/")[-1].replace("_", " ")
            or "exchange time")


def status(bars: list[dict], today: dict | None, live: dict) -> str:
    """When the price at the head of the tab was struck: 'Live, 13:56 New York' while the
    session is open, 'Close, 24 Dec 2026' for a finished one."""
    if not bars:
        return ""
    market = (live or {}).get("market") or {}
    if today and not today.get("complete"):
        at = _moment(market.get("last_trade_at"))
        if at:
            struck = (dt.datetime.fromisoformat(at)
                      + dt.timedelta(seconds=market.get("gmtoffset") or 0))
            return f"Live, {struck:%H:%M} {_exchange_city(market)}"
        return f"Live, {str(today.get('last_bar') or '')[11:16]} {_exchange_city(market)}"
    return f"Close, {_day_words(bars[-1]['as_of'])}"


def notes(prices: dict, live: dict, today: dict | None) -> tuple[list[str], str]:
    """The sentences behind the status line, and the one that is a warning, if any."""
    stored = (prices or {}).get("points") or []
    # The live read's five-minute bars name the sessions it saw, so a holiday between the
    # stored close and today is not taken for a session nobody filed.
    seen = {str(b.get("as_of") or "")[:10] for b in ((live or {}).get("bars") or {}).get("5m") or []}
    reach = min(seen, default="")
    warn = ""
    if today and stored:
        ends = str(stored[-1].get("as_of"))[:10]
        gap = live_gap(stored, [today])
        if gap and (reach > ends or any(ends < day < str(today["as_of"])[:10] for day in seen)):
            warn = live_gap_words(gap)
    said = [warn, price_chart.live_note(live).strip(),
            "The chart is price only: dividends are not added back, for the shares or for "
            "the sector (the XLV fund). Five-minute bars reach back about two months and "
            "hourly bars about two years, which is as far as the free feed goes. Longer time "
            "frames are built from those and from the daily bars.",
            "Events come from the book: FDA and European decisions, trial results the "
            "company announced, results days, closed and agreed deals, and exclusivity that "
            "has ended. A day not on file is not drawn."]
    return [s for s in said if s], warn


def street_target(street: dict | None) -> dict | None:
    """The analysts' mean 12-month target from ``/companies/{t}/street``."""
    row = next((r.get("street") for r in (street or {}).get("rows") or []
                if r.get("metric") == "PriceTarget"), None)
    if not row or row.get("value") is None:
        return None
    parts = []
    if row.get("low") is not None and row.get("high") is not None:
        parts.append(f"Range {row['low']:,.0f} to {row['high']:,.0f}")
    if row.get("note"):
        parts.append(str(row["note"]))
    if row.get("as_of"):
        parts.append(f"{str(row.get('source') or 'source').capitalize()}, "
                     f"{_day_words(row['as_of'])}")
    return {"value": row["value"], "tip": ". ".join(parts)}


def our_target(verdict: dict | None) -> dict | None:
    """The book's own value in twelve months, with the audit tier every value is shown
    with (``/companies/{t}/fair-value?rating_only=true``)."""
    rating = (verdict or {}).get("rating") or {}
    if rating.get("forward_12m") is None:
        return None
    tier = rating.get("tier") or (verdict or {}).get("tier") or {}
    label = tier.get("label") or ""
    tip = ". ".join(p for p in (
        f"{label}: {tier['grade']}" if label and tier.get("grade") else label,
        str(rating.get("not_rated") or "")) if p)
    return {"value": rating["forward_12m"], "tier": label, "tip": tip}


def targets(street: dict | None, verdict: dict | None) -> dict:
    ours = our_target(verdict)
    return {"street": street_target(street), "ours": ours, "why": {
        "street": str((street or {}).get("target_withheld")
                      or "No analysts\u2019 target on file"),
        "ours": "" if ours else str((verdict or {}).get("reason")
                                    or "The book has no value for this company")}}


def fair_values(history: dict | None) -> list[list]:
    """The fair value the book recorded on each day it recorded one."""
    return [[p["as_of"], round(p["fair_value"], 4)]
            for p in (history or {}).get("points") or []
            if p.get("stated") and p.get("fair_value") is not None]


def fair_note(history: dict | None) -> str:
    if not fair_values(history):
        return ""
    tier = (history or {}).get("tier")
    label = f" It is a {tier['label']} value." if isinstance(tier, dict) and tier.get("label") else ""
    return ("What the model said on each day, never restated with what was learnt since."
            + label)
