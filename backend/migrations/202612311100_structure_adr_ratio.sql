-- Structure Therapeutics' ADS is three ordinary shares, and argenx's and Autolus's are one.
--
-- GPCR trades on Nasdaq as an American depositary share and files 10-Qs that count ordinary
-- shares: 218,584,000 on average in the third quarter of 2026. Its 8-K of 2026-05-07
-- (0001104659-26-057226) says "American Depositary Shares ("ADSs"), each representing three
-- ordinary shares", and its 10-Q for September 2026 (0001104659-26-124503) gives warrants
-- over 1,538,462 ADSs as 4,615,386 ordinary shares, three to one. With no row here the
-- divisor was ordinary shares, so every per-share figure was a third of what the ADS price
-- is read against, and the market value was three times too high: the same fault 086 put
-- right for Legend and 133 for Adaptimmune. It was missed because the check that every
-- foreign issuer has a row reads is_foreign_private_issuer, and Structure files as a US
-- company. That check now reads the share class in data/cusips.csv as well.
--
-- argenx and Autolus trade as depositary shares of one ordinary share each, so their values
-- were right with no row. They have one so that a depositary share with no row is always a
-- fault, and so that holders.py can say what share of the company its 13F holders have.
--
-- INSERT OR IGNORE, as in 015, so a ratio corrected by hand later is never overwritten.

INSERT OR IGNORE INTO adr_ratios (ticker, ordinary_per_adr, note) VALUES
    ('GPCR', 3.0, '1 ADS = 3 ordinary shares: "American Depositary Shares ("ADSs"), each representing three ordinary shares" (8-K 0001104659-26-057226, 2026-05-07)'),
    ('ARGX', 1.0, '1 ADS = 1 ordinary share: "each representing one ordinary share" (20-F for 2025, 0001697862-26-000032, cover page)'),
    ('AUTL', 1.0, '1 ADS = 1 ordinary share: "each ADS representing one ordinary share" (10-Q 0001730463-26-000148)');
