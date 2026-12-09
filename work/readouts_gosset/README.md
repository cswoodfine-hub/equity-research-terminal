# Conference leads for the readout sweep (9 December 2026)

A lookup list for Phase 1 steps 3 and 4 of `docs/plans/2026-12-09-nothing-unaccounted.md`
(on `claude/news-pipeline-backend`): the readout gates closed unknown and the ones past
their date and still pending. For each, the conference abstracts that name the study, so
the sweep can read the page where a result may sit that the press feeds never carried.
NIMBLE was one: its result was at AAN 2026 and in a Regeneron release, and the book held
it unknown until 7 December.

**Nothing here is a result.** No outcome has been read. A row is a page to open. A gate
closes only from the page's own words, through `data/announced_readouts.csv` or the
review list, as the sweep already does.

## What is in `leads.csv`

One row a lead; a gate with no lead has one row saying so.

| Column | Meaning |
|---|---|
| `catalyst_id`, `ticker`, `asset`, `nct_id`, `phase`, `expected_date`, `status` | the gate, as the published book held it on 9 December |
| `valued` | yes when the asset has a seed, so a result can move a value |
| `lead` | `abstract`; or `none found`; or `not fully searched` (see limits) |
| `meeting`, `date`, `title`, `url` | the presentation, as its publisher lists it. A DOI link where one exists |
| `tied_by` | `stated in the abstract` when the abstract names the trial number; `matched by Gosset` when the index tied it |
| `first_read` | a sort by the title alone: `primary result`, `secondary or subgroup`, `design or baseline`, `other`. Rough, made by pattern, to order the reading. Not a judgement of the content |

Rows for a gate run best class first, newest first. Compare each lead's date with the
gate's expected date: an abstract older than the readout is an interim or another
analysis, not the result the gate waits for.

## The numbers

| | |
|---|---|
| Gates listed | 210: 155 unknown, 55 past their date and pending |
| Gates with at least one abstract | 107, with 499 abstracts between them |
| Gates with a lead whose title reads as a primary result | 62 |
| Phase 3 gates on valued drugs | 117: 59 with a lead, 42 of them a primary-result title |
| Leads by first read | 138 primary result, 202 secondary or subgroup, 45 design or baseline, 114 other |
| Gates with no lead | 69 none found, 34 not fully searched |

The book read here is the published one of 9 December (`data-latest`), which does not yet
carry the fixes on `claude/news-pipeline-backend`. The Mac's live book counts more gates
(230 unknown that day); those not in this list were not searched.

## How it was made, and its limits

- Found with Gosset's conference index (`find_conference_abstracts`, by trial number, 33
  numbers a query) on 9 December. Gosset was the finder only. The file holds the
  publisher's title, date and link and nothing of Gosset's own (no ids, scores or
  summaries), because this repository is public and Gosset's terms were not read.
- The account allows 200 distinct conference records in 30 days. Two of the seven
  queries returned 100 of 145 and 100 of 111 records before the limit stopped the second
  pages, so the 34 gates in those queries with no lead are marked `not fully searched`,
  not `none found`.
- Company releases were not searched here. Gosset's event and news index returned no
  trial results for AstraZeneca and, for Regeneron, only the Livsayis approval, so it
  adds nothing to the sweep's own reading of releases and filings.
- Most abstracts never name a trial number, so `none found` means none tied to the
  number, not that nothing was presented.

Four of five sampled links opened; the fifth, on Wiley, refuses automated reads.
