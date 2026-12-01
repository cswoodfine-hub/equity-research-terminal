"""Option chains from MarketData.app: the documented route to an implied move.

Until 2026-11-30 the implied move came from Cboe's delayed chain, an address its own
pages read and nobody documents. That day it answered 403 to every symbol, and the body
was Cloudflare's "you have been blocked" page: the address sits behind bot protection
now. A reader does not argue with that, so the record needed a source that publishes its
terms. MarketData.app documents an options API with a free plan (read 2026-12-01: 100
credits a day, options quotes a day delayed, licensed for internal use) and a token that
goes in ``MARKETDATA_TOKEN``. With no token this reads nothing and says so.

What a day delayed means here. The figure recorded on a morning is the volatility quoted
at the previous close, and each row keeps the quote's own time (``quoted_at``) beside the
day it was read. A record made before an event is still made before it.

Credits. A quote costs one credit a contract, so a whole chain is never asked for. One
call lists a symbol's expiries; one more asks for the two strikes nearest the money at
the first expiry on or after the event, calls and puts, which is four contracts and all
the at-the-money read uses (``event_moves._atm`` interpolates between the strikes either
side of the price). The read stops at ``DAILY_CREDITS`` or when the provider says the
day's credits are gone, and what was not reached is counted, never estimated. Whose turn
it is each day is the record's to say (``implied_record.order``): on 2026-12-01 the
calendar held 179 reads against a budget that reaches about 19, and read soonest first
the same 19 were asked for every day while 116 were not read once in 45 days.

The answer is turned into the shape Cboe's chain had and read by the same parser
(``event_moves.parse_chain``), so the two sources cannot disagree on what at the money
means. Contract symbols are the OCC's on both.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

try:                                    # Python 3.9 carries zoneinfo
    from zoneinfo import ZoneInfo
    _NEW_YORK = ZoneInfo("America/New_York")
except Exception:                       # pragma: no cover - a build without tz data
    _NEW_YORK = None

SOURCE = "marketdata"
TOKEN_ENV = "MARKETDATA_TOKEN"
BASE_URL = "https://api.marketdata.app/v1/options"
DAILY_CREDITS = 90                      # the free plan gives 100; the rest is slack
STRIKES = 2                             # the strikes nearest the money, each with two sides
EXPIRY_CREDITS = 1
TIMEOUT_S = 30
PAUSE_S = 0.25
_OUT_OF_CREDITS = (402, 429)
_LEFT = object()                        # the budget did not reach this event


class Refused(Exception):
    """The provider turned the request away: a bad token, or the day's credits gone."""


def token() -> str | None:
    value = (os.environ.get(TOKEN_ENV) or "").strip()
    return value or None


def _get(path: str, params: dict | None = None, key: str | None = None) -> tuple:
    """(payload, credits the provider says the call cost or None). None for no data."""
    url = f"{BASE_URL}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={
        "Accept": "application/json", "Authorization": f"Bearer {key or token()}"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as resp:
            # 203 is the provider's cached tier and reads as 200; 204 is no data.
            body = resp.read().decode("utf-8", "replace")
            used = resp.headers.get("x-api-ratelimit-consumed")
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None, None
        if err.code == 401 or err.code in _OUT_OF_CREDITS:
            raise Refused(f"HTTP {err.code}")
        raise
    if not body.strip():
        return None, None
    try:
        cost = int(used) if used not in (None, "") else None
    except ValueError:
        cost = None
    return json.loads(body), cost


def parse_expirations(payload: dict | None) -> list:
    """The listed expiries as dates, in order. Nothing where the answer is not ok."""
    if (payload or {}).get("s") != "ok":
        return []
    out = []
    for text in payload.get("expirations") or []:
        try:
            out.append(dt.date.fromisoformat(str(text)[:10]))
        except ValueError:
            continue
    return sorted(out)


