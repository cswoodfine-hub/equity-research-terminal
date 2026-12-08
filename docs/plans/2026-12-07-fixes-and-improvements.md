# Fixes and improvements: the plan (7 December 2026)

Every open fix and improvement found today, from the edge plan (steps 1 to 10), the
Investment Portfolio and its backtest, the readout report and the alignment research,
sequenced so each step builds on the last. The rule for every step that changes a value:
write it down before computing, keep the old figure beside the new one, and run a
no-change recompute that must equal the stated value (the Sanofi lesson). Research, not
advice.

## Order at a glance

| Phase | What | Why first | Size |
|---|---|---|---|
| 0 | Fresh prices, commit, push | Everything below reads a week-old book until this is done | Small; two steps are yours |
| 1 | Wrong rows and missing data in the book | Cheap, no judgement, and every odds or value read depends on them | 13 fixes, about two sessions |
| 2 | Model changes, each registered first | They move values across names, so they come after the rows are right | 5 changes, two or three sessions |
| 3 | Judgements on the six large gaps | Analyst decisions with sourced cases, not code | One session a name |
| 4 | Decisions for you | Benchmark, coverage, what counts as adopted | A few answers |
| 5 | Forward reads | Dated; nothing to do until each date | None now |

## Phase 0: fresh prices, commit, push

1. **Give the GitHub token Contents: read** (yours). The fine-grained token
   `novatalis-lens-dispatch` has Actions only, so the book's sync gets a 403 and the Mac
   reads closes of 30 November. Check with `sync_book.py --dry-run` afterwards.
2. **Commit today's uncommitted work** in themed commits:
   - the Investment Portfolio (rename, tab, star, P1 and its backtest);
   - the step 10 measurements (forecast set, market odds, offering split, named gaps);
   - the research documents.

   Then push `claude/deal-steps-5-7`, which also carries four earlier commits not yet
   pushed.
3. **Sign in to GitHub in the browser pane** (yours) so the pull request can be opened.
4. **Click Run now on the scheduled daily task once** (yours), to confirm the run works
   with the two new step 10 entries.

## Phase 1: wrong rows and missing data in the book

Each is a data or wiring fix with a test that fails before it. Values move only for the
named company.

| # | Fix | Found by | What is wrong | Fix |
|---|---|---|---|---|
| 1 | PCVX VAX-31 gate | Readout research | The priced gate is a flu co-administration study whose odds equal its success odds (0.929); the $8.22 swing is spurious; OPUS-1 already read positive on 5 Oct 2026 | Move the gate to OPUS-2 and -3 (catalysts 1233 and 1230), H1 2027 |
| 2 | QURE AMT-130 legs | Readout research; step 10a | The PDUFA legs (now 0.5202 equals success, failure nil) contradict the universe table (0.938 against pos_now 0.488) | Rebuild the legs from the asset's pos and the regulatory state; the options put approval near 0.33 |
| 3 | NAMS PREVAIL interim | Readout research | Priced pass or fail; "continue" is not a failure | Three outcomes: stop for efficacy, continue (value unchanged), stop for futility |
| 4 | STOK EMPEROR date | Readout research | Book 2027-03; company guides Q3 2027 | Guided date with its source |
| 5 | AXSM AXS-12 PDUFA | Readout research | Unpriced | Price the gate from the filed asset |
| 6 | PEPG gate span | Readout research | About six times the share price: a scaling error | Find the unit fault in the legs |
| 7 | SRPT conversion legs | Readout research | Failure legs assume removal; a missed conversion more likely leaves the drugs on the market under accelerated approval | Failure leg at the accelerated-approval state |
| 8 | GSK product revenue | Launch productivity check | $0.8bn on file against tens of billions sold; launch productivity and the 0% loss-of-exclusivity share both measure missing data | Load GSK's product revenue from its filings (20-F/6-K segments) |
| 9 | Ionis product revenue | Same | $0.1bn on file | Same |
| 10 | Regeneron Eylea | Structural research | 2027 biosimilar date has no revenue attached, so its five-year share reads 0% | Attach Eylea's revenue to its exclusivity row |
| 11 | Sanofi street target | Portfolio build | Four targets range 57 to 136.32, ordinary-share and ADR figures mixed | Normalise to one unit at ingest; audit every company for a fractional high that signals a conversion |
| 12 | Lilly's two fair values | Report writer | $509.60 and $621.75 at different dates | Reconcile: a dated change or two code paths |
| 13 | Foundayo insensitive to its peak | Step 10d | Scaling its peak and $25bn ceiling together moves it under $1 a share | Find what binds (a franchise cap or the economics share) before its value is read |

**Also in Phase 1:**
- The two verifier failures that predate today: the sac-TMT breast pool and the
  Rhapsido MS pool.
