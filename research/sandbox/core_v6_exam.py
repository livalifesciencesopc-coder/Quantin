"""FINAL EXAM for core v6 (frozen in data/sandbox/core_v6_FROZEN.md before this ran). Reads 2024-26 once.
Same code as the sweep; the only changes are the date range (checks to 30 Sep 2026, prices to 16 Nov 2026). Holdings carry over from the 30 Sep 2023 check. Mac only."""
import csv, duckdb, sys
b = open("research/sandbox/core_v6_build.py").read()
for x, y in (('exec(src)', 'src = src.replace("range(2012, 2024)", "range(2012, 2027)").replace(\'END = "2023-12-29"\', \'END = "2026-11-16"\'); assert "2027" in src and "2026-11-16" in src; exec(src)'), ("m <= DATE '2023-12-01'", "m <= DATE '2026-11-01'"), ("/tmp/core_v6_arrays.pkl", "/tmp/core_v6_arrays_exam.pkl")):
    assert b.count(x) == 1, x
    b = b.replace(x, y)
import os
if not os.path.exists("/tmp/core_v6_arrays_exam.pkl"): exec(b)
s = open("research/sandbox/core_v6_sweep.py").read().split('if __name__ == "__main__":')[0].replace("/tmp/core_v6_arrays.pkl", "/tmp/core_v6_arrays_exam.pkl"); exec(s)
with np.errstate(invalid="ignore"): DEBT[2] = A["netdebt"] <= 2 * A["ebit"]
bounds = DATES + [END]; S0, S1 = pd.Timestamp("2023-12-29"), pd.Timestamp(END)
def run(c):
    good = B["base"] & rocpass(c["roc"], c["years"], c["strictness"]) & CASH[c["cash_rule"]] & DEBT[c["debt_x"]] & HEAVY[c["excl_heavy"]]; gam = (GROW & DEBT[c["debt_x"]] & B["base"]) if c["gamble"] else None
    V, nh, log = sim(good, UNI[c["largest"]], True, c["sell_after"], gam, trace=True); return log
FROZEN = dict(roc=.30, years=5, strictness="every year", cash_rule=True, debt_x=2, excl_heavy=True, largest=100, sell_after=4, gamble=True)
REF = dict(roc=.15, years=4, strictness="every year", cash_rule=True, debt_x=3, excl_heavy=True, largest=100, sell_after=2, gamble=True)
logF = run(FROZEN); logR = run(REF); WF = [l[2] for l in logF]; WR = [l[2] for l in logR]; WT = []
for i in range(n): w = np.where(UNI[100][i] & present[i], capw[i], 0.0); WT.append(w / w.sum())
held = sorted({TK[j] for W in (WF, WR, WT) for w in W for j in np.flatnonzero(w > 0)}); con = duckdb.connect()
px = con.execute("SELECT ticker, date, closeadj FROM 'data/sharadar/stocks.parquet' WHERE date >= DATE '2012-03-01' AND date <= DATE '" + END + "' AND closeadj > 0 AND ticker IN (" + ",".join("'" + t + "'" for t in held) + ")").df()
Ap = px.pivot(index="date", columns="ticker", values="closeadj"); Ap.index = pd.to_datetime(Ap.index); Ap = Ap.sort_index().ffill(); days = Ap.index[Ap.index >= Ap.index[Ap.index <= "2012-03-31"][-1]]
def unit_of(W):
    u = pd.Series(index=days, dtype=float); u.iloc[0] = 1.0
    for i, D in enumerate(DATES):
        a = Ap.index[Ap.index <= D][-1]; z = Ap.index[Ap.index <= bounds[i + 1]][-1]; w = pd.Series({TK[j]: W[i][j] for j in np.flatnonzero(W[i] > 0)}); w = w[[t for t in w.index if t in Ap.columns]]
        seg = Ap.loc[(Ap.index > a) & (Ap.index <= z), w.index]; u[seg.index] = u[a] * ((seg / Ap.loc[a, w.index]).fillna(1.0).mul(w, axis=1).sum(axis=1) + (1 - w.sum()))
    return u
rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]; spx = pd.Series({pd.Timestamp(r[0][:10]): float(r[1]) for r in rows}).reindex(days).ffill()
U = {"CORE V6 (FROZEN RULE)": unit_of(WF), "S&P 500 with dividends": spx / spx.iloc[0], "reference: old rule (15%, 4 years) + gamble": unit_of(WR), "reference: 100 largest non-financials, no screen": unit_of(WT)}
d0 = days[days <= S0][-1]; d1 = days[-1]; yrs = (d1 - d0).days / 365.25; tr = (days[days <= "2023-12-29"][-1] - days[0]).days / 365.25
print(f"check that nothing changed in the training years (30 Mar 2012 to 29 Dec 2023): core v6 {U['CORE V6 (FROZEN RULE)'][d0] ** (1 / tr) - 1:.1%} a year (was 19.9%), S&P {U['S&P 500 with dividends'][d0] ** (1 / tr) - 1:.1%}")
print(f"\nEXAM PERIOD: {d0.date()} to {d1.date()} ({yrs:.2f} years)\n{'':50s} {'total':>8s} {'a year':>8s} {'2024':>7s} {'2025':>7s} {'2026 to date':>13s} {'worst fall':>11s}")
for k, u in U.items():
    x = u[(u.index >= d0)]; x = x / x.iloc[0]; yr_end = lambda y: x[x.index <= f"{y}-12-31"].iloc[-1]; print(f"{k:50s} {x.iloc[-1] - 1:8.1%} {x.iloc[-1] ** (1 / yrs) - 1:8.1%} {yr_end(2024) - 1:7.1%} {yr_end(2025) / yr_end(2024) - 1:7.1%} {x.iloc[-1] / yr_end(2025) - 1:13.1%} {(x / x.cummax() - 1).min():11.1%}")
f = U["CORE V6 (FROZEN RULE)"]; g = U["S&P 500 with dividends"]; fx = f[f.index >= d0] / f[d0]; gx = g[g.index >= d0] / g[d0]
print(f"\nPASS MARK (beat the S&P 500 over the exam period): {'PASS' if fx.iloc[-1] > gx.iloc[-1] else 'FAIL'}  core v6 {fx.iloc[-1] - 1:.1%} vs S&P {gx.iloc[-1] - 1:.1%}; $1m became ${fx.iloc[-1] * 1e6:,.0f} vs ${gx.iloc[-1] * 1e6:,.0f}")
rel = (fx / gx); print(f"lead over the S&P through the period: lowest {rel.min() - 1:+.1%} on {rel.idxmin().date()}, highest {rel.max() - 1:+.1%} on {rel.idxmax().date()}, final {rel.iloc[-1] - 1:+.1%} | months ahead of the S&P: {int(((fx.resample('ME').last().pct_change()) > (gx.resample('ME').last().pct_change())).sum())} of {len(fx.resample('ME').last()) - 1}")
wk = [d for d in pd.Series(days, index=days).groupby([days.isocalendar().year.values, days.isocalendar().week.values]).last().sort_values() if d > d0]; amt = 1e6 / 52
print(f"$19,231 a week from January 2024 ({len(wk)} weeks, ${amt * len(wk) / 1e6:.2f}m in): core v6 ${sum(amt / f[d] for d in wk) * f.iloc[-1] / 1e6:.2f}m, S&P ${sum(amt / g[d] for d in wk) * g.iloc[-1] / 1e6:.2f}m")
i0 = DATES.index("2023-09-30"); print("\nHOLDINGS OF THE FROZEN RULE")
for i in range(i0, n):
    w = WF[i]; top = np.argsort(-w)[:8]; en, ex = logF[i][0], logF[i][1]; print(f"  {DATES[i][:7]}: {int((w > 0).sum())} holdings | bought: {', '.join(TK[j] for j in en) or '-'} | sold: {', '.join(TK[j] for j in ex) or '-'} | top: " + ", ".join(f"{TK[j]} {w[j]:.0%}" for j in top))
w0 = pd.Series({TK[j]: WF[i0][j] for j in np.flatnonzero(WF[i0] > 0)}); pa = Ap.loc[d0]; pb = Ap.loc[d1]; allh = sorted({TK[j] for i in range(i0, n) for j in np.flatnonzero(WF[i] > 0)})
print("  share-price change over the exam period, holdings: " + ", ".join(f"{t} {pb[t] / pa[t] - 1:+.0%}" for t in sorted(allh, key=lambda t: -(pb[t] / pa[t])) if t in Ap.columns and pa[t] == pa[t]))
print("  not held at the end, for information: " + ", ".join(f"{t} {'in' if WF[-1][TK.index(t)] > 0 else 'out'}" for t in ("NVDA", "AMZN", "AAPL", "MSFT", "GOOGL", "META", "LLY", "AVGO", "TSLA", "NFLX", "COST", "MA") if t in TK))
