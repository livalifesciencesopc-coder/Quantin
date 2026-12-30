"""A1 again with wrong market values removed from the comparison basket. Found 29 Dec 2026: 24 of the 2,400 entries in the 'unscreened 100 largest' had impossible market values
(Carnival at $23 trillion, WW International at $4.7 trillion). They never entered v6 (they fail its tests), but they distorted the basket v6 was compared with."""
import sys; sys.path.insert(0, "research/sandbox")
from v7_lib import *
import r3_lib as R3
M = members(); W = weights(M); R = A["ret"]; F3 = np.full((n, N), np.nan); ADV = F3.copy()
for j, t in enumerate(TK):
    k = R3.IX.get(t)
    if k is not None: F3[:, j], ADV[:, j] = R3.F["mcap"][:, k], R3.F["adv"][:, k]
with np.errstate(all="ignore"): bad = (CAPW > 2 * F3) | (np.isnan(F3) & (ADV < CAPW * 3e-4) & (CAPW > 2e10))
print("v6 holdings with a doubtful market value:", sorted({f"{TK[j]} {DATES[i][:7]} ({CAPW[i, j] / 1e9:.0f} vs {F3[i, j] / 1e9:.0f} bn)" for i, j in zip(*np.nonzero(M & bad))}))
cap = np.where(bad, np.nan_to_num(F3), CAPW); base = B["nonfin"] & B["present"]; rk = pd.DataFrame(np.where(base & (cap > 0), cap, np.nan)).rank(axis=1, ascending=False).values
with np.errstate(invalid="ignore"): top = np.where(rk <= 100, cap, 0.0)
top = top / top.sum(1, keepdims=True); r0 = np.nan_to_num(R); pr, pt = (W * r0).sum(1), (top * r0).sum(1); act = (W - top) * (r0 - pt[:, None]); tot = act.sum(0); o = np.argsort(-tot); S = tot.sum()
print(f"removed or corrected: {int((bad & (np.nan_to_num(A['capr'], nan=1e9) <= 100)).sum())} entries"); print(HEAD); print(line(score(top, "unscreened 100 largest, cleaned, by size"), False)); print(line(v6(), False)); print(line(bench(), False))
print(f"A1 cleaned: lead {S:+.1%}; helpers:", ", ".join(f"{TK[j]} {tot[j]:+.1%}" for j in o[:10])); print("   drags:", ", ".join(f"{TK[j]} {tot[j]:+.1%}" for j in o[::-1][:8]))
print(f"   top 5 = {tot[o[:5]].sum() / S:.0%}, top 10 = {tot[o[:10]].sum() / S:.0%}; from companies v6 held {act[:, M.any(0)].sum():+.1%}, from large companies it avoided {act[:, ~M.any(0)].sum():+.1%}")
# does the cleaning change v6 itself (two doubtful weights, and slots in the 100 largest taken by impossible companies)?
import v7_lib as L
L.CAPW = cap
with np.errstate(invalid="ignore"): U = rk <= 100
print(line(score(weights(members(inU=U)), "v6 with the cleaned values"), False))
from r3_conc3 import eq
def pick2(k, fl, M=members(inU=U)):
    K = np.zeros_like(M)
    for i in range(n): q = np.flatnonzero(M[i] & (np.nan_to_num(A["sg3"][i], nan=-9) >= fl)); K[i, q[np.argsort(-cap[i, q], kind="stable")[:k]]] = True
    return K
print(line(score(eq(pick2(8, .05)), "Eight with the cleaned values")))
