"""Who is told, and of what: the watch's notifications (watch._tell), its sign of life
(watch_files.beat) and the job that says when it has gone silent (deploy/watch_alarm.py)."""
import datetime as dt
import importlib.util
import json
import os
import pathlib

import notify
import watch
import watch_files

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("watch_alarm", ROOT / "deploy" / "watch_alarm.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

T0 = dt.datetime(2026, 12, 31, 12, 0, tzinfo=dt.timezone.utc)
MIN = dt.timedelta(minutes=1)


def _looks(tmp_path, beat, minutes):
    """The alarm's looks at each minute after T0, with the watch last alive at ``beat``."""
    told = []
    path = tmp_path / A.HEARTBEAT
    if beat is not None:
        path.touch()
        os.utime(path, (beat.timestamp(),) * 2)
    for m in minutes:
        A.look(tmp_path, tmp_path, T0 + m * MIN, mac=lambda t, x, m=m: told.append((m, t)) or True,
               phone=lambda t, x, name: False, out=lambda line: None)
    return told


def test_a_silent_watch_is_told_once_then_again_after_six_hours(tmp_path):
    told = _looks(tmp_path, T0, range(0, 420, 10))
    assert [m for m, _ in told] == [40, 400] and told[0][1] == "The watch has gone silent"


def test_a_watch_that_comes_back_is_told_too(tmp_path):
    assert len(_looks(tmp_path, T0, range(0, 60, 10))) == 1
    assert _looks(tmp_path, T0 + 58 * MIN, [60, 70]) == [(60, "The watch is running again")]


def test_a_mac_that_has_just_woken_waits_one_look(tmp_path):
    """Asleep from minute 10 to minute 200: the first look finds an old sign of life, and
    the watch, woken with it, has not had its minute yet."""
    assert _looks(tmp_path, T0, [0, 10, 200]) == []
    assert _looks(tmp_path, T0 + 201 * MIN, [210]) == []
    # And one that stays silent after waking is told at the next look.
    assert [m for m, _ in _looks(tmp_path, T0, [400, 410])] == [410]


def test_a_watch_that_never_beat_is_not_called_silent(tmp_path):
    assert _looks(tmp_path, None, [0, 10, 100, 110]) == []


def test_the_phone_is_off_until_a_topic_is_made(tmp_path, monkeypatch):
    said = []
    assert A.topic(tmp_path) is None and A.notify_phone("t", "x", None) is False
    A.main(["--phone-on"], tmp_path, said.append)
    name = A.topic(tmp_path)
    assert len(name) > 25 and any(name in line for line in said)
    assert (tmp_path / A.TOPIC_FILE).stat().st_mode & 0o077 == 0
    A.main(["--phone-on"], tmp_path, said.append)
    assert A.topic(tmp_path) == name                      # asked again, the same topic
    monkeypatch.setattr(notify, "TOPIC_FILE", tmp_path / A.TOPIC_FILE)
    assert notify.topic() == name                         # one home for both senders
    A.main(["--phone-off"], tmp_path, said.append)
    assert A.topic(tmp_path) is None


def test_both_sides_name_the_same_files():
    assert A.HEARTBEAT == watch_files.HEARTBEAT and A.LOG_DIR == watch_files.LOG_DIR
    assert A.APP_DIR / A.TOPIC_FILE == notify.TOPIC_FILE


def test_the_loop_shows_it_is_alive(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(tmp_path / "watch.ndjson"))
    watch_files.beat()
    assert (tmp_path / "watch_heartbeat").exists()
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", "")
    watch_files.beat()                                    # off with the log, and no error


# --- what a pass tells ------------------------------------------------------------------
def _sent(monkeypatch, tmp_path):
    sent = []
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(tmp_path / "watch.ndjson"))
    monkeypatch.setattr(notify, "send",
                        lambda title, text, phone=None: sent.append((title, text, phone)))
    return sent


def test_an_event_held_for_a_person_is_told_and_the_phone_gets_no_figure(tmp_path, monkeypatch):
    sent = _sent(monkeypatch, tmp_path)
    watch._tell({"held": [{"ticker": "PRAX", "name": "relutrigine",
                           "reason": "a step of 0.407 on pos is past the 0.4 allowed"}],
                 "read": {"asset_rules": {"lines": ["PRAX relutrigine waits for you: hold"]}}})
    [(title, text, phone)] = sent                         # not also "moved the book"
    assert title.endswith("an event waits for you") and "0.407" in text
    assert phone == "PRAX relutrigine. Nothing was changed."


def test_news_read_and_not_used_is_told_once(tmp_path, monkeypatch):
    sent = _sent(monkeypatch, tmp_path)
    result = {"read": {"regulatory_events": {
        "dropped": ["CABA: 8-K: clinical_hold on rese-cel: the document does not name it"],
        "unread": ["NVO: FDA approves Glemway"], "unmatched": []}}}
    watch._tell(result)
    watch._tell(result)
    [(title, text, phone)] = sent
    assert title.endswith("news read and not used") and text == phone
    assert "CABA" in text and "NVO: FDA approves Glemway (the page would not open)" in text
    assert len(json.loads((tmp_path / watch.TOLD_FILE).read_text())) == 2


def test_a_quiet_pass_tells_nobody(tmp_path, monkeypatch):
    sent = _sent(monkeypatch, tmp_path)
    watch._tell({"look": {"asked": 150, "new": {}}})
    assert sent == []


def test_the_early_window_covers_the_european_releases():
    at = lambda d, h, m: watch.full_every(dt.datetime(2026, 12, d, h, m, tzinfo=dt.timezone.utc))  # noqa: E731
    assert at(31, 7, 0) == at(31, 5, 0) == watch.BUSY_MINUTES
    assert at(31, 9, 0) == at(26, 7, 0) == 60             # later, and on a Saturday


def test_the_line_of_a_pass_says_what_it_read_again_and_changed():
    """2026-12-31 14:17: 20 releases read again, volrustomig taken to nil, and the line said
    0 new releases and 0 new filings."""
    said = watch.sentence({
        "seconds": 336.6, "look": {"asked": 146, "new": {"press": 0, "filings": 0, "fda": 1}},
        "held": [{"ticker": "CABA", "name": "rese-cel", "reason": "paused"}],
        "read": {"errors": [], "regulatory_events": {"read": 20, "decisions": 9},
                 "asset_rules": {"lines": ["AZN Volrustomig: pos 0.05 to 0 (rule)",
                                           "CABA rese-cel waits for you: paused"]}}})
    assert "and 1 from FDA" in said and "read 20 announcements for a decision, 9 carried" in said
    assert "changed AZN Volrustomig: pos 0.05 to 0 (rule)" in said
    assert "1 waits for a person" in said and "CABA" not in said
