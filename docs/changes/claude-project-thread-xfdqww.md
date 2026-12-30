# claude/project-thread-xfdqww: an approved drug with no sales yet carries a launch's selling cost

Label: `model`. It changes one rule in the engine and no input.

- **What was wrong.** A product's fixed selling cost (its field force, medical affairs and launch spending) is a share of
  the revenue it is built for. Before approval that revenue is its forecast peak. On approval the engine read it as a
  product on sale, and with no sales in the year before the forecast it fell back to the first year's modelled sales. So
  approval cut the cost by the ratio of the first year to the peak: Icotyde's field force was sized on $226mm of sales
  against a $5.4bn peak.
- **The rule now** (`forecast.selling_fixed`). An approved product forecast from patients (`PATIENT_MODES`: `one_time`,
  `chronic`, `launch`) with no sales in the year before the window is sized on its own peak, from its first year of
  sales, as it was the day before approval. A product with sales in that year, and a franchise, are read as before.
- **Seventeen drugs.** Baxfendy, Etcamah, Hyrnuo, Hibsago, Jideytro, Nelkarmi, Inlexzo, Balversa, Icotyde, Imaavy,
  Idvynso, Lipfendra, Khondaya, Litfulo, Livsayis, Wilserdly and Infilbray.
- **All 76 measured**, dollars a share, on the book of 30 December with the next refresh's file loads applied, main at
  41e9a481 before and this branch after. Ten move, all down, and the other 66 are identical.

| Company | Before | After | Change |
|---|---|---|---|
| Johnson & Johnson | 173.41 | 171.82 | -0.92% |
| AstraZeneca | 185.02 | 183.67 | -0.73% |
| GSK | 59.09 | 58.75 | -0.56% |
| Roche | 54.84 | 54.55 | -0.54% |
| Regeneron | 1,150.48 | 1,147.66 | -0.24% |
| Merck | 149.39 | 149.11 | -0.19% |
| Pfizer | 18.85 | 18.82 | -0.16% |
| Novartis | 117.38 | 117.29 | -0.08% |
| Bayer | 21.52 | 21.50 | -0.06% |
| Sanofi | 62.45 | 62.44 | -0.01% |

No rating changes for any of the ten, on the prices of 29 December.

## Left out, and measured

- **Casgevy** (Vertex and CRISPR) is forecast from patients too, but its forecast opens on $115mm of sales against a
  $1.5bn peak. Sized on the peak it would take 12% off CRISPR ($10.99 to $9.71) and 0.1% off Vertex.
- **Drugs approved since January 2024 and grown from a reported base** have the same question, less sharply: their first
  sales on file are a launch's. Sized on their peaks as well, Neurocrine would fall 2.4%, AstraZeneca a further 0.8%,
  Novo 1.0%, Novartis 0.6%, Lilly 0.5% and Amgen 0.3%, others less. That is a different rule, because it needs a line
  between a launch and a product on sale, so it is the owner's to decide.

Tests: 7,976 passed and 120 skipped with no app running; `test_one_writer` was not run, and it cannot run on this machine.
