"""What the screen missed: the best share-price performers from 31 Mar 2012 to 29 Dec 2023, and how each stood on the screen. Mac only (contains the future)."""
import sys, pandas as pd, numpy as np
src = open("research/sandbox/good_business_sim.py").read().split("V = {")[0]
src = src.replace('return d[["ticker", "size", "base", "GOOD", "GOODnc", "grades", "tech", "heavy", "roc25"]].drop_duplicates("ticker")',
  'd["fin"] = fin; d["bio"] = ind.str.contains("Biotech"); d["profit"] = d.ebit > 0; d["has4"] = d[["roc", "r1", "r2", "r3"]].notna().all(axis=1)\n'
  '    return d[["ticker", "co_name", "size", "base", "GOOD", "grades", "heavy", "roc15", "cash", "lowdebt", "fin", "bio", "profit", "has4", "industry", "mcap"]].drop_duplicates("ticker")')
exec(src)
G = {D: good(D).set_index("ticker") for D in DATES}; p0 = at(DATES[0]); p1 = at(END)
g0 = G[DATES[0]].join(p0.rename(columns={"c": "c0", "dt": "dt0"})).join(p1.rename(columns={"c": "c1", "dt": "dt1"}))
g0 = g0[g0.c0.notna() & ((pd.Timestamp(DATES[0]) - pd.to_datetime(g0.dt0)).dt.days <= 10) & ((pd.Timestamp(END) - pd.to_datetime(g0.dt1)).dt.days <= 10)].copy()
g0["mult"] = g0.c1 / g0.c0; sp = spy_level(END) / spy_level(DATES[0])
first = {}
for D in DATES:
    for t in G[D].index[G[D].GOOD]:
        first.setdefault(t, D)
def why(r):
    if r.GOOD: return f"PASSED, grade {int(r.grades)}"
    if r.fin: return "financial company (not screened)"
    if r.bio: return "biotech (not screened)"
    if not r.profit: return "not profitable"
    x = []
    if r.heavy: x.append("avoided industry")
    if not r.has4: x.append("no four-year record")
    elif not r.roc15: x.append("return on capital under 15% in a year")
    if not r.cash: x.append("cash flow below profit")
    if not r.lowdebt: x.append("debt over 3x profit")
    return "; ".join(x)
g0["why"] = [why(r) for r in g0.itertuples()]
print(f"companies in the March 2012 screen still trading at the end: {len(g0)}; S&P grew {sp:.2f}x")
for nm, m in [("grew 10x or more", g0.mult >= 10), ("grew 5x to 10x", (g0.mult >= 5) & (g0.mult < 10)), ("beat the S&P", g0.mult > sp)]:
    y = g0[m]; print(f"{nm:18s}: {len(y):4d} companies | passed the screen in Mar 2012: {int(y.GOOD.sum()):3d} ({y.GOOD.mean():.0%}) | in its top grade: {int((y.GOOD & (y.grades == 3)).sum())} | passed at some later scan: {sum(t in first for t in y.index) - int(y.GOOD.sum())}")
print(f"of the {int(g0.GOOD.sum())} that passed in Mar 2012 and still trade: grew 10x+ {(g0[g0.GOOD].mult >= 10).mean():.0%}, 5x+ {(g0[g0.GOOD].mult >= 5).mean():.0%}, beat S&P {(g0[g0.GOOD].mult > sp).mean():.0%}; of all others: 10x+ {(g0[~g0.GOOD].mult >= 10).mean():.0%}, 5x+ {(g0[~g0.GOOD].mult >= 5).mean():.0%}, beat S&P {(g0[~g0.GOOD].mult > sp).mean():.0%}")
t10 = g0[g0.mult >= 10]
def bucket(w):
    if w.startswith("PASSED"): return "passed"
    for k in ["financial", "biotech", "not profitable", "avoided industry", "no four-year record", "return on capital under 15%", "cash flow below profit", "debt over 3x"]:
        if k in w: return k
    return "other"
print("\nwhy the 10x companies were not on the March 2012 list:"); print(t10.why.map(bucket).value_counts().to_string())
print("\ntop 40 performers, Mar 2012 to Dec 2023:")
for t, r in g0.sort_values("mult", ascending=False).head(40).iterrows():
    print(f"  {t:6s} {str(r.co_name)[:26]:26s} {r.mult:6.1f}x  Mar 2012: {r.why[:62]:62s} first passed: {first.get(t, 'never')[:7]}")
late = [t for t in set().union(*[set(G[D].index) for D in DATES]) if t not in G[DATES[0]].index]
print("\nnot yet listed or not screened in March 2012 (e.g. later listings):", len(late))
