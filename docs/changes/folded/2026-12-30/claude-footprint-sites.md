# claude/project-thread-odby22, the third round: site records, sales and staff

For `CLAUDE.md`, with the Footprint tab's section. Label: facts. No value moves: all 76 companies were
valued on the base commit and on this branch, on one copy of the book, and every payload was
identical.

- **Site records for the other 71 companies**, read on 28 and 29 December 2026: big pharma's other 17, 24
  with a product on sale or a decision due, and the last 30. All 76 are researched. The registers hold
  924 sites, 2,938 links between a medicine and a plant, 3,172 FDA inspections, 7 warning letters,
  5 rejections and 151 projects.
  - **Big pharma.** A making plant is on file for medicines worth 79% (Biogen) to 100% of the 2025
    sales of the medicines the book carries, and over 90% for 15 of the 17. Against all company sales
    it is 31% (Bayer, which also sells crops) to 95% (Novo Nordisk), and that is the figure the page shows.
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
- **What a company closes or sells is a project too** (`LEAVING`, README rule 16). Two states are new,
  `selling` and `sold`, and New capacity lists closures and sales in a group of their own and counts
  them in its opening line. Until then it left out BioNTech's four closures, said nothing was changing
  at Intellia, and counted a plant Lantheus is selling as one to come. A date that has passed is no
  longer "next due".
- **News of 2026 read for plants that open, close or change hands**: 23 projects and 7 events, among
  them Bayer's $2.2bn plant in Ohio, Novartis closing Wehr, GSK leaving Stevenage, Pfizer's flooded
  plant in Ahmedabad and the three plants Sanofi is passing to Cheplapharm. Most of it never reached
  the terminal's own news, which is why the upkeep checks to come list the large companies for a
  reading by hand. Where only trade press says it, the grade is D.
- **The newest filings read line by line**, each company's last 10-Q, 10-K or 20-F against the one before
  it, and every 8-K and 6-K of 2026. Headlines had missed what they said. FDA classed its June 2026
  inspection of the Tainan plant that makes ralinepag's ingredient as official action indicated, and says
  that must be resolved before it can approve the drug, whose date is 24 June 2027 (United Therapeutics).
  Denecimig (Novo) and LNTH-2501 (Lantheus) wait on plants their makers do not name. Capricor,
  Ultragenyx and Autolus cut staff.
- **The opening sentence says what a plant does**: the active ingredient, the finished dose or both,
  and whether another plant on file does the same (`footprint_words._made`, `_backup`). A plant a source
  calls the only one is named with the half it makes, beside the plant most sales pass through where that
  is another one. With no sales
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
- **The register check** also refuses one medicine under two names, a word where the page reads a
  number, a country counted twice in one total, and a site note its own links contradict.
- **People and sales, the eighth view.** Countries shaded by their share of sales, of staff, or of
  staff in the EU's tax report, split no further than the company splits them, over the sites it runs
  itself. 40 companies have a year's sales on file and 35 of them a split by place; 75 have a staff
  count and 26 a split; 7 give staff by country in a tax report. 612 rows in `by_country.csv`, each
  with its source. `footprint/README.md` has the rules for a row, two of which the page's words
  depend on.
- **A sale counts for the company that reports it** (`footprint._revenue`). Regeneron's Eylea and
  Eylea HD held Bayer's sales too, and AbbVie's Botox and Biogen's Tysabri had none. Under the old
  rule the share of 2025 revenue with a plant on file would have read 96% for Regeneron, where it is
  85%, 62% for AbbVie (77%), 40% for Biogen (57%), 79% for Amgen (83%) and 72% for Roche (73%). None
  of the five had plant records on the live tab. There it mislabelled three reported figures as our
  own: Galafold, Pombiliti and Vyjuvek. The page also says whose figure it is where another company
  reported it (Galafold's 2025 sales are Amicus's) and when it is a pace and not a year's sales.
  Nothing outside the tab reads this.
- **"Rated A or B only" leaves out a weakly sourced tie** and not only a weakly sourced place. 13
  plants show a smaller figure with it on. Where trade press alone ties the headline plant to its
  medicines the line below says so, which is Eli Lilly's Concord.
- **Records corrected**: Carvykti's virus is placed in Bern, which is our reading (Johnson & Johnson
  names Switzerland, and Bern is its one Swiss plant on the US label), with Sassenheim planned;
  Pluvicto's plant in Millburn; Kresladi's two centres; Elevidys's 82 centres and Carvykti's 172; Viking's 74 staff;
  and 36 site notes that said no source named a medicine where a link did.
- **306 more trials go by their study name**, read from the registry's title where its own field for
  it is blank (`footprint_trials.study_name`).
- **Nothing refreshes the records yet.** FDA registrations lapse each 31 December and
  `footprint/coverage.csv` holds the day each company was read.
