"""Second moat pass: profit share (who earns the industry's profits), margins holding, size; and a recall check on well-known compounders.
Same D/V method. Mac only (contains the future)."""
import tempfile, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_moat.pkl")
prof = df.ebit > 0; bio = df.industry.fillna("").str.contains("Biotech"); okI = df.ind_n >= 8
df["ebit_pos"] = df.ebit.clip(lower=0)
g = df.groupby(["q", "industry"])
df["ind_ebit"] = g.ebit_pos.transform("sum"); df["pshare"] = df.ebit_pos / df.ind_ebit; df["prank"] = g.ebit_pos.rank(ascending=False)
dur = (df.roic >= .15) & (df.r1 >= .15) & (df.r2 >= .15) & (df.r3 >= .15)
vdur = (df.roic >= .25) & (df.r1 >= .25) & (df.r2 >= .25) & (df.r3 >= .25)
grow = df.g1 >= .05
big = df["size"].astype(str).str.lower().isin(["large", "mega", "very large"])
print("sizes:", df["size"].value_counts().to_dict())
T = {
 "profit leader: top earner in its industry": okI & (df.prank <= 1),
 "profit share 20%+ of industry operating income": okI & (df.pshare >= .20),
 "earns more than its share: profit share >= 1.5x sales share": okI & (df.pshare >= 1.5 * df.share) & (df.share >= .02),
 "durable + earns more than its share": dur & okI & (df.pshare >= 1.5 * df.share) & (df.share >= .02),
 "durable + growing + earns more than its share": dur & grow & okI & (df.pshare >= 1.5 * df.share) & (df.share >= .02),
 "durable + growing + margin not lower than 3 yrs ago": dur & grow & (df.mar >= df.mar3),
 "durable + growing + margin 20%+": dur & grow & (df.mar >= .20),
 "very durable + growing": vdur & grow,
 "very durable + growing, LARGE": vdur & grow & big,
 "very durable + growing, not large": vdur & grow & ~big,
 "durable + growing, LARGE": dur & grow & big,
 "very durable + growing + margin not lower than 3y ago": vdur & grow & (df.mar >= df.mar3),
 "very durable + growing, hard rules all passed": vdur & grow & df.v1_survival.astype(str).str.lower().eq("true") & df.v2_no_hot_without_profit.astype(str).str.lower().eq("true"),
}
def line(k, m):
    out = f"{k:62s}"
    for s in "DV":
        y = df[m.fillna(False) & prof & ~bio & (df.set == s)]; n = df[df.set == s].q.nunique()
        out += f" | {len(y)/n:5.0f} {y.win2.mean():5.1%} {y.win.mean():5.1%} {y.dis.mean():5.1%} {y.rel5.median():5.2f} {y.rel5.clip(upper=10).mean():5.2f}" if len(y) >= 40 else " | (too few)" + " " * 28
    print(out)
print(f"{'profitable, non-biotech companies':62s} |  n/sc  2xSP  3xSP  halv   med  mean | validation 2016-18")
line("all", df.rid >= 0)
for k, m in T.items(): line(k, m)
print("\nRecall check: which scans (2012-03 .. 2018-09) each well-known compounder met each test. D=durable 15%, V=very durable 25%, g=growing 5%+, L=v3 lane")
names = ["AAPL","GOOGL","GOOG","FB","META","NVDA","MSFT","MA","V","AMZN","NFLX","ADBE","COST","HD","UNH","TSM","ASML","NVO","LLY","AVGO","INTU","MNST","ISRG","ODFL","DPZ","TXN","NKE","SBUX","BKNG","PCLN"]
lane = (df.g1 >= .10) & (df.g1p >= .10) & (df.roic >= .15)
for t in names:
    y = df[df.ticker == t].sort_values("q")
    if y.empty: print(f"{t:6s} not in the data for these scans"); continue
    s = ""
    for _, r in y.iterrows():
        i = r.name
        s += f" {str(r.d)[2:7]}:{'V' if vdur[i] else ('D' if dur[i] else '-')}{'g' if grow[i] else '-'}{'L' if lane[i] else '-'}"
    print(f"{t:6s}{s}   | 5y vs S&P last: {y.rel5.iloc[-1]:.2f}")
