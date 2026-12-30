"""v7 A1/A2/G1: where v6's lead came from, what sales cost, what it missed, and its risk. 2012-2023 only."""
import sys; sys.path.insert(0, "research/sandbox")
from v7_lib import *
M = members(); W = weights(M); R = A["ret"]
top = np.where(U100 & B["present"], CAPW, 0.0); top = top / top.sum(1, keepdims=True)
pr, pt = (W * R).sum(1), (top * R).sum(1)
act = (W - top) * (R - pt[:, None])                     # active contribution per check, per company
tot = act.sum(0); o = np.argsort(-tot); S = tot.sum()
print(f"A1. v6 lead over the unscreened 100 largest, summed over checks: {S:+.1%} (arithmetic)")
print("   biggest helpers:", ", ".join(f"{TK[j]} {tot[j]:+.1%}" for j in o[:10]))
print("   biggest drags:  ", ", ".join(f"{TK[j]} {tot[j]:+.1%}" for j in o[::-1][:8]))
print(f"   top 5 helpers = {tot[o[:5]].sum()/S:.0%} of the lead; top 10 = {tot[o[:10]].sum()/S:.0%}")
held = act[:, M.any(0)].sum(); print(f"   from companies v6 held: {held:+.1%}; from large companies it avoided: {S-held:+.1%}")
drop = lambda names: score(weights(M & ~np.isin(np.arange(N), [IX[t] for t in names])[None, :]), "v6 without " + "+".join(names))
print(HEAD); print(line(bench(), False)); print(line(v6(), False))
for names in (["AAPL"], ["AAPL", "MSFT"], [TK[j] for j in o[:5]]): print(line(drop(names), False))
print("\nA2. Sales (company, date sold, its return vs v6 over the following 2 years):")
net = []
for i in range(1, n):
    for j in np.flatnonzero(M[i - 1] & ~M[i]):
        k = min(i + 4, n); own = np.prod(1 + R[i:k, j]) - 1; port = np.prod(1 + pr[i:k]) - 1
        net.append((DATES[i], TK[j], own, port, W[i - 1, j]))
for d, t, a, b, w in net: print(f"   {d} {t:6s} weight {w:5.1%}  after sale {a:+6.0%} vs v6 {b:+6.0%}  -> selling {'helped' if a < b else 'cost'}")
print(f"   {sum(a < b for _, _, a, b, _ in net)} of {len(net)} sales helped; weight-weighted gain from selling: {sum(w * (b - a) for _, _, a, b, w in net):+.2%}")
print("\n   Biggest contributors to the unscreened 100 that v6 did NOT hold at the time (weight x return):")
miss = (top * R * ~M); mo = np.argsort(-miss.sum(0))[:12]
with np.errstate(invalid="ignore"):
    for j in mo:
        first = lambda arr: next((DATES[i] for i in range(n) if arr[i, j]), "never")
        r5 = ~np.isnan(Rk[:, :, j]).any(0)
        print(f"   {TK[j]:6s} {miss[:, j].sum():+.1%}  first held {first(M)};  ROC>=30% latest yr from {first(Rk[0] >= .3)};  5-yr record exists from {first(r5[:, None].repeat(N, 1) if False else np.tile(r5[:, None], (1, N)))};  cash test from {first(CASH)}; debt test from {first(DEBT)}; heavy {bool(B['heavy'][:, j].any())}")
print("\nG1. Risk")
s = v6()["s"]; sp = bench()["s"]; dd = s / s.cummax() - 1
worst = dd.idxmin(); peak = s[:worst].idxmax(); rec = s[worst:][s[worst:] >= s[peak]].index
print(f"   worst fall {dd.min():.1%}: peak {peak.date()}, bottom {worst.date()}, recovered {rec[0].date() if len(rec) else 'not by end'}")
dd2 = dd[dd.index > (rec[0] if len(rec) else worst)]
if len(dd2): print(f"   next worst fall after that: {dd2.min():.1%} at {dd2.idxmin().date()}")
yr = pd.DataFrame({"v6": s.resample("YE").last().pct_change(), "sp": sp.resample("YE").last().pct_change()}).dropna()
yr.loc[pd.Timestamp("2012-12-31")] = [s[:"2012"].iloc[-1] / s.iloc[0] - 1, sp[:"2012"].iloc[-1] / sp.iloc[0] - 1]; yr = yr.sort_index()
print("   by year (v6, S&P, gap): " + "; ".join(f"{d.year} {a:+.0%} {b:+.0%} {a-b:+.0%}" for d, (a, b) in zip(yr.index, yr.values)))
print(f"   years ahead of the S&P: {(yr.v6 > yr.sp).sum()} of {len(yr)}; worst gap {(yr.v6 - yr.sp).min():+.0%}")
roll = (s / s.shift(756)) ** (1 / 3) - (sp / sp.shift(756)) ** (1 / 3); print(f"   3-year rolling lead: lowest {roll.min():+.1%} a year, share of days ahead {(roll.dropna() > 0).mean():.0%}")
