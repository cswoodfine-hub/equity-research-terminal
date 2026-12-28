# claude/project-thread-odby22, the second round

For `CLAUDE.md`, with the Footprint tab's section. Label: facts. No value moves: all 76 companies were
valued on the base commit and on this branch, on one copy of the book, and every payload was
identical.

- **Three more views on the Footprint tab** (`docs/design/footprint.md`): clinical trials, China
  exposure and reaching patients. All 76 companies have the first two.
  - Trial sites are counted by country and town from ClinicalTrials.gov, read on 28 December 2026.
    They are sites and never patients.
  - The registry puts some towns in the wrong place. `footprint/town_points.csv` holds 371 such points
    and the right ones. A new pull is put right by it, and no country count changed.
  - China means the mainland. A figure a company does not report stays "Not reported", never nought.
- **Six new registers in `footprint/`**: `trial_places.csv`, `trial_sites.csv`, `town_points.csv`,
  `by_country.csv`, `rules.csv` and `delivery.csv`. `footprint/README.md` is their contract, and
  `python backend/footprint_check.py` checks them.
- **Nothing refreshes the trial sites yet.** `backend/footprint_registry.py FOLDER` loads a saved pull.
- **`pending_acquisitions.short_name` changes ten names in sentences**, beyond this tab: the takeover
  sentence and the area headlines use it. Merck was "Merck &", Roche was "Roche Holding" and United
  Therapeutics was "United". A name that is an ordinary word keeps its trade word, listed in `_PLAIN`.
