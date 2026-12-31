# claude/project-thread-odby22, the sixth round: the plants behind the medicines FDA decides on next

For `CLAUDE.md`, with the Footprint tab's section. Label: facts. Display only: nothing here reaches a
forecast, a value or the odds, and all 76 values are the same before and after. The contract for the page
is `docs/design/footprint.md`, and for the records `footprint/README.md`.

- **Of 43 FDA decisions ahead, 21 were on a medicine with no plant on file. 13 are now.** Plants are on
  file for eight more: povetacicept (Evotec's in Redmond is lined up), Redemplo (Agilent makes the
  ingredient), Amondys 45 and Vyondys 53 (Bachem makes the ingredient), Jideytro (WuXi STA in Shanghai and
  Patheon in Mississauga), Idvynso (Merck's in Clonmel and Patheon's in Cincinnati), sacituzumab tirumotecan
  (BSP in Latina is lined up) and Yeztugo (FIS, Yuhan, Patheon's in Monza and Rottendorf).
- **The other 13**: etentamig, AXS-12, efzimfotase alfa, sonesitatug vedotin, savolitinib, mezigdomide,
  zeleciment rostudirsen, zanzalintinib, islatravir with lenacapavir (on Gilead's page and on Merck's),
  lonvoguran ziclumeran, ulixacaltamide and vamikibart. FDA's list was searched by name and by code, with
  other firms' SEC filings and the supply contracts that 13 companies file as exhibits. "Not known" names
  each on its company's page.
- **FDA's list of unfinished drugs is a new source** (`fda-ndc`, openFDA's bulk file, public domain). A maker
  lists what it ships to another firm, often before approval. The entry names the firm, not the plant and not
  the buyer, and FDA does not vouch for it: rule 19 of `footprint/README.md` says how a row is made from
  one. It is due to be read again every 92 days (`footprint/upkeep.csv`).
- **A plant can be on file for China alone** (`market` `China`). HUTCHMED's in Shanghai makes the
  savolitinib AstraZeneca sells there, and no source says who would supply the US. Such a plant is no US
  source, and FDA's decision is not tied to it. A row of kind `origin` in `countries.csv` still means where
  the US supply is made, so a country that makes it only for itself has none.
- **Sarepta changed what it says of its own supply.** Its quarterly reports of August and November 2026
  give one active source for the filled Amondys 45 and Vyondys 53, where the annual report of March and the
  report of May gave two. Neither says why. Exondys 51 is filled at the Bloomington plant FDA warned in
  November 2025, by FDA's list. Sarepta says it has two fillers for it and names neither.
- **Sentences the new records would have made false are put right, each with a test.** "No source names a
  second" gives way where another plant is named and not confirmed (Zejula, Vyjuvek, Tivdak) or the company says
  it has two. China's line names the part made there: "the active ingredient of Brinsupri, sold in the US, is
  made there".
- **Two older faults were found on the way.** A medicine's card said "No source read names the plant behind
  the US supply" for a medicine with no sales on file, even where a US source names one: 108 cards at 12
  companies. And FDA's rejection of Incyte's Zynyz stood on nine other companies' lines of time with no word
  of why: it leads with the plant they share.
- **What this list could add.** Of the 688 medicines on the companies' pages, 283 have a maker on it and no
  copy on sale. Some of those makers are generic firms, so each needs reading. Not started.
