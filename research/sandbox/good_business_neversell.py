"""Buy every company the first time it ranks highly (passes the four musts and all three grades), never sell, and double down on a top 10.
Each buy or add is $1. Compared with the same dollars put into the S&P 500 on the same dates.
  PLAIN   : buy once at first top rank, never add
  RANK10  : also add $1 at every scan to the 10 holdings ranked highest by the screen at that scan (grade, then steadiest return on capital)
  WIN10   : also add $1 at every scan to the 10 holdings that have gained most since we first bought them (and still pass the musts)
  WIN10x  : WIN10, but only add to winners that are at least 2x our first purchase price
31 Mar 2014 to 29 Dec 2023; 2024-26 not read. Mac only."""
import sys, pandas as pd, numpy as np
src = open("research/sandbox/good_business_hold.py").read().split("def run(mode")[0]
exec(src)
from spx import spy_level
T_END = pd.Timestamp(END)
def irr(flows):
    lo, hi = -0.9, 3.0; f = lambda r: sum(a * (1 + r) ** ((T_END - pd.Timestamp(t)).days / 365.25) for t, a in flows)
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(mid) > 0: lo = mid
        else: hi = mid
    return mid
def run(mode, uni=None, top_grade=3):
    first = {}; units = {}; lots = []      # lots: (date, ticker, dollars)
    for D in DATES:
        g = G[D]; ok = g[g.GOOD & (g[uni] if uni else True)]; ok = ok[[fresh(D, t) for t in ok.index]]
        for t in ok[ok.grades >= top_grade].index:
            if t not in first: first[t] = (D, P[D].c[t]); units[t] = 1.0 / P[D].c[t]; lots.append((D, t, 1.0))
        live = [t for t in first if fresh(D, t) and first[t][0] != D]
        if mode == "RANK10":
            cand = [t for t in ok.sort_values(["grades", "rocmin"], ascending=False).index if t in live][:10]
        elif mode in ("WIN10", "WIN10x"):
            gain = {t: P[D].c[t] / first[t][1] for t in live if t in ok.index}
            cand = [t for t in sorted(gain, key=gain.get, reverse=True) if mode == "WIN10" or gain[t] >= 2.0][:10]
        else: cand = []
        for t in cand: units[t] += 1.0 / P[D].c[t]; lots.append((D, t, 1.0))
    paid = sum(a for _, _, a in lots); val = {t: u * P[END].c.get(t, 0.0) for t, u in units.items()}; fin = sum(val.values())
    sp = sum(a * spy_level(END) / spy_level(d) for d, _, a in lots)
    fl = [(d, -a) for d, _, a in lots]
    top = sorted(((v / fin, t) for t, v in val.items()), reverse=True)
    return dict(cos=len(first), paid=paid, mult=fin / paid, spm=sp / paid, irr=irr(fl + [(END, fin)]), sirr=irr(fl + [(END, sp)]), top=top, lots=lots, first=first)
print(f"{'':52s} cos.  paid   $1 ->  S&P ->  a year  S&P/yr   biggest holdings at the end")
for uni, nm in [(None, "all industries"), ("tech2", "technology incl. Google, Meta")]:
    for mode in ["PLAIN", "RANK10", "WIN10", "WIN10x"]:
        r = run(mode, uni)
        print(f"{nm:32s} {mode:8s} {'':10s} {r['cos']:4d} {r['paid']:5.0f} {r['mult']:7.2f} {r['spm']:7.2f} {r['irr']:7.1%} {r['sirr']:7.1%}   " + " ".join(f"{t} {s:.0%}" for s, t in r["top"][:6]))
print("\nsame, Nvidia left out")
for D in DATES: G[D] = G[D].drop(index=[t for t in ["NVDA"] if t in G[D].index])
for uni, nm in [(None, "all industries"), ("tech2", "technology incl. Google, Meta")]:
    for mode in ["PLAIN", "WIN10"]:
        r = run(mode, uni)
        print(f"{nm:32s} {mode:8s} {'':10s} {r['cos']:4d} {r['paid']:5.0f} {r['mult']:7.2f} {r['spm']:7.2f} {r['irr']:7.1%} {r['sirr']:7.1%}   " + " ".join(f"{t} {s:.0%}" for s, t in r["top"][:6]))
