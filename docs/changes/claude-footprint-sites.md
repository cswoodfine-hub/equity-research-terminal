# claude/project-thread-odby22, the third round: site records

For `CLAUDE.md`, with the Footprint tab's section. Label: facts. No value moves: all 76 companies were
valued on the base commit and on this branch, on one copy of the book, and every payload was
identical.

- **Site records for big pharma's other 17 companies**, read on 28 and 29 December 2026. 22 companies
  are researched and 54 are not. The registers hold 649 sites, 2,540 links between a medicine and a
  plant, 2,800 FDA inspections, 19 letters and rejections and 108 projects.
  - A making plant is on file for medicines worth 73% (Biogen) to 100% of the 2025 sales of the
    medicines the book carries, and over 90% for 15 of the 17. Against all company sales it is 31%
    (Bayer, which also sells crops) to 96% (Regeneron), and that is the figure the page shows.
  - Many plants are named by the EU's product information or by a licence in Taiwan or Singapore and
    not by a US source. The page says which.
  - Checked against the originals: every FDA inspection against FDA's file (none wrong), every map
    point against GeoNames, and 64 random links by hand (one wrong, its whole class then tested).
- **A plant only a Taiwan or Singapore licence names** carries the market `Asia`. It counts towards the
  sales at the plant and never as a US source.
- **`one_of_many` in `links.csv`** marks a dose that ten or more plants each make for the patients near
  them (Lantheus's Pylarify). No plant is credited with its sales, and it still counts as placed.
- **`owned` in `roles.csv` means the company runs the site.** It says nothing on the freehold, and the
  page reads "Own plant" and "Runs it".
- **Letters are about a plant.** Advertising letters are left out, warning letters go back three years,
  and a rejection is tied to a plant only where the company, FDA or the press names it.
- **Nothing refreshes the records yet.** FDA registrations lapse each 31 December and
  `footprint/coverage.csv` holds the day each company was read.
