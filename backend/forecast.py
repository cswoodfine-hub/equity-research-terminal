"""The forecast object: patients x price to revenue, revenue to FCFF, FCFF to rNPV.

Pure functions over an assumptions dict; nothing here touches the database. The loader in
``assumptions.py`` builds the input, this module computes, and the split is what makes the
engine testable against the CASGEVY workbook's own numbers.

Two design rules carried from docs/ROADMAP.md:

- **Nothing is invented.** A missing required assumption raises ``ForecastError`` naming
  the key, and a mode that cannot run without a number (the pool identity without
  incidence) is reported unavailable rather than run with a guess. Optional funnel
  factors that are absent simply make the funnel coarser, and the output says so.
- **The pool is an identity, not a drawing.** The workbook types its patient curve by
  hand: 5, 45, 120, ... 350, a hump drawn from feel, and computes a 46,000-patient
  addressable pool two sheets away that the curve never references. Here
  ``new(t) = min(capacity, penetration x (pool + incidence))`` and
  ``pool(t+1) = pool + incidence - new(t)``, so the hump falls out of arithmetic, the
  tail converges on the incidence run rate, and no forecast can treat more patients than
  exist. An explicit hand series still wins where the analyst supplies one; both are
  returned so they can be argued against each other.

The valuation mechanics mirror the workbook exactly, because reproducing it is the
milestone: FCFF = revenue - COGS - SG&A - R&D - tax with no capex or working capital
line, mid-year discounting, and terminal value as a perpetuity of the final year's FCFF.
For a one-time therapy that perpetuity is coherent with the identity: the tail year is
the incidence run rate, which is exactly what a zero-growth perpetuity capitalises.
"""

from __future__ import annotations

import math

# Keys the engine cannot compute without. Everything else is optional and its absence is
# either a coarser model (funnel factors) or a reported unavailability (derived mode).
REQUIRED = ("therapy_mode", "net_price_per_patient")
CEILING_SCOPES = ("franchise", "approved")

# One-time therapies bill the patient once, so COGS rides per patient; chronic therapies
# bill per year and carry COGS as a share of revenue.
MODES = ("one_time", "chronic", "marketed", "franchise", "launch")

# How far past a launch's loss of exclusivity its window runs: the year-one drop and
# five years of decay, by which point a biologic's tail is under a tenth of its peak.
LOE_TAIL_YEARS = 6


class ForecastError(ValueError):
    """A required assumption is missing. Carries the key names, so the caller can say
    exactly what to supply instead of showing a blank."""

    def __init__(self, missing):
        self.missing = list(missing)
        super().__init__("missing required assumptions: " + ", ".join(self.missing))


# --- penetration and patients ----------------------------------------------

def s_curve(year_index: float, peak: float, midpoint: float, steepness: float) -> float:
    """Penetration in a given year: a logistic ramp to ``peak``.

    ``midpoint`` is in years from the series start, ``steepness`` the logistic k. At the
    midpoint penetration is half the peak, which is what an analyst moving the curve
    expects the handle to mean.
    """
    return peak / (1.0 + math.exp(-steepness * (year_index - midpoint)))


def derive_new_patients(pool: float, incidence: float, penetration,
                        years: int, capacity=None, carryover: float = 1.0) -> list[float]:
    """The identity. ``penetration`` is a callable of year index; ``capacity`` an
    optional per-year list of treatment slots.

    ``carryover`` is the share of the patients not started in a year who are still
    eligible the next. At 1.0, the default here, nobody leaves: a prevalent pool is drawn
    down and the tail converges on the incidence run rate, the Zolgensma shape. At 0.0
    each year's eligible patients are that year's alone, as in a line of cancer therapy,
    where a patient not started on this drug starts another and leaves the line, and the
    tail converges on incidence x penetration.

    This function is the bare arithmetic and keeps 1.0 as its default. Which carryover a
    seeded pool runs at is decided by ``pool_rule``, and ``patients_for_indication`` and
    ``pool_crowding`` pass its answer in.

    The pool never goes negative, by construction rather than by assertion.
    """
    remaining = float(pool)
    out = []
    for i in range(years):
        eligible = max(0.0, remaining + incidence)
        new = penetration(i) * eligible
        if capacity is not None and capacity[i] is not None:
            new = min(new, capacity[i])
        new = min(new, eligible)
        out.append(new)
        remaining = max(0.0, remaining + incidence - new) * carryover
    return out


# What pool_rule calls each answer, so a caller can say which one it ran on.
POOL_STATED = "stated"
POOL_LINE = "line of therapy"
POOL_CLOSED = "closed pool"
POOL_INFERRED = "inferred from the stated prevalence and incidence"


def pool_rule(prevalence, incidence, stated=None) -> tuple:
    """Whether the patients not started in a year are still eligible the next, and
    whether the opening pool counts on top of the first year's inflow.

    Returns (carryover, opening_is_prevalence, basis), taking the first that applies:

    - A stated ``untreated_carryover_pct`` wins, and keeps its opening stock: a sourced
      exit such as Baxfendy's 1 minus a measured death rate, or a line of therapy whose
      pool differs from its inflow (the metastatic breast pools at 0).
    - A prevalence stated equal to its incidence is the year's own diagnoses, which is how
      every cancer seed writes a line of therapy. Nothing carries over and there is no
      opening stock on top of the first year's diagnoses.
    - No inflow leaves a closed pool. There is no exit to infer from an incidence of nil,
      so every untreated patient stays, as before.
    - Otherwise patients leave the untreated pool as fast as they arrive, so it holds the
      size the seed states: carryover P / (P + I).

    Why P / (P + I). With nobody started the pool runs R' = (R + I) x c, which settles at
    I x c / (1 - c). Setting that to P, the opening pool the first year uses, gives
    c = P / (P + I). The more familiar 1 - I / P is the continuous-time version; under this
    engine's timing it settles the pool at P - I, so the second year would step down from
    the first. The ratio is free of scale, so the eligible share and the ex-US multiple,
    which multiply both figures, leave it unchanged.

    Until 2026-10-05 a missing carryover was read as 1.0 wherever the two figures
    differed. 106 seeded pools then grew by their whole inflow every year and never lost
    a patient, so a share measured in a launch's first years was applied, by the peak,
    to a population many years of inflow larger than the one the seed states.
    """
    if stated is not None:
        return float(stated), True, POOL_STATED
    if prevalence and incidence is not None and abs(prevalence - incidence) < 0.5:
        return 0.0, False, POOL_LINE
    if not incidence:
        return 1.0, True, POOL_CLOSED
    prevalence = float(prevalence or 0.0)
    return prevalence / (prevalence + float(incidence)), True, POOL_INFERRED


def patients_for_indication(ind: dict, years: list[int], notes: list,
                            curve_defaults=None, mode=None) -> dict:
    """One indication's patient series: the explicit hand series where the analyst gave
    one, the derived identity beside it where its inputs exist.

    Returns {"used": [...], "explicit": [...] | None, "derived": [...] | None,
    "basis": str, "curve_basis": str | None}. ``used`` is what revenue is built on.

    ``curve_defaults`` are the placeholder peak and midpoint from data/curve_defaults.csv,
    used only where an indication has every other pool input and lacks exactly those
    two. Six of eight pipeline assets were blocked on them and drew nothing. An asset on
    the placeholder draws a curve to be argued with, says so in ``curve``, and is kept out
    of any per-share number by the caller until a real value is committed.
    """
    scalars = ind.get("scalars") or {}
    series = ind.get("series") or {}
    curve_basis = None

    explicit = None
    if "new_patients" in series:
        explicit = [series["new_patients"].get(y) for y in years]
        explicit = [0.0 if v is None else float(v) for v in explicit]

    derived = None
    prevalence = scalars.get("prevalence")
    eligible_pct = scalars.get("eligible_pct")
    incidence = scalars.get("incidence")
    peak = scalars.get("penetration_peak_pct")
    midpoint = scalars.get("ramp_midpoint_year")
    steepness = scalars.get("ramp_steepness")
    placeholder = (curve_defaults or {}).get(mode)
    if (placeholder and None not in (prevalence, eligible_pct, incidence, steepness)
            and (peak is None or midpoint is None)):
        peak = float(placeholder["penetration_peak_pct"]) if peak is None else peak
        midpoint = (float(placeholder["ramp_midpoint_year"]) if midpoint is None
                    else midpoint)
        curve_basis = f"placeholder curve, {placeholder['source']}"
        notes.append(f"{ind.get('name', 'indication')}: drawn on a placeholder curve, "
                     f"{peak:.0%} of the eligible pool at peak and half of it by year "
                     f"{midpoint:.0f}. Not a forecast of uptake; set both from the curve "
                     f"shaper")
    elif peak is not None and midpoint is not None:
        curve_basis = "stated"
    if None not in (prevalence, eligible_pct, incidence, peak, midpoint, steepness):
        multiple = 1.0 + (scalars.get("exus_multiple") or 0.0)
        pool = prevalence * eligible_pct * multiple
        # Incidence feeds the same eligible pool, so it passes the same eligibility
        # filter as prevalence. Feeding raw births into a severe-and-of-age pool
        # overstated the inflow 6x for sickle cell: 2,000 births a year are not 2,000
        # patients with two crises a year aged twelve or more. The ex-US multiple scales
        # it too, which is an assumption of its own and is said aloud.
        inc = incidence * eligible_pct * multiple
        if scalars.get("exus_multiple"):
            notes.append(f"{ind.get('name', 'indication')}: incidence filtered by the "
                         f"eligibility share ({eligible_pct:.0%}) and scaled with the "
                         f"pool by the ex-US multiple ({multiple:.1f}x US)")
        # Optional funnel refinements. Absent factors leave the funnel coarser, which is
        # the workbook's own shape (eligible_pct carries the whole funnel there).
        funnel = 1.0
        for factor in ("diagnosed_pct", "referred_pct", "payer_approved_pct",
                       "accepts_pct"):
            if scalars.get(factor) is not None:
                funnel *= scalars[factor]
        mid = midpoint - years[0] if midpoint > 100 else midpoint  # year or offset
        curve = lambda i: s_curve(i, peak * funnel, mid, steepness)
        capacity = None
        if "capacity_patients" in series:
            capacity = [series["capacity_patients"].get(y) for y in years]
        # Whether the patients not started in a year are still there the next, by
        # pool_rule, which pool_crowding shares so the two never disagree. A seed can say
        # so outright. Where it does not, a pool stated equal to its own inflow is the
        # year's diagnoses, which is how every cancer seed writes a line of therapy ("lung
        # cancer incidence is the pool: diagnosed and treated each year rather than
        # accumulated"). Carrying its untreated patients forward treated every one of them
        # in the end, whatever the peak share, and put a PD-1/VEGF bispecific above
        # Keytruda. Such a pool is the inflow alone, so the opening pool is not counted on
        # top of the first year's diagnoses either. Any other pool with an inflow loses
        # patients as fast as it gains them, so it holds the size the seed states.
        carryover, opening, rule = pool_rule(prevalence, incidence,
                                             scalars.get("untreated_carryover_pct"))
        if not opening:
            pool = 0.0
        name = ind.get("name", "indication")
        if rule == POOL_LINE:
            notes.append(f"{name}: the pool is the year's own "
                         f"diagnoses (prevalence equals incidence), so a patient not "
                         f"started in a year does not carry into the next, and the peak "
                         f"penetration of {peak * funnel:.1%} is the share of each year's "
                         f"eligible patients the drug reaches")
        elif rule == POOL_INFERRED and explicit is None:
            # Said only where the derived series is the one the build uses: a hand series
            # (Casgevy's sickle cell patients) is not drawn from this pool.
            notes.append(f"{name}: no exit from the untreated pool is stated, so it is "
                         f"inferred from the stated prevalence and incidence. Patients "
                         f"leave as fast as they arrive ({incidence:,.0f} a year into "
                         f"{prevalence:,.0f}), so {carryover:.2%} of those not started "
                         f"in a year carry into the next and the pool holds its size")
        elif rule == POOL_CLOSED and explicit is None:
            notes.append(f"{name}: no inflow is stated, so there is no exit to infer "
                         f"and every patient not started stays eligible")
        derived = derive_new_patients(pool, inc, curve, len(years), capacity,
                                      carryover=carryover)
    else:
        missing = [k for k, v in (("prevalence", prevalence),
                                  ("eligible_pct", eligible_pct),
                                  ("incidence", incidence),
                                  ("penetration_peak_pct", peak),
                                  ("ramp_midpoint_year", midpoint),
                                  ("ramp_steepness", steepness)) if v is None]
        notes.append(f"{ind.get('name', 'indication')}: derived patient mode "
                     f"unavailable, missing {', '.join(missing)}")

    if explicit is not None:
        basis = "analyst series"
    elif derived is not None:
        basis = "derived from pool identity"
    else:
        basis = "none"
    # An unapproved layer on a selling product launches in the year its approval can land
    # (layer_launch.py), so its derived series starts then rather than in the first year.
    # A hand series is already dated and is left as it is.
    launch = ind.get("launch_year")
    if launch and years and explicit is None and derived is not None and int(launch) > years[0]:
        shift = min(int(launch) - years[0], len(derived))
        derived = [0.0] * shift + list(derived[:len(derived) - shift])
        notes.append(f"{ind.get('name', 'indication')}: launches in {int(launch)}, "
                     f"{ind.get('launch_basis') or 'after its readout'}")
    return {"used": explicit if explicit is not None else derived,
            "explicit": explicit, "derived": derived, "basis": basis,
            "curve_basis": curve_basis}


# --- money -------------------------------------------------------------------

def treated_stock(new_patients, discontinuation, opening=0.0):
    """The patients on therapy each year, from the patients who start each year.

    A chronic therapy is not billed once. Someone who starts in 2027 and stays on it is
    revenue in 2028 and 2029 too, so the number that meets the annual price is the stock
    still being treated, not the year's new starts.

    Until this existed both modes ran the same line, and the pool identity that feeds it
    computes new starts while depleting a prevalent pool. That is the shape of a one-time
    therapy, which is why Zolgensma plateaued, and it is the wrong shape for a drug people
    take every week: it understated the stock in every year after the first and then
    decayed to an incidence run rate that a chronic product does not have.

        stock(t) = stock(t-1) * (1 - discontinuation) + new(t)

    ``discontinuation`` is the share of the treated stock that stops each year. At 1.0
    nobody carries over and the series collapses to new starts, which is exactly the old
    behaviour. ``opening`` is the stock already on therapy in the year before the first,
    which is what separates a launch from a product that is already selling.
    """
    out, stock = [], float(opening)
    for started in new_patients:
        stock = stock * (1.0 - discontinuation) + started
        out.append(stock)
    return out




def grown_revenue(base: float, growth: float, years: int,
                  fade_to: float | None = None, fade_years: int = 5,
                  ceiling: float | None = None, first_step: float = 1.0) -> list:
    """A launched product's revenue, carried forward from what it actually did.

    Nobody rebuilds the patient funnel for a drug already selling ten billion a year. The
    reported number is the anchor, growth is the judgement, and the erosion the LOE map
    already carries does the rest.

    Growth fades, because a near-term rate is not a long-run one and holding one constant
    across a fifteen-year window produces arithmetic rather than a forecast. Vertex guides
    the CF franchise to about 9.6% for one year; held flat to 2037 that is 31bn of
    Trikafta, which at its net price is close to three times the entire US CF population.
    Journavx's launch rate of 66% held to 2043 is 570bn, which is larger than the industry.
    Neither is a view anybody holds, and both came out of the model before this existed.

    So the rate decays linearly from ``growth`` to ``fade_to`` across ``fade_years`` and
    stays there. With ``fade_to`` unset the rate is constant, which is the old behaviour
    and still right for a short horizon.

    A fading rate is not always enough. Vertex is switching its CF patients from Trikafta
    to Alyftrek, and read off the halves those two grow at -4.6% and +176%: one pool of
    patients, moving. Alyftrek compounded off its own launch rate passes the entire CF
    franchise in three years and reaches 26bn in five, because nothing in a growth rate
    knows the pool is finite. ``ceiling`` is that bound, and it binds the level rather
    than the rate, so a product that reaches it stays there instead of growing through it.

    Year one is the base grown by ``first_step`` of a year (``first_growth_step``): once
    for last year's reported figure, which the forecast starts after, and less for a
    trailing base that ends inside the first forecast year.
    """
    out, level = [], base
    for i in range(years):
        if fade_to is None or fade_years <= 0:
            rate = growth
        elif i >= fade_years:
            rate = fade_to
        else:
            rate = growth + (fade_to - growth) * (i / fade_years)
        if i == 0 and first_step != 1.0 and 1.0 + rate > 0:
            level *= (1.0 + rate) ** first_step
        else:
            level *= (1.0 + rate)
        if ceiling is not None:
            level = min(level, ceiling)
        out.append(level)
    return out


def pool_kept(revenue: list, years: list, kept, notes: list | None = None) -> list:
    """A marketed product's approved business where its shared pool runs short.

    ``kept`` is {year: share of its forecast patients it keeps} from
    pool_crowding.incumbent_kept: a marketed incumbent holds the patients its own forecast
    does, and is cut only in a year the claims on the pool run past what is left, by the
    same factor as every claimant. Revenue is patients at a price, so the business is cut
    by the same share in that year. Empty or None, as on every book so far, and nothing
    moves. The layers are not cut here: each is a claimant on its own population."""
    if not kept:
        return revenue
    out = [r * float(kept.get(y, kept.get(str(y), 1.0))) for r, y in zip(revenue, years)]
    if notes is not None:
        cut = [(y, kept.get(y, kept.get(str(y)))) for y in years
               if kept.get(y, kept.get(str(y))) is not None]
        if cut:
            worst = min(cut, key=lambda t: t[1])
            notes.append(f"its shared pool runs short from {cut[0][0]}: the approved business "
                         f"keeps the share of its forecast patients the pool can supply, "
                         f"{worst[1]:.0%} at the least, in {worst[0]}")
    return out


def succeeded(revenue: list, years: list, scalars: dict, notes: list | None = None) -> list:
    """Revenue on a product whose own seller means to move its patients to a newer one.

    Alnylam pays Sanofi a royalty on Amvuttra and none on nucresiran, the drug it plans to
    launch in the same disease. ``successor_year`` is the year the newer drug is launched and
    ``successor_odds`` the chance it is approved. Where it is, the line falls from the middle
    of that year on the erosion curve's form (``kept``), by ``successor_year1_pct`` and then
    ``successor_decay_pct`` a year; where it is not, nothing changes. The line carries the
    expectation over the two. A loss of exclusivity is apart, on its own date."""
    year, odds = scalars.get("successor_year"), scalars.get("successor_odds")
    if not year or not odds:
        return revenue
    first, later = scalars.get("successor_year1_pct"), scalars.get("successor_decay_pct")
    if first is None:
        return revenue
    odds = min(1.0, max(0.0, float(odds)))
    if notes is not None:
        notes.append(f"its seller plans a newer drug for {int(year)}, at {odds:.0%} odds: if it "
                     f"is approved the line falls {first:.0%} in the first full year and "
                     f"{later or 0.0:.0%} a year after, and the forecast carries the "
                     "expectation")
    return [value * (1.0 - odds * (1.0 - kept(y, int(year) + 0.5, first, later)))
            for y, value in zip(years, revenue)]


def first_growth_step(base_end, first_year) -> float:
    """How much of a year the base is grown by into the first forecast year.

    A base is a year of revenue, so it stands at the middle of the twelve months it
    covers, and the first forecast year stands at its own middle. For last fiscal year's
    figure that is a year apart, the old rule. A base the quarterly re-base wrote, the
    four quarters to 30 September 2026, stands at the end of March 2026, a quarter of a
    year before the middle of 2026. Grown a whole year, it put Eliquis at 20,293 for 2026
    against a pace of about 18,000, and Bristol Myers' marketed products 13.6bn too high
    (audit W1-03, W6-02). Never more than a year: an older base is grown once, as before.
    """
    if not base_end or first_year is None:
        return 1.0
    import datetime as dt
    try:
        end = dt.date.fromisoformat(str(base_end)[:10])
    except ValueError:
        return 1.0
    days = 366 if (end.year % 4 == 0 and (end.year % 100 != 0 or end.year % 400 == 0)) \
        else 365
    at_end = end.year + end.timetuple().tm_yday / days
    return max(0.0, min(1.0, (first_year + 1.0) - at_end))



def resolved_growth(scalars: dict, ceiling: float):
    """The growth rate that reaches ``ceiling`` by the end of the fade, where the product's
    own rate was solved to reach its stated ceiling that way; None where it was not.

    A launch product's growth is not observed. It is the rate that carries its run rate
    to a published peak by a year, fading to nought as it arrives (Kisunla, Foundayo). A
    higher ceiling alone moves nothing there, since the path stops growing exactly at the
    old one, so asking what peak the price needs has to move the rate with it. A product
    whose growth is read off its filings (Mounjaro) keeps its rate, and the ceiling binds
    or does not."""
    base, growth = scalars.get("base_revenue"), scalars.get("revenue_growth_pct")
    old, fade_to = scalars.get("revenue_ceiling_musd"), scalars.get("terminal_growth_pct")
    fade = int(scalars.get("growth_fade_years") or 5)
    if None in (base, growth, old, fade_to) or not base or old <= base or ceiling <= 0:
        return None
    reach = grown_revenue(base, growth, fade, fade_to=fade_to, fade_years=fade)[-1]
    if abs(reach / old - 1.0) > 0.005:
        return None
    lo, hi = -0.99, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        got = grown_revenue(base, mid, fade, fade_to=fade_to, fade_years=fade)[-1]
        lo, hi = (mid, hi) if got < ceiling else (lo, mid)
    return (lo + hi) / 2.0


def _year_before(inputs: dict, first_year) -> dict | None:
    """The full year before ``first_year`` as the product reported it, None where it is
    not on file."""
    return next((a for a in inputs.get("actuals") or []
                 if a.get("period") == "FY" and a.get("value")
                 and a.get("fiscal_year") is not None
                 and int(a["fiscal_year"]) == int(first_year) - 1), None)


def growth_own_year(inputs: dict, first_year) -> dict | None:
    """Where the growth rate was struck on the first forecast year's own filed periods
    (``inputs["growth_period_end"]``, read by ``assumptions.growth_period_end``):
    ``through`` the last day of those periods, ``prior`` the year before as filed (the
    full-year row of ``actuals``, at the exchange rates the forecast stands at; None where
    none is on file). None for any other rate.

    Such a rate is the first forecast year over the year before it, so the year it
    implies is the year before, as filed, grown once by it. Lilly's Mounjaro: +74.4% is
    40,051mm, the nine months of 2026 and a fourth quarter at the third's pace, over the
    22,966mm of 2025."""
    through = inputs.get("growth_period_end")
    if not through or first_year is None or str(through)[:4] != str(int(first_year)):
        return None
    prior = _year_before(inputs, first_year)
    return {"through": str(through)[:10], "prior": prior["value"] if prior else None}


def share_path(now: float, plateau: float, ramp: float, years: int) -> list:
    """A product's share of its franchise, closing the gap to a plateau each year.

    ``share(t) = plateau + (now - plateau) * exp(-ramp * t)``. Monotone, bounded between
    the two, and it runs in either direction: the product taking share approaches its
    plateau from below, the one giving it up approaches from above. ``ramp`` is the rate
    the remaining gap closes, so ln(2)/ramp is the half-life of the switch.

    Two products that share one pool of patients cannot be forecast apart. Trikafta and
    Alyftrek were, on their own growth rates of -4.6% and +176%, and the pair carried 40%
    more revenue by 2028 than the franchise they are both inside. Growth is the wrong
    quantity: it is share that Vertex reports and share that is well behaved. Alyftrek
    went 2.0%, 5.4%, 14.6%, 17.9% across four quarters while Trikafta went 92.4%, 87.9%,
    80.8%, 77.8%, which is one number and its complement.

    Members of one franchise sharing a ramp is what makes the split an identity rather
    than an arrangement. The shares then sum to

        sum(plateau) + (sum(now) - sum(plateau)) * exp(-ramp * t)

    so shares that sum to one at the base year and at the plateau sum to one in every
    year between, whatever the ramp. Nothing can be counted twice, and no member needs to
    know what the others hold.
    """
    return [plateau + (now - plateau) * math.exp(-ramp * (i + 1)) for i in range(years)]


# What an indication layer needs before it is built. Anything short of this and the
# indication is left out of the line entirely, which is the same refusal the rest of
# the engine makes: a layer half-specified is not a smaller layer, it is a guess.
_LAYER_KEYS = ("prevalence", "eligible_pct", "penetration_peak_pct")

# What a layer may price differently from its product. Journavx is sold as a 7-day acute
# course, and a patient with painful diabetic neuropathy takes it all year: one price
# for both put the layer at about a fiftieth of its value. A layer that states its own
# price or discontinuation uses it; one that states none uses the product's.
LAYER_PRICE_KEYS = ("net_price_per_patient", "list_price_per_patient",
                    "gross_to_net_pct", "discontinuation_pct")


PRICE_BASES = ("per_beneficiary", "labelled_year")


