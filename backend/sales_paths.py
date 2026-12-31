"""A product's sales entered year by year, in place of a growth rate and an erosion curve.

``data/sales_paths.csv`` holds forecasts made outside the engine: today Bristol's, the settled
figures of the independent audit of 31 December 2026 (three separate valuations and a review,
every one of them Claude's). One row is one use of one product: its sales by calendar year if
it is approved, and the chance that it is. A path already carries the loss of exclusivity, the
negotiated Medicare price, the copies and the share lost to rivals, so where a product has one
the engine applies none of them again (``on_path``). It still costs, taxes and discounts the
sales as it does any other product's, on the product's own rows.

The figures are judgements, each with its reason in the row, and are classed as a proxy (E) by
provenance.py. They are not consensus, and no share price or broker's figure set them.

**Odds.** A pipeline product's chance is its asset's odds. ``follows`` names the odds the book
held for the same event the day the path was written ("asset", an indication's name, or on a company line the
product's) and
``follows_odds`` what they were. When the book's own odds move from there, by a readout, a
filing, a decision or an edit, the chance on the row moves by the same step in log-odds
(``carried``), so better news never lowers it. Won is one and stopped is nil. A row that
covers several uses is one chance: an approval of the first takes all of it to one, which
overstates it until the row is split. A use that follows nothing keeps its chance until the
row is read again, and says so.

**Partners.** ``partner_pct`` is the share of the sales paid to a partner, where the product's
own ``royalty_pct`` was struck on another basis (iza-bren's stood beside a cut of the whole
asset, which the path drops). Blank keeps the product's own.

After the last year entered the sales halve each year (``TAIL``): the audit valued nothing
after 2045, and by then a path is down to its last few per cent.
"""

from __future__ import annotations

import csv
import functools
import pathlib

PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "sales_paths.csv"
TAIL = -0.5
SAME = 0.0005      # the register keeps the odds followed to four places
# Past any horizon: the path carries the loss of exclusivity itself.
NO_CLIFF = 2090

# What the engine would apply to the sales a second time.
_INPUTS_DROPPED = ("regions", "price_step", "held_decline", "generic_entry", "copy_entry",
                   "competitor", "licensed", "pool_kept", "crowding", "launch_floor",
                   "growth_period_end")
_SCALARS_DROPPED = ("revenue_ceiling_musd", "erosion_year1_pct", "erosion_decay_pct",
                    "growth_fade_years", "successor_year", "successor_odds",
                    "economics_share", "net_price_decline_pct", "revenue_ceiling_waived")


# Rows the path replaces, taken off the loaded inputs so no page offers one as a lever.
_LEVERS_DROPPED = _SCALARS_DROPPED + ("revenue_growth_pct", "terminal_growth_pct",
                                      "loe_year")
# Rows on file that no longer set anything on a path, for a reader counting what does.
REPLACED = _LEVERS_DROPPED + ("base_revenue", "peak_revenue_musd", "therapy_mode",
                              "forecast_start_year", "forecast_years", "pos")


