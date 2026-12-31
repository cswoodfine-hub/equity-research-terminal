# claude/project-thread-5wsxom: what the watch says it did, and drugs a partner holds

Label: `facts`. No value moves: all 76 are identical on main and on this branch, on the book
published 2026-12-31 14:34 UTC. Two things the first live pass after PR 158 showed
(2026-12-31, 14:17 to 14:22 UTC).

- **The pass's line says what it read again and what it changed.** That pass read 20
  releases again under the new reader and took AstraZeneca's volrustomig to nil, and its
  line said "0 new releases and 0 new filings". `watch.sentence` now adds the items from FDA
  and EMA where there are any, how many announcements were read for a decision and how many
  carried one, what was written to the book (`_changes`, the lines the notification already
  used) and how many events wait for a person. The log's row carries the same as
  `decisions`, `changed` and `held`. A pass that reads nothing keeps its old line.
- **A partner's release is placed with the company that holds the drug.** Merck and Gilead
  both announced FDA's acceptance of islatravir/lenacapavir on 2026-12-14. The book holds
  ISL/LEN under Gilead, so Merck's copy was filed as "no asset of this company carries that
  name". `regulatory_events.held_elsewhere` looks for the drug among the other covered
  companies' where none of the company's own matches: by whole name, one drug only, and only
  where the release names that company. `asset_match` then reads "GILD holds it, as ISL/LEN".
  The event is never put on the other company's drug: it stays without an asset and moves
  nothing. Where the holder has the same decision on file within a week nothing more is
  said; where it has none, the "news read and not used" notification says so.
- On the book published 2026-12-31 14:34 UTC, of 79 decisions on file it places two that had
  matched nothing: Merck's islatravir/lenacapavir with Gilead, and Alnylam's Livsayis with
  Regeneron. Readings already stored keep their old wording.
- Moderna's release on intismeran (2026-12-22), stored as matching nothing, is reached by the
  match PR 158 added (its filings name mRNA-4157 so). It is not read again: Moderna's odds
  already stand at the filed rate, 0.92.

Found and not changed: ISL/LEN has no forecast on either company's page, though both Phase 3
studies met and FDA decides by 2027-07-25.
