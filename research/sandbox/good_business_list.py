"""Which companies pass the book's good-business screen on a date. Uses only data public on that date. Usage: good_business_list.py 2026-09-30"""
import sys, duckdb, pandas as pd, numpy as np
D = sys.argv[1]; root = f"data/sandbox_v4/{D}"
key = pd.read_csv(f"{root}/key.csv"); scr = pd.read_csv(f"{root}/screen.csv")
k = key.merge(scr[["id", "sector", "size", "sales_growth_1y", "ev_to_normal_op_income"]], on="id")
con = duckdb.connect()
con.execute(f"""CREATE TABLE pan AS SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, debt,
   CASE WHEN equity IS NOT NULL AND coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) > 0 THEN coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) END ic
   FROM read_csv_auto('data/earnings_panel.csv') WHERE decided::DATE <= DATE '{D}' QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""")
p = con.execute("""SELECT * FROM (SELECT *, ebit/ic roc, lag(ebit/ic,1) OVER w r1, lag(ebit/ic,2) OVER w r2, lag(ebit/ic,3) OVER w r3, lag(ebit,1) OVER w e1, lag(ebit,2) OVER w e2, lag(ebit,3) OVER w e3,
   lag(ni,1) OVER w n1, lag(ni,2) OVER w n2, lag(ocf,1) OVER w o1, lag(ocf,2) OVER w o2, lag(ic,3) OVER w ic3, lag(fy_end,3) OVER w fy3, lag(fy_end,2) OVER w fy2, lag(fy_end,1) OVER w fy1,
   row_number() OVER (PARTITION BY cik ORDER BY fy_end DESC) rn FROM pan WINDOW w AS (PARTITION BY cik ORDER BY fy_end)) WHERE rn = 1""").df()
days = lambda a: (pd.to_datetime(p.fy_end) - pd.to_datetime(p[a])).dt.days
p.loc[~days("fy3").between(1000, 1190), ["r3", "e3", "ic3"]] = np.nan; p.loc[~days("fy2").between(640, 820), ["r2", "e2", "n2", "o2"]] = np.nan; p.loc[~days("fy1").between(300, 430), ["r1", "e1", "n1", "o1"]] = np.nan
tk = con.execute("SELECT ticker, industry, sector tsector, try_cast(siccode AS INTEGER) sic FROM 'data/sharadar/tickers.parquet' WHERE \"table\"='SEP' QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY isdelisted, lastpricedate DESC)=1").df()
d = k.merge(p, on="cik", how="left", suffixes=("", "_p")).merge(tk, on="ticker", how="left")
ind = d.industry.fillna(""); sec = d.tsector.fillna(d.sector).fillna("")
CAPITAL = ["Steel", "Aluminum", "Copper", "Gold", "Other Industrial Metals & Mining", "Other Precious Metals & Mining", "Coking Coal", "Thermal Coal", "Uranium", "Industrial Metals & Minerals", "Chemicals",
           "Auto Manufacturers", "Airlines", "Marine Shipping", "Paper & Paper Products", "Agricultural Inputs", "Farm Products", "Farm & Heavy Construction Machinery", "Furnishings Fixtures & Appliances", "Textile Manufacturing"]
