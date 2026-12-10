# Acquired models: the daily research task

A scheduled Claude Code task on the analyst's Mac, daily at 07:30 London, after the 06:00
refresh and the 06:50 sync. It models the asset of each deal a covered company has agreed
and the book does not yet value, and hands the draft to `backend/acquired_models.py`,
whose code decides whether it is written (decided by the analyst on 2026-12-10: written,
reviewed after). The task drafts; it never writes to the database or a repository file
itself.

Paths: the repository is
`~/Library/Mobile Documents/com~apple~CloudDocs/Mac Handover Backup/Novatalis Lens/ER Tool`,
run Python as `backend/.venv/bin/python` from `backend/`. Drafts go to
`~/Library/Application Support/NovatalisLens/models/drafts/`.

## Steps

1. `backend/.venv/bin/python acquired_models.py todo`. Work only the deals whose `state`
   is `to model`. Nothing to do: stop and say so in one line.
2. For each, a researcher drafts the model and an independent second reader checks it.
   Run them as separate agents; the second reader must not see the first's draft until it
   has formed its own figures.
3. Write the draft as JSON (schema below) and run
   `backend/.venv/bin/python acquired_models.py dry <draft>`, then, unless it says
   `refused`, `acquired_models.py write <draft>`. The code holds anything outside its
   checks or the price band; never edit the draft to get past a check.
4. Report each deal in one line: written, held (with the reason the code gave) or refused.

## What the researcher drafts

Only the product's own facts. The company's rows (discount rate, tax, cost lines) are
copied by the code from the acquirer's seeds and must not be drafted.

- `therapy_mode`: `chronic` (taken continuously) or `one_time` (a single course or
  administration), as `text_value`, sourced from the dosing in the study protocol.
- `forecast_start_year`: the first full year after approval, by the book's convention for a
  pipeline asset: the earliest pivotal study's primary completion plus two calendar years
  (filing and review), or where no pivotal study is registered, the last registered study's
  primary completion plus the time a Phase 3 takes in the area (`data/development_costs.csv`)
  plus filing and review (`data/fda_review_clock.csv`), as `development.py` counts it. Say
  which, and cite the registry record.
- `list_price_per_patient` in mm USD per patient-year (or per course for one_time): the
  published US list price of the nearest approved comparator in the same indication, with
  its source; `gross_to_net_pct`: the published gross-to-net for that comparator or class
  (a 10-K or a cited study), as a share; `discontinuation_pct` for a chronic therapy: a
  published annual discontinuation for the class.
- Per indication (use the book's indication name, `SELECT name FROM indications`):
  `prevalence` and `incidence`, both, since the engine builds the patient series from the
  two together (a cited epidemiology source; where the book already holds a figure for the
  disease in another seed, use the same one and cite it),
  `eligible_pct` (the share of that pool the asset's study admits, from its criteria),
  `penetration_peak_pct` (a judgement anchored on a named comparator's measured share,
  saying so), and `ramp_midpoint_year` 2.15 and `ramp_steepness` 1.005, the book's
  default curve, cited as `data/assumptions/lly_verzenio.csv`.
- `pos` on the lead indication: the row of `data/pos_by_area.csv` for the asset's area and
  the phase of its most advanced registered study, with the source written exactly as
  `data/pos_by_area.csv, the row 'Area,Phase N,value'` (the code reads it).

Every row's `source` carries a link, an SEC accession or a `data/` file, and a sentence
quoted verbatim where the source is a document. No figure without a source; a figure you
cannot source is left out, and the code will name what is missing.

## What the second reader does

Re-derives each figure from the sources independently, then compares. `agree` is true only
when every figure matches the source it cites and the indication, phase and comparator are
the right ones. Otherwise `agree` is false with the reason, and the draft is still written
to disk and run through `write`, which holds it for the analyst.

## Draft schema

```json
{"ticker": "BMY", "target": "Halia Therapeutics, Inc.", "asset": "<the register's asset cell, or the book's asset name>",
 "rows": [{"indication": null, "key": "therapy_mode", "text_value": "chronic", "source": "...", "note": "..."},
          {"indication": "Myelodysplastic Syndromes", "key": "prevalence", "value": 60000, "unit": "patients", "source": "...", "note": "..."}],
 "second_read": {"agree": true, "why": "..."}}
```

House style in every note: sentence case, no em dashes.
