"""Score a continuous sandbox run so far: the fund against the market, and every position.

  fund      value of the fund at each quarter prepared so far
  market    all companies in each quarter's screen, weighted by market value, held one quarter
            at a time (a stand-in for a total-market index of US non-financial companies)
  positions each purchase: what it cost, what came back or what it is worth at the latest
            prepared quarter, and what it would be worth on the last day of price data if it
            had never been sold (to show winners sold too early)

The last column uses prices after the run's current quarter. NEVER show this output to the
decision AI. Run from ~/quantin:  python research/sandbox/run_report.py <run>
"""
import csv
import os
import sys
import tempfile

import duckdb

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spx import spy_level

RUN = sys.argv[1]
BASE = f"data/sandbox/runs/{RUN}"
PX = "data/_work/px_v2.parquet"
LAST_DAY = "2026-11-16"
con = duckdb.connect()
con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
con.execute(f"SET temp_directory='{os.path.join(tempfile.gettempdir(), 'quantin_duckdb')}'")
nav = list(csv.DictReader(open(f"{BASE}/nav.csv")))
dates = [r["date"] for r in nav]
# only the prices needed: the 15 days up to each quarter date and up to the last day
wins = " OR ".join(f"date BETWEEN DATE '{d}' - INTERVAL 15 DAY AND DATE '{d}'" for d in dates + [LAST_DAY])
con.execute(f"CREATE TABLE px AS SELECT ticker, date, closeadj FROM '{PX}' WHERE {wins}")

# market: for each quarter, cap-weighted return of that quarter's screen to the next date
idx = [1.0]
for d0, d1 in zip(dates, dates[1:]):
    r = con.execute(f"""
      WITH k AS (SELECT ticker, mcap, DATE '{d0}' AS d0, DATE '{d1}' AS d1 FROM read_csv('data/sandbox/{d0}/key.csv', header=true)),
      a AS (SELECT k.*, p.closeadj AS p0 FROM k ASOF LEFT JOIN px p ON p.ticker = k.ticker AND k.d0 >= p.date),
      b AS (SELECT a.*, p.closeadj AS p1 FROM a ASOF LEFT JOIN px p ON p.ticker = a.ticker AND a.d1 >= p.date)
      SELECT sum(mcap * p1 / p0) / sum(mcap) FROM b WHERE p0 > 0 AND p1 IS NOT NULL""").fetchone()[0]
    idx.append(idx[-1] * r)
s0 = spy_level(dates[0])
print("quarter      fund    S&P 500")
for r in nav:
    if r["date"][5:7] == "12" or r is nav[-1] or r is nav[0]:
        sp = f"{spy_level(r['date']) / s0:6.2f}x" if s0 else "   n/a"
        print(f"{r['date']}  {float(r['nav']) / float(nav[0]['nav']):6.2f}x  {sp}   cash {100 * float(r['cash']) / float(r['nav']):3.0f}%  holdings {r['holdings']}")
yrs = (len(nav) - 1) / 4
if yrs >= 1 and s0:
    f = float(nav[-1]["nav"]) / float(nav[0]["nav"])
    sp = spy_level(dates[-1]) / s0
    print(f"\nper year over {yrs:.2f} years: fund {100 * (f ** (1 / yrs) - 1):.1f}%, S&P 500 {100 * (sp ** (1 / yrs) - 1):.1f}%")

# positions
ledger = list(csv.DictReader(open(f"{BASE}/ledger.csv")))
names = {}
for d in dates:
    for r in csv.DictReader(open(f"data/sandbox/{d}/key.csv")):
        names.setdefault(r["id"], r["co_name"])
pos = {}
for x in ledger:
    p = pos.setdefault(x["id"], {"ticker": x["ticker"], "cost": 0.0, "back": 0.0, "units": 0.0, "bought_units": 0.0,
                                 "first": x["date"], "sold": ""})
    d, u = float(x["dollars"]), float(x["units"])
    if x["action"] in ("BUY", "ADD"):
        p["cost"] += d
        p["units"] += u
        p["bought_units"] += u
    else:
        p["back"] += d
        p["units"] -= u
        p["sold"] = x["action"].lower() + " " + x["date"]
now = dates[-1]
tick = ",".join("'" + p["ticker"] + "'" for p in pos.values()) or "''"
last = {r[0]: (r[1], r[2]) for r in con.execute(f"""SELECT ticker,
    arg_max(closeadj, date) FILTER (WHERE date <= DATE '{now}'),
    arg_max(closeadj, date) FILTER (WHERE date <= DATE '{LAST_DAY}') FROM px WHERE ticker IN ({tick}) GROUP BY 1""").fetchall()}
rows = []
for i, p in pos.items():
    p_now, p_end = last.get(p["ticker"], (0, 0))
    value = p["back"] + max(p["units"], 0) * (p_now or 0)
    rows.append((value / p["cost"], i, names.get(i, p["ticker"]), p["first"], p["cost"], value,
                 p["bought_units"] * (p_end or 0) / p["cost"], p["sold"] if p["units"] < 1e-9 else "held"))
print(f"\npositions ({len(rows)}), best first: multiple so far | if never sold, to {LAST_DAY}")
for m, i, name, first, cost, value, never, state in sorted(rows, reverse=True):
    print(f"  {m:5.2f}x | {never:6.2f}x  {i}  {name[:34]:34s} bought {first}  ${cost:>9,.0f}  {state}")
