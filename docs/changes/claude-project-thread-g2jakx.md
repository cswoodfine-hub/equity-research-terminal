# claude/project-thread-g2jakx: the 14 fixes of the Sanofi audit

Label: model. It holds facts too, marked row by row below. Asked for by the owner on 2026-12-28 ("All 14 fixes"), after
the independent audit of that day: https://claude.ai/artifact/T2FhPBRZbeWmZAPC5DJJca. It sits on PR 130, which merged
the same evening. Since 29 December it also carries the owner's decision of 27 December on outside owners, reported stakes
and Bayer's litigation (PR 111), as four commits after the fixes. Its notes are in `s2-claims-method.md`.

For CLAUDE.md.

Under the cost architecture:

- **A product can carry a cost of goods of its own** (`own_rate` in `data/partner_booked_sales.csv`,
  `cost_structure.own_cost_of_sales`). Dupixent was charged the group's 28% of sales and then Regeneron's 38%. The two
  companies' accounts for 2025 leave 11.2%, an estimate. The company's filed cost for the year holds, so what these
  products do not carry falls on the others it sold that year. A product with no sales on file, one still to be bought
  and the launches the research buys take the average of what the company makes (`usual_cost_of_sales`, `cogs_usual`).
- A partner's profit share is charged to the product that owes it (`data/partner_profit_share.csv`), and Beyfortus now
  has its row: EUR 336mm in 2025, 18.9% of its sales.
- Income valued as a line of its own comes out of the other-costs charge (`own_line_income` in
  `data/cash_charge_inputs.csv`): Alnylam's royalty on Amvuttra had lowered the charge on every Sanofi product.
- A line outside reported revenue does not shrink the revenue the research share is read on. Sanofi and Novartis hold
  other revenues beside net sales, and `company_bridge` took them out of net sales as well.
- The check of the first forecast year against what the filer reported (`year_one` on the company sum) leaves the same income
  out of its revenue gap and names it (`beside_filed_revenue`). Sanofi read +26% on its 2025 net sales and is +16%, Novartis
  +3% and is -1%. In the payload only: no value moves.
- The growth under the Forecast tab's revenue path sets the same lines a year apart (`growth` on each row of `revenue_path`,
  `forecast_view._path_growth`): each line's filed year at today's exchange rates, income beside net sales on both sides, and
  something on sale that opens later in neither year until the year after it opens. The page had divided one bar by the other,
  and still draws both as they are. Sanofi's 2026 read +25% and is +13%, AbbVie's +23% and is +11%, Biogen's +22% and is +1%,
  Alnylam's 2027 +781% and is +2%. The caption under the bars says what the growth is read over. Display only.

Under company lines:

- A row or a line taken out of its file leaves the book at the next load (`company_lines.load_seeds`, `retracted`), for each
  company the files name. Until now the loader only wrote, so a deleted line went on being valued.
- `carries_product` names every product whose sales a line holds, split by ";". A product built from patients then prices
  only what a layer adds beyond the line (`company_lines.carrier`). US flu vaccine had been counted twice.
- `successor_year`, `successor_odds`, `successor_year1_pct` and `successor_decay_pct` state a planned replacement by the
  product's own seller (`forecast.succeeded`): the line carries the expectation over the two.
- `revenue_class` C marks a line whose level a broker's or an aggregator's figure sets, for the provenance gate.

Under an unlaunched drug, the layers: where every use on file is marked as a layer, one stated as wholly outside the
label is risked like any other, and one stated as wholly inside is the product's own business. The rule had stood aside for
all of them, which left Balversa's unapproved bladder implant at certainty.

Under LOE: a pending patent term extension is taken once the FDA has determined its length, never on an application alone
(`data/disclosed_loe.csv`, Brinsupri).

A new section, **every reported figure stands at one exchange rate** (`exchange_basis.py`):

- A figure sold in one currency and reported in another is read at the exchange rates the value is turned into dollars at:
  the base over the months it covers, growth with the rates between its two periods taken out, a dollar price, peak or
  ceiling from the rate it was typed at, each region's share, the filed costs, the guide, the Medicare step and the obesity
  anchor. Until 2026-12-28 every dollar of Sanofi's 2025 US sales came back as 95 cents.
