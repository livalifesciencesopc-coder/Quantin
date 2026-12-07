import duckdb
con=duckdb.connect('study.duckdb')
con.execute("ATTACH '/mnt/user-data/uploads/quantin/quantin.duckdb' AS q (READ_ONLY)")
con.execute("""CREATE OR REPLACE TABLE floats AS
 SELECT cik, CAST("end" AS DATE) AS fend, arg_min(val, filed) AS float_usd, min(CAST(filed AS DATE)) AS filed
 FROM read_csv('/mnt/user-data/uploads/quantin/data/public_float.csv', types={'val':'DOUBLE'}, ignore_errors=true)
 WHERE val > 0 AND form IN ('10-K','10-K/A','10-KT','20-F','40-F') GROUP BY 1,2""")
print(con.execute("select count(*), count(distinct cik), min(fend), max(fend) from floats").fetchall())
# first-filed balance-sheet values, wide
tags=['AssetsCurrent','Liabilities','LiabilitiesAndStockholdersEquity','StockholdersEquity',
 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest','MinorityInterest','PreferredStockValue',
 'CashAndCashEquivalentsAtCarryingValue','ShortTermInvestments','LongTermDebt','LongTermDebtCurrent','LongTermDebtNoncurrent',
 'ShortTermBorrowings','CommonStockSharesOutstanding','InventoryNet','AccountsReceivableNetCurrent','Assets']
con.execute(f"""CREATE OR REPLACE TABLE bs_long AS
 SELECT cik, period_end, tag, CAST(arg_min(value, filed) AS DOUBLE) v, min(filed) filed
 FROM q.facts WHERE period_start IS NULL AND tag IN ({','.join("'"+t+"'" for t in tags)}) AND taxonomy='us-gaap'
 GROUP BY 1,2,3""")
piv=', '.join(f"max(v) FILTER (WHERE tag='{t}') AS {t}" for t in tags)
con.execute(f"""CREATE OR REPLACE TABLE bs AS SELECT cik, period_end, min(filed) FILTER (WHERE tag='AssetsCurrent') AS bs_filed, {piv}
 FROM bs_long GROUP BY 1,2 HAVING max(v) FILTER (WHERE tag='AssetsCurrent') IS NOT NULL""")
con.execute("""CREATE OR REPLACE TABLE bsm AS SELECT *,
  coalesce(Liabilities, LiabilitiesAndStockholdersEquity - coalesce(StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest, StockholdersEquity + coalesce(MinorityInterest,0))) AS liab,
  coalesce(CashAndCashEquivalentsAtCarryingValue,0)+coalesce(ShortTermInvestments,0) AS cash_sti,
  coalesce(LongTermDebt, coalesce(LongTermDebtCurrent,0)+coalesce(LongTermDebtNoncurrent,0))+coalesce(ShortTermBorrowings,0) AS debt
  FROM bs""")
con.execute("CREATE OR REPLACE TABLE bsn AS SELECT *, AssetsCurrent - liab - coalesce(PreferredStockValue,0) AS ncav, cash_sti - debt AS net_cash FROM bsm WHERE liab IS NOT NULL")
print(con.execute("select count(*), count(distinct cik) from bsn").fetchall())
# annual operating cash flow and revenue (first filed), FY durations
con.execute("""CREATE OR REPLACE TABLE flows AS
 SELECT cik, period_end, tag, CAST(arg_min(value, filed) AS DOUBLE) v FROM q.facts
 WHERE period_start IS NOT NULL AND datediff('day', period_start, period_end) BETWEEN 350 AND 380
   AND tag IN ('NetCashProvidedByUsedInOperatingActivities','Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax')
 GROUP BY 1,2,3""")
con.execute("""CREATE OR REPLACE TABLE fy AS SELECT cik, period_end,
  max(v) FILTER (WHERE tag='NetCashProvidedByUsedInOperatingActivities') ocf,
  max(v) FILTER (WHERE tag<>'NetCashProvidedByUsedInOperatingActivities') rev FROM flows GROUP BY 1,2""")
con.execute("CREATE OR REPLACE TABLE lastseen AS SELECT cik, max(filed) last_filed, max(period_end) last_period FROM q.facts GROUP BY 1")
# cases: float date matched to balance sheet at same date (+-7 days)
con.execute("""CREATE OR REPLACE TABLE cases AS
 SELECT f.cik, f.fend, f.float_usd, b.period_end bs_end, b.bs_filed, b.ncav, b.net_cash, b.AssetsCurrent ac, b.liab, b.cash_sti, b.debt,
        b.CommonStockSharesOutstanding sh, b.InventoryNet inv, b.AccountsReceivableNetCurrent ar, b.Assets assets
 FROM floats f JOIN bsn b ON b.cik=f.cik AND abs(datediff('day', b.period_end, f.fend))<=7
 WHERE f.fend BETWEEN DATE '2010-01-01' AND DATE '2022-12-31' AND f.float_usd >= 10e6
 QUALIFY row_number() OVER (PARTITION BY f.cik, f.fend ORDER BY abs(datediff('day', b.period_end, f.fend)))=1""")
print(con.execute("select count(*), count(distinct cik) from cases").fetchall())
print(con.execute("select year(fend) y, count(*) n, sum((ncav>0 and float_usd<=ncav*2/3)::int) nn, sum((net_cash>0 and float_usd<net_cash)::int) nc from cases group by 1 order by 1").fetchall())
