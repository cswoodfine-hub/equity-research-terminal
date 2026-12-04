# How a draft seed is written

For the research agents that draft seeds into this folder, from what the first two drafts
(GSK's Jideytro and Nelkarmi, loaded 2026-12-04) taught. Read `CLAUDE.md` first.

## Where things go

- Write only `data/assumptions_drafts/<ticker>_<brand>.csv` (lower case, the brand or the
  generic where there is no brand). Never edit `data/assumptions/`, code, or the database.
  Open `backend/er_tool.db` read-only if you read it at all.
- Same header and columns as every seed:
  `ticker,brand,indication,region,scenario,key,year,value,text_value,unit,source,note`.
- `brand` must be the asset's brand or generic exactly as the book stores it. Say in your
  report what you used and whether the book holds an asset by that name (read-only query on
  `assets` joined to `companies`).
- An indication name must already exist in the `indications` table. A line of therapy or a
  sub-population that does not exist needs a row in `data/subpopulation_indications.csv`:
  do not add it, write the proposed row (ticker, asset, mesh_id empty, term,
  parent_mesh_id, nct_ids, label_covers, basis) in your report.

## The company rows

Copy the company block (beta, cogs_pct, cost_of_debt, debt_weight, erp, other_costs_pct,
rd_pct, risk_free, sga_pct, tax_rate) verbatim, sources included, from an existing seed of
the same company that carries the full set at the values most of that company's seeds
share. Say which file. Prices are in the company's reporting currency (GSK GBP, Sanofi EUR,
Novartis USD, and so on: check the company's other seeds), converted at the book's rate
(`fx_rates`, the latest `as_of`), stated in the row.

## Marketed or built from patients

- A product the company reports on a line of its own: `therapy_mode` `marketed`, anchored
  on the reported revenue (`base_revenue` and growth rows), as `gsk_jemperli.csv` is. Read
  the newest filing that reports it.
- A launch with no reported line, or a compound in trials: built from patients, `chronic`
  (a drug taken until it stops working) or `one_time` (a course billed once), as
  `bmy_augtyro.csv` and `lly_cleminorexton.csv` are.

## Prices: the launch-year trap

CMS Medicare spending per beneficiary in a drug's first year covers a fraction of a year
(Augtyro's 2024 figure: 0.26 of a year on drug), so taken as an annual price it understates
three to four times, and the stopping rate measured on the same patients overstates.

- Prefer a published list price (WAC) per month or per course where a free source gives it.
- Otherwise price per year on drug: CMS gross spending over standardised 30-day fills, times
  365/30 (`drug_demand`, `partd_prescribing`). For an oral oncology drug use the book's
  gross-to-net of 0.18 (`lly_verzenio.csv`); the house 0.5 Part D convention belongs to a
  per-beneficiary figure in a mature year.
- Stopping rate from a published median duration of treatment or progression-free survival
  in the matching line, at a constant hazard. The engine bills each start 1/rate years (the
  stock is carried at 1 - rate a year), so the rate that bills the mean time on drug is the
  hazard itself: ln 2 x 12 / median_months, capped at 1.0. Not 1 - 0.5^(12/median_months),
  which overbills (a 35.7-month median: 4.81 billed years against a 4.29-year mean). Cite
  the trial and paper.
- Later-line cancer drugs may bill one course a start (`discontinuation_pct` 1.0 and the
  price for a course, as `rvmd_rasonque.csv`). A first-line layer of such a drug states its
  own yearly price and stopping rate on its own indication rows: since 2026-12-04 the engine
  keeps such a layer as its own stock at its own terms (`forecast.build`).

## Layers and odds

An indication the label does not cover is a layer: `base_pool_overlap_pct` (the share of
its pool the approved business already treats) and `pos` (its odds). A layer with no `pos`
adds nothing to the value. Use the book's own transition rates (`data/pos_transitions.csv`,
`data/pos_by_area.csv`) for the phase it is in, as other seeds cite them.

## Every number

A source a reader can check (accession, press release URL, DailyMed set id, PMID or DOI,
CMS dataset id, a book file and row). Free sources only; no sell-side estimate as an input.
Where only an analogue is possible, label it `JUDGEMENT` in the source with the reasoning.
Where nothing sourced is possible, leave the row out and list it as a gap. Royalties and
licences: read the newest 10-K for what is owed on the product and set `economics_share`
(netted as 1 - royalty / pre-tax margin from the cost rows, as `gsk_nelkarmi.csv` does).

Style: no em dashes; never the words additionally, highlight, underscore, pivotal,
showcase, testament. No personal details in any web request.

## The report

1. The file written and the asset name it is keyed to (and whether the book holds it).
2. A table of the product rows: key, indication, value, one-line source.
3. Every JUDGEMENT and every gap.
4. Proposed `subpopulation_indications.csv` rows, if any.
5. Anything that contradicts the brief.
