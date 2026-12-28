# Botox's base is dated (audit FR-1, S3 task 8, first of the products with no revenue row)

For `CLAUDE.md`, under the paragraph on `data/product_revenue.csv`:

- A marketed product with no revenue row of any period has nothing dating its base: the
  ceiling rule has no run rate, the stale-anchor check skips it, the quarterly re-base
  cannot reach it, and its revenue is missing from the company's product mix. On the
  2026-12-26 book 32 counted marketed lines ($142bn) had none; Botox, $61.8bn, is the
  largest. AbbVie prints it as two rows, Botox Therapeutic and Botox Cosmetic, and the book
  values it as one product, so its rows are the two summed, each quoted:
  FY2025, the fourth quarter of 2025 (the year less the nine months as filed) and the
  first three quarters of 2026.
- The product mix is what `modality_costs` normalises each product's cost of goods on, so
  that the anchor year's blended ratio is unchanged. With Botox's 6,371mm missing, AbbVie's
  biologics carried 36.0% and its small molecules 20.5%; with it, 35.0% and 19.9%.
