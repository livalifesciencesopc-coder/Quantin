"""Tests behind rulebook v3, on the learning window only (nothing after 2023 is used). Contains the future. Mac only.
 1. Lane outcomes from the v3 screens (5y vs S&P), discovery scans 2012-15 vs validation 2016-18, incl. financial companies
 2. Threshold sensitivity of the quality-grower lane (exact figures)
 3. Hard rules by company size, discovery vs validation
"""
import csv, sys, tempfile, datetime as dt, duckdb, pandas as pd, numpy as np
sys.path.insert(0, "research/sandbox"); from spx import spy_level
con = duckdb.connect(); con.execute(f"SET temp_directory='{tempfile.gettempdir()}/qd'")
rows = []
for y in range(2012, 2019):
    for md in ("03-31", "09-30"):
        d = f"{y}-{md}"
        s = pd.read_csv(f"data/sandbox_v3/{d}/screen.csv"); k = pd.read_csv(f"data/sandbox_v3/{d}/key.csv")[["id", "ticker"]]
        s = s.merge(k, on="id"); s["d"] = pd.Timestamp(d); rows.append(s)
df = pd.concat(rows, ignore_index=True); df["rid"] = range(len(df))
con.register("r0", df[["rid", "ticker", "d"]]); con.execute("CREATE TABLE r AS SELECT * FROM r0")
con.execute("CREATE TABLE px AS SELECT ticker,date,closeadj c FROM 'data/_work/px_v3.parquet' WHERE ticker IN (SELECT DISTINCT ticker FROM r) AND date>=DATE '2012-03-01' AND date<=DATE '2023-10-05' AND closeadj>0")
o = con.execute("""SELECT r.rid, p0.c c0, p0.date d0, p1.c c1, p1.date d1 FROM r ASOF LEFT JOIN px p0 ON r.ticker=p0.ticker AND p0.date<=r.d
   ASOF LEFT JOIN px p1 ON r.ticker=p1.ticker AND p1.date<=r.d+INTERVAL 1826 DAY""").df()
df = df.merge(o, on="rid"); df = df[df.c0.notna() & (pd.to_datetime(df.d0) >= df.d - pd.Timedelta(days=10))]
cache = {}
def sp(a, b):
    if (a, b) not in cache: cache[(a, b)] = spy_level(str(b)[:10]) / spy_level(str(a)[:10])
    return cache[(a, b)]
df["mult"] = df.c1 / df.c0; df["rel"] = [m / sp(a, b) for m, a, b in zip(df.mult, df.d0, df.d1)]
df["set"] = np.where(df.d <= "2015-09-30", "D", "V"); df["fin"] = df.sector.isin(["Financial Services", "Real Estate"])
df["veto"] = ~(df.v1_survival.astype(str).str.lower().eq("true") & df.v2_no_hot_without_profit.astype(str).str.lower().eq("true") & df.v3_not_into_slide.astype(str).str.lower().eq("true") & df.v4_no_debt_cyclical_slide.astype(str).str.lower().eq("true"))
def line(k, m):
    out = f"{k:50s}"
    for s in "DV":
        x = df[m & (df.set == s)]; n = df[df.set == s].d.nunique()
        out += f" | {len(x)/n:5.0f} {(x.rel>=2).mean():5.1%} {(x.rel>=3).mean():5.1%} {(x.mult<=.5).mean():5.1%} {x.rel.median():5.2f} {x.rel.clip(upper=10).mean():5.2f}" if len(x) >= 30 else " | (too few)"
    print(out)
print(f"{'1. LANES (v3 screens, with financial companies)':50s} |  n/sc  2xSP  3xSP  halv   med  mean | validation")
line("all companies", df.rid >= 0); line("all financial companies", df.fin); line("quality_grower lane", df.lane == "quality_grower"); line("large_steady lane", df.lane == "large_steady")
line("either lane", df.lane.notna()); line("no lane", df.lane.isna()); line("lane, non-financial", df.lane.notna() & ~df.fin); line("lane, financial", df.lane.notna() & df.fin)
line("financial, ROE 15%+ (return_on_capital>=.15)", df.fin & (df.return_on_capital >= .15)); line("financial, ROE 10-15%", df.fin & (df.return_on_capital >= .10) & (df.return_on_capital < .15))
print("\n3. HARD RULES BY SIZE"); 
for sz in ("large", "mid", "small"):
    line(f"{sz}: fails a hard rule", (df["size"] == sz) & df.veto); line(f"{sz}: passes all", (df["size"] == sz) & ~df.veto)
# 2. sensitivity on exact figures (non-financial, from winner_patterns.py)
w = pd.read_pickle(f"{tempfile.gettempdir()}/wp.pkl"); bio = w.industry.fillna("").str.contains("Biotech")
print(f"\n{'2. SENSITIVITY: profitable, growth >= g both yrs, ROC >= r':50s} |  n/sc  2xSP  halv   med | validation")
for g in (.05, .10, .15, .20):
    for r in (.10, .15, .20, .25):
        m = (w.ebit > 0) & ~bio & (w.g1 >= g) & (w.g1p >= g) & (w.roic >= r); out = f"growth {g:.0%}+, return on capital {r:.0%}+".ljust(50)
        for s in "DV":
            x = w[m & (w.set == s)]; n = w[w.set == s].q.nunique(); out += f" | {len(x)/n:5.0f} {x.win2.mean():5.1%} {x.dis.mean():5.1%} {x.rel5.median():5.2f}"
        print(out)