def billed_stopping(discontinuation, basis) -> float | None:
    """The stopping rate the stock is carried at, for the price it meets.

    The stock bills every patient treated in a year for the whole year, so a patient is
    billed 1/d years in all. Against a price per beneficiary (Medicare spend over the
    patients treated in the year, the book's usual anchor) that is right: the price already
    holds the time off drug. Against a full labelled year it is not. A stopping rate read as
    the share still on drug a year later, d = 1 - 0.5^(12/median) or 1 - persistence, bills
    about half a year too long per patient: Trodelvy's first-line layer 1.61 years against a
    mean of 1.03, Icotyde 1.44x (2026-12-11). On a labelled-year price the cited annual share
    is read as the hazard, -ln(1 - d), so 1/d is the mean time on drug; capped at 1, since a
    start is billed a year at least (a shorter therapy wants a course price)."""
    # The key also names a unit for the implied-patients note ("course", "scan"), so any
    # other value is left alone: only a labelled year is read as a hazard.
    if discontinuation is None or (basis or "").strip().lower() != "labelled_year":
        return discontinuation
    if discontinuation >= 1.0:
        return discontinuation
    return min(1.0, -math.log(1.0 - discontinuation))


def layer_terms(scalars: dict, own: dict) -> tuple:
    """(net price, discontinuation) for one layer: its own where it states them, the
    stopping rate read for the basis of the price it meets (billed_stopping)."""
    stated = {k: own[k] for k in LAYER_PRICE_KEYS if own.get(k) is not None}
    if not stated:
        return net_price(scalars), billed_stopping(scalars.get("discontinuation_pct"),
                                                   scalars.get("price_basis"))
    merged = {**scalars, **stated}
    if "net_price_per_patient" not in stated and "list_price_per_patient" in stated:
        merged.pop("net_price_per_patient", None)
    # The basis goes with the price: a layer that states its own price says its own basis.
    own_price = any(own.get(k) is not None for k in ("net_price_per_patient", "list_price_per_patient"))
    basis = own.get("price_basis") if own_price else (own.get("price_basis") or scalars.get("price_basis"))
    return net_price(merged), billed_stopping(merged.get("discontinuation_pct"), basis)


def _indication_layers(inputs: dict, years, scalars: dict, price) -> tuple:
    """{name: revenue series} for the indications a marketed product does not yet sell.

    Only in marketed and franchise mode, and only where ``approved`` is false on the
    entry, which ``assumptions.load`` sets from the label. The other modes already build
    every indication bottom-up, so a layer there would count the same patients twice.

    Two things are applied that the bottom-up modes do not need.

    The layer is risked at its own ``pos``. The marketed line is a product that sells,
    carried at a probability of one; an indication that has not read out is not, and one
    probability cannot stand for both.

    And it is scaled by ``base_pool_overlap_pct``, the share of its pool already inside
    the approved business. Paediatric Crohn's disease is a population the adult label
    does not reach, so none of it overlaps and the layer stands in full. Orforglipron's
    hypertension, osteoarthritis and peripheral arterial disease studies are the obese
    adults it already sells to, so almost all of that pool is counted in the base
    already and a layer at full size would invent patients. The share has to be stated:
    absent it, nothing is added, because assuming independence is how a comorbidity
    expansion turns into a second franchise.
    """
    out, notes = {}, []
    discontinuation = scalars.get("discontinuation_pct")
    for ind in inputs.get("indications") or []:
        if ind.get("approved") is not False:
            continue                      # approved, or the caller did not say
        own = ind.get("scalars") or {}
        overlap = own.get("base_pool_overlap_pct")
        pos = layer_pos(own, marketed=True)
        name = ind.get("name") or "an unapproved indication"
        # Asked before the pool, because an indication wholly inside the approved
        # business needs no pool: it is nil whatever its prevalence is, and saying so is
        # a finding. Orforglipron's hypertension, osteoarthritis and stress incontinence
        # studies all enrol "obesity or overweight" patients its label already covers,
        # and reporting that is worth more than silently building nothing.
        if overlap is not None and overlap >= 1.0:
            notes.append(
                f"{name} adds nothing: its pool is wholly inside the business already "
                f"being sold to, so the readout moves evidence rather than patients")
            continue
        # A price is needed from here on, and only from here on: the nil answer above
        # holds whatever the product costs. The layer's own, where it states one.
        lprice, ldisc = layer_terms(scalars, own)
        if (lprice is None or ldisc is None
                or any(own.get(k) is None for k in _LAYER_KEYS)):
            continue
        if overlap is None or pos is None:
            notes.append(
                f"{name} is not in the line: an unapproved indication is added only "
                f"once base_pool_overlap_pct and pos are stated for it")
            continue
        got = patients_for_indication(ind, years, [], inputs.get("curve_defaults"),
                                      "chronic")
        if got.get("used") is None:
            continue
        stock = treated_stock(got["used"], ldisc,
                              scalars.get("opening_treated_patients") or 0.0)
        kept = (1.0 - overlap) * pos
        series = [p * lprice * _price_factor(scalars, i) * kept
                  for i, p in enumerate(stock)]
        out[name] = series
        notes.append(
            f"{name} is added as a layer: its own pool, at {pos:.0%} odds and "
            f"{(1 - overlap):.0%} of it outside the approved business, peaking at "
            f"{max(series):,.0f}mm")
    return out, notes


def _risk_patient_layers(inputs: dict, per_indication: dict, notes: list) -> None:
    """Risk the layers on a selling product that is modelled from patients.

    Marketed mode adds an unapproved indication at (1 - overlap) x its own pos
    (``_indication_layers``). A product built from patients, Icotyde or Baxfendy, summed
    every indication's patients at the product's own probability of one, so a layer
    written for a readout went into the product's value at full certainty, and the gate
    then staked the same layer again: Icotyde's psoriatic arthritis layer took it from
    12,243mm to 13,599mm before the readout. The same rule now holds in both modes.

    A layer is what the research marked as one: an indication the label does not cover
    that states ``base_pool_overlap_pct``. An indication with no overlap stated is left
    as it was, because on these products the label test misses approvals often (Icotyde's
    own psoriasis reads as unapproved where the book holds no label), and an unmarked row
    is the product's business.

    Where every indication built is marked, the overlap says which is which. A pool wholly
    inside the business already sold to is that business, with nothing else on file for the
    product to be selling (Augtyro's ROS1 lung cancer, Lipfendra's cholesterol), and is
    left whole. A pool outside it is a use the product does not sell into, and is risked
    like any other layer. Until 2026-12-28 one marked row made the rule stand aside for
    all of them, so Balversa's bladder implant and Veopoz's eye disease, each the only use
    on file and each stated as outside the label, were in the value at certainty.

    ``carried_by_line`` names the company line whose reported revenue already holds what
    the product sells (``company_lines.carrier``). Its approved business is then the
    line's, and only what a layer adds beyond it is priced here: US flu vaccine was in
    Sanofi's vaccine line at what it reports and again as Fluzone, built from patients.

    A product not yet approved holds a layer the same way, but only where the research
    says so with ``pos_given_lead``: the odds the indication is approved once the asset's
    lead indication is. The asset's own pos still multiplies the whole build, so the
    layer is carried at the two together, and a pipeline layer stated with a plain
    ``pos`` would be risked twice. Relutrigine is the case it was written for: filed in
    SCN2A and SCN8A DEE, with EMERALD reading out in broad DEEs weeks before the
    decision, and summed at the filing's odds the broad pool was certain the day the NDA
    was. The key is opt-in because 23 pipeline assets already state an overlap, most
    with a plain pos whose meaning for an unapproved asset was never written down, and
    reading those as layers would revalue them unasked. Once the product sells, the same
    figure is the layer's pos, so the seed carries over unchanged.
    Mutates ``per_indication`` in place.
    """
    marketed = bool(inputs.get("is_marketed"))
    by_name = {(e.get("name") or ""): e for e in inputs.get("indications") or []}
    layers = {}
    for name in per_indication:
        entry = by_name.get(name) or {}
        own = entry.get("scalars") or {}
        if entry.get("approved") is not False or own.get("base_pool_overlap_pct") is None:
            continue
        if (marketed or own.get("pos_given_lead") is not None
                or own.get("layer_pos") is not None):
            layers[name] = own
    lead = None if marketed else pos(inputs.get("scalars") or {}, inputs.get("phase"),
                                     inputs.get("pos_defaults"),
                                     area=inputs.get("therapeutic_area"),
                                     by_area=inputs.get("pos_by_area"),
                                     granular=inputs.get("pos_granular"))[0]
    if not marketed and lead:
        # An indication in an earlier phase than its asset was priced at the lead's odds:
        # povorcitinib's Phase 2 asthma at Phase 3 odds (audit W2-12). Its odds are capped
        # at its own phase's published rate: carried at that rate over the asset's, so
        # the two together are the published rate, inside the build as before. A cap
        # only: where the asset's own odds are already lower (a stated figure after a
        # miss), the indication keeps them (R7).
        top = PHASE_RANK.get(inputs.get("phase") or "", 0)
        table = inputs.get("pos_by_area") or {}
        area = inputs.get("therapeutic_area")
        for name in per_indication:
            entry = by_name.get(name) or {}
            phase = entry.get("phase")
            rank = PHASE_RANK.get(phase or "", 0)
            if name in layers or entry.get("approved") or not rank or rank >= top:
                continue
            row = (table.get((area, phase)) if area else None) or \
                table.get(("All indications", phase))
            if row and row.get("pos") is not None and row["pos"] < lead:
                layers[name] = {"base_pool_overlap_pct": 0.0,
                                "pos_given_lead": row["pos"] / lead, "auto_phase": phase}
    line = inputs.get("carried_by_line") if marketed else None
    if line:
        for name in per_indication:
            if name not in layers:
                per_indication[name]["used"] = [0.0] * len(per_indication[name]["used"])
        notes.append(f"what it sells today is on the company line {line}, at the revenue "
                     "the company reports, so it is not built again from patients")
    elif len(layers) == len(per_indication):
        layers = {name: own for name, own in layers.items()
                  if marketed and own["base_pool_overlap_pct"] < 1.0}
    if not layers:
        return
    fda = fda_step(inputs)
    for name, own in layers.items():
        overlap = own["base_pool_overlap_pct"]
        odds, alone, how = layer_odds(own, lead, fda, marketed)
        kept = 0.0 if overlap >= 1.0 or odds is None else (1.0 - overlap) * odds
        result = per_indication[name]
        result["used"] = [p * kept for p in result["used"]]
        result["layer"] = {"odds": odds, "alone": alone, "basis": how,
                           "shared_evidence": own.get("shared_evidence") or 0.0}
        pos_ = odds
        if overlap >= 1.0:
            notes.append(f"{name} adds nothing: its pool is wholly inside the business "
                         "already being sold to")
        elif pos_ is None:
            notes.append(f"{name} is not in the line: an unapproved indication is added "
                         "only once its pos is stated")
        elif marketed:
            notes.append(f"{name} is added as a layer at {pos_:.0%} odds, "
                         f"{1 - overlap:.0%} of its pool outside the approved business")
        else:
            notes.append(f"{name} is added as a layer at {pos_:.0%} odds once the lead "
                         f"indication is approved ({how}), {1 - overlap:.0%} of its pool "
                         f"outside the lead's, and at the asset's own odds on top"
                         + (f"; approved without the lead {alone:.0%} of the time"
                            if alone > 0 else ""))


PHASE_RANK = {"Phase 1": 1, "Phase 1/2": 2, "Phase 2": 3, "Phase 2/3": 4, "Phase 3": 5,
              "Phase 4": 6}


def fda_step(inputs: dict) -> float | None:
    """The area's NDA/BLA-to-approval rate, the regulator's step a pipeline layer shares
    with its lead: the review stage of the development tree's published chain, else the
    area's (or all indications') Filed row."""
    for stage in (inputs.get("development") or {}).get("stages") or []:
        if stage.get("stage") == "review" and stage.get("odds"):
            return stage["odds"]
    table = inputs.get("pos_by_area") or {}
    for area in (inputs.get("therapeutic_area"), "All indications"):
        row = table.get((area, "Filed")) if area else None
        if row and row.get("pos"):
            return row["pos"]
    return None


def layer_odds(own: dict, lead, fda, marketed: bool) -> tuple:
    """(the odds a layer is carried at inside the asset, the chance it is approved without
    the lead, how), audit W2-08 and W5-10, decided with the analyst on 2026-12-24.

    On a product on sale, the layer's ``pos`` (else ``pos_given_lead``): the lead is
    approved. On a product not yet approved, ``pos_given_lead`` where the research states
    the odds given the lead (relutrigine's 1.0: the same study carries both), else the
    layer's own published probability ``layer_pos`` read with the regulator's step
    counted once: each probability splits into its clinical part and the area's FDA step
    ``fda``, c = p / fda, and ``shared_evidence`` (0, the layer has its own pivotal
    study; 1, the lead's study is the layer's) sets how the clinical parts move
    together: P(both) = c_y c_l + rho (min(c_y, c_l) - c_y c_l). Given the lead approved,
    the shared step has passed: P(layer | lead) = P(both) / c_l. A layer can succeed on
    its own evidence where the lead fails clinically: fda x (c_y - P(both)). Until R7 the
    published rate was used as the conditional, so the FDA step was risked twice."""
    if marketed:
        return layer_pos(own, True), 0.0, "the layer's own odds on a product on sale"
    if own.get("pos_given_lead") is not None:
        return own["pos_given_lead"], 0.0, "the odds given the lead, as stated"
    mine = own.get("layer_pos")
    if mine is None or not lead or not fda:
        return None, 0.0, None
    rho = min(max(float(own.get("shared_evidence") or 0.0), 0.0), 1.0)
    c_y, c_l = min(1.0, mine / fda), min(1.0, lead / fda)
    both = c_y * c_l + rho * (min(c_y, c_l) - c_y * c_l)
    conditional = min(1.0, both / c_l) if c_l > 0 else 0.0
    alone = max(0.0, fda * (c_y - both))
    return conditional, alone, (f"its own {mine:.0%}, the FDA step of {fda:.0%} counted once, "
                                f"shared evidence {rho:g}")


def layer_pos(own: dict, marketed: bool):
    """The odds an indication layer is carried at.

    On a selling product, ``pos``, else ``pos_given_lead``: the lead is approved, so the
    odds given it are the odds. On a product not yet approved, ``pos_given_lead`` only,
    since the asset's own pos is applied to the whole build after the layer."""
    if marketed and own.get("pos") is not None:
        return own["pos"]
    return own.get("pos_given_lead")


def net_price(scalars: dict):
    """Net price per patient, given directly or as list price less gross-to-net."""
    if scalars.get("net_price_per_patient") is not None:
        return scalars["net_price_per_patient"]
    lp, gtn = scalars.get("list_price_per_patient"), scalars.get("gross_to_net_pct")
    if lp is not None and gtn is not None:
        return lp * (1.0 - gtn)
    return None


def _price_factor(scalars: dict, year_index: int) -> float:
    """What a year's net price is as a share of the first year's.

    A price built from patients and a price per patient was multiplied by one number for
    the whole horizon, so a twenty-year forecast charged 2046 at 2027's price. That is
    not what a net price does in a class with competitors: Lilly reports its US realised
    price falling while volume rises, and holding it flat prices away the discount that
    won the volume.

    Absent, the price is flat and nothing changes. This never carries the fall at loss of
    exclusivity, which the erosion module applies to revenue further down: that is a
    different event with its own evidence, and charging both would count it twice. The
    caller freezes the factor at the cliff year for that reason; this function only says
    what the factor is at a given year index.
    """
    decline = scalars.get("net_price_decline_pct")
    return 1.0 if not decline else (1.0 - decline) ** year_index


def wacc(scalars: dict):
    """(wacc, basis). Given directly, or derived CAPM from components.

    The basis names the vintage of each leg that carries one, because the legs are no
    longer the same age: the risk-free rate and the cost of debt are the market's on
    the day they were last fetched, and the premium is a published estimate refreshed
    monthly. A reader comparing two WACCs has to be able to see that.
    """
    if scalars.get("wacc") is not None:
        return scalars["wacc"], "stated"
    needed = ("risk_free", "erp", "beta", "cost_of_debt", "debt_weight")
    if any(scalars.get(k) is None for k in needed):
        return None, None
    tax = scalars.get("tax_rate") or 0.0
    ke = scalars["risk_free"] + scalars["beta"] * scalars["erp"]
    kd = scalars["cost_of_debt"] * (1.0 - tax)
    dw = scalars["debt_weight"]
    legs = scalars.get("currency_legs")
    return (by_currency((1.0 - dw) * ke + dw * kd, legs),
            "CAPM from components" + _vintages(scalars) + _sold_in(legs))


def by_currency(rate, legs) -> float | None:
    """A dollar ``rate`` for a product sold partly in other currencies (roadmap R9).

    Each leg is a share of the product's revenue sold in a currency other than the
    dollar, with the factor interest parity gives it, (1 + i_c) / (1 + i_USD)
    (currency_rates.legs). Its cash, turned into dollars at forward rates and discounted
    at ``rate``, is worth what it is worth discounted in its own currency at
    (1 + rate) x factor - 1. The rest is dollars at ``rate``. The product keeps one rate,
    its currencies' rates weighted by revenue, which values a long-lived product a little
    below valuing each part at its own rate: on the 2026-12-24 book by 1.6% of GSK's
    equity a share at most, and 0.7% of Roche's. Nothing changes where no leg is given."""
    if rate is None or not legs:
        return rate
    return rate + sum(float(leg["share"]) * (1.0 + rate) * (float(leg["factor"]) - 1.0)
                      for leg in legs)


_CURRENCY_NAMES = {"EUR": ("euros", "German"), "JPY": ("yen", "Japanese"),
                   "DKK": ("kroner", "Danish"), "CHF": ("francs", "Swiss"),
                   "GBP": ("pounds", "UK")}


def _sold_in(legs) -> str:
    """", 24% of revenue sold in euros at the forward rate (German ten-year 3.30% against
    the US 4.97%, 2026-11)": the currency clause of a basis. Empty where the rate is all
    dollars."""
    said = []
    for leg in legs or []:
        name, country = _CURRENCY_NAMES.get(leg["currency"], (leg["currency"],
                                                              leg["currency"]))
        said.append(f"{leg['share']:.0%} of revenue sold in {name} at the forward rate "
                    f"({country} ten-year {leg['local']:.2%} against the US "
                    f"{leg['dollar']:.2%}, {str(leg['month'])[:7]})")
    return (", " + ", ".join(said)) if said else ""


def _vintages(scalars: dict) -> str:
    """" on rates to 2026-09-18, risk-free DGS10 2026-09-18, premium 2026-09-01".

    The freshest fetched date rides in the first clause, because the UI shows a basis
    by its first clause and a reader looking at a discount rate wants to know how old
    it is before anything else. The per-leg detail follows for whoever opens it.

    Empty where no leg carries a date, which is every database with no rates fetched
    and no dated premium, so the string is unchanged there.
    """
    said, fetched = [], []
    for key, label in (("risk_free", "risk-free"), ("cost_of_debt", "cost of debt"),
                       ("erp", "premium")):
        when = scalars.get(f"{key}_as_of")
        if not when:
            continue
        series = scalars.get(f"{key}_series")
        said.append(f"{label} {series} {when}" if series else f"{label} {when}")
        if series:
            fetched.append(when)
    if not said:
        return ""
    head = f" on rates to {max(fetched)}" if fetched else ""
    return head + ", " + ", ".join(said)


def launch_path(peak: float, years_to_peak: int, horizon: int, ramp) -> list[float]:
    """Revenue from a launch year to a stated peak and flat after it.

    ``ramp`` is the average launch's path to its peak, measured from the products that
    have already made the climb (data/launch_ramp.csv): at a share of the way to peak,
    a share of peak. Between its points this interpolates, and a year past the peak holds
    at it, leaving the loss of exclusivity to take the revenue down rather than a guess
    about what the product does next. Pure.
    """
    if not ramp or peak is None or years_to_peak <= 0:
        return [peak or 0.0] * horizon
    points = sorted(ramp)
    out = []
    for i in range(horizon):
        share = min(1.0, i / years_to_peak)
        before = [p for p in points if p[0] <= share][-1]
        after = next((p for p in points if p[0] >= share), before)
        if after[0] == before[0]:
            out.append(peak * before[1])
            continue
        weight = (share - before[0]) / (after[0] - before[0])
        out.append(peak * (before[1] + weight * (after[1] - before[1])))
    return out


def pos(scalars: dict, phase=None, pos_defaults=None, area=None, by_area=None,
        granular=None):
    """(pos, basis). A stated value first, then composite factors, then the phase ramp.

    The most explicit statement wins. A launched asset usually states its factors (the
    workbook's regulatory x launch x reimbursement x durability) and no single value,
    so factors carry it; but a scenario that writes one ``pos`` row means exactly that
    number, and must not lose to the base factors it inherits alongside. A pipeline
    asset with neither falls to the published success rate for its own therapeutic area
    and phase, and to the curated phase ramp where its area is not on file. The basis
    says which happened.

    ``granular`` is pos_granular's placement of a big pharma Phase 2 or 3 asset at its
    own gate. It sits between the analyst's own numbers and the published table
    because it is that table, read from where the asset stands rather than from its
    phase's entry, and an asset at the entry gets the table's own figure from it.
    """
    if scalars.get("pos") is not None:
        return scalars["pos"], "stated"
    factors = [scalars.get(k) for k in ("pos_regulatory", "pos_launch",
                                        "pos_reimbursement", "pos_durability")]
    if any(f is not None for f in factors):
        composite = 1.0
        for f in factors:
            composite *= 1.0 if f is None else f
        return composite, "composite factors"
    if granular and granular.get("pos") is not None:
        return granular["pos"], granular.get("basis")
    # The study's own rate for this area and phase, then its all-indication rate, then
    # the curated ramp. An area the study does not cover reads as all indications.
    if phase and by_area:
        for key, label in ((area, area), ("All indications", "all indications")):
            row = by_area.get((key, phase)) if key else None
            if row:
                size = f", {row['sample_size']}" if row.get("sample_size") else ""
                return row["pos"], (f"published likelihood of approval from {phase} for "
                                    f"{label} (BIO/Informa/QLS 2011-2020{size})")
    if phase and pos_defaults and phase in pos_defaults:
        return pos_defaults[phase]["pos"], (f"phase default ({phase}), "
                                            f"{pos_defaults[phase]['source']}")
    return None, None


def late_rate(decay_pct, late_decay_pct) -> float:
    """The rate a product decays at once the cliff is years behind it.

    Never worse than the early rate: a line already seeded gentler than the late default
    keeps its own shape rather than being made to fall faster.
    """
    early = decay_pct or 0.0
    # A blank cell reaches here as "" from a CSV that was read without casting.
    if late_decay_pct is None or late_decay_pct == "":
        return early
    return min(float(late_decay_pct), early)


def decaying_pv(first: float, rate: float, decay_pct, late_decay_pct,
                early_years: int) -> float:
    """Present value, at the end of a year, of a stream that starts at ``first`` next
    year, decays at ``decay_pct`` for ``early_years`` of them, then at the late rate for
    ever. With no late rate, or a late rate equal to the early one, this is exactly the
    single-rate perpetuity it replaces."""
    late = late_rate(decay_pct, late_decay_pct)
    total, level, disc = 0.0, first, 1.0 / (1.0 + rate)
    for _ in range(max(0, early_years)):
        total += level * disc
        level *= (1.0 - (decay_pct or 0.0))
        disc /= (1.0 + rate)
    return total + level * disc * (1.0 + rate) / (rate + late)


# How far short of its ceiling a line may be in its LOE year before the forecast says the
# published peak and the cliff disagree.
PEAK_SHORTFALL = 0.9


def erosion_factor(since: int, year1_pct, decay_pct, late_decay_pct=None,
                   late_from_year=None) -> float:
    """The share of revenue left ``since`` years after the LOE year: nothing lost at or
    before it, the year-one drop in the year after, then each later year's decay, on the
    early rate until ``late_from_year`` years past the cliff and the late rate from there.

    Counted from the cliff, not from wherever a forecast window happens to open, so a
    cliff three years before the window is three years down its curve in the first year.
    """
    if year1_pct is None or since < 1:
        return 1.0
    switch = int(late_from_year) if late_from_year else None
    early = decay_pct or 0.0
    late = late_rate(decay_pct, late_decay_pct)
    factor = 1.0 - year1_pct
    for k in range(2, int(since) + 1):
        factor *= 1.0 - (late if switch is not None and k >= switch else early)
    return factor


