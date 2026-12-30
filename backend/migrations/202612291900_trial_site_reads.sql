-- The trial sites the daily refresh has read since the Footprint tab's registers were made
-- (fetchers/trial_sites_ctgov.py, 2026-12-29).
--
-- footprint/trial_sites.csv and trial_places.csv hold every trial as the last load of all of
-- them left it, 276,294 sites on 2026-12-28. Between 52 and 192 trials change at the registry on
-- a working day. The refresh reads those again and keeps them here, and the page shows whichever
-- reading of a trial is the later (footprint_registry.from_book).
--
-- trial_site_reads   a trial on the day it was read, in the register's own columns: how many
--                    sites it lists, how many of them are open and how many are waiting to open
--                    (null where the registry gives no site a state, which is not nought), and
--                    the towns they are in ("12x3 77" is three in town 12 and one in 77).
--                    `updated` is the registry's own date for that version of the record. Where
--                    a new version leaves the sites as they were, the same row takes the later
--                    date, so a second row for a trial is always a change in its sites.
-- trial_site_places  a town the registers do not have yet, numbered from 100001 so that no
--                    number stands for two towns. The point is kept as the registers write it,
--                    to two decimals, and is blank for a site known only by its country.
--
-- These count sites and never patients: the registry gives no enrolment by site. No hospital,
-- investigator or contact is asked for or kept. Display only: no valuation reads either table
-- (fingerprint.BOOK_TABLES), and neither is exported with the history (history.HISTORY_TABLES),
-- since the published database carries both whole.
CREATE TABLE IF NOT EXISTS trial_site_reads (
    nct_id  TEXT NOT NULL,
    read    TEXT NOT NULL,
    updated TEXT NOT NULL,
    sites   INTEGER NOT NULL,
    open    INTEGER,
    waiting INTEGER,
    at      TEXT NOT NULL,
    PRIMARY KEY (nct_id, read)
);

CREATE TABLE IF NOT EXISTS trial_site_places (
    place_id INTEGER PRIMARY KEY,
    city     TEXT NOT NULL,
    region   TEXT NOT NULL,
    country  TEXT NOT NULL,
    lat      TEXT NOT NULL,
    lon      TEXT NOT NULL
);
