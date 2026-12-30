"""Annual decision points for the earnings-based doors (cheap on normal earnings; franchise in
temporary trouble). One row per company per 10-K: decision date = day the FY's results became
knowable. Uses first-filed values only (what was reported at the time), from the facts store.
US-dollar figures only: a company that reports in another currency (yen, yuan, Canadian
dollars...) would give meaningless ratios against a US-dollar share price, so its non-dollar
values are left out (added 21 Nov 2026).
Output: data/earnings_panel.csv (prices are joined later, on the Mac).
Run: python research/first_pass/earnings_panel.py [path to quantin.duckdb] [out csv]
"""
import sys
import duckdb

db = sys.argv[1] if len(sys.argv) > 1 else "quantin.duckdb"
out = sys.argv[2] if len(sys.argv) > 2 else "data/earnings_panel.csv"
c = duckdb.connect()
c.execute(f"ATTACH '{db}' AS q (READ_ONLY)")
# v4 (25 Nov 2026): a company that changed its SEC number keeps one history. Google Inc. (1288776) became Alphabet (1652044).
c.execute("CREATE VIEW facts AS SELECT * REPLACE (CASE WHEN cik = 1288776 THEN 1652044 ELSE cik END AS cik) FROM q.facts")
# Tag choices (v3, 21 Nov 2026). The first sandbox screen showed 1 company in 5 with no revenue,
# 1 in 10 with no operating cash flow, and many borrowers reading as debt-free, because
# companies file the same figure under different tags. The extra tags were chosen by counting
# which tags held the missing figure for those companies.
REV_TOTAL = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
             "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
             "RevenuesNetOfInterestExpense", "RegulatedAndUnregulatedOperatingRevenue",
             "RegulatedOperatingRevenue", "ElectricUtilityRevenue", "HealthCareOrganizationRevenue",
             "OilAndGasRevenue", "OilAndGasSalesRevenue", "ContractsRevenue", "RevenueMineralSales",
             "RealEstateRevenueNet", "HomeBuildingRevenue", "FoodAndBeverageRevenue")
REV_PARTS = ("SalesRevenueGoodsNet", "SalesRevenueServicesNet")
PRETAX = ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
          "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest")
INTEREST = ("InterestExpense", "InterestAndDebtExpense", "InterestExpenseDebt")
NI = ("NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss")
OCF = ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")
FLOW = ("OperatingIncomeLoss",) + REV_TOTAL + REV_PARTS + PRETAX + INTEREST + NI + OCF
DEBT = ("LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtCurrent", "ShortTermBorrowings",
        "DebtAndCapitalLeaseObligations", "DebtLongtermAndShorttermCombinedAmount",
        "LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent",
        "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities", "DebtCurrent",
        "CapitalLeaseObligations", "CapitalLeaseObligationsCurrent", "CapitalLeaseObligationsNoncurrent",
        "LongTermLineOfCredit", "LineOfCredit", "LinesOfCreditCurrent", "LineOfCreditFacilityAmountOutstanding",
        "NotesPayable", "NotesPayableCurrent", "LongTermNotesPayable",
        "ConvertibleNotesPayable", "ConvertibleNotesPayableCurrent", "ConvertibleLongTermNotesPayable",
        "ConvertibleDebt", "ConvertibleDebtNoncurrent", "SeniorNotes", "SeniorLongTermNotes", "CommercialPaper",
        "SecuredDebt", "UnsecuredDebt", "SecuredLongTermDebt", "UnsecuredLongTermDebt",
        "OtherLongTermDebt", "OtherLongTermDebtNoncurrent", "LoansPayable", "LongTermLoansPayable",
        "NotesAndLoansPayable", "SubordinatedDebt", "DebtInstrumentCarryingAmount", "OtherBorrowings")
BS = DEBT + ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
             "Cash", "ShortTermInvestments", "MarketableSecuritiesCurrent",
             "AvailableForSaleSecuritiesDebtSecuritiesCurrent", "CashCashEquivalentsAndShortTermInvestments",
             "StockholdersEquity", "CommonStockSharesOutstanding",
             "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "MinorityInterest",
             "Assets", "Liabilities", "LiabilitiesAndStockholdersEquity")
q = lambda t: ",".join(f"'{x}'" for x in t)
tagv = lambda t: f"max(v) FILTER (WHERE tag='{t}')"
first = lambda tags: "coalesce(" + ", ".join(tagv(t) for t in tags) + ")"


