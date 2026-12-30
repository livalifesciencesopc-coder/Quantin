"""Three-routes research library: simulate portfolios on the full US matrix with delisting losses and size-based trading costs."""
import os, json, pickle, csv, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
OUT = os.path.expanduser("~/q7/m"); END = os.environ.get("R3_END", "2023-12-29"); TAG = "" if END == "2023-12-29" else "_" + END
shape = tuple(json.load(open(f"{OUT}/shape{TAG}.json"))); DAYS = pd.DatetimeIndex(np.load(f"{OUT}/days{TAG}.npy")); tk = pd.read_pickle(f"{OUT}/tk{TAG}.pkl")
N = len(tk); TK = tk.ticker.values; IX = {t: j for j, t in enumerate(TK)}
mm = lambda k: np.memmap(f"{OUT}/{k}{TAG}.f32", dtype="float32", mode="r", shape=shape)
ADJ, DV, RAW = mm("adj"), mm("dv"), mm("raw")
_p = pickle.load(open(f"{OUT}/panel{TAG}.pkl", "rb")); F, CHECKS = _p["F"], _p["CHECKS"]; n = len(CHECKS)
S = {k: pd.Series(v).astype(object).eq(True).to_numpy(dtype=bool) for k, v in _p["S"].items()}      # missing counts as False
LAST = np.searchsorted(DAYS.values, pd.to_datetime(tk.l).values, side="right") - 1        # index of the last traded day
EXIT = np.load(f"{OUT}/exit{TAG}.npy"); HAIR = np.where(EXIT == 1, 0.0, np.where(EXIT == 2, 0.70, 1.0))   # what is left after the last price
E = np.array([np.searchsorted(DAYS.values, np.datetime64(D), side="right") - 1 for D in CHECKS])       # check day
BUY = E + 1                                                                              # trade at the next day's close
SPLIT = pd.Timestamp("2019-12-31")
rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]
SPY = pd.Series({pd.Timestamp(r[0][:10]): float(r[1]) for r in rows}).sort_index().reindex(DAYS).ffill()

def side_cost(adv):
    adv = np.nan_to_num(adv, nan=0.0)
    return np.select([adv < 2.5e5, adv < 1e6, adv < 5e6, adv < 25e6, adv < 100e6], [.015, .008, .004, .002, .001], .0005)

def rel_path(sel, a, z):
    """Value of $1 in each selected stock from day a to day z (rows), with losses on delisting. Not trading on day a: last price in the week before."""
    lo = max(a - 5, 0); X = np.asarray(ADJ[lo:z + 1][:, sel], dtype="float64")
    X = pd.DataFrame(X).ffill().values; base = X[a - lo]; R = X[a - lo:] / base
    for c, j in enumerate(sel):
        if a <= LAST[j] < z and HAIR[j] < 1: R[LAST[j] - a + 1:, c] *= HAIR[j]
    return R, ~np.isnan(base)

def simulate(W, cost=True, start=0, stop=None, checks_buy=None, adv=None):
    """W: list of {j: weight} (one per check; weights sum to <= 1). Returns daily value series, turnover a year, cost a year, contributions."""
    B = BUY if checks_buy is None else checks_buy; adv = F["adv"] if adv is None else adv; m = len(W); stop = len(DAYS) - 1 if stop is None else stop
    v = 1.0; out = [np.array([1.0])]; idx0 = B[start]; prev = {}; turn = cst = 0.0; contrib = {}
    for i in range(start, m):
        a, z = B[i], (B[i + 1] if i + 1 < m else stop); w = W[i]
        sel = np.array(sorted(w), dtype=int)
        if len(sel):
            R, ok = rel_path(sel, a, z)
            sel, R = sel[ok], R[:, ok]; ww = np.array([w[j] for j in sel])
        else: R = np.ones((z - a + 1, 0)); ww = np.zeros(0)
        now = dict(zip(sel.tolist(), ww.tolist())); keys = set(prev) | set(now); d = {j: abs(now.get(j, 0) - prev.get(j, 0)) for j in keys}
        t = sum(d.values()); c = sum(x * side_cost(adv[i, j]) for j, x in d.items()) if cost else 0.0; turn += t / 2; cst += c; v0 = v; v *= 1 - c
        path = R @ ww + (1 - ww.sum()); out.append(v * path[1:])
        for j, x, r in zip(sel, ww, R[-1]): contrib[j] = contrib.get(j, 0) + x * (r - 1)
        prev = {j: x * r / path[-1] for j, x, r in zip(sel.tolist(), ww, R[-1])}; v *= path[-1]
    s = pd.Series(np.concatenate(out), index=DAYS[idx0:stop + 1]); yrs = (s.index[-1] - s.index[0]).days / 365.25
    return s, turn / yrs, cst / yrs, contrib

def stats(s):
    r = s.pct_change().dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1, r.mean() / r.std() * np.sqrt(252), float((s / s.cummax() - 1).min())

