# claude/fda-feed-copy: text for CLAUDE.md

For S0 to fold into CLAUDE.md (STREAMS.md rule 5). Two places.

## 1. In "LOE and patents", after the bullet that starts "From 2026-12-13 fda.gov answers the scheduled run's Orange Book request with HTTP 404", a new bullet:

- FDA's three press feeds go the same way (`fetchers/news_fda.py`). From 2026-12-10 fda.gov answers the scheduled run's requests for them at once with nothing a feed parses (each run's read of the three took 0.25 s to 1.2 s, against 1.1 s to 2.3 s for three feeds downloaded and parsed before) while the Mac reads them (one news pass, at 01:48Z on 2026-12-26, was answered), and the fetcher passed over each failure, so 17 runs to 2026-12-26 stored no item and snapshotted a live read of nothing. Each feed's answer is now in the snapshot (`feeds`: the HTTP status, fda.gov's words, the items taken and, where it stood in, the Mac's copy's time; `fetch_kind` is `copy` where no feed answered), a refused feed is named in the run's notes, and a run that reads no feed with nothing to stand in records an error naming each (`FeedsUnread`) rather than going quiet. A page sent with a 200 that is not a feed counts as a refusal. The Mac keeps what it reads from each feed beside the watch's log (`fda_feeds.json`, `news_fda.keep`), rewritten only where the feed's items changed, since two reads eight minutes apart on 2026-12-26 gave the press and drugs feeds byte for byte under new ETags and MedWatch's items in another order; `one_writer.carry_fda_feeds` puts it in the travelling folder; where fda.gov refuses the run a feed, the fetcher reads the Mac's copy of it and says so with the copy's read time. Do not vary headers here either.

## 2. In "The Mac's book follows the published one, and its hand work goes up", the bullet that starts "The Mac's decisions also travel by the hour": the list of what travels becomes

> its edits, resolutions, sightings, decisions, register rows and reviews, the press it read, the Orange Book file, FDA's press feeds as it last read them (`fda_feeds.json`) and the acquired models' seeds (`assumptions/`).