def erode(revenue: list[float], years: list[int], loe_year,
          year1_pct, decay_pct, late_decay_pct=None, late_from_year=None,
          cliff=None) -> list[float]:
    """Revenue after loss of exclusivity: a year-one drop, then decay of the remainder.

    Years at or before the LOE year are untouched. Where the horizon ends at LOE, which
    is the CASGEVY case, nothing changes and nothing pretends to.

    The decay runs in two stages where the modality has a late rate on file. A brand's
    steep fall is a cliff, not a permanent rate: CMS Part D spending on brands four to
    eight years past their US loss of exclusivity falls about a tenth a year, against the
    third the first years take. Without a late rate the second stage never starts and the
    single rate runs on, which is what every seeded shape still does.

    Each year takes the curve's own value for how far past the cliff it is
    (``erosion_factor``). Stepping from the first year in the window instead gave a cliff
    two or more years before the window no year-one drop at all, so an earlier date was
    worth more than a later one.

    ``cliff`` is when the loss falls, to the day where the record has one
    (``cliff_instant``): the LOE year is whole only up to the date and at the year-one
    level after it, and the later years take the levels the shape was measured at,
    moved by however far the date is from the middle of its year (``kept``). Without it
    the LOE year is whole, a cliff on its last day, which is how every cliff read before
    2026-12-22.
    """
    if (loe_year is None and cliff is None) or year1_pct is None:
        return list(revenue)
    if cliff is not None:
        return [value * kept(year, cliff, year1_pct, decay_pct, late_decay_pct,
                             late_from_year)
                for year, value in zip(years, revenue)]
    return [value * erosion_factor(year - int(loe_year), year1_pct, decay_pct,
                                   late_decay_pct, late_from_year)
            for year, value in zip(years, revenue)]


def year_fraction(value) -> float | None:
    """A date as a year and the share of it gone by at the start of that day: 1 April
    2028 is 2028.247, each year over its own length. None where it is not a date."""
    import datetime as dt
    try:
        day = dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None
    start = dt.date(day.year, 1, 1)
    length = (dt.date(day.year + 1, 1, 1) - start).days
    return day.year + (day - start).days / length


def cliff_instant(value) -> float | None:
    """When a loss of exclusivity falls, as a year and its fraction (``year_fraction``).

    A date falls on its day. A month alone ("2016-12") or a quarter alone ("2024-Q2") is
    its first day. A year alone falls at its middle, since the loss came at some point in
    it, and so does 31 December, the day a filer's statement of a year alone is stored
    on ("U.S. compound patent (2032)"). None where nothing can be read."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value) + 0.5
    text = str(value).strip()
    if len(text) >= 10:
        if text[4:10] == "-12-31":
            return int(text[:4]) + 0.5
        return year_fraction(text)
    if len(text) == 4 and text.isdigit():
        return int(text) + 0.5
    if len(text) == 7 and text[4] == "-":
        part = text[5:].upper()
        if part.startswith("Q") and part[1:].isdigit() and 1 <= int(part[1:]) <= 4:
            return year_fraction(f"{text[:4]}-{3 * int(part[1:]) - 2:02d}-01")
        if part.isdigit() and 1 <= int(part) <= 12:
            return year_fraction(f"{text[:4]}-{part}-01")
    return None


def record_instant(loe: dict | None) -> float | None:
    """When the loss on the record falls (``cliff_instant``), reading the period the
    filer stated where the record keeps one.

    ``loe._period_end`` stores a stated period on its last day, so "2026-12" and "2026"
    are both 2026-12-31, the day ``cliff_instant`` reads as a year alone and puts at the
    middle of the year. Pfizer states Vyndaqel's extension to December 2026 and Merck
    Keytruda's compound patent to December 2028; read as years alone each lost half a
    year of exclusivity it has (audit FC-5: Vyndaqel's 2026 was 4,505mm against 6,909mm
    filed). A month alone falls on the day it is stored on, its last, as every other
    month does; a year alone still falls at its middle."""
    if not loe:
        return None
    date, stated = loe.get("date"), str(loe.get("stated") or "").strip()
    if (date and len(stated) == 7 and stated[4] == "-" and stated[5:].isdigit()
            and 1 <= int(stated[5:]) <= 12):
        return year_fraction(date)
    return cliff_instant(date)


def _kept_between(start: float, end: float, shape: tuple) -> float:
    """The curve's level summed over ``start`` to ``end``, in years from the cliff.

    The erosion shapes were measured by calendar year after the launch year: the year-one
    level is the first full year after it, and launches fall through the year, so each
    level stands for the year centred that many years after a launch at mid-year. So the
    curve, in time since the cliff, is whole before it, at the year-one level for the
    eighteen months after it (the rest of a mid-year launch's own year and the year after
    it), and at year k's level for the year centred k years after it."""
    year1_pct, decay_pct, late_decay_pct, late_from_year = shape
    total, at = 0.0, start
    while at < end:
        if at < 0.0:
            level, upto = 1.0, 0.0
        elif at < 1.5:
            level, upto = erosion_factor(1, year1_pct, decay_pct, late_decay_pct,
                                         late_from_year), 1.5
        else:
            k = math.floor(at + 0.5)
            level, upto = erosion_factor(k, year1_pct, decay_pct, late_decay_pct,
                                         late_from_year), k + 0.5
        upto = min(upto, end)
        total += level * (upto - at)
        at = upto
    return total


def kept(start, cliff, year1_pct, decay_pct, late_decay_pct=None,
         late_from_year=None) -> float:
    """The share of a year's revenue the erosion curve leaves when the cliff falls at
    ``cliff`` (``cliff_instant``): the year that begins at ``start`` (a calendar year,
    or a base that ends inside one), the time before the cliff whole and the time after
    it on the curve (``_kept_between``).

    For a cliff at the middle of its year, which is how a bare LOE year reads, every
    year after the LOE year takes exactly the level the shape gives it
    (``erosion_factor``), and the LOE year itself takes half the year-one drop: the
    first half before the loss, the second at the year-one level. Before 2026-12-22 the
    LOE year was kept whole, as though every loss fell on 31 December, though the
    erosion file's own measurement has the launch year losing a median 25% of cost
    (audit W3-14). A date earlier in the year takes more of it; Bristol and Pfizer's
    Eliquis, generic from 1 April 2028, takes three quarters (W6-07)."""
    if year1_pct is None or cliff is None:
        return 1.0
    since = start - cliff
    if since + 1.0 <= 0.0:
        return 1.0
    return _kept_between(since, since + 1.0,
                         (year1_pct, decay_pct, late_decay_pct, late_from_year))


def measured_share(cliff: float, first_year: int, measured_end: float, shape: tuple) -> float:
    """What the erosion curve makes of a year's measured periods against the same periods
    a year before, for a cliff at ``cliff`` on sales otherwise flat: one plus the rate a
    growth row struck on those periods would show. One where the cliff comes after them;
    for a small molecule lost on 1 April with nine months measured, 1 - 6/9 x 71%."""
    now = _kept_between(first_year - cliff, measured_end - cliff, shape)
    then = _kept_between(first_year - 1.0 - cliff, measured_end - 1.0 - cliff, shape)
    return now / then if then > 0.0 else 1.0


def shown_from(cliff: float, ratio: float, first_year: int, measured_end: float,
               shape: tuple) -> float:
    """When a cliff on the record at ``cliff`` is read as landing, from what the first
    forecast year's own periods show: ``ratio`` is one plus the rate struck on them.

    Nothing but those periods says whether an uncopied loss has bitten, so they are read
    for how much of it they show. Periods that did not fall have not seen it, and it lands
    when they end (``measured_end``). Periods that fell as far as the curve gives a cliff
    on its date, or further, have seen all of it, and it stands on its date, though no
    earlier than the start of the year: the year before did not fall, or the full years
    would have said so. In between it lands on the day that makes the curve show exactly
    the fall they show (``measured_share``). So the date moves with the rate and never
    jumps: a line worth more with a little growth than with a little decline was the
    step this replaces."""
    if ratio >= 1.0:
        return measured_end
    low, high = max(cliff, float(first_year)), measured_end
    if ratio <= measured_share(low, first_year, measured_end, shape):
        return low
    for _ in range(60):
        middle = (low + high) / 2.0
        if measured_share(middle, first_year, measured_end, shape) < ratio:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


def follow(path: list, years: list, cliff, shape: tuple, opening=None,
           opening_kept: float = 1.0, floor=None, steeper: float = 0.0) -> list:
    """A line through its loss of exclusivity: the path before erosion, ``path``, times
    the share the curve leaves each year (``kept``), against the share it left the base.

    ``opening`` is the reported base the path is grown from and ``opening_kept`` the share
    of its level before the cliff the curve says that base still holds: one for a cliff
    still ahead, less for one the base has begun to carry. A cliff the base carries in
    part is charged only the part to come, so the base is neither read as untouched,
    which charged the fall again, nor as settled, which charged none of what was left.

    ``steeper`` is how much of the reported trend the cliff itself made, the share of
    the base's year that came after it, from nil for a cliff still ahead to one for a
    base wholly after it. Where both the trend and the curve fall in a year, that much of
    the trend's fall is the curve's fall read a second time, so the line takes the
    steeper of the two in place of both to that extent. Where the trend grows it takes
    both, as it always has. ``floor``: a copy on the market, so the line falls at least
    that much in every year the curve itself decays, from eighteen months past the cliff;
    before then the curve holds the line at its year-one level, and forcing a fall there
    as well charged the first year's drop twice. With neither, and nothing in the base,
    this is ``erode`` with a cliff to the day."""
    year1_pct, decay_pct, late_decay_pct, late_from_year = shape
    if cliff is None or year1_pct is None:
        return list(path)
    if not opening_kept or opening_kept <= 0.0:
        # A shape that leaves nothing after the cliff cannot describe a base that sold
        # something: the base is read as untouched and the shape takes the line to nil.
        opening_kept = 1.0
    out, carried = [], 1.0
    before, before_kept = opening, opening_kept
    for year, value in zip(years, path):
        share = kept(year, cliff, year1_pct, decay_pct, late_decay_pct, late_from_year)
        if (steeper or floor) and before and before_kept:
            trend, curve = value / before, share / before_kept
            both = trend * curve
            step = both
            if steeper and trend < 1.0 and curve < 1.0 and both > 0.0:
                step = both * (min(trend, curve) / both) ** min(1.0, steeper)
            if floor and year - cliff >= 1.5:
                step = min(step, 1.0 - floor)
            if both > 0.0 and step != both:
                carried *= step / both
        out.append(value * (share / opening_kept) * carried)
        before, before_kept = value, share
    return out


def regional_split(regions) -> tuple[list[dict], float]:
    """(regions that carry a share, the US share left over). A region without a share,
    or with a share that is not a fraction, cannot be split off and is dropped: its
    revenue stays with the US line and loses exclusivity on the US date, which is what
    happened to every region before this existed. Shares that sum past one are refused
    whole rather than scaled, since scaling would invent a split the filer never gave."""
    usable = [r for r in regions or []
              if r.get("share") is not None and 0.0 < float(r["share"]) <= 1.0]
    total = sum(float(r["share"]) for r in usable)
    if total > 1.0 + 1e-9:
        return [], 1.0
    return usable, max(0.0, 1.0 - total)


def fcff(revenue: list[float], patients: list[float], scalars: dict,
         mode: str, opening: float | None = None,
         growth_investment: float = 0.0, fixed: list | None = None) -> list[dict]:
    """The workbook's P&L per year: COGS, royalties, selling, R&D, tax, NOPAT, less growth
    investment.

    No capex line and no working capital line, matching the reference model: what a
    company spends to keep the plant it has is inside ``other_costs_pct``, which is
    solved against its own free cash flow. What it spends to grow is not, because that
    is not a share of revenue. It is a share of the revenue a year adds, and this takes
    it off the cash of every year that adds any (``growth_investment``). A year that
    grows by nothing is charged nothing, and a year that shrinks is not credited.

    ``sga_pct`` is the selling that moves with revenue and ``fixed`` the selling that does
    not, a dollar amount a year (cost_structure.for_asset and build); the row's ``sga`` is
    both. ``royalty_pct`` is what the product pays others on its sales, royalties and a
    partner's profit share booked in cost of sales alike. ``rd_pct`` is charged only where
    the loader leaves one: since 2026-12-23 a medicine carries none (its company's research
    budget pays for research, and a pipeline product carries its own development), and only
    a line that is not a medicine keeps its own.
    """
    sga = scalars.get("sga_pct") or 0.0
    rd = scalars.get("rd_pct") or 0.0
    tax = scalars.get("tax_rate") or 0.0
    royalty = scalars.get("royalty_pct") or 0.0
    fixed = list(fixed) if fixed is not None else [0.0] * len(revenue)
    # What stands between the three expense lines a filer tags and the cash it actually
    # generates: amortisation of acquired intangibles above all, then restructuring and
    # the rest. Cost of sales, SG&A and R&D are the only expenses in the data sets, and
    # for a company that has bought its pipeline they are not most of its costs. Pfizer's
    # three lines leave a 33.8% cash margin against the 12.8% it has actually earned
    # since the COVID years, so a model without this values it at nearly three times the
    # cash it makes. Zero where a company's filed lines already reconcile to its cash.
    other = scalars.get("other_costs_pct") or 0.0
    invest_rate = scalars.get("growth_investment_pct")
    invest_rate = growth_investment if invest_rate is None else invest_rate
    rows = []
    previous = opening
    for rev, pats, held in zip(revenue, patients, fixed):
        # A one-time course is costed per patient where the seed says what a course
        # costs to make. Where it does not, the company's cost of sales as a share of
        # revenue stands, as it does in every other mode: reading the missing cost as
        # nil gave thirteen vaccines and one-off therapies (mRNA-1403, Menquadfi,
        # Fluzone, bepirovirsen among them) a gross margin of 100%.
        if mode == "one_time" and scalars.get("cogs_per_patient") is not None:
            cogs = scalars["cogs_per_patient"] * pats
        else:
            cogs = (scalars.get("cogs_pct") or 0.0) * rev
        selling = sga * rev + (held or 0.0)
        paid = royalty * rev
        ebit = rev - cogs - paid - selling - rd * rev - other * rev
        taxed = max(0.0, ebit * tax)
        invested = (invest_rate or 0.0) * max(0.0, rev - (previous or 0.0))
        previous = rev
        rows.append({"revenue": rev, "cogs": cogs, "royalty": paid, "sga": selling,
                     "selling_fixed": held or 0.0, "rd": rd * rev,
                     "other": other * rev, "ebit": ebit, "tax": taxed,
                     "growth_investment": invested, "fcff": ebit - taxed - invested})
    return rows


def periods_from(years: list, base_year, midyear: bool = True) -> list:
    """How far each forecast year is from the valuation, in years.

    The distance has to be calendar, not positional. Discounting by position values a
    first year the same whenever it falls, so an asset whose phase 3 trials read out in
    2028 and which cannot sell anything until 2029 was worth exactly what it would be
    worth selling next year. Every pipeline asset in the book was priced that way, and
    they are the ones the mistake flatters, because a marketed product starts next year
    anyway and is unaffected either way.

    ``base_year`` is the last completed year, so a forecast opening the year after it
    sits half a year out on the mid-year convention, which is where it sat before.
    """
    offset = 0.5 if midyear else 1.0
    return [(y - base_year) - 1 + offset for y in years]


def discount(values: list[float], rate: float, midyear: bool = True,
             periods: list = None) -> list[float]:
    """Present values, mid-year convention by default (periods 0.5, 1.5, ...).

    ``periods`` overrides the positional default with the real distance to each year.
    """
    offset = 0.5 if midyear else 1.0
    if periods is None:
        periods = [i + offset for i in range(len(values))]
    return [v / (1.0 + rate) ** p for v, p in zip(values, periods)]


def terminal_value(last_fcff: float, growth: float, rate: float,
                   periods: float) -> tuple[float, float]:
    """(terminal value, its present value), zero-growth perpetuity included.

    Discounted at the final mid-year period, matching the workbook.
    """
    if rate - growth <= 0:
        return 0.0, 0.0
    tv = last_fcff * (1.0 + growth) / (rate - growth)
    return tv, tv / (1.0 + rate) ** periods


def continue_decline(path: list[float], opening, tail: float) -> list[float]:
    """A line that goes on falling: each year changes by what ``path`` changes by, or by
    the tail rate where the path falls slower than that or rises.

    For a product whose cliff is behind it with a competitor on the market. The path is
    the reported trend fading to nil, which carries a steep fall for its first years and
    then stops; a brand with a generic against it does not stop. ``opening`` is what the
    line sold in the year before the path starts; with none, the first year stands as the
    path has it and the tail takes hold from the second.
    """
    out, before, level = [], opening, opening
    for value in path:
        if before:
            level = level * (1.0 + min(value / before - 1.0, -tail))
        else:
            level = value
        out.append(level)
        before = value
    return out


def negotiated_keep(year: int, cliff, shape: tuple, cut: float) -> float:
    """The share of a year's US revenue a negotiated Medicare price leaves, where the price
    applies until the line's loss of exclusivity at ``cliff`` (``cliff_instant``) and not
    after it: ``cut`` taken off the part of the year's revenue earned before the cliff.
    A year wholly before it keeps ``1 - cut``, one wholly after keeps all of it, and the
    cliff's own year is cut on the months before the loss in proportion to what they
    earned (``kept`` gives the year's level on the curve). No cliff, the cut every year.

    A marketed generic or biosimilar ends the selection (42 U.S.C. 1320f-1(c)), and the
    erosion curve, measured on filers' net revenue lines after their loss, carries the
    line from there: cutting both would charge the Medicare price twice (roadmap R8)."""
    if not cut:
        return 1.0
    if cliff is None:
        return 1.0 - cut
    before = min(1.0, max(0.0, cliff - year))
    if before <= 0.0:
        return 1.0
    whole = kept(year, cliff, *shape) if shape and shape[0] is not None else 1.0
    return 1.0 - cut * (min(1.0, before / whole) if whole > 0.0 else 1.0)


def negotiated_keeps(years: list, from_year: int, cut: float, cliff=None,
                     shape: tuple = (None, None, None, None)) -> list:
    """``negotiated_keep`` for each of ``years``, every year before ``from_year`` whole."""
    return [1.0 if year < int(from_year) else negotiated_keep(year, cliff, shape, cut)
            for year in years]


def _past_horizon(growth: float, last_year: int, cliff: float, shape: tuple, floor,
                  upto: int, held=None, lift=None) -> list:
    """[the line in each of the ``upto`` years after ``last_year``, against the final
    year] for a cliff at ``cliff`` (``cliff_instant``): growth up to the year the cliff
    falls in, then the curve from where the final year stands on it (``kept``), never
    falling slower than ``floor`` past the cliff where a copy is selling. The year-by-
    year form of ``terminal_multiple``'s closed forms, for a cliff placed to the day.
    ``held``: a line past its date with nothing copying it yet, which falls as a held
    line does until the cliff (held_step). ``lift``: a negotiated Medicare price cut the
    final year by that much on its months before the cliff; it goes on until the cliff
    and is lifted from it (``negotiated_keep``), so a cliff past the horizon is not
    charged the price after it."""
    year1_pct, decay_pct, late_decay_pct, late_from_year = shape
    cliff_year = math.ceil(cliff) - 1
    level, out = 1.0, []
    before = kept(last_year, cliff, year1_pct, decay_pct, late_decay_pct, late_from_year)
    at_end = negotiated_keep(last_year, cliff, shape, lift) if lift else 1.0
    for j in range(1, upto + 1):
        year = last_year + j
        share = kept(year, cliff, year1_pct, decay_pct, late_decay_pct, late_from_year)
        step = share / before if before else 0.0
        if year <= cliff_year:
            step *= (1.0 + (growth or 0.0)) * held_step(year, held, cliff)
        if floor and year - cliff >= 1.5:
            step = min(step, 1.0 - floor)
        level *= step
        before = share
        out.append(level * (negotiated_keep(year, cliff, shape, lift) / at_end
                            if lift and at_end > 0.0 else 1.0))
    return out


def _peak(inputs: dict) -> float | None:
    """The product's size for the chance of a copy, in millions of dollars: the largest of
    its reported full years, its reported base, and a stated ceiling or published peak.
    What it has sold or is said to reach, never the forecast's own path, so neither a
    growth rate nor a price moves the chance and a product the levers make larger is
    never worth less for it. The measurement read the largest reported year in dollars,
    so a filer's own currency is converted at ``usd_per_unit`` (Novo's kroner made its
    products seven times their size before 2026-12-22); None where no rate is stored for
    it. Inputs with no rate given are in dollars."""
    scalars = inputs.get("scalars") or {}
    sizes = [a.get("value") or 0.0 for a in inputs.get("actuals") or []
             if a.get("period") == "FY"]
    sizes += [float(scalars[key]) for key in ("base_revenue", "revenue_ceiling_musd",
                                              "peak_revenue_musd")
              if scalars.get(key) is not None]
    per_unit = inputs.get("usd_per_unit", 1.0)
    if per_unit is None:
        return None
    return max(sizes + [0.0]) * float(per_unit)


def _entry_rate(row, peak) -> float:
    """The chance a year of a copy for a product of this size: rising in a straight line
    from nil at the row's ``from_peak_musd`` to its ``hazard`` at ``full_peak_musd``, so a
    product that grows is never worth less for it. A row without the two sizes (as part 1
    wrote one) is the same for all, and a product whose size cannot be put in dollars
    takes the rate for all sizes together (``pooled_hazard``)."""
    if not row:
        return 0.0
    hazard = float(row.get("hazard") or 0.0)
    if peak is None:
        return float(row.get("pooled_hazard") or hazard)
    low, high = row.get("from_peak_musd"), row.get("full_peak_musd")
    if low is None or high is None or float(high) <= float(low):
        return hazard
    return hazard * min(1.0, max(0.0, (peak - float(low)) / (float(high) - float(low))))


def held_step(year: int, held, cliff=None) -> float:
    """What a line past its loss of exclusivity with nothing copying it keeps of its own
    path from the year before ``year`` to ``year`` (data/held_lines.csv, R6b part 2).

    ``held`` is {"from": its date (cliff_instant), "start": the forecast's first year,
    "fade": the years its growth fades over, "rate": the fall a year on top of the path}.
    The fall is charged on the share of the year after the date and, where a copy comes
    at ``cliff``, before it, from where the erosion curve takes the line. It phases in as
    the growth fades, from nil in the first forecast year, so a line long past its date
    keeps its reported trend near term and its growth fades to the measured fall rather
    than to nil (audit W3-11); a date ahead lets the fall in from the date, wholly once
    the growth has faded. One where nothing is held."""
    if not held or not held.get("rate"):
        return 1.0
    fade = float(held.get("fade") or 0.0)
    phase = 1.0 if fade <= 0.0 else min(1.0, max(0.0, (year - float(held["start"])) / fade))
    after = min(1.0, max(0.0, year + 1.0 - float(held["from"])))
    before = 1.0 if cliff is None else min(1.0, max(0.0, cliff - year))
    return 1.0 - float(held["rate"]) * phase * after * before


def held_levels(years: list, held, cliff=None) -> list:
    """The share of its own path a held line keeps in each of ``years``, from the first
    (``held_step`` run on): every one where nothing is held."""
    out, level = [], 1.0
    for year in years:
        level *= held_step(year, held, cliff)
        out.append(level)
    return out


def _held(path: list, years: list, held, cliff=None) -> list:
    """``path`` as a held line keeps it (``held_levels``)."""
    if not held:
        return list(path)
    return [value * k for value, k in zip(path, held_levels(years, held, cliff))]


def _awaiting(path: list, years: list, chances: list, none: float, shape: tuple,
              negotiated, loe_year, held=None) -> tuple:
    """(expected series, terminal parts) for a line that may lose its market in any of a
    run of years: each year's chance times the line with its cliff in that year, plus the
    chance none comes times the line held. The parts carry each cliff past the horizon,
    so the terminal value is the same expectation (R6b). Until a copy comes, if one ever
    does, the line falls as a held line does (``held``, held_step), and the curve takes it
    from there. ``negotiated``: a Medicare negotiated price ({from_year, cut}) that runs
    until each cliff and not after it, and for ever on the chance none comes."""
    total, parts = [0.0] * len(path), []
    keep = {"held": held} if held else {}
    lift = {"lift": negotiated["cut"]} if negotiated else {}
    for chance, cliff in chances:
        series = follow(_held(path, years, held, cliff), years, cliff, shape)
        if negotiated:
            series = [value * k for value, k in zip(series, negotiated_keeps(
                years, negotiated["from_year"], negotiated["cut"], cliff, shape))]
        series = [chance * value for value in series]
        total = [a + b for a, b in zip(total, series)]
        parts.append((series, loe_year, False, None, {"cliff": cliff, **keep, **lift}))
    kept_on = [none * value for value in _held(path, years, held)]
    if negotiated:
        kept_on = [value * k for value, k in zip(kept_on, negotiated_keeps(
            years, negotiated["from_year"], negotiated["cut"]))]
    total = [a + b for a, b in zip(total, kept_on)]
    parts.append((kept_on, loe_year, True, None, keep))
    return total, parts


def _schedule_middle(schedule) -> int | None:
    """The year since approval by which half a generic schedule's first generics had
    come (data/generic_entry.csv), or None where there is no schedule."""
    shares = {int(k): float(v) for k, v in ((schedule or {}).get("share") or {}).items()}
    total = sum(v for v in shares.values() if v > 0)
    if not total:
        return None
    running = 0.0
    for k in sorted(shares):
        running += max(0.0, shares[k]) / total
        if running >= 0.5:
            return k
    return max(shares)


def _generic_median(chances: list):
    """The year by which half a generic schedule has come."""
    running = 0.0
    for p, at in chances:
        running += p
        if running >= 0.5:
            return math.floor(at)
    return math.floor(chances[-1][1]) if chances else None


