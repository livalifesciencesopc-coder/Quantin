"""Missed-winners review: every company that rose MULT x or more after a full scan, traced through
screen -> rulebook flags -> analyst shortlist -> candidate list -> PM notes -> bought.
Plus every buy that lost half. Contains the future. NEVER show to the decision AI.
Run from ~/quantin:  python research/sandbox/missed_winners.py <run> [mult]
"""
import csv, glob, os, sys, tempfile, statistics as st
import duckdb
RUN = sys.argv[1]; MULT = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
REL = len(sys.argv) > 3 and sys.argv[3] == "rel"   # MULT then means: x times the S&P 500 over the same period
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from spx import spy_level
BASE = f"data/sandbox/runs/{RUN}"; LAST = "2026-11-16"
nav = list(csv.DictReader(open(f"{BASE}/nav.csv"))); dates = {int(r["q"]): r["date"] for r in nav}
cashpct = {int(r["q"]): float(r["cash"]) / float(r["nav"]) for r in nav}
FLAGS = ["v1_survival", "v2_no_hot_without_profit", "v3_not_into_slide", "v4_no_debt_cyclical_slide", "p_profit_record"]
FEAT = ["op_margin", "sales_growth_1y", "op_income_vs_prior_avg", "ev_to_normal_op_income", "earnings_yield", "price_change_1y", "years_margin_10pct_plus"]
scan = {}   # (q,id) -> row
key = {}
for q in sorted(dates):
    if q % 2 == 0: continue
    for p in glob.glob(f"{BASE}/q{q:02d}/agent/part_*_page_*.csv"):
        for r in csv.DictReader(open(p)): scan[(q, r["id"])] = r
    for r in csv.DictReader(open(f"data/sandbox/{dates[q]}/key.csv")): key[(q, r["id"])] = r
def ids_in(q, pat):
    s = set()
    for p in glob.glob(f"{BASE}/q{q:02d}/in/{pat}"):
        for r in csv.DictReader(open(p)): s.add(r["id"])
    return s
short = {q: ids_in(q, "shortlist_*.csv") for q in dates}
cand = {q: ids_in(q, "candidates.csv") for q in dates}
notes = {q: (open(f"{BASE}/q{q:02d}/in/pm_notes.md").read() if os.path.exists(f"{BASE}/q{q:02d}/in/pm_notes.md") else "") for q in dates}
ledger = list(csv.DictReader(open(f"{BASE}/ledger.csv")))
bought = {}
for x in ledger:
    if x["action"] in ("BUY", "ADD"): bought.setdefault(x["id"], []).append(x)
# prices: price at scan date (asof) and at last day (or last trade)
tick = sorted({k["ticker"] for k in key.values()})
con = duckdb.connect(); con.execute(f"SET temp_directory='{os.path.join(tempfile.gettempdir(),'quantin_duckdb')}'")
con.execute("CREATE TABLE t(ticker VARCHAR)"); con.executemany("INSERT INTO t VALUES (?)", [(t,) for t in tick])
con.execute(f"CREATE TABLE px AS SELECT p.ticker, p.date, p.closeadj FROM 'data/_work/px_v2.parquet' p JOIN t USING(ticker) WHERE p.date >= DATE '2012-03-01' AND p.date <= DATE '{LAST}' AND closeadj > 0")
end = {a: (str(b), c) for a, b, c in con.execute("SELECT ticker, max(date), arg_max(closeadj,date) FROM px GROUP BY 1").fetchall()}
start = {}
for q in sorted(dates):
    if q % 2 == 0: continue
    for a, c in con.execute(f"SELECT ticker, arg_max(closeadj,date) FROM px WHERE date <= DATE '{dates[q]}' AND date > DATE '{dates[q]}' - INTERVAL 10 DAY GROUP BY 1").fetchall():
        start[(q, a)] = c
fwd = {}
for (q, i), k in key.items():
    if (q, i) not in scan: continue
    t = k["ticker"]
    if (q, t) in start and t in end:
        fwd[(q, i)] = end[t][1] / start[(q, t)]
        if REL: fwd[(q, i)] /= spy_level(end[t][0]) / spy_level(dates[q])
# per company: scans where it went on to MULT x
win = {}
for (q, i), m in fwd.items():
    if m >= MULT: win.setdefault(i, []).append(q)
def stage(i, qs):
    if i in bought: return "E bought"
    if any(i in cand[q] for q in qs): return "D candidate, PM passed"
    if any(i in short[q] for q in qs): return "C shortlisted, cut at merge"
    if any(all(scan[(q, i)][f] == "true" for f in FLAGS[:4]) for q in qs): return "B passed vetoes, analyst skipped"
    return "A failed a veto every time"
def num(v):
    try: return float(v)
    except: return None
