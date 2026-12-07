"""Dream-RSI review of a finished run: what each kind of decision did, held to the last day of prices.

  sales      every SELL/TRIM: what the stock did after the sale (to the last day, or its last trade)
  buys       every BUY/ADD: what it did from purchase to the last day, by thesis family and by size
  fund       final value on the last day of prices vs the market (cap-weighted and equal-weighted
             screens, each re-formed every quarter)

Contains the future. NEVER show this output to the decision AI.
Run from ~/quantin:  python research/sandbox/review_run.py <run>
"""
import csv
import json
import os
import sys
import tempfile

import duckdb

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spx import spy_level

RUN = sys.argv[1]
BASE = f"data/sandbox/runs/{RUN}"
LAST_DAY = "2026-11-16"
con = duckdb.connect()
con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
con.execute(f"SET temp_directory='{os.path.join(tempfile.gettempdir(), 'quantin_duckdb')}'")
ledger = list(csv.DictReader(open(f"{BASE}/ledger.csv")))
nav = list(csv.DictReader(open(f"{BASE}/nav.csv")))
dates = [r["date"] for r in nav]
tick = sorted({x["ticker"] for x in ledger})
lst = ",".join("'" + t + "'" for t in tick)
con.execute(f"""CREATE TABLE px AS SELECT ticker, date, closeadj FROM 'data/_work/px_v2.parquet'
  WHERE ticker IN ({lst}) AND date <= DATE '{LAST_DAY}'""")
end = {r[0]: (r[1], r[2]) for r in con.execute("SELECT ticker, max(date), arg_max(closeadj, date) FROM px GROUP BY 1").fetchall()}


def yrs(d0, d1):
    return (duckdb.sql(f"SELECT date_diff('day', DATE '{d0}', DATE '{d1}')").fetchone()[0]) / 365.25


# thesis family recorded at purchase (holdings.csv keeps it only for current holdings, so read every quarter's candidates)
fam = {}
for q in range(1, len(dates) + 1):
    for p in (f"{BASE}/q{q:02d}/in/candidates.csv", f"{BASE}/q{q:02d}/agent/candidates.csv"):
        if os.path.exists(p):
            for r in csv.DictReader(open(p)):
                fam.setdefault(r["id"], r.get("thesis_family", ""))
names = {}
for d in dates:
    for r in csv.DictReader(open(f"data/sandbox/{d}/key.csv")):
        names.setdefault(r["id"], r["co_name"])

print("== SALES: what the stock did after the fund sold it ==")
rows = []
for x in ledger:
    if x["action"] not in ("SELL", "TRIM"):
        continue
    p_sale = float(x["price_adj"])
    d_end, p_end = end[x["ticker"]]
    after = p_end / p_sale
    rows.append((after, x["q"], x["date"], x["action"], names.get(x["id"], x["ticker"]), float(x["dollars"]), str(d_end),
                 x["reason"]))
lost = sum(d * (a - 1) for a, _, _, _, _, d, _, _ in rows)
for a, q, d, act, nm, dol, de, why in sorted(rows, reverse=True):
    print(f"  {a:6.2f}x after  q{int(q):02d} {d} {act:4s} {nm[:32]:32s} ${dol:>9,.0f}  | {why[:110]}")
up = [r for r in rows if r[0] > 1.5]
down = [r for r in rows if r[0] < 0.67]
print(f"\n  {len(rows)} sales: {len(up)} rose 50%+ afterwards, {len(down)} fell a third or more afterwards")
print(f"  dollars sold ${sum(r[5] for r in rows):,.0f}; had they been held instead, net gain/loss ${lost:,.0f}"
      " (before what the cash was used for)")

print("\n== BUYS: purchase to last day (or last trade) ==")
buys = []
for x in ledger:
    if x["action"] not in ("BUY", "ADD"):
        continue
    d_end, p_end = end[x["ticker"]]
    m = p_end / float(x["price_adj"])
    y = max(yrs(x["date"], str(d_end)), 0.25)
    buys.append({"id": x["id"], "q": int(x["q"]), "name": names.get(x["id"], x["ticker"]), "dollars": float(x["dollars"]),
                 "mult": m, "cagr": m ** (1 / y) - 1, "fam": fam.get(x["id"], "") or "unknown"})
