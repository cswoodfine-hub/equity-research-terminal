# claude/project-thread-odby22, the third round: site records

For `CLAUDE.md`, with the Footprint tab's section. Label: facts. No value moves: all 76 companies were
valued on the base commit and on this branch, on one copy of the book, and every payload was
identical.

- **Site records for the other 71 companies**, read on 28 and 29 December 2026: big pharma's other 17, 24
  with a product on sale or a decision due, and the last 30. All 76 are researched. The registers hold
  914 sites, 2,930 links between a medicine and a plant, 3,164 FDA inspections, 7 warning letters,
  5 rejections and 126 projects.
  - **Big pharma.** A making plant is on file for medicines worth 73% (Biogen) to 100% of the 2025
    sales of the medicines the book carries, and over 90% for 15 of the 17. Against all company sales
    it is 31% (Bayer, which also sells crops) to 96% (Regeneron), and that is the figure the page shows.
  - **The 24.** Nine have a plant on file for 80% or more of all their sales, and ARGX and IOVA for
    all of it. Incyte has 18%, because no source names who makes Jakafi. Seven name no maker for what
    they sell or hope to sell: Arrowhead, Dyne, Intellia, Ionis, Neurocrine, Praxis and Revolution.
    Their pages open with that.
  - **The last 30.** Most have nothing on sale. 13 have no plant on file, and their pages open with
    whom they depend on and what they do not name. Where a partner makes or sells the medicine the page
    says so: Casgevy (Vertex), Ebvallo (Pierre Fabre) and Kostaive (on sale in Japan). Every new record
    was read beside its source, and eleven were corrected or brought up to date.
  - Many plants are named by the EU's product information or by a licence in Taiwan or Singapore and
    not by a US source. The page says which. Those two registers took AstraZeneca from 73% to 95%.
  - Checked against the originals: every FDA inspection against FDA's file (none wrong), every map
    point against GeoNames, and 142 random records by hand (one wrong, its whole class then tested).
- **The opening sentence says what a plant does**: the active ingredient, the finished dose or both,
  and whether another plant on file does the same (`footprint_words._made`, `_backup`). With no sales
  placed at a plant it says what the plants are for: lined up, trial supply, or a medicine whose sales
  are not on file (`_unplaced`).
- **A plant only a Taiwan or Singapore licence names** carries the market `Asia`. It counts towards the
  sales at the plant and never as a US source.
- **`one_of_many` in `links.csv`** marks a dose that ten or more plants each make for the patients near
  them (Lantheus's Pylarify). No plant is credited with its sales, and it still counts as placed.
- **`owned` in `roles.csv` means the company runs the site.** It says nothing on the freehold, and the
  page reads "Own plant" and "Runs it".
- **Letters are about a plant.** Advertising letters are left out, warning letters go back three years,
  and a rejection is tied to a plant only where the company, FDA or the press names it.
- **The register check** also refuses one medicine under two names and a word where the page reads a
  number.
- **Nothing refreshes the records yet.** FDA registrations lapse each 31 December and
  `footprint/coverage.csv` holds the day each company was read.
