"""Post-earnings drift, price version: earnings releases = 8-K item 2.02 (from Aug 2004). Reaction = return from the close before the filing to the close the day after, minus SPY.
Rule fixed in advance: buy at the close the day after if the excess reaction is +5% or more; hold 60 trading days; equal weight across live positions; cash otherwise.
Contrast: reactions of -5% or worse. Liquid 1,000 universe at the prior month-end. Mac only."""
import csv, duckdb, pandas as pd, numpy as np, pickle
c=duckdb.connect(); c.execute("SET threads=4")
rows=[r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r)>4 and len(r[0])>=10 and r[0][4]=="-" and r[1]]
spy=pd.DataFrame([(pd.Timestamp(r[0][:10]),float(r[1])) for r in rows],columns=["date","c"]); c.register("spy",spy)
c.execute("CREATE TABLE u AS SELECT * FROM '/tmp/st_universe.parquet'")
c.execute("""CREATE TABLE tk AS SELECT CAST(regexp_extract(secfilings, 'CIK=0*([0-9]+)', 1) AS BIGINT) cik, ticker, firstpricedate, lastpricedate FROM 'data/sharadar/tickers.parquet'
  WHERE "table"='SEP' AND secfilings IS NOT NULL AND regexp_extract(secfilings, 'CIK=0*([0-9]+)', 1) <> ''""")
c.execute("CREATE TABLE ut AS SELECT DISTINCT ticker FROM u WHERE m >= DATE '2004-01-01'")
c.execute("""CREATE TABLE px AS SELECT s.ticker, s.date::DATE date, s.closeadj c, row_number() OVER (PARTITION BY s.ticker ORDER BY s.date) k FROM 'data/sharadar/stocks.parquet' s JOIN ut USING (ticker)
  WHERE s.date >= DATE '2004-06-01' AND s.closeadj > 0""")
c.execute("CREATE TABLE sp AS SELECT date::DATE date, c FROM spy")
c.execute("""CREATE TABLE ev AS
  WITH f AS (SELECT DISTINCT cik, filed::DATE filed FROM 'data/filings.parquet' WHERE form='8-K' AND items LIKE '%2.02%'),
  ft AS (SELECT f.cik, f.filed, tk.ticker FROM f JOIN tk ON tk.cik=f.cik AND f.filed BETWEEN tk.firstpricedate AND tk.lastpricedate),
  fu AS (SELECT ft.* FROM ft JOIN u ON u.ticker=ft.ticker AND u.m = date_trunc('month', ft.filed) - INTERVAL 1 MONTH),
  k0 AS (SELECT fu.ticker, fu.filed, min(px.k) k0 FROM fu JOIN px ON px.ticker=fu.ticker AND px.date >= fu.filed AND px.date <= fu.filed + 6 GROUP BY 1,2)
  SELECT k0.ticker, k0.filed, k0.k0, a.c ca, b.c cb, a.date da, b.date db FROM k0 JOIN px a ON a.ticker=k0.ticker AND a.k=k0.k0-1 JOIN px b ON b.ticker=k0.ticker AND b.k=k0.k0+1
  QUALIFY row_number() OVER (PARTITION BY k0.ticker, date_trunc('quarter', k0.filed) ORDER BY k0.filed)=1""")
c.execute("""CREATE TABLE ev2 AS SELECT ev.*, cb/ca-1 - (sb.c/sa.c-1) xr FROM ev JOIN sp sa ON sa.date = (SELECT max(date) FROM sp WHERE date<=ev.da) JOIN sp sb ON sb.date=(SELECT max(date) FROM sp WHERE date<=ev.db)""")
print(c.execute("SELECT count(*), avg((xr>=.05)::INT), avg((xr<=-.05)::INT), min(filed), max(filed) FROM ev2").fetchall())
res={}
for nm,cond in (("win","xr >= 0.05"),("lose","xr <= -0.05"),("all","TRUE")):
    d=c.execute(f"""WITH e AS (SELECT * FROM ev2 WHERE {cond}),
      path AS (SELECT p.date, p.c / lag(p.c) OVER (PARTITION BY e.ticker, e.filed ORDER BY p.k) - 1 r, p.k - e.k0 j FROM e JOIN px p ON p.ticker=e.ticker AND p.k BETWEEN e.k0+1 AND e.k0+61)
      SELECT date, avg(r) r, count(*) n, sum((j=2)::INT) entries, sum((j=61)::INT) exits FROM path WHERE j>=2 GROUP BY 1 ORDER BY 1""").df()
    d["date"]=pd.to_datetime(d.date); d=d.set_index("date"); res[nm]=d
    print(nm, len(d), round(d.n.mean(),1))
pickle.dump(res,open("/tmp/st_pead.pkl","wb"))