- Rates printed at constant exchange rates, solved to a peak, held or judged are left alone. Where the restated growth sits
  in another band of `growth_analogues`, the fade years are read again for that band.
- Averages are the Federal Reserve's (`data/exchange_rate_averages.csv`), and the book's own daily rates past its last month.
  Splits are `asset_revenue_regions` and `data/sales_currency_mix.csv`. A region or product with no currency on file stays
  as filed, and so does the one international lump most dollar filers report.
- Bayer's and Roche's growth rows carry the constant-rate growth each company prints for the nine months of 2026, the rule
  main set for marketed products on 28 December (their reports were not stored, so that change passed them over). Bayer's
  three business lines follow. Crop Science is struck without the EUR 450mm soybean licence Bayer calls nonrecurring.
- A long-run rate fitted to three reported years has the rates taken out of it too, and one that carries a line's near-term
  rate on for ever moves with it (`exchange_basis.fitted_years`, `GROWTH_KEYS`). Five lines move: Sanofi's vaccines (-5.74%
  to -4.82% a year) and older medicines (-6.99% to -6.65%), GSK's vaccines (-4.80% to -3.40%), other medicines (-6.73% to
  -6.33%) and Seretide (-19.0% to -18.4%).
- What a filer owes in another currency is read at today's rate too (`exchange_basis.owed_today`, `data/owed_currency.csv`).
  Dollar debts were in the bridge at the euro of the balance sheet in use and came back smaller than they are: Bayer's $16.6bn
  by 9% (1.1750 dollars on 31 December 2025) and Sanofi's $8.5bn by 6% (1.1394 on 30 June 2026). Net debt itself stays as
  filed. What the rates have done since to the part in other currencies is a line among the claims, and a claim owed in
  dollars (Bayer's litigation, Sanofi's royalty to Sobi) is restated with the filed figure kept beside it. Roche's own report
  shows the same effect the other way: the dollar's fall took CHF 2.1bn off its net debt in 2025 (Finance Report 2025, page 40).