def _dated(date, year: int) -> float:
    """The cliff for a region: its own day where the date given is in its year, else the
    middle of the year (cliff_instant)."""
    if date and str(date)[:4] == str(year):
        found = cliff_instant(date)
        if found is not None:
            return found
    return year + 0.5


def _still_falling(since: float, window) -> float:
    """The share of a line ``since`` years past its cliff that still goes on down the
    erosion curve; the rest holds. All of it well inside the curve's steep years, none
    once they are over, and a smooth hand-over across the year either side of where the
    engine has always put their end for a loss in the middle of its year (``window``
    years after the LOE year, so half a year less after the loss), so a line's value
    moves with its date rather than jumping when the date ages past them. With no steep
    years on file, none: the line holds, as every line past its date did before
    2026-12-22."""
    if not window:
        return 0.0
    x = (since - (window - 1.5)) / 2.0
    if x <= 0.0:
        return 1.0
    if x >= 1.0:
        return 0.0
    return 1.0 - x * x * (3.0 - 2.0 * x)


def _after_share(base_end: float, cliff) -> float:
    """The share of the base's year that came after the cliff: nil for a cliff at or after
    the base's end, one for a base wholly after it."""
    if cliff is None:
        return 0.0
    return min(1.0, max(0.0, base_end - cliff))


def _cliff_extra(cliff, floor=None) -> dict:
    """What a terminal part needs beyond its LOE year: the cliff to the day
    (``cliff_instant``) and, where a copy is selling, the least it falls a year. Empty
    where the part has no cliff."""
    if cliff is None:
        return {}
    return {"cliff": cliff, **({"floor": floor} if floor else {})}


def _held_horizon(held, last_year: int) -> int:
    """How many years past ``last_year`` a held line's fall is still phasing in."""
    settled = max(float(held["from"]),
                  float(held["start"]) + float(held.get("fade") or 0.0))
    return max(1, math.ceil(settled - int(last_year)) + 1)


def terminal_multiple(growth: float, rate: float, last_year: int, loe_year=None,
                      in_base: bool = True, year1_pct=None, decay_pct=None,
                      late_decay_pct=None, late_from_year=None, tail=None,
                      cliff=None, floor=None, held=None, lift=None) -> float:
    """What one unit of the final year's cash flow is worth at the end of that year, once
    the product's own loss of exclusivity is carried past the horizon.

    A zero-growth perpetuity of the final year is right for a product with no cliff
    ahead of it. It is wrong for one the horizon ends inside: Keytruda's forecast stops in
    2035, seven years into a US erosion running at 20% a year, and a flat perpetuity
    froze that tail at its 2035 level for ever, $20.4bn of Merck's value. So the multiple
    follows the same curve the forecast does. A product already eroding keeps decaying;
    one whose LOE falls after the horizon runs flat to it, takes the year-one drop, and
    then decays. A product with no LOE, a cliff in the base, or no erosion shape keeps
    the perpetuity.

    ``cliff`` places the cliff to the day (``cliff_instant``), as every build does from
    2026-12-22, a line whose cliff is behind its base and which goes on down the curve
    among them; ``floor`` is the least it falls a year past the cliff where a copy is
    selling. The stream is then carried year by year until the curve is on its last
    rate, and that rate for ever after. Without ``cliff`` the LOE year is whole, as it
    was.

    ``held``: a line past its date with nothing copying it (held_step). Without a cliff
    it grows and falls as it does in the forecast until its fall has phased in, and then
    changes at that fall for ever, never the flat perpetuity (R6b part 2); with one it
    falls so until the cliff.

    ``lift``: the cut a negotiated Medicare price takes off a year before the cliff
    (``_past_horizon``). The final year carries it, and from the cliff on it is lifted,
    since a generic or biosimilar ends the price. Without a cliff the price runs on with
    the line and nothing is lifted.
    """
    if tail:
        # A cliff behind the product with a competitor selling: the stream falls at the
        # tail rate for ever, from the final year.
        return (1.0 - tail) / (rate + tail)
    if rate - growth <= 0:
        return 0.0
    flat = (1.0 + growth) / (rate - growth)
    if held and held.get("rate") and cliff is None:
        upto = _held_horizon(held, last_year)
        level, total = 1.0, 0.0
        for j in range(1, upto + 1):
            level *= (1.0 + growth) * held_step(int(last_year) + j, held)
            total += level / (1.0 + rate) ** j
        last = (1.0 + growth) * (1.0 - float(held["rate"]))
        return total + level / (1.0 + rate) ** upto * last / (1.0 + rate - last)
    if (loe_year is None and cliff is None) or in_base or year1_pct is None:
        return flat
    if cliff is not None:
        shape = (year1_pct, decay_pct, late_decay_pct, late_from_year)
        upto = max(1, math.ceil(cliff) - int(last_year)) + int(late_from_year or 1) + 2
        stream = _past_horizon(growth, int(last_year), cliff, shape, floor, upto, held,
                               lift)
        total = sum(level / (1.0 + rate) ** j for j, level in enumerate(stream, 1))
        last = 1.0 - late_rate(decay_pct, late_decay_pct)
        if floor:
            last = min(last, 1.0 - floor)
        return total + stream[-1] / (1.0 + rate) ** upto * last / (1.0 + rate - last)
    decay = decay_pct or 0.0
    switch = int(late_from_year) if late_from_year else None
    if last_year > loe_year:
        # Already eroding at the horizon. The years still on the steep rate are carried
        # one by one and the slower rate takes the stream from there.
        since = int(last_year) - int(loe_year)
        # The first year past the horizon is itself on the early rate while the switch is
        # still ahead, so one early year fewer remains after it: erode() steps the early
        # rate while since < switch. Counting it twice took an extra early-rate year off
        # every product whose forecast ends a year or two past its LOE.
        early_years = max(0, switch - 2 - since) if switch and since + 1 < switch else 0
        first = (1.0 - decay) if not switch or since + 1 < switch \
            else (1.0 - late_rate(decay_pct, late_decay_pct))
        return decaying_pv(first, rate, decay_pct, late_decay_pct, early_years)
    step = (1.0 + growth) / (1.0 + rate)
    n = int(loe_year) - int(last_year)
    before = sum(step ** k for k in range(1, n + 1))
    # The cliff lands after the horizon: the year-one drop, then the same two stages.
    tail = decaying_pv(1.0 - year1_pct, rate, decay_pct, late_decay_pct,
                       max(0, switch - 2) if switch else 0)
    return before + step ** n * tail


def terminal_path(growth: float, last_year: int, loe_year=None, in_base: bool = True,
                  year1_pct=None, decay_pct=None, late_decay_pct=None,
                  late_from_year=None, years=None, tail=None, cliff=None,
                  floor=None, held=None, lift=None) -> dict:
    """{year: revenue as a share of the final year's} for each year after ``last_year``:
    the stream ``terminal_multiple`` discounts, year by year. A product with no cliff
    ahead runs on at its growth; one the horizon ends inside keeps decaying, on the early
    rate and then the late one; one whose LOE falls later runs flat to it at its growth,
    takes the year-one drop, then decays the same two stages. Discounted at the rate,
    the path sums to the multiple, which is what lets the future pipeline's room carry a
    product past its forecast exactly as the product's own value does. ``cliff``,
    ``floor``, ``held`` and ``lift`` are ``terminal_multiple``'s."""
    out = {}
    years = [y for y in (years or []) if y > int(last_year)]
    g = growth or 0.0
    if tail:
        return {y: (1.0 - tail) ** (y - int(last_year)) for y in years}
    if held and held.get("rate") and cliff is None:
        level = 1.0
        for y in range(int(last_year) + 1, max(years, default=int(last_year)) + 1):
            level *= (1.0 + g) * held_step(y, held)
            if y in years:
                out[y] = level
        return out
    if (loe_year is None and cliff is None) or in_base or year1_pct is None:
        return {y: (1.0 + g) ** (y - int(last_year)) for y in years}
    if cliff is not None:
        if not years:
            return {}
        stream = _past_horizon(g, int(last_year), cliff,
                               (year1_pct, decay_pct, late_decay_pct, late_from_year),
                               floor, max(years) - int(last_year), held, lift)
        return {y: stream[y - int(last_year) - 1] for y in years}
    decay = decay_pct or 0.0
    late = late_rate(decay_pct, late_decay_pct)
    switch = int(late_from_year) if late_from_year else None

    def stages(first: float, early_years: int, j: int) -> float:
        # The j-th year of a stream that starts at ``first``: the early rate for
        # ``early_years`` years, then the late rate (decaying_pv's own steps).
        if j <= early_years:
            return first * (1.0 - decay) ** (j - 1)
        return first * (1.0 - decay) ** early_years * (1.0 - late) ** (j - 1 - early_years)

    if int(last_year) > int(loe_year):
        since = int(last_year) - int(loe_year)
        early_years = max(0, switch - 2 - since) if switch and since + 1 < switch else 0
        first = (1.0 - decay) if not switch or since + 1 < switch else (1.0 - late)
        for y in years:
            out[y] = stages(first, early_years, y - int(last_year))
        return out
    n = int(loe_year) - int(last_year)
    early_years = max(0, switch - 2) if switch else 0
    for y in years:
        k = y - int(last_year)
        out[y] = ((1.0 + g) ** k if k <= n
                  else (1.0 + g) ** n * stages(1.0 - year1_pct, early_years, k - n))
    return out


# --- the whole build --------------------------------------------------------

_PERIOD_ORDER = {"Q1": 1, "H1": 2, "Q2": 2, "Q3": 3, "Q4": 4}


def filed_figure(row: dict) -> str:
    """A reported period's figure in words: what the filer printed and, where the engine
    reads it at other exchange rates (exchange_basis), what that comes to."""
    filed = row.get("reported")
    if filed is None:
        return f"{row['value']:,.0f}mm"
    return f"{filed:,.0f}mm as filed, {row['value']:,.0f}mm at today's exchange rates"


def latest_run_rate(actuals) -> tuple:
    """(annualised revenue, label) from the latest reported quarter, or the latest half
    where no quarter is on file. (None, None) where neither is. A quarter is taken over
    a half ending on the same date, since it is the more recent pace."""
    periods = [a for a in actuals or []
               if a.get("period") in _PERIOD_ORDER and a.get("value")]
    if not periods:
        return None, None
    latest = max(periods, key=lambda a: (a["fiscal_year"], _PERIOD_ORDER[a["period"]],
                                         a["period"].startswith("Q")))
    factor = 2 if latest["period"] == "H1" else 4
    return (latest["value"] * factor,
            f"{latest['period']} {latest['fiscal_year']} of {filed_figure(latest)}, "
            f"annualised")


# Roadmap R5, audit W6-06. A growing marketed line with no ceiling is carried by its
# trailing growth rate, faded over the analogue median, to a peak nothing about its own
# market sets: Bristol Myers' Camzyos, Breyanzi, Sotyktu and Cobenfy came out at three to
# five times their 2026 pace. Past this multiple of the latest annualised quarter a line
# needs a ceiling (sourced, or sized on a population) or a population build; until it has
# one it is held at the multiple, and the line says so.
CEILING_RULE_MULTIPLE = 2.5
# A latest period under this share of the one of the same kind before it is read as
# partial or mis-tagged rather than as the line's pace: Kesimpta's third quarter of 2026
# was on file at $1mm after $1,424mm, Libtayo's at $202mm after $489mm.
RUN_RATE_DROP = 0.5


def rule_run_rate(actuals) -> tuple:
    """(annualised revenue, label, note) the ceiling rule reads its pace from: the latest
    quarter, or the latest half where no quarter is on file, as ``latest_run_rate``. A
    latest period under ``RUN_RATE_DROP`` of the period of the same kind before it reads
    as partial or mis-tagged, so the one before is read instead and ``note`` says why.
    (None, None, None) where nothing is on file."""
    periods = [a for a in actuals or []
               if a.get("period") in _PERIOD_ORDER and a.get("value")]
    if not periods:
        return None, None, None

    def order(a):
        return (a["fiscal_year"], _PERIOD_ORDER[a["period"]], a["period"].startswith("Q"))
    latest = max(periods, key=order)
    kind = latest["period"].startswith("Q")
    earlier = sorted((a for a in periods if a["period"].startswith("Q") == kind
                      and order(a) < order(latest)), key=order)
    chosen, note = latest, None
    if earlier and latest["value"] < RUN_RATE_DROP * earlier[-1]["value"]:
        chosen = earlier[-1]
        note = (f"the latest period on file, {latest['period']} {latest['fiscal_year']} "
                f"of {filed_figure(latest)}, is under half the one before it, so it "
                f"reads as partial or mis-tagged and {chosen['period']} "
                f"{chosen['fiscal_year']} is read instead")
    factor = 2 if chosen["period"] == "H1" else 4
    return (chosen["value"] * factor,
            f"{chosen['period']} {chosen['fiscal_year']} of {filed_figure(chosen)}, "
            "annualised", note)


def ceiling_rule(inputs: dict, scalars: dict, base: float, growth, years: list,
                 fade_years: int, first_step: float = 1.0, loe_year=None) -> dict:
    """Whether a marketed line's own growth, faded, carries it past
    ``CEILING_RULE_MULTIPLE`` times its latest annualised quarter with nothing to bound
    it (roadmap R5, audit W6-06).

    ``status`` is one of: ``ceiling stated`` (the seed bounds it), ``waived`` (the seed
    states ``revenue_ceiling_waived`` with its reason), ``not growing``, ``no run rate``
    (no quarter or half on file), ``within`` (the faded path stays inside the multiple)
    and ``held`` (it does not, and the approved business is held at ``held_at``, the
    multiple times the run rate). ``implied_peak`` is the approved business grown with no
    bound, to its loss of exclusivity where one is ahead in the window, before erosion and
    before any layer: what the growth rate alone says the line reaches. Every figure is in
    the filer's currency, millions."""
    rate, label, rate_note = rule_run_rate(inputs.get("actuals"))
    out = {"multiple": CEILING_RULE_MULTIPLE, "status": None, "run_rate": rate,
           "run_rate_label": label, "run_rate_note": rate_note, "implied_peak": None,
           "ratio": None, "held_at": None, "note": None}
    if base is not None and growth is not None and years:
        unbound = grown_revenue(base, growth, len(years),
                                fade_to=scalars.get("terminal_growth_pct"),
                                fade_years=fade_years, ceiling=None, first_step=first_step)
        window = [r for y, r in zip(years, unbound)
                  if loe_year is None or y <= int(loe_year)] or unbound
        out["implied_peak"] = max(window)
        if rate:
            out["ratio"] = out["implied_peak"] / rate
    if scalars.get("revenue_ceiling_musd") is not None:
        out["status"] = "ceiling stated"
    elif scalars.get("revenue_ceiling_waived"):
        out["status"] = "waived"
    elif not growth or growth <= 0:
        out["status"] = "not growing"
    elif not rate:
        out["status"] = "no run rate"
    elif out["ratio"] is None or out["ratio"] <= CEILING_RULE_MULTIPLE:
        out["status"] = "within"
    else:
        out["status"] = "held"
        out["held_at"] = CEILING_RULE_MULTIPLE * rate
        out["note"] = (
            f"no ceiling is stated, and {growth:+.1%} growth faded over {fade_years} years "
            f"would carry the approved business to {out['implied_peak']:,.0f}mm, "
            f"{out['ratio']:.1f} times its latest run rate ({label}"
            + (f"; {rate_note}" if rate_note else "") + "), so it is held at "
            f"{out['held_at']:,.0f}mm, {CEILING_RULE_MULTIPLE:g} times that run rate, "
            "until a sourced ceiling or a population build is entered (roadmap R5, audit "
            "W6-06)")
    return out


def fell_since(actuals, loe_year) -> bool | None:
    """Whether the reported revenue shows a cliff: True where any full year from the LOE
    year on is below the year before it, False where every such year held or rose, None
    where no full year from the LOE year on has the year before it on file to compare.

    The LOE year itself counts, since a date early in a year shows in that year's
    revenue. Quarters are left out: a quarter against a full year is not a fall."""
    full = {int(a["fiscal_year"]): a["value"] for a in actuals or []
            if a.get("period") == "FY" and a.get("value") is not None
            and a.get("fiscal_year") is not None}
    pairs = [(full[year - 1], full[year]) for year in sorted(full)
             if year >= int(loe_year) and year - 1 in full]
    if not pairs:
        return None
    return any(now < before for before, now in pairs)


def cliff_window(inputs: dict, late_from_year=None) -> int | None:
    """How many years past an LOE on file a cliff must have shown in the reported revenue
    before it is read as in the base without that evidence: the erosion shape's own
    ``late_from_year``, the year its steep fall is over. A shape with none (the biologic
    and unknown rows) takes the earliest the curated shapes carry, the small-molecule
    row's four years, measured on CMS Part D brands four to eight years past their US
    LOE. None where no curated shape carries one."""
    if late_from_year:
        return int(late_from_year)
    found = [int(row["late_from_year"])
             for row in (inputs.get("erosion_defaults") or {}).values()
             if row.get("late_from_year") not in (None, "")]
    return min(found) if found else None


def past_cliff_fade(inputs: dict, first_year: int):
    """(fade years, note) for a product whose loss of exclusivity is at least the
    measurement's span behind the year its forecast is grown from, or None.

    The climb fade is measured on drugs before their peak. A product a decade off
    exclusivity is not climbing, and its recent growth runs out in a few years on the
    products that had any (``growth_analogues.past_cliff``). Only where the asset's fade
    is not the analyst's own, and only on a loss the record or the statutory default puts
    in the past: a stated LOE ahead of the forecast is a cliff still to come.

    And only where the cliff happened: a generic or biosimilar is on the US market or its
    launch is on file. The measurement is of products that fell; a product whose term
    lapsed with nothing copying it (Botox, Orencia) never had a cliff, and the research
    on the off-patent tail found such products hold, so its own fade stands."""
    measured = inputs.get("past_cliff_fade")
    if not measured or measured.get("median") is None or inputs.get("fade_stated"):
        return None
    loe = inputs.get("loe") or {}
    if not (inputs.get("competitor") or loe.get("observed")):
        return None
    year = loe.get("year")
    known_past = bool(loe.get("in_base")) and year is None
    if year is None and not known_past:
        if (inputs.get("scalars") or {}).get("loe_year"):
            return None
        defaults = inputs.get("loe_defaults") or {}
        default = defaults.get(inputs.get("modality") or "") or defaults.get("unknown")
        approved = inputs.get("approval_year")
        if not (default and default.get("years_from_launch") and approved):
            return None
        year = int(approved) + int(default["years_from_launch"])
    after = int(measured.get("after_years") or 0)
    if not known_past and (first_year - 1) - int(year) < after:
        return None
    fade = int(math.floor(float(measured["median"]) + 0.5))
    when = "already past" if known_past else str(int(year))
    return fade, (f"exclusivity was lost {when}, {after} or more years before the "
                  f"forecast, so its growth fades over {fade} years, as growth did on "
                  f"products that far past their cliff ({measured.get('source') or 'measured'}), "
                  "not over the climb to a peak")


# The small-molecule row is measured on oral brands; this one on everything else.
NON_ORAL_SMALL_MOLECULE = "small molecule (non-oral)"


def erosion_default(inputs: dict):
    """(default row, what it was chosen for) from the curated erosion file: the
    modality's row, or the "unknown" row where no modality is on file. A product with
    an LOE inside the window and no modality eroded at nothing, so Gardasil ran flat
    through its own cliff.

    A small molecule whose RxNorm names say it is not taken by mouth (dose_route) takes
    the non-oral row: Part D brands kept 0.41 of their cost in the first full year after
    a generic launch against 0.245 for an oral brand, since a pharmacist substitutes a
    tablet automatically and an inhaler, a pen or a cream rarely."""
    defaults = inputs.get("erosion_defaults") or {}
    modality = inputs.get("modality")
    if (modality == "small molecule" and inputs.get("route") == "non-oral"
            and defaults.get(NON_ORAL_SMALL_MOLECULE)):
        return defaults[NON_ORAL_SMALL_MOLECULE], "small molecule, non-oral route"
    if modality and defaults.get(modality):
        return defaults[modality], modality
    if defaults.get("unknown"):
        return defaults["unknown"], "modality not on file"
    return None, None


def selling_fixed(scalars: dict, inputs: dict, years: list, revenue: list, opening,
                  loe_year, in_base) -> list:
    """The fixed part of a product's selling, a dollar amount for each forecast year.

    ``selling_fixed_pct`` (cost_structure.for_asset) is the share of its revenue at its base
    that a product's selling does not move with: on a product on sale its revenue in the
    year before the window (its reported base), on a launch its own peak, and on a product
    on sale from a company still launching (``selling_base`` "peak") its own peak too.
    Held in real terms at expected inflation (``inputs["inflation"]``) and, after the loss of
    exclusivity, kept at ``fixed_taper`` a year (halving). A launch carries it from its first
    year of sales; the year before is launch preparation, in its development (dev_costs).
    So a launch year shows the loss a launch makes, and a product's margin widens as it
    grows and narrows as it shrinks, which a ratio of revenue cannot do (audit W4-04)."""
    zeros = [0.0] * len(years)
    share = scalars.get("selling_fixed_pct") or 0.0
    if not share or not years or not revenue:
        return zeros
    inflation = inputs.get("inflation") or 0.0
    taper = inputs.get("fixed_taper")
    taper = 0.5 if taper is None else taper
    if inputs.get("is_marketed") is False or scalars.get("selling_base") == "peak":
        base = max(revenue)
        if base <= 0:
            return zeros
        base_at = years[revenue.index(base)]
        start = next(y for y, r in zip(years, revenue) if r > 0)
    else:
        base = opening if (opening or 0.0) > 0 else next((r for r in revenue if r > 0), 0.0)
        if base <= 0:
            return zeros
        base_at, start = years[0] - 1, years[0]
    if in_base:
        cliff = max(loe_year, years[0] - 1) if loe_year is not None else years[0] - 1
    else:
        cliff = loe_year
    out = []
    for year in years:
        if year < start:
            out.append(0.0)
            continue
        level = share * base * (1.0 + inflation) ** (year - base_at)
        if cliff is not None and year > cliff:
            level *= taper ** (year - cliff)
        out.append(level)
    return out


def development_cost(inputs: dict, scalars: dict, probability, rate, base_year,
                     years: list, revenue: list, fixed: list | None) -> dict | None:
    """The development a pipeline product still has to spend, at the chance it is alive to
    spend it, after tax: dev_costs.tree priced at the product's own discount rate to the
    valuation anchor. {schedule, pre_gate, post_gate, alive, stages, basis, pv_pre,
    pv_post, pv, launch_year}, or None for a product on sale, one with no stage left, no
    launch in its window or no chance of approval."""
    dev = inputs.get("development")
    if (not dev or inputs.get("is_marketed") is not False or base_year is None
            or not probability or rate is None):
        return None
    launch = next((y for y, r in zip(years, revenue) if r > 0), None)
    if launch is None:
        return None
    prep = fixed[years.index(launch)] if (fixed and launch in years) else 0.0
    import dev_costs
    tree = dev_costs.tree(dev, probability, launch, int(base_year),
                          inflation=inputs.get("inflation") or 0.0,
                          usd_per_unit=inputs.get("usd_per_unit"), prep=prep,
                          high=bool(inputs.get("development_high")))
    if not tree:
        return None
    keep = 1.0 - (scalars.get("tax_rate") or 0.0)
    pre = dev_costs.present_value(tree["pre_gate"], rate, int(base_year)) * keep
    post = dev_costs.present_value(tree["post_gate"], rate, int(base_year)) * keep
    return {**tree, "pv_pre": pre, "pv_post": post, "pv": pre + post,
            "tax_rate": scalars.get("tax_rate") or 0.0, "launch_year": launch,
            "prep": prep}


def leg_value(built: dict, q, decision: bool = False, letter: bool | None = None) -> float | None:
    """What an asset is worth at approval odds ``q``: its NPV at those odds less its
    development, the stage before the next gate in full (spent whichever way it reads)
    and the stages after it in proportion to ``q`` (spent only on the way to approval).
    At today's odds it is the rNPV; across a gate's two legs it averages back to it
    exactly, as NPV times a probability did before development was charged.

    ``decision``: the gate is the regulator's decision (R7). Its success leg is approval
    on the first cycle, at the launch the forecast gives; its failure leg is a complete
    response letter, after which the odds are the chance of approval after one and the
    launch is the letter's delay later, with the extra review cycle spent. The two legs
    average back to the rNPV exactly at the gate's own odds, pos times the first cycle's
    share (approval_tree). ``letter`` names the leg priced: False the first cycle, True the
    letter's branch (whose odds can be one too, where approval is certain in the end).
    Without it the value is at odds ``q`` on today's timing, as a band or a held step is."""
    if q is None:
        return None
    dev = built.get("development") or {}
    now = built.get("pos") or 0.0
    post = dev.get("pv_post") or 0.0
    tree = built.get("approval_tree") or {}
    if decision and letter is not None and tree.get("npv_after_crl") is not None:
        first = not letter
        npv = tree["npv_first_cycle"] if first else tree["npv_after_crl"]
        post -= dev.get("pv_extra_cycle") or 0.0
        extra = 0.0 if first else (tree.get("extra_cycle_if_letter") or 0.0)
        return (npv * q - (dev.get("pv_pre") or 0.0)
                - (post * q / now if now else 0.0) - extra
                + (built.get("alone_value") or 0.0))
    # A layer approved without the lead (_with_alone_layers) is worth the same on either
    # leg of the lead's gate, so it rides on both.
    return (built["npv"] * q - (dev.get("pv_pre") or 0.0)
            - (post * q / now if now else 0.0) + (built.get("alone_value") or 0.0))


