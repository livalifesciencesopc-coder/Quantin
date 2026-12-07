"""Buffett-style tests: do durable, dominant businesses (numeric stand-ins for a moat) become winners more often?
Same method as winner_patterns.py: found in 2012-15 scans, must hold in 2016-18; 5-year outcome vs S&P. Non-financial. Mac only."""
import tempfile, duckdb, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp.pkl")
con = duckdb.connect()
con.execute("""CREATE TABLE pan AS SELECT cik, fy_end::DATE fy_end, decided::DATE decided,
   ebit / NULLIF(CASE WHEN equity IS NOT NULL AND coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) > 0 THEN coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) END, 0) roic, rev
   FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""")
con.execute("CREATE TABLE p2 AS SELECT *, lag(roic,1) OVER w r1, lag(roic,2) OVER w r2, lag(roic,3) OVER w r3, lag(rev,3) OVER w rev3, lag(fy_end,3) OVER w fy3 FROM pan WINDOW w AS (PARTITION BY cik ORDER BY fy_end)")
con.register("r0", df[["rid", "cik", "d"]])
x = con.execute("SELECT r0.rid, p.r1, p.r2, p.r3, p.rev3, p.fy_end, p.fy3 FROM r0 ASOF LEFT JOIN p2 p ON r0.cik=p.cik AND p.decided<=r0.d").df()
ok3 = (pd.to_datetime(x.fy_end) - pd.to_datetime(x.fy3)).dt.days.between(1000, 1190)
x.loc[~ok3, ["r3", "rev3"]] = np.nan
df = df.merge(x[["rid", "r1", "r2", "r3", "rev3"]], on="rid", how="left")
g = df.groupby(["q", "industry"])
df["ind_rev"] = g.rev.transform("sum"); df["share"] = df.rev / df.ind_rev; df["rank"] = g.rev.rank(ascending=False)
df["ind_rev3"] = g.rev3.transform("sum"); df["share3"] = df.rev3 / df.ind_rev3
top3 = df[df["rank"] <= 3].groupby(["q", "industry"]).rev.sum().rename("top3"); df = df.join(top3, on=["q", "industry"]); df["conc"] = df.top3 / df.ind_rev
okI = df.ind_n >= 8; prof = df.ebit > 0; bio = df.industry.fillna("").str.contains("Biotech")
F = {
 "leader: top 3 by sales in its industry": okI & (df["rank"] <= 3),
 "big share: 10%+ of industry sales": okI & (df.share >= .10),
 "durable returns: ROC 15%+ now and in each of the 3 prior yrs": (df.roic >= .15) & (df.r1 >= .15) & (df.r2 >= .15) & (df.r3 >= .15),
 "very durable: ROC 25%+ now and in each of the 3 prior yrs": (df.roic >= .25) & (df.r1 >= .25) & (df.r2 >= .25) & (df.r3 >= .25),
 "steady margins: 10%+ in all 4 prior yrs, profitable every yr": (df.years_margin_10pct_plus >= 4) & (df.profitable_every_year.astype(str).str.lower() == "true"),
 "gaining share over 3 yrs": okI & (df.share > df.share3 * 1.1),
 "concentrated industry: top 3 have 60%+ of sales": okI & (df.conc >= .6),
}
dur = F["durable returns: ROC 15%+ now and in each of the 3 prior yrs"]; lead = F["leader: top 3 by sales in its industry"]; big = F["big share: 10%+ of industry sales"]
ev = df.ev_to_normal_op_income
C = {
 "MOAT: durable returns + still growing 5%+": dur & (df.g1 >= .05),
 "MOAT: durable returns + growing 10%+": dur & (df.g1 >= .10),
 "MOAT: durable returns + leader or 10% share": dur & (lead | big),
 "MOAT: durable + leader/10% share + growing 5%+": dur & (lead | big) & (df.g1 >= .05),
 "MOAT: durable + gaining share": dur & F["gaining share over 3 yrs"],
 "MOAT: very durable (25%+) + growing 5%+": F["very durable: ROC 25%+ now and in each of the 3 prior yrs"] & (df.g1 >= .05),
 "durable + growing 5%+, price <= 15x normal income": dur & (df.g1 >= .05) & (ev > 0) & (ev <= 15),
 "durable + growing 5%+, price 15-30x": dur & (df.g1 >= .05) & (ev > 15) & (ev <= 30),
 "durable + growing 5%+, price 30x+": dur & (df.g1 >= .05) & (ev > 30),
 "durable + growing 5%+, price down 20%+ from 3y high": dur & (df.g1 >= .05) & (df.price_vs_3y_high <= -.2),
 "FAST BUT NEW: growth 25%+, ROC 15%+, NOT durable": (df.g1 >= .25) & (df.roic >= .15) & ~dur,
 "v3 lane (growth 10%+ x2, ROC 15%+) AND durable": (df.g1 >= .10) & (df.g1p >= .10) & (df.roic >= .15) & dur,
 "v3 lane (growth 10%+ x2, ROC 15%+) NOT durable": (df.g1 >= .10) & (df.g1p >= .10) & (df.roic >= .15) & ~dur,
}
def line(k, m):
    out = f"{k:62s}"
    for s in "DV":
        y = df[m.fillna(False) & prof & ~bio & (df.set == s)]; n = df[df.set == s].q.nunique()
        out += f" | {len(y)/n:5.0f} {y.win2.mean():5.1%} {y.win.mean():5.1%} {y.dis.mean():5.1%} {y.rel5.median():5.2f} {y.rel5.clip(upper=10).mean():5.2f}" if len(y) >= 40 else " | (too few)" + " " * 28
    print(out)
print(f"{'profitable, non-biotech companies':62s} |  n/sc  2xSP  3xSP  halv   med  mean | validation 2016-18")
line("all", df.rid >= 0)
for k, m in F.items(): line(k, m)
print()
for k, m in C.items(): line(k, m)
df.to_pickle(f"{tempfile.gettempdir()}/wp_moat.pkl")
