"""The book's signs of a good business (Train, The Midas Touch, ch. II), measured from figures, tested with the two-period check.
Outcome: 5-year result vs S&P 500. D = scans 2012-15, V = scans 2016-18. Non-financial. Mac only (contains the future)."""
import tempfile, duckdb, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_moat.pkl")
con = duckdb.connect()
con.execute("""CREATE TABLE pan AS SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, debt,
   CASE WHEN equity IS NOT NULL AND coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) > 0 THEN coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) END ic, equity
   FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""")
con.execute("""CREATE TABLE p2 AS SELECT *, lag(ebit,1) OVER w e1, lag(ebit,2) OVER w e2, lag(ebit,3) OVER w e3, lag(ni,1) OVER w n1, lag(ni,2) OVER w n2,
   lag(ocf,1) OVER w o1, lag(ocf,2) OVER w o2, lag(ic,3) OVER w ic3, lag(debt,3) OVER w d3, lag(fy_end,3) OVER w fy3, lag(fy_end,2) OVER w fy2 FROM pan WINDOW w AS (PARTITION BY cik ORDER BY fy_end)""")
con.register("r0", df[["rid", "cik", "d"]])
x = con.execute("SELECT r0.rid, p.ebit pe, p.ni pn, p.ocf po, p.debt pd, p.ic pic, p.equity peq, p.e1, p.e2, p.e3, p.n1, p.n2, p.o1, p.o2, p.ic3, p.d3, p.fy_end, p.fy2, p.fy3 FROM r0 ASOF LEFT JOIN p2 p ON r0.cik=p.cik AND p.decided<=r0.d").df()
ok3 = (pd.to_datetime(x.fy_end) - pd.to_datetime(x.fy3)).dt.days.between(1000, 1190); ok2 = (pd.to_datetime(x.fy_end) - pd.to_datetime(x.fy2)).dt.days.between(640, 820)
x.loc[~ok3, ["e3", "ic3", "d3"]] = np.nan; x.loc[~ok2, ["e2", "n2", "o2"]] = np.nan
df = df.merge(x.drop(columns=["fy_end", "fy2", "fy3"]), on="rid", how="left")
prof = df.ebit > 0; bio = df.industry.fillna("").str.contains("Biotech"); ind = df.industry.fillna(""); sec = df.sector.fillna("")
roc15 = (df.roic >= .15) & (df.r1 >= .15) & (df.r2 >= .15) & (df.r3 >= .15)
roc25 = (df.roic >= .25) & (df.r1 >= .25) & (df.r2 >= .25) & (df.r3 >= .25)
n3 = df.pn + df.n1 + df.n2; o3 = df.po + df.o1 + df.o2
cash = (n3 > 0) & (o3 >= n3)
steady = (df.pe > 0) & (df.e1 > 0) & (df.e2 > 0) & (df.e3 > 0) & (df.pe >= .95 * df.e1) & (df.e1 >= .95 * df.e2) & (df.e2 >= .95 * df.e3)
de = df.pe - df.e3; dic = df.pic - df.ic3
def light(t): return (de > 0) & ((dic <= 0) | (de / dic >= t))
lowdebt = (df.pd.fillna(0) <= 3 * df.pe)
graham_debt = (df.peq > 0) & (df.pd.fillna(0) <= df.peq)
nodil = df.sh3c <= .02
CAPITAL = ["Steel", "Aluminum", "Copper", "Gold", "Other Industrial Metals & Mining", "Other Precious Metals & Mining", "Coking Coal", "Thermal Coal", "Uranium", "Industrial Metals & Minerals", "Chemicals",
           "Auto Manufacturers", "Airlines", "Marine Shipping", "Paper & Paper Products", "Agricultural Inputs", "Farm Products", "Farm & Heavy Construction Machinery", "Furnishings Fixtures & Appliances", "Textile Manufacturing"]
heavy = sec.isin(["Utilities", "Energy"]) | ind.isin(CAPITAL)
retail = ind.isin(["Specialty Retail", "Apparel Retail", "Department Stores", "Discount Stores", "Grocery Stores", "Home Improvement Retail", "Internet Retail", "Pharmaceutical Retailers", "Auto & Truck Dealerships"])
tech = (sec == "Technology")
toll = ind.isin(["Broadcasting", "Publishing", "Advertising Agencies", "Credit Services", "Financial Data & Stock Exchanges", "Internet Content & Information"])
def line(k, m):
    out = f"{k:66s}"
    for s in "DV":
        y = df[m.fillna(False) & prof & ~bio & (df.set == s) & df.rel5.notna()]; n = df[df.set == s].q.nunique()
        out += f" | {len(y)/n:5.0f} {y.win2.mean():5.1%} {y.dis.mean():5.1%} {y.rel5.median():5.2f} {y.rel5.clip(upper=10).mean():5.2f}" if len(y) >= 40 else " | (too few)" + " " * 20
    print(out)
