"""Top performers in our universe, 2012-03-31 to 2026-11-16, vs the S&P 500 over the same span. Contains the future. Mac only.
Start = the first full scan the company appeared in (31 Mar 2012 for companies already listed). End = 16 Nov 2026, or last trade if it stopped trading."""
import csv, glob, os, sys, tempfile, duckdb
sys.path.insert(0, "research/sandbox"); from spx import spy_level
B = "data/sandbox/runs/r2"; LAST = "2026-11-16"
dates = {int(r["q"]): r["date"] for r in csv.DictReader(open(f"{B}/nav.csv"))}
first = {}; seen = {}
for q in sorted(dates):
    if q % 2 == 0: continue
    key = {r["id"]: r for r in csv.DictReader(open(f"data/sandbox/{dates[q]}/key.csv"))}
    for p in glob.glob(f"{B}/q{q:02d}/agent/part_*_page_*.csv"):
        for r in csv.DictReader(open(p)):
            if r["id"] in key and r["id"] not in first: first[r["id"]] = (q, key[r["id"]]["ticker"], key[r["id"]]["co_name"], r["size"], r["sector"])
def ids(q, pat):
    s = set()
    for p in glob.glob(f"{B}/q{q:02d}/{pat}"): s |= {r["id"] for r in csv.DictReader(open(p))}
    return s
short = set().union(*[ids(q, "in/shortlist_*.csv") for q in dates]); cand = set().union(*[ids(q, "in/candidates.csv") for q in dates])
bought = {r["id"] for r in csv.DictReader(open(f"{B}/ledger.csv")) if r["action"] in ("BUY", "ADD")}
con = duckdb.connect(); con.execute(f"SET temp_directory='{tempfile.gettempdir()}/qd'")
con.execute("CREATE TABLE f(id VARCHAR, ticker VARCHAR, d DATE)")
con.executemany("INSERT INTO f VALUES (?,?,?)", [(i, v[1], dates[v[0]]) for i, v in first.items()])
con.execute(f"CREATE TABLE px AS SELECT p.ticker,p.date,p.closeadj FROM 'data/_work/px_v2.parquet' p WHERE p.ticker IN (SELECT ticker FROM f) AND date>=DATE '2012-03-01' AND date<=DATE '{LAST}' AND closeadj>0")
res = con.execute("""SELECT f.id, f.d,
  (SELECT arg_max(closeadj,date) FROM px WHERE px.ticker=f.ticker AND date<=f.d AND date>f.d-INTERVAL 10 DAY) s,
  (SELECT arg_max(closeadj,date) FROM px WHERE px.ticker=f.ticker) e,
  (SELECT max(date) FROM px WHERE px.ticker=f.ticker) ed FROM f""").fetchall()
rows = []
for i, d, s, e, ed in res:
    if not s or not e: continue
    q, t, nm, size, sec = first[i]
    spx = spy_level(str(ed)) / spy_level(str(d))
    stage = "bought" if i in bought else "PM list" if i in cand else "shortlisted" if i in short else "not shortlisted"
    rows.append((e / s, spx, t, nm, str(d), str(ed), size, sec, stage))
rows.sort(reverse=True)
with open("data/sandbox/top_performers.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["rank", "ticker", "company", "from", "to", "gain_x", "spx_gain_x", "vs_spx_x", "size_then", "sector", "pass2_stage"])
    for k, (m, spx, t, nm, d, ed, size, sec, st) in enumerate(rows[:300], 1): w.writerow([k, t, nm, d, ed, round(m, 1), round(spx, 2), round(m / spx, 1), size, sec, st])
for k, (m, spx, t, nm, d, ed, size, sec, st) in enumerate(rows[:100], 1):
    print(f"{k}|{t}|{nm[:30]}|{d[:7]}|{ed[:7] if ed < '2026-11-01' else 'now'}|{m:.1f}|{spx:.1f}|{m/spx:.1f}|{size}|{st}")
print("companies:", len(rows))