# --- the approval tree ---------------------------------------------------------

def readout_slip(inputs: dict) -> tuple:
    """(the chance the next readout slips a year before it reads out, years to it).

    The book's own registry record (data/readout_slips.csv): a Phase 3 study's primary
    completion moved a year or more 0.067 times a trial-year at risk, a Phase 2's 0.079,
    so the chance is 1 - exp(-rate x years left). Only where the launch waits on a
    readout (``readout_due``, set where no decision is pending), measured from the
    book's own date (``as_of``), so a value moves only when the book does."""
    due, as_of = inputs.get("readout_due"), inputs.get("as_of")
    rates = inputs.get("slip_rates") or {}
    rate = rates.get(SLIP_PHASE.get(inputs.get("phase") or "", ""))
    if not (due and as_of and rate):
        return 0.0, None
    import datetime as _dt
    try:
        years = (_dt.date.fromisoformat(str(due)[:10])
                 - _dt.date.fromisoformat(str(as_of)[:10])).days / 365.25
    except ValueError:
        return 0.0, None
    years = max(0.0, years)
    return 1.0 - math.exp(-rate * years), years


# The registry record's phase each asset phase reads the slip rate of.
SLIP_PHASE = {"Phase 3": "Phase 3", "Phase 2/3": "Phase 3", "Phase 2": "Phase 2",
              "Phase 1/2": "Phase 2"}


def _shifted(inputs: dict, years: int) -> dict:
    """The inputs with the launch ``years`` later: the start year, a ramp midpoint
    written as a calendar year, a layer's own launch and every series an indication
    states by year (a hand series of patients, a capacity) all move with it, so a delay
    never reaches the same calendar uptake sooner (audit W7-11) and never drops the
    first years of a stated path. A stated loss of exclusivity is a patent date and
    stays; a default one is counted from launch."""
    out = dict(inputs)
    out["_branch"] = True
    scalars = dict(inputs.get("scalars") or {})
    scalars["forecast_start_year"] = int(scalars["forecast_start_year"]) + years
    out["scalars"] = scalars
    shifted = []
    for ind in inputs.get("indications") or []:
        entry = dict(ind)
        own = dict(ind.get("scalars") or {})
        mid = own.get("ramp_midpoint_year")
        if mid is not None and mid > 100:
            own["ramp_midpoint_year"] = mid + years
        entry["scalars"] = own
        if entry.get("series"):
            entry["series"] = {key: {int(y) + years: v for y, v in (path or {}).items()}
                               for key, path in entry["series"].items()}
        if entry.get("launch_year"):
            entry["launch_year"] = int(entry["launch_year"]) + years
        shifted.append(entry)
    out["indications"] = shifted
    return out


def approval_weights(first_cycle_share: float, delay: float, slip: float) -> dict:
    """{whole years later: weight} for the launch across the tree's paths: first cycle
    or after a letter (``delay`` years later), each with or without a readout a year
    late (``slip``), a fractional delay split between the two whole years around it."""
    out: dict = {}

    def put(years: float, weight: float) -> None:
        if weight <= 0:
            return
        low = int(math.floor(years))
        frac = years - low
        out[low] = out.get(low, 0.0) + weight * (1.0 - frac)
        if frac > 0:
            out[low + 1] = out.get(low + 1, 0.0) + weight * frac

    s = min(max(first_cycle_share, 0.0), 1.0)
    for late, chance in ((0.0, 1.0 - slip), (1.0, slip)):
        put(late, chance * s)
        put(late + delay, chance * (1.0 - s))
    return out


def _mixed_rows(builds: dict, weights: dict, years: list, years_key: str, rows_key: str):
    """Each year's row (or value) as the weighted sum of the builds' rows that year; a
    build not yet selling that year adds nothing."""
    by = {k: dict(zip(builds[k][years_key], builds[k][rows_key])) for k in weights}
    out = []
    for year in years:
        cells = [(w, by[k].get(year)) for k, w in weights.items()]
        if isinstance(next((c for _w, c in cells if c is not None), 0.0), dict):
            keys = next(c for _w, c in cells if c is not None).keys()
            out.append({key: sum(w * ((c or {}).get(key) or 0.0) for w, c in cells
                                 if isinstance((c or {}).get(key, 0.0), (int, float)))
                        for key in keys})
        else:
            out.append(sum(w * (c or 0.0) for w, c in cells))
    return out


def approval_tree_branches(inputs: dict, base: dict) -> dict | None:
    """The regulator's branch and the readout's, priced (roadmap R7, audit W2-06): the
    weights over whole-year launch delays and the builds at each. None where the tree
    does not apply: a product on sale or modelled on its sales, an approved drug, a drug
    whose letter has come (its launch already carries the delay) with no readout ahead,
    no launch year, no odds, or a branch build itself."""
    import approval_tree
    scalars = inputs.get("scalars") or {}
    if (inputs.get("_branch") or inputs.get("is_marketed") is not False
            or base.get("mode") in ("marketed", "franchise")
            or not scalars.get("forecast_start_year") or not base.get("pos")
            or base["pos"] >= 1.0 - 1e-9):
        # Odds of one: the decision has come (an approval the calendar may not hold yet,
        # as Gilead's Zenddmya on 2026-12-22), so no letter and no readout is ahead.
        return None
    decided = (inputs.get("decided") or {}).get("outcome")
    if decided == "met":
        return None
    share = scalars.get("first_cycle_pct")
    share = approval_tree.FIRST_CYCLE_SHARE if share is None else float(share)
    if decided == "missed":
        share = 1.0
    slip, years_to = readout_slip(inputs)
    stages = [s.get("stage") for s in (base.get("development") or {}).get("stages") or []]
    if stages[:1] == ["the review"]:
        # The review is all the programme has left: the launch waits on the decision, not
        # on readouts still running elsewhere (retatrutide's other Phase 3s).
        slip, years_to = 0.0, None
    if share >= 1.0 and slip <= 0.0:
        return None
    delay = approval_tree.CRL_DELAY_YEARS
    weights = approval_weights(share, delay, slip)
    builds = {0: base}
    for k in sorted(weights):
        if k and k not in builds:
            builds[k] = _build_one(_shifted(inputs, k))
    low = int(math.floor(delay))
    frac = delay - low
    npv_at = lambda y: (builds[y]["npv"] if y in builds else
                        _build_one(_shifted(inputs, y))["npv"])
    after = npv_at(low) * (1 - frac) + (npv_at(low + 1) * frac if frac else 0.0)
    return {"weights": weights, "builds": builds, "first_cycle_share": share,
            "delay_years": delay, "slip_chance": slip, "readout_years": years_to,
            "readout_due": inputs.get("readout_due"), "npv_after_crl": after,
            "after_letter": decided == "missed"}


def extra_cycle_cost(review: dict, development: dict, delay: float) -> tuple:
    """(what a complete response letter costs before tax, the review's part of it), in
    the year after the first decision: the review stage again at its published cost
    (dev_costs, Sertkaya 2024) and the launch's fixed selling carried over the delay
    (the launch preparation dev_costs charges a year of, held for the letter's delay)."""
    review_cost = review.get("cost") or 0.0
    return review_cost + delay * (development.get("prep") or 0.0), review_cost


def _with_tree(inputs: dict, base: dict, tree: dict) -> dict:
    """The base build with the tree's expectation in place of the first cycle's path:
    the NPV, the cash flows and revenue by calendar year, the extra review cycle in the
    development, the rNPV. The first cycle's NPV and the tree's parts ride beside it."""
    import approval_tree
    import dev_costs
    weights, builds = tree["weights"], tree["builds"]
    out = dict(base)
    npv = sum(w * builds[k]["npv"] for k, w in weights.items())
    for key in ("pv_fcff", "terminal_pv", "terminal_value"):
        out[key] = sum(w * (builds[k].get(key) or 0.0) for k, w in weights.items())
    out["npv"] = npv
    # The revenue shown stays the forecast as seeded, the first cycle's path; the cash
    # flows the company's bridge reads are the tree's expectation, as the value is.
    out["revenue_expected"] = _mixed_rows(builds, weights, base["years"], "years",
                                          "revenue_after_loe")
    out["pnl"] = _mixed_rows(builds, weights, base["dcf_years"], "dcf_years", "pnl")
    pos = base["pos"]
    share = tree["first_cycle_share"]
    dev = dict(base.get("development") or {}) if base.get("development") else None
    extra_pv = if_letter = 0.0
    if dev and share < 1.0:
        review = next((s for s in dev.get("stages") or [] if s["stage"] == "the review"), None)
        launch = dev.get("launch_year")
        if review is not None and launch:
            scalars = inputs.get("scalars") or {}
            keep = 1.0 - (scalars.get("tax_rate") or 0.0)
            cost, review_cost = extra_cycle_cost(review, dev, tree["delay_years"])
            letter = review["reach"] * (1.0 - review["odds"] * share)
            if_letter = dev_costs.present_value({launch: cost}, base["wacc"],
                                                int(inputs.get("valuation_year") or launch - 1)
                                                ) * keep
            extra_pv = letter * if_letter
            schedule = dict(dev.get("schedule") or {})
            schedule[launch] = schedule.get(launch, 0.0) + letter * cost
            research = dict(dev.get("rd_schedule") or {})
            research[launch] = research.get(launch, 0.0) + letter * review_cost
            post = dict(dev.get("post_gate") or {})
            post[launch] = post.get(launch, 0.0) + letter * cost
            dev.update(schedule=schedule, rd_schedule=research, post_gate=post,
                       pv_post=(dev.get("pv_post") or 0.0) + extra_pv,
                       pv=(dev.get("pv") or 0.0) + extra_pv, pv_extra_cycle=extra_pv,
                       extra_cycle_cost=cost)
            out["notes"] = list(base.get("notes") or []) + [
                f"a complete response letter would add a review cycle and "
                f"{tree['delay_years']:g} years of the launch's fixed selling: "
                f"{if_letter:,.1f}mm after tax at today's value, {extra_pv:,.1f}mm at "
                f"the chance of a letter"]
    out["development"] = dev
    rnpv = npv * pos - ((dev or {}).get("pv") or 0.0)
    out["rnpv"] = rnpv
    economics = base.get("economics_share")
    out["owner_rnpv"] = rnpv * economics if economics is not None else None
    out["partner_rnpv"] = rnpv * (1.0 - economics) if economics is not None else None
    out["npv_first_cycle"] = base["npv"]
    out["approval_tree"] = {
        "first_cycle_share": share, "delay_years": tree["delay_years"],
        "slip_chance": tree["slip_chance"], "readout_years": tree["readout_years"],
        "readout_due": tree["readout_due"], "after_letter": tree["after_letter"],
        "npv_first_cycle": base["npv"], "npv_after_crl": tree["npv_after_crl"],
        "npv_expected": npv, "weights": {int(k): w for k, w in tree["weights"].items()},
        "pos_first_cycle": pos * share, "pos_after_crl": pos * (1.0 - share),
        "odds_after_letter": approval_tree.after_crl(pos, share),
        "extra_cycle_pv": extra_pv, "extra_cycle_if_letter": if_letter,
        "basis": (approval_tree.SOURCE if share < 1.0 else
                  "the letter has come and the launch carries its delay")
                 + (f"; a readout a year late {tree['slip_chance']:.0%} of the time "
                    "(data/readout_slips.csv)" if tree["slip_chance"] > 0 else ""),
    }
    parts = []
    if share < 1.0:
        parts.append(f"{share:.0%} of approvals on the first cycle, the rest "
                     f"{tree['delay_years']:g} years later after a complete response letter")
    if tree["slip_chance"] > 0:
        parts.append(f"a {tree['slip_chance']:.0%} chance the readout ahead slips a year")
    out["notes"] = list(out.get("notes") or base.get("notes") or []) + [
        "approval timing (R7): " + "; ".join(parts)
        + f"; NPV {npv:,.0f}mm against {base['npv']:,.0f}mm at the first cycle's launch"]
    return out


def build(inputs: dict) -> dict:
    """Assumptions in, forecast out, with the approval tree's timing (``_build_one`` is
    the forecast along one launch path). Raises ForecastError when a required key is
    absent. An unlaunched drug's NPV is the expectation over its approval on the first
    cycle or after a complete response letter, and over its next readout slipping
    (approval_tree_branches); the eventual probability is unchanged."""
    if inputs.get("sales_path") and not inputs.get("_on_path"):
        import sales_paths
        inputs = {**sales_paths.on_path(inputs), "_on_path": True}
    base = _build_one(inputs)
    moved = inputs.get("launch_floor") or {}
    if moved.get("applied") and not inputs.get("_branch"):
        base["notes"] = list(base.get("notes") or []) + [
            f"launch moved from {moved['seed_year']} to {moved['floor_year']}, the earliest "
            f"approval the filings and the registry allow (W7-16): {moved.get('message') or ''}"
            .rstrip(": ")]
    tree = approval_tree_branches(inputs, base)
    built = base if tree is None else _with_tree(inputs, base, tree)
    return _with_alone_layers(inputs, built)


def _with_alone_layers(inputs: dict, built: dict) -> dict:
    """A pipeline layer approved without its lead (layer_odds: the lead fails on its own
    evidence and the layer's study carries the molecule), valued on its own: the layer
    alone at its whole pool, at that chance. It rides beside the asset's odds, so it is
    added to the rNPV and to both legs of a gate (``alone_value``)."""
    if inputs.get("_branch") or inputs.get("is_marketed") is not False:
        return built
    by = (built.get("patients") or {}).get("by_indication") or {}
    alone = [(name, r["layer"]["alone"]) for name, r in by.items()
             if ((r or {}).get("layer") or {}).get("alone", 0.0) > 0]
    if not alone:
        return built
    out, value, parts = dict(built), 0.0, []
    for name, chance in alone:
        solo = dict(inputs)
        solo["_branch"] = True
        solo["indications"] = [e for e in inputs.get("indications") or []
                               if (e.get("name") or "") == name]
        try:
            npv = _build_one(solo)["npv"]
        except ForecastError:
            continue
        value += chance * npv
        parts.append({"name": name, "chance": chance, "npv": npv})
    if not parts:
        return built
    out["alone_value"] = value
    out["layers_alone"] = parts
    out["rnpv"] = built["rnpv"] + value
    economics = built.get("economics_share")
    out["owner_rnpv"] = out["rnpv"] * economics if economics is not None else None
    out["partner_rnpv"] = out["rnpv"] * (1.0 - economics) if economics is not None else None
    out["notes"] = list(built.get("notes") or []) + [
        f"{p['name']} approved without the lead {p['chance']:.1%} of the time, on its own "
        f"evidence: {p['chance'] * p['npv']:,.1f}mm beside the asset's odds" for p in parts]
    return out


