"""Cash is discounted in the currency it is earned in (roadmap R9, audit W1-06).

Every discount rate in the book is a dollar rate: the ten-year Treasury, the single-A US
yield, a premium implied on the S&P 500 and betas measured against it. That is the right
rate for the dollars a product earns in the United States, whatever currency its owner
reports in. The audit read Novo's, Roche's, GSK's, Sanofi's and Bayer's figures as
local-currency cash flows discounted at US rates. They are mostly dollars: of the 2025
revenue the book splits by region for their products (``asset_revenue_regions``), Novo
sold 56% in the United States, Roche 55%, GSK 59% and Sanofi 61%. A forecast written in
the reporting currency at a fixed exchange rate is the sum of what each product sells in
each currency, so the reporting currency says nothing about the rate. Discounting all of
Roche's cash at the franc's 0.58% ten-year, as a switch to local rates would, credits its
dollar sales with Swiss rates: measured on the 2026-12-24 book that is Roche at 2.5 times
its value, and 1.85 times with the growth moved to Swiss inflation as well.

So the rate follows the sale. The part of a product sold in another currency is worth
what its cash fetches in dollars at the forward rate, discounted at the dollar rate. By
interest parity the forward rate moves by (1 + i_c) / (1 + i_USD) a year, so that is the
same as discounting the part in its own currency at (1 + rate) x (1 + i_c) / (1 + i_USD)
- 1 (``forecast.by_currency``). The whole dollar rate is carried across, premium and cost
of debt included, so nothing of the book's dollar CAPM has to be rebuilt in a currency it
was not measured in. It is the forward-rate conversion the roadmap names, and it needs no
forecast of exchange rates.

Consistency asks that the part's cash grow at that currency's inflation. The forecast's
growth is written in the currency of the sale (a filer's own growth at constant exchange
rates, a nominal-flat terminal value) and its inflation items run at the US breakeven
(T10YIE). The IMF's October 2026 World Economic Outlook puts consumer price inflation in
2031 at 1.9% in the United States and 2.0% in the euro area and in Japan (PCPIPCH), so
the forecast's growth fits the euro and the yen to within a tenth of a point and nothing
is moved. The franc is where it would matter (0.7%), and no region the book splits sells
in francs.

What is mapped, and what is not:
- ``EU`` (Europe as a filer reports it) to the euro, and ``JP`` to the yen. Europe
  includes the United Kingdom, Switzerland and the Nordics; the euro is most of it.
- Everything else stays at the dollar rate: a two-way split's ``INTL``, and ``ROW``,
  ``EM``, ``APAC``, ``ESTROW``, ``CN`` and ``OTHER``, because no one currency describes
  them and the book holds no rate for China's. So does a product with no split on file,
  every pipeline product among them, and every company line. Costs are taken to fall in
  the currency of the sales they serve; the book does not split them.
- A part is priced only where both ten-year yields are stored for the same month
  (``rates_fred.TEN_YEAR``, the OECD's monthly averages): with either missing, the
  product stays at the dollar rate, which is what every test database and a fresh install
  get.
"""

from __future__ import annotations

from fetchers import rates_fred

# Which currency a region of ``asset_revenue_regions`` sells in, where one currency
# describes it. A region not here stays at the dollar rate.
REGION_CURRENCY = {"EU": "EUR", "JP": "JPY"}


def parity(conn, currency: str) -> dict | None:
    """How a dollar rate reads in ``currency``: {factor, local, dollar, month, series}.

    ``factor`` is (1 + i_c) / (1 + i_USD) on the newest month both ten-year yields carry,
    one source and one month for both sides. Exactly 1.0 for the dollar. None where
    either yield is not stored, or the currency has no series."""
    currency = (currency or "USD").strip().upper()
    if currency == "USD":
        return {"factor": 1.0, "local": None, "dollar": None, "month": None,
                "series": None}
    local_series = rates_fred.TEN_YEAR.get(currency)
    if local_series is None:
        return None
    row = conn.execute(
        """SELECT a.as_of AS month, a.value AS local, b.value AS dollar
             FROM market_rates a JOIN market_rates b
               ON b.as_of = a.as_of AND b.series = ?
            WHERE a.series = ? AND a.value IS NOT NULL AND b.value IS NOT NULL
            ORDER BY a.as_of DESC LIMIT 1""",
        (rates_fred.TEN_YEAR["USD"], local_series)).fetchone()
    if row is None:
        return None
    return {"factor": (1.0 + row["local"]) / (1.0 + row["dollar"]), "local": row["local"],
            "dollar": row["dollar"], "month": row["month"], "series": local_series}


def legs(conn, regions) -> list[dict]:
    """The parts of a product sold in a currency other than the dollar that the book can
    price: [{currency, share, factor, local, dollar, month, series, regions}], [] where
    none. ``regions`` is the engine's input (``regional_loe.for_asset``): every region but
    the United States, with its share of the product's revenue."""
    shares: dict = {}
    for region in regions or []:
        currency = REGION_CURRENCY.get(region.get("region"))
        share = region.get("share")
        if currency is None or not share:
            continue
        entry = shares.setdefault(currency, {"share": 0.0, "regions": []})
        entry["share"] += float(share)
        entry["regions"].append(region.get("region"))
    out = []
    for currency in sorted(shares):
        found = parity(conn, currency)
        if found is None:
            continue
        out.append({"currency": currency, "share": shares[currency]["share"],
                    "regions": shares[currency]["regions"], **found})
    return out
