"""v7 batch 2: stress the batch-1 survivors (valuation limit at entry; sales-growth floor at entry). 2012-2023 only.
Guess written before running: the valuation result is luck or one company; a random block of the same size will match it >10% of the time."""
import sys, time; sys.path.insert(0, "research/sandbox")
from v7_lib import *
from v7_B_variants import mem2, M0
rng = np.random.default_rng(7)
cands = {}
with np.errstate(invalid="ignore"):
    cands["EV<=15"] = (A["evn"] <= 15) & (A["evn"] > 0); cands["EV<=20"] = (A["evn"] <= 20) & (A["evn"] > 0)
    cands["yield>=5%"] = A["ey"] >= .05; cands["sales3y>5%"] = A["sg3"] > .05
    elig = GOOD & U100 & B["present"]
    print(HEAD); print(line(v6(), False))
    print("-- neighbours of the valuation limit")
    for x in (8, 10, 12, 15, 18, 20, 25, 40): print(line(score(weights(mem2(entry=(A["evn"] <= x) & (A["evn"] > 0))), f"EV / normal op income <= {x} at entry")))
    for x in (.02, .03, .05, .06, .07, .08, .10): print(line(score(weights(mem2(entry=A["ey"] >= x)), f"earnings yield >= {x:.0%} at entry")))
    print("-- neighbours of the sales-growth floor")
    for x in (.02, .04, .05, .06, .08): print(line(score(weights(mem2(entry=A["sg3"] > x)), f"sales growth 3y > {x:.0%} at entry")))
    for x in (.03, .05, .08): print(line(score(weights(mem2(entry=A["sg"] > x)), f"sales growth 1y > {x:.0%} at entry")))
for name, e in cands.items():
    M = mem2(entry=e); gone = M0 & ~M
    blocked = elig & ~e; rate = blocked.sum() / elig.sum()
    kept_out = sorted({TK[j] for j in np.flatnonzero(gone.any(0))}, key=lambda t: -gone[:, IX[t]].sum())
    print(f"\n{name}: blocks {rate:.0%} of qualifying company-checks. Kept out or delayed (checks missed): " + ", ".join(f"{t} {int(gone[:, IX[t]].sum())}" for t in kept_out[:18]))
    W0, W1 = weights(M0), weights(M); d = ((W1 - W0) * A["ret"]).sum(0); o = np.argsort(-np.abs(d))[:8]
    print("   gain came from weight changes in: " + ", ".join(f"{TK[j]} {d[j]:+.1%}" for j in o))
    base = score(W1, name); res = []
    t0 = time.time()
    for _ in range(200):
        r = score(weights(mem2(entry=rng.random((n, N)) > rate)), "")
        res.append((r["g"], r["g1"], r["g2"], r["sh1"], r["sh2"]))
        if time.time() - t0 > 28: break
    res = np.array(res); b = v6()
    print(f"   random blocks of the same size ({len(res)} runs): growth mean {res[:,0].mean():.1%}, 5th-95th {np.percentile(res[:,0],5):.1%}-{np.percentile(res[:,0],95):.1%}; "
          f"share beating this candidate on growth {(res[:,0] >= base['g']).mean():.0%}; share beating v6 in both periods on growth and Sharpe {((res[:,1]>b['g1'])&(res[:,2]>b['g2'])&(res[:,3]>b['sh1'])&(res[:,4]>b['sh2'])).mean():.0%}")
