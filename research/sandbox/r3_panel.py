"""Three-routes research, step 2: at each half-yearly check, what was public about every US domestic common stock
(accounts as first filed, split-corrected market value, price features). No future data. Mac only; output ~/q7/m/panel.pkl"""
import os, json, pickle, sys, numpy as np, pandas as pd, duckdb
OUT = os.path.expanduser("~/q7/m"); END = os.environ.get("R3_END", "2023-12-29"); TAG = "" if END == "2023-12-29" else "_" + END
shape = tuple(json.load(open(f"{OUT}/shape{TAG}.json"))); days = pd.DatetimeIndex(np.load(f"{OUT}/days{TAG}.npy")); tk = pd.read_pickle(f"{OUT}/tk{TAG}.pkl"); N = len(tk)
mm = lambda k: np.memmap(f"{OUT}/{k}{TAG}.f32", dtype="float32", mode="r", shape=shape)
adj, dv, raw = mm("adj"), mm("dv"), mm("raw")
CHECKS = [f"{y}-{md}" for y in range(2012, int(END[:4]) + 1) for md in ("03-31", "09-30") if f"{y}-{md}" < END]
con = duckdb.connect()
pan = con.execute("""SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, rev, debt, cash, equity, shares, bs_shares
  FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""").df()
pan["fy_end"] = pd.to_datetime(pan.fy_end); pan["decided"] = pd.to_datetime(pan.decided); pan = pan.sort_values(["cik", "fy_end"])
sp = pd.read_pickle(f"{OUT}/splits{TAG}.pkl"); sp = sp[(sp.value > 0) & (sp.value != 1)].merge(pd.DataFrame({"ticker": tk.ticker, "j": np.arange(N)}), on="ticker")
F = {}
def put(k, i, v):
    if k not in F: F[k] = np.full((len(CHECKS), N), np.nan, "float32")
    F[k][i] = v
cik = tk.cik
for i, D in enumerate(CHECKS):
    T = pd.Timestamp(D); e = int(np.searchsorted(days.values, T.to_datetime64(), side="right")) - 1
    A = np.asarray(adj[e - 252:e + 1]); V = np.asarray(dv[e - 252:e + 1]); R = np.asarray(raw[e - 5:e + 1])
    px = R[-1].copy()
    for b in range(1, 6): px = np.where(np.isnan(px), R[-1 - b], px)          # last trade within a week
    put("px", i, px)
    last = pd.DataFrame(A[-6:]).ffill().values[-1]; now = np.where(np.isnan(px), np.nan, last)
    with np.errstate(all="ignore"):
        put("mom12", i, A[-22] / A[0] - 1); put("mom6", i, now / A[-127] - 1); put("mom1", i, now / A[-22] - 1)
        put("hi52", i, now / np.nanmax(A, 0)); r = A[1:] / A[:-1] - 1; put("vol", i, np.nanstd(r, 0) * np.sqrt(252)); put("nd", i, (~np.isnan(A)).sum(0))
        put("adv", i, np.nanmedian(np.where(np.isnan(V[-63:]), 0, V[-63:]), 0)); dv12 = np.nansum(V, 0)
    # accounts public by D: the latest year and the four before it, each checked to be the right number of years earlier
    q = pan[pan.decided <= T]; g = q.groupby("cik"); n_from_end = g.cumcount(ascending=False); q = q[n_from_end < 5].assign(k=n_from_end[n_from_end < 5].values)
    P = {c: q.pivot(index="cik", columns="k", values=c) for c in ("fy_end", "decided", "ebit", "ni", "ocf", "rev", "debt", "cash", "equity", "shares", "bs_shares")}
    fy0 = P["fy_end"][0]; fresh = fy0 >= T - pd.Timedelta(days=456)
    def lag(c, k):
        s = P[c][k] if k in P[c] else pd.Series(np.nan, index=fy0.index)
        if k: s = s.where(((fy0 - P["fy_end"][k]).dt.days - 365.25 * k).abs() <= 70)
        return s.where(fresh)
    m = lambda s: cik.map(s).astype(float).values
    for c in ("ebit", "ni", "ocf", "rev"):
        for k in range(5): put(f"{c}{k}", i, m(lag(c, k)))
    for c in ("debt", "cash", "equity"): put(c, i, m(lag(c, 0)))
    for k in range(5):
        ic = lag("equity", k) + lag("debt", k).fillna(0) - lag("cash", k).fillna(0); eb = lag("ebit", k)
        put(f"roc{k}", i, m((eb / ic).where(ic > 0, np.where(eb > 0, 9.99, -9.99)).where(ic.notna() & eb.notna()).clip(-9.99, 9.99)))
    # market value: shares on the cover of the latest report, corrected for splits after it was filed, times the traded price
    sh, bs = m(lag("shares", 0)), m(lag("bs_shares", 0)); dec = pd.to_datetime(cik.map(P["decided"][0]))
    s = sp[sp.date <= T]; s = s[s.date.values > dec.values[s.j.values]]; fac = np.ones(N); np.multiply.at(fac, s.j.values, s.value.values)
    ok = np.isnan(bs) | ((sh / bs > .5) & (sh / bs < 2)); use = np.where(~np.isnan(sh) & ok, sh, np.nan)
    cap = px * use * fac; turn = dv12 / cap
    cap = np.where((turn > .03) & (turn < 60), cap, np.nan); put("mcap", i, cap); put("turn", i, turn)
    dec1 = pd.to_datetime(cik.map(P["decided"][1])) if 1 in P["decided"] else dec; s1 = sp[(sp.date <= T)]; keep = (s1.date.values > dec1.values[s1.j.values]) & (s1.date.values <= dec.values[s1.j.values])
    f1 = np.ones(N); np.multiply.at(f1, s1.j.values[keep], s1.value.values[keep]); put("dsh", i, sh / (m(lag("shares", 1)) * f1) - 1)
    print(D, "priced", int((~np.isnan(px)).sum()), "with accounts", int((~np.isnan(F["ebit0"][i]) & ~np.isnan(px)).sum()), "with market value", int((~np.isnan(cap)).sum()), flush=True)
ind = tk.industry.fillna(""); sec = tk.sector.fillna("")
from quantin.core import CAPITAL
S = dict(fin=(tk.sic.between(6000, 6799)).values | sec.isin(["Financial Services", "Real Estate"]).values, bio=ind.str.contains("Biotech").values, heavy=sec.isin(["Utilities", "Energy"]).values | ind.isin(CAPITAL).values,
         china=tk["loc"].fillna("").str.contains("China|Hong Kong|Taiwan|Malaysia|Singapore").values)
pickle.dump(dict(F=F, S=S, CHECKS=CHECKS, END=END), open(f"{OUT}/panel{TAG}.pkl", "wb"), protocol=4); print("saved")
