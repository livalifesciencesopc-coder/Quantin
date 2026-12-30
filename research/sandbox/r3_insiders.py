"""S15: buying after insiders buy. Pre-registered in guesses_route1_insiders.md. 2006-2023 only. Needs data/insiders/*.csv.gz (scripts/fetch_insiders.py)."""
import sys; sys.path.insert(0, "research/sandbox")
from r3_events import *
import gzip
parts = []; missing = []
for y in range(2006, 2024):
    for k in range(1, 5):
        p = f"data/insiders/{y}q{k}.csv.gz"
        if not os.path.exists(p): missing.append(f"{y}q{k}"); continue
        d = pd.read_csv(p, dtype=str); parts.append(d[d.code.str.strip().str.upper() == "P"])
print("quarters missing:", missing or "none"); d = pd.concat(parts, ignore_index=True)
d["filed"] = pd.to_datetime(d.filed, errors="coerce", format="mixed"); d["shares"] = pd.to_numeric(d.shares, errors="coerce"); d["price"] = pd.to_numeric(d.price, errors="coerce"); d["cik"] = pd.to_numeric(d.issuer_cik, errors="coerce")
n0 = len(d); d = d.dropna(subset=["filed", "shares", "price", "cik"]); d = d[(d.price > 0) & (d.price < 1e5) & (d.shares > 0) & (d.filed <= END)]; d["cik"] = d.cik.astype("int64"); rel = d.relationship.fillna("").str.upper(); d = d[rel.str.contains("OFFICER|DIRECTOR")]
d = d.merge(M, on="cik"); d = d[(d.filed >= d.f) & (d.filed <= d.l) & ~fin[d.j.values]]; d["e"] = np.searchsorted(DAYS.values, d.filed.values, side="left"); d = d[d.e < len(DAYS) - 2]
raw = np.array([RAW[min(e, len(DAYS) - 1)][j] for e, j in zip(d.e.values, d.j.values)], "float64"); ok = (d.price.values > raw / 3) & (d.price.values < raw * 3); d = d[ok]; d["value"] = d.shares * d.price; d = d[d.value < 1e9]      # a price far from the market is a private deal or a typing error
print(f"open-market purchases by officers and directors: {len(d):,} of {n0:,} purchase lines, {d.j.nunique():,} companies, {d.filed.min().date()} to {d.filed.max().date()}")
g = d.groupby(["j", "e", "owner_cik"]).agg(value=("value", "sum"), title=("title", "first"), filed=("filed", "first")).reset_index().sort_values(["j", "filed"])
def cluster(k, money, days=30):
    out = []
    for j, x in g.groupby("j"):
        t, o, v, e = x.filed.values, x.owner_cik.values, x.value.values, x.e.values; a = 0
        for b in range(len(t)):
            while (t[b] - t[a]) > np.timedelta64(days, "D"): a += 1
            if b - a + 1 >= k and len(set(o[a:b + 1])) >= k and v[a:b + 1].sum() >= money: out.append((j, e[b]))
    out = np.array(sorted(set(out))); return out[:, 0], out[:, 1]
SPL_, F0 = "2013-12-31", "2006-03-01"
def small_index():
    st = np.arange(np.searchsorted(DAYS.values, np.datetime64(F0)), len(DAYS) - 1, 5); v = [1.0]
    for a, z in zip(st[:-1], st[1:]):
        adv = adv_at(np.full(N, a), np.arange(N)); q = np.flatnonzero((adv >= 1e5) & (adv <= 5e6) & (np.nan_to_num(RAW[a]) >= 2) & (LAST >= a) & ~fin); b0 = np.asarray(ADJ[a], "float64")[q]; b1 = pd.DataFrame(np.vstack([b0, np.asarray(ADJ[z - 4:z + 1], "float64")[:, q]])).ffill().values[-1]; dead = LAST[q] < z; b1 = np.where(dead, b1 * HAIR[q], b1); v.append(v[-1] * (1 + np.nanmean(b1 / b0 - 1)))
    return pd.Series(v, index=DAYS[st])
s0 = small_index(); gr = lambda x: (x.iloc[-1] / x.iloc[0]) ** (365.25 / (x.index[-1] - x.index[0]).days) - 1; print(f"every small company, equal money, re-set weekly, before costs: {gr(s0[:SPL_]):.1%} to 2013, {gr(s0[SPL_:]):.1%} after"); res = {}
j, e = cluster(3, 1e5); res["a"] = trade("S15a 3+ insiders in 30 days, small", e + 1, j, 252, split=SPL_, first=F0); trade("S15b the same, any size", e + 1, j, 252, small=False, split=SPL_, first=F0)
top = g[g.title.fillna("").str.upper().str.contains(r"CEO|CFO|CHIEF EXEC|CHIEF FINANC|PRINCIPAL EXEC|PRINCIPAL FINANC") & (g.value >= 2.5e5)]; trade("S15c chief executive or finance chief buys $250k+, small", top.e.values + 1, top.j.values, 252, split=SPL_, first=F0)
trade("S15d any one insider buys (contrast)", g.e.values + 1, g.j.values, 252, split=SPL_, first=F0)
r = res["a"] / s0.reindex(res["a"].index); print(f"S15a against every small company: {gr(r[:SPL_]):+.1%} a year to 2013, {gr(r[SPL_:]):+.1%} after")
