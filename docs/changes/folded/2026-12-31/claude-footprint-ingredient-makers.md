# claude/project-thread-odby22, the seventh round: who makes the active ingredient

For `CLAUDE.md`, with the Footprint tab's section. Label: facts. Display only: nothing here reaches a
forecast, a value or the odds, and all 76 values are the same before and after. The contract for the page
is `docs/design/footprint.md`, and for the records `footprint/README.md`.

- **332 of the 389 products with sales in their company's latest year now have a named maker of the active
  ingredient. It was 217.** A US source points to the maker for 225 of them (130 before), and the rest are
  known from the EU, Asian or New Zealand registers. There are 369 new plant records for 164 medicines at 24
  companies, and 56 new plants. Share of 2025 sales whose ingredient has a named maker, before and after,
  where it rose by five points or more: Neurocrine 0% to 98%, Exelixis 0% to 91%, Ionis 0% to 12%, Alnylam
  0% to 5%, Incyte 4% to 93%, Gilead 11% to 89%, Lilly 12% to 82%, Bayer 21% to 27%, GSK 33% to 81%,
  Novartis 34% to 76%, Biogen 34% to 72%, AstraZeneca 40% to 94%, Bristol 46% to 94%, AbbVie 48% to 72%,
  Pfizer 50% to 71%, Lantheus 64% to 86%, Roche 68% to 73%, Amgen 68% to 80%, Merck 69% to 82%, Vertex 87%
  to 94%.
- **It covers more than the 120 medicines first counted.** That count missed medicines with no plant on file
  at all (Jakafi, Ingrezza) and 44 larger ones with a copy approved (Eliquis, Farxiga, Rinvoq, Entresto,
  Revlimid). Trikafta is recorded by ingredient.
- **Two sources did most of it.** FDA's list of unfinished drugs names a firm. New Zealand's medicines
  register (Medsafe) names the plant and its address for each step of each product sold there. A plant
  approved for New Zealand may not be the one that supplies the US, so its rows have the market `NZ`, read
  "for New Zealand" on the page, and never count as a US source.
- **Medsafe's pages are Crown copyright.** They are credited and linked in `footprint/README.md`. The site's
  terms ask for Medsafe's written permission before commercial use. Settle that before the terminal is sold.
- **A plant that makes one of a medicine's ingredients no longer reads as making them all**, nor as a second
  source for another. This was wrong for every medicine with several ingredients. A row's note says which
  ("Emtricitabine, one of its three ingredients."), the page counts one ingredient at a time, and where no
  source says which, it says that. Rule 20 of `footprint/README.md` has the wording and
  `backend/footprint_check.py` holds it. 42 combinations say which. The other 20 are vaccines, antibodies
  sold with an enzyme, and Entresto, which is one compound.
- **Rule 19 is tighter.** An entry on FDA's list counts only for the company itself, its partner or a
  contract maker, and where copies are on sale a contract maker also needs a tie to the brand. Entries
  that may be for a copy are left out. So are 25 of contract makers that nothing ties to the brand, where a
  confirmed maker is on file: Lonza and Porton for Verzenio, Evonik for Jardiance and Xtandi, Siegfried for
  Sotyktu, Augtyro, Zejula and Ingrezza among them.
- **What a reader may want to know.** Mounjaro's licence in New Zealand names a WuXi STA plant in Taixing,
  China, beside Lilly's own and CordenPharma's. All three plants on file for Imbruvica's ingredient are in
  China. One contract plant, Dottikon in Switzerland, is on file for five AstraZeneca medicines, 39% of its
  2025 revenue. Curia's plant in Rensselaer, on file for Xtandi and Sivextro, drew FDA's most serious
  grade in February 2026. ScinoPharm's in Taiwan, which failed FDA's inspection of June 2026, is on
  Abraxane's New Zealand record.
- **An older error is put right.** Lazcluze's two makers, Yuhan in Ansan and Janssen in Geel, were filed as
  making an antibody.
- **57 products with sales still have no named maker.** The largest are Amvuttra, Vraylar, Pluvicto, Padcev,
  Nurtec and Ubrelvy. Some have a possible maker shown as not confirmed.
