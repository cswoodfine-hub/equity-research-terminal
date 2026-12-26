"""The provenance strip and the part table (frontend/provenance_view.py): pure builders on
the fair-value payload's ``provenance`` block and an asset forecast's parts (roadmap R5)."""

import html
import pathlib
import re
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import provenance_view as V  # noqa: E402

BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")


def _visible(markup):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _prov(gated):
    words = {"A": "bottom-up", "B": "company guidance", "C": "broker or consensus",
             "D": "extrapolation", "E": "proxy"}
    shares = {"A": 0.19, "B": 0.0, "C": 0.81, "D": 0.0, "E": 0.0}
    return {"classes": {c: {"words": w, "share": shares[c], "per_share": 1.0}
                        for c, w in words.items()},
            "c_share": 0.89 if gated else 0.12, "gated": gated,
            "words": ("revenue set by brokers', aggregators' or the consensus's figures "
                      "carries 89% of the size of its equity, so a call or a comparison "
                      "with the street would restate the street's own view as the book's")
            if gated else None,
            "c_parts": [{"name": "ulixacaltamide", "part": "base", "per_share": 424.16},
                        {"name": "vormatrigine", "part": "Seizures", "per_share": 9.01}]}


def test_the_strip_names_every_class_in_words_and_says_why_a_gated_value_is_not_rated():
    text = _visible(V.strip_html(_prov(True), lambda v: f"${v:,.2f}"))
    for words in ("bottom-up 19%", "broker or consensus 81%", "extrapolation 0%"):
        assert words in text
    assert "89% of the size of equity" in text
    assert "Not rated, and no comparison with the street" in text
    assert "ulixacaltamide $424.16" in text and "vormatrigine, Seizures $9.01" in text


def test_an_ungated_value_gets_the_mix_and_nothing_more():
    text = _visible(V.strip_html(_prov(False)))
    assert "broker or consensus" in text and "Not rated" not in text


def test_nothing_is_drawn_without_a_payload():
    assert V.strip_html(None) == "" and V.parts_html([]) == ""


def test_the_part_table_escapes_and_names_the_approved_business():
    parts = [{"part": "base", "weight": 0.9, "words": "broker or consensus",
              "why": "launch peak: Guggenheim <models> $6bn"},
             {"part": "Seizures", "weight": 0.1, "words": "bottom-up", "why": None}]
    markup = V.parts_html(parts, {"status": "held", "note": "held at 630mm"})
    assert "<models>" not in markup and "&lt;models&gt;" in markup
    text = _visible(markup)
    assert "approved business 90%" in text and "Seizures 10%" in text
    assert "held at 630mm" in text


def test_the_copy_keeps_the_house_style():
    text = (_visible(V.strip_html(_prov(True))) + " "
            + _visible(V.parts_html([{"part": "base", "weight": 1.0,
                                      "words": "proxy", "why": "x"}])))
    assert "—" not in text
    assert not any(word in text.lower() for word in BANNED)
