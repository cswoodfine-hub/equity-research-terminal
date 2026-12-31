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
