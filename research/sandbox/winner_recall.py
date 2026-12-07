"""Which forwarding rules get the 5x winners (groups A and B of the missed-winners review) in front of the PM,
and at what cost in companies per scan? Learning window scans only (to 2023). Contains the future. Mac only."""
import csv, glob, tempfile, duckdb
B = "data/sandbox/runs/r2"; LAST = "2026-11-16"
dates = {int(r["q"]): r["date"] for r in csv.DictReader(open(f"{B}/nav.csv"))}
scans = [q for q in sorted(dates) if q % 2 and dates[q] <= "2023-11-16"]
F = ["v1_survival", "v2_no_hot_without_profit", "v3_not_into_slide", "v4_no_debt_cyclical_slide"]
rows = []
for q in scans:
    key = {r["id"]: r["ticker"] for r in csv.DictReader(open(f"data/sandbox/{dates[q]}/key.csv"))}
    cand = {r["id"] for r in csv.DictReader(open(f"{B}/q{q:02d}/in/candidates.csv"))}
    for p in glob.glob(f"{B}/q{q:02d}/agent/part_*_page_*.csv"):
        for r in csv.DictReader(open(p)):
            if r["id"] in key: r["q"] = q; r["t"] = key[r["id"]]; r["cand"] = r["id"] in cand; rows.append(r)
con = duckdb.connect(); con.execute(f"SET temp_directory='{tempfile.gettempdir()}/qd'")
con.execute("CREATE TABLE t(ticker VARCHAR)"); con.executemany("INSERT INTO t VALUES (?)", [(x,) for x in {r['t'] for r in rows}])
con.execute(f"CREATE TABLE px AS SELECT p.ticker,p.date,p.closeadj FROM 'data/_work/px_v2.parquet' p JOIN t USING(ticker) WHERE date>=DATE '2012-03-01' AND date<=DATE '{LAST}' AND closeadj>0")
end = dict(con.execute("SELECT ticker, arg_max(closeadj,date) FROM px GROUP BY 1").fetchall())
start = {}
for q in scans:
    for a, c in con.execute(f"SELECT ticker, arg_max(closeadj,date) FROM px WHERE date<=DATE '{dates[q]}' AND date>DATE '{dates[q]}'-INTERVAL 10 DAY GROUP BY 1").fetchall(): start[(q, a)] = c
def f(x):
    try: return float(x)
    except: return None
for r in rows:
    s = start.get((r["q"], r["t"])); e = end.get(r["t"])
    r["m"] = e / s if s and e else None
    r["veto"] = any(r[x] != "true" for x in F)
    for c in ("op_margin", "sales_growth_1y", "op_income_vs_prior_avg", "years_margin_10pct_plus", "ev_to_normal_op_income", "price_change_1y", "price_vs_3y_high", "earnings_yield"): r["_"+c] = f(r[c])
rows = [r for r in rows if r["m"] is not None]
win_ids = {r["id"] for r in rows if r["m"] >= 5}
winrows = [r for r in rows if r["m"] >= 5]
# A/B winners = winners never on a candidate list in a winning scan
caught = {r["id"] for r in winrows if r["cand"]}
ab = win_ids - caught
print(f"learning-window scans: {len(scans)}; rows {len(rows)}; 5x winners {len(win_ids)}; never sent to PM in a winning scan (A+B): {len(ab)}")
g = lambda r, k, d=0: r[k] if r[k] is not None else d
RULES = {
 "large company (any)":                lambda r: r["size"] == "large",
 "large, passes vetoes":               lambda r: r["size"] == "large" and not r["veto"],
 "durable: margin 15%+ & 3+ yrs 10%+": lambda r: g(r,"_op_margin") >= .15 and g(r,"_years_margin_10pct_plus") >= 3,
 "growing: sales 15%+ & op inc >= avg":lambda r: g(r,"_sales_growth_1y") >= .15 and g(r,"_op_income_vs_prior_avg") >= 1,
 "fast growth: sales 25%+":            lambda r: g(r,"_sales_growth_1y") >= .25,
 "recovering: op inc 1.5x+ prior avg": lambda r: g(r,"_op_income_vs_prior_avg") >= 1.5,
 "profitable & growing 10%+":          lambda r: g(r,"_op_margin") > 0 and g(r,"_sales_growth_1y") >= .10,
 "price up 30%+ in a year":            lambda r: g(r,"_price_change_1y") >= .3,
 "beaten down: 50%+ below 3y high":    lambda r: g(r,"_price_vs_3y_high") <= -.5,
 "growing & reasonably priced (EV<=30)":lambda r: g(r,"_sales_growth_1y") >= .10 and g(r,"_op_margin") > .05 and 0 < g(r,"_ev_to_normal_op_income",999) <= 30,
}
n_scans = len(scans)
print(f"\n{'forward to PM if...':40s} {'per scan':>9s} {'A+B winners caught':>20s} {'5x rate':>8s} {'halved':>7s}")
base = sum(r["m"] >= 5 for r in rows) / len(rows); bh = sum(r["m"] <= .5 for r in rows) / len(rows)
print(f"{'(everything, base rate)':40s} {len(rows)/n_scans:9.0f} {len(ab):>12d} (100%) {base:8.1%} {bh:7.1%}")
cur = [r for r in rows if r["cand"]]
print(f"{'(current candidate list)':40s} {len(cur)/n_scans:9.0f} {'-':>20s} {sum(r['m']>=5 for r in cur)/len(cur):8.1%} {sum(r['m']<=.5 for r in cur)/len(cur):7.1%}")
sel = {}
for name, fn in RULES.items():
    s = [r for r in rows if fn(r)]; sel[name] = s
    got = {r["id"] for r in s if r["m"] >= 5} & ab
    if not s: print(name,'no rows'); continue
    print(f"{name:40s} {len(s)/n_scans:9.0f} {len(got):12d} ({len(got)/len(ab):3.0%}) {sum(r['m']>=5 for r in s)/len(s):8.1%} {sum(r['m']<=.5 for r in s)/len(s):7.1%}")
combo = lambda r: RULES["large company (any)"](r) or RULES["durable: margin 15%+ & 3+ yrs 10%+"](r) or RULES["growing: sales 15%+ & op inc >= avg"](r)
s = [r for r in rows if combo(r)]; got = {r["id"] for r in s if r["m"] >= 5} & ab
print(f"{'COMBO large OR durable OR growing':40s} {len(s)/n_scans:9.0f} {len(got):12d} ({len(got)/len(ab):3.0%}) {sum(r['m']>=5 for r in s)/len(s):8.1%} {sum(r['m']<=.5 for r in s)/len(s):7.1%}")
# what is left over: winners no rule catches
left = ab - {r["id"] for r in rows if any(fn(r) for fn in RULES.values()) and r["m"] >= 5}
lr = [r for r in winrows if r["id"] in left]
from collections import Counter
print(f"\nA+B winners caught by NO rule above: {len(left)}; sizes {Counter(r['size'] for r in lr)}; median op margin {sorted(g(r,'op_mar') for r in lr)[len(lr)//2]:.2f}")
