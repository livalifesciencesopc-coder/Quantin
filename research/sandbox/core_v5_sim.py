"""Core v5: the size-weighted basket after the three fixes, 2012-2023, with weekly deposits. Mac only."""
import csv
exec(open("research/sandbox/core_v5_base.py").read())
W, log = core_weights(); s = summ(path(W)); L = pd.DataFrame(log, columns=["d", "t", "what"])
print(f"S&P 500: {SP['g']:.1%} a year ({SP['g1']:.1%} | {SP['g2']:.1%}), worst half-year {SP['worst']:.1%}, $1 -> ${s1 / s0:.2f}")
print(f"Core v5 (fixed): {s['g']:.1%} a year ({s['g1']:.1%} | {s['g2']:.1%}), worst half-year {s['worst']:.1%}, $1 -> ${s['fin']:.2f} | before the fixes: 16.1% (13.9% | 18.4%), worst -24.9%, $5.77")
print(f"holdings: average {np.mean([len(w) for w in W.values()]):.0f}, at the last check {len(W[DATES[-1]])}; ever held {L[L.what == 'bought'].t.nunique()}; sales {int((L.what == 'sold').sum())}")
n_good = {D[:7]: (int(G[D].GOOD.sum()), int((G[D].GOOD & (G[D].capr <= 100)).sum())) for D in ("2012-03-31", "2016-03-31", "2020-03-31", "2023-09-30")}; print("passing the screen (all / among the 100 largest):", n_good)
newpass = {D[:7]: sorted(G[D].index[(G[D].GOOD & (G[D].capr <= 100) & (~G[D].lowdebt_old | (G[D].roc >= 9))).fillna(False)]) for D in ("2014-03-31", "2018-03-31", "2023-09-30")}; print("in the top-100 list only because of the fixes:", newpass)
for t in ("NVDA", "MSFT", "AMZN", "AAPL", "GOOGL", "META", "LLY", "NFLX", "TSLA", "AVGO", "V", "COST"):
    x = L[L.t == t]; print(f"  {t:6s} " + (", ".join(f"{a.what} {a.d}" for a in x.itertuples()) or "never held"))
print("weights at the last check:", ", ".join(f"{t} {v:.0%}" for t, v in W[DATES[-1]].sort_values(ascending=False).head(14).items()))
tick = sorted({t for w in W.values() for t in w.index}); px = duckdb.connect().execute("SELECT ticker, date, closeadj FROM 'data/sharadar/stocks.parquet' WHERE date >= DATE '2012-03-01' AND date <= DATE '2023-12-29' AND closeadj > 0 AND ticker IN (" + ",".join("'" + t + "'" for t in tick) + ")").df()
A = px.pivot(index="date", columns="ticker", values="closeadj"); A.index = pd.to_datetime(A.index); A = A.sort_index().ffill(); days = A.index[A.index >= A.index[A.index <= "2012-03-31"][-1]]; unit = pd.Series(index=days, dtype=float); unit.iloc[0] = 1.0
for i, D in enumerate(DATES):
    a = A.index[A.index <= D][-1]; z = A.index[A.index <= bounds[i + 1]][-1]; w = W[D]; seg = A.loc[(A.index > a) & (A.index <= z), w.index]; unit[seg.index] = unit[a] * (seg / A.loc[a, w.index]).fillna(1.0).mul(w, axis=1).sum(axis=1)
rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]; spx = pd.Series({pd.Timestamp(r[0][:10]): float(r[1]) for r in rows}).reindex(days).ffill(); spx = spx / spx.iloc[0]
def irr(flows):
    lo, hi = -.5, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2; v = sum(x / (1 + mid) ** t for t, x in flows); lo, hi = (mid, hi) if v > 0 else (lo, mid)
    return mid
ser = pd.Series(days, index=days); wk = list(ser.groupby([days.isocalendar().year.values, days.isocalendar().week.values]).last().sort_values()); amt = 1e6 / 52; Ty = lambda d: (d - days[0]).days / 365.25
for nm, sr in (("core v5", unit), ("S&P 500", spx)):
    end = sum(amt / sr[d] for d in wk) * sr.iloc[-1]; dd = (sr / sr.cummax() - 1).min(); print(f"$19,231 every week, {len(wk)} weeks, ${amt * len(wk) / 1e6:.2f}m put in -> {nm}: ${end / 1e6:.1f}m, {irr([(Ty(d), -amt) for d in wk] + [(Ty(days[-1]), end)]):.1%} a year on the money | worst fall from a peak (daily) {dd:.0%}")
pickle.dump((W, unit, spx), open("/tmp/core_v5_path.pkl", "wb"))