print(f"{'profitable, non-biotech companies':66s} |  n/sc  2xSP  halv   med  mean | 2016-18")
allm = df.rid >= 0
line("ALL", allm)
print("-- each sign of a good business alone")
line("1 return on capital 15%+, four years running", roc15)
line("1 return on capital 25%+, four years running", roc25)
line("2 profits arrive as cash (3-yr cash flow >= 3-yr net income)", cash)
line("3 predictable: profit never fell 5%+ in last 3 yearly changes", steady)
line("4 little capital needed: profit up, +$0.50 profit per +$1 capital", light(.5))
line("4 same at +$0.25 per $1", light(.25))
line("4 same at +$1.00 per $1", light(1.0))
line("5 not heavily in debt (debt <= 3x operating profit)", lowdebt)
line("5 Graham: debt no more than equity", graham_debt)
line("6 owner-like: share count not up more than 2% in 3 yrs", nodil)
print("-- industries the book avoids or favours")
line("capital-heavy, extractive, regulated, farm (book avoids)", heavy)
line("everything outside those industries", ~heavy)
line("retail (book: does not understand)", retail)
line("technology sector (book: never)", tech)
line("toll-bridge industries (ads, broadcasting, publishing, payments, data)", toll)
print("-- stacking the signs (each line adds one)")
g = roc15; line("return on capital 15%+ x4", g)
g = g & cash; line("+ profits arrive as cash", g)
g = g & lowdebt; line("+ not heavily in debt", g)
g = g & ~heavy; line("+ not a capital-heavy / regulated industry", g)
g1 = g & nodil; line("+ share count not rising", g1)
g2 = g1 & steady; line("+ predictable profits", g2)
g3 = g2 & light(.5); line("+ little capital needed for growth", g3)
print("-- variants")
GOOD = roc15 & cash & lowdebt & ~heavy
line("GOOD (ROC 15% x4, cash, low debt, not capital-heavy)", GOOD)
line("GOOD + growing 5%+", GOOD & (df.g1 >= .05))
line("GOOD with ROC 25% x4", GOOD & roc25)
line("GOOD with ROC 25% x4 + growing 5%+", GOOD & roc25 & (df.g1 >= .05))
line("GOOD, large companies", GOOD & (df["size"] == "large"))
line("GOOD, excluding technology (strict book)", GOOD & ~tech)
line("GOOD, technology only", GOOD & tech)
line("GOOD + predictable", GOOD & steady)
line("GOOD + predictable + growing 5%+", GOOD & steady & (df.g1 >= .05))
ev = df.ev_to_normal_op_income
line("GOOD, price <= 15x normal operating income", GOOD & (ev > 0) & (ev <= 15))
line("GOOD, price 15-30x", GOOD & (ev > 15) & (ev <= 30))
line("GOOD, price 30x+", GOOD & (ev > 30))
df["GOOD"] = GOOD.fillna(False) & prof & ~bio; df["steady"] = steady; df["cash"] = cash
df["cashconv"] = np.where(n3 > 0, o3 / n3, np.nan); df["incr"] = np.where((de > 0) & (dic > 0), de / dic, np.where((de > 0) & (dic <= 0), 9.0, np.nan)); df["rocmin"] = df[["roic", "r1", "r2", "r3"]].min(axis=1)
df["grades"] = roc25.fillna(False).astype(int) + steady.fillna(False).astype(int) + light(.5).fillna(False).astype(int); df["mcap_rank"] = df.groupby("q")["size"].transform(lambda x: x.map({"small": 0, "mid": 1, "large": 2}))
df.to_pickle(f"{tempfile.gettempdir()}/wp_good.pkl")
print("\nRecall: scans where each company was GOOD (G) / GOOD+25% (V) / not (-)")
for t in ["AAPL","GOOGL","META","NVDA","MSFT","MA","AMZN","COST","KO","HD","NKE","MNST","INTU","ISRG","ODFL","DPZ","TXN","SBUX","BKNG","ADBE","NFLX","LLY","PEP","MCD","WMT","DIS"]:
    y = df[df.ticker == t].sort_values("q")
    if y.empty: print(f"{t:6s} not in data"); continue
    print(f"{t:6s}", " ".join(f"{str(r.d)[2:7]}:{'V' if (r.GOOD and roc25[i]) else ('G' if r.GOOD else '-')}" for i, r in y.iterrows()))
