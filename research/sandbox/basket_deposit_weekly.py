"""Weekly deposits into the same basket ($1m a year = $19,231 a week, on the last trading day of each week), on daily prices. Compared with other schedules and with the S&P 500. Ends 29 Dec 2023. Mac only."""
import csv
src = open("research/sandbox/basket_deposit_timing.py").read(); exec(src.split("tick = sorted(")[0])
tick = sorted({t for w in W.values() for t in w.index}); c3 = duckdb.connect()
px = c3.execute("SELECT ticker, date, closeadj FROM 'data/sharadar/stocks.parquet' WHERE date >= DATE '2012-03-01' AND date <= DATE '2023-12-29' AND closeadj > 0 AND ticker IN (" + ",".join("'" + t + "'" for t in tick) + ")").df()
A = px.pivot(index="date", columns="ticker", values="closeadj"); A.index = pd.to_datetime(A.index); A = A.sort_index().ffill()
days = A.index[A.index >= A.index[A.index <= "2012-03-31"][-1]]; unit = pd.Series(index=days, dtype=float); unit.iloc[0] = 1.0
for i, D in enumerate(DATES):
    a = A.index[A.index <= D][-1]; z = A.index[A.index <= bounds[i + 1]][-1]; w = W[D]; base = A.loc[a, w.index]; seg = A.loc[(A.index > a) & (A.index <= z), w.index]
    unit[seg.index] = unit[a] * (seg / base).fillna(1.0).mul(w, axis=1).sum(axis=1)
rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]
spx = pd.Series({pd.Timestamp(r[0][:10]): float(r[1]) for r in rows}).reindex(days).ffill(); spx = spx / spx.iloc[0]
def irr(flows):
    lo, hi = -.5, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2; v = sum(x / (1 + mid) ** t for t, x in flows); lo, hi = (mid, hi) if v > 0 else (lo, mid)
    return mid
def plan(dates, amount, s):
    units = sum(amount / s[d] for d in dates); put = amount * len(dates); T_ = lambda d: (d - days[0]).days / 365.25
    end = units * s.iloc[-1]; return put, end, irr([(T_(d), -amount) for d in dates] + [(T_(days[-1]), end)]), len(dates)
ser = pd.Series(days, index=days); wk = list(ser.groupby([days.isocalendar().year.values, days.isocalendar().week.values]).last().sort_values()); mo = list(ser.groupby(days.to_period("M")).last()); mar = [d for d in mo if d.month == 3]; allm = mo
first_day_week = list(ser.groupby([days.isocalendar().year.values, days.isocalendar().week.values]).first().sort_values())
print(f"basket on daily prices, one lump on {days[0].date()}: {unit.iloc[-1] ** (365.25 / (days[-1] - days[0]).days) - 1:.1%} a year, $1 -> ${unit.iloc[-1]:.2f}; S&P {spx.iloc[-1] ** (365.25 / (days[-1] - days[0]).days) - 1:.1%}\n")
print(f"{'when the money goes in':46s} {'deposits':>9s} {'put in':>9s} {'basket end':>11s} {'return':>7s} {'S&P end':>9s} {'return':>7s}")
for name, ds, amt in (("$19,231 every week (last trading day)", wk, 1e6 / 52), ("$19,231 every week (first trading day)", first_day_week, 1e6 / 52), ("$3,968 every trading day", list(days), 1e6 / 252), ("$83,333 every month-end", allm, 1e6 / 12), ("$1m each end of March", mar, 1e6)):
    a = plan(ds, amt, unit); b = plan(ds, amt, spx); print(f"{name:46s} {a[3]:9d} {a[0] / 1e6:8.2f}m {a[1] / 1e6:10.1f}m {a[2]:7.1%} {b[1] / 1e6:8.1f}m {b[2]:7.1%}")
