"""Screen v4 candidate, simulated: top 10 good businesses ranked by grade then profit margin (the tie-breaker that passed the two-period check),
with and without the industry tailwind tilt (industry in the top third by typical sales growth at the scan), under three selling rules.
31 Mar 2012 to 29 Dec 2023; 2024-26 not read. Note: the tie-breaker was chosen on 2012-18 scans, which overlap this period. Mac only."""
import sys, pandas as pd, numpy as np
src = open("research/sandbox/good_business_sim.py").read().split("V = {")[0]
src = src.replace('k = key.merge(scr[["id", "sector", "size", "sales_growth_1y"]], on="id")', 'k = key.merge(scr[["id", "sector", "size", "sales_growth_1y", "op_margin"]], on="id")')
src = src.replace('return d[["ticker", "size", "base", "GOOD", "GOODnc", "grades", "tech", "heavy", "roc25"]].drop_duplicates("ticker")',
  'd["rocmin"] = d[["roc", "r1", "r2", "r3"]].min(axis=1); d["tech2"] = d.tech | (d.industry == "Internet Content & Information")\n'
  '    ig = d[d.base].groupby("industry").sales_growth_1y.agg(["median", "size"]); ig = ig[ig["size"] >= 8]; cut = ig["median"].quantile(2 / 3)\n'
  '    d["tailw"] = d.industry.map(ig["median"]) >= cut\n'
  '    return d[["ticker", "size", "base", "GOOD", "grades", "tech", "tech2", "tailw", "rocmin", "op_margin", "mcap", "industry"]].drop_duplicates("ticker")')
exec(src)
from spx import spy_level
bounds = DATES + [END]; T = (pd.Timestamp(END) - pd.Timestamp(DATES[0])).days / 365.25
G = {D: good(D).set_index("ticker") for D in DATES}; P = {D: at(D) for D in bounds}
fresh = lambda D, t: (t in P[D].index) and (pd.Timestamp(D) - pd.Timestamp(P[D].dt[t])).days <= 10
def run(mode, uni=None, key="op_margin", seed=None):
    cash = 1.0; H = {}; fails = {}; vals = []; bought = set(); rng = np.random.default_rng(seed)
    for D in DATES:
        g = G[D]; ok = g[g.GOOD & (g[uni] if uni else True)]; ok = ok[[fresh(D, t) for t in ok.index]]
        if seed is not None: ok = ok.assign(z=rng.random(len(ok))); rank = list(ok.sort_values(["grades", "z"], ascending=False).index)
        else: rank = list(ok.sort_values(["grades", key, "mcap"], ascending=False).index)
        for t in list(H):
            if not fresh(D, t): cash += H[t] * P[D].c.get(t, 0.0); H.pop(t); continue
            bad = t not in ok.index; fails[t] = fails.get(t, 0) + 1 if bad else 0
            if (mode == "REPICK" and t not in rank[:10]) or (mode == "HOLD2" and fails[t] >= 2): cash += H[t] * P[D].c[t]; H.pop(t)
        if mode == "REPICK":
            tot = cash + sum(u * P[D].c[t] for t, u in H.items()); H = {}; cash = 0.0
            for t in rank[:10]: H[t] = (tot / len(rank[:10])) / P[D].c[t]; bought.add(t)
        else:
            new = [t for t in rank if t not in H][: 10 - len(H)]
            if new and cash > 0:
                per = cash / len(new)
                for t in new: H[t] = per / P[D].c[t]; bought.add(t)
                cash = 0.0
        vals.append(cash + sum(u * P[D].c[t] for t, u in H.items()))
    fin = cash + sum(u * P[END].c.get(t, 0.0) for t, u in H.items()); vals.append(fin)
    top = sorted(((u * P[END].c.get(t, 0.0) / fin, t) for t, u in H.items()), reverse=True)
    return fin ** (1 / T) - 1, min(vals[i + 1] / vals[i] - 1 for i in range(len(vals) - 1)), len(bought), top
sp = (spy_level(END) / spy_level(DATES[0])) ** (1 / T) - 1
print(f"S&P 500 {sp:.1%} a year, worst half-year -20.2%. Good list {int(np.mean([G[D].GOOD.sum() for D in DATES]))}; in tailwind industries {int(np.mean([(G[D].GOOD & G[D].tailw).sum() for D in DATES]))}; technology incl. Google/Meta {int(np.mean([(G[D].GOOD & G[D].tech2).sum() for D in DATES]))}")
print(f"{'top 10 by grade, then profit margin':44s} a year  worst half  cos.   biggest at the end")
for uni, nm in [(None, "all industries"), ("tailw", "tailwind industries only"), ("tech2", "technology incl. Google, Meta")]:
    for mode in ["REPICK", "HOLD2", "NEVER"]:
        a, w, n, top = run(mode, uni); print(f"{nm:30s} {mode:8s} {a:10.1%} {w:10.1%} {n:5d}   " + " ".join(f"{t} {s:.0%}" for s, t in top[:6]))
for uni, nm in [(None, "all industries"), ("tailw", "tailwind industries only")]:
    for mode in ["REPICK", "HOLD2", "NEVER"]:
        r = np.array([run(mode, uni, seed=s)[0] for s in range(200)])
        print(f"random 10 from the top grade, {nm:26s} {mode:7s} median {np.median(r):.1%}, 10th-90th {np.percentile(r,10):.1%} to {np.percentile(r,90):.1%}, beat S&P {np.mean(r > sp):.0%}, 20%+ {np.mean(r >= .2):.0%}")
print("tailwind industries most often (of", len(DATES), "scans):", ", ".join(f"{i} {n}" for i, n in pd.concat([G[D][G[D].tailw & G[D].base].industry.drop_duplicates() for D in DATES]).value_counts().head(18).items()))