@functools.lru_cache(maxsize=4)
def _read(path: str, _stamp: float) -> dict:
    out: dict = {}
    with open(path, newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    for row in csv.DictReader(lines):
        years = sorted(int(k) for k in row if k and k.isdigit())
        out.setdefault((row["ticker"].strip().upper(), row["name"].strip().lower()),
                       []).append({
            "part": row["part"].strip(), "chance": float(row["chance"]),
            "follows": (row.get("follows") or "").strip() or None,
            "follows_odds": float(row["follows_odds"]) if row.get("follows_odds") else None,
            "years": years, "sales": [float(row[str(y)] or 0.0) for y in years],
            "as_of": row["as_of"].strip(), "source": row["source"].strip(),
            "partner": float(row["partner_pct"]) if row.get("partner_pct") else None,
            "note": (row.get("note") or "").strip()})
    return out


def register(path=None) -> dict:
    """{(ticker, name in lower case): [parts]} as the file has them."""
    file = pathlib.Path(path or PATH)
    return _read(str(file), file.stat().st_mtime) if file.exists() else {}


def for_name(ticker, *names, path=None) -> list | None:
    """The parts entered for a product or a company line, by any of its names."""
    held = register(path)
    for name in names:
        got = held.get(((ticker or "").upper(), (name or "").strip().lower()))
        if got:
            return got
    return None


def carried(chance: float, then: float, now: float) -> float:
    """``chance`` moved by the news that took the book's own odds from ``then`` to ``now``:
    the same step in log-odds, which is how one piece of evidence moves two starting
    points. A win or an approval (one) and a stop (nil) carry whole, and better news never
    lowers it, however far apart the two began. Pure."""
    if now <= 0.0 or now >= 1.0 or not 0.0 < then < 1.0 or not 0.0 < chance < 1.0:
        return min(max(now, 0.0), 1.0)
    odds = chance / (1 - chance) * (now / (1 - now)) / (then / (1 - then))
    return odds / (1 + odds)


def _odds(part: dict, book: dict) -> tuple:
    """(odds, why) of one part: the row's chance, moved as the book's own odds have been."""
    follows, then = part["follows"], part["follows_odds"]
    now = book.get(follows) if follows else None
    if now is not None and then is not None and abs(now - then) > SAME:
        got = carried(part["chance"], then, now)
        return got, (f"the audit's chance on {part['as_of']}, {part['chance']:.1%}, moved to "
                     f"{got:.1%} as the book's own odds went from {then:.1%} to {now:.1%}")
    return part["chance"], f"the audit's chance on {part['as_of']}"


def resolve(parts: list, book_odds: dict | None = None, pipeline: bool = False) -> dict:
    """The path as the engine reads it: {"start", "sales" (a year each from start), "parts",
    "odds", "odds_basis", ...}. A pipeline product keeps its sales as they are if approved and
    hands its odds back apart; everything else is the expectation over its parts."""
    if pipeline and len(parts) != 1:
        raise ValueError(f"a pipeline product has one path, not {len(parts)}: "
                         + ", ".join(p["part"] for p in parts))
    years = sorted({y for p in parts for y in p["years"]})
    read = []
    for part in parts:
        odds, why = _odds(part, book_odds or {})
        weight = 1.0 if pipeline else odds
        by_year = dict(zip(part["years"], part["sales"]))
        read.append({"part": part["part"], "odds": odds, "odds_basis": why,
                     "sales": [weight * by_year.get(y, 0.0) for y in years],
                     "if_approved": [by_year.get(y, 0.0) for y in years],
                     "source": part["source"], "note": part["note"]})
    if pipeline:
        opens = next(i for i, s in enumerate(read[0]["sales"]) if s > 0)
        years = years[opens:]
        for key in ("sales", "if_approved"):
            read[0][key] = read[0][key][opens:]
    return {"start": years[0], "years": years, "parts": read,
            "odds": read[0]["odds"] if pipeline else 1.0,
            "odds_basis": read[0]["odds_basis"] if pipeline else None,
            "partner": parts[0].get("partner"),
            "as_of": max(p["as_of"] for p in parts), "source": parts[0]["source"]}


def attach(scalars: dict, path: dict, pipeline: bool = False) -> None:
    """The rows a reader of the loaded inputs needs to agree with the path: how the product
    is modelled, when it opens, how far it runs and its odds."""
    scalars["therapy_mode"] = "launch" if pipeline else "marketed"
    scalars["forecast_start_year"] = float(path["start"])
    scalars["forecast_years"] = float(len(path["years"]))
    # The level the engine moves the whole path by, and the anchor a trial that scales the
    # product's size turns instead (``scale``).
    scalars["sales_scale"] = 1.0
    for key in _LEVERS_DROPPED:
        scalars.pop(key, None)
    if pipeline:
        scalars["pos"] = path["odds"]
        scalars["peak_revenue_musd"] = max(path["parts"][0]["sales"])
        for key in ("pos_regulatory", "pos_launch", "pos_reimbursement", "pos_durability",
                    "pos_success", "pos_failure", "launch_floor_waived"):
            scalars.pop(key, None)
    else:
        scalars["pos"] = 1.0
        if scalars.get("base_revenue") is None:
            scalars["base_revenue"] = 0.0
    if path.get("partner") is not None:
        scalars["royalty_pct"] = path["partner"]
    path["anchor"] = scalars.get("peak_revenue_musd" if pipeline else "base_revenue")


def scale(path: dict, scalars: dict) -> float:
    """What the path is multiplied by: 1.0 unless a what-if moved the scale itself, or the
    peak or reported base the product is sized by elsewhere (a guidance trial, the gate
    cockpit)."""
    now = scalars.get("peak_revenue_musd" if scalars.get("therapy_mode") == "launch"
                      else "base_revenue")
    anchor = path.get("anchor")
    return (scalars.get("sales_scale") or 1.0) * (now / anchor if anchor and now else 1.0)


def levels(path: dict, years: int, scale: float = 1.0, delay: int = 0) -> list:
    """[(part, sales for ``years`` years)], halving after the last year entered. A launch
    ``delay`` years late (forecast._shifted) climbs that much later and loses its
    exclusivity on the same day: past its best year it sells no more than the path had it
    selling in the same calendar year."""
    out = []
    for part in path["parts"]:
        sales = [scale * v for v in part["sales"]]
        while len(sales) < years + max(delay, 0):
            sales.append(sales[-1] * (1.0 + TAIL))
        if delay > 0:
            best = sales.index(max(sales))
            sales = [v if i + delay <= best else min(v, sales[i + delay])
                     for i, v in enumerate(sales[:years])]
        out.append((part["part"], sales[:years]))
    return out


def on_path(inputs: dict) -> dict:
    """The inputs with everything the path already carries taken off, for the engine alone.
    A launch keeps its fixed selling, its year of preparation and the selling held through a
    regulator's delay, to the last year the path sells at half its best (``fixed_cliff``),
    the engine having no other date for it. On a product on sale the fixed part joins the
    variable one, so it falls with the sales entered."""
    scalars = {k: v for k, v in (inputs.get("scalars") or {}).items()
               if k not in _SCALARS_DROPPED}
    cliff = None
    if scalars.get("therapy_mode") == "launch":
        path = inputs["sales_path"]
        best = max(path["parts"][0]["sales"])
        cliff = max(y for y, s in zip(path["years"], path["parts"][0]["sales"])
                    if s >= best / 2.0)
    else:
        scalars["sga_pct"] = ((scalars.get("sga_pct") or 0.0)
                              + (scalars.get("selling_fixed_pct") or 0.0))
        scalars["selling_fixed_pct"] = 0.0
    scalars["revenue_growth_pct"] = 0.0
    scalars["terminal_growth_pct"] = TAIL
    scalars["loe_year"] = NO_CLIFF
    out = {**inputs, "scalars": scalars, "indications": [], "loe": None,
           "fixed_cliff": cliff, "record_loe": inputs.get("loe")}
    for key in _INPUTS_DROPPED:
        out[key] = [] if key in ("regions", "crowding") else None
    return out


def shown(path: dict) -> dict:
    """The path as a page lists its inputs: each use with its odds and its sales by year if
    it is approved, and the rows on file that set nothing while it stands."""
    return {"as_of": path["as_of"], "source": path["source"], "replaced": list(REPLACED),
            "parts": [{"part": p["part"], "odds": p["odds"], "odds_basis": p["odds_basis"],
                       "note": p["note"], "years": list(path["years"]),
                       "sales": p["if_approved"]}
                      for p in path["parts"]]}


def described(path: dict) -> list:
    """The notes a forecast on a path opens with."""
    said = [f"sales entered year by year as of {path['as_of']} (data/sales_paths.csv), a "
            "judgement and not a reported or a company figure. They already carry the loss of "
            "exclusivity, copies, the Medicare price and rivals, so none is applied again, "
            "and a growth rate or an exclusivity date on this product moves nothing"]
    for part in path["parts"]:
        if part["odds"] != 1.0:
            said.append(f"{part['part']}: at {part['odds']:.0%}, {part['odds_basis']}")
    return said