def nsum(*cols):
    """Sum of the columns that are reported; NULL when none of them is."""
    return f"(CASE WHEN coalesce({', '.join(cols)}) IS NULL THEN NULL ELSE {' + '.join(f'coalesce({c}, 0)' for c in cols)} END)"


c.execute(f"""CREATE TABLE fl AS
  SELECT cik, period_end, tag, CAST(arg_min(value, knowable) AS DOUBLE) v, min(knowable) known
  FROM facts WHERE taxonomy='us-gaap' AND unit='USD' AND period_start IS NOT NULL
   AND datediff('day', period_start, period_end) BETWEEN 350 AND 380 AND tag IN ({q(FLOW)})
  GROUP BY 1,2,3""")
# Revenue (v5, 30 Dec 2026): the largest of the "total revenue" tags, or goods + services when a company splits it that
# way. The largest, not the first, because some companies put a small side item under `Revenues` and the real total under
# another tag (Timken: $124m against $729m of operating income). Three corrections since v4:
#   - only figures already public when the year's results came out (a later restatement under a new tag used to slip in:
#     Microsoft FY2016 showed $91.2bn, first published in Aug 2018, instead of $85.3bn);
#   - sales including excise taxes count only when no figure excluding them exists (Philip Morris, Constellation);
#   - `Revenues` between half and 80% of contract sales means those are before rebates: take the net figure (Mastercard
#     2018-21: $14.95bn net, not $21.8bn).
# Operating income: the reported figure; where a company never tags one, pre-tax income plus
# interest expense stands in for it and `ebit_est` is true.
c.execute(f"""CREATE TABLE fy AS SELECT cik, period_end,
  coalesce({tagv('OperatingIncomeLoss')}, {first(PRETAX)} + coalesce({first(INTEREST)}, 0)) ebit,
  ({tagv('OperatingIncomeLoss')} IS NULL AND {first(PRETAX)} IS NOT NULL) ebit_est,
  {first(NI)} ni,
  {first(OCF)} ocf,
  NULL::DOUBLE rev,
  min(known) FILTER (WHERE tag IN ({q(("OperatingIncomeLoss",) + NI + PRETAX)})) known
  FROM fl GROUP BY 1,2 HAVING known IS NOT NULL""")
early = lambda t: f"max(l.v) FILTER (WHERE l.tag='{t}')"
others = [t for t in REV_TOTAL if t not in ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                                            "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet")]
ex = f"coalesce({early('RevenueFromContractWithCustomerExcludingAssessedTax')}, {early('RevenueFromContractWithCustomerIncludingAssessedTax')})"
c.execute(f"""CREATE TABLE rv AS SELECT cik, period_end,
    CASE WHEN r >= 0.5 * ex AND r <= 0.8 * ex AND ex >= big AND r >= coalesce(ebit, r) THEN r ELSE big END AS rev
  FROM (SELECT f.cik, f.period_end, any_value(f.ebit) ebit, {early('Revenues')} r, {ex} ex,
          greatest({early('Revenues')}, {early('SalesRevenueNet')}, {ex}, {", ".join(early(t) for t in others)}, {nsum(*[early(t) for t in REV_PARTS])}) big
        FROM fy f JOIN fl l ON l.cik = f.cik AND l.period_end = f.period_end AND l.known <= f.known + 45
        WHERE l.tag IN ({q(REV_TOTAL + REV_PARTS)}) GROUP BY 1, 2)""")
c.execute("""CREATE OR REPLACE TABLE fy AS SELECT f.* REPLACE (rv.rev AS rev) FROM fy f LEFT JOIN rv USING (cik, period_end)
  WHERE f.ebit IS NOT NULL OR rv.rev IS NOT NULL""")
c.execute(f"""CREATE TABLE bs AS SELECT cik, period_end,
  {",".join(f"max(v) FILTER (WHERE tag='{t}') AS {t}" for t in BS)}
  FROM (SELECT cik, period_end, tag, CAST(arg_min(value, knowable) AS DOUBLE) v
        FROM facts WHERE taxonomy='us-gaap' AND period_start IS NULL AND tag IN ({q(BS)})
          AND (unit='USD' OR tag='CommonStockSharesOutstanding') GROUP BY 1,2,3)
  GROUP BY 1,2""")
# Debt. Companies tag borrowings in many ways, so work down from the most complete figure:
#   1. long-term debt including its current part, plus short-term borrowings
#   2. else non-current debt plus current debt, each built from whichever tags are reported
#   3. a single "total debt" tag, if it is larger than 1 or 2
#   4. only if none of those exist: the separate notes, credit lines and loans, added up
# Taking the larger figure (never adding 1-3 together) avoids counting one loan twice.
ST = "coalesce(ShortTermBorrowings, " + nsum("CommercialPaper", "LinesOfCreditCurrent", "NotesPayableCurrent",
                                              "ConvertibleNotesPayableCurrent") + ")"
