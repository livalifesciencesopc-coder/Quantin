"""Route 1, tests S11-S13: buying after events, on prices back to 1998. Train to 2011, validate 2012-2023. 2024-26 not read.
Small = $100k to $5m traded a day (market values are not known before 2012). Weekly calendar-time portfolios, equal money in every open position,
cost charged on each entry and exit by how much the stock trades."""
import sys; sys.path.insert(0, "research/sandbox")
from r3_lib import *
import duckdb
f = f"{OUT}/adv21.npy"
if not os.path.exists(f):
    G = np.arange(62, len(DAYS), 21); Q = np.full((len(G), N), np.nan, "float32")
    for a, e in enumerate(G): V = np.asarray(DV[e - 62:e + 1]); Q[a] = np.nanmedian(np.where(np.isnan(V), 0, V), 0)
    np.save(f, Q); np.save(f"{OUT}/adv21_i.npy", G)
G, Q = np.load(f"{OUT}/adv21_i.npy"), np.load(f)
adv_at = lambda e, j: np.where(e >= G[0], Q[np.clip(np.searchsorted(G, e, side="right") - 1, 0, len(G) - 1), j], np.nan)
con = duckdb.connect(); M = pd.DataFrame({"cik": tk.cik.astype("float").values, "j": np.arange(N), "f": pd.to_datetime(tk.f), "l": pd.to_datetime(tk.l)}).dropna(subset=["cik"]); M["cik"] = M.cik.astype("int64"); con.register("M", M)
fin = S["fin"]; bio = S["bio"]
def filings(cond, a="1998-01-01"):
    d = con.execute(f"""SELECT M.j, f.filed FROM 'data/filings.parquet' f JOIN M ON M.cik = f.cik WHERE {cond} AND f.filed >= DATE '{a}' AND f.filed <= DATE '{END}'
      AND f.filed >= M.f AND f.filed <= M.l""").df()
    return d.j.values.astype(int), np.searchsorted(DAYS.values, pd.to_datetime(d.filed).values, side="left")       # first trading day on or after the filing
def row_price(e, j):
    """Adjusted close of stock j on day e (vectorised by day); if it did not trade, the last price in the 5 days before."""
    out = np.full(len(e), np.nan); o = np.argsort(e, kind="stable")
    for d in np.unique(e):
        if d < 0 or d >= len(DAYS): continue
        a, b = np.searchsorted(e[o], d, "left"), np.searchsorted(e[o], d, "right"); k = o[a:b]; x = np.array(ADJ[d][j[k]], "float64")
        for back in range(1, 6):
            miss = np.isnan(x)
            if not miss.any() or d - back < 0: break
            x[miss] = ADJ[d - back][j[k][miss]]
        out[k] = x
    return out
