# Prime Medicine: what was seeded and what was refused, 2026-12-11

Prime had no modelled asset, so the fair value refused it. Three programmes were
checked against the rule that every input comes from a source read in full. One is
seeded. Two are refused, and this note records why so the next pass starts from
the gap, not from the beginning.

## Seeded: PM647a in alpha-1 antitrypsin deficiency

`data/assumptions/prme_pm647a.csv`. One-time infusion (November 2026 deck, slide 25).
It joins BEAM-302 and SAR447537 on the book's AATD pool, and `pool_crowding.py`
depletes the pool once for all three, each rival counted at its own probability. That
is how the book treats competitors in one population. On a copy of the book the
crowding factor came out at 0.861 for PM647a and 0.870 for BEAM-302, and SAR447537,
the first to launch, was not cut.

The Prime offering of November 2026 (41,071,428 shares, $134.7 million net, Q3 2026
10-Q) is in `data/issued_after_balance_sheet.csv`. Neither the balance sheet nor the
share count held it.

## Refused: PM577a in Wilson disease

The trial (NCT07748403) enrols patients with biallelic ATP7B variants "including at
least one p.H1069Q allele" who are "Treated and stable on standard of care therapy"
(registry, read 2026-12-11). The layer needs the US pool of such patients.

- US prevalence: verified in full text. Fang S et al., "Wilson disease in the USA:
  epidemiology and real-world patient characteristics based on a retrospective
  observational health claims study", BMJ Open 2024;14:e089032 (PMC11667301),
  Table 3: "US-adjusted prevalence (overall) | 1481 | 22.0 (20.9 to 23.1)" per
  million, 2017 to 2019, Komodo claims, ICD-10 E83.01. On 340,110,988 US residents
  (Census, 1 July 2024, the figure other seeds carry; not re-read here) that is
  7,482 diagnosed patients. Table 1 also reports 1,755 of 2,115 (83.0%) "Never
  treated", by prescription claims only, which the authors say miss
  over-the-counter zinc.
- Share carrying at least one H1069Q allele: no free full-text source found. Shah et
  al., Am J Hum Genet 1997;61:317-328 (PMC1715895) is the US study, but its abstract
  gives "approximately 38% of all the WD chromosomes from the North American, Russian,
  and Swedish samples": an allele share, pooled across three countries, and the
  authors report too many homozygotes for Hardy-Weinberg to turn it into a patient
  share. The paper's table is a scanned PDF behind a Cloudflare check on Europe PMC,
  and the check was not bypassed. Prime's deck gives "30-50% harboring H1069Q"
  among "Greater than 20,000 patients in US and Europe" with no source; a company
  estimate is not used for a pool.

So `eligible_pct` has no free source, and the layer is refused rather than built on a
guess. The book also holds no Wilson disease indication and no indication row for
PM577a, so nothing could load. To lift the refusal: a US or North American cohort
reporting genotypes by patient (homozygous and compound heterozygous H1069Q) in a
table, and a source for the treated share.

## Refused: PM359 in p47phox chronic granulomatous disease

Prime plans a BLA in the first half of 2027 "based on the data from our Phase 1/2
trial of PM359" and "continue[s] to engage in regulatory dialogue with the FDA" (Q3
2026 10-Q, 0001628280-26-073392); RMAT designation in June 2026. NCT06559176 enrols 12
by invitation; the November deck shows two treated patients.

The pool is the US prevalence of autosomal recessive p47phox (NCF1) CGD. The US
registry paper (Winkelstein et al., Medicine 2000, PMID 10844935, 368 patients) is
not open access, and no open full text found gives a US incidence or prevalence with
the p47phox share in a table. Price and timing could be carried (Casgevy's realised
revenue per infusion, an ex vivo edited stem cell therapy), but without a pool there
is nothing to price. Refused; the same two figures would lift it.
