"""Three-statement line map and period classification for EDGAR company facts.

Two jobs, both pure:

1. ``LINES`` names every line we present on the income statement, balance sheet, and
   cash flow statement, and lists the XBRL concepts each one may live under. Concept
   choice is per filer and drifts over time, so every line is a priority list rather
   than a single tag. Lilly never tags GrossProfit and JNJ stopped tagging
   OperatingIncomeLoss in 2015, so a line that resolves for one filer is routinely
   absent for the next. Absent means absent: it renders as a dash, never a zero.

2. ``classify_period`` turns a company-facts entry into a period key. The same concept
   carries full years, discrete quarters, cumulative year-to-date spans, and balance
   sheet instants in one list, distinguished only by their start and end dates.

Cash flow in a 10-Q is cumulative from the year start, not a discrete quarter: Lilly's
Q3 2025 operating cash flow reads 13.588bn covering January to September. Those land
under YTD and are presented as reported. Differencing consecutive quarters would look
tidier and would silently go wrong whenever an earlier quarter is restated, and it
would publish a figure the filer never did.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

# Forms that carry the periods we present. Annual reports for US and foreign filers,
# and the interim reports each of them files. ESEF is an annual financial report in the
# European Single Electronic Format, the route to a filer the SEC never sees (see
# fetchers/financials_esef.py).
FORMS = ("10-K", "10-Q", "20-F", "6-K", "ESEF")

# Period types, as stored in financials.period_type.
FY = "FY"            # a full reported year
Q = "Q"              # a discrete three month period
YTD = "YTD"          # cumulative from the year start: six or nine months
INSTANT = "instant"  # a balance sheet date

DURATION_TYPES = (FY, Q, YTD)


@dataclass(frozen=True)
class Line:
    """One row of one statement.

    ``candidates`` are tried in order and the first that reaches the latest period wins
    (see pick_series). ``derived`` computes the line from two other lines when the filer
    does not tag it; it is exact arithmetic on reported values, and the API marks any
    value produced this way so the UI can say so.
    """

    key: str                      # stored in financials.metric
    label: str
    statement: str                # income | balance | cashflow
    kind: str                     # duration | instant
    candidates: tuple[tuple[str, str], ...] = ()
    derived: tuple[str, str, str] | None = None   # (left_key, "-", right_key)
    role: str = "item"            # item | subtotal | total | memo
    note: str = ""
    # Whether consecutive periods of this line sum. Flows do; per-share figures and
    # averages do not. A fourth quarter is the reported year less the reported nine
    # months, which is only a fact for a line that adds up: doing it to earnings per
    # share would invent a number, since the share count moves between periods.
    additive: bool = True
    # Concepts whose sign is reversed on the way in, so a line reads one way whichever
    # taxonomy carried it. US GAAP tags a rise in receivables as a positive
    # IncreaseDecreaseInAccountsReceivable, and IFRS tags the same rise as a negative
    # AdjustmentsForDecreaseIncreaseInTradeAccountReceivable.
    resign: tuple[str, ...] = ()


# Keys that predate this module stay spelled exactly as they were. comps.py and the
# financials snapshot read them by name, and renaming would orphan the stored history.
_INCOME = (
    Line("Revenues", "Revenue", "income", "duration", role="total", candidates=(
        ("us-gaap", "Revenues"),
        ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
        ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
        ("us-gaap", "SalesRevenueNet"),
        # What a filer used before ASC 606 moved revenue to the contract concepts
        # in 2018. Johnson & Johnson tagged this from 2009 to 2017 and nothing
        # else, so without it their history starts in 2018.
        ("us-gaap", "SalesRevenueGoodsNet"),
        ("us-gaap", "SalesRevenueServicesNet"),
        ("ifrs-full", "Revenue"),
        ("ifrs-full", "RevenueFromContractsWithCustomers"),
        ("ifrs-full", "RevenueFromSaleOfGoods"),
    )),
    Line("CostOfRevenue", "Cost of sales", "income", "duration", candidates=(
        ("us-gaap", "CostOfGoodsAndServicesSold"),
        ("us-gaap", "CostOfRevenue"),
        ("us-gaap", "CostOfGoodsSold"),
        ("ifrs-full", "CostOfSales"),
    )),
    Line("GrossProfit", "Gross profit", "income", "duration", role="subtotal",
         derived=("Revenues", "-", "CostOfRevenue"), candidates=(
             ("us-gaap", "GrossProfit"),
             ("ifrs-full", "GrossProfit"),
         )),
    # The excluding-acquired concept is tried first on purpose. A filer tagging both is
    # using the plain one for the acquired in-process component alone: JNJ puts 0.11bn
    # there against 14.66bn of real spend.
    Line("ResearchAndDevelopmentExpense", "R&D", "income", "duration", candidates=(
        ("us-gaap", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"),
        ("us-gaap", "ResearchAndDevelopmentExpense"),
        ("ifrs-full", "ResearchAndDevelopmentExpense"),
    )),
    Line("SellingGeneralAndAdministrative", "SG&A", "income", "duration", candidates=(
        ("us-gaap", "SellingGeneralAndAdministrativeExpense"),
        ("us-gaap", "GeneralAndAdministrativeExpense"),
        ("ifrs-full", "SellingGeneralAndAdministrativeExpense"),
        ("ifrs-full", "AdministrativeExpense"),
    )),
    Line("OperatingIncomeLoss", "Operating income", "income", "duration", role="subtotal",
         note="Many filers stop tagging this; JNJ last did in 2015.", candidates=(
             ("us-gaap", "OperatingIncomeLoss"),
             ("ifrs-full", "ProfitLossFromOperatingActivities"),
         )),
    Line("IncomeBeforeTax", "Income before tax", "income", "duration", role="subtotal",
         candidates=(
             ("us-gaap",
              "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"),
             ("us-gaap",
              "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"),
             ("ifrs-full", "ProfitLossBeforeTax"),
         )),
    Line("IncomeTaxExpense", "Income tax", "income", "duration", candidates=(
        ("us-gaap", "IncomeTaxExpenseBenefit"),
        ("ifrs-full", "IncomeTaxExpenseContinuingOperations"),
    )),
    Line("NetIncomeLoss", "Net income", "income", "duration", role="total", candidates=(
        ("us-gaap", "NetIncomeLoss"),
        # What a filer with no outside owners may tag instead: Solid Biosciences has tagged
        # only this since 2021. Read only where the line above does not reach the period.
        ("us-gaap", "ProfitLoss"),
        ("ifrs-full", "ProfitLoss"),
    )),
    Line("EarningsPerShareDiluted", "Diluted EPS", "income", "duration", role="memo",
         additive=False, candidates=(
             ("us-gaap", "EarningsPerShareDiluted"),
             ("ifrs-full", "DilutedEarningsLossPerShare"),
         )),
    # The IFRS element is AdjustedWeightedAverageShares, the weighted average adjusted
    # for the effects of dilutive potential shares (IAS 33). The name this line read
    # before 2026-12-27, WeightedAverageNumberOfDilutedOrdinarySharesOutstanding, is in
    # no release of the taxonomy, so every IFRS filer fell to its cover count or to net
    # income over earnings per share: argenx's divisor was its 61.88mm shares in issue
    # against 66.03mm diluted, GSK's its 4,315mm in issue, treasury shares included,
    # against 4,117mm (audit BS-5).
    Line("WeightedAverageDilutedShares", "Diluted shares", "income", "duration",
         role="memo", additive=False, candidates=(
             ("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding"),
             ("ifrs-full", "AdjustedWeightedAverageShares"),
         )),
)

_BALANCE = (
    Line("CashAndEquivalents", "Cash and equivalents", "balance", "instant", candidates=(
        ("us-gaap", "CashAndCashEquivalentsAtCarryingValue"),
        ("us-gaap",
         "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"),
        ("ifrs-full", "CashAndCashEquivalents"),
    )),
    # A clinical-stage biotech keeps its runway in marketable securities, not in the
    # cash line, and tags them half a dozen ways. Reading only the two tags this began
    # with put Intellia's liquidity at 135m against a real 376m, and its runway at four
    # months against twelve, which is the difference between a going-concern alarm and a
    # normal financing calendar.
    #
    # A line's total first, then the kinds of security it is made of. The candidate that
    # reaches the newest balance sheet wins, so a part listed ahead of the total takes the
    # line from it: Pfizer's face line is "Short-term investments", tagged
    # OtherShortTermInvestments ($12,448mm at 2026-09-27), and its notes tag the
    # available-for-sale debt securities inside it ($9,118mm), which read as the whole
    # until the order was put right (audit BS-4, 2026-12-27). Incyte's marketable
    # securities sit under the concept that leaves accrued interest out, $579mm at
    # 2026-09-30 that no candidate read.
    Line("ShortTermInvestments", "Short-term investments", "balance", "instant",
         candidates=(
             ("us-gaap", "ShortTermInvestments"),
             ("us-gaap", "OtherShortTermInvestments"),
             ("us-gaap", "MarketableSecuritiesCurrent"),
             ("us-gaap", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"),
             ("us-gaap", "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent"),
             ("us-gaap", "AvailableForSaleSecuritiesCurrent"),
             ("us-gaap", "DebtSecuritiesAvailableForSaleCurrent"),
             # Debt securities held to maturity, at amortised cost. uniQure moved its runway
             # into them in Q3 2026 and tags nothing else: reading only the tags above put
             # its cash at 98m against a filed 768m (10-Q 0001104659-26-122367).
             ("us-gaap", "DebtSecuritiesHeldToMaturityAmortizedCostAfterAllowanceForCreditLossCurrent"),
             ("us-gaap", "HeldToMaturitySecuritiesCurrent"),
             ("ifrs-full", "CurrentFinancialAssetsAtFairValueThroughProfitOrLoss"),
         )),
    # Held separately because it is not working capital. A company can reach it, and its
    # own runway guidance counts it, but a reader should be able to see the split.
    Line("LongTermInvestments", "Long-term investments", "balance", "instant",
         candidates=(
             ("us-gaap", "MarketableSecuritiesNoncurrent"),
             ("us-gaap", "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent"),
             ("us-gaap", "AvailableForSaleSecuritiesNoncurrent"),
             ("us-gaap", "LongTermInvestments"),
         )),
    # The broad concept first, where a filer tags it, and trade receivables alone where it
    # tags only those (Novo, Novartis, Sanofi). Incyte tags the net figure without "current".
    Line("AccountsReceivable", "Receivables", "balance", "instant", candidates=(
        ("us-gaap", "AccountsReceivableNetCurrent"),
        ("ifrs-full", "TradeAndOtherCurrentReceivables"),
        ("us-gaap", "AccountsReceivableNet"),
        ("ifrs-full", "CurrentTradeReceivables"),
    )),
    Line("Inventory", "Inventory", "balance", "instant", candidates=(
        ("us-gaap", "InventoryNet"),
        ("ifrs-full", "Inventories"),
    )),
    Line("TotalCurrentAssets", "Total current assets", "balance", "instant",
         role="subtotal", candidates=(
             ("us-gaap", "AssetsCurrent"),
             ("ifrs-full", "CurrentAssets"),
         )),
    Line("PropertyPlantAndEquipmentNet", "Property, plant and equipment", "balance",
         "instant", candidates=(
             ("us-gaap", "PropertyPlantAndEquipmentNet"),
             ("ifrs-full", "PropertyPlantAndEquipment"),
         )),
    Line("Goodwill", "Goodwill", "balance", "instant", candidates=(
        ("us-gaap", "Goodwill"),
        ("ifrs-full", "Goodwill"),
    )),
    Line("IntangibleAssets", "Intangibles excluding goodwill", "balance", "instant",
         candidates=(
             ("us-gaap", "IntangibleAssetsNetExcludingGoodwill"),
             ("us-gaap", "FiniteLivedIntangibleAssetsNet"),
             ("ifrs-full", "IntangibleAssetsOtherThanGoodwill"),
         )),
    Line("Assets", "Total assets", "balance", "instant", role="total", candidates=(
        ("us-gaap", "Assets"),
        ("ifrs-full", "Assets"),
    )),
    Line("AccountsPayable", "Payables", "balance", "instant", candidates=(
        ("us-gaap", "AccountsPayableCurrent"),
        ("ifrs-full", "TradeAndOtherCurrentPayables"),
        ("ifrs-full", "TradeAndOtherCurrentPayablesToTradeSuppliers"),
        ("ifrs-full", "TradeAndOtherPayablesToTradeSuppliers"),
    )),
    Line("TotalCurrentLiabilities", "Total current liabilities", "balance", "instant",
         role="subtotal", candidates=(
             ("us-gaap", "LiabilitiesCurrent"),
             ("ifrs-full", "CurrentLiabilities"),
         )),
    # TotalDebt has its own fallback ladder (combined tag, else long-term split, else
    # the single long-term tag) and is resolved by select_total_debt, not from here.
    Line("TotalDebt", "Total debt", "balance", "instant"),
    Line("Liabilities", "Total liabilities", "balance", "instant", role="subtotal",
         candidates=(
             ("us-gaap", "Liabilities"),
             ("ifrs-full", "Liabilities"),
         )),
    Line("StockholdersEquity", "Total equity", "balance", "instant", role="total",
         candidates=(
             ("us-gaap", "StockholdersEquity"),
             ("us-gaap",
              "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
             ("ifrs-full", "Equity"),
         )),
    Line("NetDebt", "Net debt", "balance", "instant", role="memo",
         derived=("TotalDebt", "-", "CashAndEquivalents")),
    # The share awards a loss-maker's diluted count leaves out as anti-dilutive, read by
    # forecast_view.award_overhang (audit W1-15, W5-14). Counts and a price per share, so
    # memo lines that never sum. The SEC's company facts carry only facts with no
    # dimension: a filer that tags its restricted and performance units by award type
    # alone files no total here, and its units are not counted.
    Line("OptionsOutstanding", "Options outstanding", "balance", "instant", role="memo",
         additive=False, candidates=(
             ("us-gaap",
              "ShareBasedCompensationArrangementByShareBasedPaymentAwardOptionsOutstandingNumber"),
             ("ifrs-full", "NumberOfShareOptionsOutstandingInSharebasedPaymentArrangement"),
         )),
    Line("OptionsExercisePrice", "Options' average exercise price", "balance", "instant",
         role="memo", additive=False, candidates=(
             ("us-gaap",
              "ShareBasedCompensationArrangementByShareBasedPaymentAwardOptionsOutstandingWeightedAverageExercisePrice"),
             ("ifrs-full",
              "WeightedAverageExercisePriceOfShareOptionsOutstandingInSharebasedPaymentArrangement"),
         )),
    Line("UnvestedShareUnits", "Unvested share units", "balance", "instant", role="memo",
         additive=False, candidates=(
             ("us-gaap",
              "ShareBasedCompensationArrangementByShareBasedPaymentAwardEquityInstrumentsOtherThanOptionsNonvestedNumber"),
         )),
    # The losses a filer carries forward against future profit, as its tax note states
    # them, for the tax the company pays on its whole profit (forecast_view.company_bridge,
    # roadmap R2.5 of the 2026-12-18 audit). A memo line: a balance, never summed. Nothing
    # is estimated where a filer tags none (an accumulated deficit is not a tax loss).
    Line("OperatingLossCarryforwards", "Operating loss carryforwards", "balance", "instant",
         role="memo", additive=False, candidates=(
             ("us-gaap", "OperatingLossCarryforwards"),
         )),
)

_CASHFLOW = (
    Line("CashFlowOperating", "Cash from operations", "cashflow", "duration",
         role="total", candidates=(
             ("us-gaap", "NetCashProvidedByUsedInOperatingActivities"),
             ("us-gaap",
              "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"),
             ("ifrs-full", "CashFlowsFromUsedInOperatingActivities"),
         )),
    # Tagged as a positive outflow, which is how the filer presents it and what makes
    # free cash flow a plain subtraction. Nothing is re-signed.
    Line("CapitalExpenditure", "Capital expenditure", "cashflow", "duration",
         note="Reported as a positive outflow.", candidates=(
             ("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment"),
             ("us-gaap", "PaymentsToAcquireOtherPropertyPlantAndEquipment"),
             ("us-gaap", "PaymentsToAcquireProductiveAssets"),
             # A filer can change the concept it tags capital spending under and leave
             # the series stopping dead: Lantheus moved off ProductiveAssets after 2023
             # and Incyte after 2022, so both carried revenue to 2025 and capex to 2023
             # and 2022, and no free cash margin could be struck for either. These two
             # sit after the ones above, and a candidate only wins when it reaches the
             # latest period, so a filer whose standard line is current keeps it.
             # Capital improvements first: Lantheus tags both, and its OtherProductive
             # line reads nil in 2025 where its improvements line reads $36.1mm.
             ("us-gaap", "PaymentsForCapitalImprovements"),
             ("us-gaap", "PaymentsToAcquireOtherProductiveAssets"),
             ("ifrs-full", "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"),
             # Sanofi reports one payments line covering fixed and intangible assets
             # together and no PP&E-only figure, so this is its capital expenditure as
             # filed; it sits last, so a filer with the narrower line keeps that one.
             ("ifrs-full",
              "PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwill"
              "InvestmentPropertyAndOtherNoncurrentAssets"),
         )),
    Line("FreeCashFlow", "Free cash flow", "cashflow", "duration", role="subtotal",
         derived=("CashFlowOperating", "-", "CapitalExpenditure")),
    Line("CashFlowInvesting", "Cash from investing", "cashflow", "duration",
         role="subtotal", candidates=(
             ("us-gaap", "NetCashProvidedByUsedInInvestingActivities"),
             ("us-gaap",
              "NetCashProvidedByUsedInInvestingActivitiesContinuingOperations"),
             ("ifrs-full", "CashFlowsFromUsedInInvestingActivities"),
         )),
    Line("CashFlowFinancing", "Cash from financing", "cashflow", "duration",
         role="subtotal", candidates=(
             ("us-gaap", "NetCashProvidedByUsedInFinancingActivities"),
             ("us-gaap",
              "NetCashProvidedByUsedInFinancingActivitiesContinuingOperations"),
             ("ifrs-full", "CashFlowsFromUsedInFinancingActivities"),
         )),
    Line("DepreciationAndAmortisation", "Depreciation and amortisation", "cashflow",
         "duration", role="memo", candidates=(
             ("us-gaap", "DepreciationDepletionAndAmortization"),
             ("us-gaap", "DepreciationAmortizationAndAccretionNet"),
             ("ifrs-full", "DepreciationAndAmortisationExpense"),
         )),
    # Filers that tag no combined figure tag these two instead. Kept apart, and summed
    # only where the combined line is absent: AbbVie's depreciation is 0.8bn against
    # 7.4bn of amortisation, so taking depreciation for the pair understates it tenfold.
    Line("Depreciation", "Depreciation", "cashflow", "duration", role="memo",
         candidates=(
             ("us-gaap", "Depreciation"),
             ("ifrs-full", "DepreciationPropertyPlantAndEquipment"),
             # Novo tags plant depreciation only with right-of-use assets folded in.
             # Last, so a filer that separates the two is read on plant alone.
             ("ifrs-full", "DepreciationPropertyPlantAndEquipmentIncludingRightofuseAssets"),
         )),
    Line("AmortisationOfIntangibles", "Amortisation of intangibles", "cashflow",
         "duration", role="memo", candidates=(
             ("us-gaap", "AmortizationOfIntangibleAssets"),
             ("ifrs-full", "AmortisationIntangibleAssetsOtherThanGoodwill"),
         )),
    # Cash paid for assets rather than whole businesses: a licence, a molecule, an
    # in-process programme. Lilly buys this way more than it buys companies, so its
    # business-combination line reads 0.3bn against 3.0bn of in-process R&D bought. Kept
    # as separate lines and summed, since a filer may report one, the other, or both.
    Line("AcquiredIprd", "In-process R&D acquired", "cashflow", "duration", role="memo",
         candidates=(
             ("us-gaap", "PaymentsToAcquireInProcessResearchAndDevelopment"),
         )),
    Line("AcquiredIntangibles", "Intangible assets acquired", "cashflow", "duration",
         role="memo", candidates=(
             ("us-gaap", "PaymentsToAcquireIntangibleAssets"),
             ("ifrs-full",
              "PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities"),
         )),
    # Cash actually paid for businesses, which is the hard number behind the deal feed.
    Line("AcquisitionsNet", "Acquisitions, net of cash acquired", "cashflow", "duration",
         role="memo", note="Cash paid for businesses, net of cash acquired.",
         candidates=(
             ("us-gaap", "PaymentsToAcquireBusinessesNetOfCashAcquired"),
             ("us-gaap", "PaymentsToAcquireBusinessesGross"),
             # Last, so it is only read where a filer publishes no primary line. Lilly
             # files this and nothing else for its business combinations.
             ("us-gaap", "OtherPaymentsToAcquireBusinesses"),
             ("ifrs-full",
              "CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities"),
         )),
    Line("ShareBasedCompensation", "Share-based compensation", "cashflow", "duration",
         role="memo", candidates=(
             ("us-gaap", "ShareBasedCompensation"),
             ("ifrs-full", "ShareBasedPaymentsExpense"),
         )),
    # What the shareholders were paid, which the sum of the parts takes off for the time
    # since the balance sheet (forecast_view._dividends). An IFRS filer tags the line one
    # of four ways. Read under the first alone, Novartis ($7,818mm in 2025), Sanofi
    # (EUR 4,772mm) and GSK (GBP 2,564mm) had no dividend on file, and a value struck on
    # their year-end balance sheets a year later still held it (audit BS-2, 2026-12-27).
    # The parent's holders first, where a filer splits them from its minorities'; the
    # plain DividendsPaid last, since a statement of changes in equity may carry the
    # minorities' in it.
    Line("DividendsPaid", "Dividends paid", "cashflow", "duration", role="memo",
         note="Reported as a positive outflow.", candidates=(
             ("us-gaap", "PaymentsOfDividends"),
             ("us-gaap", "PaymentsOfOrdinaryDividends"),
             ("us-gaap", "PaymentsOfDividendsCommonStock"),
             ("ifrs-full", "DividendsPaidClassifiedAsFinancingActivities"),
             ("ifrs-full",
              "DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities"),
             ("ifrs-full", "DividendsPaidClassifiedAsOperatingActivities"),
             ("ifrs-full", "DividendsPaid"),
         )),
    Line("ShareRepurchases", "Buybacks", "cashflow", "duration", role="memo",
         note="Reported as a positive outflow.", candidates=(
             ("us-gaap", "PaymentsForRepurchaseOfCommonStock"),
             ("ifrs-full", "PaymentsToAcquireOrRedeemEntitysShares"),
         )),
)

# Lines fetched and stored but never drawn, because they answer a question about the
# statements rather than appearing on one. ``lines_for`` only serves the three statements
# in STATEMENTS, so nothing here reaches the UI.
_REFERENCE = (
    # Whether this filer's research figure already has acquired in-process cost taken out
    # of it. The R&D line above tries the excluding concept first, so where the filer
    # publishes it this row carries the same value, and where it does not this row is
    # absent. That absence is the whole point: the allocation band needs to know which of
    # the two it is holding before it can draw cash paid for in-process research beside
    # research expense, because on a plain-tag filer the one is inside the other.
    Line("ResearchExcludingAcquiredIprd", "R&D excluding acquired in-process cost",
         "reference", "duration", role="memo", candidates=(
             ("us-gaap", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"),
         )),
    # Selling and marketing, and general and administrative, where a filer shows them on
    # lines of their own. The SG&A line above is their sum where the filer tags no
    # combined figure (companyfacts.sga_from_parts): BioNTech files EUR 110.0mm and
    # EUR 514.4mm for 2025 and nothing combined, so it had no SG&A on file at all, and
    # Lantheus's SG&A read its $275.1mm of general and administrative cost without its
    # $178.7mm of sales and marketing (audit CR-6, 2026-12-27). Kept as lines so the
    # filer's own split is on file beside the pooled one the cost stack uses.
    Line("SellingAndMarketingExpense", "Selling and marketing", "reference", "duration",
         role="memo", candidates=(
             ("us-gaap", "SellingAndMarketingExpense"),
             ("us-gaap", "SellingExpense"),
             ("ifrs-full", "SalesAndMarketingExpense"),
             ("ifrs-full", "SellingExpense"),
         )),
    Line("GeneralAndAdministrativeExpense", "General and administrative", "reference",
         "duration", role="memo", candidates=(
             ("us-gaap", "GeneralAndAdministrativeExpense"),
             ("ifrs-full", "GeneralAndAdministrativeExpense"),
             ("ifrs-full", "AdministrativeExpense"),
         )),
    # The R&D line with acquired in-process R&D taken out wherever it sits inside it, for
    # every year, and for each year-to-date span whose in-process amount the filer tags (a
    # nil included), which is what the research budget's trailing twelve months is built
    # from (cost_structure.company). A filer that presents it on a line of its own already
    # reports R&D without it; Merck expenses it inside R&D, $11.4bn of its $30.5bn in 2023
    # and $13.8bn of its $22.3bn in the first half of 2026. Resolved by
    # companyfacts.rd_less_expensed_iprd rather than by a ladder of concepts. No discrete
    # quarter is stored, since nothing reads one.
    Line("ResearchLessExpensedIprd", "R&D less acquired in-process R&D expensed in it",
         "reference", "duration", role="memo"),
    # Interest paid, where it sits inside operating cash flow. Free cash flow is struck
    # after it there, and a valuation that also subtracts net debt takes the cost of the
    # debt off twice unless it is added back. US GAAP always classifies interest paid as
    # operating, so both US concepts belong here, the net-of-capitalised one first. IFRS
    # lets a filer choose, and only the operating choice is read into this line.
    Line("InterestPaidOperating", "Interest paid, in operating cash flow", "reference",
         "duration", role="memo", candidates=(
             ("us-gaap", "InterestPaidNet"),
             ("us-gaap", "InterestPaid"),
             ("ifrs-full", "InterestPaidClassifiedAsOperatingActivities"),
         )),
    # Marketable securities held beyond a year: debt securities a filer counts in its own
    # liquidity, as Vertex does in its "total cash, cash equivalents and marketable
    # securities" of $13.6bn, of which $5.8bn is long-term. Kept apart from long-term
    # investments, which is broader and carries equity stakes: Lilly's $3.9bn is its
    # strategic holdings, and it is not cash in any sense.
    Line("MarketableSecuritiesNoncurrent", "Long-term marketable securities", "reference",
         "instant", role="memo", candidates=(
             ("us-gaap", "MarketableSecuritiesNoncurrent"),
             ("us-gaap", "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent"),
             ("us-gaap", "HeldToMaturitySecuritiesNoncurrent"),
             ("us-gaap", "DebtSecuritiesHeldToMaturityAmortizedCostAfterAllowanceForCreditLossNoncurrent"),
         )),
    # The IFRS filer that books interest under financing instead. Its free cash flow is
    # already struck before interest, so there is nothing to add back, and this line is
    # what shows that the check was made rather than that the data was missing.
    Line("InterestPaidFinancing", "Interest paid, in financing cash flow", "reference",
         "duration", role="memo", candidates=(
             ("ifrs-full", "InterestPaidClassifiedAsFinancingActivities"),
         )),
    # Working capital as it moved operating cash flow, each line signed as its cash effect:
    # negative where receivables or inventories grew, positive where payables did. Read off
    # the cash flow statement rather than the balance sheet, because a balance sheet also
    # moves with what an acquisition brought and with currency translation, neither of which
    # is cash in operations. Amgen's balance sheet grew $3.8bn of working capital over 2023
    # to 2025, most of it Horizon's inventory at fair value, while its cash flow statement
    # shows a release of $1.0bn.
    #
    # Payables come in two lines. Some filers present them only together with accrued
    # liabilities (Lilly, AbbVie, Johnson & Johnson, Regeneron), and that line stands in
    # for payables where the narrow one is not tagged, since it is what the filer reports.
    Line("ReceivablesCashEffect", "Change in receivables, as its cash effect", "reference",
         "duration", role="memo",
         resign=("IncreaseDecreaseInAccountsReceivable", "IncreaseDecreaseInReceivables",
                 "IncreaseDecreaseInAccountsAndOtherReceivables"),
         candidates=(
             ("us-gaap", "IncreaseDecreaseInAccountsReceivable"),
             ("us-gaap", "IncreaseDecreaseInReceivables"),
             ("us-gaap", "IncreaseDecreaseInAccountsAndOtherReceivables"),
             ("ifrs-full", "AdjustmentsForDecreaseIncreaseInTradeAccountReceivable"),
             ("ifrs-full", "AdjustmentsForDecreaseIncreaseInTradeAndOtherReceivables"),
         )),
    Line("InventoriesCashEffect", "Change in inventories, as its cash effect", "reference",
         "duration", role="memo", resign=("IncreaseDecreaseInInventories",),
         candidates=(
             ("us-gaap", "IncreaseDecreaseInInventories"),
             ("ifrs-full", "AdjustmentsForDecreaseIncreaseInInventories"),
         )),
    Line("PayablesCashEffect", "Change in payables, as its cash effect", "reference",
         "duration", role="memo", candidates=(
             ("us-gaap", "IncreaseDecreaseInAccountsPayable"),
             ("us-gaap", "IncreaseDecreaseInAccountsPayableTrade"),
             ("ifrs-full", "AdjustmentsForIncreaseDecreaseInTradeAccountPayable"),
         )),
    Line("PayablesAccruedCashEffect",
         "Change in payables and accrued liabilities, as its cash effect", "reference",
         "duration", role="memo", candidates=(
             ("us-gaap", "IncreaseDecreaseInAccountsPayableAndAccruedLiabilities"),
             ("ifrs-full", "AdjustmentsForIncreaseDecreaseInTradeAndOtherPayables"),
             # Biogen presents payables, accrued expenses and other liabilities as one line
             # and tags it here.
             ("us-gaap", "IncreaseDecreaseInAccruedLiabilities"),
         )),
)

LINES: tuple[Line, ...] = _INCOME + _BALANCE + _CASHFLOW + _REFERENCE
LINES_BY_KEY: dict[str, Line] = {line.key: line for line in LINES}
STATEMENTS = ("income", "balance", "cashflow")
STATEMENT_LABELS = {"income": "Income statement", "balance": "Balance sheet",
                    "cashflow": "Cash flow"}

# What a common-size column divides by. Sales for the two flow statements, the balance
# sheet total for the balance sheet. Cash flow's base is not one of its own lines, and
# its columns are cumulative while the income statement's are discrete, so the base has
# to be read at each column's own period rather than borrowed from another statement's
# grid position.
COMMON_SIZE_BASE = {"income": "Revenues", "balance": "Assets", "cashflow": "Revenues"}


def lines_for(statement: str) -> tuple[Line, ...]:
    return tuple(line for line in LINES if line.statement == statement)


# --- period classification ----------------------------------------------
# A 52/53-week year ends on the same weekday each year, so its end drifts across 31
# December: Johnson & Johnson's 2022 ended on 1 January 2023 and Exelixis's 2025 on
# 2 January 2026. Such a year belongs to the year it mostly falls in. The drift is at most
# a few days, so a week is the window.
_YEAR_END_DRIFT_DAYS = 7


def fiscal_year_of(end: str) -> int:
    """The fiscal year a period belongs to, from its end date ("2026-01-02" or "20260102").

    A period ending in the first week of January belongs to the year before. Reading the
    year off the end date labelled Exelixis's fiscal 2025 as 2026, and gave Johnson &
    Johnson's fiscal 2022 (ended 1 January 2023) and fiscal 2023 (ended 31 December 2023)
    the same year, so anything keyed by year kept one and dropped the other. The filing's
    own ``fy`` cannot settle it: that is the year of the report, which every comparative
    column in it carries too.
    """
    digits = str(end).replace("-", "")
    year, month, day = int(digits[:4]), int(digits[4:6]), int(digits[6:8])
    return year - 1 if month == 1 and day <= _YEAR_END_DRIFT_DAYS else year


def classify_period(entry: dict) -> tuple[str, str] | None:
    """Map a company-facts entry to (period_end, period_type), or None to ignore it.

    Duration buckets are deliberately loose. Fiscal years run 52 or 53 weeks, so JNJ's
    2025 "year" is 364 days ending on a Sunday, and a quarter is anywhere from 89 to 92
    days. Anything that fits no bucket (a two month stub, a five year cumulative) is
    dropped rather than guessed at.
    """
    end = entry.get("end")
    if not end or entry.get("form") not in FORMS:
        return None
    start = entry.get("start")
    if not start:
        return end, INSTANT
    try:
        days = (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days
    except ValueError:
        return None
    if 340 <= days <= 380:
        return end, FY
    if 80 <= days <= 100:
        return end, Q
    if 150 <= days <= 300:      # six or nine months, cumulative from the year start
        return end, YTD
    return None


def duration_label(entry: dict) -> str | None:
    """"3M", "6M", "9M" or "12M" for a duration entry; None for an instant.

    The months a figure covers are a fact about the filing. Which fiscal quarter that
    makes it is not, since it depends on the filer's year end, so that is worked out in
    the API layer where the whole series is in hand.
    """
    start, end = entry.get("start"), entry.get("end")
    if not start or not end:
        return None
    try:
        days = (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days
    except ValueError:
        return None
    for months, low, high in ((3, 80, 100), (6, 150, 200), (9, 250, 300),
                              (12, 340, 380)):
        if low <= days <= high:
            return f"{months}M"
    return None