- Only a filer whose sales are restated is in that register. A dollar filer's European bonds and European sales are both left
  as filed, because the two run against each other. The split is read again with each annual report. A balance sheet struck
  before 24 July 2026 needs its day in `data/exchange_rate_closes.csv` (the ECB's rates; two days are in it).
- What a filer sells or owes abroad does not move with its own currency any more. The translation lens and the currency
  sentence say so. A currency 5% stronger moved Sanofi 5.2% before and 2.1% now, measured on whole runs.

## What each fix does

Dollars a share, each step on top of the one before, on main 9909519b and the book published 29 Dec 06:24Z. Errors come first,
then facts from filings, then judgements, so each group can be taken or left. Every step was valued with no errors. Sanofi is
shown with Insmed at its agreed price, then at our own estimate of it.

| Fix | SNY, at price | SNY, our estimate | Others that move |
|---|---:|---:|---|
| Live | 58.87 | 50.23 | |
| **Errors in the code and the data** | | | |
| 4. US flu vaccine counted once | 56.77 | 48.13 | JNJ -0.13 |
| 12. Launches line, which repeated Wayrilz and Qfitlia | 56.57 | 47.92 |  |
| Not on the list: other revenues and the research share | 57.02 | 48.35 | NVS +0.54 |
| 2. One exchange rate, the code | 61.27 | 52.99 | ROG +7.16, AZN -5.39, NVO +4.96, GILD -2.45, GSK +2.30, BAYN +2.19, BNTX, VKTX, GPCR, AMGN, LLY, REGN by 0.24% or less |
| 2. Exchange rates out of five long-run rates | 61.94 | 53.67 | GSK +0.54 |
| 2. Debts and claims owed in other currencies | 61.72 | 53.45 | BAYN -0.56, GSK -0.27, ROG -0.19, AZN +0.05 |
| **Facts from filings** | | | |
| 3. Toujeo's patents, to May 2031 | 58.68 | 50.39 |  |
| 5. Brinsupri: patent to July 2039, and a royalty of 11% (an estimate) | 58.68 | 52.70 |  |
| 8. AstraZeneca's share of Beyfortus | 58.79 | 52.93 |  |
| 9. Aldurazyme's sales | 59.30 | 53.46 |  |
| 11. Claims owed and assets held | 59.84 | 54.00 |  |
| 2. Bayer's and Roche's printed growth, nine months of 2026 | 59.84 | 54.00 | BAYN +1.72, ROG +0.42 |
| 13. June 2026 balance sheet | in the live figure | | main already reads it |
| **Judgements and estimates** | | | |
| 10. Efdoralprin: filing 2027 (fact), odds 20% to 73% | 60.09 | 54.26 | BEAM -1.00, PRME -0.10 |
| 14. Riliprubart's odds, 46% to 33% | 60.00 | 54.16 |  |
| 12. Wayrilz and Qfitlia on the measured launch path | 60.36 | 54.52 |  |
| 6. VaxServe held flat | 58.95 | 53.11 |  |
| 1. Own cost of goods for Dupixent, Kevzara and Beyfortus | 59.55 | 53.71 |  |
| 7. Amvuttra royalty as a line, at 46% odds of replacement | 61.29 | 55.30 |  |

The errors take Sanofi from $58.87 to $61.72 and the facts to $59.84. The judgements take it to $61.29.

Main and this branch both hold Sanofi's June 2026 accounts, which loaded that morning. They take $0.82 off main's figure and
$1.39 off this one. The gap is chiefly selling and administration costs, which are 4.8% higher over the twelve months to June
than in 2025 at one exchange rate, and 3.0% higher as reported.

## What main's values do when it merges

Main 9909519b against this branch, both on the book published 29 Dec 06:24Z with every curated row loaded as the refresh loads
it. All 76 valued with no errors, and 18 move. The book goes from $4,558.8bn to $4,634.0bn (+$75.2bn, +1.65%): the 14 fixes are
+$83.3bn, and the 27 December decision -$8.1bn. The exchange rate fix, debts and printed growth included, is +$88.2bn. Nothing
here was set against a covered company's own market price.

| | Live | The 14 fixes | With the 27 December decision | Change | $bn | What moves it |
|---|---:|---:|---:|---:|---:|---|
| Roche | 50.57 | 57.97 | 54.79 | +8.3% | +27.2 | one exchange rate (+7.16), debts owed in other currencies (-0.19), its printed growth (+0.42), Chugai's outside owners (-3.18) |
| Novo Nordisk | 51.56 | 56.52 | 56.52 | +9.6% | +22.1 | one exchange rate |
| Bayer | 16.98 | 20.33 | 21.53 | +26.8% | +17.9 | one exchange rate (+2.19), debts owed in other currencies (-0.56), its printed growth (+1.72), litigation after tax (+0.88), its pension surplus (+0.31) |
| AstraZeneca | 187.79 | 182.44 | 182.44 | -2.8% | -8.3 | one exchange rate (-5.39), debts owed in other currencies (+0.05) |
| Amgen | 404.76 | 404.70 | 419.24 | +3.6% | +7.9 | its stakes, BeOne chiefly (+14.54) |
| Sanofi, Insmed at its price | 58.87 | 61.29 | 61.29 | +4.1% | +5.9 | all of the table above |
| Sanofi, Insmed at our estimate | 50.23 | 55.30 | 55.30 | +10.1% | | the same, and Brinsupri |
| Bristol Myers | 86.97 | 86.97 | 87.92 | +1.1% | +1.9 | its stakes |
| GSK | 57.57 | 60.14 | 58.22 | +1.1% | +1.3 | one exchange rate (+2.30), long-run rates (+0.54), debts owed in other currencies (-0.27), ViiV's outside owner (-1.91) |
| Gilead | 115.44 | 112.99 | 114.42 | -0.9% | -1.3 | one exchange rate (-2.45), its stakes (+1.43) |
| Novartis | 116.74 | 117.28 | 117.28 | +0.5% | +1.0 | other revenues and the research share |
| Johnson & Johnson | 173.65 | 173.52 | 173.52 | -0.1% | -0.3 | Balversa's unapproved use at its odds |
| Beam | -5.15 | -6.14 | -6.14 | | -0.1 | efdoralprin shares its patients |
| BioNTech | 50.11 | 50.23 | 50.23 | +0.2% | +0.0 | one exchange rate |
| Prime Medicine | 0.07 | -0.03 | -0.03 | | -0.0 | efdoralprin shares its patients |
| Viking, Structure, Lilly, Regeneron | | | | -0.12% to -0.00% | -0.1 | the obesity anchor at one exchange rate |

Two shown calls change:

- Bayer, Hold to Strong buy, with or without the decision. A Strong buy needs the close (14.91) under the low end of the range:
  16.57 here, 15.38 on the fixes alone.
- GSK, Hold to Buy, on the line. A Buy needs $58.20 at the close of 49.47 and it reads $58.22, so the next close can turn it
  back. The fresh check below would not rely on it: its own range for ViiV leaves GSK a Hold. On the fixes alone it is a Buy at
  $60.14.

The model's own call goes from Buy to Strong buy on Bayer and Sanofi. Sanofi's shown call stays Hold.

Until the refresh after the merge, Bayer, Amgen, Bristol Myers, Gilead, GSK and Sanofi stand without their new claims rows
(Sanofi reads 60.75 and GSK 60.14). Roche's outside owners are read from the register at once.

### The 27 December decision on its own

Four commits after the 14 fixes, each valued on all 76, and each moves only the companies named. Merging at `6040fb50` leaves
the whole decision out. One part comes out by its data rows, before the merge or after it, since the next refresh drops a claim
that has left the file:

- stakes: the three `equity_method_investments` rows at the foot of `data/other_claims.csv`;
- Bayer: the two 0.25 cells in the `tax_shield` column, or the `net_defined_benefit_asset` row;
- Chugai: the ROG row of `data/minorities_at_value.csv`, and the line of the test that names it;
- ViiV: `git revert 158477b1`.

| Commit | What | Effect | Basis | Checked against |
|---|---|---|---|---|
| `d29960d4` | Reported stakes: Amgen $7,942mm, Bristol Myers $1,942mm, Gilead $1,793mm | AMGN +14.54, BMY +0.95, GILD +1.43; +$11.6bn | fact | Amgen's and Bristol's 10-Qs read again. BeOne's 17% is $6.9bn in the 10-Q and about $8.7bn at its market value of 28 December. Gilead's table could not be opened again |
| `c1547b45` | Bayer: pension surplus EUR 1,139mm; litigation after 25% tax | BAYN +0.31 and +0.88; +$4.7bn | fact, then a judgement | Bayer's CFO on 17 February 2026: "approximately 25%", over time. In June 2020 he expected about 15%, which is 0.35 less |
| `d07da9e2` | Chugai's outside owners at 6.66% of Roche, their share of 2025 earnings | ROG -3.18; -$20.5bn | direction fact, size a judgement | It gives them $25.2bn. Their 38.9% is $28.0bn at Chugai's market value. The fresh check below takes 15 to 19 times their profit: 1.70 to 2.40 a share |
| `158477b1` | ViiV's outside owner at the price Shionogi paid | GSK -1.91; -$3.9bn | direction fact, size from a deal | The deal itself: $2.125bn for 11.7% on 31 March 2026. The book's own forecast of ViiV gives $4.4bn to $4.8bn after ViiV's overheads and what it owes Shionogi. The fresh check: 2.00 to 3.20 a share |

ViiV was to come off at its share of GSK's earnings (9.11%), which is $11.3bn and GSK at 54.66. The owner doubted it on 29
December. It is nearly three times the deal's price, and further from that price than taking nothing off. The owner chose the
deal's price.

VaxServe reverses, for one line, the rule the owner set on 27 December (`claude-s4c-line-growth.md`). Crop Science,
Consumer Health, Diagnostics, MedTech and Animal Health keep it.

## The exchange rate held to what the companies say

Modelled 2026 over 2025, the same products both years:

| | Before | After | The company |
|---|---:|---:|---|
| Sanofi | +12.0% | +14.3% | low teens at constant rates (6-K of 30 Oct 2026) |
| Roche | +0.5% | +5.5% | mid single digit; +6% in nine months (22 Oct 2026) |
| GSK | +3.1% | +4.1% | 3% to 5% (Q3 2026) |
| Bayer | -2.0% | +1.4% | 0 to +3% |
| AstraZeneca | +8.8% | +8.0% | mid to high single digit (Q3 2026) |
| Novo Nordisk | +1.4% | +3.8% | -2% to +2% adjusted (Q3 2026) |
| Gilead | +9.3% | +8.8% | +7% to +8%: product sales of $31.0bn to $31.3bn (Q3 2026) on $28.9bn |

Novo stands about two points above the top of its own range. It stood inside before, on growth read in kroner. The reason is
older than this branch: its insulins still grow at 2025 over 2024, because its nine months print them only in groups. Tresiba
is on +21.6% where Novo's long-acting insulins fell 5% (6-K 0001628280-26-069805). At the groups' own rates Novo would read
about $1.80 lower (56.52 to 54.75). Not changed here.

Sanofi's own first half is a second check, now that it is on file. The model's 2026 sales open 1.8% above the year at the pace of
that half (`year_one`). Main reads 9.7% above and flags it, most of it because main counts the other revenues that sit beside
net sales as sales growth.

Growth has a closer check. The same table a growth rate is read from prints it twice, as reported and at constant exchange
rates, for 46 products of Sanofi, Novo and GSK. What the code makes of the first is 0.05 point from the second on average, and
0.35 at the median. As reported it was 1.6 points too low. `test_exchange_basis.py` holds Sanofi, GSK and AstraZeneca to it.

The five long-run rates were held to three years of the companies' own constant-rate growth (2024, 2025 and nine months of
2026). The first four average -5.3% a year here and -4.8% in the companies' figures. One by one they miss by 0.8 to 2.3
points, in both directions, so none was replaced:

