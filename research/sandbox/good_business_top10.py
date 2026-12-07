"""Top 10 of the book's good-business list by grade. Ranking rules were fixed before looking at results; all are reported, plus random picks among the top grade.
(a) hold the current top 10, re-picked every six months, equal money in each; (b) each scan put $1 into that date's top 10 and never sell.
31 Mar 2014 to 29 Dec 2023; 2024-26 not read. Mac only."""
import sys, pandas as pd, numpy as np
src = open("research/sandbox/good_business_sim.py").read().split("V = {")[0]
src = src.replace('return d[["ticker", "size", "base", "GOOD", "GOODnc", "grades", "tech", "heavy", "roc25"]].drop_duplicates("ticker")',
  'd["rocmin"] = d[["roc", "r1", "r2", "r3"]].min(axis=1); d["growth"] = d.sales_growth_1y\n    return d[["ticker", "size", "base", "GOOD", "grades", "tech", "rocmin", "roc", "growth", "mcap"]].drop_duplicates("ticker")')
exec(src)
bounds = DATES + [END]; T = (pd.Timestamp(END) - pd.Timestamp(DATES[0])).days / 365.25; T_END = pd.Timestamp(END); pend = at(END)
S = {}
for i, D in enumerate(DATES):
    d = good(D).join(at(D).rename(columns={"dt": "dt0", "c": "c0"}), on="ticker").join(at(bounds[i + 1]).rename(columns={"dt": "dt1", "c": "c1"}), on="ticker")
    d = d[d.GOOD & d.c0.notna() & ((pd.Timestamp(D) - pd.to_datetime(d.dt0)).dt.days <= 10)].copy(); d["r"] = d.c1 / d.c0 - 1; d["cend"] = d.ticker.map(pend.c); S[D] = d
RULES = {
 "grade, then most durable return on capital (lowest of 4 yrs)": lambda d, rng: d.sort_values(["grades", "rocmin"], ascending=False).head(10),
 "grade, then largest company": lambda d, rng: d.sort_values(["grades", "mcap"], ascending=False).head(10),
 "grade, then fastest sales growth": lambda d, rng: d.sort_values(["grades", "growth"], ascending=False).head(10),
 "grade, then smallest company": lambda d, rng: d.sort_values(["grades", "mcap"], ascending=[False, True]).head(10),
}
rand = lambda d, rng: d.assign(z=rng.random(len(d))).sort_values(["grades", "z"], ascending=False).head(10)
def irr(flows):
    lo, hi = -0.9, 3.0; f = lambda r: sum(a * (1 + r) ** ((T_END - pd.Timestamp(t)).days / 365.25) for t, a in flows)
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(mid) > 0: lo = mid
        else: hi = mid
    return mid
def sim(pick, rng=None, names=False):
    v = 1.0; worst = 0; held = set(); paid = got = sp = 0.0; fl = []; fs = []; log = {}
    for D in DATES:
        p = pick(S[D], rng); r = p.r.mean(); v *= 1 + r; worst = min(worst, r); held |= set(p.ticker); log[D] = list(p.ticker)
        m = (p.cend / p.c0).mean(); paid += 1; got += m; s = spy_level(END) / spy_level(D); sp += s; fl.append((D, -1.0)); fs.append((D, -1.0))
    fl.append((END, got)); fs.append((END, sp))
    return v, v ** (1 / T) - 1, worst, len(held), got / paid, sp / paid, irr(fl), irr(fs), log
spy = spy_level(END) / spy_level(DATES[0])
print(f"S&P 500: $1 -> {spy:.2f}, {spy**(1/T)-1:.1%} a year. Good list has {int(np.mean([len(S[D]) for D in DATES]))} companies on average; top grade (3) has {int(np.mean([(S[D].grades==3).sum() for D in DATES]))}")
print(f"{'top 10 picked by':62s} | re-picked every 6 months: $1->   a year  worst half  cos. | $1 each scan, never sell: $1->  a year   S&P same dates")
for k, f in RULES.items():
    v, a, w, n, m, s, ia, isp, log = sim(f)
    print(f"{k:62s} | {v:28.2f} {a:8.1%} {w:10.1%} {n:5d} | {m:28.2f} {ia:7.1%} {isp:8.1%}")
    if k.startswith("grade, then most durable") or k.startswith("grade, then largest"):
        for D in (DATES[0], "2018-03-31", DATES[-1]): print("      ", D, " ".join(log[D]))
res = [sim(rand, np.random.default_rng(s))[:8] for s in range(300)]
a = np.array([r[1] for r in res]); ia = np.array([r[6] for r in res])
print(f"\n300 random draws of 10 from the top grade: re-picked: median {np.median(a):.1%} a year, 10th-90th percentile {np.percentile(a,10):.1%} to {np.percentile(a,90):.1%}, share beating S&P {np.mean(a > spy**(1/T)-1):.0%}, share reaching 20%+ {np.mean(a >= .20):.0%}, 30%+ {np.mean(a >= .30):.0%}")
print(f"                                          never sell: median {np.median(ia):.1%}, 10th-90th {np.percentile(ia,10):.1%} to {np.percentile(ia,90):.1%}, share beating S&P same dates {np.mean(ia > res[0][7]):.0%}")
tk = lambda d, rng: d[d.tech].sort_values(["grades", "rocmin"], ascending=False).head(10)
v, a_, w, n, m, s, ia_, isp, log = sim(tk); print(f"\ntechnology only, grade then most durable: re-picked {a_:.1%} a year (worst half {w:.1%}); never sell {ia_:.1%} vs S&P {isp:.1%}")
