"""Can we tell in advance which industries have the wind behind them? Signals use only what was known at each scan.
Tested on good businesses (four must-rules): top third of industries by the signal vs the bottom third. Two-period check. Mac only."""
import tempfile, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_good.pkl")
prof = (df.ebit > 0) & ~df.industry.fillna("").str.contains("Biotech")
x = df[prof & df.industry.notna()].copy()
g = x.groupby(["q", "industry"])
ind = g.agg(n=("rid", "size"), good_share=("GOOD", "mean"), mom36=("mom36", "median"), mom12=("price_change_1y", "median"), growth=("g1", "median"), roc=("roic", "median")).reset_index()
ind = ind[ind.n >= 8]
for c in ["good_share", "mom36", "mom12", "growth", "roc"]:
    ind[c + "_t"] = ind.groupby("q")[c].transform(lambda s: pd.qcut(s.rank(method="first"), 3, labels=[0, 1, 2]).astype(float))
# persistence of an industry's own past: share of its companies that beat the S&P over the PREVIOUS 3 years, from prices known at the scan
x = x.merge(ind, on=["q", "industry"], how="left")
G = x[x.GOOD & x.rel5.notna()]
def line(k, m, base=G):
    out = f"{k:58s}"
    for s in "DV":
        y = base[m & (base.set == s)]; n = base[base.set == s].q.nunique()
        out += f" | {len(y)/n:5.0f} {y.win2.mean():5.1%} {y.dis.mean():5.1%} {y.rel5.median():5.2f} {y.rel5.clip(upper=10).mean():5.2f}" if len(y) >= 40 else " | (too few)" + " " * 20
    print(out)
print(f"{'good businesses (four musts), by their industry at the scan':58s} |  n/sc  2xSP  halv   med  mean | 2016-18")
line("all good businesses", G.rid >= 0)
for c, nm in [("good_share", "share of the industry's companies that are good businesses"), ("mom36", "industry's typical 3-year share price gain so far"), ("mom12", "industry's typical 1-year share price gain so far"),
              ("growth", "industry's typical sales growth"), ("roc", "industry's typical return on capital")]:
    print("--", nm); line("   top third of industries", G[c + "_t"] == 2); line("   middle third", G[c + "_t"] == 1); line("   bottom third", G[c + "_t"] == 0)
print("-- for comparison (hindsight label)"); line("   technology sector", G.sector == "Technology"); line("   not technology", G.sector != "Technology")
# which industries were in the top third by good_share, most often
top = ind[ind.good_share_t == 2].groupby("industry").size().sort_values(ascending=False)
print("\nindustries most often in the top third by share of good businesses (out of", ind.q.nunique(), "scans):"); print(", ".join(f"{i} {n}" for i, n in top.head(25).items()))
tech_ind = set(x[x.sector == "Technology"].industry.unique())
print("share of top-third industry-scans that are technology industries:", f"{ind[ind.good_share_t == 2].industry.isin(tech_ind).mean():.0%}")
