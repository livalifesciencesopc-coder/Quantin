"""What did the model investors' conviction buys look like at the time, vs our candidates and the universe?
Uses our own scan rows (pass 2 screens) at the last full scan on/before their buy quarter. Contains the future (3y outcome). Mac only."""
import csv, glob, datetime as dt, statistics as st, sys, duckdb
sys.path.insert(0, "research/sandbox"); from spx import spy_level
exec(open("research/sandbox/investor_check.py").read().split("runs = [")[0])  # reuses MODEL + bets query
B = "data/sandbox/runs/r2"
dates = {int(r["q"]): r["date"] for r in csv.DictReader(open(f"{B}/nav.csv"))}
full = sorted(q for q in dates if q % 2)
scan, key = {}, {}
for q in full:
    for p in glob.glob(f"{B}/q{q:02d}/agent/part_*_page_*.csv"):
        for r in csv.DictReader(open(p)): scan[(q, r["id"])] = r
    for r in csv.DictReader(open(f"data/sandbox/{dates[q]}/key.csv")): key[(q, r["ticker"])] = r["id"]
cand = []
for q in full:
    for p in glob.glob(f"{B}/q{q:02d}/in/candidates.csv"):
        for r in csv.DictReader(open(p)):
            if (q, r["id"]) in scan: cand.append((q, r["id"]))
con = duckdb.connect()
con.execute("CREATE TABLE px AS SELECT ticker,date,closeadj FROM 'data/_work/px_v2.parquet' WHERE date>=DATE '2012-03-01' AND closeadj>0")
tick = {}
for (q, t), i in key.items(): tick[(q, i)] = t
def rel3(q, i):
    d = dates[q]; t = tick.get((q, i)); d3 = str(dt.date.fromisoformat(d) + dt.timedelta(days=1095))
    if not t or d3 > "2026-11-16": return None
    a = con.execute(f"SELECT arg_max(closeadj,date) FROM px WHERE ticker=? AND date<=DATE '{d}' AND date>DATE '{d}'-INTERVAL 10 DAY", [t]).fetchone()[0]
    b = con.execute(f"SELECT arg_max(closeadj,date) FROM px WHERE ticker=? AND date<=DATE '{d3}'", [t]).fetchone()[0]
    return (b / a) / (spy_level(d3) / spy_level(d)) if a and b else None
inv = []
for b in bets:
    invn, t, nm, fq = b[0], b[1], b[2], b[3]
    qs = [q for q in full if dt.date.fromisoformat(dates[q]) <= fq and dt.date.fromisoformat(dates[q]) > fq - dt.timedelta(days=200)]
    for q in reversed(qs):
        i = key.get((q, t))
        if i and (q, i) in scan: inv.append((q, i, invn)); break
print(f"model-investor conviction buys matched to our screen rows: {len(inv)} of {len(bets)}")
allrows = list(scan.keys())
def f(x):
    try: return float(x)
    except: return None
FEAT = ["op_margin", "sales_growth_1y", "op_income_vs_prior_avg", "years_margin_10pct_plus", "ev_to_normal_op_income", "earnings_yield", "price_to_book", "price_change_1y", "price_vs_3y_high", "net_debt_to_normal_op_income"]
def meds(keys): return [st.median([v for v in (f(scan[k][c]) for k in keys) if v is not None] or [float('nan')]) for c in FEAT]
print("\nmedians at the time         " + "".join(f"{c[:12]:>13s}" for c in FEAT))
for lbl, ks in (("their conviction buys", [(q, i) for q, i, _ in inv]), ("our candidates", cand), ("whole universe", allrows)):
    print(f"{lbl:28s}" + "".join(f"{m:13.2f}" for m in meds(ks)))
def share(keys, c):
    d = {}
    for k in keys: d[scan[k][c]] = d.get(scan[k][c], 0) + 1
    return {a: f"{100*b/len(keys):.0f}%" for a, b in sorted(d.items(), key=lambda x: -x[1])[:6]}
for c in ("size", "sector", "v1_survival", "v3_not_into_slide", "p_profit_record"):
    print(f"\n{c}\n  theirs   {share([(q,i) for q,i,_ in inv], c)}\n  our cand {share(cand, c)}")
# outcomes, 3y relative to S&P (learning window only: scan date <= 2023-11)
ri = [x for x in (rel3(q, i) for q, i, _ in inv if dates[q] <= "2023-11-16") if x]
rc = [x for x in (rel3(q, i) for q, i in cand if dates[q] <= "2023-11-16") if x]
print(f"\n3y vs S&P: their buys median {st.median(ri):.2f} beat {sum(x>1 for x in ri)/len(ri):.0%} (n={len(ri)}) | our candidates median {st.median(rc):.2f} beat {sum(x>1 for x in rc)/len(rc):.0%} (n={len(rc)})")
# overlap
cs = set(cand); print("their buys that were on our candidate list at that scan:", sum((q, i) in cs for q, i, _ in inv))
