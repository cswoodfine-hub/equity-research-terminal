# Five largest market-versus-book gaps: read one by one

Read on 2026-12-05. Seeds read in full from `data/assumptions/`; book values from the lens tools (as of 2026-11-30 closes); prices from `backend/er_tool.db` (`prices`, `benchmark_prices`, read only). EDGAR's www host refused the plain `novatalis-lens-research` user agent for direct curl, so filings were read through the web fetcher; the EDGAR submissions index (data.sec.gov) was read with that user agent.

## A finding that applies to all five

The study nets each move against XBI. All five companies are large-cap pharma, and on three of the five event windows XBI moved much more than pharma did, so the "net of XBI" move is mostly XBI's own move. Two-day moves from the book's own price table (close before the event to close of the next session):

| Window | Company raw | XBI | PPH (pharma ETF) | Company net of XBI | Company net of PPH |
|---|---|---|---|---|---|
| AMGN 2026-11-10 to 11-12 | +0.39% | -2.49% | -0.24% | +2.88% | +0.63% |
| GSK 2026-05-27 to 05-29 | -2.02% | +1.67% | -0.07% | -3.69% | -1.95% |
| SNY 2025-09-02 to 09-04 | -8.57% | +0.64% | -0.15% | -9.21% | -8.42% |
| AZN 2024-11-11 to 11-13 | +0.77% | -3.40% | -1.33% | +4.17% | +2.10% |
| NVS 2026-08-31 to 09-02 | +6.84% | +1.77% | +2.16% | +5.07% | +4.68% |

The study's own net figures differ a little from these (its window or weighting may differ), but the direction holds: for AMGN and AZN the positive "net" move is XBI falling, not the stock rising. Two more defects in the study's inputs: (1) two of the five events are not gates at all (AMGN 11-11 and GSK 05-28 are full-data presentations of trials whose toplines came out months earlier; SNY 09-03 is a re-filing of an approval release); (2) GSK and SNY moved down on a "met" readout, so the formula's premise (a met readout moves the share up by (1 - p) times the asset) does not hold, and a positive market value cannot be read off a negative move. Also, the book's AMGN close for 2026-11-10 (465.23) is identical to 2026-11-09, and stockanalysis.com shows no change for that day either, so the pre-event close for the AMGN window is probably stale.

---

## 1. Dazodalibep (AMGN), event 2026-11-11

### What the book models
`amgn_dazodalibep.csv`: one indication, Sjogren's, US only (no `exus_multiple` row, so nothing ex-US). Prevalence 274,988 (Maciel 2017, Olmsted 10.3 per 10,000 adults); eligible 15.09% (ESSDAI 5 or more, 16 of 106 in Maciel; the seed calls this a floor with 29.5% at diagnosis as upside); peak penetration 3.92% of the untreated pool a year (a judgement: 0.375 times Saphnelo's fitted 10.45%, half of ianalumab's multiple because it arrives two years later); IV under Part B at Benlysta's $36,043 per beneficiary, 5.66% off; 45.54% stop a year; first full year 2029; economics 100%. OASIZ 303 (low systemic activity, high symptom burden) is named and deliberately not modelled until it reads out. Lens: rNPV $155mm, peak revenue $87mm in 2041, pos 0.941.

### Confound check
- The 2026-11-11 release is the full OASIZ-301 data for the ACR Convergence late-breaker (Amgen release, amgen.com, 11 Nov 2026). The topline came on 2026-09-22 (in the book as its own readout). No new gate resolved on 11-11. ESSDAI placebo-adjusted gain at week 48: 1.8 points on 1,500 mg Q4W (p<0.001) and 1.4 on 3,000 mg Q12W (p=0.010), against 3.8 on placebo (same release).
- Amgen filed no 8-K between 2026-11-04 (10-Q) and 2026-11-24 (EDGAR index). Q3 results were 2026-11-03 (8-K 0000318154-26-000153).
- AMGN closed +0.62% on 11-11 and -0.22% on 11-12 (book prices; stockanalysis.com agrees). Against pharma (PPH) the two-day move is +0.63%, inside one day's noise for AMGN. The study's +1.17% is mostly XBI's -2.49%.
- The real gate, 2026-09-22: AMGN closed +4.34% that day (393.16 to 410.24, book prices), and Biopharma Dive (22 Sep 2026) reported the stock up as much as 5% on the topline. Over 09-21 to 09-23 AMGN was +3.29% against PPH -1.22% and XBI -1.91%. I found no other Amgen news that day in the search results; coverage attributes the move to dazodalibep.