| A year | The companies, three years | Here | Before |
|---|---:|---:|---:|
| Sanofi vaccines, Dynavax left out (estimate) | -4.0% | -4.8% | -5.7% |
| Sanofi older medicines | -5.8% | -6.6% | -7.0% |
| GSK vaccines | -5.4% | -3.4% | -4.8% |
| GSK other medicines | -4.0% | -6.3% | -6.7% |
| Seretide and Advair | -8.9% | -18.4% | -19.0% |

The vaccine fall holds about EUR 225mm of 2023's COVID-19 vaccine sales, which ended, and falling US vaccination since. How
long either lasts is a judgement. Each point a year on Sanofi's vaccines is $0.5 to $0.8 a share.

## Checked fresh, 29 December

Bayer, Roche, Novo Nordisk and GSK were checked by a session that had not worked on this branch, before it read these notes
(project files, `exchange-rate-check/exchange_rate_check_2026-12-29.md`). The old code did use two rates, the fix is right in
direction, no figure is converted twice, and all eight values came back to the cent. What it would still change:

- Costs follow the currencies of sales, not of costs. A company with dollar costs keeps less of a dollar's rise than the model
  gives it. Its estimates: Bayer 0 to 0.80 too high; Novo about 1.00, GSK 0.50 to 1.50 and Roche about 0.30 too low.
