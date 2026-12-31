"""Clean exam, step 1: which companies' yearly reports do we need to run v6 on 1999-2012? (offline, from the prices we hold)

The rule only ever buys from the 100 largest non-financial companies by market value. We have no share counts before 2009, so
this takes the 250 most traded at each check; the 100 largest are almost always among them. Reports are wanted from five
years before a company first appears (the rule needs a five-year record) to two years after it last does.
Writes data/exam/companies.csv: ticker, name, cik, first and last report year.
Two pairs of companies share one SEC number, because the buyer took over the other's legal shell. Both are put right here and in
panel.py (SHARED): Johnson Controls' own old number is 53669 (833444 was Tyco), and Schering-Plough used Merck's present number.
"""
import duckdb, pandas as pd
from pathlib import Path
CHECKS = [f"{y}-{m}" for y in range(1999, 2012) for m in ("03-31", "09-30")] + ["2012-03-31"]; TOP = 250
c = duckdb.connect(); c.execute("SET memory_limit='1800MB'; SET threads=3; SET preserve_insertion_order=false")
q = " UNION ALL ".join(f"SELECT DATE '{d}' d, ticker, median(close*volume) dv FROM 'data/sharadar/stocks.parquet' WHERE date > DATE '{d}' - 91 AND date <= DATE '{d}' GROUP BY ticker" for d in CHECKS)
t = c.execute(f"""SELECT v.d, v.ticker, v.dv, k.name, k.category, k.sector, k.industry, try_cast(k.siccode AS INTEGER) sic, TRY_CAST(regexp_extract(k.secfilings,'CIK=(\\d+)',1) AS BIGINT) cik
  FROM ({q}) v JOIN (SELECT * FROM 'data/sharadar/tickers.parquet' WHERE "table"='SEP') k USING (ticker) WHERE v.dv > 0 AND k.category ILIKE 'Domestic Common%'""").df()
fin = (t.sic.between(6000, 6799) & (t.sic != 6770)) | (t.sic.isna() & t.sector.isin(["Financial Services", "Real Estate"])); u = t[~fin & ~t.industry.fillna("").str.contains("Biotech")].copy()
u["r"] = u.groupby("d").dv.rank(ascending=False); u = u[u.r <= TOP]; u["y"] = pd.to_datetime(u.d).dt.year
print("no SEC number:", sorted(u[u.cik.isna()].ticker.unique())); u = u[u.cik.notna()]
g = u.sort_values("d").groupby("cik").agg(ticker=("ticker", "last"), tickers=("ticker", lambda s: " ".join(sorted(set(s)))), name=("name", "last"), checks=("d", "nunique"), first=("y", "min"), last=("y", "max")).reset_index()
g["cik"] = g.cik.astype(int); g.loc[g.cik == 833444, ["ticker", "tickers", "name"]] = ["TYC", "TYC", "TYCO INTERNATIONAL PLC"]
g = pd.concat([g, g[g.cik == 833444].assign(cik=53669, ticker="JCI", tickers="JCI", name="JOHNSON CONTROLS INC")], ignore_index=True)
g["from_year"] = (g["first"] - 5).clip(lower=1996); g["to_year"] = (g["last"] + 2).clip(upper=2012)
Path("data/exam").mkdir(exist_ok=True); g.sort_values(["checks", "cik"], ascending=[False, True]).to_csv("data/exam/companies.csv", index=False)
print(len(g), "companies; at most", int((g.to_year - g.from_year + 1).sum()), "yearly reports"); print(g.sort_values("checks", ascending=False).head(8).to_string())