### Scope check
- Trials: OASIZ-301 NCT06104124 (Phase 3, completed 2026-07-23, met); OASIZ-303 NCT06245408 (Phase 3, primary completion 2026-10-22, active not recruiting, no results found); OASIZ-304 NCT06747949 (Phase 3 extension). Earlier Phase 2 in RA NCT04163991 (completed 2021). No other indication in Phase 2 or 3 on ClinicalTrials.gov (API v2, read 2026-12-05).
- Ex-US: not approved anywhere; no filing timetable stated in either Amgen release.
- Company peak: none stated in the 11 Nov release.
- Published peak: search results cite a TD Cowen $1.8bn peak forecast reported by Fierce Biotech; the article returned 403, so the figure is not verified and not used.

### Verdict
(a) for the event the study used: 2026-11-11 is not a gate, the raw move is +0.4% over two days, and the net figure is XBI's fall. The gap is not evidence about this asset.

On the real gate (2026-09-22) the picture is different: an AMGN outperformance of about 4.5 points against pharma on 540.6mm shares at $393.16 (the seed's own share count and the 09-21 close) is about $9.6bn of value, against the book's $155mm rNPV. That is arithmetic on a two-day move, not a valuation, and I cannot tie it to specific rows. So (c) on whether the book is too small. What would decide it: OASIZ-303's result (it would add a second indication row, as the seed says); a peak estimate that can be opened (TD Cowen's note or Amgen guidance); and whether the market's reaction is about Sjogren's alone or about Horizon-deal value generally. The rows that would move, if it is decided: `eligible_pct` (the seed's own 29.5% upside, which must move together with ianalumab's row to keep the pool shared), `penetration_peak_pct` (the 0.375 multiple, which the seed itself says Amgen's unpublished effect size would settle; the effect size is now published, 1.8 points against ianalumab's figure the seed carries), and a missing `exus_multiple`.

---

## 2. Bepirovirsen / Hibsago (GSK), event 2026-05-28

