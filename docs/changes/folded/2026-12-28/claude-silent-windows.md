# A readout window that closes with nothing seen asks a person (audit FR-8)

For `CLAUDE.md`, beside the results check and the filed-results check
(`results_check.py`, `filed_results.py`), add:

- `silent_windows.py` lists each data readout the calendar closed "unknown" on silence
  (sources `calendar` and `phase1:held`) on a drug that is modelled, not on sale and not
  carried as approved, with the value on the drug's odds. The calendar reads silence as no
  result and the odds stay where they were; until 2026-12-28 nobody was asked.
- Each row says whether the study is at the drug's own phase or later (`at_gate`) and
  whether its title reads as pivotal. An earlier-phase study closing silently does not
  carry the drug's odds: MariTide's Phase 2 diabetes study was $30bn of the audit's
  $64.7bn.
- `silent_windows.leads` sweeps what the company filed since the start of the window's
  year for a sentence that states a result and names the drug or the study: the MD&A of
  the 10-K and 10-Qs, and for a foreign filer the 20-F's financial review and the 6-Ks.
  By the drug's names and codes (`asset_aliases` too) as well as the study's, since a
  Phase 2 study rarely has an acronym. A lead closes nothing.
- The rows are on the review list (`review.unreviewed`, kind `silent`, whatever their
  date, the gate's own first) and on a Book and data tile, "readout windows closed with
  nothing seen", which counts those at the drug's own gate. A mark on the review list
  (`resolution:<id>`), or a later met, missed or reopening, answers one.
- Re-derived on the 27 Dec 23:30Z book: 171 readouts closed "unknown"; 24 unanswered
  silent windows on 22 unapproved drugs (2 more were stopped studies, listed already);
  8 at the drug's own gate. A filing states a result for the drug on 5 of the 24
  (tulisokibart, ralinepag, VAX-31, ziltivekimab).
- No valuation module changes; no company value moves.
