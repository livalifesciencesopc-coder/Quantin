"""Route 2, K1-K3 as pre-registered: how few of v6's own companies should we hold? 2012-2023."""
import sys; sys.path.insert(0, "research/sandbox")
from v7_lib import *
M = members(); V = v6(); print(HEAD); print(line(bench(), False)); print(line(V, False)); cnt = 0
def keep(rank, k):          # rank: n x N, high = best; keep the k best of v6's holdings
    K = np.zeros_like(M)
    for i in range(n): o = np.flatnonzero(M[i]); r = np.nan_to_num(rank[i, o], nan=-1e18); K[i, o[np.argsort(-r, kind="stable")[:k]]] = True
    return K
def eq(K): return K / np.maximum(K.sum(1, keepdims=True), 1)
def go(W, lab):
    global cnt; cnt += 1; r = score(W, lab); print(line(r), flush=True); return r
print("\nK1: only the biggest of v6's list")
res = {}
for k in (1, 2, 3, 5, 8, 10, 15): res[k] = go(weights(keep(CAPW, k)), f"K1 the {k} largest, by size")
for k in (3, 5, 8, 10): go(eq(keep(CAPW, k)), f"K1 the {k} largest, equal money")
print("\nK2: the best few by one measure, equal money")
with np.errstate(all="ignore"):
    S2 = {"return on capital": np.nanmean(np.clip(Rk, -1, 5), 0), "3-year sales growth": A["sg3"], "12-month price trend": A.get("mom12", A.get("mom")), "cheapness (earnings yield)": A["ey"]}
print("  measures available:", [k for k, v in S2.items() if v is not None], "| arrays:", sorted(A.keys()))
for nm, sc in S2.items():
    if sc is None: continue
    for k in (5, 8): go(eq(keep(sc, k)), f"K2 best {k} by {nm}")
print("\nK3: 2,000 random picks from v6's list, kept while v6 keeps them"); rng = np.random.default_rng(7)
allp = go(eq(M), "all of v6's names, equal money")
R = np.ones((n, len(COLS)))
def fast(Wc):               # growth only, by check: buy and hold between checks, cost 0.05% a side
    v = 1.0; prev = np.zeros(len(COLS)); path = [1.0]
    for i in range(n):
        w = Wc[i]; v *= 1 - COST * np.abs(w - prev).sum(); g = w * R[i]; s = g.sum() + 1 - w.sum(); prev = g / s; v *= s; path.append(v)
    return np.array(path)
for i in range(n):
    a, z = BOUND[i], BOUND[i + 1]; x = PV[z] / PV[a]; last = pd.DataFrame(PV[a:z + 1]).ffill().values[-1] / PV[a]; R[i] = np.where(np.isnan(last), 1.0, last)
yrs = (DAYS[BOUND[-1]] - DAYS[BOUND[0]]).days / 365.25; ks = [d <= SPLIT for d in DATES] ; s0 = sum(1 for d in DATES if d < "2019-12-31"); chk = fast(allp and eq(M)[:, COLS])[-1] ** (1 / yrs) - 1; print(f"   (fast engine check: {chk:.1%} against {allp['g']:.1%})")
Mc = M[:, COLS]; spg = bench()["g"]
for k in (3, 5, 8, 12):
    out = []; dd = []
    for t in range(2000):
        pr = rng.random(len(COLS)); W = np.zeros((n, len(COLS)))
        for i in range(n): o = np.flatnonzero(Mc[i]); c = o[np.argsort(-pr[o])[:k]]; W[i, c] = 1 / len(c)
        p = fast(W); out.append(p[-1] ** (1 / yrs) - 1); dd.append((p / np.maximum.accumulate(p) - 1).min())
    q = np.percentile(out, [2.5, 25, 50, 75, 97.5]); print(f"   {k:2d} random names: median {q[2]:.1%}, middle half {q[1]:.1%} to {q[3]:.1%}, 95% range {q[0]:.1%} to {q[4]:.1%}; beat the S&P {np.mean(np.array(out) > spg):.0%}; beat v6 {np.mean(np.array(out) > V['g']):.0%}; typical worst fall at checks {np.median(dd):.0%}", flush=True)
print("variants:", cnt)
print("\nWho was v6's largest holding at each check?", {DATES[i]: TK[int(np.argmax(np.where(M[i], CAPW[i], 0)))] for i in range(n)})