### What the book models
`gsk_bepirovirsen.csv`: one-time 24-week course, approved by FDA 2026-10-20 (NDA221276), first full year 2027. US prevalence 1.7mm (GSK 6-K 0001654954-26-009062), eligible 3.86% (aware 32% x treated 28% x HBsAg at or below 1,000 IU/mL 45% x no cirrhosis 95.65%, 65,564 patients), penetration 2.74% a year (Dovato's switch rate, a judgement at 1.0), price GBP 46,391 a course (Epclusa Part D analogue) halved for gross to net, economics share 0.5836 after Ionis's 10% royalty. Ex-US nil, stated as a floor. B-United (could widen past 3,000 IU/mL) not modelled. Lens: rNPV GBP 30.8mm, peak revenue GBP 36mm in 2035.

### Confound check
- The 2026-05-28 6-K (0001654954-26-005453) announces the full B-Well 1 and 2 data at EASL with simultaneous NEJM publication: functional cure 19% pooled (233 of 1,220 vs 0 of 614), 26% at HBsAg 1,000 or below. The topline came on 2026-01-07 (GSK 6-K 0001654954-26-000136; Ionis 8-K 0001140361-26-000435). No gate resolved on 05-28.
- Other GSK filings 05-26 to 06-01 are routine (share buyback, voting rights, PDMR, an admission to trading); nothing price-moving found.
- GSK fell 2.02% over 05-27 to 05-29; on the same window JNJ fell 2.58%, SNY 1.71%, REGN 2.06%, MRK 1.26%, while XBI rose 1.67% (book prices). Part of the move is European and US large-cap pharma weakness; the residual against PPH is -1.95%, about 1.5 daily standard deviations for GSK.
- The sign is wrong for the study's formula: a met readout with a fall cannot be turned into a positive market value. At the true topline (01-06 to 01-08) GSK moved -0.67% against PPH +0.49%: the market did not reward the gate either.

### Scope check
- Approvals: US 2026-10-20 (6-K 0001654954-26-009062); Japan, first global approval, 24 Aug 2026 (6-K 0001654954-26-007800; EMJ, 24 Aug 2026); China, announced 26 Nov 2026, same label cut (HBsAg at or below 3,000, on NAs at least six months, no cirrhosis), with CTTQ (SBP Group) for access, and GSK cites about 75 million people with CHB in China (6-K 0001654954-26-010144). EU decision listed for H1 2027 (Q3 2026 results, 6-K 0001654954-26-009181).
- The seed's header says "EU and China decisions are pending": China is now approved.
- Trials: B-Well 1 NCT05630807 and B-Well 2 NCT05630820 (Phase 3, completed); B-Focus NCT06497504 (Phase 2, HIV co-infection); B-United NCT06537414 (Phase 2, siRNA then bepirovirsen, HBsAg above 100 with no upper limit); B-Sure NCT04954859 (Phase 2 durability follow-up).
- Company peak: pharmaphorum (7 Jan 2026) says GSK has modelled peak sales of around GBP 2bn; EMJ (24 Aug 2026) says GSK predicts over GBP 2bn in peak annual sales. Both read. I did not find the figure in GSK's filed documents I opened (the 05-28 6-K, the China approval 6-K, and the Q3 2026 results, which give only the group GBP 40bn 2031 outlook).
- Analyst: a Jefferies GBP 2.2bn peak appears in search snippets; not opened, not used.

### Verdict
(a) for the event: 05-28 is a data presentation of a January topline, the move is negative and partly sector-wide, and the formula does not apply to it. The gap is not evidence.

Separately, a scope defect the study did not need to find: the book's peak is GBP 36mm against a company-modelled GBP 2bn (secondary-sourced), and `exus_multiple` is nil while Japan and China (75mm people with CHB, by GSK's count) are approved. The market's own reaction at the January topline gives no support for a large value, so the size of the correction is open. Draft rows, where a sourced number exists:

```
ticker,brand,indication,region,scenario,key,year,value,text_value,unit,source,note
GSK,Hibsago,Hepatitis B,US,base,exus_multiple,,,,ex-US revenue per 1.0 of US,"NOT FOUND: no regional split or ex-US price is filed. Approved in Japan (6-K 0001654954-26-007800, 24 Aug 2026) and China (6-K 0001654954-26-010144, announced 26 Nov 2026, same HBsAg <=3,000 IU/mL label cut, about 75 million people with CHB in China by GSK's count, launched with CTTQ); EU decision H1 2027 (Q3 2026 results, 6-K 0001654954-26-009181)","the nil in the current row is no longer a floor for a US-only product: two ex-US approvals are in hand. Set from GSK's first regional split, or from an analogue ratio for a hepatology product sold in China, sourced the way abbv_* exus rows are"
```

The header line saying China is pending should be corrected. No other row has a sourced replacement number; GSK's GBP 2bn would enter only as a check on the solved peak, not as a ceiling (a ceiling caps from above and the book's problem, if any, is below).

---

## 3. Wayrilz / rilzabrutinib (SNY), event 2025-09-03

