"""The reply schemas the readers send as structured output must be ones the Messages API
accepts. On 2026-12-10 two were refused on every call, and the refresh read no results
and no deals: an enum on a type list, and 20 nullable fields in one schema."""
import pytest

import company_events
import readout_timing
import regulatory_events
import study_outcomes
import trial_readouts

SCHEMAS = {"trial_readouts": trial_readouts.REPLY_SCHEMA, "company_events": company_events.SCHEMA,
           "company_events check": company_events.CHECK_SCHEMA,
           "regulatory_events": regulatory_events.SCHEMA,
           "readout_timing": readout_timing.SCHEMA,
           "readout_timing item": readout_timing.SCHEMA["properties"]["items"]["items"],
           "readout_timing check": readout_timing.CHECK_SCHEMA,
           # Probed against the API on 2026-12-11 (Haiku and Sonnet), both accepted.
           "study_outcomes": study_outcomes.SCHEMA,
           "study_outcomes item": study_outcomes.SCHEMA["properties"]["items"]["items"],
           "study_outcomes check": study_outcomes.CHECK_SCHEMA}
ACCEPTED_UNIONS = 12      # the most the API was seen to accept, in trial_readouts


@pytest.mark.parametrize("name", SCHEMAS)
def test_no_enum_sits_on_a_type_list(name):
    for key, spec in SCHEMAS[name]["properties"].items():
        assert not (isinstance(spec.get("type"), list) and "enum" in spec), f"{name}.{key}"


@pytest.mark.parametrize("name", SCHEMAS)
def test_no_more_nullable_fields_than_the_api_accepts(name):
    unions = [k for k, spec in SCHEMAS[name]["properties"].items()
              if isinstance(spec.get("type"), list) or "anyOf" in spec]
    assert len(unions) <= ACCEPTED_UNIONS, f"{name}: {len(unions)} nullable fields"


def test_a_choice_can_still_be_null():
    outcome = trial_readouts.REPLY_SCHEMA["properties"]["outcome"]
    assert {"type": "null"} in outcome["anyOf"]
    assert outcome["anyOf"][0]["enum"] == ["positive", "negative"]


def test_words_the_text_does_not_state_read_as_none():
    got = company_events._reply('{"kind": "acquisition", "upfront_text": "", '
                                '"quote": "  ", "upfront_usd": null, "closed": false}')
    assert got == {"kind": "acquisition", "upfront_text": None, "quote": None,
                   "upfront_usd": None, "closed": False}
