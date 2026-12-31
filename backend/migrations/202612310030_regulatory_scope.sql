-- What the reader of regulatory news now records beside each decision (2026-12-31,
-- regulatory_events.py).
--
-- scope    'drug' where the stop covers every study of the drug, 'part' where it covers
--          some, null where the text does not say or the question does not arise.
-- agreed   1 where a second read by a different model gave the same kind for the same
--          drug and the same scope, 0 where it did not, null where none was asked. Only
--          the kinds that lower a drug's odds by rule are read twice.
-- dropped  why a reading the model gave was not kept. It was thrown away without a word:
--          Cabaletta's clinical hold and Glemway's approval both read as "none".
-- reader   the reader's version. A "none" from an older reader is read once more while
--          its news is inside the look-back.
ALTER TABLE regulatory_events ADD COLUMN scope TEXT;
ALTER TABLE regulatory_events ADD COLUMN agreed INTEGER;
ALTER TABLE regulatory_events ADD COLUMN dropped TEXT;
ALTER TABLE regulatory_events ADD COLUMN reader INTEGER;
