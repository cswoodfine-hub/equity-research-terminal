-- The size of a result, beside its sign.
--
-- A readout row kept the drug, the phase, positive or negative and one sentence. On
-- 2026-11-30 Summit filed "Median PFS improved by 4.0 months in the ivonescimab arm
-- compared to the pembrolizumab arm, with a hazard ratio of 0.70" and the book kept
-- "positive". These hold what the text states about the size: the primary endpoint and
-- the comparator as the text writes them, the hazard ratio where one is stated beside
-- its words, and one sentence copied from the text that gives the figure, which is what
-- carries a response rate or a p-value without the code parsing every kind of number.
--
-- Each is checked against the text the model read (trial_readouts.effect) and is null
-- where the text does not state it or the check fails. Rows read before this stay null:
-- nothing is read again to fill them.
ALTER TABLE trial_readouts ADD COLUMN endpoint TEXT;
ALTER TABLE trial_readouts ADD COLUMN comparator TEXT;
ALTER TABLE trial_readouts ADD COLUMN hazard_ratio REAL;
ALTER TABLE trial_readouts ADD COLUMN effect_quote TEXT;
