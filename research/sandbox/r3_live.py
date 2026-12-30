"""G6: which US companies fit the 'next giant' profile today? One cross-section at the last price date we hold. No outcomes used."""
import duckdb, numpy as np, pandas as pd, sys
con = duckdb.connect(); con.execute("SET memory_limit='1500MB'")
D = con.execute("SELECT max(date) FROM 'data/sharadar/stocks.parquet'").fetchone()[0]; T = pd.Timestamp(D); print("prices to", D)
tk = con.execute("""SELECT ticker, name, exchange, category, sector, industry, siccode sic, location, TRY_CAST(regexp_extract(secfilings,'CIK=(\\d+)',1) AS BIGINT) cik, firstpricedate f, lastpricedate l
  FROM 'data/sharadar/tickers.parquet' WHERE "table"='SEP' AND category ILIKE 'Domestic Common%' AND lastpricedate >= ? QUALIFY row_number() OVER (PARTITION BY cik ORDER BY CASE WHEN category ILIKE '%Primary%' THEN 0 WHEN category ILIKE '%Secondary%' THEN 2 ELSE 1 END, ticker)=1""", [T - pd.Timedelta(days=10)]).df()
con.register("tk", tk)
px = con.execute(f"""SELECT s.ticker, arg_max(closeunadj, date) px, arg_max(closeadj, date) adj, max(closeadj) hi, arg_min(closeadj, date) adj0, median(close*volume) FILTER (WHERE date > DATE '{T.date()}' - 91) adv, count(*) nd,
   stddev(ln(closeadj)) sd FROM 'data/sharadar/stocks.parquet' s JOIN tk USING (ticker) WHERE date > DATE '{T.date()}' - 366 AND closeadj > 0 GROUP BY 1""").df()
pan = con.execute("""SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, rev, debt, cash, equity, shares, bs_shares FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""").df()
pan["fy_end"] = pd.to_datetime(pan.fy_end); pan["decided"] = pd.to_datetime(pan.decided); print("accounts filed up to", pan.decided.max().date()); pan = pan[pan.decided <= T].sort_values(["cik", "fy_end"]); g = pan.groupby("cik"); k = g.cumcount(ascending=False); pan["k"] = k
P = {c: pan[pan.k < 5].pivot(index="cik", columns="k", values=c) for c in ("fy_end", "decided", "ebit", "ni", "ocf", "rev", "debt", "cash", "equity", "shares", "bs_shares")}
fy0 = P["fy_end"][0]; fresh = fy0 >= T - pd.Timedelta(days=456)
def lag(c, k): s = P[c][k]; s = s.where(((fy0 - P["fy_end"][k]).dt.days - 365.25 * k).abs() <= 70) if k else s; return s.where(fresh)
X = pd.DataFrame({"fy": fy0, "decided": P["decided"][0], "ebit": lag("ebit", 0), "ni": lag("ni", 0), "ocf": lag("ocf", 0), "rev0": lag("rev", 0), "rev1": lag("rev", 1), "rev2": lag("rev", 2), "rev3": lag("rev", 3), "ebit1": lag("ebit", 1), "debt": lag("debt", 0), "cash": lag("cash", 0), "equity": lag("equity", 0), "shares": lag("shares", 0), "bs": lag("bs_shares", 0)}).reset_index()
ic = X.equity + X.debt.fillna(0) - X.cash.fillna(0); X["roc"] = np.where(ic > 0, X.ebit / ic, np.where(X.ebit > 0, 9.99, -9.99)); X["g3"] = (X.rev0 / X.rev3) ** (1 / 3) - 1; X["g1"] = X.rev0 / X.rev1 - 1
d = tk.merge(px, on="ticker").merge(X, on="cik", how="inner")
sp = con.execute("SELECT ticker, date, value FROM 'data/sharadar/actions.parquet' WHERE action='split' AND value > 0 AND value <> 1 AND date >= DATE '2025-06-01'").df(); sp["date"] = pd.to_datetime(sp.date)
fac = [np.prod(sp[(sp.ticker == t) & (sp.date > dd) & (sp.date <= T)].value.values) if t in set(sp.ticker) else 1.0 for t, dd in zip(d.ticker, d.decided)]; d["mcap"] = d.px * d.shares * fac / 1e9
d["mom12"] = d.adj / d.adj0 - 1; d["hi52"] = d.adj / d.hi; ev = d.mcap * 1e9 + d.debt.fillna(0) - d.cash.fillna(0); d["ev_ebit"] = np.where(d.ebit > 0, ev / d.ebit, np.nan); d["ps"] = d.mcap * 1e9 / d.rev0
fin = d.sic.between(6000, 6799) | d.sector.isin(["Financial Services", "Real Estate"]); bio = d.industry.fillna("").str.contains("Biotech"); d = d[~fin & ~bio]
u = d[(d.mcap >= 1) & (d.mcap < 20) & (d.adv >= 1e5) & (d.px >= 1)]; both = u[(u.g3 >= .15) & (u.roc >= .20) & (u.ebit > 0) & (u.ocf > 0)]
print("companies $1-20bn:", len(u), "| fit the profile (sales +15% a year for 3 years, return on capital 20%+, cash positive):", len(both), "| of those growing 25%+:", int((both.g3 >= .25).sum()))
s = both.sort_values("g3", ascending=False)[["ticker", "name", "industry", "location", "mcap", "g3", "g1", "roc", "ev_ebit", "ps", "mom12", "hi52", "ebit", "ebit1", "ni", "ocf", "fy"]].copy()
for c in ("ebit", "ebit1", "ni", "ocf"): s[c] = (s[c] / 1e6).round(0)
s["name"] = s.name.str[:26]; s["industry"] = s.industry.str[:24]; s["location"] = s.location.fillna("").str[:14]
pd.set_option("display.width", 260); print(s.round({"mcap": 1, "g3": 2, "g1": 2, "roc": 2, "ev_ebit": 0, "ps": 1, "mom12": 2, "hi52": 2}).to_string(index=False))
s.to_pickle("/tmp/live.pkl")
