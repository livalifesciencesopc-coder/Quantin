"""v7 I: do red-flag filings predict returns? 12-month total return minus the S&P 500 after each filing, events from
Apr 2012 to Dec 2022 (outcomes end by Dec 2023; 2024-26 not read). Compared with all companies of the same size group.
A company that stops trading keeps its last price, which understates losses from bankruptcies.
Guess (written first): late-filing notices and 4.02 lose 5-15 points, mostly small companies; too few events in the 200 largest; 5.02 nothing."""
import sys, glob, os; sys.path.insert(0, "research/sandbox")
import duckdb, pandas as pd, numpy as np
con = duckdb.connect(); con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
dates = [d for d in sorted(os.path.basename(x) for x in glob.glob("data/sandbox_v4/20*")) if d <= "2022-09-30"]
ks = []
for D in dates:
    k = pd.read_csv(f"data/sandbox_v4/{D}/key.csv")[["cik", "ticker", "mcap"]].drop_duplicates("ticker").drop_duplicates("cik")
    k = k[k.mcap >= 3e8]; k["rank"] = k.mcap.rank(ascending=False); k["chk"] = pd.Timestamp(D); ks.append(k)
K = pd.concat(ks); con.register("K", K)
con.execute("CREATE TABLE px AS SELECT ticker, date, closeadj c FROM 'data/sharadar/stocks.parquet' WHERE date >= DATE '2012-03-01' AND date <= DATE '2023-12-29' AND closeadj > 0 AND ticker IN (SELECT DISTINCT ticker FROM K)")
import csv
rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]
spy = pd.DataFrame({"date": [pd.Timestamp(r[0][:10]) for r in rows], "s": [float(r[1]) for r in rows]}); con.register("spy0", spy); con.execute("CREATE TABLE spy AS SELECT date::DATE date, s FROM spy0")
print(con.execute("SELECT items, count(*) n FROM 'data/filings.parquet' WHERE form='8-K' AND filed>=DATE '2015-01-01' GROUP BY 1 ORDER BY 2 DESC LIMIT 4").df().to_string())
TYPES = {"late notice (NT 10-Q / NT 10-K)": "form IN ('NT 10-Q','NT 10-K')", "8-K 4.02 past accounts not reliable": "form='8-K' AND items LIKE '%4.02%'",
         "8-K 4.01 auditor changed": "form='8-K' AND items LIKE '%4.01%'", "8-K 5.02 officer or director change": "form='8-K' AND items LIKE '%5.02%'",
         "8-K 2.06 material impairment": "form='8-K' AND items LIKE '%2.06%'", "8-K 3.01 delisting notice": "form='8-K' AND items LIKE '%3.01%'",
         "8-K 2.05 restructuring costs": "form='8-K' AND items LIKE '%2.05%'"}
def outcome(tbl):   # tbl: cik, ticker, d0 (date), rank
    return con.execute(f"""WITH e AS (SELECT * FROM {tbl}),
      a AS (SELECT e.*, p.date da, p.c ca FROM e ASOF JOIN px p ON e.ticker = p.ticker AND p.date >= e.d0),
      b AS (SELECT a.*, q.c cb FROM a ASOF JOIN px q ON a.ticker = q.ticker AND q.date <= a.d0 + INTERVAL 365 DAY),
      c AS (SELECT b.*, s1.s sa FROM b ASOF JOIN spy s1 ON s1.date <= b.da),
      d AS (SELECT c.*, s2.s sb FROM c ASOF JOIN spy s2 ON s2.date <= c.d0 + INTERVAL 365 DAY)
      SELECT cik, ticker, d0, rank, cb / ca - 1 r, sb / sa - 1 m FROM d WHERE da <= d0 + INTERVAL 10 DAY""").df()
con.execute("CREATE TABLE base AS SELECT cik, ticker, chk::DATE d0, rank FROM K")
bo = outcome("base"); bo["rel"] = bo.r - bo.m
groups = {"all over $300m": (0, 1e9), "500 largest": (0, 500), "200 largest": (0, 200)}
print("\nbaseline, all companies at each check: " + "; ".join(f"{g}: mean {bo[bo['rank'] <= hi].rel.mean():+.1%} median {bo[bo['rank'] <= hi].rel.median():+.1%}" for g, (lo, hi) in groups.items()))
print(f"\n{'signal':38s} {'group':15s} {'events':>6s} {'mean':>7s} {'median':>7s} {'vs base':>8s} {'t':>5s} {'lagging':>8s} {'2012-17':>8s} {'2018-22':>8s}")
for name, cond in TYPES.items():
    con.execute(f"""CREATE OR REPLACE TABLE ev AS
      WITH f AS (SELECT cik, coalesce(knowable, filed + 1)::DATE d0 FROM 'data/filings.parquet' WHERE {cond} AND filed >= DATE '2012-04-01' AND filed <= DATE '2022-12-20'),
      j AS (SELECT f.cik, f.d0, k.ticker, k.rank FROM f ASOF JOIN (SELECT cik, ticker, rank, chk::DATE chk FROM K) k ON f.cik = k.cik AND k.chk <= f.d0 WHERE f.d0 <= k.chk + INTERVAL 200 DAY),
      g AS (SELECT *, lag(d0) OVER (PARTITION BY cik ORDER BY d0) prev FROM j)
      SELECT cik, ticker, d0, rank FROM g WHERE prev IS NULL OR d0 > prev + INTERVAL 365 DAY""")
    eo = outcome("ev"); eo["rel"] = eo.r - eo.m
    for g, (lo, hi) in groups.items():
        x = eo[eo["rank"] <= hi]; b = bo[bo["rank"] <= hi].rel.mean()
        if len(x) < 5: print(f"{name:38s} {g:15s} {len(x):6d}   too few"); continue
        t = (x.rel.mean() - b) / (x.rel.std() / np.sqrt(len(x))); h1 = x[x.d0 < pd.Timestamp('2018-01-01')].rel.mean() - b; h2 = x[x.d0 >= pd.Timestamp('2018-01-01')].rel.mean() - b
        print(f"{name:38s} {g:15s} {len(x):6d} {x.rel.mean():+7.1%} {x.rel.median():+7.1%} {x.rel.mean()-b:+8.1%} {t:5.1f} {(x.rel < 0).mean():8.0%} {h1:+8.1%} {h2:+8.1%}")
