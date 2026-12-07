"""What the book's good-business screen would have made: buy every passing company at each half-yearly scan, hold six months, repeat.
Start 2014-03-31 (first date a four-year record can be measured), end 2023-12-29. 2024-26 is NOT read (kept as the untouched test window).
Returns include dividends (closeadj). No costs or taxes. A stock that stops trading is taken out at its last price. Mac only."""
import sys, duckdb, pandas as pd, numpy as np
sys.path.insert(0, "research/sandbox"); from spx import spy_level
DATES = [f"{y}-{m}" for y in range(2012, 2024) for m in ("03-31", "09-30")]; END = "2023-12-29"
con = duckdb.connect()
con.execute("""CREATE TABLE pan AS SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, debt,
   CASE WHEN equity IS NOT NULL AND coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) > 0 THEN coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) END ic
   FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""")
tk = con.execute("SELECT ticker, industry, sector tsector, try_cast(siccode AS INTEGER) sic FROM 'data/sharadar/tickers.parquet' WHERE \"table\"='SEP' QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY isdelisted, lastpricedate DESC)=1").df()
CAPITAL = ["Steel", "Aluminum", "Copper", "Gold", "Other Industrial Metals & Mining", "Other Precious Metals & Mining", "Coking Coal", "Thermal Coal", "Uranium", "Industrial Metals & Minerals", "Chemicals",
           "Auto Manufacturers", "Airlines", "Marine Shipping", "Paper & Paper Products", "Agricultural Inputs", "Farm Products", "Farm & Heavy Construction Machinery", "Furnishings Fixtures & Appliances", "Textile Manufacturing"]
def good(D):
    root = f"data/sandbox_v4/{D}"; key = pd.read_csv(f"{root}/key.csv"); scr = pd.read_csv(f"{root}/screen.csv")
    k = key.merge(scr[["id", "sector", "size", "sales_growth_1y"]], on="id")
    p = con.execute(f"""SELECT * FROM (SELECT *, ebit/ic roc, lag(ebit/ic,1) OVER w r1, lag(ebit/ic,2) OVER w r2, lag(ebit/ic,3) OVER w r3, lag(ebit,1) OVER w e1, lag(ebit,2) OVER w e2, lag(ebit,3) OVER w e3,
       lag(ni,1) OVER w n1, lag(ni,2) OVER w n2, lag(ocf,1) OVER w o1, lag(ocf,2) OVER w o2, lag(ic,3) OVER w ic3, lag(fy_end,3) OVER w fy3, lag(fy_end,2) OVER w fy2, lag(fy_end,1) OVER w fy1,
       row_number() OVER (PARTITION BY cik ORDER BY fy_end DESC) rn FROM (SELECT * FROM pan WHERE decided <= DATE '{D}') WINDOW w AS (PARTITION BY cik ORDER BY fy_end)) WHERE rn = 1""").df()
    days = lambda a: (pd.to_datetime(p.fy_end) - pd.to_datetime(p[a])).dt.days
    p.loc[~days("fy3").between(1000, 1190), ["r3", "e3", "ic3"]] = np.nan; p.loc[~days("fy2").between(640, 820), ["r2", "e2", "n2", "o2"]] = np.nan; p.loc[~days("fy1").between(300, 430), ["r1", "e1", "n1", "o1"]] = np.nan
    d = k.merge(p.drop(columns=["fy_end", "decided"]), on="cik", how="left").merge(tk, on="ticker", how="left")
    ind = d.industry.fillna(""); sec = d.tsector.fillna(d.sector).fillna("")
    d["heavy"] = sec.isin(["Utilities", "Energy"]) | ind.isin(CAPITAL)
    fin = (d.sic.between(6000, 6799) & (d.sic != 6770)) | (d.sic.isna() & sec.isin(["Financial Services", "Real Estate"]))
    d["tech"] = sec == "Technology"
    d["roc15"] = (d.roc >= .15) & (d.r1 >= .15) & (d.r2 >= .15) & (d.r3 >= .15); d["roc25"] = (d.roc >= .25) & (d.r1 >= .25) & (d.r2 >= .25) & (d.r3 >= .25)
    n3 = d.ni + d.n1 + d.n2; o3 = d.ocf + d.o1 + d.o2
    d["cash"] = (n3 > 0) & (o3 >= n3); d["lowdebt"] = d.debt.fillna(0) <= 3 * d.ebit
    d["steady"] = (d.ebit > 0) & (d.e1 > 0) & (d.e2 > 0) & (d.e3 > 0) & (d.ebit >= .95 * d.e1) & (d.e1 >= .95 * d.e2) & (d.e2 >= .95 * d.e3)
    de = d.ebit - d.e3; dic = d.ic - d.ic3; d["light"] = (de > 0) & ((dic <= 0) | (de / dic >= .5))
    d["base"] = (d.ebit > 0) & ~fin & ~ind.str.contains("Biotech")
    d["GOOD"] = d.base & d.roc15 & d.cash & d.lowdebt & ~d.heavy
    d["GOODnc"] = d.base & d.roc15 & d.lowdebt & ~d.heavy
    d["grades"] = d.roc25.astype(int) + d.steady.astype(int) + d.light.astype(int)
    return d[["ticker", "size", "base", "GOOD", "GOODnc", "grades", "tech", "heavy", "roc25"]].drop_duplicates("ticker")
