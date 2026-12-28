# A study that is not registrational is never the gate

For `CLAUDE.md`, in the paragraph on extension studies (`extension_studies.py`,
`pos_granular.still_asking`), add:

- `extension_studies.not_registrational(title, primary_outcome)` is the test of whether a
  study's readout can be a gate. It is `cannot_carry` (an extension, a rollover, a
  long-term follow-up, a long-term safety study) or `is_safety_study`: a title that names
  safety or tolerability and nothing the study would show the drug does, over a first
  primary outcome that is a safety one and is not one part of a larger study. Title and
  field together, like `is_long_term_safety`. `cannot_carry` is unchanged, since the mixed
  rule removes value and must err toward counting a doubtful study.
- Three places ask it:
  - `pos_granular.next_gate` does not name such a study the gate.
  - `forecast_view._gate_reason` refuses its readout as `not_a_gate`, so the registrational
    study dated after it is priced.
  - `_layer_gate` and `_lead_layer_gate` pass over it, so the next readout in the
    indication carries the layer.
- `silent_windows` reads the same test for its "pivotal" flag.
- On 2026-12-26 at least twelve extension or safety studies were priced as Phase 3 gates.
  Seven left with the layer-gate fix. The five that remained on the 27 Dec book: GSK
  efimosfermin (the gate moves from NCT07221188, a study of adverse events, to NCT07221227,
  the study of fibrosis; the same 9.25% of price), Axsome's Sunosi and Vertex's Journavx
  layers (each moves to the controlled study), Sanofi's SAR447537 and Roche's astegolimab
  (no registrational readout is pending, so neither is priced).
- Measured 2026-12-28 on the 27 Dec 23:30Z book: 76 of 76 company values identical to the
  branch below it; priced gates 254 to 252. The rule flags 50 of 851 pending Phase 2 and
  3 studies, 4 of them by the safety-study test alone.
