# claude/project-thread-odby22, the fourth round: keeping the site records current

For `CLAUDE.md`, with the Footprint tab's section. Label: facts. No value moves: all 76 companies were
valued with and without it, on one copy of the book, and every figure is the same.

- **Trial sites are read every day** (`fetchers/trial_sites_ctgov.py`, source `trial_sites`, Tier B,
  display only). The daily refresh asks ClinicalTrials.gov for the sites of the trials whose record its
  own trials fetch has just found changed, fifty to a request, and for nothing when none has. Migration
  `202612291900_trial_site_reads.sql` holds them in the book (`trial_site_reads`,
  `trial_site_places`): working tables, not in the history or in what fingerprints a value. The
  registers in `footprint/` stay the full load, and the page shows the later of the two. It asks for
  no contact and stores none.
- **About 650 more trial sites stand in their own towns.** The registry puts Tokyo's Bunkyo hospitals 36 km
  away and takes a province for a town of its name. `town_points.csv` corrects 446 points, and
  `town_names.csv` places 97 spellings that come with none, so a load of a hundred trials places them
  exactly as a load of all 3,758 does.
- **A town the registry moves stays where it is on file.** A live reading of 120 trials on 29 December
  took three requests and found three whose sites had changed that day. It also found Gurgaon and
  Allahabad moved to new wrong places, on records nobody had posted again. A new point for a town
  whose name is on file once now goes to that town: right for 3,381 of the 3,552 sites where the two
  disagree. One site is still wrong, typed "Thana" with a Nagpur postcode. New towns are named in the
  run's notes.
- **What newer filings say about a company's plants** (`backend/footprint_upkeep.py`). It compares each
  sentence on a plant, a site or staff with the year of filings before, and lists the new ones with the
  headlines and with what the records expected by now. Headlines alone miss most of it. The page shows
  them as "newer items to check", eight sentences at most, and they are never drawn on the map. Run
  with no ticker it says what is due for every company.
- **FDA's saved files against the plants on file** (`backend/footprint_fda.py`): new and changed
  inspections, warning letters, and plants whose registration has run out. FDA's site turns programs
  away, so somebody saves the files from a browser first. It reads two columns of the register and no
  name or email.
- **`footprint/upkeep.csv`** holds the eleven outside registers and lists nobody reads for us, how
  often each wants reading, and when it last was. The API's `/book/data` counts the companies whose
  site records are current and lists what is due. No page draws it since 29 December; the script
  prints the same.
- **Plant changes are in `/changes`** (`footprint.for_feed`): 29 over the last 120 days on 29 December,
  such as the three plants Sanofi is passing to Cheplapharm. The route adds them, never
  `whatchanged.build_feed`, and a fault in the registers leaves them out and says so rather than
  taking the feed down. An edit to the registers reaches the feed when the book next changes.
- **An "only plant" that makes one half of a medicine says which half**: "the finished dose of
  Orenitram", "the active ingredients of Voxzogo, Naglazyme, Palynziq and Aldurazyme". Eight plants
  read differently.
- **Records corrected**: Altimmune's new office has its street and its lease, and Pfizer's Belgian
  laboratories are a fact of the country and no longer a second source for its batch office in Zaventem.
- Not read by a program, and left so: rejection letters, the BIOSECURE list, tariffs, labels, EU
  documents, treatment centres and large companies' plant news. `upkeep.csv` says how each is done.
