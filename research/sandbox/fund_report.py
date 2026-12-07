"""Report for a run with yearly new money (pass 3 on): fund vs the same money put into the S&P 500 on the same dates.
Contains the future relative to the run's current quarter (positions are valued at the latest prepared quarter only).
NEVER show to the decision AI. Run from ~/quantin: python research/sandbox/fund_report.py <run>"""
import csv, json, os, sys, datetime as dt, duckdb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from spx import spy_level
RUN = sys.argv[1]; BASE = f"data/sandbox/runs/{RUN}"; CFG = json.load(open(f"{BASE}/config.json"))
PX = CFG.get("px", "data/_work/px_v2.parquet"); ROOT = CFG.get("screen_root", "data/sandbox")
nav = list(csv.DictReader(open(f"{BASE}/nav.csv"))); d0 = nav[0]["date"]
flows = []; prev = 0.0
for r in nav:
    p = float(r.get("paid_in") or 1e6)
    if p > prev: flows.append((r["date"], p - prev)); prev = p
yr = lambda a, b: (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days / 365.25
def irr(fl, final, end):
    lo, hi = -0.9, 3.0
    for _ in range(80):
        r = (lo + hi) / 2; v = sum(f * (1 + r) ** yr(d, end) for d, f in fl if d <= end)
        lo, hi = (r, hi) if v < final else (lo, r)
    return r
spx_val = lambda end: sum(f * spy_level(end) / spy_level(d) for d, f in flows if d <= end)
print("date         paid in     fund   same money in S&P 500   cash  holdings")
for r in nav:
    if r["date"][5:7] == "12" or r is nav[-1]:
        print(f"{r['date']}  ${float(r.get('paid_in') or 1e6)/1e6:5.1f}m  ${float(r['nav'])/1e6:6.2f}m  ${spx_val(r['date'])/1e6:6.2f}m               {100*float(r['cash'])/float(r['nav']):3.0f}%  {r['holdings']}")
end = nav[-1]["date"]
if yr(d0, end) >= 1:
    print(f"\nyearly return on the money paid in, to {end}: fund {irr(flows, float(nav[-1]['nav']), end):.1%}, S&P 500 {irr(flows, spx_val(end), end):.1%}")
ledger = list(csv.DictReader(open(f"{BASE}/ledger.csv"))) if os.path.exists(f"{BASE}/ledger.csv") else []
names = {}
for r in nav:
    kp = f"{ROOT}/{r['date']}/key.csv"
    if os.path.exists(kp):
        for k in csv.DictReader(open(kp)): names.setdefault(k["id"], k["co_name"])
pos = {}
for x in ledger:
    p = pos.setdefault(x["id"], {"t": x["ticker"], "cost": 0.0, "back": 0.0, "units": 0.0, "first": x["date"], "state": "held"})
    if x["action"] in ("BUY", "ADD"): p["cost"] += float(x["dollars"]); p["units"] += float(x["units"])
    else: p["back"] += float(x["dollars"]); p["units"] -= float(x["units"]); p["state"] = x["action"].lower() + " " + x["date"]
if pos:
    tick = ",".join("'" + p["t"] + "'" for p in pos.values())
    last = dict(duckdb.sql(f"SELECT ticker, arg_max(closeadj, date) FROM '{PX}' WHERE ticker IN ({tick}) AND date <= DATE '{end}' GROUP BY 1").fetchall())
    rows = sorted(((p["back"] + max(p["units"], 0) * last.get(p["t"], 0)) / p["cost"], names.get(i, p["t"]), p) for i, p in pos.items())
    print(f"\npositions ({len(rows)}), best first, valued at {end}")
    for m, nm, p in reversed(rows):
        print(f"  {m:6.2f}x  {nm[:34]:34s} first bought {p['first']}  put in ${p['cost']:>10,.0f}  {p['state'] if p['units'] < 1e-9 else 'held'}")