- The "no fair value" list in the alignment notes (ROG, REGN, NBIX, LNTH, WVE): check it
  against the book first, since the portfolio run valued REGN, NBIX and LNTH.

## Phase 2: model changes, each registered first

Each goes in as a lens or a shadow forecaster first, and moves into the headline only
after an analyst's decision.

14. **Risk the spend to launch after the lead's readout.**
    - The burn is charged in full to the next readout and at the lead's odds after it.
    - Fixes the three negative values (Fate, Korro, Kyverna) and softens Vaxcyte,
      Viking and Stoke.
    - A no-change recompute must still equal the stated value.
15. **Size the readout legs from evidence, not only the asset value.**
    - The legs are 16 to 65 times smaller than options and the tape imply, and that is
      the book's largest measured error.
    - The market-sized gap (step 3, step 10a) becomes a shown field beside the book's
      gap. It stays out of the headline.
    - Then work out why: study 3 says the market values drugs 4.4 times the book at
      readout, so the fault is mostly asset size, which phase 3 below addresses.
16. **Follow-on layers.**
    - Rhapsido's dermographism approval (7 October) has no layer.
    - Sac-TMT's lung, endometrial and cervical layers ride on TroFuse-005's 0.7354 and
      should take their own odds from the Oncology chain.
17. **Recalibrated Phase 3 odds.**
    - S0 (a book 0.58 reads 0.81) stays in shadow until its registered looks (50, 100
      and 150 resolved readouts).
    - No change now; recorded here so it is not adopted early because it looks right.
18. **Smile odds where they work.**
    - Extend the local options read to the small caps the store does not cover today.
      Single-event names are the only place the smile gives the market's own odds.

## Phase 3: judgements on the six large gaps

These are not model faults (step 10d): the market's implied peak closes about half of
Vaxcyte's and Revolution's gaps and nothing else closes more than a tenth. Each needs a
dated, sourced case for and against, decided by you, in the class 5 format of
`work/indication_backfill/BRIEF_SIZE_GAPS.md`:

19. Vaxcyte VAX-31: $0.7bn peak against a $6.49bn Prevnar franchise.
20. Revolution Rasonque: $6.6bn peak; first-line RASolute 303 is the swing.
21. Summit ivonescimab after the complete response letter and HARMONi-3 squamous.
22. Krystal Vyjuvek, Solid SGT-003 and Iovance Amtagvi.
23. **Lilly is a company-level question, not Foundayo:** the growth fade (step 4a).

## Phase 4: decisions for you

24. **P1's benchmark:** the backtest suggests the biotech half belongs in IBB, not XBI,
    if volatility sizing stays (about 2 points of the gap). An amendment before any
    forward read.
25. **P1's sizing:** score over volatility cost about 8 points in a small-cap year.
    Keep it, or loosen the cohort cap.
26. **Coverage:** the universe is over-weight early cell and gene and thin where the
    trends are going:
    - China-originated bispecifics: Akeso is Hong Kong listed, with no SEC filings.
    - Radiopharma: Lantheus only.
    - Add names, or say why not.
27. **The research report's probabilities:** they are in the forecast set as E1. Say if
    you also want them on the thesis log, which is append-only and marked against XBI.

## Phase 5: forward reads (nothing to do until each date)

| Date | Read |
|---|---|
| Daily from now | Forecast set, market odds, legs, shadow odds |
| Last week of each month | Lenses, P1 rebuild, step 7 value call |
| 27 Dec 2026 to 1 May 2027 | The first E1 events resolve: relutrigine, DYNE-251, ulixacaltamide, the Sarepta conversions, lonvo-z, AMT-130, AXS-12 |
| At 30 resolved readouts | Step 3 legs forward test; step 10 sizing; pending-odds AUC |
| At 30 with both forecasts | The encompassing test (book against market odds) |
| 1 Dec 2027 | Step 7's 12-month draw opens |
| Dec 2027 | P1's first read |
| 31 Oct 2028 | Step 7 value call first read |

## Not on the plan, and why

- **Chasing readout moves or trading the post-readout give-back.**
  - Readouts are priced within minutes, and no rule has passed.
  - The give-back is not explained by offerings, and its rule needs a t of 3 on later
    events.
- **Adopting any lens into the headline now.** Each is registered to be decided by its
  forward test.

## Phase 1 outcome (8 December 2026)

