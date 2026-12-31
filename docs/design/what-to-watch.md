# What to watch

The dated events ahead of a company, and what has just happened, on the three pages where
they are used. Built 23 December 2026 from the signal, event and date table in a research
note on Bristol Myers Squibb.

## Where it is drawn

Redrawn on 31 December 2026 for the one-screen pages. `frontend/watch_view.py` turns the
calendar into rows and each page's frame draws them.

- **Universe, "What to watch".** Every covered company, 30 days or 90. The panel holds about
  ten rows, so it leads with what has just happened or is late, FDA days and stakes of 3% of
  the price or more, then other firm days, then periods and estimates. A signal with a row worth
  showing keeps one, so readouts do not crowd out a meeting. What it shows stays in date order. The last line opens the whole list. Officers count here only at the head of
  a company.
- **Key insights and Catalysts, "What else to watch".** One company, twelve months. Those
  pages list its own readouts, FDA dates and exclusivity losses already, so this holds the
  rest. Where there is room for a few, the company's own come before what is dated for every
  company. A partner's study of a drug the page lists itself appears only once it has a
  result.

## What a row says

| Part | Rule |
|---|---|
| Date | In the fewest words its source supports: "21 Jan", "Q1 2027", "11 to 14 Jan", "by 31 Dec", "no date". It links to the source. |
| Hover | How firm the date is, in words, and when a hand-kept row was last checked. A registry estimate is a month, since it is when the last patient is measured and not when the result is public. |
| Event | The drug, then the event, the study and the condition in plain words. A partner's study says whose it is. |
| Signal | Data, Management, Ownership, Policy or Deals: a label on a company's page, the edge's colour on Universe. |

The words for how firm a date is: firm day, company period, registry estimate, rule,
projected, patent or exclusivity, stated.

## Status

- **Ahead.** Its date, or some of its period, is still to come.
- **Due.** The date has passed with no result on file. A meeting or a results day that has
  passed is over and drops off.
- **Reported.** The daily pulse carried a result none of the book's own sources has
  confirmed. The pulse is a lead: it sets no outcome.
- **Landed.** On the record as met, missed, approved or not. Shown for seven days.

## Where the dates come from

| Signal | Source |
|---|---|
| Data | Catalysts, advisory committees, exclusivity losses, the cash-out day, and a partner's studies (`data/event_partners.csv`). |
| Data, FDA decisions | 8-Ks, 6-Ks and, since this work, the company's own releases (`pdufa.press_candidates`). |
| Management | Officers' effective dates; results days from the company's headline, else Nasdaq's; conference slots from releases. |
| Ownership | The Form 13F deadline: 45 days after the quarter, or the next business day. |
| Deals and policy | Outside dates and expected closings; Federal Register comment and effective dates. |
| Any, no feed | `data/watch_events.csv`, kept by the weekly task (`deploy/watch_events_task.md`). |

## Rules

- A deal that states no closing date has a row with no date, never a guessed one.
- Two readings of one event are one row: a decision entered twice, a pulse story and its
  study, a partner's story and the owner's result, a meeting and the companies at it.
- A row in the register past its review day says "not checked since", so it never reads as
  current.
- An unreviewed row says so until a person marks it on News to value.

## Known gaps

- AstraZeneca gives a quarter for its FDA dates, and the reader takes only a day.
- A release that joins two drugs in one name (islatravir/lenacapavir), or uses a name the
  book does not hold (intismeran for mRNA-4157), is listed and not tied to an asset, so it
  shows no stake.
- Some expiry rows have no link: the book holds the filer's words for them and no page.
- Investor days, FTC steps and court dates depend on the weekly task.
