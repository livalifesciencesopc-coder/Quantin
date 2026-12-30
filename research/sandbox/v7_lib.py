"""v7 research library: simulate a rule variant on the shared arrays and score it. Training 2012-2019, validation 2020-2023."""
import os, pickle, numpy as np, pandas as pd
END = os.environ.get("V7_END", "2023-12-29")
Z = pickle.load(open(os.path.expanduser(f"~/q7/base_{END}.pkl"), "rb"))
TK, DATES, A, B, P, SPY, NAMES = Z["TK"], Z["DATES"], Z["A"], Z["B"], Z["P"], Z["spy"], Z["names"]
n, N = A["ret"].shape; IX = {t: j for j, t in enumerate(TK)}
COLS = np.array([IX[t] for t in P.columns]); PV = P.values.astype(float); DAYS = P.index
day = lambda d: DAYS[DAYS <= pd.Timestamp(d)][-1]
BOUND = [DAYS.get_loc(day(d)) for d in DATES + [END]]
SPLIT = "2019-12-31"; COST = 0.0005           # 5 basis points a side
CAPW = np.nan_to_num(np.where(np.isnan(A["cap"]), A["mcap"], A["cap"]))
Rk = np.stack([A["r0"], A["r1"], A["r2"], A["r3"], A["r4"]])
with np.errstate(invalid="ignore"):
    ROC = ~np.isnan(Rk).any(0) & (Rk >= 0.30).all(0)
    CASH = (A["n3"] > 0) & (A["o3"] >= A["n3"]); DEBT = A["netdebt"] <= 2 * A["ebit"]
    GOOD = B["base"] & ROC & CASH & DEBT & ~B["heavy"]
    GAMBLE = (A["sg"] > 0) & (A["ocf"] >= A["o1"]) & (A["ocf"] > 0) & DEBT & B["base"]
    U100 = A["capr"] <= 100
def uni(k):
    with np.errstate(invalid="ignore"): return A["capr"] <= k

def members(good=GOOD, inU=U100, grace=4, gam=GAMBLE):
    """Boolean membership (n x N) under the buy/hold/sell mechanics of v6."""
    member = np.zeros(N, bool); fails = np.zeros(N, np.int16); M = np.zeros((n, N), bool)
    for i in range(n):
        failed = member & ~good[i]
        if gam is not None: failed &= ~gam[i]
        fails = np.where(failed, fails + 1, 0)
        member = (member & B["present"][i] & (fails < grace)) | (good[i] & inU[i] & B["present"][i]); M[i] = member
    return M

def weights(M, score=None, cap=None, top5cap=None):
    """Size weights (times an optional score), with an optional cap per holding."""
    W = np.where(M, CAPW, 0.0) * (1.0 if score is None else np.nan_to_num(score, nan=1.0))
    W = W / np.maximum(W.sum(1, keepdims=True), 1e-12)
    if cap:
        for i in range(n):
            w = W[i].copy()
            for _ in range(50):
                over = w > cap + 1e-12
                if not over.any(): break
                free = (w > 0) & ~over & (w < cap); ex = (w[over] - cap).sum(); w[over] = cap
                if free.sum() == 0: break
                w[free] += ex * w[free] / w[free].sum()
            W[i] = w
    if top5cap:
        for i in range(n):
            w = W[i]; o = np.argsort(-w)[:5]; s = w[o].sum()
            if s > top5cap:
                rest = np.setdiff1d(np.flatnonzero(w > 0), o); w[o] *= top5cap / s
                if len(rest): w[rest] *= (1 - top5cap) / w[rest].sum()
    return W

def value(W):
    """Daily value of $1, buy-and-hold between checks, trading cost charged at each check. Cash (unheld weight) earns nothing."""
    V = np.ones(len(DAYS)); v = 1.0; prev = np.zeros(N); turn = []
    for i in range(n):
        a, z = BOUND[i], BOUND[i + 1]; w = W[i]
        t = np.abs(w - prev).sum(); turn.append(t / 2); v *= 1 - COST * t
        wc = w[COLS]; base = PV[a]; rel = PV[a:z + 1] / base; rel = np.where(np.isnan(rel), 1.0, rel)
        path = rel @ wc + (1 - wc.sum()); V[a:z + 1] = v * path
        drift = np.zeros(N); drift[COLS] = wc * rel[-1]; prev = drift / path[-1]; v *= path[-1]
    return pd.Series(V[BOUND[0]:], index=DAYS[BOUND[0]:]), float(np.mean(turn[1:]) * 2)

def stats(s):
    r = s.pct_change().dropna(); yrs = (s.index[-1] - s.index[0]).days / 365.25
    return dict(g=(s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1, sh=r.mean() / r.std() * np.sqrt(252), dd=float((s / s.cummax() - 1).min()))

def score(W, label=""):
    s, turn = value(W); a, b = s[:SPLIT], s[SPLIT:]
    f, x, y = stats(s), stats(a), stats(b)
    wk = s.resample("W").last(); dep = float((s.iloc[-1] / wk).sum() * 19231)
    hold = (W > 0).sum(1).mean(); top5 = np.sort(W, 1)[:, -5:].sum(1).mean()
    return dict(label=label, g=f["g"], g1=x["g"], g2=y["g"], sh1=x["sh"], sh2=y["sh"], dd=f["dd"], turn=turn, hold=hold, top5=top5, dep=dep, s=s)

SP = None
def bench():
    global SP
    if SP is None:
        s = SPY[DAYS[BOUND[0]]:]; a, b = s[:SPLIT], s[SPLIT:]; f, x, y = stats(s), stats(a), stats(b)
        wk = s.resample("W").last()
        SP = dict(label="S&P 500", g=f["g"], g1=x["g"], g2=y["g"], sh1=x["sh"], sh2=y["sh"], dd=f["dd"], turn=0, hold=500, top5=np.nan, dep=float((s.iloc[-1] / wk).sum() * 19231), s=s)
    return SP
V6 = None
def v6():
    global V6
    if V6 is None: V6 = score(weights(members()), "v6 (frozen)")
    return V6
def verdict(r):
    sp, b = bench(), v6()
    gro = all(r[k] > max(sp[k], b[k]) + 1e-4 for k in ("g1", "g2")); shp = all(r[k] > max(sp[k], b[k]) + 1e-3 for k in ("sh1", "sh2"))
    return "VALIDATED" if gro and shp else ("TRADE-OFF" if gro or shp else "NO EDGE")
def line(r, v=True):
    return (f"{r['label'][:46]:46s} {r['g']:6.1%} | {r['g1']:6.1%} {r['g2']:6.1%} | {r['sh1']:5.2f} {r['sh2']:5.2f} | {r['dd']:6.1%} | "
            f"{r['hold']:5.1f} {r['top5']:5.0%} {r['turn']:5.0%} | ${r['dep']/1e6:5.1f}m" + (f" | {verdict(r)}" if v else ""))
HEAD = f"{'variant':46s} {'all':>6s} | {'12-19':>6s} {'20-23':>6s} | {'Sh1':>5s} {'Sh2':>5s} | {'fall':>6s} | {'hold':>5s} {'top5':>5s} {'turn':>5s} | deposits"
