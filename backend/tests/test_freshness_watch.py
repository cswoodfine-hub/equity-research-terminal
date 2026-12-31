"""On the Mac: the watch loop works the freshness document out once an hour and tells a
person about an alert the owner has switched on, once, then once a day while it lasts."""

import datetime as dt
import json

import db
import freshness as F

NOW = dt.datetime(2026, 12, 27, 14, 0, tzinfo=dt.timezone.utc)
T0 = NOW.timestamp()


def test_the_travel_push_is_a_breach_after_two_hours_of_failures():
    state = {}
    F.note_travel(state, None, T0)
    assert F.push_check(state, T0) is None
    F.note_travel(state, "travel: not pushed: git push exited 1: ! [rejected]", T0)
    F.note_travel(state, "travel: not pushed: git push exited 1: ! [rejected]", T0 + 3600)
    assert F.push_check(state, T0 + 3600)["state"] == "ok"
    late = F.push_check(state, T0 + 2 * 3600)
    assert late["state"] == "breach" and late["key"] == "travel_push"
    assert "have not travelled for 2.0 hours: git push exited 1" in late["detail"]
    F.note_travel(state, "travel: pushed 3 decisions, 0 edits and 1 register rows to mac-edits",
                  T0 + 3 * 3600)
    assert F.push_check(state, T0 + 3 * 3600) is None


def _check(key, alert=True, state="breach"):
    return {"key": key, "state": state, "alert": {"mac": alert, "github": alert},
            "detail": f"{key} is late"}


def test_only_the_macs_channel_is_told_on_the_mac():
    doc = {"checks": [{"key": "fx", "state": "breach", "detail": "",
                       "alert": {"mac": False, "github": True}}]}
    assert F.due({}, doc, NOW) == []


def test_a_breach_is_told_once_then_once_a_day_and_again_at_once_after_it_clears():
    told = {}
    doc = {"checks": [_check("source:fred"), _check("travel", alert=False),
                      _check("fx", state="ok")]}
    assert [c["key"] for c in F.due(told, doc, NOW)] == ["source:fred"]
    assert F.due(told, doc, NOW + dt.timedelta(hours=6)) == []
    assert [c["key"] for c in F.due(told, doc, NOW + dt.timedelta(hours=24))] == ["source:fred"]
    # It clears, and comes back an hour later: told at once.
    assert F.due(told, {"checks": []}, NOW + dt.timedelta(hours=25)) == [] and told == {}
    assert [c["key"] for c in F.due(told, doc, NOW + dt.timedelta(hours=26))] == ["source:fred"]


def _book(tmp_path):
    path = str(tmp_path / "watch.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'LLY', 'Lilly')")
    conn.execute("INSERT INTO prices (company_id, as_of, close, interval)"
                 " VALUES (1, '2026-12-24', 100, '1d')")
    conn.execute("INSERT INTO fx_rates (base, quote, rate, as_of) VALUES ('DKK', 'USD', 0.14,"
                 " '2026-12-24')")
    conn.execute("INSERT INTO market_rates (series, as_of, value) VALUES ('DGS10', '2026-12-11', 4)")
    conn.commit()
    conn.close()
    return path


def test_the_watch_looks_an_hour_after_it_starts_and_then_once_an_hour(tmp_path, monkeypatch):
    path, sent = _book(tmp_path), []
    monkeypatch.setattr(F, "alerts", lambda path=None: {})
    send = lambda title, text: sent.append(text)                       # noqa: E731
    state = {}
    assert F.watch_tick(state, path, T0, send, tmp_path, book_dir=tmp_path / 'book') == []          # just started
    assert F.watch_tick(state, path, T0 + 600, send, tmp_path, book_dir=tmp_path / 'book') == []
    lines = F.watch_tick(state, path, T0 + 3600, send, tmp_path, book_dir=tmp_path / 'book')
    assert len(lines) == 1 and lines[0].startswith("freshness: ")
    assert "rates:DGS10" in lines[0]
    # Nothing is switched on, so nothing is sent; the same breaches print nothing new.
    assert sent == [] and F.watch_tick(state, path, T0 + 7200, send, tmp_path, book_dir=tmp_path / 'book') == []


def test_an_alert_switched_on_is_sent_once_and_remembered_across_a_restart(tmp_path,
                                                                          monkeypatch):
    path, sent = _book(tmp_path), []
    monkeypatch.setattr(F, "alerts", lambda path=None: {"rates:*": {"mac": True, "github": False}})
    send = lambda title, text: sent.append((title, text))              # noqa: E731
    state = {"freshness_at": T0 - 3600}
    lines = F.watch_tick(state, path, T0, send, tmp_path, book_dir=tmp_path / 'book')
    assert "freshness: told rates:DGS10" in lines
    assert sent == [("Novatalis Lens: an input is past its limit",
                     "rates:DGS10: DGS10 is of 2026-12-11, 10 business days old (limit 5)")]
    assert "rates:DGS10" in json.loads((tmp_path / F.TOLD_FILE).read_text())
    # A fresh watch (a live update restarts it) does not tell it again the same day.
    restarted = {"freshness_at": T0}
    F.watch_tick(restarted, path, T0 + 3600, send, tmp_path, book_dir=tmp_path / 'book')
    assert len(sent) == 1


def test_a_failing_travel_push_reaches_the_document(tmp_path, monkeypatch):
    path, sent = _book(tmp_path), []
    monkeypatch.setattr(F, "alerts", lambda path=None: {"travel_push": True})
    state = {"freshness_at": T0, "travel_failing_since": T0 - 3 * 3600,
             "travel_error": "git push exited 1"}
    F.watch_tick(state, path, T0 + 3600, lambda t, x: sent.append(x), tmp_path, book_dir=tmp_path / 'book')
    assert sent and sent[0].startswith("travel_push: the Mac's decisions have not travelled")


def test_the_book_on_this_mac_is_checked_against_its_age_and_any_hold(tmp_path):
    book = tmp_path / "book"
    book.mkdir()
    assert F.sync_checks(NOW, book) == []
    (book / "sync.json").write_text(json.dumps({"asset_updated_at": "2026-12-26T07:27:15Z"}))
    (check,) = F.sync_checks(NOW, book)
    assert check["key"] == "sync" and check["state"] == "breach" and check["age"] == 30.5
    assert "published 31 hours ago (limit 26): no newer book has been taken" in check["detail"]
    (check,) = F.sync_checks(NOW - dt.timedelta(hours=6), book)
    assert check["state"] == "ok"
    (book / "sync_held.json").write_text(json.dumps({
        "asset_updated_at": "2026-12-27T11:40:15Z", "why": "the run changed backend/forecast.py"}))
    (check,) = F.sync_checks(NOW, book)
    assert check["state"] == "breach" and "is held: the run changed backend/forecast.py" in check["detail"]
    assert check["detail"].endswith("Fast-forward the live checkout first")