### What the book models
`sny_wayrilz.csv`: marketed, anchored on a 2026 run rate of EUR 61mm (H1 EUR 27mm plus Q2's EUR 17mm twice), growth held at 0, first year 2027, LOE held at 2041-02-20 (the seed itself notes Sanofi's 20-F gives a September 2033 compound date). Layers: sickle cell disease (LIBRA NCT06975865, pos 0.344), warm AIHA (LUMINA 3 NCT07086976, pos 0.715), IgG4-RD (RILIEF NCT07190196, pos 0.614); ITP layer marked as already in the base. No peak (none found in Sanofi filings), no ex-US sales (EU approved December 2025 and Japan June 2026, none in the filed tables).

### Confound check
- The 2025-09-03 6-K (0001193125-25-194750) is a cover page re-filing Sanofi's 29 Aug 2025 release on the US approval (sanofi.com, 29 Aug 2025: FDA approval for adults with persistent or chronic ITP; LUNA 3 durable response 23% vs 0%). No readout on 09-03; LUNA 3 had read out long before.
- 2025-09-04, the next session: Sanofi's 6-K (0001193125-25-195777, exhibit 99.1) reports COAST 1 for amlitelimab in atopic dermatitis: all primary and key secondary endpoints met, but EASI-75 35.9% and 39.1% vs 19.1% placebo, vIGA-AD 0/1 21.1% and 22.5% vs 9.2% (non-responder imputation). Biopharma Dive (4 Sep 2025) reported Sanofi shares fell about 8% in US trading, attributing it to efficacy short of Phase 2. Sanofi later booked a EUR 952mm impairment on amlitelimab in Q2 2026 (Q3 2026 results, 6-K 0001121404-26-000009).
- Book prices: SNY +0.62% on 09-03, -9.14% on 09-04. Peers over 09-02 to 09-04 were flat to up (AZN +1.98%, GSK +1.67%, NVS +1.41%, PPH -0.15%).

### Scope check
- Sales: Q3 2026 EUR 19mm, nine months EUR 46mm, all US (Sanofi Q3 2026 release, exhibit to 6-K 0001121404-26-000009). The seed assumes EUR 17mm a quarter for H2.
- Pipeline (ClinicalTrials.gov, read 2026-12-05): ITP LUNA 4 NCT07007962 (Phase 3); IgG4-RD NCT07190196 (Phase 3); warm AIHA NCT07086976 (Phase 3); SCD NCT06975865 (Phase 3); CVID NCT07923305 (Phase 2/3, not yet recruiting, primary completion 2035); Graves' disease NCT06984627 (Phase 2); FSGS/minimal change NCT06500702 (Phase 2 platform). Completed Phase 2s in CSU (NCT05107115), asthma (NCT05104892) and atopic dermatitis (NCT05018806) with no Phase 3 started. Sanofi's Q3 2026 release lists IgG4-RD and wAIHA Phase 3 data and US/EU submissions as 2028 milestones.
- Company peak: Fierce Pharma reportedly quotes Sanofi calling it a multi-indication blockbuster with a EUR 2bn to 5bn peak; the page returned 403, so not verified. European Biotechnology (1 Sep 2025, read) says unnamed analysts expect up to US$5bn; not a named source, not used.

### Verdict
(a) confound. The event is not a readout, and the two-day window is the amlitelimab sell-off. The gap is not evidence about Wayrilz. Housekeeping the read turned up, not driven by the gap: the run rate could be refreshed with Q3's EUR 19mm, and CVID, Graves' and FSGS are unmodelled early programmes.

---

## 4. Koselugo / selumetinib (AZN), event 2024-11-12

### What the book models
`azn_koselugo.csv`: marketed, anchored on FY2025 revenue of $662mm, growth 24.67% (against $531mm in FY2024) fading over 5 years, forecast from 2026. One dead layer: NSCLC (SELECT-1 failed, pos 0). Lens: rNPV $1,145mm, peak $1,134mm in 2028, US LOE 2028 on the drug substance patent, EU 2031 on data protection. The seed's `forecast_years` row says it runs past a 2032 LOE; the engine holds 2028. That is an inconsistency inside the book.

