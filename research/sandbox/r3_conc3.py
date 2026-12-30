"""Route 2, candidate: v6's list -> only companies growing sales 5%+ a year (3-year average) -> the 8 largest -> equal money. Neighbours, placebo, luck. 2012-2023."""
import sys; sys.path.insert(0, "research/sandbox")
from v7_lib import *
M = members(); V = v6(); g3 = A["sg3"]; cnt = 0; yrs = (DAYS[BOUND[-1]] - DAYS[BOUND[0]]).days / 365.25
def pick(k, floor, M=M, rank=CAPW):
    K = np.zeros_like(M)
    for i in range(n): o = np.flatnonzero(M[i] & (np.nan_to_num(g3[i], nan=-9) >= floor)); K[i, o[np.argsort(-rank[i, o], kind="stable")[:k]]] = True
    return K
eq = lambda K: K / np.maximum(K.sum(1, keepdims=True), 1)
if __name__ == "__main__":
    print(HEAD); print(line(bench(), False)); print(line(V, False)); print("growth a year for each setting (all | train | valid | Sharpe | worst fall), equal money")
    for fl in (-9, 0, .03, .05, .08, .10, .15):
        row = []
        for k in (5, 6, 8, 10, 12): cnt += 1; r = score(eq(pick(k, fl)), ""); row.append(f"{r['g']:.1%} {r['g1']:.0%}/{r['g2']:.0%} {r['sh1']:.2f}/{r['sh2']:.2f} {r['dd']:.0%} {verdict(r)[:3]}")
        print(f"  floor {'none' if fl == -9 else f'{fl:.0%}':>4s} | " + " | ".join(f"{k}: {x}" for k, x in zip((5, 6, 8, 10, 12), row)), flush=True)
    c = pick(8, .05); rc = score(eq(c), "CANDIDATE"); print(line(rc)); print(line(score(weights(c), "  same names, by size"))); cnt += 1
    # who earned it, and without them
    W = eq(c); ct = np.zeros(N)
    for i in range(n): a, z = BOUND[i], BOUND[i + 1]; last = pd.DataFrame(PV[a:z + 1]).ffill().values[-1] / PV[a]; ct[COLS] += W[i][COLS] * (np.nan_to_num(last, nan=1) - 1)
    ct = pd.Series(ct, TK).sort_values(ascending=False); print("share of gains:", {k: f"{v / ct.sum():.0%}" for k, v in ct.head(8).items()}, "names ever held", int(c.any(0).sum()))
    for drop in (["NVDA"], ["AMZN"], ["AAPL"], ["GOOGL"], ["MSFT"], list(ct.index[:3]), list(ct.index[:5])):
        M2 = M.copy(); M2[:, [IX[t] for t in drop]] = False; r = score(eq(pick(8, .05, M2)), "  without " + ", ".join(drop)); b = score(weights(M2), ""); print(line(r) + f"  (v6 without them {b['g']:.1%})")
    # year by year, rolling windows
    s, v, sp = rc["s"], V["s"], bench()["s"]; yy = lambda x: x.resample("YE").last().pct_change().fillna(x.resample("YE").last().iloc[0] - 1)
    print("by year, candidate / v6 / S&P:", {k.year: f"{a:.0%}/{b:.0%}/{c_:.0%}" for k, a, b, c_ in zip(yy(s).index, yy(s), yy(v), yy(sp))})
    for w, lab in ((756, "3-year"), (1260, "5-year")): d = (s / s.shift(w)) ** (252 / w) - (v / v.shift(w)) ** (252 / w); d = d.dropna(); e = ((s / s.shift(w)) ** (252 / w) - (sp / sp.shift(w)) ** (252 / w)).dropna(); print(f"  rolling {lab}: ahead of v6 {np.mean(d > 0):.0%} of the time (worst {d.min():+.1%} a year); ahead of the S&P {np.mean(e > 0):.0%} (worst {e.min():+.1%})")
    # luck: 20,000 random sets of 8 from v6's list
    R = np.ones((n, len(COLS))); Mc = M[:, COLS]; rng = np.random.default_rng(11)
    for i in range(n): last = pd.DataFrame(PV[BOUND[i]:BOUND[i + 1] + 1]).ffill().values[-1] / PV[BOUND[i]]; R[i] = np.where(np.isnan(last), 1, last)
    out = np.empty(20000)
    O = [np.flatnonzero(Mc[i]) for i in range(n)]
    for t in range(20000):
        pr = rng.random(len(COLS)); v0 = 1.0
        for i in range(n): c8 = O[i][np.argpartition(-pr[O[i]], 7)[:8]] if len(O[i]) > 8 else O[i]; v0 *= R[i, c8].mean()
        out[t] = v0 ** (1 / yrs) - 1
    m = lambda N_: np.median([rng.choice(out, N_).max() for _ in range(4000)])
    print(f"luck: random sets of 8 from v6's list: median {np.median(out):.1%}; share reaching the candidate's {rc['g']:.1%}: {np.mean(out >= rc['g']):.2%}; best of 60 random tries would typically show {m(60):.1%}, best of 150 {m(150):.1%}")
    print("variants:", cnt); print("last holdings (30 Sep 2023):", [TK[j] for j in np.flatnonzero(c[-1])[np.argsort(-CAPW[-1, np.flatnonzero(c[-1])])]])