con.execute("CREATE TABLE px AS SELECT ticker, date, closeadj c FROM 'data/_work/px_v3.parquet' WHERE date >= DATE '2012-03-01' AND date <= DATE '" + END + "' AND closeadj > 0")
def at(D): return con.execute(f"SELECT ticker, max(date) dt, arg_max(c, date) c FROM px WHERE date <= DATE '{D}' GROUP BY 1").df().set_index("ticker")
V = {
 "All profitable non-financial companies, equal money in each": lambda d: d.base.astype(float),
 "Passes the four musts, equal money in each": lambda d: d.GOOD.astype(float),
 "Passes the four musts, more money for more grades (1x to 4x)": lambda d: d.GOOD * (1.0 + d.grades),
 "Passes the four musts and all three grades": lambda d: (d.GOOD & (d.grades == 3)).astype(float),
 "Passes the four musts, no grade passed": lambda d: (d.GOOD & (d.grades == 0)).astype(float),
 "Three musts (cash rule dropped), graded": lambda d: d.GOODnc * (1.0 + d.grades),
 "Four musts, graded, large companies only": lambda d: (d.GOOD & (d["size"] == "large")) * (1.0 + d.grades),
 "Four musts, graded, technology excluded": lambda d: (d.GOOD & ~d.tech) * (1.0 + d.grades),
 "Four musts, graded, technology only": lambda d: (d.GOOD & d.tech) * (1.0 + d.grades),
 "Industries the book avoids, equal money in each": lambda d: (d.base & d.heavy).astype(float),
}
val = {k: [1.0] for k in V}; cnt = {k: [] for k in V}; spy = [1.0]; yrs = []
bounds = DATES + [END]
for i, D in enumerate(DATES):
    d = good(D); p0 = at(D); p1 = at(bounds[i + 1])
    d = d.join(p0.rename(columns={"dt": "dt0", "c": "c0"}), on="ticker").join(p1.rename(columns={"dt": "dt1", "c": "c1"}), on="ticker")
    d = d[d.c0.notna() & ((pd.Timestamp(D) - pd.to_datetime(d.dt0)).dt.days <= 10)]
    d["r"] = d.c1 / d.c0 - 1
    for k, f in V.items():
        w = f(d).astype(float); n = int((w > 0).sum()); cnt[k].append(n)
        val[k].append(val[k][-1] * (1 + (w * d.r).sum() / w.sum()) if n else val[k][-1])
    spy.append(spy[-1] * spy_level(bounds[i + 1]) / spy_level(D))
T = (pd.Timestamp(END) - pd.Timestamp(DATES[0])).days / 365.25
print(f"31 Mar 2014 to 29 Dec 2023 ({T:.2f} years), rebalanced every six months")
print(f"{'':62s} $1 became   a year   companies held   worst half-year")
print(f"{'S&P 500 with dividends':62s} {spy[-1]:8.2f} {spy[-1]**(1/T)-1:8.1%} {'':>12s} {min(spy[j+1]/spy[j]-1 for j in range(len(DATES))):12.1%}")
for k in V:
    v = val[k]; print(f"{k:62s} {v[-1]:8.2f} {v[-1]**(1/T)-1:8.1%} {int(np.mean(cnt[k])):12d} {min(v[j+1]/v[j]-1 for j in range(len(DATES))):12.1%}")
print("\nby calendar year: S&P | four musts graded | all three grades | tech only graded")
ks = ["Passes the four musts, more money for more grades (1x to 4x)", "Passes the four musts and all three grades", "Four musts, graded, technology only"]
for y in range(2012, 2024):
    i0 = DATES.index(f"{y}-03-31"); i1 = min(i0 + 2, len(DATES))
    print(y, f"{spy[i1]/spy[i0]-1:7.1%}", " ".join(f"{val[k][i1]/val[k][i0]-1:7.1%}" for k in ks), "(Mar to Mar)" if y < 2023 else "(Mar to Dec)")