| # | Fix | Outcome |
|---|---|---|
| 1 | PCVX VAX-31 gate | No change. The seed is deliberate: after OPUS-1's positive registrational result it reads OPUS-2 and OPUS-3 (descriptive, no hypothesis tested) as expected to pass, so the gate prices only what a miss would cost. Nil on failure is "the downside at its widest" by the seed's own note; how wide is a phase 3 judgement |
| 2 | QURE AMT-130 legs | Fixed. The stated legs still priced the 60-day filing review, which resolved met; they now price the 1 May 2027 action date (approval 1.0, a complete response nil), as the row itself said they should once a date was set |
| 3 | NAMS PREVAIL interim | No change. The curated row already says a recommendation to continue resolves neither leg and moves the readout to the end of 2027: a slip, not a failure |
| 4 | STOK EMPEROR date | Fixed. A curated row puts Stoke's Q3 2027 guidance (8-K exhibit 99.1, 2026-10-29) on the registry readout as its guided date |
| 5 | AXSM AXS-12 PDUFA | Fixed 8 December. New seed `data/assumptions/axsm_axs_12.csv`: the diagnosed narcolepsy pool Lilly's cleminorexton seed carries (Ghosh et al. 2026, 182,033), the type 1 share from the paper's Table 2 (12.6 of 53.6 per 100,000), Wakix's net price, stopping and launch shape, Wakix's capture at half (a judgement), the filed neurology approval rate 0.867, orphan exclusivity to 2034, and AXS-14's company rows. rNPV $166mm; the 1 May 2027 decision is now a priced gate worth $3.20 a share |
| 6 | PEPG gate | Fixed 8 December. Not a scaling error: the automated reader closed the FREEDOM2 Phase 2 as met on 10 November from one dose cohort of a study still running (completion March 2027). A person can now reopen a met or missed readout (`catalyst_outcomes.reopen`): a `reopened` row is appended beside the wrong one, nothing is deleted, the catalyst goes back to pending, the odds step it made is undone (PGN-EDODM1 0.460 back to 0.123), and no rule closes it again on a result dated on or before the one overturned. The reopening travels to the published book through `data/local_resolutions.csv`. A result about one cohort of a study the source calls ongoing is now set aside like a study part (`catalyst_outcomes.COHORT`) |
| 7 | SRPT conversion legs | No change. The failure legs are a reasoned judgement (withdrawn at the decision, cash to then kept); the alternative is a phase 3 view |
| 8 | GSK product revenue | Fixed. 292 full-year rows, 2014 to 2025, from GSK's February results 6-Ks, in data/product_revenue.csv. GSK's own launch rate 0.011 to 0.280 on 11 launches (blended 0.309), pool 0.321 to 0.318. Bexsero and Menveo registered as acquired with the Novartis vaccines business |
| 9 | Ionis product revenue | No change. Ionis's large drugs are sold by partners and pay royalties, so a low own-launch rate is its model, not missing data; whether the pool should stand in is a judgement |
| 10 | Regeneron Eylea | Fixed. FY2024 and FY2025 rows for Eylea and Eylea HD on the basis the quarterly rows already use (total sales, Bayer's rest of world included); the five-year share 0% to 38.6%, which reads high against Regeneron's own revenue for that reason |
| 11 | Sanofi street target | Fixed. data/target_mixed_units.csv and consensus.target_usable: a mixed-unit target is read as none by fair value, comps, the street view and the universe table; the rows stay on file |
| 12 | Lilly's two values | Not a fault: $511.82 recorded by the scheduled book, $519.05 on this Mac with its hand edits, which reach the published book tonight. The earlier $621.75 was the Mac's older book |
| 13 | Foundayo insensitive | Not a model fault: the step 10d script raised the ceiling without re-solving the launch growth rate. With forecast_view.apply_lever, a 1.65 times peak adds about $25 a share, 3% of Lilly's gap |
| - | Verifier failures | Fixed. Rhapsido's MS pool now cites Wallin et al. 2019 directly (913,925 is the paper's 2017 upper extrapolation). The 160,000 metastatic HR-positive HER2-negative breast pool that twelve seeds shared had no source and was close to all metastatic breast cancer: now 108,519 (Mariotto et al. 2017, 154,794, times SEER's 70.1% HR+/HER2- share); it moves no company by more than 0.05% |
| - | No fair value list | ROG, NBIX and LNTH are valued. REGN was refused on the published book for want of a debt row; the curated row (10-Q 0000872589-26-000034) reached main with #17 and values it again. WVE has no enterprise value on file |

Found on the way: loading the repository's seeds into this Mac's book corrected 321 rows that came with the analyst lists merged in #17, which move Lilly about +17% and Roche about +34%; tonight's refresh carries the same into the published book.

One of the twelve breast rows (Pfizer's PF-07248144) could not be corrected by reseed: its ledger sits under the asset ids it had before a fold, so the loader leaves it alone. It is corrected as a hand edit (reason correction) and carried by data/local_edits.csv.