- Growth above 10% fades over fewer years, a rule older than this branch, and Boostrix crosses that line at one exchange rate.
  With the fade years kept as they were, GSK would read 0.57 higher, Novo 0.35 and Sanofi 0.32.
- Currencies outside the dollar, euro, yen and pound stay as filed for Roche and Bayer: 3.6 of about 5 points of 2026's currency
  effect are covered at Roche, and 1.4 of 2.0 at Bayer. The yuan is the largest left out.
- A plain cash flow check of Bayer gives 9 to 20 a share. 20.33 is at the top of it, and 21.53 with the 27 December decision is
  above it, from the growth and the discount rate the model already had.

## Dupixent's cost of goods, worked

All 2025. Regeneron's share of the profit on Dupixent and Kevzara was EUR 5,455mm on sales of EUR 16,221mm, 33.6%
(Sanofi 20-F 0001628280-26-008403, note D.26). It takes half the US profit and 35% to 45% elsewhere, rising with sales (note
C.1), and 73.8% of sales are in the United States (Regeneron 10-K 0000872589-26-000008). So the profit before the split was
69.1% of sales and the cost 30.9%. Less 4.3 points of Regeneron's own selling, already in its share here, and the 15.4%
selling every Sanofi product carries: 11.2%. At 40% outside the US it is 9.3%. Nine months of 2026 give 10.1%. The floor is
3.5%, what Regeneron is paid for making its part. The rest of Sanofi then costs 38% of sales. Its last segment figures, for
2022, put vaccines at 46% of their revenue and medicines at 24%, with Dupixent's cheap sales in the second.

