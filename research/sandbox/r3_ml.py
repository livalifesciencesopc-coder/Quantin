"""S14: machine learning, retrained at every check only on outcomes already known by then. 2012-2023 data; first picks 31 Mar 2015."""
import sys; sys.path.insert(0, "research/sandbox")
from r3_lib import *
from sklearn.ensemble import HistGradientBoostingRegressor as HGB
from sklearn.linear_model import Ridge
V6 = dict(g1=.196, g2=.204, sh1=1.21, sh2=.80)
def price_at(e):
    lo = np.asarray(ADJ[e - 5:e + 1], "float64"); return pd.DataFrame(lo).ffill().values[-1]
lastpx = np.array([ADJ[LAST[j], j] if 0 <= LAST[j] < len(DAYS) else np.nan for j in range(N)], "float64")
B2 = list(BUY) + [len(DAYS) - 1]; Pm = np.stack([price_at(e) for e in B2]); gone = np.stack([LAST < e for e in B2])
R6 = np.full((n, N), np.nan)
for i in range(n): p1 = np.where(gone[i + 1], lastpx * HAIR, Pm[i + 1]); R6[i] = np.where(gone[i], np.nan, p1 / Pm[i] - 1)
R12 = np.full((n, N), np.nan)
for i in range(n - 1): R12[i] = (1 + R6[i]) * np.where(gone[i + 1], 1, 1 + np.nan_to_num(R6[i + 1])) - 1     # out of the market after a delisting
with np.errstate(all="ignore"):
    X = dict(ey=EY, ey3=EY3, roc=F["roc0"], roc_avg=np.nanmean(np.clip(RO, -1, 3), 0), mom12=F["mom12"], mom6=F["mom6"], mom1=F["mom1"], hi52=F["hi52"], vol=F["vol"], adv=F["adv"], mcap=F["mcap"], turn=F["turn"], g1=G1, g2=G2, g3=G3,
             margin=F["ebit0"] / F["rev0"], dmargin=F["ebit0"] / F["rev0"] - F["ebit1"] / F["rev1"], accr=(F["ocf0"] - F["ni0"]) / F["mcap"], lev=NETDEBT / F["mcap"], dsh=F["dsh"], bm=F["equity"] / F["mcap"], sales=F["rev0"] / F["mcap"], fcf=F["ocf0"] / F["mcap"], years=YRS.astype(float))
names = list(X)
def run_ml(label, U, model, first=6, k=30):
    Un = U & ~np.isnan(F["ebit0"]); Z = np.stack([pct(np.where(np.isfinite(X[c]), X[c], np.nan), Un) for c in names], -1); Y = pct(R12, Un)     # ranks inside each check
    sc = np.full((n, N), np.nan); ic = []
    for i in range(first, n):
        tr = [t for t in range(0, i - 1)]; a = np.concatenate([Z[t][Un[t] & ~np.isnan(Y[t])] for t in tr]); b = np.concatenate([Y[t][Un[t] & ~np.isnan(Y[t])] for t in tr])   # t + 2 <= i: outcome known
        if model == "trees": ms = [HGB(max_depth=4, learning_rate=.05, max_iter=200, min_samples_leaf=200, l2_regularization=5, max_features=.5, random_state=s) for s in range(5)]
        else: ms = [Ridge(alpha=50)]; a = np.nan_to_num(a, nan=.5)
        z = Z[i][Un[i]]; z = np.nan_to_num(z, nan=.5) if model != "trees" else z; p = np.mean([m.fit(a, b).predict(z) for m in ms], 0); sc[i, Un[i]] = p
        if i < n - 1: y = Y[i][Un[i]]; g = ~np.isnan(y); ic.append((CHECKS[i], np.corrcoef(pd.Series(p[g]).rank(), y[g])[0, 1]))
    W = [{} for _ in range(first)] + top(sc[first:], Un[first:], k=k); r = report(label, W, start=first); g = report(label, W, start=first, cost=False)["g"]; sp = spy_row(DAYS[BUY[first]])
    print(line(r, f"{verdict(r, sp, V6):9s} before costs {g:5.1%}; skill (rank correlation) {np.mean([c for _, c in ic]):+.3f}, positive in {np.mean([c > 0 for _, c in ic]):.0%} of checks"), flush=True)
    if model == "ridge": co = pd.Series(ms[0].coef_, names).sort_values(); print("      what it leaned on at the last fit: against", co.head(3).round(2).to_dict(), "for", co.tail(4)[::-1].round(2).to_dict())
    return r, sc
small, big = base_universe(), base_universe(2e9, 1e14); allc = base_universe(3e7, 1e14); sp = spy_row(DAYS[BUY[6]]); print("bought from", DAYS[BUY[6]].date()); print(HEAD); print(line(sp))
with np.errstate(all="ignore"):
    ok = (F["ebit0"] > 0) & (F["ni0"] > 0) & (F["ocf0"] > 0); e = small & ok; s3 = (pct(EY, e) + pct(F["roc0"], e) + pct(F["mom12"], e)) / 3
print(line(report("(S3 over the same dates)", [{}] * 6 + top(s3[6:], e[6:]), start=6))); print(line(report("(every small company over the same dates)", [{}] * 6 + equal(small)[6:], start=6))); print(line(report("(every company over $2bn, equal money)", [{}] * 6 + equal(big)[6:], start=6)))
for lab, U in (("$30m-2bn", small), ("over $2bn", big), ("all over $30m", allc)):
    for mod in ("trees", "ridge"): run_ml(f"S14 {mod}, {lab}, top 30", U, mod)
print("variants: 6")
