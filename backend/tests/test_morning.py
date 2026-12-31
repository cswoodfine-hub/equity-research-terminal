"""The morning note and the morning read (morning.py, morning_evidence.py): what is checked in
a model's lines, what stands where they fail, and what is kept."""

import datetime as dt
import json

import pytest

import db
import llm
import morning as M
import morning_evidence as E

DAY = dt.date(2026, 12, 31)
FACTS = [
    {"id": "F1", "topic": "value", "key": "value", "day": "2026-12-30", "press": False, "url": "",
     "source": "our valuation", "text": "Our value is $24.03 a share against a close of $27.42 on 30 December 2026."},
    {"id": "F2", "topic": "value", "key": "line:1", "day": None, "press": False, "url": "", "source": "our valuation",
     "text": "VK2735 carries $31.26 of our value a share, 114% of the share price. It is in Phase 3 and we put its "
             "approval odds at 56%.", "brief": "VK2735 is the largest part of our value at $31.26 a share."},
    {"id": "F3", "topic": "move", "key": "move:VKTX:2026-12-30", "day": "2026-12-30", "press": False, "url": "",
     "source": "share prices", "text": "Viking Therapeutics shares fell 2.8% on 30 December 2026. The largest day was "
     "21 December 2026, when they fell 27.7%.", "brief": "The shares fell 2.8% on 30 Dec."},
    {"id": "F4", "topic": "news", "key": "pulse:9", "day": "2026-12-21", "press": True, "own": True,
     "url": "https://example.com/a", "source": "trade press, summarised by AI",
     "text": "On 21 December 2026: AbbVie licenses Raynovent's RAY1225 for $150m upfront.",
     "brief": "AbbVie licenses Raynovent's RAY1225 for $150m upfront (21 Dec)."},
    {"id": "F5", "topic": "next", "key": "cat:1:x", "day": None, "press": False, "url": "", "source": "the regulator's date",
     "text": "VK2735: a trial result, in July 2027. Success would add $18.44 a share to our value, making it $42.46.",
     "brief": "VK2735: Phase 3 result in July 2027."},
]
HELD = {f["id"]: f for f in FACTS}


def _s(text, *ids):
    return {"text": text, "facts": list(ids)}


def _wrong(text, *ids):
    return " | ".join(M.check_sentence(_s(text, *ids), HELD, {"zepbound", "roche"}, "Viking Therapeutics VKTX")[0])


GOOD = {"lead": _s("Viking now has to stand on its own data.", "F2"),
        "rows": [{"label": "Changed", "sentences": [
                     _s("AbbVie licensed a rival drug, RAY1225, on 21 December for $150m upfront.", "F4"),
                     _s("Viking fell 27.7% that day.", "F3")]},
                 {"label": "Our read", "sentences": [_s("VK2735 is $31.26 of our value a share, at 56% odds.", "F2")]},
                 {"label": "Next", "sentences": [_s("Its result is due in July 2027 and success makes our value $42.", "F5")]}]}


def test_a_note_that_holds_to_its_facts_passes_and_marks_the_press():
    body, wrong = M.check_note(GOOD, FACTS, set(), "Viking Therapeutics VKTX")
    assert wrong == []
    assert body["lead"] == "Viking now has to stand on its own data."
    changed = dict(body["rows"])["Changed"]
    assert changed == ("AbbVie licensed a rival drug, RAY1225, on 21 December for $150m upfront (trade press). "
                       "Viking fell 27.7% that day.")
    assert body["sources"]["Changed"] == ["F4", "F3"]


@pytest.mark.parametrize("text, ids, said", [
    ("Viking fell 31% that day.", ("F3",), "the figure 31% is not in the facts"),
    ("Our value is $31.26 a share.", ("F3",), "the figure $31.26"),          # true, but not of what it cites
    ("Viking rose 2.8% on 30 December.", ("F3",), "the other way"),
    ("The result is due on 14 July.", ("F5",), "the date 14 jul"),
    ("Roche is ahead in this class.", ("F2",), "the name Roche"),
    ("It leads. Zepbound is the rival to beat.", ("F2",), "the name Zepbound"),
    ("The shares have lost a third of their value.", ("F3",), "worked out"),
    ("Investors should wait for the result.", ("F5",), "advice"),
    ("The shares fell because of the licence.", ("F3",), "a cause for a share price move"),
    ("This is a pivotal trial for VK2735.", ("F2",), "a banned word"),
    ("VK2735 is large; the rest is small.", ("F2",), "semicolon"),
    ("VK2735 matters.", ("F9",), "cites no fact"),
    ("VK2735 matters.", (), "cites no fact"),
])
def test_a_sentence_the_facts_do_not_carry_is_refused(text, ids, said):
    assert said in _wrong(text, *ids)


@pytest.mark.parametrize("text, ids", [
    ("Viking fell 28% on 21 December.", ("F3",)),                     # an honest rounding
    ("Success takes our value to about $42.", ("F5",)),
    ("Our VK2735 odds are 56%.", ("F2",)),
    ("Success matters here.", ("F2",)),                               # an ordinary word opening a sentence
])
def test_a_rounding_and_an_ordinary_word_are_let_through(text, ids):
    assert _wrong(text, *ids) == ""


