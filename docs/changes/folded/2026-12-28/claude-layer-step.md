# A result on a layer's own study steps that layer's odds (audit OG-4)

For `CLAUDE.md`, in the list of rules `asset_rules.run` applies (after `rule:crl_branch`
and `rule:approval_step`), add:

- `rule:layer_step` (`asset_rules.layer_step`). An unapproved indication of a product on
  sale is carried at its own odds, the indication's `pos` row, and until 2026-12-28 nothing
  but the sizer or a person could move it: Rhapsido's two hidradenitis studies met on
  2026-11-30 and the layer stood at 0.614 a month later. A met result on the layer's own
  study now moves it to what the published chain leaves after the readout (the chain the
  odds were written from, `forecast_view._layer_chain`), and a miss to nil. The write goes
  through `save_assumptions` against the indication's row, with the rule's id, and is
  recorded in `input_changes` under the marker key `pos@<indication id>`.
- It steps only a result that happened on or after 2026-11-08 (the resolution ledger's
  start). An older result recorded late was known when the odds were written: Imfinzi's
  ovarian layer is a judgement of 0.35 that cites DUO-O's 2023 result.
- It writes nothing where the odds were written after the result by anyone else (a person,
  a seed, the sizer, a backfill), where the layer is carried at one (approved business), or
  where the value carries no unapproved layer for the indication.
- It holds the step for a person, with the figure it would write, where it cannot settle a
  doubt: another study at the same gate in the indication is still to read out; the study
  is Phase 2/3 (it reads out in parts); the study's phase is not the layer's; the study
  is an extension, a long-term follow-up or a safety study
  (`extension_studies.not_registrational`, through `asset_rules.not_pivotal`); a met on a
  layer the research wrote to nil; a miss on a layer already past the gate.
- The dry run of the first draft on the 27 Dec book is why it holds this often: it would
  have made four steps and three were wrong. Dry-run any change to this rule on a clone of
  the whole book before trusting its unit tests.
- Book and data has a tile, "held results answered" (`book_data._held_tile`,
  `catalyst_outcomes.held_queue`): the results held for a person that nobody has answered,
  with each one's age, amber once any has waited more than two days. A hold is answered by
  a later close, by a mark on the review list, or by its release being read study by study.
  On 2026-12-28 it shows 4, the oldest 17 days (tulisokibart's own study among them).
- Measured 2026-12-28 on the 27 Dec 23:30Z book: 1 of 76 moves. Novartis 136.38 to 136.42 a
  share (+$76mm): Rhapsido in hidradenitis suppurativa 0.614 to 0.941.
