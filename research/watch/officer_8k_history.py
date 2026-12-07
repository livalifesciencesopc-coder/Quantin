#!/usr/bin/env python3
"""Overnight job: read every 8-K that reported an officer change (item 5.02) from 2011 to 2018 for the companies in our screens and record
whether it was about the chief executive. This lets us test 'new chief executive' as a trigger on history. Standard library only; can be stopped
and restarted (it skips what is done).   cd ~/quantin && SEC_UA="Your Name you@example.com" python3 research/watch/officer_8k_history.py"""
import csv, os, re, ssl, sys, time, html, urllib.request, urllib.error
try:
    import certifi; CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); H = os.path.join(ROOT, "data/watch/history")
UA = os.environ.get("SEC_UA", "").strip()
if not UA: sys.exit("Set SEC_UA first")
todo = list(csv.DictReader(open(os.path.join(H, "officer_8k_todo.csv")))); out = os.path.join(H, "officer_8k_results.csv")
done = {r["accession"] for r in csv.DictReader(open(out))} if os.path.exists(out) else set()
IN = r"(appoint|named|elect|promot|succeed|will become|has become|to serve as|will serve as)"; OUT = r"(resign|retire|step(?:ped|s|ping)? down|terminat|depart|separat|ceas)"
CEO = r"(chief executive officer|\bCEO\b)"
P_IN = re.compile(rf"(?is){IN}.{{0,140}}?\bas\b[^.;]{{0,60}}{CEO}")
P_OUT = re.compile(rf"(?is){OUT}.{{0,140}}?\b(?:as|of)\b[^.;]{{0,60}}{CEO}|{CEO}[^;]{{0,80}}?{OUT}")
def get(url):
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"}), timeout=60, context=CTX) as r: return r.read(3_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            err = e
            if e.code == 404: raise
            time.sleep(90 if e.code in (403, 429) else 5 + 5 * k)
        except Exception as e: err = e; time.sleep(5 + 5 * k)
    raise err
f = open(out, "a", newline=""); w = csv.writer(f)
if not done: w.writerow(["cik", "accession", "filed", "ceo_in", "ceo_out", "chars", "snippet"])
n = ok = ceo = 0; t0 = time.time()
for r in todo:
    if r["accession"] in done: continue
    n += 1; acc = r["accession"]
    try:
        sub = get(f"https://www.sec.gov/Archives/edgar/data/{int(float(r['cik']))}/{acc.replace('-', '')}/{acc}.txt")
        m = re.search(r"(?s)<DOCUMENT>\s*<TYPE>8-K.*?<TEXT>(.*?)</TEXT>", sub); doc = m.group(1) if m else sub[:400000]
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", doc)))
        i = txt.find("5.02"); body = txt[i:] if i >= 0 else txt
        a = P_IN.search(body); b = P_OUT.search(body); hit = a or b
        w.writerow([r["cik"], acc, r["filed"], int(bool(a)), int(bool(b)), len(txt), (hit.group(0)[:300] if hit else "")]); ok += 1; ceo += bool(hit)
    except Exception as e:
        w.writerow([r["cik"], acc, r["filed"], "", "", 0, f"ERR {type(e).__name__}"])
    if n % 200 == 0:
        f.flush(); el = time.time() - t0; left = len(todo) - len(done) - n
        print(f"{n} read this run ({ok} ok, {ceo} about the chief executive); {left} left; about {left * el / n / 3600:.1f} hours to go", flush=True)
    time.sleep(0.11)
f.close(); print(f"finished: {n} read, {ok} ok, {ceo} about the chief executive. Results in {out}")
