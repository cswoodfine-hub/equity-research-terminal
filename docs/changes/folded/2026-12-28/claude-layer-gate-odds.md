# A layer gate stakes what the value holds, at the odds the value holds it (audit OG-3)

For `CLAUDE.md`, in the paragraph on catalyst stakes and indication layers
(`forecast_view._layer_gate`), replace the sentence that says a layer is risked at the
published transitions with:

- A layer gate carries the layer's own odds, the ones the forecast adds the layer at
  (`forecast.layer_pos`, read by `forecast_view._layer_value_odds`), never a table row the
  value does not use. Until 2026-12-28 every layer gate read the All indications rows,
  because `indications.therapeutic_area` is empty on every row and the table is keyed by the
  report's area names: 71 of 95 layer gates priced odds the value did not hold.
- The success leg of a readout is what the published chain leaves after the gate. The chain
  is the one whose product from that gate makes the layer's odds (`_layer_chain`): the
  product's own area first (`_report_area`, through `pos_granular.AREA_TO_REPORT`), then All
  indications, then the rest. The research writes a layer against its disease's cut, which
  need not be the product's (Sunosi's binge-eating layer is on the Psychiatry rows). The
  gate's own odds are the ones the two imply, and `p_gate_published` names the table's rate.
- A regulator's decision on a layer is priced through the approval tree (R7): approval on the
  first cycle against the odds after a complete response letter. Redemplo's
  hypertriglyceridaemia decision is 9.0% of Arrowhead's price, where it read 19.0% as a
  Phase 3 readout with a nil failure leg. The later launch a letter brings is not in a
  layer's failure leg.
- Three kinds of row are no longer staked, each with its reason:
  - `past_gate`: the value already carries the layer at or past what the gate would leave
    (at the success leg, at any area's filing rate, or approved). A lead's layer stated as
    certain once the lead is approved is the same case (relutrigine's EMERALD).
  - `needs_layer` with `pos` or `base_pool_overlap_pct` missing: the forecast adds a layer
    only once both are stated, so the value holds nothing for the readout to move.
  - A pipeline asset without legs is not a layer on anything and takes the reason any asset
    without legs takes (`no_gate`, `nil`).
- A scenario stake (`_scenario_stake`) reads the product's own area the same way.
- The book guard is `test_every_layer_gate_carries_the_odds_the_value_does`: each layer
  gate's odds equal `forecast.layer_pos` on the indication's own rows, sit inside its legs,
  and average back from them.
- Measured 2026-12-28 on the 27 Dec 23:30Z book (main `51eaf589`): 76 of 76 company values
  identical. Priced gates 274 to 254; layer gates 95 to 75, all 75 at the value's odds.
