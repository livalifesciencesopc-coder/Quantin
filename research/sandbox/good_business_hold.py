"""Top 10 of the book's good-business list with a hold rule: do not sell a holding because its rank slipped.
Rules compared (ranking fixed: grade, then steadiest return on capital):
  REPICK  : sell and re-pick the top 10 every six months (the earlier version)
  HOLD    : keep a holding while it still passes the four must-rules; replace only the ones that fail
  HOLD2   : same, but sell only after failing at two scans in a row
  NEVER   : never sell; money only moves when a company stops trading
Winners are left to run (no trimming back to equal size). Technology = data provider's Technology sector plus the
'Internet Content & Information' industry (so Google and Meta count). 31 Mar 2014 to 29 Dec 2023; 2024-26 not read. Mac only."""
import sys, pandas as pd, numpy as np
src = open("research/sandbox/good_business_sim.py").read().split("V = {")[0]
src = src.replace('return d[["ticker", "size", "base", "GOOD", "GOODnc", "grades", "tech", "heavy", "roc25"]].drop_duplicates("ticker")',
  'd["rocmin"] = d[["roc", "r1", "r2", "r3"]].min(axis=1); d["tech2"] = d.tech | (d.industry == "Internet Content & Information")\n    return d[["ticker", "size", "base", "GOOD", "grades", "tech", "tech2", "rocmin", "mcap", "industry"]].drop_duplicates("ticker")')
exec(src)
bounds = DATES + [END]; T = (pd.Timestamp(END) - pd.Timestamp(DATES[0])).days / 365.25
G = {D: good(D).set_index("ticker") for D in DATES}; P = {D: at(D) for D in bounds}
fresh = lambda D, t: (t in P[D].index) and (pd.Timestamp(D) - pd.Timestamp(P[D].dt[t])).days <= 10
def run(mode, uni=None, log=False):
    cash = 1.0; H = {}; fails = {}; vals = []; trades = []
    for D in DATES:
        g = G[D]; ok = g[g.GOOD & (g[uni] if uni else True)]; ok = ok[[fresh(D, t) for t in ok.index]]
        rank = list(ok.sort_values(["grades", "rocmin"], ascending=False).index)
        for t in list(H):                                   # sells
            if not fresh(D, t): cash += H[t] * P[D].c.get(t, 0.0); trades.append((t, "gone", D)); H.pop(t); continue
            bad = t not in ok.index; fails[t] = fails.get(t, 0) + 1 if bad else 0
            sell = (mode == "REPICK" and t not in rank[:10]) or (mode == "HOLD" and bad) or (mode == "HOLD2" and fails[t] >= 2)
            if sell: cash += H[t] * P[D].c[t]; trades.append((t, "sold", D)); H.pop(t)
        new = [t for t in rank if t not in H][: 10 - len(H)]
        if mode == "REPICK":                                 # equal money in each of the 10 again
            tot = cash + sum(u * P[D].c[t] for t, u in H.items()); H = {}; cash = 0.0
            for t in rank[:10]: H[t] = (tot / len(rank[:10])) / P[D].c[t]
        elif new and cash > 0:
            per = cash / len(new)
            for t in new: H[t] = per / P[D].c[t]; trades.append((t, "bought", D))
            cash = 0.0
        vals.append(cash + sum(u * P[D].c[t] for t, u in H.items()))
    fin = cash + sum(u * P[END].c.get(t, 0.0) for t, u in H.items()); vals.append(fin)
    worst = min(vals[i + 1] / vals[i] - 1 for i in range(len(vals) - 1))
    top = sorted(((u * P[END].c.get(t, 0.0) / fin, t) for t, u in H.items()), reverse=True)
    return fin, fin ** (1 / T) - 1, worst, trades, top
from spx import spy_level
print(f"S&P 500: $1 -> {spy_level(END)/spy_level(DATES[0]):.2f}, {(spy_level(END)/spy_level(DATES[0]))**(1/T)-1:.1%} a year, worst half-year -20.2%")
print(f"{'':44s} $1 ->   a year  worst half  companies bought")
for uni, nm in [(None, "all industries"), ("tech", "technology (old label)"), ("tech2", "technology incl. Google, Meta")]:
    for mode in ["REPICK", "HOLD", "HOLD2", "NEVER"]:
        fin, a, w, tr, top = run(mode, uni)
        nb = len({t for t, k, d in tr if k == "bought"}) if mode != "REPICK" else 0
        print(f"{nm:30s} {mode:12s} {fin:7.2f} {a:8.1%} {w:10.1%} {nb if nb else '':>8}   end: " + " ".join(f"{t} {s:.0%}" for s, t in top[:6]))
print("\nTrade log: technology incl. Google and Meta, HOLD")
fin, a, w, tr, top = run("HOLD", "tech2")
b = {}; rows = []
for t, k, d in tr:
    if k == "bought": b[t] = d
    else: rows.append((b.pop(t), d, t, k, P[d].c.get(t, 0.0) / P[b.get(t, d)].c[t] if False else None))
log = []
bb = {}
for t, k, d in tr:
    if k == "bought": bb[t] = d
    else: d0 = bb.pop(t); log.append((d0, t, d, k, P[d].c[t] / P[d0].c[t]))
for t, d0 in bb.items(): log.append((d0, t, END, "still held", P[END].c[t] / P[d0].c[t]))
for d0, t, d1, k, m in sorted(log): print(f"  {t:6s} bought {d0[:7]}  {k:10s} {d1[:7]}  {m:6.2f}x")
