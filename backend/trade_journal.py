"""The analyst's trade journal: trades placed on the terminal's reads, and trades passed on.

The Holdings tab showed the whole Trading 212 account, most of which was bought before the
terminal existed. What the terminal is for is the decision, so the tab now leads with the
trades it led to, each with the reason written at the time, and with the ones that were
wanted and not placed (a price that would not fill, a market that was shut), each priced
from the moment it was wanted so the cost of not trading is on the page too.

The journal is the analyst's own record, so it is kept on this machine
(``backend/cache/trade_journal.json``, outside the repository and the book, like the
Trading board's layouts; ``ER_TOOL_TRADE_JOURNAL`` moves it). An entry keeps its fills
and its reference price as they were recorded: a five minute bar is only on Yahoo for five
sessions, so a price looked up later could not be looked up at all.

The build reads the journal and one live price per entry (``prices_live``, which writes
nothing) and computes only the move since each entry's own price. It places no order and
reads the broker only when an entry is recorded.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import db

KINDS = ("placed", "passed")
# A pence-quoted line (the LSE's GBX) is divided by this to read in pounds.
PENCE = {"GBp": 100.0, "GBX": 100.0}


def path() -> Path:
    return Path(os.getenv("ER_TOOL_TRADE_JOURNAL")
                or db.BACKEND_DIR / "cache" / "trade_journal.json")


def load(file: Path | None = None) -> list:
    file = Path(file) if file else path()
    try:
        data = json.loads(file.read_text())
    except (OSError, ValueError):
        return []
    return [e for e in (data.get("entries") if isinstance(data, dict) else data) or []
            if isinstance(e, dict) and e.get("kind") in KINDS]


def save(entries: list, file: Path | None = None) -> None:
    file = Path(file) if file else path()
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps({"entries": entries}, indent=2))
    tmp.replace(file)


def fills_from_orders(rows: list, order_ids: list) -> list:
    """The fills of the named orders from a Trading 212 order history, oldest first, in
    the shape the journal keeps."""
    wanted = {int(i) for i in order_ids}
    out = []
    for r in rows or []:
        order, fill = r.get("order") or {}, r.get("fill") or {}
        if order.get("id") not in wanted or not fill:
            continue
        qty = fill.get("quantity")
        impact = fill.get("walletImpact") or {}
        out.append({"order_id": order["id"], "side": (order.get("side") or "").lower(),
                    "at": fill.get("filledAt"), "quantity": abs(qty) if qty else None,
                    "price": fill.get("price"),
                    "value": impact.get("netValue"), "value_currency": impact.get("currency"),
                    "realised": impact.get("realisedProfitLoss"),
                    "price_currency": (order.get("instrument") or {}).get("currency")})
    return sorted(out, key=lambda f: f.get("at") or "")


def reference_bar(bars: list, at_utc: str, tz: str) -> dict | None:
    """The five minute bar open at ``at_utc``, read in the exchange's own clock (the bars
    are stamped in it), or the first bar after it that day. None where the window does not
    reach it."""
    when = dt.datetime.fromisoformat(at_utc.replace("Z", "+00:00")).astimezone(ZoneInfo(tz))
    stamp, day = when.strftime("%Y-%m-%d %H:%M"), when.strftime("%Y-%m-%d")
    for bar in bars or []:
        if bar.get("as_of", "") >= stamp and bar["as_of"].startswith(day):
            return bar
    return None


def _latest(read: dict | None) -> dict | None:
    bars = ((read or {}).get("bars") or {}).get("5m") or []
    priced = [b for b in bars if isinstance(b.get("close"), (int, float))]
    if not priced:
        return None
    last = priced[-1]
    return {"price": last["close"], "as_of": last["as_of"],
            "currency": (read or {}).get("currency")}


def _position(fills: list) -> dict:
    """What the fills leave: shares held, the average price paid on what is held, and the
    realised result of what was sold, each from the fills alone."""
    held, cost, realised = 0.0, 0.0, 0.0
    for f in fills:
        q, p = f.get("quantity") or 0.0, f.get("price") or 0.0
        if f.get("side") == "buy":
            held, cost = held + q, cost + q * p
        elif held:
            avg = cost / held
            held, cost = held - q, cost - q * avg
            realised += f.get("realised") or 0.0
    return {"shares": held, "average": (cost / held) if held else None,
            "realised": realised}


def build(entries: list | None = None, reader=None) -> dict:
    """{placed, passed}: each entry with its latest price and its move since its own
    price. ``reader(ticker, symbol)`` returns a ``prices_live.read`` answer; tests pass
    their own. Reads; never writes."""
    if reader is None:
        import prices_live
        reader = lambda t, s: prices_live.read(t, s)          # noqa: E731
    entries = load() if entries is None else entries
    out = {"placed": [], "passed": [], "file": str(path())}
    for e in entries:
        try:
            latest = _latest(reader(e.get("ticker") or "", e.get("symbol")))
        except Exception:                                          # noqa: BLE001
            latest = None
        row = {**e, "latest": latest}
        scale = PENCE.get(e.get("currency") or "", 1.0)
        if e["kind"] == "placed":
            pos = _position(e.get("fills") or [])
            first = next((f for f in e.get("fills") or [] if f.get("side") == "buy"), None)
            row["position"] = pos
            if latest and first and first.get("price"):
                row["move_since_first"] = latest["price"] / first["price"] - 1.0
            if latest and pos["average"] and pos["shares"]:
                row["value_now"] = pos["shares"] * latest["price"] / scale
                row["gain_unrealised"] = pos["shares"] * (latest["price"] - pos["average"]) / scale
        else:
            ref = (e.get("reference") or {}).get("price")
            if latest and ref:
                move = latest["price"] / ref - 1.0
                row["move_since"] = move if (e.get("side") or "buy") == "buy" else -move
        out[e["kind"]].append(row)
    return out
