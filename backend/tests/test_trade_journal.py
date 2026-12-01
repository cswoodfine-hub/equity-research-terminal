"""The trade journal (trade_journal.py) and its cards on the Holdings tab.

What can go wrong: a fill taken from the wrong order, a reference bar read in the wrong
clock, a pence price read as pounds, a move computed on the wrong side, or a page that
writes or places anything.
"""

import inspect
import pathlib
import sys

import trade_journal as J

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

ORDERS = [
    {"order": {"id": 1, "side": "BUY", "instrument": {"currency": "GBX"}},
     "fill": {"quantity": 8.0, "price": 12000.0, "filledAt": "2026-08-06T07:01:22.000Z",
              "walletImpact": {"netValue": 960.0, "currency": "GBP"}}},
    {"order": {"id": 2, "side": "SELL", "instrument": {"currency": "GBX"}},
     "fill": {"quantity": -2.0, "price": 13000.0, "filledAt": "2026-10-26T08:00:32.000Z",
              "walletImpact": {"netValue": 260.0, "currency": "GBP",
                               "realisedProfitLoss": 20.0}}},
    {"order": {"id": 3, "side": "BUY"}, "fill": {"quantity": 1.0, "price": 1.0}},
]


def test_fills_are_taken_from_the_named_orders_oldest_first():
    fills = J.fills_from_orders(list(reversed(ORDERS)), [1, 2])
    assert [f["order_id"] for f in fills] == [1, 2]
    assert fills[1]["side"] == "sell" and fills[1]["quantity"] == 2.0
    assert fills[1]["realised"] == 20.0


def test_the_reference_bar_is_read_in_the_exchanges_own_clock():
    bars = [{"as_of": "2026-11-24 11:25", "open": 90.44},
            {"as_of": "2026-11-24 11:30", "open": 90.32},
            {"as_of": "2026-11-24 11:35", "open": 90.41}]
    # 10:30 in London in November is 11:30 in Paris.
    assert J.reference_bar(bars, "2026-11-24T10:30:00Z", "Europe/Paris")["open"] == 90.32
    assert J.reference_bar(bars, "2026-11-25T10:30:00Z", "Europe/Paris") is None


def _reader(prices):
    return lambda ticker, symbol: {"currency": "x", "bars": {"5m": [
        {"as_of": "2026-11-24 16:30", "close": prices[symbol]}]}}


def test_a_placed_trade_reads_its_move_its_holding_and_pence_as_pounds():
    entry = {"id": "a", "kind": "placed", "ticker": "AZN", "symbol": "AZN.L",
             "currency": "GBp", "why": "w", "fills": J.fills_from_orders(ORDERS, [1, 2])}
    row = J.build([entry], reader=_reader({"AZN.L": 13200.0}))["placed"][0]
    assert abs(row["move_since_first"] - 0.10) < 1e-9
    assert row["position"]["shares"] == 6.0 and row["position"]["average"] == 12000.0
    assert abs(row["value_now"] - 792.0) < 1e-9          # 6 x 13200p in pounds
    assert abs(row["gain_unrealised"] - 72.0) < 1e-9


def test_a_trade_not_placed_is_priced_from_the_moment_it_was_wanted_on_its_side():
    buy = {"id": "b", "kind": "passed", "ticker": "SNY", "symbol": "SAN.PA", "side": "buy",
           "reference": {"price": 90.0}}
    row = J.build([buy], reader=_reader({"SAN.PA": 93.6}))["passed"][0]
    assert abs(row["move_since"] - 0.04) < 1e-9
    sell = dict(buy, side="sell")
    assert J.build([sell], reader=_reader({"SAN.PA": 93.6}))["passed"][0]["move_since"] < 0


def test_a_price_that_cannot_be_read_leaves_the_move_out_rather_than_nought():
    entry = {"id": "c", "kind": "passed", "ticker": "SNY", "symbol": "X",
             "reference": {"price": 90.0}}
    row = J.build([entry], reader=lambda t, s: {"bars": {"5m": []}})["passed"][0]
    assert row["latest"] is None and "move_since" not in row


def test_the_journal_is_kept_on_this_machine_and_round_trips(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_TRADE_JOURNAL", str(tmp_path / "j.json"))
    assert J.load() == []
    J.save([{"id": "a", "kind": "placed"}, {"id": "x", "kind": "nonsense"}])
    assert [e["id"] for e in J.load()] == ["a"]
    monkeypatch.delenv("ER_TOOL_TRADE_JOURNAL")
    assert J.path().parent.name == "cache"


def test_the_build_places_nothing_and_writes_nothing():
    source = inspect.getsource(J.build)
    for word in ("save(", ".write", "urlopen", "broker", "post("):
        assert word not in source, word
    assert "broker" not in inspect.getsource(J).split("def fills_from_orders")[0].split(
        '"""', 2)[2]


def test_the_cards_lead_with_the_reason_and_the_move():
    import holdings_view as H
    journal = {"placed": [{"name": "AstraZeneca", "ticker": "AZN", "venue": "London",
                           "currency": "GBp", "why": "After the BMS merger rumour.",
                           "fills": [{"side": "buy", "quantity": 8.24, "price": 12134.0,
                                      "value": 1000.0, "value_currency": "GBP",
                                      "at": "2026-08-06T07:01:22Z"}],
                           "position": {"shares": 8.24}, "value_now": 1148.0,
                           "gain_unrealised": 148.0, "move_since_first": 0.148,
                           "latest": {"price": 13932.0, "as_of": "2026-11-24 16:30"}}],
               "passed": [{"name": "Sanofi", "ticker": "SNY", "venue": "Paris",
                           "currency": "EUR", "side": "buy", "at": "2026-11-24T10:30:00Z",
                           "why": "After the acquisition news.",
                           "not_placed": "Illiquid at the time.",
                           "reference": {"price": 90.32, "bar": "2026-11-24 11:30"},
                           "latest": {"price": 93.58, "as_of": "2026-11-24 17:30"},
                           "move_since": 0.0361}]}
    html = H.journal_html(journal)
    assert "After the BMS merger rumour." in html and "+14.8%" in html
    assert "12,134p" in html and "6 Aug 2026, 08:01 UK" in html
    assert "Illiquid at the time." in html and "+3.6%" in html
    assert "24 Nov 2026, 10:30 UK" in html and "€90.32" in html
    assert "No trade recorded yet." in H.journal_html({})
    assert "—" not in html
