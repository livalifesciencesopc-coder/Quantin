import sys; sys.argv = ["x", "none"]; exec(open("research/sandbox/r3_copy2.py").read().split('if step == "main":')[0])
use_copy(); out = []
for inv, g in q[q.w >= .005].groupby("investor"):
    ks = set(g.k); st = next((k for k in range(K0, m) if k in ks), None)
    if st is None or m - st < 20 or len([k for k in range(st, m) if k in ks]) < .9 * (m - st): continue
    s, turn, c_, _ = simulate(W_from(g.assign(x=g.w)), start=st, checks_buy=BUYQ, adv=ADVQ); a, b = stats(s), stats(SPY[s.index[0]:]); out.append((a[0] - b[0], inv, a[0], a[1], b[1], a[2], s.index[0].year, turn))
out.sort(reverse=True); extra = ("Coatue", "Baillie", "Druckenmiller", "Munger", "Soros", "Bridgewater"); site = [o for o in out if not any(e in o[1] for e in extra)]
print(f"D11 whole filing at own weights: {sum(o[0] > 0 for o in site)} of {len(site)} on the site's list beat the S&P ({sum(o[0] > 0 for o in out)} of {len(out)} in all); with a better Sharpe too {sum(o[0] > 0 and o[3] > o[4] for o in out)}; median gap {np.median([o[0] for o in out]):+.1%}")
for o in out: print(f"   {o[1][:46]:46s} {o[2]:6.1%} ({o[0]:+5.1%} against the S&P)  Sharpe {o[3]:.2f}  worst fall {o[5]:.0%}  from {o[6]}")