### Confound check
On 2024-11-12 AZN filed four 6-Ks the same morning (EDGAR index):
- 9M and Q3 2024 results (0001654954-24-014089): Q3 total revenue +21% and core EPS +27%; FY2024 guidance raised to high-teens growth; the release names the detention of Leon Wang, EVP International and China president, and says AZN itself had not been notified of an investigation.
- KOMET Phase 3 met its primary endpoint in adults with NF1-PN (0001654954-24-014093), no ORR figures in the release.
- AZN to invest $3.5bn in US manufacturing and R&D (0001654954-24-014095).
- Datopotamab deruxtecan: new BLA submitted, non-squamous NSCLC BLA withdrawn (0001654954-24-014084).

Book prices: AZN +0.62% on 11-12, +0.15% on 11-13; XBI -2.91% and -0.50%. Over the window most large pharma fell (AMGN -6.33%, GILD -4.53%, GSK -3.41%, PPH -1.33%). The study's +3.53% net is mostly XBI's fall, and the small raw rise sits on a results day with raised guidance.

### Scope check
- US label: adults with NF1 and symptomatic inoperable PN approved 2025-11-19, on KOMET's confirmed ORR 20% vs 5% (fda.gov, cancer approvals page); paediatric label previously extended to age 1 and over (same page).
- Approved in the US, EU, Japan and China for paediatric NF1-PN as of Nov 2024 (KOMET 6-K).
- Pipeline outside AZN: cooperative-group Phase 3 in NF1 low-grade glioma NCT03871257 and in recurrent low-grade glioma NCT04576117 (NCI). Neither is an AZN registration programme on the registry, and neither is modelled.
- Company or consensus peak: none found.

### Verdict
(a) confound. A results day with raised guidance, a China executive detention, a $3.5bn investment and an oncology filing change all came out with KOMET, and the net move is an XBI artefact. An implied 13% of AZN for a $662mm product is not a reading anyone should act on. Housekeeping: reconcile the engine's 2028 US LOE with the seed's 2032 text; the adult label (Nov 2025) sits inside reported revenue from FY2026 onward and is carried only through the growth fade.

---

## 5. Rhapsido / remibrutinib (NVS)

### The readout in the book
`trial_readouts` holds two NVS remibrutinib rows:
- 2026-09-01, remibrutinib, Phase 3, positive: REMODEL-1/-2 in relapsing MS beat teriflunomide on annualised relapse rate (6-K 0001171843-26-005824).
- 2026-11-30, Rhapsido, Phase 3, positive: RECHARGE-2 in HS. This row is mislabelled. The same 6-K (0001171843-26-007768) says RECHARGE-1 did not reach statistical significance; only the pooled analysis was significant, and Novartis will review next steps with regulators. NVS fell 2.26% that day (book prices) against XBI +1.10%.

The 2026-09-01 event is the one to test.

### What the book models
`nvs_rhapsido.csv`: marketed in CSU (and symptomatic dermographism), anchored on a 2026 run rate of $303mm (37, 64, 101 in Q1 to Q3), growth held at 0 because no peak was filed, LOE per lens 2043. Layers: HS (pos 0.614, peak about $34mm), myasthenia gravis (NCT06744920, pos 0.614, peak about $63mm), paediatric CSU (NCT05677451, pos 0.614, peak about $34mm). No MS layer. Lens: rNPV $1,400mm, peak $435mm in 2040, 0.49% of NVS's price.

