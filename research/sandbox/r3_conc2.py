"""Route 2 survivors: try to break 'best 8 of v6's list by 3-year sales growth' and 'the 8 largest, equal money'. 2012-2023."""
import sys; sys.path.insert(0, "research/sandbox")
from v7_lib import *
M = members(); V = v6(); cnt = 0
def keep(rank, k, M=M):
    K = np.zeros_like(M)
    for i in range(n): o = np.flatnonzero(M[i]); r = np.nan_to_num(rank[i, o], nan=-1e18); K[i, o[np.argsort(-r, kind="stable")[:k]]] = True
    return K
eq = lambda K: K / np.maximum(K.sum(1, keepdims=True), 1)
print(HEAD); print(line(V, False)); g3 = A["sg3"]
print("Neighbours: how many names, by 3-year sales growth, equal money")
for k in (3, 4, 6, 7, 8, 9, 10, 12, 15): cnt += 1; print(line(score(eq(keep(g3, k)), f"  best {k} by 3-year growth")))
print("Other ways to do the same thing")
for lab, W in (("  best 8 by 1-year growth, equal", eq(keep(A["sg"], 8))), ("  best 8 by 3-year growth, by size", weights(keep(g3, 8))), ("  best 12 by 3-year growth, by size", weights(keep(g3, 12))), ("  all of v6, size x growth rank", weights(M, score=np.where(M, pd.DataFrame(np.where(M, g3, np.nan)).rank(axis=1, pct=True).values, 0))),
               ("  8 largest AND growing 5%+ (else fewer)", eq(keep(np.where(g3 >= .05, CAPW, np.nan), 8) & (np.nan_to_num(g3, nan=-1) >= .05))), ("  worst 8 by 3-year growth (opposite)", eq(keep(-np.nan_to_num(g3, nan=9), 8)))): cnt += 1; print(line(score(W, lab)))
def contrib(K):
    W = eq(K); c = np.zeros(N)
    for i in range(n):
        a, z = BOUND[i], BOUND[i + 1]; last = pd.DataFrame(PV[a:z + 1]).ffill().values[-1] / PV[a]; c[COLS] += W[i][COLS] * (np.nan_to_num(last, nan=1) - 1)
    return pd.Series(c, TK).sort_values(ascending=False)
for lab, rk in (("best 8 by growth", g3), ("8 largest, equal", CAPW)):
    K = keep(rk, 8); c = contrib(K); tot = c.sum(); print(f"\n{lab}: share of gains by company:", {k: f"{v / tot:.0%}" for k, v in c.head(9).items()}, "| names ever held:", int(K.any(0).sum()))
    for t in list(c.head(4).index): M2 = M.copy(); M2[:, IX[t]] = False; print(line(score(eq(keep(rk, 8, M2)), f"  without {t}")))
    M2 = M.copy(); M2[:, [IX[t] for t in c.head(3).index]] = False; r = score(eq(keep(rk, 8, M2)), "  without its three best"); print(line(r)); r = score(weights(M2), "  (v6 without the same three)"); print(line(r))
    s = score(eq(K))["s"]; v = V["s"]; y = (s / v).resample("YE").last(); y = pd.concat([pd.Series([1.0]), y]).pct_change().dropna(); print("  ahead of v6 by year:", {k.year: f"{x:+.0%}" for k, x in y.items()})
print("\nHeld by 'best 8 by growth':"); K = keep(g3, 8)
for i in range(0, n, 2): print("  ", DATES[i], [TK[j] for j in np.flatnonzero(K[i])[np.argsort(-CAPW[i, np.flatnonzero(K[i])])]])
print("variants:", cnt)
