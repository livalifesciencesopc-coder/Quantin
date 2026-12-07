"""Walk-through of the 18.4% version: top 10 good businesses by grade then profit margin, bought once, never sold. Mac only."""
import sys, pandas as pd, numpy as np
src = open("research/sandbox/good_business_v4sim.py").read().split("def run(mode")[0]
exec(src)
names = {}
for D in DATES:
    k = pd.read_csv(f"data/sandbox_v4/{D}/key.csv"); names.update(dict(zip(k.ticker, k.co_name)))
D0 = DATES[0]; g = G[D0]; ok = g[g.GOOD]; ok = ok[[fresh(D0, t) for t in ok.index]]
print(f"{D0}: screened {len(g)}; profitable non-financial {int(g.base.sum())}; pass four musts {len(ok)}; by grade:", ok.grades.value_counts().sort_index().to_dict())
cash = 1.0; H = {}; log = []; vals = []
for D in DATES:
    g = G[D]; ok = g[g.GOOD]; ok = ok[[fresh(D, t) for t in ok.index]]; rank = list(ok.sort_values(["grades", "op_margin", "mcap"], ascending=False).index)
    for t in list(H):
        if not fresh(D, t):
            v = H[t]["u"] * P[D].c.get(t, 0.0); cash += v; log.append((D, "stopped trading", t, v, v / H[t]["cost"])); H.pop(t)
    new = [t for t in rank if t not in H][: 10 - len(H)]
    if new and cash > 0:
        per = cash / len(new)
        for t in new: H[t] = dict(u=per / P[D].c[t], cost=per, D=D, grade=int(ok.grades[t]), margin=float(ok.op_margin[t]), ind=ok.industry[t], rank=rank.index(t) + 1); log.append((D, "bought", t, per, None))
        cash = 0.0
    vals.append((D, cash + sum(h["u"] * P[D].c[t] for t, h in H.items())))
fin = cash + sum(h["u"] * P[END].c.get(t, 0.0) for t, h in H.items())
print(f"end value of $1: {fin:.2f}  ({fin ** (1 / T) - 1:.1%} a year); S&P {spy_level(END) / spy_level(D0):.2f}")
print("\nevents:")
for D, what, t, v, m in log: print(f"  {D}  {what:16s} {t:6s} {names.get(t, '')[:28]:28s} ${v:.3f}" + (f"  ({m:.2f}x its cost)" if m else ""))
print("\nholdings at the end:")
for t, h in sorted(H.items(), key=lambda x: -x[1]["u"] * P[END].c.get(x[0], 0)):
    v = h["u"] * P[END].c.get(t, 0.0); print(f"  {t:6s} {names.get(t, '')[:28]:28s} bought {h['D']}  grade {h['grade']} margin {h['margin']:.2f}  {h['ind'][:30]:30s} cost ${h['cost']:.3f} -> ${v:.2f}  {v / h['cost']:5.1f}x  {v / fin:4.0%} of the fund")
print("\nvalue of the $1 over time:", "  ".join(f"{d[:7]} {v:.2f}" for d, v in vals[::2]))
sp0 = spy_level(D0); print("S&P same dates:           ", "  ".join(f"{d[:7]} {spy_level(d) / sp0:.2f}" for d, v in vals[::2]))