def _build_one(inputs: dict) -> dict:
    """Assumptions in, forecast out. Raises ForecastError when a required key is absent.

    ``inputs``: {"scalars": {...}, "indications": [{"name", "scalars", "series"}],
    "loe": {"year", "basis"} | None, "actuals": [{"fiscal_year", "period", "value"}],
    "phase": str | None, "pos_defaults": {...}, "erosion_defaults": {...},
    "modality": str | None, "pos_granular": {...} | None}.
    """
    scalars = inputs.get("scalars") or {}
    # What today's exchange rates moved among the inputs, first, since the figures the
    # notes below quote stand at them (exchange_basis).
    notes: list[str] = list((inputs.get("exchange") or {}).get("notes") or [])

    # Where other modelled drugs draw on the same population, the pool identity below
    # would otherwise give this one a private copy of it. What was kept is said aloud,
    # because a fifth of a forecast is not a rounding.
    for crowded in inputs.get("crowding") or []:
        notes.append(
            f"{crowded['indication']}: other modelled drugs draw on the same pool, so "
            f"the peak share is {crowded['applied']:.2%} rather than the "
            f"{crowded['stated']:.2%} stated, which is {crowded['factor']:.0%} of it. "
            f"One population, counted once")

    mode = (scalars.get("therapy_mode") or "").strip()
    franchise = None
    curve_basis = None
    price = net_price(scalars)
    missing = [k for k in ("therapy_mode",) if not mode]
    if mode == "marketed":
        # Anchored on reported revenue, so a price per patient is the wrong question.
        if scalars.get("base_revenue") is None:
            missing.append("base_revenue (last reported full year, mm)")
        if scalars.get("revenue_growth_pct") is None:
            missing.append("revenue_growth_pct (annual, before LOE erosion)")
    elif mode == "launch":
        # Anchored on a published peak, so neither reported revenue nor a price per
        # patient is the question. The climb to it is the measured average launch.
        if scalars.get("peak_revenue_musd") is None:
            missing.append("peak_revenue_musd (a published peak sales forecast, mm)")
        if scalars.get("forecast_start_year") is None:
            missing.append("forecast_start_year (the launch year)")
    elif mode == "franchise":
        # Anchored on the pool it takes a share of, so neither a price per patient nor a
        # growth rate of its own is the question.
        for key, what in (
                ("franchise_revenue", "the pool's last reported full year, mm"),
                ("franchise_growth_pct", "annual growth of the pool, not of this product"),
                ("share_now", "this product's share of the pool in the base year"),
                ("share_plateau", "the share it settles at"),
                ("share_ramp_pct", "rate the gap to the plateau closes each year; every "
                                   "member of one franchise must use the same one")):
            if scalars.get(key) is None:
                missing.append(f"{key} ({what})")
    elif price is None:
        missing.append("net_price_per_patient (or list price and gross-to-net)")
    rate, rate_basis = wacc(scalars)
    if rate is None:
        missing.append("wacc (or its CAPM components)")
    if missing:
        raise ForecastError(missing)
    if mode not in MODES:
        raise ForecastError([f"therapy_mode must be one of {MODES}, got '{mode}'"])

    # Only the marketed and franchise branches build layers; every other mode reports none.
    out_layer_peak = 0.0
    # The revenue of each part of the line, summing to ``revenue`` year by year: the
    # approved business and each layer, or each indication and the opening stock of a
    # product built from patients. What a part's level rests on is read off it
    # (provenance.py, roadmap R5); nothing here moves a figure.
    components: list = []
    # The marketed branch's ceiling rule (ceiling_rule; roadmap R5). None elsewhere.
    rule_out = None
    # Where the growth rate was struck on the first forecast year's own filed periods
    # (growth_own_year), and whether that year was grown from the year before as filed.
    own_year = None
    # The last day of those periods where the first forecast year is the year the rate
    # implies (last year grown once by it), so that year is what its own periods made it.
    level_measured = None
    # The years a held line's fall phases in over (held_step): the growth fade's.
    hold_fade = int(scalars.get("growth_fade_years") or 5)
    start = int(scalars.get("forecast_start_year") or 0)
    horizon = int(scalars.get("forecast_years") or 10)
    # An unlaunched product's window runs through its loss of exclusivity and the
    # erosion after it. A ten-year window from launch with a twelve-year exclusivity
    # put the cliff three years past the end, so the terminal value capitalised the
    # peak as though it never came: Elecoglipron carried 70% of its value there.
    # Only a launch is stretched; a marketed product's horizon is the analyst's.
    # Sales entered year by year (sales_paths.py) carry their own loss of exclusivity.
    path = inputs.get("sales_path")
    loe_ahead = (None if path else
                 scalars.get("loe_year") or (inputs.get("loe") or {}).get("year"))
    if not path and loe_ahead is None and inputs.get("is_marketed") is False and start:
        defaults = inputs.get("loe_defaults") or {}
        default = defaults.get(inputs.get("modality") or "") or defaults.get("unknown")
        # A small molecule is dated at the middle of the measured spread of its generic.
        middle = (_schedule_middle(inputs.get("generic_entry"))
                  if inputs.get("modality") == "small molecule" else None)
        if middle or (default and default.get("years_from_launch")):
            loe_ahead = start + int(middle or default["years_from_launch"])
    if (inputs.get("is_marketed") is False and start and loe_ahead
            and int(loe_ahead) + LOE_TAIL_YEARS >= start + horizon):
        stretched = int(loe_ahead) + LOE_TAIL_YEARS - start + 1
        notes.append(f"horizon stretched from {horizon} to {stretched} years so the "
                     f"window runs {LOE_TAIL_YEARS} years past the {int(loe_ahead)} "
                     "loss of exclusivity rather than capitalising the peak")
        horizon = stretched
    # The display series starts where the analyst's data starts; the DCF window is
    # start..start+horizon-1, which is how the workbook shows 2024 actuals beside a
    # 2026-2035 valuation.
    series_years = set()
    for ind in inputs.get("indications") or []:
        for series in (ind.get("series") or {}).values():
            series_years |= set(series)
    if not start:
        if not series_years:
            raise ForecastError(["forecast_start_year"])
        start = min(series_years)
        notes.append(f"forecast start taken from the earliest series year, {start}")
    first = min(series_years | {start}) if series_years else start
    years = list(range(first, start + horizon))
    dcf_years = list(range(start, start + horizon))

    # A launched product is anchored on what it reported, so it never enters the patient
    # build at all: there is no funnel to rebuild for a drug already selling.
    if path:
        import sales_paths
        entered = sales_paths.levels(path, len(years), sales_paths.scale(path, scalars),
                                      start - path["start"])
        components = [{"part": name, "kind": "path", "revenue": sales}
                      for name, sales in entered]
        revenue = [sum(c) for c in zip(*(sales for _name, sales in entered))]
        per_indication = {}
        treated = total_patients = [None] * len(years)
        notes += sales_paths.described(path)
    elif mode == "marketed":
        base_rev = scalars["base_revenue"]
        growth = scalars["revenue_growth_pct"]
        ceiling = scalars.get("revenue_ceiling_musd")
        # A ceiling below what the product already sells is not a ceiling, it is a cut.
        # Mounjaro's $38bn sat under its own second quarter of 2026 annualised, so the
        # model flattened it from the first forecast year. The floor is the latest
        # reported quarter annualised, and the note says when it binds.
        run_rate, run_label = latest_run_rate(inputs.get("actuals"))
        if ceiling is not None and run_rate is not None and run_rate > ceiling:
            notes.append(f"the stated ceiling of {ceiling:,.0f}mm sits below the latest "
                         f"run rate, {run_label} to {run_rate:,.0f}mm, so the run rate is "
                         f"the ceiling")
            ceiling = run_rate
        # Indications the label does not cover yet, each valued bottom-up over its own
        # pool and added to the line. The grown revenue is the business the product has;
        # an expansion is business it does not have, and before this it was worth
        # nothing anywhere in the book because marketed mode carries no patient funnel.
        layers, layer_notes = _indication_layers(inputs, years, scalars, price)
        layer_peak = max((sum(c) for c in zip(*layers.values())), default=0.0) \
            if layers else 0.0
        # Reported, because a reader cannot otherwise tell how much of the published
        # peak the expansions took, and because anything asking whether the ceiling
        # binds has to ask against what is left of it rather than the stated figure.
        out_layer_peak = layer_peak

        # The ceiling is the franchise at peak, so it already contains the expansions.
        # The base is grown to what is left of it once they are taken out, which is what
        # makes the layer an addition rather than a second count of the same sales.
        # Unless the ceiling was sized on the approved business alone: Jemperli's is
        # endometrial cancer and nothing else, so taking its rectal, colon and head and
        # neck layers out of it valued every one of them at nothing (2026-12-10).
        scope = (scalars.get("revenue_ceiling_scope") or "franchise").strip().lower()
        if scope not in CEILING_SCOPES:
            raise ForecastError([f"revenue_ceiling_scope must be one of {CEILING_SCOPES}, "
                                 f"got '{scope}'"])
        if ceiling is not None and layer_peak and scope == "approved":
            notes.append(
                f"the ceiling of {ceiling:,.0f}mm is sized on the approved business only, "
                f"so the {layer_peak:,.0f}mm of indications valued below sits on top of it")
        elif ceiling is not None and layer_peak:
            # What the layers leave is still no lower than what the product already sells:
            # Kisunla's base was held at 169mm against a 677mm run rate, and every change
            # to a layer then moved the approved business instead (2026-12-11).
            ceiling = max(0.0, ceiling - layer_peak,
                          run_rate if run_rate is not None else 0.0)
            notes.append(
                f"the {layer_peak:,.0f}mm of unapproved indications valued below is "
                f"taken out of the franchise ceiling before the approved business is "
                f"grown into it, so the two together reach the published peak rather "
                f"than passing it")

        fade_years = int(scalars.get("growth_fade_years") or 5)
        settled = past_cliff_fade(inputs, start) if growth and growth > 0 else None
        if settled and settled[0] < fade_years:
            fade_years = settled[0]
            notes.append(settled[1])
        hold_fade = fade_years
        step = first_growth_step(inputs.get("base_period_end"),
                                 years[0] if years else None)
        # A base the quarterly re-base re-dated, under a rate struck on the same quarters
        # against the year before. The rate is the first forecast year over that year,
        # so the year is last year's filed revenue grown once by it. Growing the re-dated
        # base by it as well counted part of the year's growth twice: Mounjaro's base
        # moved from the 22,966mm of 2025 to the 36,737mm of the four quarters to
        # September 2026 while its +74.4% stayed 40,051mm over 22,966mm, and 2026 came
        # out at 36,737 x 1.744 ^ 0.25 = 42,265mm (audit FC-4). A rate struck earlier
        # than the base ends, or on no period of the year, still grows the base from
        # where it stands.
        grown_from = base_rev
        own_year = growth_own_year(inputs, years[0] if years else None)
        if own_year:
            own_year["applied"] = False
        if (own_year and step < 1.0 and own_year["prior"]
                and own_year["through"] >= str(inputs.get("base_period_end") or "")[:10]):
            grown_from, restepped = own_year["prior"], step
            step = 1.0
            own_year["applied"] = True
            notes.append(
                f"the growth rate was struck on {years[0]}'s own filed periods, to "
                f"{own_year['through']}, against the same periods a year before, so "
                f"{years[0]} is the {filed_figure(_year_before(inputs, years[0]))} reported "
                f"for {years[0] - 1} grown once by it, {grown_from * (1.0 + growth):,.0f}mm. "
                "The base, re-dated to "
                f"{inputs.get('base_period_end')}, holds those same quarters: grown by the "
                f"rate for the {restepped:.2f} of a year left it would read "
                f"{base_rev * (1.0 + growth) ** restepped:,.0f}mm, with part of the year's "
                "growth counted twice")
        # The first forecast year is then the year its own filed periods imply, where it is
        # last year grown once by such a rate: a full-year base, or the re-dated one above.
        if own_year and step == 1.0 and (
                own_year["applied"] or str(inputs.get("base_period_end") or "")[:4]
                in ("", str(years[0] - 1))):
            level_measured = own_year["through"]
        # With no ceiling stated, growth that would carry the approved business past
        # CEILING_RULE_MULTIPLE times its latest run rate is held there until a sourced
        # ceiling or a population build is entered (roadmap R5, audit W6-06). The layers
        # sit on top of it, as on a ceiling sized on the approved business alone: they
        # are population builds already.
        rule_out = ceiling_rule(inputs, scalars, grown_from, growth, years, fade_years,
                                step, loe_ahead)
        if rule_out["status"] == "held":
            ceiling = rule_out["held_at"]
            notes.append(rule_out["note"])
        revenue = grown_revenue(
            grown_from, growth, len(years),
            fade_to=scalars.get("terminal_growth_pct"),
            fade_years=fade_years,
            ceiling=ceiling,
            first_step=step)
        # The first year the approved business sits at what the ceiling leaves it, read
        # before the layers are added: read after, the note named the year the base and
        # the layers together first touched the stated figure (Datroway's "from 2043"
        # where its base binds from 2028).
        bind_year = next((years[i] for i, r in enumerate(revenue)
                          if ceiling is not None and r >= ceiling - 1e-9), None)
        revenue = pool_kept(revenue, years, inputs.get("pool_kept"), notes)
        revenue = succeeded(revenue, years, scalars, notes)
        components = [{"part": "base", "kind": "approved", "revenue": list(revenue)}]
        for name, series in layers.items():
            components.append({"part": name, "kind": "layer", "revenue": list(series)})
            revenue = [r + l for r, l in zip(revenue, series)]
        notes += layer_notes
        per_indication = {}
        treated = total_patients = [None] * len(years)
        fade = scalars.get("terminal_growth_pct")
        at_rates = any(m["key"] == "base_revenue" for m in
                       (inputs.get("exchange") or {}).get("moved") or [])
        notes.append(
            f"marketed mode: revenue grown from a reported {base_rev:,.0f}mm"
            + (" at today's exchange rates" if at_rates else "")
            + f" at {growth:+.1%}"
            + (f", fading to {fade:+.1%} over {fade_years} years"
               if fade is not None else " held flat")
            + ", before erosion")
        if bind_year is not None and rule_out["status"] == "held":
            notes.append(
                f"the approved business reaches the {ceiling:,.0f}mm it is held at in "
                f"{bind_year}, so the growth rate above describes the years before it only")
        elif bind_year is not None:
            notes.append(
                f"the approved business is held at {ceiling:,.0f}mm, what the ceiling leaves "
                f"it, from {bind_year} onward, so the growth rate above describes the years "
                "before it only")
    elif mode == "launch":
        peak = scalars["peak_revenue_musd"]
        ramp = inputs.get("launch_ramp") or {}
        to_peak = int(scalars.get("years_to_peak") or ramp.get("years_to_peak") or 9)
        revenue = launch_path(peak, to_peak, len(years), ramp.get("curve") or [])
        components = [{"part": "base", "kind": "peak", "revenue": list(revenue)}]
        per_indication = {}
        treated = total_patients = [None] * len(years)
        notes.append(
            f"launch mode: revenue climbs to a published peak of {peak:,.0f}mm "
            f"{to_peak} years after launch, on the average path of the "
            f"{ramp.get('products') or 41} launches measured in data/launch_ramp.csv, "
            "then holds at the peak until exclusivity ends")
    elif mode == "franchise":
        pool_base = scalars["franchise_revenue"]
        pool_growth = scalars["franchise_growth_pct"]
        fade = scalars.get("terminal_growth_pct")
        pool = grown_revenue(
            pool_base, pool_growth, len(years), fade_to=fade,
            fade_years=int(scalars.get("growth_fade_years") or 5))
        shares = share_path(scalars["share_now"], scalars["share_plateau"],
                            scalars["share_ramp_pct"], len(years))
        revenue = [p * s for p, s in zip(pool, shares)]
        franchise = {"revenue": pool, "share": shares}
        components = [{"part": "base", "kind": "franchise share", "revenue": list(revenue)}]
        # A franchise's pool is a reported total, not a patient count, so an indication
        # the label does not yet cover is no more inside it than in a marketed line. It is
        # built and added the same way, on the member that carries it. Before this,
        # Keytruda's bladder and ovarian layers were worth nothing (2026-12-10).
        layers, layer_notes = _indication_layers(inputs, years, scalars, price)
        if layers:
            out_layer_peak = max((sum(c) for c in zip(*layers.values())), default=0.0)
            for name, series in layers.items():
                components.append({"part": name, "kind": "layer", "revenue": list(series)})
                revenue = [r + l for r, l in zip(revenue, series)]
            notes += layer_notes
        per_indication = {}
        treated = total_patients = [None] * len(years)
        notes.append(
            f"franchise mode: a pool of {pool_base:,.0f}mm growing {pool_growth:+.1%}"
            + (f", fading to {fade:+.1%} over "
               f"{int(scalars.get('growth_fade_years') or 5)} years"
               if fade is not None else " held flat")
            + f", of which this product holds {shares[0]:.1%} in {years[0]} and "
              f"{shares[-1]:.1%} by {years[-1]}, against a plateau of "
              f"{scalars['share_plateau']:.1%}")
        notes.append(
            "the share is what is forecast here, not the revenue. A product taking a "
            "franchise off another cannot be grown at a rate of its own without the two "
            "together outgrowing the pool they share")
    else:
        # Patients, per indication and in total.
        per_indication = {}
        for ind in inputs.get("indications") or []:
            result = patients_for_indication(ind, years, notes,
                                             inputs.get("curve_defaults"), mode)
            if (result.get("curve_basis") or "").startswith("placeholder"):
                curve_basis = result["curve_basis"]
            elif result.get("curve_basis") == "stated" and curve_basis is None:
                curve_basis = "stated"
            if result["used"] is None:
                continue
            per_indication[ind.get("name")
                           or f"indication {len(per_indication) + 1}"] = result
        if not per_indication:
            raise ForecastError(["no indication has a usable patient series: supply "
                                 "new_patients rows or the pool identity inputs"])
        _risk_patient_layers(inputs, per_indication, notes)
        total_patients = [sum(per_indication[n]["used"][i] for n in per_indication)
                          for i in range(len(years))]

    # An indication that states its own price or stopping rate is its own stock, at its
    # own terms (layer_terms), as a marketed product's layer already is. Pooled with the
    # rest it took the product's: a first-line layer of a later-line cancer drug was
    # billed one later-line course a patient, where first-line patients stay on the drug
    # for years (Nelkarmi's ALKAZAR layer at about a tenth of its own terms). An
    # indication that states neither stays in the pool, exactly as before.
    own_terms = {}
    if mode in ("one_time", "chronic"):
        by_name = {(e.get("name") or ""): (e.get("scalars") or {})
                   for e in inputs.get("indications") or []}
        for name in per_indication:
            own = by_name.get(name) or {}
            if any(own.get(k) is not None for k in LAYER_PRICE_KEYS):
                own_terms[name] = layer_terms(scalars, own)
    pooled = [sum(per_indication[n]["used"][i] for n in per_indication
                  if n not in own_terms) for i in range(len(years))]

    if mode in ("marketed", "franchise", "launch"):
        pass                    # revenue is already built above
    elif mode == "one_time":
        # Billed once, so the year's patients are the year's revenue.
        treated = total_patients
        revenue = [p * price * _price_factor(scalars, i)
                   for i, p in enumerate(pooled)]
        components = [{"part": name, "kind": "indication",
                       "revenue": [p * price * _price_factor(scalars, i)
                                   for i, p in enumerate(per_indication[name]["used"])]}
                      for name in per_indication if name not in own_terms]
        for name, (lprice, _ldisc) in own_terms.items():
            if lprice is None:
                raise ForecastError([f"{name}: a price of its own is stated in part; "
                                     "give the list price or the net price"])
            own_revenue = [p * lprice * _price_factor(scalars, i)
                           for i, p in enumerate(per_indication[name]["used"])]
            components.append({"part": name, "kind": "indication",
                               "revenue": own_revenue})
            revenue = [r + o for r, o in zip(revenue, own_revenue)]
            notes.append(f"{name} is billed at its own price, {lprice:,.4f}mm a patient")
    else:
        discontinuation = scalars.get("discontinuation_pct")
        if discontinuation is None:
            raise ForecastError([
                "discontinuation_pct (share of the treated stock that stops each year; "
                "chronic revenue is the stock still on therapy, not the year's new "
                "starts, and without this the two cannot be told apart)"])
        opening = scalars.get("opening_treated_patients") or 0.0
        discontinuation = billed_stopping(discontinuation, scalars.get("price_basis"))
        stock = treated_stock(pooled, discontinuation, opening)
        revenue = [p * price * _price_factor(scalars, i)
                   for i, p in enumerate(stock)]
        treated = list(stock)
        # The pooled stock is linear in its starts and its opening, so each pooled
        # indication's own stock and the opening's decay add up to it exactly.
        components = [{"part": name, "kind": "indication",
                       "revenue": [p * price * _price_factor(scalars, i) for i, p in
                                   enumerate(treated_stock(per_indication[name]["used"],
                                                           discontinuation))]}
                      for name in per_indication if name not in own_terms]
        if opening:
            components.append({"part": "opening", "kind": "opening stock", "revenue": [
                p * price * _price_factor(scalars, i) for i, p in
                enumerate(treated_stock([0.0] * len(years), discontinuation, opening))]})
        for name, (lprice, ldisc) in own_terms.items():
            if lprice is None or ldisc is None:
                raise ForecastError([f"{name}: its own price or stopping rate is stated, "
                                     "and the other has no value here or on the product"])
            own_stock = treated_stock(per_indication[name]["used"], ldisc)
            components.append({"part": name, "kind": "indication", "revenue": [
                p * lprice * _price_factor(scalars, i) for i, p in enumerate(own_stock)]})
            revenue = [r + p * lprice * _price_factor(scalars, i)
                       for i, (r, p) in enumerate(zip(revenue, own_stock))]
            treated = [t + p for t, p in zip(treated, own_stock)]
            notes.append(f"{name} is its own stock: {lprice:,.4f}mm a patient-year, "
                         f"carried forward at {(1 - ldisc):.0%} persistence a year")
        notes.append(
            f"chronic mode: revenue is the treated stock x annual net price, carried "
            f"forward at {(1 - discontinuation):.0%} persistence a year"
            + (f" from an opening {opening:,.0f} already on therapy" if opening else ""))
        if scalars.get("net_price_decline_pct"):
            fall = scalars["net_price_decline_pct"]
            notes.append(
                f"net price falls {fall:.1%} a year, so the last forecast year is priced "
                f"at {_price_factor(scalars, len(years) - 1):.0%} of the first. Loss of "
                f"exclusivity is not in this and is applied separately")
    # The price convention, said where a price builds the revenue (roadmap R8, audit
    # W3-07): a price per patient is held flat in nominal terms unless a fall is stated,
    # and the discount rate is nominal, so the price falls in real terms at inflation.
    if mode in ("one_time", "chronic") and not scalars.get("net_price_decline_pct"):
        inflation = inputs.get("inflation")
        notes.append(
            "the net price is held flat in nominal terms, so against the nominal discount "
            "rate it falls in real terms by "
            + (f"about {inflation:.1%} a year, the expected inflation the book reads (FRED's "
               "ten-year breakeven, T10YIE, where it is stored)" if inflation else
               "the rate of inflation each year"))

    # Erosion, only where the horizon runs past the LOE on file or assumed.
    #
    # The record says whether the cliff is already in the reported base: the exclusivity
    # on file, a loss on file as past with no date, or, where neither exists, the
    # statutory default below. A stated loe_year (a seed row, the slider, the LOE grid, a
    # break-point search) only says when the cliff falls. The engine cannot tell a seed
    # row from a slider, since both arrive as this one scalar, and when the stated year
    # decided the base as well, moving it across the year before the window jumped the
    # value back up: Orenitram was worth 83.89 a share more with its cliff a year earlier.
    loe = inputs.get("loe") or {}
    record_year = loe.get("year")
    record_basis = loe.get("basis") or None
    default_note = None
    # A product that has not launched has no patent on file to lose, and running it to
    # the horizon and into a perpetuity values a molecule as though exclusivity never
    # ends. The default is the statute for a biologic and the Hatch-Waxman cap for a
    # small molecule, counted from the launch year, and it is labelled as a default
    # wherever it is read so an analyst can replace it with the patent when known.
    # Neither is a date the market is known to open on (R6b part 3, audit W3-13): a
    # biologic's twelve years are the floor a biosimilar waits on, and a small molecule's
    # generic comes with the spread the FDA's records show (data/generic_entry.csv), whose
    # middle the fourteen years are. ``default_from`` is the year the clock runs from.
    known_past = bool(loe.get("in_base")) and record_year is None
    default_from = None
    # The generic schedule, for a small molecule nothing copies yet: its date is the year
    # by which half the first generics had come, and that same year anchors a stated one
    # (below). A product whose modality is not on file is a gene therapy as often as a
    # tablet, so neither measured treatment is known to fit it and it keeps the shorter
    # statutory term as a certain cliff, as before.
    schedule = (inputs.get("generic_entry")
                if (inputs.get("modality") == "small molecule"
                    and not loe.get("observed") and not inputs.get("competitor"))
                else None)
    middle = _schedule_middle(schedule)
    if record_year is None and not known_past:
        defaults = inputs.get("loe_defaults") or {}
        default = defaults.get(inputs.get("modality") or "") or defaults.get("unknown")
        approved = inputs.get("approval_year")
        term, why = ((middle, "the middle of the measured spread, "
                              f"{schedule.get('source') or 'data/generic_entry.csv'}")
                     if middle else
                     (int(default["years_from_launch"]) if default
                      and default.get("years_from_launch") else None,
                      (default or {}).get("source")))
        # A product already selling gets the statutory term from its own approval, not
        # from the forecast's first year. Sixty-six marketed products had no date on file
        # and ran flat to the horizon and into a perpetuity, Novo's insulins among them,
        # which values a 2000 approval as though exclusivity never ended.
        if term and approved:
            default_from = int(approved)
            record_year = approved + term
            record_basis = f"default: {term} years from the {approved} approval, {why}"
            default_note = (f"no exclusivity on file, so LOE is taken as {record_year}, "
                            f"{term} years from the {approved} approval ({why})")
        elif term and inputs.get("is_marketed") is False:
            default_from = int(start)
            record_year = start + term
            record_basis = f"default: {term} years from launch, {why}"
            default_note = (f"no exclusivity on file for an unlaunched product, so LOE is "
                            f"taken as {record_year}, {term} years from a {start} launch "
                            f"({why})")
    if record_year is not None:
        record_year = int(record_year)
    year1 = scalars.get("erosion_year1_pct")
    decay = scalars.get("erosion_decay_pct")
    # The second stage of the decay, where the modality has one on file. A seed may state
    # its own; otherwise it comes with the curated default, and a modality with no late
    # rate keeps the single rate it has always run.
    late_decay = scalars.get("erosion_late_decay_pct")
    late_from = scalars.get("erosion_late_from_year")
    erosion_basis = "stated" if year1 is not None else None
    if year1 is None:
        default, which = erosion_default(inputs)
        if default:
            year1 = default["year1_pct"]
            decay = decay if decay is not None else default["decay_pct"]
            if late_decay is None:
                late_decay = default.get("late_decay_pct")
                late_from = default.get("late_from_year")
            erosion_basis = f"curated default ({which}), {default['source']}"
    # An LOE whose cliff year is already behind the first forecast year is in the base:
    # the reported revenue the forecast grows from was earned after it, and the growth
    # rate read off the filing already carries the decline. Eroding it again compounded
    # the decay from year one on Cerezyme, off patent since 2006, and halved it in four
    # years. The year-one drop still lands where the cliff falls inside the window.
    record_in_base = known_past or (record_year is not None and record_year + 1 < years[0])
    # The record's own day, where it has one, is when the cliff falls (cliff_instant): a
    # patent that lapses on 1 April takes three quarters of its year at the year-one
    # level, where the whole year used to be kept as though the loss fell on its last
    # day (audit W3-14, W6-07). A statutory default and a bare year fall at its middle.
    record_cliff = None
    if record_year is not None:
        dated = (record_instant(loe)
                 if loe.get("date") and default_note is None
                 and str(loe["date"])[:4] == str(record_year) else None)
        record_cliff = dated if dated is not None else record_year + 0.5
    landed = False
    # A recent date needs the revenue to agree. Yervoy's record is the 2023 statutory
    # floor, and it reported 2,238mm, 2,530mm and 2,900mm in the three years since: no
    # cliff has happened, and reading the date as in the base ran it on its growth for
    # ever with no cliff at all. Inside the erosion shape's steep years, a date with no
    # fall in any full reported year since has not landed, and by convention the cliff
    # lands in the first forecast year. Older dates, and recent ones with no full year
    # to compare, keep the rule above.
    # A launch someone recorded is different: a generic on sale (the FDA Paragraph IV
    # list) or CMS finding one marketed is a cliff that happened, and a reported year
    # since that did not fall says the line held, not that the fall is still to come.
    # AstraZeneca's US Symbicort, generic since July 2023 and carrying its own authorised
    # generic, reported 1,193mm in 2025; landing a fresh cliff on it in 2026 cut the
    # product by 8,300mm.
    # A biologic waits differently (R6b, 2026-12-22). Of 188 in the book past their
    # 12-year floor, 15 have a biosimilar on the US market; the sizable ones that got one
    # got it a few years after the floor, and every launch followed a Purple Book
    # licence. So one with nothing selling against it is not taken to lose its market in
    # the first forecast year: a licence on file lands the cliff the year after it, and
    # with none the line waits on the measured chance of one (data/copy_entry.csv). The
    # convention stands for a small molecule, whose generics launch at the patent date.
    # The chance is measured by the size of the product (R6b part 2): biosimilar makers
    # chose the largest brands first, so it rises with the largest year (_entry_rate). A
    # vaccine or a cell or gene therapy has never been copied, and its floor stands for
    # obsolescence the book does not model, so it keeps the cliff on its date.
    entry_row, entry_peak = None, _peak(inputs)
    entry_sized = "reported"
    if not entry_peak and inputs.get("is_marketed") is False and revenue:
        # A product not yet selling has no sales to size it by and seldom a stated peak:
        # the forecast's own peak, before the odds, stands for the size it is valued at.
        per_unit = inputs.get("usd_per_unit", 1.0)
        entry_peak = max(revenue) * float(per_unit) if per_unit is not None else None
        entry_sized = "forecast"
    if inputs.get("copied_as") not in ("vaccine", "cell or gene therapy"):
        entry_row = (inputs.get("copy_entry") or {}).get(inputs.get("modality") or "")
    licence = inputs.get("licensed")
    awaiting = (not loe.get("observed") and not inputs.get("competitor")
                and bool(entry_row or licence))
    # A small molecule with nothing on file waits on its first generic the same way, with
    # the chance the FDA's records show by year since approval (data/generic_entry.csv):
    # fourteen years is the middle of a spread from eight to twenty, not a date (R6b part
    # 3, audit W3-13).
    generic_row = schedule if (default_note is not None and default_from is not None
                               and middle) else None
    awaiting = awaiting or bool(generic_row)
    if (record_in_base and record_year is not None and not loe.get("observed")
            and not awaiting):
        window_length = cliff_window(inputs, late_from)
        if (window_length is not None and years[0] - record_year < window_length
                and fell_since(inputs.get("actuals"), record_year) is False):
            record_basis = (f"{record_basis or 'the date on file'} of {record_year}, but no "
                            "fall in the reported revenue since, so by convention the "
                            f"cliff lands in {years[0]}")
            notes.append(f"the LOE on file, {record_year}, is less than {window_length} "
                         "years before the forecast and no full reported year since has "
                         "fallen, so the cliff has not happened yet: it is taken as "
                         f"landing in {years[0]}, the first forecast year")
            record_year, record_in_base = years[0] - 1, False
            record_cliff, landed = years[0] - 0.5, True
    # A blank stated cell is no statement, as it always read here.
    stated = scalars.get("loe_year") or None
    lever = False
    if stated is not None and record_in_base:
        # Nothing a lever says can take a loss the reported revenue already carries out
        # of it, or put it in a second time, so the record's year stands.
        loe_year, loe_basis, in_base = record_year, record_basis, True
        cliff = record_cliff
        if default_note:
            notes.append(default_note)
        notes.append(f"a stated LOE of {int(stated)} is not applied: the loss on file "
                     f"({record_year or 'already past'}, {record_basis}) is already in the "
                     "reported revenue, so moving its year changes nothing")
    elif stated is not None:
        # The record's cliff is still ahead, so a stated year moves it, and a year before
        # the window sits further down the same curve rather than in the base: an earlier
        # loss is never worth more than a later one.
        loe_year, loe_basis, in_base = int(stated), "assumed", False
        cliff, lever = loe_year + 0.5, True
    else:
        loe_year, loe_basis, in_base = record_year, record_basis, record_in_base
        cliff = record_cliff
        if default_note:
            notes.append(default_note)
    # Where the reported base ends, as a year and its fraction: the end of the last full
    # year for a base that is one, later for a trailing base that ends inside the first
    # forecast year (first_growth_step). A cliff before it is one the base has begun to
    # carry.
    base_end = float(years[0])
    if mode == "marketed" and inputs.get("base_period_end"):
        import datetime as dt
        try:
            after = dt.date.fromisoformat(str(inputs["base_period_end"])[:10]) \
                + dt.timedelta(days=1)
            base_end = min(max(year_fraction(after.isoformat()), years[0] - 1.0),
                           years[0] + 1.0)
        except ValueError:
            pass
    shape = (year1, decay, late_decay, late_from)
    # Where the first forecast year's own filed periods end, as a year and its fraction,
    # on a line whose first forecast year is the year those periods imply (level_measured).
    # What happened on or before that day is in that year already. A growth rate struck on
    # the nine months of 2026 holds a price that started on 1 January 2026 in every month
    # it was struck on, and a generic launched that April in six of the nine; charging the
    # price step and the cliff on the year it implies charged them a second time. On 17
    # such lines the first forecast year fell 10.9bn below what the filed quarters imply
    # (audit FC-3: Eliquis, Jardiance and Enbrel on the Medicare price, Revlimid, Xeljanz,
    # Farxiga and Januvia on the cliff).
    measured_end = None
    if level_measured:
        import datetime as dt
        try:
            measured_end = year_fraction((dt.date.fromisoformat(level_measured)
                                          + dt.timedelta(days=1)).isoformat())
        except ValueError:
            measured_end = None
        if measured_end is not None and not years[0] < measured_end <= years[0] + 1.0:
            measured_end = None

    def level_end(at) -> float:
        """Where the first forecast year's level stands for something that fell at ``at``
        (a loss of exclusivity, the start of a price): the end of the stretch of revenue
        it is read as, to set against ``at`` as the base's end always was.

        ``base_end`` for a line grown from its base, and for anything after the periods
        the year was struck on. Otherwise the year already holds it, for the share of
        those periods that came after it: all of them where it fell before the year
        began, so the level stands for the whole year; fewer the later it fell, so a
        generic launched in the last of the nine months is still nearly all to come."""
        if measured_end is None or at is None or at > measured_end:
            return base_end
        if at <= years[0]:
            return years[0] + 1.0
        return at + (measured_end - at) / (measured_end - years[0])

    # The cliff on the record, as an unlaunched or uncopied line meets it. A date inside
    # the base is charged from the base on only where the reported revenue shows the
    # fall: the base then carries the part of it the curve gives the months since, and
    # the forecast is charged the rest (W3-14). With no fall on file the base is read as
    # untouched, and a date before the middle of the base's own year is read as that
    # middle, which is where a bare year puts it: the cliff has not been seen.
    # On a first forecast year struck on its own periods the evidence is that year's: the
    # periods are read for how much of the fall they show, and the cliff lands on the day
    # that makes the curve show that much (shown_from). Periods that did not fall have
    # not seen it, and it lands when they end, on a level left whole; periods that fell
    # as the curve gives a cliff on its date have seen all of it. A fall in a full
    # reported year is a cliff seen, as it always was.
    record_rebase = False
    unseen = None
    if (not in_base and not lever and not landed and cliff is not None
            and measured_end is not None and cliff <= measured_end and year1 is not None):
        if fell_since(inputs.get("actuals"), math.ceil(cliff) - 1) is True:
            record_rebase = True
        else:
            shown = shown_from(cliff, 1.0 + (scalars.get("revenue_growth_pct") or 0.0),
                               years[0], measured_end, shape)
            if shown > cliff + 1e-9:
                unseen = cliff
            cliff, record_rebase = shown, shown < measured_end
    elif not in_base and not lever and not landed and cliff is not None and cliff < base_end:
        if mode == "marketed" and fell_since(inputs.get("actuals"),
                                             math.ceil(cliff) - 1) is True:
            record_rebase = True
        else:
            cliff = max(cliff, base_end - 0.5)
    # The price decline stops at the cliff. Past it the erosion curve takes over, and
    # that curve is fitted to filers' printed United States net revenue lines, which have
    # already fallen partly on price. Compounding the decline through those years charged
    # the same fall twice: on these obesity assets about a quarter of everything the
    # decline removed landed after the LOE year. This function's own docstring said the
    # two were never charged together; the arithmetic did not agree with it.
    if scalars.get("net_price_decline_pct") and loe_year is not None:
        freeze = max(0, min(len(years) - 1, loe_year - years[0]))
        held = _price_factor(scalars, freeze)
        for i in range(freeze + 1, len(years)):
            running = _price_factor(scalars, i)
            if running:
                revenue[i] = revenue[i] * held / running
                # Every part carries the same price, so each is held with it and the
                # parts still add up to the line (provenance.py, roadmap R5).
                for part in components:
                    part["revenue"][i] = part["revenue"][i] * held / running
        notes.append(f"the net price decline stops at the {loe_year} cliff and the "
                     f"erosion curve carries it from there, since that curve is measured "
                     f"on net revenue which already fell partly on price")
    # Exclusivity ends market by market. Ozempic's compound patent lapsed in China and
    # Canada in 2026 and runs to 2031 in Europe; Eliquis opens in Europe two years before
    # the US. A region the filer reports sales for, with a date of its own, is split off
    # at its reported share and eroded on its own clock. The rest stays on the US date.
    regions, us_share = regional_split(inputs.get("regions"))
    us_path = [value * us_share for value in revenue]
    # A step down in the US line from a year on: the Medicare negotiated price, which
    # assumptions.load sets from ira.price_step for a selected drug (roadmap R8, from
    # 2026-12-24; before then it was a bear case beside the value). Taken after erosion,
    # as a factor on the years it covers, and only until the line's loss of exclusivity:
    # a marketed generic or biosimilar ends the selection, and the erosion curve carries
    # the line from there (negotiated_keep). A line with a copy already on the US market
    # takes none, nor one whose fall since its date says something took it. A base that
    # runs past the day the price started already carries it for those months, so the
    # forecast is charged the rest: a trailing year to 30 September 2026 holds nine
    # months of a price that started on 1 January 2026.
    step = inputs.get("price_step")
    negotiated = None
    step_info = None
    if step and step.get("factor"):
        factor = min(1.0, max(0.0, float(step["factor"])))
        start = int(step["from_year"])
        carried = (min(1.0, max(0.0, level_end(float(start)) - start))
                   if mode == "marketed" and scalars.get("base_revenue") else 0.0)
        cut = (1.0 - (1.0 - factor) / (1.0 - factor * carried)
               if factor * carried < 1.0 else 0.0)
        negotiated = {"from_year": start, "cut": cut} if cut > 0.0 else None
        step_info = {"from_year": start, "factor": factor, "carried": carried,
                     "cut": cut, "basis": step.get("basis"), "applied": False,
                     "until": None,
                     # Whether what the forecast carries of it is the first forecast
                     # year's own periods (level_end) and not a base that ran past it.
                     "in_own_year": bool(carried and measured_end is not None
                                         and start <= measured_end)}
    elif step and step.get("reason"):
        notes.append(f"{step.get('drug') or 'the drug'} was selected for Medicare's "
                     f"{step.get('ipay')} negotiated prices, and no cut is applied: "
                     f"{step['reason']}")

    def negotiated_on(series, cliff=None):
        """``series`` with the negotiated price taken off until ``cliff``."""
        if not negotiated:
            return series
        return [value * k for value, k in zip(series, negotiated_keeps(
            years, negotiated["from_year"], negotiated["cut"], cliff, shape))]

    def lifted(extra: dict) -> dict:
        """A terminal part's extras with the price lifted from its cliff."""
        return ({**extra, "lift": negotiated["cut"]}
                if negotiated and extra.get("cliff") is not None else extra)

    def bites(cliff=None) -> dict:
        """Whether the price cuts any year, the cliff ending it after the year it
        starts, and that cliff: for step_info."""
        return {"applied": bool(negotiated) and (cliff is None
                                                 or cliff > negotiated["from_year"]),
                "until": cliff}

    us_revenue = list(us_path)
    # A cliff behind the product is one of two things. Nothing copies it, and its revenue
    # holds: three or more years on, such products are flat. Or a generic or biosimilar is
    # selling, and it goes on falling: a median 8% a year in this book, and 6% to 11% a
    # year for a decade in the long filed histories (docs/research/off_patent_tail). The
    # second kind used to fade to nil with the first and sit flat for ever.
    competitor_on_file = inputs.get("competitor")
    competitor = competitor_on_file if in_base else None
    # A launch on the record is a copy on the market as much as the competitor record's
    # is: the FDA Paragraph IV list or CMS finding a generic marketed, dated to the day.
    # J&J's Xarelto carries one (October 2025) and no competitor row, so dated a year
    # earlier it held its base for ever, worth 22,066mm against 1,288mm (audit W3-10).
    observed = bool(loe.get("observed")) and record_year is not None and not landed
    copy_kind = (competitor_on_file or {}).get("kind") or "generic or biosimilar"
    copy_since = (competitor_on_file or {}).get("since") or (loe.get("date") if observed
                                                             else None)
    copy_basis = (competitor_on_file or {}).get("basis") or record_basis
    # A generic or biosimilar already on the US market ends the negotiated price
    # whichever branch below erodes the line, so no part of it carries one.
    if negotiated and (competitor_on_file or observed):
        negotiated = None
    tail = None
    # The record is of the United States market, so the rule is for the US share, and a
    # line with no regional split on file has no US share to apply it to. Taking the
    # whole of it as American cut Bayer's Yaz by 88% and J&J's Remicade by 68%: Yaz is
    # sold round the world and grew 6% last year. Such a line is held as before, and
    # says so, until its split is on file. A split on file that gives every region
    # outside the US nothing says the line is all American, and is a split.
    raw_regions = inputs.get("regions") or []
    all_us = bool(raw_regions) and all(r.get("share") is not None
                                       and float(r["share"]) == 0.0 for r in raw_regions)
    unsplit = in_base and bool(competitor or observed) and not regions and not all_us
    if unsplit:
        notes.append(f"a {copy_kind} is on the US market"
                     + (f" since {copy_since}" if copy_since else "")
                     + ", but the product's US share of revenue is not on file, so the "
                     "line is not made to fall: it is held as the reported trend has it")
    if in_base and (competitor or observed) and not unsplit:
        tail = scalars.get("erosion_tail_decay_pct")
        if tail is None:
            default, _which = erosion_default(inputs)
            if default:
                tail = default.get("tail_decay_pct")
                if tail is None and default.get("late_decay_pct") is not None:
                    tail = late_rate(default.get("decay_pct"), default.get("late_decay_pct"))
        tail = float(tail) if tail else None
    base_revenue = scalars.get("base_revenue") if mode == "marketed" else None
    marketed = mode == "marketed" and bool(base_revenue)
    # A copy selling in the United States dates the cliff: its launch, or the record's
    # own date where that is later (a settlement that lifts a volume limit, as Revlimid's
    # did in 2026, is the cliff, not the first limited launch in 2022). Behind the base,
    # the line goes on down the same curve a cliff ahead of it runs on, from where the
    # months since leave it. Before 2026-12-22 such a line held its reported trend and
    # fell no slower than the tail, while the same cliff dated a day later took the whole
    # curve: J&J's Xarelto was worth 1,189mm with its cliff in 2025 and 22,512mm with it
    # in 2024 (audit W3-10).
    copy_cliff = None
    if (marketed and (competitor_on_file or observed) and not lever and not landed
            and not unsplit and (tail or not in_base)):
        known = [x for x in (cliff_instant((competitor_on_file or {}).get("since")),
                             record_cliff if record_year is not None else None)
                 if x is not None]
        copy_cliff = max(known) if known else None
    copied = copy_cliff is not None
    window_length = cliff_window(inputs, late_from)
    # A loss in the base on the record, nothing copying the product on file, and the
    # reported revenue fallen since: something did take the line, whether a copy the
    # record has not caught or one outside the United States. Bayer's Xarelto, sold
    # outside the US and down 42% a year since its 2024 date, faded to flat at 504mm
    # and was capitalised there for ever (audit W3-11). Such a line goes on down the
    # curve from where it stands while the curve's steep years run, and holds once they
    # are over, as a region does (_still_falling). With no fall on file, or too little
    # on file to show one, it holds: 52 of the 75 products past exclusivity have nothing
    # copying them and are flat (docs/research/off_patent_tail).
    record_falling = 0.0
    if (in_base and not copied and not unsplit and marketed and record_cliff is not None
            and fell_since(inputs.get("actuals"), record_year) is True):
        record_falling = _still_falling(level_end(record_cliff) - record_cliff,
                                        window_length)
    # When a copy may come to a line awaiting one (see the convention above): the year
    # after its biosimilar's licence, or the chance a year of a launch from the year a
    # licence could first come to the last year one ever has, on the book's own record.
    licence_cliff, entry_chances, entry_none = None, [], 1.0
    licence_unsplit, entry_hold = False, False
    # The floor's day: the record's, or where a stated year moves it, that year's middle.
    floor_cliff = cliff if lever else record_cliff
    # A 12-year floor is not a date a copy is known to come on, ahead of the base or
    # behind it: the record's floor, or the statute's where nothing else is on file, for
    # a product already selling or one still to launch (R6b part 3).
    floor_dated = (default_note is not None
                   or any(word in (loe.get("basis") or "").lower()
                          for word in ("reference product exclusivity", "statutory floor")))
    if (awaiting and not copied and not record_falling
            and (in_base or floor_dated) and (not lever or floor_dated)):
        first_licence = year_fraction((licence or {}).get("first"))
        if first_licence is not None and not regions and not all_us:
            # A US licence and no US share on file: held, as a line with a competitor
            # and no split is (the licence is of the US market alone).
            licence_unsplit = True
            notes.append(f"a biosimilar was licensed against it in the US on "
                         f"{licence['first']}, but the product's US share of revenue is not "
                         "on file, so the line is not made to fall: it is held as the "
                         "reported trend has it")
        elif first_licence is not None:
            licence_cliff = max(math.floor(first_licence) + 1.5, base_end)
        elif entry_row and (loe_year if lever else record_year) is not None:
            # From the later of the year a licence could first come and the floor's own
            # year, never before the floor's day, to the last year a launch came. A stated
            # year on a floor-dated line moves the floor, and a copy may come from it on,
            # so the slider at the record's own year is the base and a later year is never
            # worth less.
            floor_year = loe_year if lever else record_year
            first = (floor_year if lever
                     else max(floor_year, years[0] + int(entry_row["first_year"])))
            # Not ``rate``: that is the discount rate, read again below.
            chance = _entry_rate(entry_row, entry_peak)
            for k in range(first, floor_year + int(entry_row["until_years"]) + 1):
                if chance <= 0.0:
                    break
                entry_chances.append((entry_none * chance,
                                      max(k + 0.5, floor_cliff or k + 0.5)))
                entry_none *= 1.0 - chance
            if not entry_chances and not in_base:
                # Too small to have drawn a copy in the record: nothing ends the line.
                entry_hold = True
    # The generic's year, where the date is the default's: the schedule runs from the
    # approval, or the launch, and a stated year moves all of it. A product already
    # selling with no generic on file is read from where it stands, the years behind it
    # ruled out and the rest scaled up; one older than the schedule is held.
    entry_kind = "biosimilar"
    if generic_row and not copied and not record_falling and licence_cliff is None:
        shift = (loe_year - record_year) if (lever and record_year is not None) else 0
        shares = {int(k): float(v) for k, v in (generic_row.get("share") or {}).items()
                  if float(v) > 0.0}
        total = sum(shares.values())
        ahead = [(share / total, float(default_from + shift + k))
                 for k, share in sorted(shares.items())] if total else []
        if inputs.get("is_marketed") is not False:
            ahead = [(p, at) for p, at in ahead if at >= base_end]
        left = sum(p for p, _ in ahead)
        if left >= 0.02:
            entry_chances = [(p / left, at) for p, at in ahead]
            entry_none, entry_kind = 0.0, "generic"
    # A line past its loss of exclusivity with nothing copying it is not flat for ever:
    # on the book's own revenue, in dollars, such lines fell a revenue-weighted 1.3% a
    # year, the median 1.4% (data/held_lines.csv). So every part of a line the engine
    # holds, and a line awaiting a copy until one comes, falls at that rate in the long
    # run, from its date, its growth fading to it in place of the terminal growth; never
    # slower than a lower terminal growth stated (R6b part 2, audit W3-11).
    long_run = (scalars.get("terminal_growth_pct")
                if scalars.get("terminal_growth_pct") is not None
                else scalars.get("terminal_growth")) or 0.0
    held_decline = inputs.get("held_decline")
    held_rate = (max(0.0, 1.0 - (1.0 - float(held_decline)) / (1.0 + long_run))
                 if held_decline else 0.0)
    hold_from = floor_cliff if floor_cliff is not None else float(years[0])

    def holding(since):
        return ({"from": since, "start": float(years[0]), "fade": hold_fade,
                 "rate": held_rate} if held_rate else None)

    # A biologic past its floor with nothing copying it is a held line until a copy
    # comes; a small molecule waiting on its generic is still under its patents.
    entry_held = holding(hold_from) if entry_kind == "biosimilar" else None

    us_cliff = None if in_base else cliff
    us_rebase, us_floor = record_rebase, None
    if copied:
        us_cliff, us_rebase = copy_cliff, copy_cliff < level_end(copy_cliff)
        us_floor = tail if in_base else None
    # The US line as parts the terminal value carries on: (series, LOE year, held, the
    # old tail rate, the cliff and floor).
    if in_base and tail and not copied:
        # A competitor's cliff the record cannot date: the US line falls as the reported
        # trend has it, never slower than the tail, as it did before.
        eroded = continue_decline(us_revenue, base_revenue * us_share if base_revenue
                                  else None, tail)
        us_parts = [(eroded, loe_year, True, tail, {})]
        notes.append(f"LOE {loe_year or 'already past'} ({loe_basis}) is in the base, and a "
                     f"{copy_kind} has been on the US market"
                     + (f" since {copy_since}" if copy_since else "")
                     + f": the US line goes on falling, never slower than {tail:.0%} a year "
                     f"({copy_basis or 'competitor record'})")
    elif in_base and not copied and record_falling:
        down = follow(us_path, years, record_cliff, shape, base_revenue * us_share,
                      kept(level_end(record_cliff) - 1.0, record_cliff, *shape),
                      steeper=_after_share(level_end(record_cliff), record_cliff))
        down = [record_falling * value for value in down]
        held = holding(record_cliff)
        stays = [(1.0 - record_falling) * value
                 for value in _held(us_revenue, years, held)]
        eroded = [a + b for a, b in zip(down, stays)]
        us_parts = [(down, loe_year, False, None, {"cliff": record_cliff}),
                    (stays, loe_year, True, None, {"held": held} if held else {})]
        notes.append(
            f"LOE {loe_year} ({loe_basis}) is in the base, "
            f"{level_end(record_cliff) - record_cliff:.1f} "
            f"years before it ends, and the reported revenue has fallen since: "
            + ("the line goes on down the erosion curve from where it stands"
               if record_falling == 1.0 else
               f"{record_falling:.0%} of the line goes on down the erosion curve from "
               f"where it stands and {1.0 - record_falling:.0%} holds, being near the end "
               f"of the curve's steep {window_length} years"))
    elif licence_cliff is not None:
        held = holding(hold_from)
        eroded = negotiated_on(follow(_held(us_path, years, held, licence_cliff), years,
                                      licence_cliff, shape), licence_cliff)
        us_parts = [(eroded, loe_year, False, None,
                     lifted({"cliff": licence_cliff, **({"held": held} if held else {})}))]
        if step_info:
            step_info.update(bites(licence_cliff))
        notes.append(
            f"LOE {loe_year or 'already past'} ({loe_basis}) is behind the base and no copy "
            f"is selling, but a biosimilar was licensed against it on {licence['first']} "
            f"and none is on the US market yet: every licence on record was followed by a "
            f"launch, so the cliff is taken to come in {math.ceil(licence_cliff) - 1}, the "
            "year after the licence")
    elif entry_hold:
        held = holding(hold_from)
        eroded = negotiated_on(_held(us_revenue, years, held))
        us_parts = [(eroded, loe_year, True, None, {"held": held} if held else {})]
        if step_info:
            step_info.update(applied=bool(negotiated))
        notes.append(
            f"LOE {loe_year} ({loe_basis}) is the 12-year floor, not a date a copy is known "
            f"to come on, and no biologic as small as this one (a largest year of "
            f"{entry_peak or 0.0:,.0f}mm in dollars) has been copied in the record: "
            "nothing ends the line")
    elif entry_chances and entry_kind == "generic":
        eroded, us_parts = _awaiting(us_path, years, entry_chances, entry_none, shape,
                                     negotiated, loe_year, None)
        if step_info:
            step_info.update(applied=bool(negotiated), until="the year a generic comes")
        # A schedule's cliffs fall at the turn of the year: label each by its year.
        first_k = math.floor(entry_chances[0][1])
        last_k = math.floor(entry_chances[-1][1])
        notes.append(
            f"LOE {loe_year} ({loe_basis}) is a default, not a date a generic is known to "
            f"come on: one comes between {first_k} and {last_k}, half the chance of it by "
            f"{_generic_median(entry_chances)}, as the FDA's records show for a new "
            f"molecular entity by year since its approval "
            f"({generic_row.get('source') or 'data/generic_entry.csv'})")
    elif entry_chances:
        eroded, us_parts = _awaiting(us_path, years, entry_chances, entry_none, shape,
                                     negotiated, loe_year, entry_held)
        if step_info:
            step_info.update(applied=bool(negotiated), until="the year a biosimilar comes")
        first_k = math.ceil(entry_chances[0][1]) - 1
        last_k = math.ceil(entry_chances[-1][1]) - 1
        lead = (f"LOE {loe_year} ({loe_basis}) is behind the base, nothing is selling "
                "against it, no biosimilar is licensed and the reported revenue has not "
                "fallen" if in_base else
                f"LOE {loe_year} ({loe_basis}) is the 12-year floor, not a date a copy is "
                "known to come on")
        notes.append(
            lead + f": a biosimilar comes with a {_entry_rate(entry_row, entry_peak):.2%} "
            f"chance a year from {first_k} to {last_k}, {entry_row['until_years']} years "
            f"past the date, as on the book's own biologics "
            + (f"of its size (a "
               f"{'forecast peak' if entry_sized == 'forecast' else 'largest year'} "
               f"of {entry_peak:,.0f}mm in dollars; "
               if entry_peak is not None else
               "of every size, its own not being convertible to dollars (")
            + f"{entry_row.get('source') or 'data/copy_entry.csv'}), "
            f"and with {entry_none:.0%} chance none comes and the line holds")
    elif in_base and not copied:
        held = holding(hold_from)
        eroded = negotiated_on(_held(us_revenue, years, held))
        us_parts = [(eroded, loe_year, True, None, {"held": held} if held else {})]
        if step_info:
            step_info.update(applied=bool(negotiated))
        notes.append(f"LOE {loe_year or 'already past'} ({loe_basis}) is in the base: the reported "
                     "revenue already reflects it and the growth rate carries the "
                     "trend, so no erosion is applied again")
    else:
        us_end = level_end(us_cliff)
        opening_kept = kept(us_end - 1.0, us_cliff, *shape) if us_rebase else 1.0
        eroded = follow(us_path, years, us_cliff, shape,
                        base_revenue * us_share if marketed else None, opening_kept,
                        floor=us_floor, steeper=_after_share(us_end, us_cliff)
                        if (marketed and us_rebase) else 0.0)
        extra = _cliff_extra(us_cliff, us_floor)
        if not copied:
            eroded = negotiated_on(eroded, us_cliff)
            extra = lifted(extra)
            if step_info:
                step_info.update(bites(us_cliff))
        us_parts = [(eroded, loe_year, False, None, extra)]
        since = us_end - us_cliff if us_cliff is not None else 0.0
        in_own_year = (us_rebase and measured_end is not None and us_cliff is not None
                       and us_cliff <= measured_end)
        if copied and in_base:
            notes.append(
                f"LOE {loe_year or 'already past'} ({loe_basis}) is in the base, and a "
                f"{copy_kind} has been on the US market"
                + (f" since {copy_since}" if copy_since else "")
                + f": the US line goes on down the erosion curve from where it stands, "
                f"{since:.1f} years past the cliff, each year by the steeper of the "
                f"reported trend and the curve and never slower than {tail:.0%} a year "
                f"({copy_basis or 'competitor record'})")
        elif in_own_year and (copied or unseen is None):
            # The day the cliff is read on: the record's, where that is the cliff (a
            # settlement that lifts a volume limit comes after the first launch), else
            # the copy's launch.
            on = (loe.get("date") if (loe.get("date") and record_cliff == us_cliff)
                  else copy_since or f"{us_cliff:.2f}")
            notes.append(
                f"the US loss of exclusivity falls on {on}"
                + (f", with a {copy_kind} on the market" if copied else "")
                + (f", inside the periods of {years[0]} the growth rate was struck on (to "
                   f"{level_measured})" if us_cliff > years[0] else
                   f", before the {years[0]} the growth rate was struck on (its own filed "
                   f"periods, to {level_measured})")
                + f": {years[0]} as the rate has it already carries "
                f"{1.0 - opening_kept:.0%} of the fall the curve gives, as much of it as "
                "those periods saw, and the forecast is charged the rest")
        elif copied and us_rebase:
            notes.append(
                f"a {copy_kind} has been on the US "
                f"market since {copy_since or loe.get('date')}, "
                f"{since:.1f} years before the reported base ends: the base already "
                f"carries {1.0 - opening_kept:.0%} of the fall the curve gives a line "
                "that far past its cliff, and the forecast is charged the rest")
        elif us_rebase:
            notes.append(
                f"the LOE on file falls on {loe.get('date')}, inside the reported base, "
                f"and the reported revenue has fallen since: the base already carries "
                f"{1.0 - opening_kept:.0%} of the fall the curve gives it, and the "
                "forecast is charged the rest")
        cliff_year = math.ceil(us_cliff) - 1 if us_cliff is not None else None
        if unseen is not None and not copied and us_cliff == measured_end:
            notes.append(
                f"the LOE on file ({loe.get('date') or f'{unseen:.2f}'}) falls in or before "
                f"the periods of {years[0]} the growth rate was struck on (to "
                f"{level_measured}), and the rate is not a fall: the cliff has not been "
                f"seen in them, so it is read as landing when they end and {years[0]} is "
                "left whole up to then")
        elif unseen is not None and not copied:
            notes.append(
                f"the LOE on file ({loe.get('date') or f'{unseen:.2f}'}) falls in or before "
                f"the periods of {years[0]} the growth rate was struck on (to "
                f"{level_measured})"
                + (f", and no full reported year before {years[0]} fell: the cliff is read "
                   f"as landing at the start of {years[0]}, which is as much of a fall as "
                   "those periods show" if us_cliff == float(years[0]) else
                   ", and they show less of a fall than the curve gives a cliff on that "
                   f"date: the cliff is read as landing at {us_cliff:.2f}, the day that "
                   "makes the curve show the fall they show")
                + f". {years[0]} as the rate has it already carries "
                f"{1.0 - opening_kept:.0%} of the fall the curve gives, and the forecast is "
                "charged the rest")
        if not us_rebase and cliff_year in years and year1:
            when = (loe.get("date") if (loe.get("date") and not copied and not lever
                                       and record_cliff == us_cliff)
                    else f"the middle of {cliff_year}" if us_cliff == cliff_year + 0.5
                    else level_measured if (unseen is not None and us_cliff == measured_end)
                    else f"{us_cliff:.2f}")
            notes.append(f"the loss falls on {when}, so {cliff_year + 1.0 - us_cliff:.0%} "
                         f"of {cliff_year} is after it and takes the year-one level")
    if loe_year is not None and max(years) <= loe_year:
        notes.append(f"LOE {loe_year} ({loe_basis}) is at or beyond the horizon, "
                     "so no erosion applies inside it")
    if step_info:
        what = (f"the price step from {step_info['from_year']} "
                f"({step_info['basis'] or 'a price step'})")
        until = step_info["until"]
        if step_info["applied"]:
            notes.append(
                f"from {step_info['from_year']} the US line is cut by "
                f"{step_info['factor']:.1%} ({step_info['basis'] or 'a price step'})"
                + (f", until the {math.ceil(until) - 1} loss of exclusivity and not after "
                   "it, since a marketed generic or biosimilar ends the negotiated price"
                   if isinstance(until, (int, float)) else
                   f", until {until} and not after it" if until else
                   ", every year: nothing on file copies the line, and a copy is what "
                   "ends the price")
                + (f"; the base, to {inputs.get('base_period_end')}, already carries "
                   f"{step_info['carried']:.0%} of a year of it, so the forecast is cut "
                   f"{step_info['cut']:.1%}" if step_info["carried"] else ""))
        elif not step_info["cut"] and step_info["in_own_year"]:
            notes.append(f"{what} is already in {years[0]}: the growth rate was struck on "
                         f"{years[0]}'s own filed periods, to {level_measured}, every one "
                         "of them at the new price, so the forecast is not cut again")
        elif not step_info["cut"]:
            notes.append(f"{what} is already in the base, which runs to "
                         f"{inputs.get('base_period_end')}, past the day it started")
        elif isinstance(until, (int, float)) and until <= step_info["from_year"]:
            notes.append(f"{what} is not applied: the line loses its exclusivity in "
                         f"{math.ceil(until) - 1}, before the price starts, and a "
                         "marketed copy ends it")
        else:
            notes.append(f"{what} is not applied: a {copy_kind} is on the US market or "
                         "the line has fallen since its loss of exclusivity, and a "
                         "marketed copy ends the negotiated price")
    # Each region with its own loss of exclusivity. One behind the base goes on down the
    # same curve a region ahead of its date runs on, from where it stands, while the
    # curve's steep years still run, and holds once they are long over, which is what
    # off-patent brands outside the United States are found to do
    # (docs/research/off_patent_tail). Across the year either side of their end it moves
    # from the one to the other (_still_falling), so the value moves with the date and
    # does not jump as the date ages. Until 2026-12-22 a region a year past its date held
    # flat for ever, where the same date a year later took the whole curve: Bristol's
    # Eliquis was worth 24.7bn with Europe opening in 2025 and 71.7bn with it in 2024
    # (audit W6-09).
    regional, region_parts = [], []
    for region in regions:
        share = float(region["share"])
        part = [value * share for value in revenue]
        r_year = region.get("year")
        r_year = int(r_year) if r_year is not None else None
        r_known_past = bool(region.get("in_base")) and r_year is None
        floor = region.get("floor_year")
        r_cliff, r_rebase, r_kind, r_held = None, False, "curve", None
        if (r_year is None and not r_known_past and floor is not None
                and (known_past or (loe_year is not None and loe_year < int(floor)))):
            # No date disclosed, and the region's statutory protection outlasts the US
            # date: Europe's ten years from first authorisation still stand.
            r_year = int(floor)
            r_basis = region.get("floor_basis") or "statutory protection, later than the US date"
            r_cliff = _dated(region.get("floor_date"), r_year)
            # With no record of its own the region's loss is behind the base only when the
            # US record's is and the floor is past as well. A past floor alone kept the
            # region whole when a lever moved the US date before it, so the earlier date
            # was worth more than the later one: under a lever it slides down the curve.
            r_in_base = in_base and r_cliff < level_end(r_cliff)
            r_kind = "ramp" if r_in_base else "curve"
        elif (r_year is None and not r_known_past and region.get("cap_year") is not None
              and loe_year is not None and loe_year > int(region["cap_year"])):
            # No date for the region and the US date runs past the EU's own limit on
            # molecule protection: fifteen years from first authorisation, the most a
            # supplementary protection certificate allows. Europe opens at the cap.
            # Unlike the floor, a cap is the latest the loss can be, so a past cap is a
            # loss the reported revenue already carries, whatever the US record says:
            # cutting it again from the US date counted it twice (Actemra, cap 2024,
            # biosimilars in Europe that year).
            r_year = int(region["cap_year"])
            r_basis = region.get("cap_basis") or "EU SPC limit"
            r_cliff = _dated(region.get("cap_date"), r_year)
            r_in_base = r_cliff < level_end(r_cliff)
            r_kind = "ramp" if r_in_base else "curve"
        elif r_year is None and not r_known_past:
            # No date for the region: it keeps the US date, as the whole line did before,
            # and meets it as the record has it. A copy selling in the United States is a
            # fact of that market, so it does not move the region's date.
            r_year, r_basis, r_in_base = loe_year, "no date for the region, so the US date", in_base
            if in_base and record_falling:
                r_kind, r_cliff = "follow", record_cliff
            elif licence_cliff is not None:
                r_kind, r_cliff, r_held = "curve", licence_cliff, holding(hold_from)
            elif entry_chances:
                r_kind = "awaiting"
            elif in_base:
                r_kind = "hold"
            else:
                r_cliff, r_rebase = cliff, record_rebase
        else:
            r_basis = region.get("basis")
            if r_known_past:
                r_in_base, r_kind = True, "hold"
            else:
                r_cliff = _dated(region.get("date"), r_year)
                r_in_base = r_cliff < level_end(r_cliff)
                r_kind = "ramp" if r_in_base else "curve"
        opening = base_revenue * share if marketed else None
        weight = 1.0
        # Where the first forecast year's level stands for this region's date (level_end).
        r_end = level_end(r_cliff)
        if r_kind == "hold":
            held = holding(r_cliff if r_cliff is not None else hold_from)
            r_eroded, weight = _held(part, years, held), 0.0
            region_parts.append((r_eroded, r_year, True, {"held": held} if held else {}))
        elif r_kind == "awaiting":
            r_eroded, waits = _awaiting(part, years, entry_chances, entry_none, shape,
                                        None, r_year, entry_held)
            weight = 1.0 - entry_none
            region_parts += [(series, r_year, waited, extra)
                             for series, _y, waited, _t, extra in waits]
        elif r_kind in ("ramp", "follow"):
            weight = (record_falling if r_kind == "follow"
                      else _still_falling(r_end - r_cliff, window_length))
            falling = (follow(part, years, r_cliff, shape, opening,
                              kept(r_end - 1.0, r_cliff, *shape),
                              steeper=_after_share(r_end, r_cliff) if marketed else 0.0)
                       if weight else [0.0] * len(part))
            down = [weight * value for value in falling]
            held = holding(r_cliff)
            stays = [(1.0 - weight) * value for value in _held(part, years, held)]
            r_eroded = [a + b for a, b in zip(down, stays)]
            region_parts.append((down, r_year, False, _cliff_extra(r_cliff)))
            region_parts.append((stays, r_year, True, {"held": held} if held else {}))
        else:
            r_eroded = follow(_held(part, years, r_held, r_cliff), years, r_cliff, shape,
                              opening,
                              kept(r_end - 1.0, r_cliff, *shape) if r_rebase else 1.0,
                              steeper=_after_share(r_end, r_cliff)
                              if (marketed and r_rebase) else 0.0)
            region_parts.append((r_eroded, r_year, False,
                                 {**_cliff_extra(r_cliff),
                                  **({"held": r_held} if r_held else {})}))
        eroded = [a + b for a, b in zip(eroded, r_eroded)]
        label = region.get("label") or region.get("region")
        lead = (f"{label}: {share:.0%} of revenue "
                f"({region.get('share_basis') or 'share as stated'}), ")
        r_own = (measured_end is not None and r_cliff is not None
                 and r_cliff <= measured_end and r_end != base_end)
        if r_kind == "ramp" and weight == 1.0 and r_own:
            notes.append(lead + f"exclusivity lost in {r_year} ({r_basis}), in or before "
                         f"the periods of {years[0]} the growth rate was struck on (to "
                         f"{level_measured}): {years[0]} as the rate has it already carries "
                         "the share of the fall those periods saw, and the region goes on "
                         "down the erosion curve from there")
        elif r_kind == "ramp" and weight == 1.0:
            notes.append(lead + f"exclusivity lost in {r_year} ({r_basis}), "
                         f"{base_end - r_cliff:.1f} years before the base ends, inside the "
                         f"curve's steep {window_length} years: it goes on down the erosion "
                         "curve from where it stands")
        elif r_kind == "ramp" and weight:
            notes.append(lead + f"exclusivity lost in {r_year} ({r_basis}), "
                         f"{r_end - r_cliff:.1f} years before the base ends, near the end "
                         f"of the curve's steep {window_length} years: {weight:.0%} of it "
                         f"still goes on down the curve and {1.0 - weight:.0%} holds, as a "
                         "line past them does")
        elif r_kind == "follow":
            notes.append(lead + f"exclusivity {r_year} ({r_basis}) is in the base and "
                         "the region follows the line's own fall since, as the US part does")
        elif r_kind == "awaiting":
            notes.append(lead + f"exclusivity {r_year} ({r_basis}) is in the base and the "
                         "region waits on a copy as the US part does")
        elif r_kind in ("hold", "ramp"):
            notes.append(lead + f"exclusivity {r_year or 'already lost'} ({r_basis}) is in "
                         "the base")
        else:
            notes.append(lead + f"loses exclusivity in {r_year} ({r_basis})")
        regional.append({"region": region.get("region"), "label": label, "share": share,
                         "share_basis": region.get("share_basis"), "loe_year": r_year,
                         "loe_basis": r_basis, "in_base": r_in_base,
                         # The share of the region still on the erosion curve: one where
                         # its cliff is ahead, nil where it holds.
                         "eroding": weight if r_year is not None else 0.0,
                         "revenue_after_loe": r_eroded})
    if regions:
        notes.append(f"US: {us_share:.0%} of revenue, on the US date "
                     f"{loe_year or ('already past' if known_past else 'not on file')}")
    held_used = any("held" in (part[-1] or {}) for part in us_parts + region_parts)
    if held_used:
        notes.append(
            f"past its loss of exclusivity with nothing copying it, the line is not held "
            f"flat for ever: from its date, and until a copy comes if one does, its growth "
            f"fades to {-float(held_decline):+.1%} a year in place of {long_run:+.1%}, the "
            f"long-run change of such lines on the book's own revenue (data/held_lines.csv), "
            f"over the {hold_fade} years growth fades over, and its terminal value goes on "
            "at that rate")
    # Erosion is described wherever any part of the line still erodes.
    if in_base and not copied and not record_falling and licence_cliff is None \
            and not entry_chances and not any(r["eroding"] for r in regional):
        erosion_basis = None

    # P&L and valuation over the DCF window only.
    window = [i for i, y in enumerate(years) if y in dcf_years]
    # The first forecast year's growth is measured against what the product already
    # sells, so a book anchored on a reported year is not charged for reaching it.
    opening = (eroded[window[0] - 1] if window and window[0] > 0
               else (scalars.get("base_revenue") if mode == "marketed" else 0.0))
    # The selling a product carries whatever it sells that year: its field force, medical
    # affairs, the launch. Sized on what it sells at its base (a product on sale) or at its
    # own peak (a launch), held in real terms to its loss of exclusivity and halving each
    # year after (cost_structure.for_asset sets the share; roadmap R2, audit W4-04).
    fixed = selling_fixed(scalars, inputs, [years[i] for i in window],
                          [eroded[i] for i in window], opening,
                          inputs.get("fixed_cliff") or loe_year, in_base)
    pnl = fcff([eroded[i] for i in window], [total_patients[i] for i in window],
               scalars, mode, opening=opening,
               growth_investment=inputs.get("growth_investment") or 0.0, fixed=fixed)
    flows = [row["fcff"] for row in pnl]
    # The valuation is anchored on the last completed year, so a forecast that opens
    # later is discounted for the wait. Absent one, the periods are positional and
    # nothing moves.
    base_year = inputs.get("valuation_year")
    window_years = [years[i] for i in window]
    spans = (periods_from(window_years, base_year) if base_year is not None else None)
    pvs = discount(flows, rate, periods=spans)
    # The seeds carry this as terminal_growth_pct, the same key the revenue fade reads
    # above. Reading the shorter name meant a line seeded to grow in the terminal was
    # capitalised at nil: J&J's Abiomed and SURGICAL are seeded at 2.32% and were the
    # only two in the book that lost anything by it, worth $1.45 a share.
    growth = (scalars.get("terminal_growth_pct")
              if scalars.get("terminal_growth_pct") is not None
              else scalars.get("terminal_growth")) or 0.0
    # The revenue the terminal value carries past the horizon, for the future pipeline's
    # room: what each part earned in the final year, its exclusivity and the erosion
    # shape. None where no terminal value is taken, so nothing is carried.
    terminal_tail = None
    if (scalars.get("terminal_mode") or "perpetuity") == "perpetuity":
        last = spans[-1] if spans else len(flows) - 0.5
        tv, tv_pv = terminal_value(flows[-1], growth, rate, last)
        # Each part of the line's final year carries its own exclusivity past the horizon,
        # weighted by what that part earned in the final year.
        end = window_years[-1] if window_years else None
        final = eroded[window[-1]] if window else 0.0
        # The US part is held, falls at the old tail where a competitor's cliff cannot be
        # dated, or goes on down the curve from its cliff, which is the copy's launch
        # where one is selling: never the flat perpetuity once a copy has taken a line
        # (audit W3-11). Each region's parts carry on as they end the forecast.
        parts = [(series[window[-1]], y, held, legacy, extra)
                 for series, y, held, legacy, extra in us_parts]
        parts += [(series[window[-1]], y, held, None, extra)
                  for series, y, held, extra in region_parts]
        if end is not None and final > 0 and rate - growth > 0:
            terminal_tail = {"end": end, "growth": growth, "year1_pct": year1,
                             "decay_pct": decay, "late_decay_pct": late_decay,
                             "late_from_year": late_from,
                             "parts": [[w / final, y, b]
                                       + ([t] if t or extra else [])
                                       + ([extra] if extra else [])
                                       for w, y, b, t, extra in parts if w]}
            multiple = sum(w / final * terminal_multiple(growth, rate, end, y, b, year1,
                                                         decay, late_decay, late_from, t,
                                                         **extra)
                           for w, y, b, t, extra in parts)
            flat = (1.0 + growth) / (rate - growth)
            if abs(multiple - flat) > 1e-9:
                tv = flows[-1] * multiple
                tv_pv = tv / (1.0 + rate) ** last
                notes.append(f"terminal value follows the loss of exclusivity past {end}: "
                             f"{multiple:.2f}x the final year's cash flow against "
                             f"{flat:.2f}x for a flat perpetuity")
    else:
        tv, tv_pv = 0.0, 0.0
        notes.append("no terminal value taken")
    npv = sum(pvs) + tv_pv

    path_basis = (path or {}).get("odds_basis")
    probability, pos_basis = pos(scalars, inputs.get("phase"),
                                 inputs.get("pos_defaults"),
                                 area=inputs.get("therapeutic_area"),
                                 by_area=inputs.get("pos_by_area"),
                                 granular=inputs.get("pos_granular"))
    if path_basis and probability == path["odds"]:
        pos_basis = path_basis
    if probability is None:
        raise ForecastError(["pos (factors, a stated value, or a phase for the "
                             "curated default)"])
    # What the programme still has to spend to reach market, at the chance it is alive to
    # spend it, after tax as the company deducts it (dev_costs; roadmap R2.2, audit W2-07).
    # Until 2026-12-23 the rNPV was the NPV times the probability and no asset carried a
    # dollar of development.
    development = development_cost(inputs, scalars, probability, rate, base_year,
                                   [years[i] for i in window],
                                   [eroded[i] for i in window], fixed)
    rnpv = npv * probability - (development["pv"] if development else 0.0)
    if development:
        notes.append(f"development still to spend: {development['pv']:,.1f}mm after tax "
                     f"at today's value, {development['basis']}")
    share = scalars.get("economics_share")

    # Calibration: the modelled series against every actual on file, partial years shown
    # against the modelled full year they sit inside.
    calibration = []
    modelled_by_year = dict(zip(years, eroded))
    for actual in inputs.get("actuals") or []:
        year = actual.get("fiscal_year")
        if year not in modelled_by_year:
            continue
        modelled = modelled_by_year[year]
        reported = actual.get("value")
        # As filed, and read against the model at the exchange rates the model stands at.
        row = {"year": year, "period": actual.get("period"), "modelled": modelled,
               "reported": actual.get("reported", reported)}
        if "reported" in actual:
            row["at_today"] = reported
        if actual.get("period") == "FY" and reported:
            row["variance_pct"] = (modelled - reported) / reported
        calibration.append(row)

    # A published peak the line cannot reach before its own cliff. The ceiling is
    # somebody's forecast of the product at peak, and a path still well short of it in the
    # LOE year says the peak and the date disagree: Auvelity's 8,000mm against 1,443mm by
    # its 2043 cliff. Flagged, never trimmed, since which of the two is wrong is a
    # question for the seed.
    ceiling = scalars.get("revenue_ceiling_musd")
    if (ceiling and loe_year is not None and not in_base and loe_year in years
            and revenue[years.index(loe_year)] < PEAK_SHORTFALL * ceiling):
        reached = revenue[years.index(loe_year)]
        notes.append(f"the line reaches {reached:,.0f}mm by its {loe_year} LOE, "
                     f"{reached / ceiling:.0%} of its {ceiling:,.0f}mm ceiling: the "
                     "published peak and the cliff disagree, so one of them needs a look")

    if path:
        # The record's own date, for the reader: the engine applied none (sales_paths.py).
        record = inputs.get("record_loe") or {}
        loe_year, in_base, us_cliff = record.get("year"), False, None
        loe_basis = ((record.get("basis") or "no date on file")
                     + ", carried by the yearly sales")
        erosion_basis = None
        # The stand-in date the engine ran on is not something to tell a reader.
        notes[:] = [note for note in notes if "LOE" not in note]
    return {
        "mode": mode, "years": years, "dcf_years": dcf_years,
        # Set where the sales were entered year by year (sales_paths.py).
        "sales_path": sales_paths.shown(path) if path else None,
        # The peak the unapproved indications reach together, taken out of the franchise
        # ceiling before the approved business is grown into it. 0.0 where there are no
        # layers or the mode has no ceiling.
        "layer_peak": out_layer_peak,
        # Each part of the line's revenue before erosion, [{part, kind, revenue}], summing
        # to ``revenue``; and the marketed line's ceiling rule (ceiling_rule), None in the
        # other modes. Both for provenance.py (roadmap R5).
        "components": components, "ceiling_rule": rule_out,
        "growth_own_year": own_year,
        # total is who started each year; treated is who is still on it, which is what
        # meets the price. They are the same series only for a one-time therapy.
        "patients": {"total": total_patients, "treated": treated,
                     "by_indication": per_indication},
        "revenue": revenue, "revenue_after_loe": eroded, "pnl": pnl,
        # The pool and this product's share of it, for franchise mode. None elsewhere.
        "franchise": franchise,
        "wacc": rate, "wacc_basis": rate_basis,
        "pos": probability, "pos_basis": pos_basis,
        # The gate, band, chain and pivotal design behind a granular figure, for the
        # reader; None where the figure came from anywhere else.
        "pos_granular": (inputs.get("pos_granular")
                         if pos_basis == (inputs.get("pos_granular") or {}).get("basis")
                         else None),
        # The placement whatever governs, so a view can read the gate of an asset whose
        # stated probability outranks it. Nothing above reads it.
        "pos_placement": inputs.get("pos_granular"),
        # "stated", or "placeholder curve, ..." where the uptake ceiling and midpoint came
        # from data/curve_defaults.csv rather than the asset. None where no curve is built.
        "curve_basis": curve_basis,
        "loe_year": loe_year, "loe_basis": loe_basis, "erosion_basis": erosion_basis,
        "loe_in_base": in_base,
        # When the US line's cliff falls, as a year and its fraction (cliff_instant): the
        # copy's launch where one is selling. None where the line is held.
        "loe_cliff": (licence_cliff if licence_cliff is not None
                      else None if (in_base and not copied) else us_cliff),
        # Where the line waits on a copy: the biosimilar's licence and the cliff it lands,
        # or the chance a year of one and the chance none comes (R6b).
        "copy_entry": ({"licensed": licence["first"], "cliff": licence_cliff}
                       if licence_cliff is not None else
                       {"kind": "generic", "from": math.floor(entry_chances[0][1]),
                        "to": math.floor(entry_chances[-1][1]), "none": 0.0,
                        "median": _generic_median(entry_chances)}
                       if (entry_chances and entry_kind == "generic") else
                       {"hazard": _entry_rate(entry_row, entry_peak),
                        "from": math.ceil(entry_chances[0][1]) - 1,
                        "to": math.ceil(entry_chances[-1][1]) - 1, "none": entry_none,
                        "peak_musd": entry_peak, "sized_by": entry_sized}
                       if entry_chances else None),
        # The long-run fall a year of a line held past its date with nothing copying it,
        # where any part of this one is (R6b part 2). None where none is.
        "held_decline": float(held_decline) if held_used else None,
        # Set where the US line goes on falling to a competitor already on the market.
        "competitor_tail": ({"rate": tail, "kind": copy_kind, "since": copy_since,
                             "basis": copy_basis,
                             **({"cliff": copy_cliff} if copied else {})}
                            if (in_base and tail) else None),
        # A competitor is selling and the rule could not be applied for want of a split.
        "competitor_unsplit": ({"kind": copy_kind, "since": copy_since}
                               if unsplit else None),
        # The US line's share and each region split off it, with its own date. Empty
        # regions and a US share of one where no regional split is on file.
        "us_share": us_share, "regions": regional,
        # The Medicare negotiated price on the US line, as built: the year it starts, the
        # cut on a year before the cliff, the share of a year the base already carries,
        # what the forecast is charged, and whether it applied (roadmap R8).
        "price_step": step_info,
        # The erosion pair and the net price in force, stated or defaulted, so a control
        # that moves them can start from where they are rather than from a guess.
        "erosion_year1_pct": year1, "erosion_decay_pct": decay, "net_price": price,
        "pv_fcff": sum(pvs), "terminal_value": tv, "terminal_pv": tv_pv,
        "terminal_tail": terminal_tail,
        "npv": npv, "rnpv": rnpv,
        # The development still to spend (dev_costs.tree), after tax, split at the next
        # gate so a leg can be priced (leg_value); None where nothing is left to develop.
        "development": development,
        # What the cost rows were before the loader costed the product (cost_structure).
        "cost_basis": scalars.get("cost_basis"),
        "owner_rnpv": rnpv * share if share is not None else None,
        "partner_rnpv": rnpv * (1.0 - share) if share is not None else None,
        "economics_share": share,
        "calibration": calibration, "notes": notes,
    }