def report(label, W, split=SPLIT, start=0, **kw):
    s, turn, c, contrib = simulate(W, start=start, **kw); g, sh, dd = stats(s); g1, s1, _ = stats(s[:split]); g2, s2, _ = stats(s[split:])
    gross = g + c; top = sorted(contrib.values(), reverse=True); tot = sum(contrib.values())
    r = dict(label=label, g=g, g1=g1, g2=g2, sh1=s1, sh2=s2, dd=dd, turn=turn, cost=c, hold=np.mean([len(w) for w in W[start:]]), s=s, contrib=contrib, top5=sum(top[:5]) / tot if tot > 0 else np.nan)
    return r
HEAD = f"{'variant':52s} {'all':>6s} | {'train':>6s} {'valid':>6s} | {'Sh1':>5s} {'Sh2':>5s} | {'fall':>6s} | {'names':>5s} {'turn':>5s} {'cost':>5s} | best5"
def line(r, v=None):
    return (f"{r['label'][:52]:52s} {r['g']:6.1%} | {r['g1']:6.1%} {r['g2']:6.1%} | {r['sh1']:5.2f} {r['sh2']:5.2f} | {r['dd']:6.1%} | {r['hold']:5.0f} {r['turn']:5.0%} {r['cost']:5.1%} | {r['top5']:4.0%}" + (f" | {v}" if v else ""))
def spy_row(a, b=None, split=SPLIT):
    s = SPY[a:b] if b is not None else SPY[a:]; g, sh, dd = stats(s); g1, s1, _ = stats(s[:split]); g2, s2, _ = stats(s[split:])
    return dict(label="S&P 500", g=g, g1=g1, g2=g2, sh1=s1, sh2=s2, dd=dd, turn=0, cost=0, hold=500, top5=np.nan, s=s)
def verdict(r, *refs):
    gro = all(r[k] > max(b[k] for b in refs) + 1e-4 for k in ("g1", "g2")); shp = all(r[k] > max(b[k] for b in refs) + 1e-3 for k in ("sh1", "sh2"))
    return "VALIDATED" if gro and shp else ("TRADE-OFF" if gro or shp else "NO EDGE")

# ---- building blocks for selection
def base_universe(lo=3e7, hi=2e9, minadv=1e5, minpx=1.0, bio=False, heavy=True, fin=False):
    U = (F["mcap"] >= lo) & (F["mcap"] < hi) & (F["px"] >= minpx) & (F["adv"] >= minadv) & (F["nd"] >= 200)
    if not fin: U &= ~S["fin"][None]
    if not bio: U &= ~S["bio"][None]
    if not heavy: U &= ~S["heavy"][None]
    ok = np.zeros_like(U)                                        # must trade the next day to be bought
    for i in range(n): ok[i] = ~np.isnan(np.asarray(ADJ[BUY[i]]))
    return U & ok
def pct(X, U):
    """Percentile rank (0-1, high = best) of X among U at each check."""
    return pd.DataFrame(np.where(U, X, np.nan)).rank(axis=1, pct=True).values
def top(score, U, k=30, buffer=2):
    """k names, equal money. A name already held stays while it is still in the best buffer*k."""
    W, held = [], []
    for i in range(len(score)):
        sc = np.where(U[i], score[i], np.nan); o = np.argsort(-np.nan_to_num(sc, nan=-1e9)); o = o[~np.isnan(sc[o])]
        rank = {j: r for r, j in enumerate(o)}; keep = [j for j in held if rank.get(j, 1e9) < buffer * k]; keep = sorted(keep, key=rank.get)[:k]
        held = keep + [j for j in o if j not in set(keep)][:k - len(keep)]; W.append({int(j): 1 / k for j in held})
    return W
def equal(U, cap=.1):
    return [({int(j): min(1 / len(o), cap) for j in o} if len(o := np.flatnonzero(U[i])) else {}) for i in range(len(U))]
def sized(U):
    W = []
    for i in range(len(U)):
        o = np.flatnonzero(U[i]); w = F["mcap"][i, o]; W.append(dict(zip(o.tolist(), (w / w.sum()).tolist())))
    return W
with np.errstate(all="ignore"):
    EV = F["mcap"] + np.nan_to_num(F["debt"]) - np.nan_to_num(F["cash"]); EB3 = np.nanmean(np.stack([F["ebit0"], F["ebit1"], F["ebit2"]]), 0)
    EY = np.where(EV > 0, F["ebit0"] / EV, np.where(F["ebit0"] > 0, 1.0, -1.0)); EY3 = np.where(EV > 0, EB3 / EV, np.where(EB3 > 0, 1.0, -1.0))
    NETDEBT = np.nan_to_num(F["debt"]) - np.nan_to_num(F["cash"]); G1 = F["rev0"] / F["rev1"] - 1; G2 = F["rev1"] / F["rev2"] - 1; G3 = (F["rev0"] / F["rev3"]) ** (1 / 3) - 1
    EB = np.stack([F[f"ebit{k}"] for k in range(5)]); RO = np.stack([F[f"roc{k}"] for k in range(5)]); YRS = (~np.isnan(RO)).sum(0)
    OCF3 = F["ocf0"] + F["ocf1"] + F["ocf2"]; NI3 = F["ni0"] + F["ni1"] + F["ni2"]
