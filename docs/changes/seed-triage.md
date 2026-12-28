# claude/seed-triage (S7, facts)

- Four of the ten seed files that never load are settled (audit SM-2, system-map F2);
  `data/unloaded_seed_files.txt` goes from ten to six.
  - `amgn_be_one.csv` is deleted and its $266mm is back in Amgen's `Other revenues` company line
    (base 1,603, growth 14.66%, both as the 10-K prints them). The line had held it out for an
    asset `data/not_a_product.csv` bars, so the revenue sat nowhere.
  - `nvs_tour006_20_mg.csv` is `nvs_pacibekitug.csv` and names the book's asset, so its 24 rows
    load for the first time.
  - `uthr_tyvaso_ipf.csv` is deleted: Tyvaso already carries the fibrosis layer, and the file
    would have counted it twice had its asset ever been derived again. The dead pin of
    NCT05943535 to "Oral Treprostinil" in `data/trial_asset_map.csv` goes with it; the study
    stays on Tyvaso.
  - `pfe_pfizer_centre_one.csv` is deleted: CentreOne is a business, not a product. Its
    $1,338mm is in none of Pfizer's company lines, which is a line for the revenue base to add.
- Left on the list: Gilead's Symtuza revenue share and Sanofi's Aldurazyme (real revenue that
  belongs in a company line), Biogen's salanersen (an identity fault, not a rename), Bristol's
  pumitamig (to be rebuilt from patients for the February cut), and two with no asset yet.
- Before any change to a company's inputs a revisit is opened (`ledger/revisits/`); two are in
  this change, Amgen and Novartis.
- `backend/tests/test_seed_check.py` (S6's seed visibility, merged 28 Dec) pins the number of
  known orphan files; it is 6 now, with the reason beside it.
- Tyvaso's fibrosis rows (`uthr_nebulized_tyvaso.csv`) cite `uthr_tyvaso_ipf.csv` for their
  solved penetration and ramp. The file is gone from the tree; its derivation stays in git
  history at its last commit before this change.