def _layer_prices_scaled(inputs: dict, price) -> list:
    """The indications with any price of their own moved in proportion to a new product
    price. The axis is the price of the product: TAR-210's intravesical course on
    Balversa states a price of its own, and once it did the grid read flat."""
    centre = net_price(inputs.get("scalars") or {})
    indications = inputs.get("indications") or []
    if not centre or price is None:
        return indications
    factor = price / centre
    out = []
    for ind in indications:
        own = ind.get("scalars") or {}
        if not any(own.get(k) is not None for k in ("net_price_per_patient",
                                                    "list_price_per_patient")):
            out.append(ind)
            continue
        own = dict(own)
        for key in ("net_price_per_patient", "list_price_per_patient"):
            if own.get(key) is not None:
                own[key] = own[key] * factor
        out.append({**ind, "scalars": own})
    return out


def sensitivity(inputs: dict, x_key: str, x_values, y_key: str, y_values) -> dict:
    """rNPV over a two-axis grid of scalar assumptions.

    Returns {"x_key", "x_values", "y_key", "y_values", "grid": rows of rNPV, y-major}.
    A cell where the build refuses is None rather than a guess.
    """
    grid = []
    for y in y_values:
        row = []
        for x in x_values:
            variant = dict(inputs)
            variant["scalars"] = dict(inputs.get("scalars") or {})
            variant["scalars"][x_key] = x
            variant["scalars"][y_key] = y
            if "net_price_per_patient" in (x_key, y_key):
                variant["indications"] = _layer_prices_scaled(
                    inputs, x if x_key == "net_price_per_patient" else y)
            try:
                row.append(build(variant)["rnpv"])
            except ForecastError:
                row.append(None)
        grid.append(row)
    return {"x_key": x_key, "x_values": list(x_values),
            "y_key": y_key, "y_values": list(y_values), "grid": grid}
