# claude/project-thread-nvbu7d: the morning note and morning read, from linked evidence

For `CLAUDE.md`, with the desk tools or the interface. Label: facts. Display only: nothing here writes a
value, a forecast, the odds, a deal term or a catalyst. Charles chose it on 31 December 2026 ("Build it,
Claude writes, code checks").

- **The note on Key insights is four rows under one bold line.** Changed, Who else, Our read, Next. Who
  else names what happened at a rival, a partner or a drug of the same class. Our read is opinion and
  stands apart from the facts. The page's own note (`streamlit_app._ki_brief`) draws in the same rows
  wherever no morning note is on file or our value has moved more than 2% from the one it was written on.
- **The read on Universe is one bold line, then a row a story, led by its tickers**, with its size
  against our value and a last row for what has no effect. The box used to print the pulse's own
  paragraph, cut from the end where its conclusion was. That paragraph still shows where a later pulse has
  no read.
- **Code gathers the evidence** (`backend/morning_evidence.py`): the share price's moves, news on file,
  each big drug's part of our value, its odds and when they last changed, what success and failure do to
  the value, the input the price needs, dates ahead, and the news of every covered company tied to it by
  mechanism, class or disease. Each fact has an id, a date, a source and a link, and says whether it is
  the trade press's.
- **Claude writes the lines and code checks them** (`backend/morning.py`). Every figure in a line has to
  be in the facts the line cites. A line resting on the trade press alone says so. One second try is
  given with the faults named, then the rules version is stored in the same layout. The page says who
  wrote it ("by Claude, 31 Dec"). The side panel lists what each line rests on.
- **Only companies where something changed are written**, at most 45 a morning and at most
  `MORNING_BUDGET_USD` (5) in model spend. A note is kept until something new arrives.
- **Off until switched on.** The step in the pulse pass (`refresh.yml`) runs only with the repository
  variable `MORNING_NOTES` set to `on`. Run by hand with `morning_trial`, the workflow writes the notes
  on the published book, prints them with what they cost, and publishes nothing.
- **One real morning was measured on 31 December 2026** (GitHub run 52951818513, the published book): 45 notes
  and the read by `claude-opus-5-6`, 212,767 tokens in and 61,921 out, $2.09. All 46 passed the checks, 9 on
  the second try. The 45 notes fit the page uncut at 1,400 by 800 and 1,130 by 720.
- **What reading those 46 changed.** A drug's own trial results are now evidence (Biogen's note tied Roche's
  Gazyva to litifilimab in systemic lupus, where litifilimab had missed twice), and a disease it failed in
  ties it to nobody. A note names dates and never "tomorrow". Break-points are rounded. An opinion is
  marked as trade press only where it carries a press figure. These came after the measured run, so no
  model has written on them yet.
- **`data/press_corrections.csv` puts a wrong trade-press claim right before the model sees it.** One row
  so far: the briefing said Novo's $299 matches Zepbound's cash price, which is Lilly's price for the
  2.5 mg starting dose only.
- `morning_notes` (migration `202612311030`) is a working table. It is not in `HISTORY_TABLES` and travels
  only inside the published book. Routes: `GET /companies/{ticker}/morning` and `GET /morning/read`.
- **A page that tells an old decision is not news.** The FDA's "notable approvals" pages for Praluent,
  Veklury, Sogroya and Saxenda were read on 29 December 2026 as that day's approvals, though each quotes a
  decision of 2020 or 2021. The notes leave out a decision taken more than 30 days before the page. The
  rows are still in `regulatory_events`.
- `llm.judge` takes an `effort` and reports the tokens it spent; `llm.anthropic_text` raises where the
  provider stops with `schema_enforcement_failed` and does not hand back a partial answer.

## The drug card's "What it is and treats"

Asked for by Charles on 31 December 2026 ("improve this section descriptor and layout make it cleaner and
clearer"). Display only.

- **The approved uses are the label's own headings, one to a row** (`backend/label_uses.py`). Opdivo's label
  numbers 14 and the card lists 14; pressing one shows its wording. A label that does not number its uses shows
  its wording, a use to a line. Nothing is paraphrased. Before, the panel printed the label's legal text cut
  part way, beside chips that named some of the diseases in it.
- **`GET /companies/{t}/drugs`: `label.text` is now `label.uses`**, rows of `{title, words}`.
- **A disease in trials is listed only where the label does not cover it.** The registry's "Carcinoma,
  Non-Small-Cell Lung" was not matched to a label's "non-small cell lung cancer", so Opdivo showed lung cancer
  twice, once as beyond its label. "Death" (from "programmed death") and "Neoplasm, Residual" no longer count
  as diseases a drug treats. 58 marketed drugs' lists change, and with them the rivals shown on 87 cards.
- **A boxed warning is shown only where it was read off the drug's own label.** `asset_pharmacology` takes
  the first label openFDA returns for the ingredient, so Jardiance carried the lactic acidosis warning of a
  metformin combination and Tresiba the thyroid warning of Xultophy. Of the 175 marketed drugs with a label of
  their own on file and a warning from another, openFDA's copy of the drug's own label has a boxed warning for
  144, none for 28 (Jardiance, Tivicay, Tresiba, Xgeva and Sunlenca among them), and 3 could not be read (31
  December 2026). The card says so under "Not on file" for all of them.
- **Not fixed here: the source.** The clinical scorecard and the landscape still read the same rows, and the
  scorecard takes 10 points off for a boxed warning. The repair is in `fetchers/pharmacology.py` (`_label`): ask
  for the drug's own `labels.setid` first.
