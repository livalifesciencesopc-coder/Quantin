"""Rule sweep: every combination of the settings below, each run as the basket from 31 Mar 2012 to 29 Dec 2023. 2024-26 not read. Mac only.
Picking the best of thousands overstates what to expect; the output shows the best by return AND which settings hold in both halves."""
import pickle, itertools, time, sys, numpy as np, pandas as pd
Z = pickle.load(open("/tmp/core_v6_arrays.pkl", "rb")); A, B, DATES, END, spv, TK = Z["A"], Z["B"], Z["DATES"], Z["END"], Z["spv"], Z["TK"]; n, N = A["ret"].shape
T = (pd.Timestamp(END) - pd.Timestamp(DATES[0])).days / 365.25; iM = 12; T1 = 6.0; T2 = T - 6.0
SP = dict(g=(spv[-1] / spv[0]) ** (1 / T) - 1, g1=(spv[iM] / spv[0]) ** (1 / T1) - 1, g2=(spv[-1] / spv[iM]) ** (1 / T2) - 1)
Rk = np.stack([A["r0"], A["r1"], A["r2"], A["r3"], A["r4"]]); present = B["present"]; ret = A["ret"]; capw = np.nan_to_num(np.where(np.isnan(A["cap"]), A["mcap"], A["cap"]))
def rocpass(thr, yrs, mode):
    X = Rk[:yrs]; full = ~np.isnan(X).any(0)
    with np.errstate(invalid="ignore"):
        if mode == "every year": return full & (X >= thr).all(0)
        if mode == "all but one": return ((X >= thr).sum(0) >= yrs - 1) & ~np.isnan(X[0])
        return full & (np.clip(X, -1, 1).mean(0) >= thr)
with np.errstate(invalid="ignore"):
    CASH = {True: (A["n3"] > 0) & (A["o3"] >= A["n3"]), False: np.ones((n, N), bool)}; DEBT = {3: A["netdebt"] <= 3 * A["ebit"], 5: A["netdebt"] <= 5 * A["ebit"], 0: np.ones((n, N), bool)}
    GROW = (A["sg"] > 0) & (A["ocf"] >= A["o1"]) & (A["ocf"] > 0); UNI = {u: (A["capr"] <= u) if u else ~np.isnan(A["capr"]) for u in (50, 100, 200, 0)}
HEAVY = {True: ~B["heavy"], False: np.ones((n, N), bool)}
def sim(good, inU, size, grace, gam, trace=False):
    member = np.zeros(N, bool); fails = np.zeros(N, np.int16); V = np.empty(n + 1); V[0] = 1.0; nh = 0; log = []
    for i in range(n):
        g = good[i]; failed = member & ~g
        if gam is not None: failed &= ~gam[i]
        fails = np.where(failed, fails + 1, 0); new = member & present[i] & (fails < grace); enter = g & inU[i] & present[i]
        if trace: log.append((set(np.flatnonzero(enter & ~member)), set(np.flatnonzero(member & ~new & ~enter))))
        member = new | enter; ww = np.where(member, capw[i], 0.0) if size else member.astype(float); s = ww.sum(); V[i + 1] = V[i] * (1 + ((ww * ret[i]).sum() / s if s > 0 else 0.0)); nh += member.sum()
        if trace: log[-1] = log[-1] + (ww / s if s > 0 else ww,)
    return (V, nh / n, log) if trace else (V[-1] ** (1 / T) - 1, V[iM] ** (1 / T1) - 1, (V[-1] / V[iM]) ** (1 / T2) - 1, float((V[1:] / V[:-1] - 1).min()), nh / n)
if __name__ == "__main__":
    part = int(sys.argv[1]); t0 = time.time(); rows = []; sq = np.sqrt(capw)
    def sim2(good, inU, wt, grace, gam):
        member = np.zeros(N, bool); fails = np.zeros(N, np.int16); V = np.empty(n + 1); V[0] = 1.0; nh = 0
        for i in range(n):
            failed = member & ~good[i]
            if gam is not None: failed &= ~gam[i]
            fails = np.where(failed, fails + 1, 0); member = (member & present[i] & (fails < grace)) | (good[i] & inU[i] & present[i])
            ww = np.where(member, capw[i] if wt == "size" else (sq[i] if wt == "root" else 1.0), 0.0); s = ww.sum(); V[i + 1] = V[i] * (1 + ((ww * ret[i]).sum() / s if s > 0 else 0.0)); nh += member.sum()
        return (V[-1] ** (1 / T) - 1, V[iM] ** (1 / T1) - 1, (V[-1] / V[iM]) ** (1 / T2) - 1, float((V[1:] / V[:-1] - 1).min()), nh / n)
    with np.errstate(invalid="ignore"):
        DEBT[2] = A["netdebt"] <= 2 * A["ebit"]
        for u in (150, 500): UNI[u] = A["capr"] <= u
    for thr, yrs, mode in itertools.product(((.10, .12, .15), (.20, .25, .30))[part], (2, 3, 4, 5), ("every year", "all but one", "average")):
        rp = rocpass(thr, yrs, mode)
        for cash, debt, heavy in itertools.product((True, False), (2, 3, 5, 0), (True, False)):
            good = B["base"] & rp & CASH[cash] & DEBT[debt] & HEAVY[heavy]; gam = GROW & DEBT[debt] & B["base"]
            for u, wt, grace, gamble in itertools.product((50, 100, 150, 200, 500, 0), ("size", "root", "equal"), (1, 2, 4, 99), (False, True)):
                rows.append((thr, yrs, mode, cash, debt, heavy, u, wt, grace, gamble) + sim2(good, UNI[u], wt, grace, gam if gamble else None))
    R = pd.DataFrame(rows, columns=["roc", "years", "strictness", "cash_rule", "debt_x", "excl_heavy", "largest", "weights", "sell_after", "gamble", "g", "g1", "g2", "worst", "holdings"])
    R.to_pickle(f"/tmp/core_v6_sweep_{part}.pkl"); print(part, len(R), "versions in", round(time.time() - t0), "s")
