"""The checks every automatic write passes before it reaches a model input.

Stage 2 of docs/plans/2026-12-08-backend-for-news-pipeline.md. ``assumptions.save``
checked a key, a grade and a reason and nothing else, and the book's invariants lived in
tests over the seed files and the live book: a breach failed the pre-push hook, after
the write. A rule's write (one with a ``rule_id``) is now checked here first and refused
with the reason, which the stepper records as a nil and the landing reports: a value
out of its range, or a disease's prevalence that disagrees with what the book already
holds for it. A person's write is not refused here; the tests still guard those.
"""
from __future__ import annotations

# Keys that are a probability or a share: 0 to 1 inclusive.
UNIT_KEYS = ("pos", "pos_success", "pos_failure", "peak_share", "eligible_pct",
             "diagnosed_pct", "treated_pct", "compliance", "gross_to_net", "cogs_pct",
             "tax_rate", "royalty_rate")


class Refused(ValueError):
    """A rule's write that fails a check: held, with the reason."""


def check(conn, asset_id: int, row: dict) -> str | None:
    """Why this write may not stand, or None."""
    key = (row.get("key") or "").strip()
    value = row.get("value")
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return f"{key} is not a number"
    if value != value:                                          # NaN
        return f"{key} is not a number"
    if key in UNIT_KEYS or key.endswith("_pct"):
        if not 0.0 <= value <= 1.0:
            return f"{key} must lie between 0 and 1, not {value:g}"
    if key in ("prevalence", "incidence") and row.get("indication_id") is not None:
        held = conn.execute(
            "SELECT DISTINCT value FROM assumptions WHERE key = ? AND scenario = ?"
            " AND indication_id = ? AND asset_id != ? AND value IS NOT NULL",
            (key, row.get("scenario") or "base", row["indication_id"], asset_id)).fetchall()
        others = {float(h[0]) for h in held}
        if others and value not in others:
            return (f"{key} for this disease is {', '.join(f'{v:g}' for v in sorted(others))}"
                    f" on the book's other assets, not {value:g}: a disease has one count")
    if value < 0 and key not in ("price_change", "share_change"):
        return f"{key} cannot be negative"
    return None


def refuse_if_bad(conn, asset_id: int, rows: list) -> None:
    for row in rows:
        why = check(conn, asset_id, row)
        if why:
            raise Refused(why)
