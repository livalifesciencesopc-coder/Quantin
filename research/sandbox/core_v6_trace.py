"""Traces the leading versions from the sweep: what they held, when they bought and sold the well-known names, concentration, and the result with weekly deposits. 2012-2023 only. Mac only."""
import csv, duckdb
exec(open("research/sandbox/core_v6_sweep.py").read().split('if __name__ == "__main__":')[0])
with np.errstate(invalid="ignore"): DEBT[2] = A["netdebt"] <= 2 * A["ebit"]
ix = {t: j for j, t in enumerate(TK)}; bounds = DATES + [END]
C = {"1 CURRENT RULE (core v5)":              dict(roc=.15, years=4, strictness="every year", cash_rule=True, debt_x=3, excl_heavy=True, largest=100, sell_after=2, gamble=False),
     "2 CURRENT + investment-gamble rule":    dict(roc=.15, years=4, strictness="every year", cash_rule=True, debt_x=3, excl_heavy=True, largest=100, sell_after=2, gamble=True),
     "3 BEST BY RETURN (any holdings)":       dict(roc=.30, years=5, strictness="all but one", cash_rule=False, debt_x=2, excl_heavy=True, largest=50, sell_after=1, gamble=False),
     "4 BEST BY RETURN, 20+ holdings":        dict(roc=.30, years=5, strictness="every year", cash_rule=False, debt_x=2, excl_heavy=True, largest=100, sell_after=4, gamble=True),
     "5 STRICTER QUALITY, our other rules kept": dict(roc=.30, years=5, strictness="every year", cash_rule=True, debt_x=2, excl_heavy=True, largest=100, sell_after=2, gamble=True),
     "6 HALFWAY: 25%, 5 years":               dict(roc=.25, years=5, strictness="every year", cash_rule=True, debt_x=3, excl_heavy=True, largest=100, sell_after=2, gamble=True)}
rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]; SPD = pd.Series({pd.Timestamp(r[0][:10]): float(r[1]) for r in rows})
def irr(flows):
    lo, hi = -.5, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2; v = sum(x / (1 + mid) ** t for t, x in flows); lo, hi = (mid, hi) if v > 0 else (lo, mid)
    return mid
NAMES = ["AAPL", "MSFT", "GOOGL", "NVDA", "META", "AMZN", "LLY", "MA", "COST", "NFLX", "TSLA", "AVGO", "ADBE"]; con = duckdb.connect(); allW = {}
for name, c in C.items():
    good = B["base"] & rocpass(c["roc"], c["years"], c["strictness"]) & CASH[c["cash_rule"]] & DEBT[c["debt_x"]] & HEAVY[c["excl_heavy"]]; gam = (GROW & DEBT[c["debt_x"]] & B["base"]) if c["gamble"] else None
    V, nh, log = sim(good, UNI[c["largest"]], True, c["sell_after"], gam, trace=True); allW[name] = [l[2] for l in log]
    ev = {}
    for i, (en, ex, w) in enumerate(log):
        for j in en: ev.setdefault(TK[j], []).append("in " + DATES[i][:7])
        for j in ex: ev.setdefault(TK[j], []).append("out " + DATES[i][:7])
    wl = log[-1][2]; top = np.argsort(-wl)[:10]; maxw = max(l[2].max() for l in log); top5 = np.mean([np.sort(l[2])[-5:].sum() for l in log])
    print(f"\n{name}: return on capital {c['roc']:.0%}+ for {c['years']} years ({c['strictness']}), cash rule {'on' if c['cash_rule'] else 'off'}, debt up to {c['debt_x']}x profit, {c['largest']} largest, sell after {c['sell_after']} failed checks, gamble rule {'on' if c['gamble'] else 'off'}")
    print(f"  growth {V[-1] ** (1 / T) - 1:.1%} a year ({V[iM] ** (1 / T1) - 1:.1%} | {(V[-1] / V[iM]) ** (1 / T2) - 1:.1%}), worst half-year {(V[1:] / V[:-1] - 1).min():.1%}, $1 -> ${V[-1]:.2f} | holdings: average {nh:.0f}, last check {int((wl > 0).sum())}, ever held {len(ev)}, sales {sum(len(l[1]) for l in log)}")
    print(f"  concentration: biggest single holding ever {maxw:.0%}; five biggest together, on average {top5:.0%} | last check: " + ", ".join(f"{TK[j]} {wl[j]:.0%}" for j in top))
    print("  " + " | ".join(f"{t}: {', '.join(ev[t]) if t in ev else 'never'}" for t in NAMES))
    held = sorted({TK[j] for l in log for j in np.flatnonzero(l[2] > 0)}); px = con.execute("SELECT ticker, date, closeadj FROM 'data/sharadar/stocks.parquet' WHERE date >= DATE '2012-03-01' AND date <= DATE '2023-12-29' AND closeadj > 0 AND ticker IN (" + ",".join("'" + t + "'" for t in held) + ")").df()
    Ap = px.pivot(index="date", columns="ticker", values="closeadj"); Ap.index = pd.to_datetime(Ap.index); Ap = Ap.sort_index().ffill(); days = Ap.index[Ap.index >= Ap.index[Ap.index <= "2012-03-31"][-1]]; unit = pd.Series(index=days, dtype=float); unit.iloc[0] = 1.0
    for i, D in enumerate(DATES):
        a = Ap.index[Ap.index <= D][-1]; z = Ap.index[Ap.index <= bounds[i + 1]][-1]; w = pd.Series({TK[j]: log[i][2][j] for j in np.flatnonzero(log[i][2] > 0)}); w = w[[t for t in w.index if t in Ap.columns]]
        seg = Ap.loc[(Ap.index > a) & (Ap.index <= z), w.index]; unit[seg.index] = unit[a] * ((seg / Ap.loc[a, w.index]).fillna(1.0).mul(w, axis=1).sum(axis=1) + (1 - w.sum()))
    ser = pd.Series(days, index=days); wk = list(ser.groupby([days.isocalendar().year.values, days.isocalendar().week.values]).last().sort_values()); amt = 1e6 / 52; Ty = lambda d: (d - days[0]).days / 365.25; spx = SPD.reindex(days).ffill()
    end = sum(amt / unit[d] for d in wk) * unit.iloc[-1]; ends = sum(amt / spx[d] for d in wk) * spx.iloc[-1]
    yr = (unit.groupby(unit.index.year).last().pct_change().dropna()); ys = spx.groupby(spx.index.year).last().pct_change().dropna()
    print(f"  $19,231 a week (${amt * len(wk) / 1e6:.2f}m in): ${end / 1e6:.1f}m, {irr([(Ty(d), -amt) for d in wk] + [(Ty(days[-1]), end)]):.1%} a year on the money (S&P ${ends / 1e6:.1f}m) | worst fall from a peak {(unit / unit.cummax() - 1).min():.0%} (S&P {(spx / spx.cummax() - 1).min():.0%}) | calendar years ahead of the S&P: {(yr > ys).sum()} of {len(yr)}; worst year vs S&P {(yr - ys).min():+.0%} ({(yr - ys).idxmin()})")
