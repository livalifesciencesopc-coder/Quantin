"""G7: buying growers after a 40% fall. Pre-registered in guesses_route3_fallen.md. 2012-2023 only."""
import sys; sys.path.insert(0, "research/sandbox")
from r3_lib import *
SPd = SPY.values; V6 = dict(g1=.196, g2=.204, sh1=1.21, sh2=.80)
def price_at(e): return pd.DataFrame(np.asarray(ADJ[max(e - 5, 0):e + 1], "float64")).ffill().values[-1]
B2 = list(BUY) + [len(DAYS) - 1]; Pm = np.stack([price_at(e) for e in B2]); gone = np.stack([LAST < e for e in B2])
def book(sig, hold):
    """equal stake at each signal, held `hold` checks, never trimmed, no second stake while held; leftover weight goes to the S&P (stake 1 per slot, 20 slots minimum)"""
    val, age, W = {}, {}, []
    for i in range(n):
        for j in list(val):
            age[j] += 1
            if gone[i, j] or age[j] >= hold: val.pop(j); age.pop(j)
        for j in np.flatnonzero(sig[i]):
            if j not in val: val[j] = 1.0; age[j] = 0
        tot = max(sum(val.values()), 20 if len(val) < 20 else 0) or 1.0; W.append({int(j): v / tot for j, v in val.items()})
        if i < n - 1:
            for j in val: g = Pm[i + 1, j] / Pm[i, j]; val[j] *= g if g == g else 1.0
    return W
def with_spy(W, label):
    """portfolio daily value with the unfilled part in the S&P"""
    v = 1.0; out = [np.array([1.0])]; prev = {}; ps = 0.0; cst = 0; contrib = {}
    for i in range(n):
        a, z = B2[i], B2[i + 1]; sel = np.array(sorted(W[i]), dtype=int); R, ok = rel_path(sel, a, z) if len(sel) else (np.ones((z - a + 1, 0)), np.zeros(0, bool)); sel, R = sel[ok] if len(sel) else sel, R[:, ok] if len(sel) else R
        w = np.array([W[i][j] for j in sel]); s = 1 - w.sum(); now = dict(zip(sel.tolist(), w.tolist())); c = sum(abs(now.get(j, 0) - prev.get(j, 0)) * side_cost(F["adv"][i, j]) for j in set(now) | set(prev)) + abs(s - ps) * .0005; cst += c; v *= 1 - c
        path = (R @ w if len(sel) else 0) + s * SPd[a:z + 1] / SPd[a]; out.append(v * path[1:]); prev = {j: x * r / path[-1] for j, x, r in zip(sel.tolist(), w, R[-1])} if len(sel) else {}; ps = s * SPd[z] / SPd[a] / path[-1]; v *= path[-1]
        for j, x, r in zip(sel, w, R[-1] if len(sel) else []): contrib[j] = contrib.get(j, 0) + x * (r - SPd[z] / SPd[a])
    s = pd.Series(np.concatenate(out), index=DAYS[B2[0]:B2[-1] + 1]); g, sh, dd = stats(s); g1, s1, _ = stats(s[:SPLIT]); g2, s2, _ = stats(s[SPLIT:]); top = sorted(contrib.values(), reverse=True)
    r = dict(label=label, g=g, g1=g1, g2=g2, sh1=s1, sh2=s2, dd=dd, turn=0, cost=cst / 11.75, hold=np.mean([len(w) for w in W]), top5=np.nan, contrib=contrib); return r
SP = spy_row(DAYS[BUY[0]]); print(HEAD); print(line(SP))
with np.errstate(all="ignore"):
    q = (G3 >= .15) & (F["roc0"] >= .20) & (F["ebit0"] > 0) & (F["ocf0"] > 0) & (F["nd"] >= 245); mid, wide = base_universe(1e9, 2e10), base_universe(3e8, 1e14); fell = F["mom12"] * 1.0; now12 = np.stack([Pm[i] / price_at(BUY[i] - 252) - 1 for i in range(n)])
    T = {"G7a fell 40%+, $1-20bn, held 3 years": (mid & q & (now12 <= -.4), 6), "G7b fell 30%+": (mid & q & (now12 <= -.3), 6), "G7c held 2 years": (mid & q & (now12 <= -.4), 4), "G7d held 5 years": (mid & q & (now12 <= -.4), 10), "G7e any size over $300m": (wide & q & (now12 <= -.4), 6), "G7f growers that did not fall (contrast)": (mid & q & (now12 > -.1), 6)}
for lab, (sig, h) in T.items():
    r = with_spy(book(sig, h), lab); c = pd.Series({TK[j]: x for j, x in r["contrib"].items()}).sort_values(ascending=False); print(line(r, f"{verdict(r, SP, V6)} | bought {int(sum(1 for _ in c))} companies; best {list(c.head(4).index)} worst {list(c.tail(3).index)}"))
sig = T["G7a fell 40%+, $1-20bn, held 3 years"][0]; print("signals per check:", {CHECKS[i]: [TK[j] for j in np.flatnonzero(sig[i])] for i in range(n) if sig[i].any()})
