"""Perfect hindsight ceiling. $1m on 31 Mar 2012 and $1m more each 31 March to 2023 ($12m in all), valued 29 Dec 2023.
Universe: every US-listed company in our screen on the purchase date (worth $100m+). 2024-26 not read. Mac only (this is the future)."""
import sys, duckdb, pandas as pd, numpy as np
sys.path.insert(0, "research/sandbox"); from spx import spy_level
END = "2023-12-29"; DATES = [f"{y}-03-31" for y in range(2012, 2024)]
con = duckdb.connect(); con.execute("CREATE TABLE px AS SELECT ticker, date, closeadj c FROM 'data/_work/px_v3.parquet' WHERE date >= DATE '2012-03-01' AND date <= DATE '2023-12-29' AND closeadj > 0")
def at(D): return con.execute(f"SELECT ticker, max(date) dt, arg_max(c, date) c FROM px WHERE date <= DATE '{D}' GROUP BY 1").df().set_index("ticker")
P = {D: at(D) for D in DATES + [END]}
def uni(D):
    k = pd.read_csv(f"data/sandbox_v4/{D}/key.csv").drop_duplicates("ticker").set_index("ticker"); p = P[D]
    k = k.join(p.rename(columns={"c": "c0", "dt": "dt0"})); return k[k.c0.notna() & ((pd.Timestamp(D) - pd.to_datetime(k.dt0)).dt.days <= 10)]
def irr(flows, final):
    T = pd.Timestamp(END); lo, hi = -0.9, 20.0
    f = lambda r: sum(a * (1 + r) ** ((T - pd.Timestamp(t)).days / 365.25) for t, a in flows) - final
    for _ in range(100):
        mid = (lo + hi) / 2
        if f(mid) < 0: lo = mid
        else: hi = mid
    return mid
flows = [(D, 1.0) for D in DATES]
print("A. Buy the single best stock with each year's $1m and never sell")
tot = 0; rows = []
for D in DATES:
    u = uni(D); u["m"] = u.index.map(P[END].c) / u.c0; u = u.sort_values("m", ascending=False)
    b = u.iloc[0]; tot += b.m; rows.append((D[:4], u.index[0], str(b.co_name)[:30], b.m, ", ".join(f"{t} {m:.0f}x" for t, m in zip(u.index[1:4], u.m[1:4]))))
    print(f"  {D[:7]}  {u.index[0]:6s} {str(b.co_name)[:30]:30s} $1m -> ${b.m:7.1f}m   next best: " + rows[-1][4])
sp = sum(spy_level(END) / spy_level(D) for D in DATES)
print(f"  total: $12m paid in -> ${tot:,.0f}m  ({irr(flows, tot):.0%} a year)   | same dollars in the S&P 500: ${sp:.1f}m ({irr(flows, sp):.1%} a year)")
print("\nB. Each 31 March, move the whole fund into the stock that will do best over the next 12 months")
v = 0.0
for i, D in enumerate(DATES):
    nxt = DATES[i + 1] if i + 1 < len(DATES) else END; u = uni(D); u["m"] = u.index.map(P[nxt].c) / u.c0; u = u.sort_values("m", ascending=False); b = u.iloc[0]
    v = (v + 1.0) * b.m; print(f"  {D[:7]} to {nxt[:7]}  {u.index[0]:6s} {str(b.co_name)[:30]:30s} x{b.m:5.1f}   fund ${v:,.0f}m")
print(f"  total: $12m paid in -> ${v:,.0f}m  ({irr(flows, v):.0%} a year)")
print("\nC. One decision only: all $12m, as it arrives, into one company, never sold - the ten best single companies")
u0 = uni(DATES[0]); res = []
for t in u0.index:
    if all(t in P[D].index and (pd.Timestamp(D) - pd.Timestamp(P[D].dt[t])).days <= 10 for D in DATES) and t in P[END].index:
        res.append((sum(P[END].c[t] / P[D].c[t] for D in DATES), t))
for val, t in sorted(res, reverse=True)[:10]: print(f"  {t:6s} {str(u0.co_name[t])[:30]:30s} $12m -> ${val:6.0f}m  ({irr(flows, val):.0%} a year)")
