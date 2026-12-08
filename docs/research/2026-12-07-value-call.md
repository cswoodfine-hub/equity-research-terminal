# The monthly value call (plan step 7)

Built 7 December 2026 under `research/edge/PREREGISTRATION.md` ("The value call (B3)" and
"Step 7"), whose mechanics were written before any month was computed. Script:
`research/edge/value_call.py`; tests: `research/edge/test_value_call.py`. Nothing in the
book changed and nothing is scored yet.

## What it measures

Each month end, from 30 November 2026, the question is whether the book's value gap
(value over price, less one) ranks companies by what they return over the next month
against XBI. The step 6 lenses (erosion, discount rate, cash floor) are asked the same
question, and the positioning flag splits the book's month into flagged and unflagged
names.

- **The call** is each company's newest row in the committed call record within the 7
  days to the month end, priced at the settled close of the day it was made against.
- **The return** runs from the month-end close to the next month-end close, less XBI's
  over the same two days.
- **A month counts** with at least 10 companies. Its pairs are frozen in
  `research/edge/value_call_ledger.ndjson` once the next month end has passed, and never
  rewritten.

## Blind until the read

The script logs months and reports only how many and how large. It computes no
correlation before **31 October 2028**. That day it reads the 23 months from November 2026
to September 2028: the mean monthly Spearman, its Fama-MacBeth t, and a placebo with the
gaps shuffled across companies within each month 1,000 times. The book's value call is
adopted only with t > 3 and a placebo p below 0.01. On **1 December 2027** it opens one
12-month draw (the 30 November 2026 calls against the year after) and reports it as one
draw, not a test.

The blind has a limit worth stating. The book's track record already shows a daily
information coefficient of the same calls at 1 to 12 months, and will keep showing it.
That figure is a different cut and is not a read of this test.

## Where it stands today

| | |
|---|---|
| First month | 30 November 2026: 36 companies (17 pharma, 12 biotech, 7 cell and gene) |
| Coverage from December | 53 companies a day in the call record |
| First month loggable | 1 January 2027, once December's closes are in the book |
| Lenses | From 31 December 2026, if `lenses.py` runs in the week to the month end |
| Read | 31 October 2028; 12-month draw 1 December 2027 |

## What keeps it running

- `value_call.py` must run after each month end once the book holds that day's closes.
  It is safe to run daily: a month already logged is skipped and one without closes waits.
- `lenses.py` must run in the last week of each month, or the lens months log empty and
  do not count.
- Both run on this Mac. The call record comes from `origin/main`, so a `git fetch` before
  the run keeps it current.
- `research/edge/daily_log.py` does all of this, with steps 3 to 5, every morning at
  08:30 as the Claude scheduled task "Novatalis edge: daily forward-test logging" (a
  launchd job cannot read the repository in iCloud Drive). Each run appends a line to
  `~/Library/Logs/NovatalisLens/research.log`.

## Limits

- 23 monthly cross-sections of 36 to 53 companies is a small sample. A t above 3 there
  needs a mean correlation of about 0.10 to 0.13 held steadily (t = mean / (sd / √23),
  with a month's sampling spread near 1/√45 ≈ 0.15 before any real variation). That is a
  strong signal by any standard; the test can fail an edge that is real and small.
- The universe is fixed. Companies added later enter from the month they are valued, so
  later months are larger than earlier ones.
- The call record starts in October 2026 under code that has changed since (the Sanofi
  recompute, the divisor). Each call is scored as it was made, which is the point, but
  early months measure an earlier book.
