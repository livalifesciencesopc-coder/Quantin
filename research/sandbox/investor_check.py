"""Did our fund find the best conviction buys of the investors we model? Contains the future (Mac only).
Run from ~/quantin: python research/sandbox/investor_check.py"""
import csv, glob, os, datetime as dt, duckdb
MODEL = ["Warren Buffett / Berkshire Hathaway", "Charlie Munger / Daily Journal", "Mohnish Pabrai / Dalal Street",
         "Li Lu / Himalaya Capital", "Seth Klarman / Baupost", "Howard Marks / Oaktree", "Chuck Akre / Akre Capital",
         "Tom Russo / Gardner Russo & Quinn", "Terry Smith / Fundsmith", "Tom Gayner / Markel", "Guy Spier / Aquamarine",
         "Ruane Cunniff (Sequoia Fund)", "Prem Watsa / Fairfax", "Mason Hawkins / Southeastern (Longleaf)", "Tweedy Browne", "Wally Weitz / Weitz"]
lst = ",".join("'" + m.replace("'", "''") + "'" for m in MODEL)
bets = duckdb.sql(f"""SELECT investor, ticker, name, first_q, peak_weight, buy_px, today_px, ret_if_held, ret, still_held, is_adr
  FROM 'data/ledger_positions.parquet' WHERE investor IN ({lst}) AND buy_date_known AND NOT coalesce(bought_near_listing,false)
  AND first_q BETWEEN DATE '2012-01-01' AND DATE '2023-12-31' AND peak_weight >= 0.05 AND ticker IS NOT NULL
  ORDER BY ret_if_held DESC NULLS LAST""").fetchall()
runs = ["r1", "r2"]
con = duckdb.connect()
tk = sorted({b[1] for b in bets})
con.execute("CREATE TABLE t(ticker VARCHAR)"); con.executemany("INSERT INTO t VALUES (?)", [(x,) for x in tk])
con.execute("CREATE TABLE px AS SELECT p.ticker,p.date,p.closeadj FROM 'data/_work/px_v2.parquet' p JOIN t USING(ticker) WHERE closeadj>0 AND date<=DATE '2026-11-16'")
def mult(t, fq):
    a = con.execute("SELECT avg(closeadj) FROM px WHERE ticker=? AND date>CAST(? AS DATE) - INTERVAL 92 DAY AND date<=CAST(? AS DATE)", [t, fq, fq]).fetchone()[0]
    b = con.execute("SELECT arg_max(closeadj,date) FROM px WHERE ticker=?", [t]).fetchone()[0]
    return b / a if a and b else None
bets = sorted([(*b[:7], mult(b[1], b[3]), *b[8:]) for b in bets], key=lambda b: -(b[7] or 0))
dates = {}
for r in csv.DictReader(open("data/sandbox/runs/r2/nav.csv")): dates[int(r["q"])] = r["date"]
tick2id = {}
for q, d in dates.items():
    for r in csv.DictReader(open(f"data/sandbox/{d}/key.csv")): tick2id[(q, r["ticker"])] = r["id"]
def load(run):
    B = f"data/sandbox/runs/{run}"; S = {}
    for q in dates:
        s = {"screen": set(), "short": set(), "cand": set(), "notes": ""}
        for p in glob.glob(f"{B}/q{q:02d}/agent/part_*_page_*.csv"):
            for r in csv.DictReader(open(p)): s["screen"].add(r["id"])
        for p in glob.glob(f"{B}/q{q:02d}/agent/candidates.csv"):   # light quarters: candidates given to PM
            for r in csv.DictReader(open(p)): s["screen"].add(r["id"]); s["cand"].add(r["id"])
        for p in glob.glob(f"{B}/q{q:02d}/in/shortlist_*.csv"):
            for r in csv.DictReader(open(p)): s["short"].add(r["id"])
        for p in glob.glob(f"{B}/q{q:02d}/in/candidates.csv"):
            for r in csv.DictReader(open(p)): s["cand"].add(r["id"])
        if os.path.exists(f"{B}/q{q:02d}/in/pm_notes.md"): s["notes"] = open(f"{B}/q{q:02d}/in/pm_notes.md").read()
        S[q] = s
    led = list(csv.DictReader(open(f"{B}/ledger.csv")))
    return S, led
data = {r: load(r) for r in runs}
def window(fq):  # our quarters from 4 quarters before to 4 after the investor's buy quarter
    return [q for q, d in dates.items() if dt.date.fromisoformat(d) >= fq - dt.timedelta(days=370) and dt.date.fromisoformat(d) <= fq + dt.timedelta(days=370)]
print(f"{len(bets)} conviction buys (5%+ of book at peak, 2012-2023, buy date known) by {len(MODEL)} model investors")
print("multiple = buy quarter avg price to today if never sold; status per run in the +-1 year window around their buy")
seen = set(); out = []
for inv, t, nm, fq, pw, bp, tp, rih, ret, held, adr in bets:
    if t in seen: continue
    seen.add(t)
    ws = window(fq); row = [f"{(rih or 0):6.1f}x", inv.split("/")[0].strip()[:16], t, (nm or "")[:24], str(fq), f"{pw:4.0%}"]
    for run in runs:
        S, led = data[run]; ids = {tick2id.get((q, t)) for q in ws} - {None}
        if not ids: row.append("not in data"); continue
        b = [x for x in led if x["ticker"] == t and x["action"] in ("BUY", "ADD")]
        if b: st_ = f"BOUGHT {b[0]['date'][:7]}"
        elif any(i in S[q]["cand"] for q in ws for i in ids): st_ = "candidate" + (" +notes" if any(i in S[q]["notes"] for q in ws for i in ids) else "")
        elif any(i in S[q]["short"] for q in ws for i in ids): st_ = "shortlisted"
        elif any(i in S[q]["screen"] for q in ws for i in ids): st_ = "screened only"
        else: st_ = "not screened"
        row.append(st_)
    out.append(row)
for r in out: print("  " + " | ".join(r))
from collections import Counter
for i, run in enumerate(runs):
    c = Counter(r[6 + i].split(" ")[0] for r in out); print(run, dict(c))
    top = [r for r in out if float(r[0][:-1]) >= 3]
    c3 = Counter(r[6 + i].split(" ")[0] for r in top); print(f"  {run} among the {len(top)} that went 3x+:", dict(c3))
