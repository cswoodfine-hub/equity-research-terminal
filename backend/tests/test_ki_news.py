"""News on Key insights (frontend/ki_news.py): the company's own lines and nothing else.

What can go wrong: another company's story listed because the pulse tagged this one
among several, a routine notice crowding out the news, or a form label ("8-K: Other
events") taking a line while saying nothing.
"""

import pathlib
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import ki_news as K  # noqa: E402


def _payload(*rows):
    return {"news": [dict(zip(("source", "title", "url", "published_at"), r)) for r in rows]}


def test_only_the_companys_own_lines_are_kept():
    got = K.relevant(_payload(
        ("press_ir", "Lilly to host Innovation Day", "https://x/1", "2026-11-23"),
        ("pulse", "Lilly-Biolojic Design: antibody deal", "https://x/2", "2026-12-01"),
        ("pulse", "Biogen-METiS TechBio: LNP collaboration", "https://x/3", "2026-12-01"),
        ("pulse", "SABCS abstracts are live: J&J's JNJ-0683 shows 17.8%, and Lilly", "u", "2026-11-24"),
        ("edgar_8k", "6-K: TOTAL VOTING RIGHTS", "https://x/4", "2026-12-01"),
        ("edgar_8k", "8-K: Other events", "https://x/5", "2026-12-01"),
        ("edgar_8k", "8-K: Results of operations", "https://x/6", "2026-11-04"),
        ("press_ir", "Lilly to host Innovation Day", "https://x/7", "2026-11-22"),
    ), "LLY", "Eli Lilly and Company")
    # Newest first; the repeated release is kept once, at its newer date.
    assert [(r["title"], r["published_at"]) for r in got] == [
        ("Lilly-Biolojic Design: antibody deal", "2026-12-01"),
        ("Lilly to host Innovation Day", "2026-11-23"),
        ("8-K: Results of operations", "2026-11-04")]


def test_the_ticker_counts_only_in_capitals_and_generic_words_never():
    assert K.names("SMMT", "Summit Therapeutics Inc.") == ["SMMT", "Summit"]
    got = K.relevant(_payload(
        ("pulse", "Summit (SMMT) update: shares +15%", "u", "2026-12-01"),
        ("pulse", "Therapeutics sector falls", "u", "2026-12-01"),
        ("pulse", "smmt is not a word here", "u", "2026-12-01")), "SMMT", "Summit Therapeutics Inc.")
    assert [r["title"] for r in got] == ["Summit (SMMT) update: shares +15%"]


def test_a_row_is_one_line_with_its_source_and_the_whole_headline_on_hover():
    rows = K.relevant(_payload(("pulse", "Novartis: " + "long words " * 20, "https://x", "2026-12-01")),
                      "NVS", "Novartis AG")
    markup = K.html_rows(rows)
    assert "1 Dec" in markup and ">Pulse<" in markup and 'href="https://x"' in markup
    assert "…" in markup and 'title="Novartis: long words' in markup
    assert K.basis(rows) == "1 of 1, newest first" and K.basis([]) == ""
    assert K.html_rows(rows, shown=0).endswith('<div class="feed ki-changes ki-news"></div>')


def test_another_companys_news_that_moved_this_ones_shares_is_kept():
    title = "AbbVie (ABBV) licenses Raynovent's Phase 3 GLP-1/GIP agonist RAY1225 for $150m upfront; Viking (VKTX) -21%"
    got = K.relevant(_payload(("pulse", title, "https://x/1", "2026-12-21")), "VKTX", "Viking Therapeutics")
    assert [r["title"] for r in got] == [title]
    named = title.replace(" -21%", " watches")
    assert K.relevant(_payload(("pulse", named, "https://x/1", "2026-12-21")), "VKTX", "Viking Therapeutics") == []