### Confound check
- The 09-01 release is a Swiss ad hoc announcement (Art. 53 LR), the price-sensitive channel. Results: superiority on ARR and on all key secondaries including MRI lesions, a positive trend in 3-month CDP, nominal significance in 6-month CDP in the pooled analysis, no Hy's law cases; global filing planned (6-K 0001171843-26-005824; novartis.com release, 1 Sep 2026). No numbers for the ARR reduction in either.
- Other Novartis filings: none between 08-27 and 09-01; the pelacarsen Lp(a)HORIZON failure came on 09-04 (6-K 0001171843-26-005896), outside the window.
- Book prices: NVS +6.05% on 09-01, +0.75% on 09-02. Pharma also rose over the window (PPH +2.16%, JNJ +3.52%, REGN +6.63%), so part of the two-day move is sector; against PPH it is +4.68%. Yahoo Finance (2 Sep 2026) reports NVS up 4.5% by the European midday session and quotes UBS's Matt Weston calling it at least best-in-class among orals.

### Scope check
- Company guidance: Novartis's 19 Nov 2026 mid-term outlook (6-K 0001171843-26-007584) upgraded Rhapsido/remibrutinib peak sales guidance to USD 8bn across CSU, CIndU and RMS, with further multi-billion potential in other indications. The prior figure is not stated there.
- Approvals: CSU in the US (Sept 2025), EU (April 2026, per the 09-01 6-K), and China and Japan among others (11-30 6-K); symptomatic dermographism in the US.
- Phase 3 programmes (ClinicalTrials.gov, read 2026-12-05): RMS REMODEL-1 NCT05147220 and REMODEL-2 NCT05156281 (met); RMS switch from ocrelizumab NCT06846281; SPMS REMASTER NCT07225504; CIndU NCT05976243 (primary completion 2026-05-11, no results posted); HS RECHARGE-1 NCT06799000 and RECHARGE-2 NCT06840392 plus extension NCT07665437; food allergy NCT07768371; chronic pruritus of unknown origin NCT07811869 and NCT07700056; paediatric CSU NCT05677451 (primary completion 2026-11-03, no result found); CSU head-to-head vs dupilumab NCT06868212. Phase 2: rosacea NCT07681271, CIndU mechanism NCT06865651.
- Myasthenia gravis NCT06744920: TERMINATED, why stopped "pre-specified futility efficacy criteria being met", primary completion 2026-10-30, registry updated 2026-11-20. The seed still carries it at pos 0.614.

### Verdict
(b) book likely too small. The 09-01 event is clean (ad hoc release, no other company news in the window, outperformance of about 4.7 points against pharma, which on 1,908.2mm shares at $152.06 is about $13.6bn of value, arithmetic on a two-day move). Novartis's own guidance of USD 8bn peak against the book's $435mm points the same way. The book has no MS layer at all, holds the CSU launch flat at its 2026 run rate, and still prices a terminated MG programme. Draft rows:

```
ticker,brand,indication,region,scenario,key,year,value,text_value,unit,source,note
NVS,Rhapsido,,US,base,revenue_ceiling_musd,,8000,,mm USD,"Novartis's own published peak: the mid-term outlook press release of 2026-11-19 upgrades Rhapsido/remibrutinib peak sales guidance to USD 8 billion across chronic spontaneous urticaria, chronic inducible urticaria and relapsing multiple sclerosis, with additional multi-billion-dollar potential across all other indications (6-K 0001171843-26-007584)","a company figure, not probability-adjusted, and it includes RMS, which is not yet filed. If RMS is layered separately (below), this ceiling double counts it; use it as the ceiling only with no RMS layer, or replace it with a CSU plus CIndU figure if Novartis splits one. Solve revenue_growth_pct to it as axsm_auvelity.csv does"
NVS,Rhapsido,,US,base,revenue_growth_pct,,,,"annual, near term","to be solved through the engine to the ceiling above; not computed here","replaces the 0 held for want of a published peak, which the 2026-11-19 6-K now supplies"
NVS,Rhapsido,Myasthenia Gravis,US,base,pos,,0.0,,,"NCT06744920 TERMINATED: 'Sponsor decision based on pre-specified futility efficacy criteria being met', primary completion 2026-10-30, registry last updated 2026-11-20 (ClinicalTrials.gov API v2, read 2026-12-05)","nil, not pending; the seed's own rule says 0 on a stated failure. This makes the book smaller (about $63mm of layer peak at 61% odds), not larger"
NVS,Rhapsido,"Multiple Sclerosis, Relapsing-Remitting",US,base,pos,,,,,"REMODEL-1 (NCT05147220) and REMODEL-2 (NCT05156281) met the ARR endpoint against teriflunomide; Novartis plans to seek approval globally (6-K 0001171843-26-005824, 2026-09-01). Set from the NDA/BLA-to-approval transition on the book's neurology cut in data/pos_transitions.csv; not looked up here","an RMS layer needs prevalence, eligible_pct, penetration, price and ramp rows; rog_fenebrutinib.csv carries the book's MS pool (913,925 via the disease file) and Kesimpta's measured capture of 5.26% a year, and those rows should be copied verbatim so the pool is shared. Not drafted here because the eligible relapsing share and an oral BTKi price were not sourced in this read"
```

