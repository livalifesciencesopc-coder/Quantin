"""Do new buys by each investor predict big winners? Point in time: first quarter a position appears with 2%+ weight,
entry 45 days after quarter end (when the 13F is public). Outcome: 5y return vs S&P. Buys 2012-2015 (D) vs 2016-2018 (V). Mac only."""
import duckdb, sys, pandas as pd, numpy as np
sys.path.insert(0, "research/sandbox"); from spx import spy_level
con = duckdb.connect()
b = con.execute("""WITH f AS (SELECT investor, co_key, ticker, period, weight, row_number() OVER (PARTITION BY investor, co_key ORDER BY period) rn,
     min(period) OVER (PARTITION BY investor) inv_first FROM 'data/ledger_quarters.parquet' WHERE ticker IS NOT NULL)
  SELECT investor, ticker, period, weight FROM f WHERE rn=1 AND period>inv_first AND weight>=0.01 AND period BETWEEN DATE '2012-01-01' AND DATE '2018-09-30'""").df()
b["entry"] = pd.to_datetime(b.period) + pd.Timedelta(days=45); b["exit"] = b.entry + pd.Timedelta(days=1826); b["rid"] = range(len(b))
con.register("b", b)
con.execute("CREATE TABLE px AS SELECT ticker,date,closeadj c FROM 'data/_work/px_v2.parquet' WHERE ticker IN (SELECT DISTINCT ticker FROM b) AND date>=DATE '2012-01-01' AND closeadj>0")
r = con.execute("""SELECT b.rid, p0.c c0, p0.date d0, p1.c c1, p1.date d1 FROM b ASOF LEFT JOIN px p0 ON b.ticker=p0.ticker AND p0.date<=b.entry ASOF LEFT JOIN px p1 ON b.ticker=p1.ticker AND p1.date<=b.exit""").df()
b = b.merge(r, on="rid"); b = b[b.c0.notna() & (pd.to_datetime(b.d0) >= b.entry - pd.Timedelta(days=10))]
b["rel"] = [(c1 / c0) / (spy_level(str(d1)[:10]) / spy_level(str(d0)[:10])) for c0, c1, d0, d1 in zip(b.c0, b.c1, b.d0, b.d1)]
b["set"] = np.where(pd.to_datetime(b.period) <= pd.Timestamp("2015-12-31"), "D", "V")
print("base rates (all companies): doubled S&P 5.8% / 6.5%, tripled 1.8% / 2.4%, median 0.80 / 0.76")
print(f"{'investor':42s} | {'D n':>4s} {'2x':>5s} {'3x':>5s} {'med':>5s} {'mean':>5s} | {'V n':>4s} {'2x':>5s} {'3x':>5s} {'med':>5s} {'mean':>5s}")
out = []
for inv, g in b.groupby("investor"):
    d, v = g[g.set == "D"], g[g.set == "V"]
    if len(d) >= 5 and len(v) >= 5: out.append((v.rel.clip(upper=10).mean(), inv, d, v))
for _, inv, d, v in sorted(out, key=lambda x: -x[0]):
    f = lambda x: f"{len(x):4d} {(x.rel>=2).mean():5.0%} {(x.rel>=3).mean():5.0%} {x.rel.median():5.2f} {x.rel.clip(upper=10).mean():5.2f}"
    print(f"{inv[:42]:42s} | {f(d)} | {f(v)}")
f = lambda x: f"{len(x):4d} {(x.rel>=2).mean():5.0%} {(x.rel>=3).mean():5.0%} {x.rel.median():5.2f} {x.rel.clip(upper=10).mean():5.2f}"
print(f"{'ALL 37 investors pooled':42s} | {f(b[b.set=='D'])} | {f(b[b.set=='V'])}")
c = b.groupby(["ticker", "set", pd.to_datetime(b.period).dt.year]).agg(n=("investor", "nunique"), rel=("rel", "first")).reset_index()
m = c[c.n >= 2]; print(f"{'bought new by 2+ investors same year':42s} | {f(m[m.set=='D'])} | {f(m[m.set=='V'])}")
