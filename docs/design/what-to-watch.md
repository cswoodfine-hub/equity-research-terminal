# What to watch

The dated events ahead of a company, and what has just happened, on the three pages where
they are used. Built 23 December 2026 from the signal, event and date table in a research
note on Bristol Myers Squibb.

## Where it is drawn

- **Key insights.** The "What to watch" list in the lower grid: the rows that matter soonest.
  The page stays one screen at 1440 by 900, so the list shows what fits.
- **Catalysts.** A block above the dated list, next 12 months. Data on the left; management,
  ownership, and deals and policy on the right. What has landed, been reported or fallen due
  comes first in its own group.
- **Universe, Overview.** A band under the index, 30 days or 90. The nearest events across
  every covered company; what just happened; the largest at stake; the companies with the
  most to watch. Registry estimates for studies the model puts no price on are counted
  under the list, not drawn.

## What a row says

| Part | Rule |
|---|---|
| Date | In the fewest words its source supports: "21 Jan", "Q1 2027", "11 to 14 Jan", "by 31 Dec", "no date". It links to the source. |
| Mark | A filled dot; an open one for a registry estimate, which is when the last patient is measured and not when the result is public. |
| Event | The drug, then the event, the study and the condition in plain words. A partner's study says whose it is. |
| At stake | What a result moves, as a share of the price, from the cached stakes. A cold cache leaves it blank and never starts a valuation. |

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