NONCUR = ("coalesce(LongTermDebtNoncurrent, LongTermDebtAndCapitalLeaseObligations, greatest("
          + nsum("LongTermNotesPayable", "coalesce(ConvertibleLongTermNotesPayable, ConvertibleDebtNoncurrent)",
                 "SeniorLongTermNotes", "LongTermLineOfCredit", "OtherLongTermDebtNoncurrent",
                 "LongTermLoansPayable", "CapitalLeaseObligationsNoncurrent")
          + ", " + nsum("SecuredLongTermDebt", "UnsecuredLongTermDebt") + "))")
# DebtCurrent should already include the current part of long-term debt, but some companies
# use it for a small side item (Shaw Group: $1m against $1.7bn), so take the larger.
CUR = ("greatest(DebtCurrent, " + nsum("coalesce(LongTermDebtCurrent, LongTermDebtAndCapitalLeaseObligationsCurrent)", ST) + ")")
LT_ALL = "coalesce(LongTermDebt, LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities)"
D12 = f"coalesce({LT_ALL} + coalesce({ST}, 0), {nsum(NONCUR, CUR)})"
D3 = "coalesce(DebtAndCapitalLeaseObligations, DebtLongtermAndShorttermCombinedAmount)"
D4 = ("greatest(DebtInstrumentCarryingAmount, NotesAndLoansPayable, " + nsum("SecuredDebt", "UnsecuredDebt") + ", "
      + nsum("NotesPayable", "SeniorNotes", "coalesce(ConvertibleNotesPayable, ConvertibleDebt)",
             "coalesce(LineOfCredit, LineOfCreditFacilityAmountOutstanding)", "LoansPayable", "SubordinatedDebt",
             "CapitalLeaseObligations", "OtherBorrowings", "OtherLongTermDebt") + ")")
c.execute(f"""CREATE TABLE bsd AS SELECT *,
  coalesce(greatest({D12}, {D3}), {D4}, 0) AS debt,
  (coalesce({", ".join(DEBT)}) IS NOT NULL) AS debt_reported FROM bs""")
# history known at the decision date: the 4 prior fiscal years (first-filed values, all known earlier)
c.execute("""CREATE TABLE panel AS
  SELECT f.cik, f.period_end AS fy_end, f.known + 1 AS decided, f.ebit, f.ni, f.ocf, f.rev,
    coalesce(b.debt, 0) AS debt,
    -- cash = first cash tag reported + first short-term-investment tag reported (same order as
    -- quantin/measures.py). Taking the first, not the sum, avoids counting one holding twice.
    -- Some companies report only the two combined, under one tag; the larger figure is used.
    greatest(coalesce(b.CashAndCashEquivalentsAtCarryingValue,
                      b.CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents, b.Cash, 0)
               + coalesce(b.ShortTermInvestments, b.MarketableSecuritiesCurrent,
                          b.AvailableForSaleSecuritiesDebtSecuritiesCurrent, 0),
             b.CashCashEquivalentsAndShortTermInvestments) AS cash,
    -- v4: 1 large company in 7 had no equity figure because it files it under another tag (Visa, P&G, Broadcom,
    -- UnitedHealth). Fall back to equity including minority interest less that interest, then assets less liabilities.
    coalesce(b.StockholdersEquity,
             b.StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest - coalesce(b.MinorityInterest, 0),
             b.Assets - b.Liabilities, b.LiabilitiesAndStockholdersEquity - b.Liabilities) AS equity,
    (b.StockholdersEquity IS NULL) AS equity_est, b.CommonStockSharesOutstanding AS bs_shares,
    (SELECT count(*) FROM fy h WHERE h.cik=f.cik AND h.period_end BETWEEN f.period_end - INTERVAL 1700 DAY AND f.period_end
       AND h.ebit IS NOT NULL) AS n_years,
    (SELECT avg(h.ebit) FROM fy h WHERE h.cik=f.cik AND h.period_end BETWEEN f.period_end - INTERVAL 1700 DAY AND f.period_end) AS ebit_avg5,
    (SELECT avg(h.ebit) FROM fy h WHERE h.cik=f.cik AND h.period_end BETWEEN f.period_end - INTERVAL 1700 DAY AND f.period_end - INTERVAL 300 DAY) AS ebit_avg_prior,
    (SELECT count(*) FROM fy h WHERE h.cik=f.cik AND h.period_end BETWEEN f.period_end - INTERVAL 1700 DAY AND f.period_end - INTERVAL 300 DAY
       AND h.rev > 0 AND h.ebit / h.rev >= 0.10) AS good_margin_years,
    (SELECT count(*) FROM fy h WHERE h.cik=f.cik AND h.period_end BETWEEN f.period_end - INTERVAL 1700 DAY AND f.period_end - INTERVAL 300 DAY
       AND h.ebit IS NOT NULL) AS prior_years,
    (SELECT min(h.ebit) FROM fy h WHERE h.cik=f.cik AND h.period_end BETWEEN f.period_end - INTERVAL 1700 DAY AND f.period_end) AS ebit_min5,
    f.ebit_est, coalesce(b.debt_reported, FALSE) AS debt_reported
  FROM fy f LEFT JOIN bsd b ON b.cik=f.cik AND b.period_end=f.period_end
  WHERE f.period_end >= DATE '2007-06-30' AND f.period_end <= current_date""")
