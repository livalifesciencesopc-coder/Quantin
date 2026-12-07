#!/usr/bin/env python3
"""Count how often each term in data/watch/terms.txt appears, quarter by quarter, in company filings (SEC full-text search: 10-K, 10-Q, 8-K)
and in research papers (arXiv). A term whose count is climbing fast is a candidate theme; it still needs measured demand before it counts.
Run in Terminal on the Mac (needs internet; standard library only):
    cd ~/quantin && SEC_UA="Your Name you@example.com" python3 research/watch/term_counts.py [quarters=8] [max_terms] [noarxiv]
Writes data/watch/term_counts.csv (term, quarter, sec_filings, arxiv_papers) and prints the fastest risers."""
import csv, json, os, re, ssl, sys, time, urllib.request, urllib.parse, datetime as dt
try:
    import certifi; CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); W = os.path.join(ROOT, "data/watch")
UA = os.environ.get("SEC_UA", "").strip()
if not UA: sys.exit('Set SEC_UA first, e.g.  SEC_UA="Your Name you@example.com" python3 research/watch/term_counts.py')
args = [a for a in sys.argv[1:] if a != "noarxiv"]; ARXIV = "noarxiv" not in sys.argv
NQ = int(args[0]) if args else 8; MAXT = int(args[1]) if len(args) > 1 else 10**9
terms = [l.strip() for l in open(os.path.join(W, "terms.txt")) if l.strip() and not l.startswith("#")][:MAXT]
def get(url):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=45, context=CTX) as r: return r.read().decode("utf-8", "replace")
        except Exception as e: err = e; time.sleep(2 + 3 * k)
    raise err
today = dt.date.today(); y, q = today.year, (today.month - 1) // 3   # last completed quarter
quarters = []
for _ in range(NQ):
    if q == 0: y, q = y - 1, 4
    a = dt.date(y, 3 * q - 2, 1); b = (dt.date(y + (q == 4), (3 * q) % 12 + 1, 1) - dt.timedelta(days=1)); quarters.append((f"{y}Q{q}", a, b)); q -= 1
quarters.reverse(); out = []
for t in terms:
    row = []
    for name, a, b in quarters:
        sec = arx = ""
        try:
            j = json.loads(get("https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode({"q": f'"{t}"', "dateRange": "custom", "startdt": a.isoformat(), "enddt": b.isoformat(), "forms": "10-K,10-Q,8-K"})))
            sec = j["hits"]["total"]["value"]
        except Exception as e: sec = f"ERR {type(e).__name__}"
        time.sleep(0.15)
        if ARXIV:
            try:
                x = get("http://export.arxiv.org/api/query?" + urllib.parse.urlencode({"search_query": f'all:"{t}" AND submittedDate:[{a:%Y%m%d}0000 TO {b:%Y%m%d}2359]', "max_results": 1}))
                m = re.search(r"<opensearch:totalResults[^>]*>(\d+)<", x); arx = int(m.group(1)) if m else "ERR parse"
            except Exception as e: arx = f"ERR {type(e).__name__}"
            time.sleep(3.1)
        out.append(dict(term=t, quarter=name, sec_filings=sec, arxiv_papers=arx)); row.append((sec, arx))
    print(f"{t:30s} filings: " + " ".join(f"{str(s):>6s}" for s, _ in row) + ("   papers: " + " ".join(f"{str(x):>5s}" for _, x in row) if ARXIV else ""), flush=True)
with open(os.path.join(W, "term_counts.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["term", "quarter", "sec_filings", "arxiv_papers"]); w.writeheader(); w.writerows(out)
def growth(t, k):
    v = [r[k] for r in out if r["term"] == t and isinstance(r[k], int)]
    return (sum(v[-4:]) / max(1, sum(v[-8:-4]))) if len(v) >= 8 and sum(v[-8:-4]) >= 20 else None
g = sorted(((growth(t, "sec_filings"), t) for t in terms if growth(t, "sec_filings")), reverse=True)
print("\nfilings mentioning the term, last 4 quarters vs the 4 before (needs 8 quarters):"); [print(f"  {t:30s} x{v:.2f}") for v, t in g]
print(f"saved {os.path.join(W, 'term_counts.csv')}")