print(f"== {RUN}: companies that rose {MULT:g}x+ {'the S&P 500 ' if REL else ''}from a full scan to {LAST} ==")
print(f"scans: {sum(1 for q in dates if q%2)}; companies seen: {len({i for _,i in scan})}; winners: {len(win)}")
groups = {}
for i, qs in win.items(): groups.setdefault(stage(i, sorted(qs)), []).append(i)
for g in sorted(groups): print(f"  {g:36s} {len(groups[g]):4d}")
# which veto blocked group A
print("\n-- A: which veto failed at the first winning scan --")
cnt = {}
for i in groups.get("A failed a veto every time", []):
    q = min(win[i]); r = scan[(q, i)]
    for f in FLAGS[:4]:
        if r[f] != "true": cnt[f] = cnt.get(f, 0) + 1
print("  ", cnt)
print("\n-- features at first winning scan: winners by stage vs whole universe (medians) --")
allrows = [scan[k] for k in fwd]
def med(rows, f):
    v = [num(r[f]) for r in rows if num(r[f]) is not None]; return st.median(v) if v else None
hdr = "  " + f"{'group':36s}" + "".join(f"{f[:14]:>15s}" for f in FEAT); print(hdr)
def line(lbl, rows): print("  " + f"{lbl:36s}" + "".join(f"{(med(rows,f) if med(rows,f) is not None else float('nan')):15.2f}" for f in FEAT))
line("universe (all scan rows)", allrows)
for g in sorted(groups): line(g, [scan[(min(win[i]), i)] for i in groups[g]])
print("\n-- sector / size of winners vs universe --")
def share(rows, f):
    c = {}
    for r in rows: c[r[f]] = c.get(r[f], 0) + 1
    n = len(rows); return {k: round(100*v/n) for k, v in sorted(c.items(), key=lambda x: -x[1])[:6]}
print("  winners sector %", share([scan[(min(w), i)] for i, w in win.items()], "sector"))
print("  universe sector %", share(allrows, "sector"))
print("  winners size %", share([scan[(min(w), i)] for i, w in win.items()], "size"))
print("  universe size %", share(allrows, "size"))
print("\n-- B/C/D detail (largest multiples first) --")
rows = []
for g in ("B passed vetoes, analyst skipped", "C shortlisted, cut at merge", "D candidate, PM passed"):
    for i in groups.get(g, []):
        q = min(win[i]); k = key[(q, i)]; r = scan[(q, i)]
        best = max(fwd[(qq, i)] for qq in win[i])
        nshort = sum(i in short[qq] for qq in dates); ncand = sum(i in cand[qq] for qq in dates); nnote = sum(i in notes[qq] for qq in dates)
        fullcash = sum(1 for qq in dates if i in cand[qq] and cashpct[qq] < 0.02)
        rows.append((best, g[0], k["ticker"], k["co_name"][:28], dates[q], r["op_margin"], r["sales_growth_1y"], r["ev_to_normal_op_income"], nshort, ncand, nnote, fullcash))
for x in sorted(rows, reverse=True)[:60]:
    print("  {:6.1f}x {} {:6s} {:28s} first {} margin {:>5} growth {:>5} ev/norm {:>6}  shortlisted {:2d} cand {:2d} notes {:2d} cand-while-no-cash {:2d}".format(*x))
print("\n-- A detail: blocked by a veto (largest multiples first) --")
ra = []
for i in groups.get("A failed a veto every time", []):
    q = min(win[i]); k = key[(q, i)]; r = scan[(q, i)]
    ra.append((max(fwd[(qq, i)] for qq in win[i]), k["ticker"], k["co_name"][:28], dates[q], r["size"], r["op_margin"], r["sales_growth_1y"], ",".join(f[:2].upper() for f in FLAGS[:4] if r[f] != "true")))
for x in sorted(ra, reverse=True)[:40]: print("  {:6.1f}x {:6s} {:28s} first {} {:5s} margin {:>5} growth {:>5} failed {}".format(*x))
print("\n-- E caught: how big we bought them --")
for i in groups.get("E bought", []):
    b = bought[i]; tot = sum(float(x["dollars"]) for x in b)
    print(f"  {key[(min(win[i]), i)]['ticker']:6s} {key[(min(win[i]), i)]['co_name'][:28]:28s} buys {len(b)}  ${tot:>10,.0f}  first {b[0]['date']}")
print("\n== buys that lost half or more (to last day / last trade) ==")
for x in ledger:
    if x["action"] != "BUY": continue
    t = x["ticker"]; m = end[t][1] / float(x["price_adj"]) if t in end else None
    if m is not None and m < 0.5:
        print(f"  {m:5.2f}x {x['date']} {t:6s} ${float(x['dollars']):>9,.0f} | {x['reason'][:150]}")
