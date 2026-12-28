"""Key insights' lists as click lists with a fold (frontend/ki_lists.py) and the cards a
row opens (frontend/ki_cards.py).

What can go wrong: a row in the fold that cannot be clicked, a fold that hides the first
rows, a head that takes a click, two elements in one row shifting every click tag after
them, the frame drawing rows without their styles, or a card stating a figure the row
does not hold.
"""

import html
import pathlib
import re
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import ki_cards as KC  # noqa: E402
import ki_lists as KL  # noqa: E402

BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")


def _visible(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _row(r):
    return f'<div class="ki-ro"><span class="n">{r}</span></div>'


def test_the_first_rows_show_and_the_rest_fold_with_their_own_ids():
    out = KL.listing(list("abcde"), 3, _row, start=100)
    assert [x["id"] for x in out] == [100, 101, 102, None]
    fold = out[-1]["html"]
    assert fold.startswith('<details class="ki-more">') and "2 more" in fold
    assert re.findall(r'data-id="(\d+)" tabindex="0" role="button"', fold) == ["103", "104"]
    assert KL.listing(list("ab"), 3, _row) == [{"id": 0, "html": _row("a")},
                                               {"id": 1, "html": _row("b")}]


def test_a_plain_line_is_one_element_and_takes_no_click():
    line = KL.plain('<div class="sec ki-sec">A</div><div class="ki-empty">B</div>')
    assert line["id"] is None
    assert line["html"].startswith('<div class="ki-plain">') and line["html"].endswith("</div>")


def test_the_frame_carries_the_rows_styles():
    for cls in (".ki-ro", ".ki-ex", ".ki-ka", ".ki-more", ".sec-label"):
        assert cls in KL.CSS, cls
    assert "@media" not in KL._lift("@media (x) { .ki-ro { a: b; } } .ki-ex { c: d; }")


def test_a_readout_card_says_what_and_when_and_links_the_registry():
    card = KC.readout_card({"asset": "Ixo-vec", "when": "Dec 2026", "date_text": "est. Dec 2026",
                            "estimated": True, "event": "Phase 3 readout", "short": "Ph 3",
                            "indication": "macular degeneration", "pipeline": True,
                            "tip": "A Phase 3 study · NCT01234567"})
    text = _visible(card)
    assert "Ixo-vec: Phase 3 readout in macular degeneration, expected about Dec 2026" in text
    assert 'href="https://clinicaltrials.gov/study/NCT01234567"' in card
    assert "in the pipeline" in text and "A Phase 3 study" in text
    assert KC.readout_card({}) == ""


def test_an_asset_cards_next_gate_is_words_and_never_the_record():
    def said(gate):
        return _visible(KC.asset_card({"name": "Beta", "kind": "pipeline", "value": 2.0,
                                       "pos": 0.5, "gate": gate}))
    assert "FDA decision" in said({"label": "FDA decision", "month": ""})
    assert "Phase 3 readout, Jun 2027" in said({"label": "Phase 3 readout", "month": "2027-06"})
    assert "{" not in said({"label": "FDA decision", "month": ""})
    assert "Next gate" not in said(None)


def test_an_asset_card_states_only_the_rows_figures():
    card = KC.asset_card({"name": "Retatrutide", "kind": "pipeline", "value": 21.07,
                          "text": "21.07", "pos": 0.62, "success": 30.0, "failure": 2.0,
                          "meta": "Ph 3 · Jun 2027", "tip": "Retatrutide · chance of approval 62%"})
    text = _visible(card)
    assert "Retatrutide is worth $21.07 a share after its 62% chance of approval." in text
    assert "$30.00" in text and "$2.00" in text and "Jun 2027" in text
    assert "chance of approval 62%" not in text.split("What the value rests on")[-1]
    unvalued = _visible(KC.asset_card({"name": "Mix", "kind": "marketed", "value": 0.12,
                                       "text": "12%"}))
    assert "Mix is 12% of revenue." in unvalued and "$0.12" not in unvalued


def test_an_expiry_card_names_the_basis_and_never_invents_a_value():
    text = _visible(KC.expiry_card({"asset": "Taltz", "when": "2030", "kind": "patent",
                                    "share_text": "5.5%", "value": None, "tip": "Taltz · patent"}))
    assert "Taltz loses its patent protection 2030." in text and "5.5%" in text
    assert "the model holds no separate value" in text
    for word in BANNED:
        assert word not in text.lower()
    assert "—" not in text


def test_a_fitted_list_tags_every_row_and_always_has_its_fold():
    # The fitted copy moves rows between a group and its fold in the frame, so each row
    # carries its own id and group, and a group with every row shown still has a fold.
    import ki_lists as KL
    rows = [(5, '<div class="ki-ro">a</div>'), (6, '<div class="ki-ro">b</div>'),
            (7, '<div class="ki-ro">c</div>')]
    got = KL.fit_listing(rows, 2, "ro")
    assert [r["id"] for r in got] == [None, None, None]
    assert got[0]["html"].startswith('<div data-g="ro" data-id="5" tabindex="0" role="button"')
    fold = got[-1]["html"]
    assert fold.startswith('<details class="ki-more" data-g="ro" data-noun="more">')
    assert 'data-id="7"' in fold and "<span>1 more</span>" in fold
    whole = KL.fit_listing(rows, 3, "ro")[-1]["html"]
    assert " hidden>" in whole and "<span>0 more</span>" in whole
    assert ".ki-aq-key" in KL.lift((".ki-aq-key",))