SPV = SPY.values
def trade(name, e_in, j, hold, small=True, minpx=2.0, split="2011-12-31", first="1998-06-01", fresh=False):
    """e_in = day bought (at the close). Prints the average trade and the calendar-time portfolio."""
    adv = adv_at(e_in, j) if not fresh else np.array([np.nanmedian(np.append(np.asarray(DV[max(e - 20, 0):e, q]), np.nan)) if e < len(DAYS) else np.nan for e, q in zip(e_in, j)])   # fresh: a new listing has no 3-month history, use the days it traded
    ok = (adv >= 1e5) & (e_in + 1 < len(DAYS)) & (e_in >= np.searchsorted(DAYS.values, np.datetime64(first)))
    if small: ok &= adv <= 5e6
    e_in, j, adv = e_in[ok], j[ok], adv[ok]; key = pd.DataFrame({"e": e_in, "j": j}).drop_duplicates(); k = key.index.values; e_in, j, adv = e_in[k], j[k], adv[k]
    o = np.lexsort((e_in, j)); e_in, j, adv = e_in[o], j[o], adv[o]; keep = np.ones(len(j), bool); lastj, laste = -1, -10**9   # one open position per stock
    for x in range(len(j)):
        if j[x] == lastj and e_in[x] < laste + hold: keep[x] = False
        else: lastj, laste = j[x], e_in[x]
    e_in, j, adv = e_in[keep], j[keep], adv[keep]
    px_ok = np.array([RAW[e][q] for e, q in zip(e_in, j)]) >= minpx; e_in, j, adv = e_in[px_ok], j[px_ok], adv[px_ok]
    p0 = row_price(e_in, j); out_d = np.minimum(e_in + hold, len(DAYS) - 1); full = e_in + hold < len(DAYS); dead = LAST[j] < out_d
    p1 = row_price(np.where(dead, LAST[j], out_d), j) * np.where(dead, HAIR[j], 1.0); r = p1 / p0 - 1; m = SPV[out_d] / SPV[e_in] - 1; c = 2 * side_cost(adv)
    g = ~np.isnan(r); rel = np.clip(r, -1, 10) - m; tr = DAYS[np.minimum(e_in, len(DAYS) - 1)] <= pd.Timestamp(split)
    for lab, q in (("train", g & full & tr), ("valid", g & full & ~tr)):
        x = rel[q]; print(f"   {name} {lab}: {q.sum():6d} trades, average vs S&P {x.mean():+6.1%} before costs, {np.mean(x - c[q]):+6.1%} after; median {np.median(x):+6.1%}; beat S&P {np.mean(x > 0):.0%}; total losses {np.mean(r[q] < -.9):.1%}")
    # calendar time, weekly steps
    st = np.arange(np.searchsorted(DAYS.values, np.datetime64(first)), len(DAYS) - 1, 5); v = [1.0]; act = []
    for a, z in zip(st[:-1], st[1:]):
        on = (e_in <= a) & (out_d > a) & (LAST[j] >= a); q = np.flatnonzero(on)
        if len(q) < 5: v.append(v[-1] * SPV[z] / SPV[a]); act.append(0); continue
        A0 = np.asarray(ADJ[max(a - 5, 0):a + 1], "float64")[:, j[q]]; A1 = np.asarray(ADJ[z - 4:z + 1], "float64")[:, j[q]]
        b0 = pd.DataFrame(A0).ffill().values[-1]; b1 = pd.DataFrame(np.vstack([b0, A1])).ffill().values[-1]; d = (LAST[j[q]] < z); b1 = np.where(d, b1 * HAIR[j[q]], b1)
        ret = np.nan_to_num(b1 / b0 - 1); w = 1 / max(len(q), 20); ent = (e_in[q] > a - 5); ext = (out_d[q] <= z) | d
        v.append(v[-1] * (1 + w * ret.sum() + (1 - w * len(q)) * (SPV[z] / SPV[a] - 1) - w * (side_cost(adv[q]) * (ent.astype(float) + ext)).sum())); act.append(len(q))
    s = pd.Series(v, index=DAYS[st]); sp = pd.Series(SPV[st], index=DAYS[st]); f = lambda x: ((x.iloc[-1] / x.iloc[0]) ** (365.25 / (x.index[-1] - x.index[0]).days) - 1, (x.pct_change().mean() / x.pct_change().std() * np.sqrt(252 / 5)), (x / x.cummax() - 1).min())
    r1, r2, p1_, p2_ = f(s[:split]), f(s[split:]), f(sp[:split]), f(sp[split:])
    gro = r1[0] > p1_[0] and r2[0] > p2_[0]; shp = r1[1] > p1_[1] and r2[1] > p2_[1]
    print(f"   {name}, as a portfolio after costs: train {r1[0]:6.1%} (S&P {p1_[0]:5.1%}) Sharpe {r1[1]:.2f} ({p1_[1]:.2f}); valid {r2[0]:6.1%} ({p2_[0]:5.1%}) Sharpe {r2[1]:.2f} ({p2_[1]:.2f}); worst fall {f(s)[2]:.0%}; average open {np.mean(act):.0f}  -> {'VALIDATED vs S&P' if gro and shp else 'TRADE-OFF vs S&P' if gro or shp else 'NO EDGE'}", flush=True)
    return s
if __name__ == "__main__":
    which = sys.argv[1]
    if which == "s11":
        j, e = filings("f.form='8-K' AND f.items LIKE '%2.02%'", "2004-08-23"); ok = ~fin[j] & (e >= 2) & (e + 2 < len(DAYS)); j, e = j[ok], e[ok]
        rx = row_price(e + 1, j) / row_price(e - 1, j) - 1 - (SPV[e + 1] / SPV[e - 1] - 1); print("earnings releases:", len(j))
        for lab, q in (("S11 reaction +8% or more", rx >= .08), ("S11 every release (contrast)", ~np.isnan(rx)), ("S11 reaction -8% or worse (contrast)", rx <= -.08)): trade(lab, e[q] + 2, j[q], 60, split="2013-12-31", first="2004-09-15")
    if which == "s12":
        j, e = filings("f.form IN ('SC 13D','SCHEDULE 13D')"); ok = ~fin[j]; trade("S12 13D stake disclosed, small", e[ok] + 1, j[ok], 252); trade("S12 the same, no size limit", e[ok] + 1, j[ok], 252, small=False)
    if which == "s13":
        x = pd.read_pickle(f"{OUT}/spun{TAG}.pkl"); x = x[x.ticker.isin(IX)]; j = np.array([IX[t] for t in x.ticker]); e = np.searchsorted(DAYS.values, x.date.values, side="left"); print("spin-offs of US common stocks:", len(j))
        trade("S13 spin-offs, any size", e + 21, j, 504, small=False, fresh=True); trade("S13 spin-offs, small only", e + 21, j, 504, fresh=True); trade("S13 bought after 6 months instead", e + 126, j, 504, small=False)