def _local(stamp) -> str | None:
    """A quote's time as New York wall time, the clock an expiry settles on."""
    try:
        when = dt.datetime.fromtimestamp(float(stamp), dt.timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    if _NEW_YORK is not None:
        when = when.astimezone(_NEW_YORK)
    return when.replace(tzinfo=None).isoformat()


def as_cboe(payload: dict | None) -> dict | None:
    """The chain answer in the shape ``event_moves.parse_chain`` reads. The provider
    answers in columns, one list a field; a row missing its symbol is left out and the
    quote time is the newest any row carries."""
    if (payload or {}).get("s") != "ok":
        return None
    symbols = payload.get("optionSymbol") or []

    def col(name):
        values = payload.get(name) or []
        return values if len(values) == len(symbols) else [None] * len(symbols)
    bids, asks, ivs, vegas = col("bid"), col("ask"), col("iv"), col("vega")
    spots = [s for s in col("underlyingPrice") if s]
    stamps = [u for u in col("updated") if u]
    if not symbols or not spots or not stamps:
        return None
    options = [{"option": symbols[i], "bid": bids[i], "ask": asks[i], "iv": ivs[i],
                "vega": vegas[i]} for i in range(len(symbols)) if symbols[i]]
    stamp = _local(max(stamps))
    if stamp is None:
        return None
    return {"data": {"current_price": spots[0], "last_trade_time": stamp,
                     "options": options}}


def read(requests: list, get=None, budget: int = DAILY_CREDITS, pause: float = PAUSE_S,
         key: str | None = None, ordered: bool = False) -> dict:
    """{"moves": {(symbol, day): move or None}, "credits", "left", "refused", "reached"}
    for [(symbol, event day)]. Soonest day first, or in the caller's own order where
    ``ordered`` (``implied_record.order`` decides whose turn it is). ``left`` counts the
    events the budget or a refusal did not reach and ``reached`` lists the ones that were
    asked for, with or without a figure: a None in ``moves`` does not say which.
    ``get`` stands in for the HTTP read in tests."""
    import event_moves
    import market_reads
    out = {"moves": {}, "credits": 0, "left": 0, "refused": None, "source": SOURCE,
           "reached": []}
    key = key or token()
    if get is None:
        if not key:
            out["refused"] = f"{TOKEN_ENV} is not set"
            out["moves"] = {tuple(r): None for r in requests}
            out["left"] = len(set(map(tuple, requests)))
            return out

        def get(path, params=None):
            time.sleep(pause)
            return _get(path, params, key)
    expiries: dict = {}
    chains: dict = {}

    def chain_for(symbol: str, when: dt.date):
        """The parsed chain at the first expiry on or after ``when``; None where no
        expiry is that late; ``_LEFT`` where the budget does not reach it."""
        if symbol not in expiries:
            if out["credits"] + EXPIRY_CREDITS > budget:
                return _LEFT
            payload, cost = get(f"expirations/{symbol}/")
            out["credits"] += cost if cost is not None else EXPIRY_CREDITS
            expiries[symbol] = parse_expirations(payload)
        later = [e for e in expiries[symbol] if e >= when]
        if not later:
            return None
        at = (symbol, later[0])
        if at not in chains:
            contracts = STRIKES * 2
            if out["credits"] + contracts > budget:
                return _LEFT
            chains[at] = None                 # a malformed answer is not asked for twice
            payload, cost = get(f"chain/{symbol}/", {
                "expiration": later[0].isoformat(), "strikeLimit": STRIKES})
            out["credits"] += cost if cost is not None else contracts
            chains[at] = event_moves.parse_chain(as_cboe(payload), symbol)
        return chains[at]

    if ordered:
        turns = list(dict.fromkeys(tuple(r) for r in requests))
    else:
        turns = sorted({tuple(r) for r in requests}, key=lambda r: (r[1], r[0]))
    for symbol, day in turns:
        out["moves"][(symbol, day)] = None
        try:
            when = dt.date.fromisoformat(day)
        except ValueError:
            continue
        if out["refused"]:
            out["left"] += 1
            continue
        try:
            chain = chain_for(symbol, when)
        except Refused as err:
            out["refused"] = str(err)
            out["left"] += 1
            continue
        except Exception:                     # a malformed answer costs this event only
            out["reached"].append((symbol, day))
            continue
        if chain is _LEFT:
            out["left"] += 1
            continue
        out["reached"].append((symbol, day))
        move = market_reads.implied_move(chain, when)
        if move:
            move["source"] = SOURCE
            move["quoted_at"] = chain["as_of"].isoformat()
            out["moves"][(symbol, day)] = move
    return out