## Found and not changed

- Sanofi paid Regeneron $1.0bn in October 2026 for the changed alliance, with up to $7.0bn more on milestones (Regeneron
  8-K of 6 October 2026). It is in neither company's cash here: about -$0.41 on Sanofi, and up to +$9 on Regeneron before tax.
- Heplisav-B, the hepatitis B vaccine Sanofi bought with Dynavax in February 2026, is in no line: the bridge takes $2.2bn off
  for it and holds nothing against that. It sold EUR 144mm from 10 February to 30 June 2026. Valued as the vaccine line is,
  about +$0.52.
- Sanofi's older medicines start at 2025's reported fall with rates taken out (-8.9%), where the company prints -7.1%. On the
  printed rate, +$0.36. Its source also calls Sanofi's 2024 changes reported when they are the constant-rate ones, which
  moves nothing here.
- Seretide at -18% a year for ever is steeper than its own three years.
- Regeneron's ceiling on Dupixent carries the nine months' exchange rate. On today's it is about $11.46bn, not $11,714mm.
- Regeneron's filed rows for Eylea and Eylea HD are world sales ($5,321mm and $2,570mm in 2025). Bayer books what is sold
  outside the United States ($2,574mm and $933mm; Regeneron's release of its 2025 results, table 5). So Regeneron's coverage
  reads 111%, and the growth shown for 2026 reads -2% where its own lines grow about 22%.
- Interest on leases is added back as interest although leases are in no debt here: about EUR 55mm a year at Sanofi, and
  every IFRS filer. Pension tax relief, the vaccine venture above its book value and Sobi's tax relief are judgements, not built.
- Uncertain tax and tax losses are counted for Sanofi only.
- The royalty's line opens in 2027, so 2026's own royalty (about EUR 835mm after tax, $0.37) waits for the balance sheet.
- Vaccines and VaxServe probably cost more than 38% and other medicines less; no filing after 2022 splits them.
- 13 other seeds take the lowest tier of a filed royalty range. Pending patent extensions elsewhere are untouched (Talzenna,
  Tukysa, Litfulo, Cobenfy, Fabhalta, Beyfortus, Nexviazyme and others). Four other drugs sit in the stage riliprubart did.
- The obesity capture anchor reads 3.3998%, 0.16% above the 23 seeds written against it. Too small to rebase.
- Debts of dollar filers in other currencies are as filed, like their sales abroad. Novartis's bonds in euros and francs
  would add 0.4% to it, and the US companies' euro bonds less than that each (an estimate, not read one by one).
- Sanofi's stakes in other companies and GSK's contingent payments and pensions are owed or held in several currencies, and the
  filings give no split.
- GSK's contingent payments due within the year (GBP 1,348mm, nearly all ViiV's to Shionogi) are taken off as a claim. The yearly
  other-costs charge is solved on cash after those payments, so they may be counted twice: up to +$0.84 on GSK. The long-term
  part was left out on 28 December for that reason.
- Johnson & Johnson's talc and opioid claims ($4.5bn) are still taken before tax, where Bayer's litigation is now after it.
- A what-if on the whole company, such as the discount rate, moves Roche a little too much: Chugai's outside owners would bear
  part of it, and the what-if holds their claim fixed.
