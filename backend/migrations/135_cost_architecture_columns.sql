-- Roadmap R2 to R4 of the 2026-12-18 audit (2026-12-23).
--
-- The daily valuation snapshot keeps the company's own lines as a series: the research
-- programme, net (the launches its research budget buys less the budget), its general and
-- administrative cost, the cost of financing its expected shortfall, the tax adjustment
-- (the tax on its whole profit against the parts' own) and the development its named
-- pipeline still has to spend (inside the pipeline figure, shown apart). From this date
-- future_per_share holds the research programme's launches alone, bought by the research
-- budget, not the old line bought by the R&D ratio every product carried; the two are not
-- one series.
ALTER TABLE valuation_snapshots ADD COLUMN research_per_share REAL;
ALTER TABLE valuation_snapshots ADD COLUMN g_and_a_per_share REAL;
ALTER TABLE valuation_snapshots ADD COLUMN financing_per_share REAL;
ALTER TABLE valuation_snapshots ADD COLUMN tax_adjustment_per_share REAL;
ALTER TABLE valuation_snapshots ADD COLUMN development_per_share REAL;