c.execute("""CREATE TABLE sh AS SELECT cik, period_end, knowable, tag, CAST(value AS DOUBLE) v FROM facts
  WHERE unit='shares' AND value > 0 AND ((taxonomy='dei' AND tag='EntityCommonStockSharesOutstanding')
     OR (taxonomy='us-gaap' AND tag IN ('CommonStockSharesOutstanding',
         'WeightedAverageNumberOfDilutedSharesOutstanding', 'WeightedAverageNumberOfSharesOutstandingBasic')))""")
c.execute("""CREATE TABLE eps AS SELECT cik, period_end, CAST(arg_min(value, knowable) AS DOUBLE) eps FROM facts
  WHERE taxonomy='us-gaap' AND tag IN ('EarningsPerShareDiluted','EarningsPerShareBasic') AND period_start IS NOT NULL
    AND datediff('day', period_start, period_end) BETWEEN 350 AND 380 GROUP BY 1,2""")
c.execute("""CREATE TABLE out0 AS SELECT p.*, s.v AS shares, s.tag AS shares_tag FROM panel p
  LEFT JOIN sh s ON s.cik=p.cik AND s.knowable <= p.decided AND s.period_end >= p.decided - INTERVAL 200 DAY
  QUALIFY row_number() OVER (PARTITION BY p.cik, p.fy_end
          ORDER BY CASE s.tag WHEN 'EntityCommonStockSharesOutstanding' THEN 1 WHEN 'CommonStockSharesOutstanding' THEN 2
                            WHEN 'WeightedAverageNumberOfDilutedSharesOutstanding' THEN 3 ELSE 4 END,
                   s.period_end DESC, s.knowable DESC) = 1""")
c.execute("""CREATE TABLE out AS SELECT o.* REPLACE (
    coalesce(o.shares, CASE WHEN e.eps > 0 AND o.ni > 0 THEN o.ni / e.eps END) AS shares,
    coalesce(o.shares_tag, CASE WHEN e.eps > 0 AND o.ni > 0 THEN 'implied_from_eps' END) AS shares_tag)
  FROM out0 o LEFT JOIN eps e ON e.cik = o.cik AND e.period_end = o.fy_end""")
# Share count: the cover-page count (dei) first, then the balance-sheet count, then the
# year's weighted-average diluted / basic count. Companies with two or more share classes
# (Visa, Comcast, UPS, Tyson...) report the cover-page count per class, which the SEC's bulk
# facts leave out, so before 21 Nov 2026 they had no share count and dropped out entirely.
print("rows, companies, with shares, 3+ years:", c.execute("SELECT count(*), count(DISTINCT cik), count(shares), count(*) FILTER (WHERE n_years>=3) FROM out").fetchall())
print("with equity, equity from fallback, shares implied from EPS, first/last fiscal year end:", c.execute("SELECT count(equity), count(*) FILTER (WHERE equity_est AND equity IS NOT NULL), count(*) FILTER (WHERE shares_tag='implied_from_eps'), min(fy_end), max(fy_end) FROM out").fetchall())
print("check AMZN, NVDA, V, GOOGL (cik, latest year, rows, with equity, with shares):", c.execute("SELECT cik, max(fy_end), count(*), count(equity), count(shares) FROM out WHERE cik IN (1018724, 1045810, 1403161, 1652044) GROUP BY 1 ORDER BY 1").fetchall())
c.execute(f"COPY out TO '{out}' (HEADER)")