def test_a_day_is_named_and_an_opinion_is_not_marked_as_the_press():
    assert "goes stale" in _wrong("The result is due tomorrow.", "F5")
    note = json.loads(json.dumps(GOOD))
    note["rows"][1]["sentences"] = [_s("Price now looks like our weakest input.", "F4")]
    body, wrong = M.check_note(note, FACTS, set(), "Viking Therapeutics VKTX")
    assert wrong == [] and dict(body["rows"])["Our read"] == "Price now looks like our weakest input."


@pytest.mark.parametrize("exact, said", [
    ("43.90%", "44%"), ("5.24%", "5.2%"), ("$3,892,609 a patient", "$3,890,000 a patient"),
    ("$15,652mm", "$15.7bn"), ("$4,420 a patient", "$4,420 a patient"), ("2033", "2033")])
def test_a_break_point_is_rounded_to_what_it_can_bear(exact, said):
    assert E.rounded(exact) == said


def test_a_press_claim_known_to_be_wrong_is_put_right():
    said = E.corrected("Retail follows at $299, matching Lilly's (LLY) Zepbound cash price.")
    assert "matching" not in said and "starting dose" in said
    assert E.corrected(None) is None and E.corrected("Nothing to put right.") == "Nothing to put right."


def test_a_drugs_own_results_are_told_and_a_disease_it_failed_in_ties_it_to_nobody(tmp_path):
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BIIB', 'Biogen')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name) VALUES (1, 1, 'Litifilimab')")
    conn.executemany("INSERT INTO indications (id, name) VALUES (?, ?)", [(1, "Systemic lupus"), (2, "Skin lupus")])
    conn.executemany("INSERT INTO asset_indications (id, asset_id, indication_id, phase) VALUES (?, 1, ?, 'Phase 3')",
                     [(1, 1), (2, 2)])
    for i, (link, kind, way, said) in enumerate([
            (1, "data readout", "missed", "TOPAZ-1 did not meet its primary endpoint."),
            (2, "data readout", "met", "AMETHYST met its primary endpoint."),
            (2, "PDUFA", "missed", "The FDA sent a letter.")], 1):
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, asset_indication_id, catalyst_type, title,"
                     " expected_date, status) VALUES (?, 1, 1, ?, ?, 't', '2026-12-03', ?)", (i, link, kind, way))
        conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at, source, evidence)"
                     " VALUES (?, ?, '2026-12-03', '2026-12-03', 'hand', ?)", (i, way, f"https://x.com/a: {said}"))
    conn.commit()
    assert {(way, said) for _, way, said in E.results(conn, 1, DAY)} == {
        ("missed", "TOPAZ-1 did not meet its primary endpoint."), ("met", "AMETHYST met its primary endpoint.")}
    assert E.failed_in(conn, 1) == {"systemic lupus"}
    conn.close()


def test_the_shape_and_the_length_are_held():
    long = {**GOOD, "rows": [{"label": "Changed", "sentences": [_s("VK2735 is in Phase 3 now. " * 45, "F2")]}]}
    _, wrong = M.check_note(long, FACTS, set(), "Viking Therapeutics")
    assert any("needs a Changed row and an Our read row" in w for w in wrong)
    assert any("words" in w for w in wrong)


def test_a_failed_note_is_asked_for_once_more_with_the_reasons():
    asked = []

    def ask(system, user, schema, spent):
        asked.append(user)
        spent.update(input_tokens=1000, output_tokens=500)
        bad = {**GOOD, "lead": _s("Viking is worth $99 a share.", "F1")}
        return json.dumps(bad if len(asked) == 1 else GOOD)

    got = M.write("s", "the facts", M.NOTE_SCHEMA, lambda r: M.check_note(r, FACTS, set(), "Viking Therapeutics"), ask)
    assert got["body"] and got["tries"] == 2 and (got["tokens_in"], got["tokens_out"]) == (2000, 1000)
    assert "the figure $99" in asked[1]

    got = M.write("s", "f", M.NOTE_SCHEMA, lambda r: (r, ["still wrong"]), lambda *a: json.dumps(GOOD))
    assert got["body"] is None and got["problem"] == "still wrong"

    def down(*a):
        raise RuntimeError("overloaded")
    got = M.write("s", "f", M.NOTE_SCHEMA, lambda r: (r, []), down)
    assert got["body"] is None and "overloaded" in got["problem"]


def test_the_rules_version_keeps_the_layout_and_says_who_said_it():
    body = M.rules_note(FACTS)
    assert body["lead"] == "AbbVie licenses Raynovent's RAY1225 for $150m upfront (21 Dec) (trade press)."
    assert [r[0] for r in body["rows"]] == ["Changed", "Our read", "Next"]
    assert M.rules_note([]) == {"lead": "", "rows": [], "sources": {}}


