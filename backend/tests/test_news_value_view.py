"""News to value's markup (news_value_view.py): pure builders on /news/value's answer."""
import pathlib
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import news_value_view as V  # noqa: E402


def test_values_read_as_the_drug_page_states_them():
    assert V.value_text("pos", 0.941) == "94.1%"
    assert V.value_text("pos", 1.0) == "100%"
    assert V.value_text("forecast_start_year", 2027.0) == "2027"
    assert V.value_text("pos", None) == "none"


def test_the_effect_says_a_share_or_that_the_input_is_not_read():
    moved = V.effect_text({"per_share": 0.0136, "currency": "CHF",
                           "rnpv_before": 1076.0, "rnpv_after": 1086.9})
    assert moved.startswith("+0.014 CHF a share") and "1,076m to 1,087m" in moved
    still = V.effect_text({"per_share": 0.0, "currency": "USD",
                           "rnpv_before": 12659.3, "rnpv_after": 12659.3})
    assert "does not read this input" in still
    assert "no value recorded" in V.effect_text(None)


def test_an_input_write_shows_old_to_new_and_its_status():
    item = {"type": "input", "asset": "Gazyva", "input": "pos", "old": 0.941, "new": 1.0,
            "status": "applied", "rule": "sizer:approval", "why": "approved in SLE",
            "effect": {"per_share": 0.0136, "currency": "CHF", "rnpv_before": 1076.0,
                       "rnpv_after": 1086.9, "indication": "Lupus"}}
    out = V.item_html(item)
    assert "Gazyva" in out and "94.1% → 100%" in out and "Lupus" in out
    assert "written" in out and "+0.014 CHF a share" in out


def test_a_register_row_and_an_escaped_headline():
    item = {"type": "register", "ticker": "SNY", "input": "pending_acquisitions.csv",
            "status": "applied", "rule": "company:acquisition",
            "row": {"target": "Insmed", "terms": "about $41.0bn"}}
    assert "pending acquisitions: Insmed, about $41.0bn" in V.item_html(item)
    head = V.head_html({"tickers": ["ROG"], "published_at": "2026-12-04", "state": "moved",
                        "title": "<script>x</script>", "url": "https://roche.test/a"})
    assert "&lt;script&gt;" in head and 'href="https://roche.test/a"' in head


def test_counts_and_rules():
    out = V.counts_html({"moved": 3, "waiting": 1, "nothing": 42, "unread": 4}, 14)
    assert "42" in out and "last 14 days" in out
    rules = V.rules_html({"sizer:approval": {"applied": 3, "reviewed": 2, "reversed": 2,
                                             "demoted": True}})
    assert "demoted" in rules


def test_the_worth_today_leads_and_the_day_of_the_write_follows_where_it_differs():
    item = {"type": "input", "status": "applied",
            "effect": {"per_share": 0.0, "currency": "USD", "rnpv_before": 12659.3,
                       "rnpv_after": 12659.3},
            "effect_now": {"per_share": 0.0079, "currency": "USD", "rnpv_now": 12914.2,
                           "rnpv_without": 12899.1}}
    out = V.worth_text(item)
    assert out.startswith("+0.008 USD a share on today's model") and "when written: +0.000" in out
    assert "later edit" in V.worth_text({"effect_now": {"superseded": True}})


def test_a_correction_by_hand_is_shown_without_buttons():
    item = {"type": "edit", "asset": "Wilserdly", "input": "pos", "old": 0.92, "new": 1.0,
            "status": "applied", "rule": "by hand", "review": "by hand",
            "effect_now": {"per_share": 0.809, "currency": "CHF", "rnpv_now": 8122.1,
                           "rnpv_without": 7472.3}}
    out = V.item_html(item)
    assert "corrected by hand" in out and "92% → 100%" in out and "+0.809 CHF a share" in out


def test_odds_on_one_indication_say_what_part_of_the_drug_they_move():
    item = {"type": "input", "status": "applied",
            "effect_now": {"per_share": 0.0136, "currency": "CHF", "rnpv_now": 1087.0,
                           "rnpv_without": 1076.0,
                           "part": {"name": "Lupus", "value": 185.0, "share": 0.17}}}
    out = V.worth_text(item)
    assert "apply to Lupus only, worth 185m of the drug's 1,087m (17%)" in out