Also correct the 2026-11-30 `trial_readouts` row: RECHARGE-1 missed, so the outcome is mixed, not positive. The HS layer's pos stays at 0.614 under the seed's own rule (neither both positive nor a stated failure) until Novartis states the regulatory path.

---

## Summary

| Asset | Event used | Is the event a gate? | What moved the shares | Verdict | Rows that would change |
|---|---|---|---|---|---|
| Dazodalibep (AMGN) | 2026-11-11 | No: full data of the 2026-09-22 topline | Nothing much: +0.4% raw; net figure is XBI -2.5%; pre-event close probably stale | (a) for the event; (c) on the real 09-22 gate (AMGN +4.3% that day vs book rNPV $155mm) | eligible_pct, penetration_peak_pct, exus_multiple; decided by OASIZ-303 and an openable peak |
| Hibsago (GSK) | 2026-05-28 | No: EASL/NEJM data of the 2026-01-07 topline | -2.0% alongside pharma peers; wrong sign for the formula; no reaction at the January topline either | (a); separate scope defect | exus_multiple (nil with Japan and China approved; no sourced ratio yet); header says China pending |
| Wayrilz (SNY) | 2025-09-03 | No: re-filed US approval release | Amlitelimab COAST 1 on 09-04, SNY -9.1% | (a) | none from the gap; refresh run rate with Q3 EUR 19mm |
| Koselugo (AZN) | 2024-11-12 | Yes (KOMET), but on results day | Q3 beat and guidance raise, China president detained, $3.5bn US investment, Dato-DXD filing change; net figure is XBI -3.4% | (a) | none from the gap; reconcile LOE 2028 (engine) vs 2032 (seed text) |
| Rhapsido (NVS) | 2026-09-01 (REMODEL, RMS) | Yes, ad hoc release | Remibrutinib RMS; +6.8% raw, +4.7% vs pharma | (b) | revenue_ceiling_musd 8000 (Novartis 6-K), growth solved to it, MG pos to 0, an RMS layer; fix the 11-30 readout label |

Sources opened: EDGAR 6-K/8-K accessions as cited; amgen.com release of 11 Nov 2026; biopharmadive.com (22 Sep 2026 Amgen; 4 Sep 2025 Sanofi); stockanalysis.com AMGN history; pharmaphorum.com (7 Jan 2026); emjreviews.com (24 Aug 2026); sanofi.com release of 29 Aug 2025; european-biotechnology.com (1 Sep 2025); fda.gov selumetinib adult approval page; novartis.com release of 1 Sep 2026; finance.yahoo.com (2 Sep 2026); ClinicalTrials.gov API v2. Not opened (403) and not used: Fierce Pharma and Fierce Biotech pieces on Wayrilz and dazodalibep peaks, Proactive Investors and MarketScreener on GSK, Amgen investor-site release, Benzinga on NVS.