READ = [{"id": "F1", "topic": "story", "key": "a", "day": "2026-12-30", "press": True, "url": "", "source": "press",
         "tickers": ["SNY"], "size": 0.03, "text": "Cogent: the FDA moved its decision to 30 March 2027. What we carry: "
         "Ayvakit is $1.42 of our value a share of Sanofi (SNY), 2.7% of its price."},
        {"id": "F2", "topic": "story", "key": "b", "day": "2026-12-30", "press": True, "url": "", "source": "press",
         "tickers": [], "size": 0.0, "text": "Seres: exploring alternatives. No company we cover is in it."}]


def test_a_read_names_only_covered_companies_in_the_facts_it_cites():
    good = {"lead": _s("Sanofi keeps its lead for longer.", "F1"),
            "rows": [{"tickers": ["SNY"], "sentences": [_s("The FDA moved Cogent's decision to 30 March.", "F1")]}],
            "no_effect": [_s("Seres is exploring its options.", "F2")]}
    body, wrong = M.check_read(good, READ, set(), {"SNY", "BMY"})
    assert wrong == [] and [r[0] for r in body["rows"]] == ["SNY", "No effect"]
    good["rows"][0]["tickers"] = ["BMY"]
    assert "BMY is not a covered company in the facts" in " ".join(M.check_read(good, READ, set(), {"SNY", "BMY"})[1])
    plain = M.rules_read(READ)
    assert plain["lead"] and plain["rows"][-1][0] == "No effect"


def test_what_is_written_is_kept_and_the_newest_is_shown(tmp_path):
    path = tmp_path / "m.db"
    db.init(path)
    conn = db.get_connection(path)
    assert M.latest(conn, "VKTX") is None
    for lead, by in (("First.", "rules"), ("Second.", "claude-opus-5-6")):
        M.store(conn, "VKTX", "2026-12-31", {"body": {"lead": lead, "rows": [["Next", "x"]], "sources": {"Next": ["F4"]}},
                                            "facts": FACTS, "by": by, "basis": {"value": 24.03, "close": 27.42}})
    got = M.latest(conn, "VKTX")
    assert (got["lead"], got["by"], got["basis"]["value"]) == ("Second.", "claude-opus-5-6", 24.03)
    assert got["sources"]["Next"][0]["url"] == "https://example.com/a"
    assert conn.execute("SELECT count(*) FROM morning_notes").fetchone()[0] == 2


def test_a_note_is_written_again_only_when_something_is_new():
    last = {"date": "2026-12-30", "by": "claude-opus-5-6", "problem": None}
    quiet = [dict(FACTS[3], day="2026-12-21")]
    assert not M.due(quiet, last, None, DAY)
    assert M.due([dict(FACTS[3], day="2026-12-31")], last, None, DAY)
    assert M.due(quiet, None, None, DAY)                                  # the first note looks back further
    assert not M.due(quiet, {"date": "2026-12-30", "by": "rules", "problem": "failed"}, None, DAY)
    assert M.due([], dict(last, date="2026-12-20"), None, DAY)            # ten days old
    assert M.due([], last, {"d1": -0.12, "habit": 0.02}, DAY)
    assert not M.due(quiet, dict(last, date="2026-12-31"), {"d1": -0.12, "habit": 0.02}, DAY)


def test_no_model_is_asked_unless_it_is_switched_on(monkeypatch):
    monkeypatch.delenv("MORNING_NOTES", raising=False)
    assert not M.switched_on()
    monkeypatch.setenv("MORNING_NOTES", "on")
    assert M.switched_on()
    assert M.cost(1_000_000, 100_000, "claude-opus-5-6") == pytest.approx(6.0)


def test_a_figure_is_read_the_way_it_is_written():
    kinds = [(k, f) for k, f, *_ in M.numbers("KYV-101 at $1.3bn, 27.7% and 56 patients in Phase 3")]
    assert kinds == [("money", 1.3e9), ("pct", 27.7), ("n", 56), ("n", 3)]


def test_disease_and_company_names_are_said_the_everyday_way():
    assert E.everyday("Muscular Dystrophy, Duchenne") == "duchenne muscular dystrophy"
    assert E.everyday("Psoriasis") == "psoriasis"
    assert E.whose("Novartis") == "Novartis'" and E.whose("Pfizer") == "Pfizer's"
    assert E.clause("Short headline.") == "Short headline"
    cut = E.clause("One two three four five six seven, eight nine ten eleven twelve thirteen", 9)
    assert cut == "One two three four five six seven"


def test_one_story_told_twice_is_kept_once():
    base = {"url": "u", "press": False, "assets": [1], "quote": None}
    kept = E._once([{**base, "key": "reg:1", "day": "2026-12-15", "text": "accepted", "source": "company release"},
                    {**base, "key": "news:u", "day": "2026-12-15", "text": "The headline", "source": "company release"},
                    {**base, "key": "pulse:3", "day": "2026-12-16", "text": "press", "source": "press", "press": True}])
    assert [k["key"] for k in kept] == ["reg:1"] and kept[0]["headline"] == "The headline"


def test_the_schema_stop_reason_is_an_error_not_an_answer():
    class Part:
        type, text = "text", "{}"

    class Reply:
        stop_reason, content = "schema_enforcement_failed", [Part()]
    with pytest.raises(ValueError, match="schema"):
        llm.anthropic_text(Reply())