heavy = sec.isin(["Utilities", "Energy"]) | ind.isin(CAPITAL); fin = (d.sic.between(6000, 6799) & (d.sic != 6770)) | (d.sic.isna() & sec.isin(["Financial Services", "Real Estate"])); bio = ind.str.contains("Biotech")
d["roc15"] = (d.roc >= .15) & (d.r1 >= .15) & (d.r2 >= .15) & (d.r3 >= .15)
d["roc25"] = (d.roc >= .25) & (d.r1 >= .25) & (d.r2 >= .25) & (d.r3 >= .25)
n3 = d.ni + d.n1 + d.n2; o3 = d.ocf + d.o1 + d.o2
d["cash"] = (n3 > 0) & (o3 >= n3); d["lowdebt"] = d.debt.fillna(0) <= 3 * d.ebit
d["steady"] = (d.ebit > 0) & (d.e1 > 0) & (d.e2 > 0) & (d.e3 > 0) & (d.ebit >= .95 * d.e1) & (d.e1 >= .95 * d.e2) & (d.e2 >= .95 * d.e3)
de = d.ebit - d.e3; dic = d.ic - d.ic3; d["light"] = (de > 0) & ((dic <= 0) | (de / dic >= .5))
d["growing"] = d.sales_growth_1y >= .05
base = (d.ebit > 0) & ~fin & ~bio
d["GOOD"] = base & d.roc15 & d.cash & d.lowdebt & ~heavy
print(f"{D}: screened {len(d)}; non-financial profitable {int(base.sum())}; fail industry {int((base & heavy).sum())}")
for nm, m in [("ROC 15% x4", d.roc15), ("+ cash", d.roc15 & d.cash), ("+ low debt", d.roc15 & d.cash & d.lowdebt), ("+ industry = GOOD", d.GOOD)]: print(f"  {nm:20s} {int((base & m).sum())}")
g = d[d.GOOD].copy(); g["grades"] = g.roc25.astype(int) + g.steady.astype(int) + g.light.astype(int)
print("GOOD by size:", g["size"].value_counts().to_dict()); print("GOOD by sector:", sec[g.index].value_counts().to_dict())
print("all three grades:", int((g.grades == 3).sum()), "| ROC25:", int(g.roc25.sum()), "| steady:", int(g.steady.sum()), "| light:", int(g.light.sum()), "| growing 5%+:", int(g.growing.sum()))
g["mcap_bn"] = (g.mcap / 1e9).round(1); g["industry"] = ind[g.index]; g["roc_now"] = g.roc.round(2)
cols = ["ticker", "co_name", "industry", "mcap_bn", "roc_now", "roc25", "steady", "light", "growing", "ev_to_normal_op_income", "fy_end"]
g = g.sort_values("mcap", ascending=False); g[cols].to_csv(f"data/sandbox/good_business_{D}.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
f = lambda b: "Y" if b else "."
g["flags"] = [f(a) + f(b) + f(c) + f(e) for a, b, c, e in zip(g.roc25, g.steady, g.light, g.growing)]
print(" ".join(g.ticker.head(120)))
lg = base & (d["size"] == "large")
print("large profitable non-financial:", int(lg.sum()), "| ROC not computable now:", int((lg & d.roc.isna()).sum()), "| 4-yr record not computable:", int((lg & (d.roc.isna() | d.r1.isna() | d.r2.isna() | d.r3.isna())).sum()))
fails = (~d.roc15).astype(int) + (~d.cash).astype(int) + (~d.lowdebt).astype(int) + heavy.astype(int)
nm = d[base & (fails == 1) & (d["size"] == "large")].sort_values("mcap", ascending=False)
for nmx, col in [("only cash<profit", ~nm.cash), ("only debt>3x", ~nm.lowdebt), ("only ROC record", ~nm.roc15)]: print(nmx, int(col.sum()), ":", " ".join(nm[col].ticker.head(25)))
big = ["AAPL","MSFT","NVDA","GOOGL","META","AMZN","AVGO","TSLA","LLY","V","MA","COST","KO","PEP","WMT","HD","NFLX","ORCL","JNJ","PG","UNH","ADBE","CRM","AMD","MCD","NKE","DIS","TSM","ASML","BRK.B"]
print("\nwhy the largest names pass or fail:")
for t in big:
    y = d[d.ticker == t]
    if y.empty: print(f"  {t:6s} not in the screen"); continue
    r = y.iloc[0]; why = [n for n, okk in [("ROC<15% in a year", r.roc15), ("cash<profit", r.cash), ("debt>3x", r.lowdebt)] if not okk] + (["avoided industry"] if heavy[y.index[0]] else []) + (["financial"] if fin[y.index[0]] else [])
    print(f"  {t:6s} {'PASS' if r.GOOD else 'fail: ' + ', '.join(why)}   roc {r.roc if pd.notna(r.roc) else float('nan'):.2f} {r.r1 if pd.notna(r.r1) else float('nan'):.2f} {r.r2 if pd.notna(r.r2) else float('nan'):.2f} {r.r3 if pd.notna(r.r3) else float('nan'):.2f}")
