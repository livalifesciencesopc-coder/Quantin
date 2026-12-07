"""Does it matter WHEN the new money goes in? Same basket (good businesses among the 100 largest, size-weighted, sold only after failing the screen twice; membership checked each 31 Mar and 30 Sep).
Deposits: (a) $1m each 31 March, (b) $500k at each half-yearly check, (c) $83,333 at every month-end. New money always buys the whole basket in its current proportions. Ends Dec 2023. Mac only."""
exec(open("research/sandbox/basket_sell_rules.py").read().split("def sim(")[0])
M = set(); fails = {}; W = {}
for i, D in enumerate(DATES):
    g = G[D]; enter = {t for t in g.index[(g.GOOD & (g.capr <= 100)).fillna(False)] if fresh(D, t)}; keep = set()
    for t in M:
        if not fresh(D, t) or t not in g.index: continue
        fails[t] = fails.get(t, 0) + 1 if not bool(g.GOOD.get(t, False)) else 0
        if fails[t] < 2: keep.add(t)
    M = keep | enter; cap = pd.Series({t: (g.cap.get(t) if pd.notna(g.cap.get(t)) else g.mcap.get(t)) for t in M}); W[D] = cap / cap.sum()
tick = sorted({t for w in W.values() for t in w.index}); c3 = duckdb.connect()
px = c3.execute("SELECT ticker, m, adj FROM 'data/_work/monthly_sep.parquet' WHERE m >= DATE '2012-03-01' AND m <= DATE '2023-12-01' AND ticker IN (" + ",".join("'" + t + "'" for t in tick) + ")").df()
A = px.pivot(index="m", columns="ticker", values="adj"); A.index = pd.to_datetime(A.index).to_period("M"); A = A.reindex(pd.period_range("2012-03", "2023-12", freq="M")).ffill()
unit = pd.Series(index=A.index, dtype=float); unit.iloc[0] = 1.0
for i, D in enumerate(DATES):
    a = pd.Period(D[:7], "M"); z = pd.Period(bounds[i + 1][:7], "M"); w = W[D]; base = A.loc[a, w.index]
    for p in pd.period_range(a + 1, z, freq="M"): unit[p] = unit[a] * float((w * (A.loc[p, w.index] / base).fillna(1.0)).sum())
spx = pd.Series({p: spy_level(str(p.end_time.date())) for p in A.index}); spx = spx / spx.iloc[0]
def irr(flows):
    lo, hi = -.5, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2; v = sum(x / (1 + mid) ** t for t, x in flows); lo, hi = (mid, hi) if v > 0 else (lo, mid)
    return mid
def plan(months, amount, series):
    units = 0.0; put = 0.0; flows = []
    for p in series.index:
        if months(p): units += amount / series[p]; put += amount; flows.append(((p - series.index[0]).n / 12, -amount))
    end = units * series.iloc[-1]; return put, end, irr(flows + [((len(series) - 1) / 12, end)])
print(f"basket itself, one lump in Mar 2012: {unit.iloc[-1] ** (12 / (len(unit) - 1)) - 1:.1%} a year; S&P {spx.iloc[-1] ** (12 / (len(spx) - 1)) - 1:.1%}\n")
print(f"{'when the money goes in':44s} {'put in':>9s} {'basket end':>11s} {'return':>7s} {'S&P end':>9s} {'return':>7s}")
for name, f, amt in (("$1m each 31 March", lambda p: p.month == 3, 1e6), ("$500k at each check (Mar and Sep)", lambda p: p.month in (3, 9), 5e5), ("$83,333 every month-end", lambda p: True, 1e6 / 12),
                     ("$1m each 30 September instead", lambda p: p.month == 9, 1e6), ("$1m each 31 December instead", lambda p: p.month == 12 and p.year < 2023, 1e6)):
    a = plan(f, amt, unit); b = plan(f, amt, spx); print(f"{name:44s} {a[0] / 1e6:8.2f}m {a[1] / 1e6:10.1f}m {a[2]:7.1%} {b[1] / 1e6:8.1f}m {b[2]:7.1%}")
