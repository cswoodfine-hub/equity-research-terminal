# claude/project-thread-odby22, the fifth round: the Footprint tab's new layout and each medicine's supply chain

For `CLAUDE.md`, with the Footprint tab's section. Label: facts. Display only: nothing here reaches a
forecast, a value or the odds. The contract for the page is `docs/design/footprint.md`, and for the
records `footprint/README.md`.

- **Every view's answer is on the button that opens it.** Eight tiles stand across the top, with what
  stands out and the company against its peers on the left, the map in the middle, two or three panels on
  the right and one line of time along the foot. The page fits the window at 1366x768 and 1280x720 and
  does not scroll, with the terminal's sidebar open or closed.
- **A supply chain view replaces Reaching patients** (`footprint_chain.py`, `chain_view.js`). It covers
  720 medicines at 57 companies, where there were a few cell and gene therapies: the steps from
  ingredient to patient, the places on file for each, how the medicine is kept and taken, and who sells
  it on. A step with nothing on file is drawn and says so. A line between two places means that one step
  follows the other, never a route.
- **The centres that can give a cell or gene therapy are on file**: 392 US hospitals and clinics on 13
  lists. Ten are the maker's own and whole (Carvykti 172, Yescarta and Tecartus 196, Amtagvi 95, Aucatzyl
  85, Elevidys 82). Casgevy, Zolgensma and Otarmeni could only be read in part and say so. For the rest
  the page shows FACT's accredited programmes and says that not all of them give the medicine.
- **Peers are the valuation's own three engines** (`footprint_peers.py`). Eight measures, each a share
  the page already prints, left out where fewer than five companies have a figure or the record is thin.
  The 76 pages are read once, in about three seconds, and kept until a new day, a refresh or a change to
  a register.
- **Nine registers are new and one is gone.** `labels.csv` (947 medicines), `channels.csv`,
  `therapies.csv`, `therapy_steps.csv`, `centre_lists.csv`, `centres.csv`, `centre_rows.csv`,
  `centre_stays.csv` and `programmes.csv` take the place of `delivery.csv`. Eight clinics left
  `sites.csv`: a centre is a fact from a list, never a plant.
- **A label belongs to a company's own asset.** Matching labels by medicine alone tied Ozempic to its
  tablets' label and gave Merck's two Emend products each other's. The terminal's own `labels` table does
  both still. It is outside this change.
- **Another company's project says whose it is.** Twelve companies use a plant where a partner or another
  customer is building or closing something, and the map drew that as if it were theirs: argenx's showed
  a $3.00bn contract that is Regeneron's. It is grey now, carries the owner's name and is listed apart.
- **A medicine's name is its brand or its code**, never the registry's own line: "Drug: EDIT-401" and
  "NT-112: Autologous, engineered T cells" print as EDIT-401 and NT-112, and an abbreviation in brackets is no
  brand.
- **No name or sentence ends in dots for lack of room**, except a trial's registered title after two
  lines.
- **The check refuses two medicines under one name**, as it did one medicine under two.
- **Two of the documents read are marked confidential on every page**, though they are on public sites.
  Neither is used. Public EMA reports stand in for them.
- **A payload is up to 1.5 MB** (AstraZeneca). The frame redraws only when its data moves.
- Not on file: clinics outside the US, the names behind the customers' shares Regeneron, Incyte, GSK and
  Novo Nordisk give, and how 13 medicines are kept that the company sells only outside the US.