by = {}
for b in buys:
    by.setdefault(b["fam"], []).append(b)
print(f"  {'thesis family':34s} buys  $ weighted multiple  median multiple  big wins (3x+)  lost half")
for f, bs in sorted(by.items(), key=lambda kv: -len(kv[1])):
    w = sum(b["dollars"] * b["mult"] for b in bs) / sum(b["dollars"] for b in bs)
    ms = sorted(b["mult"] for b in bs)
    print(f"  {f:34s} {len(bs):4d}  {w:18.2f}x  {ms[len(ms) // 2]:15.2f}x  {sum(m >= 3 for m in ms):14d}  {sum(m <= 0.5 for m in ms):9d}")
print("\n  by size of the purchase (share of the fund)")
for lo, hi in ((0, 0.025), (0.025, 0.04), (0.04, 1)):
    bs = []
    for b in buys:
        n = next(float(r["nav"]) for r in nav if int(r["q"]) == b["q"])
        if lo <= b["dollars"] / n < hi:
            bs.append(b)
    if bs:
        ms = sorted(b["mult"] for b in bs)
        print(f"  {100 * lo:4.1f}-{100 * hi:5.1f}% of fund: {len(bs):3d} buys, median {ms[len(ms) // 2]:.2f}x, "
              f"3x+ {sum(m >= 3 for m in ms)}, lost half {sum(m <= 0.5 for m in ms)}")
print("\n  by era of purchase")
for a, b_ in ((1, 16), (17, 32), (33, 48), (49, 59)):
    bs = [b for b in buys if a <= b["q"] <= b_]
    if bs:
        ms = sorted(b["mult"] for b in bs)
        print(f"  quarters {a:2d}-{b_:2d} ({dates[a - 1][:4]}-{dates[b_ - 1][:4]}): {len(bs):3d} buys, median {ms[len(ms) // 2]:.2f}x, "
              f"median yearly {100 * sorted(b['cagr'] for b in bs)[len(bs) // 2]:.1f}%")

print("\n== FUND vs MARKET to the last day ==")
st = json.load(open(f"{BASE}/state.json"))
hold = list(csv.DictReader(open(f"{BASE}/holdings.csv")))
final = st["cash"] + sum(float(h["units"]) * end[h["ticker"]][1] for h in hold)
cap, eq = [1.0], [1.0]
for d0, d1 in zip(dates, dates[1:] + [LAST_DAY]):
    r = con.execute(f"""
      WITH k AS (SELECT ticker, mcap FROM read_csv('data/sandbox/{d0}/key.csv', header=true)),
      p AS (SELECT ticker, date, closeadj FROM 'data/_work/px_v2.parquet' WHERE ticker IN (SELECT ticker FROM k)
              AND date BETWEEN DATE '{d0}' - INTERVAL 10 DAY AND DATE '{d1}'),
      a AS (SELECT k.*, (SELECT arg_max(closeadj, date) FROM p WHERE p.ticker = k.ticker AND date <= DATE '{d0}') p0,
                        (SELECT arg_max(closeadj, date) FROM p WHERE p.ticker = k.ticker AND date <= DATE '{d1}') p1 FROM k)
      SELECT sum(mcap * p1 / p0) / sum(mcap), avg(p1 / p0) FROM a WHERE p0 > 0 AND p1 IS NOT NULL""").fetchone()
    cap.append(cap[-1] * r[0])
    eq.append(eq[-1] * r[1])
y = yrs(dates[0], LAST_DAY)
print(f"  {dates[0]} to {LAST_DAY} ({y:.1f} years)")
print(f"  fund                       {final / 1e6:6.2f}x   {100 * ((final / 1e6) ** (1 / y) - 1):5.1f}% a year")
s0, s1 = spy_level(dates[0]), spy_level(LAST_DAY)
if s0:
    print(f"  S&P 500 (with dividends)   {s1 / s0:6.2f}x   {100 * ((s1 / s0) ** (1 / y) - 1):5.1f}% a year")
else:
    print("  S&P 500: no data yet (data/reference/spy.csv missing)")
