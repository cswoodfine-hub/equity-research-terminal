# FDA decision dates the calendar lacked (claude/project-thread-odby22)

Label: facts. 26 FDA decisions that companies have dated and `data/curated_catalysts.csv` did
not hold, in 30 rows, and Redemplo's date corrected. Two rules the new rows would have tripped
are fixed in commits of their own, and neither moves a value by itself. Charles asked for it on
30 December 2026 ("add"), having been shown 15. The other 11 and Redemplo were found while
checking those, so they are listed apart and measured apart.

- **How they were missed.** `pdufa.py` reads 8-K and 6-K filings. Most of the 15 stand in a
  10-Q, and the 11 are in company releases that no filing repeats. The reader is unchanged, so
  the gap can open again.
- **How each was checked.** The date was read in the company's own filing or release, which the
  row links and whose words it gives. All 26 also stand as pending in public FDA calendars read
  on 29 December 2026 (biopharmawatch.com, merlintrader.com, assyro.com). None had been decided.
- **Dates.** A stated day is `confirmed`. Seven decisions have no day: the company states a
  month, a quarter or a half, and the row carries that period's last day with that precision.

The 15, from filings:

| Date | Company | Decision |
|---|---|---|
| 2 Feb 2027 | GILD | Yeztugo, a weekly tablet to prevent HIV |
| 18 Feb | ARGX | Vyvgart and Vyvgart Hytrulo, myasthenia gravis in children |
| Feb | REGN | Odronextamab, relapsed diffuse large B-cell lymphoma |
| 28 Feb | BMRN | Voxzogo, achondroplasia (full approval) |
| 22 Mar | MRK | Enflonsia, RSV in children under two at high risk, second season |
| Mar | REGN | Libtayo, a dose every six weeks |
| 31 Mar | ATRA | Tab-cel, EBV-positive lymphoproliferative disease after a transplant |
| 22 Apr | MRK | Idvynso, HIV in adults not treated before |
| 26 Apr | UTHR | Tyvaso, idiopathic pulmonary fibrosis |
| 30 May | BMRN | Voxzogo, hypochondroplasia |
| 15 Jun | KYTX | Miv-cel (KYV-101), stiff person syndrome |
| 15 Jun | MRK | Sacituzumab tirumotecan, endometrial cancer |
| 24 Jun | UTHR | Ralinepag, pulmonary arterial hypertension |
| 28 Jun | MRK, MRNA | Intismeran autogene, melanoma after surgery |
| 23 Jul | GSK | Jideytro, ROS1-positive lung cancer not treated with a ROS1 drug |

The other 11, from company releases:

| Date | Company | Decision |
|---|---|---|
| 10 Jan 2027 | ROG | Enspryng, MOG antibody-associated disease |
| 28 Jan | SNY | Arikayce, MAC lung disease (full approval; Insmed, deal agreed) |
| 9 Feb | ROG | Lunsumio Velo with Polivy, large B-cell lymphoma |
| 25 Mar | GILD | Biktarvy, HIV in infants and children |
| First half | AZN | Efzimfotase alfa, hypophosphatasia |
| Second quarter | AZN | Sonesitatug vedotin, stomach cancer |
| Second quarter | AZN | Savolitinib with Tagrisso, lung cancer |
| 18 Jul | MRK | Keytruda and Keytruda Qlex, mismatch repair deficient endometrial cancer |
| 25 Jul | GILD, MRK | Islatravir/lenacapavir, HIV |
| Jul | ROG | Vamikibart, uveitic macular oedema |
| Second half | PFE | Litfulo, vitiligo |

Redemplo (ARWR) moves from the second quarter of 2027 to 2 May 2027, which Arrowhead has since
stated. The machine-read copy of the same decision goes out as the curated row takes its place.

## What moves

Measured on copies of the book published on 29 December 2026 (20:21 UTC), the calendar loaded
as a refresh loads it, then the steppers and rules. All 76 companies, every figure compared:

| Step | Companies whose value moves |
|---|---|
| The rules alone, no new row | none |
| With the 15 | none |
| With all 26 and Redemplo's date | Pfizer, $18.92 to $18.94 a share (+0.09%), still Sell |

- **Pfizer.** Litfulo in vitiligo now launches in the year FDA decides, 2027. Until now the
  book dated it from a pending readout and a standard review, January 2028.
- Odds, gates and launches of every other drug stand. No other row on the calendar moved: the
  loader wrote 30, updated one, withdrew one (Redemplo's copy) and skipped none.
- Three decisions are on drugs the book does not hold as assets (tab-cel, vamikibart, and
  islatravir/lenacapavir at Merck). They price nothing.

## The two rules

- **A decision in another disease is not an extension** (`catalyst_outcomes._regulatory`). A
  pending decision whose date passes is closed as slipped where a later one is on file for the
  same drug. Voxzogo has two applications under review at once, 28 February in achondroplasia
  and 30 May in hypochondroplasia, so the first would have been closed as moved. Now the later
  row has to be in the same disease, or one of the two has to name none. The rule has never
  fired on the book.
- **A launch waits on a decision only where the decision could be its own**
  (`assumptions._readout_due`). A pending decision switches off the chance that a drug's
  readout slips a year, since its launch then waits on FDA. Odronextamab's decision is in
  relapsed lymphoma in February 2027, and its forecast is first-line lymphoma from 2030, which
  still waits on readouts in 2028. Without this the row added $0.16 a share to Regeneron for a
  reason that is not true. A decision now counts where the forecast's first year is within two
  calendar years of it, the longest a letter would put it off (`approval_tree`, 1.28 years).

## The Catalysts tab

Four things the new dates showed there. None touches a figure.

- It listed only what has an asset, so Atara's page stood empty. A dated row with no asset is
  now listed, and says that no value rests on it (`catalysts_command._unheld`).
- A filed drug whose decision the FDA has dated was listed twice, on that day with no value and
  valued with no day (sacituzumab tirumotecan, intismeran). It is one row now
  (`catalysts_readouts.readouts`).
- "Drug not in our valuation" was the fallback for any reason with no words of its own, so it
  was said of odronextamab and savolitinib, which are valued. It is kept for a drug with no
  forecast.
- A filing number is dropped from the sentences on that page, and one in brackets left "()".

## Left alone

- A drug with two decisions pending still needs a person to say which one a release is about:
  `regulatory_events.close_gate` closes a gate only where a single one is pending.
- Two AstraZeneca inputs look out of date beside their decisions, and are not changed here.
  Savolitinib is held at 47%, its Phase 3 odds, because the book takes kidney cancer as its lead
  disease while the forecast and the application are in lung cancer. Sonesitatug vedotin is
  forecast to launch in 2031, though FDA decides in the second quarter of 2027. At the 92% the
  book gives a cancer drug once filed, savolitinib adds $0.14 a share; launched in 2028,
  sonesitatug adds $0.10; together $0.24 on AstraZeneca's $182.44 (+0.13%).
