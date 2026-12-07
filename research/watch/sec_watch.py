#!/usr/bin/env python3
"""Watch SEC filings for every company on data/watch/watchlist.csv and flag the events our tests say matter.
Run in Terminal on the Mac (needs internet; standard library only):
    cd ~/quantin && SEC_UA="Your Name you@example.com" python3 research/watch/sec_watch.py [days_back=120] [max_companies]
Writes data/watch/sec_events.csv (one row per flagged filing) and data/watch/sec_summary.csv (one row per company).
Flags: good signs  = restructuring (8-K 2.05), new chief executive (8-K 5.02 whose text names the CEO), insider open-market buying (Form 4 code P)
       warnings    = late report notice, restatement or auditor change, share sale filing, many material agreements, acquisition completed
       context     = results (2.02), active 5% holder (13D), passive 5% holder (13G)"""
import csv, json, os, re, ssl, sys, time, html, urllib.request, datetime as dt
try:
    import certifi; CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); W = os.path.join(ROOT, "data/watch")
UA = os.environ.get("SEC_UA", "").strip()
if not UA: sys.exit('Set SEC_UA first, e.g.  SEC_UA="Your Name you@example.com" python3 research/watch/sec_watch.py')
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 120; LIMIT = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
SINCE = (dt.date.today() - dt.timedelta(days=DAYS)).isoformat()
def get(url, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"}), timeout=45, context=CTX) as r: return r.read().decode("utf-8", "replace")
        except Exception as e: err = e; time.sleep(1.5 + 2 * k)
    raise err
def flags(form, items):
    f = []; it = items or ""
    if form.startswith("8-K"):
        for code, name in (("5.02", "officer_change"), ("2.05", "restructuring"), ("1.01", "agreement"), ("2.01", "acquisition_done"), ("2.02", "results"), ("2.06", "write_down"), ("4.02", "restatement"), ("4.01", "auditor_change")):
            if code in it: f.append(name)
    if form in ("NT 10-K", "NT 10-Q"): f.append("late_report")
    if form in ("S-3", "S-3ASR", "424B5", "S-1"): f.append("share_sale")
    if form in ("SC 13D", "SCHEDULE 13D"): f.append("active_holder")
    if form in ("SC 13G", "SCHEDULE 13G"): f.append("passive_holder")
    if form == "4": f.append("insider_form")
    return f
CEO = re.compile(r"(?is)(appoint|named|elect|promot|succeed|will become|to serve as|will serve as|resign|retire|step(?:ped|s|ping)? down|terminat|depart).{0,140}?\b(?:as|of)\b[^.;]{0,60}(chief executive officer|\bCEO\b)")
def text_of(doc): return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", doc)))
rows = list(csv.DictReader(open(os.path.join(W, "watchlist.csv"))))[:LIMIT]
seen = set()
ev_path = os.path.join(W, "sec_events.csv")
if os.path.exists(ev_path): seen = {r["accession"] for r in csv.DictReader(open(ev_path))}
new = []; summ = []
for n, r in enumerate(rows, 1):
    cik = int(float(r["cik"])); s = dict(ticker=r["ticker"], lists=r["lists"], officer_change=0, new_ceo=0, restructuring=0, agreement=0, acquisition_done=0, write_down=0, restatement=0, auditor_change=0, late_report=0, share_sale=0, active_holder=0, passive_holder=0, insider_buys=0, insider_buy_usd=0.0, last_results="")
    try:
        j = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")); rec = j["filings"]["recent"]
    except Exception as e:
        print(f"{n:4d} {r['ticker']:6s} FAILED {type(e).__name__}: {e}", flush=True); continue
    time.sleep(0.12)
    for acc, fd, form, items, doc in zip(rec["accessionNumber"], rec["filingDate"], rec["form"], rec.get("items", [""] * len(rec["form"])), rec["primaryDocument"]):
        if fd < SINCE: continue
        fl = flags(form, items)
        if not fl: continue
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/"; note = ""
        if "results" in fl and fd > s["last_results"]: s["last_results"] = fd
        if "officer_change" in fl and acc not in seen:
            try:
                m = CEO.search(text_of(get(base + doc))); time.sleep(0.12)
                if m: fl.append("new_ceo"); note = m.group(0)[:240]
            except Exception: pass
        if "insider_form" in fl:
            if acc in seen: continue
            try:
                x = get(base + doc.split("/")[-1]); time.sleep(0.12); buy = 0.0; k = 0
                for t in re.findall(r"(?s)<nonDerivativeTransaction>(.*?)</nonDerivativeTransaction>", x):
                    if re.search(r"<transactionCode>\s*P\s*</transactionCode>", t):
                        sh = re.search(r"(?s)<transactionShares>.*?<value>([\d.]+)", t); px = re.search(r"(?s)<transactionPricePerShare>.*?<value>([\d.]+)", t)
                        if sh and px: buy += float(sh.group(1)) * float(px.group(1)); k += 1
                if not k: continue
                fl = ["insider_buy"]; note = f"{k} open-market purchases, ${buy:,.0f}"; s["insider_buys"] += k; s["insider_buy_usd"] += buy
            except Exception: continue
        for f in fl:
            if f in s and f not in ("insider_buys",): s[f] += 1
        if acc not in seen: new.append(dict(ticker=r["ticker"], lists=r["lists"], filed=fd, form=form, items=items, flags=";".join(fl), note=note, accession=acc, url=base + doc)); seen.add(acc)
    summ.append(s)
    if n % 25 == 0: print(f"{n:4d} companies checked, {len(new)} new flagged filings", flush=True)
hdr = ["ticker", "lists", "filed", "form", "items", "flags", "note", "accession", "url"]; first = not os.path.exists(ev_path)
with open(ev_path, "a", newline="") as f:
    w = csv.DictWriter(f, fieldnames=hdr)
    if first: w.writeheader()
    w.writerows(sorted(new, key=lambda x: x["filed"]))
if summ:
    with open(os.path.join(W, "sec_summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summ[0].keys())); w.writeheader(); w.writerows(summ)
c = lambda k: sum(1 for s in summ if s[k])
print(f"done: {len(summ)} companies, {len(new)} new flagged filings since {SINCE}. Companies with: new chief executive {c('new_ceo')}, restructuring {c('restructuring')}, insider buying {c('insider_buys')}, late report {c('late_report')}, restatement {c('restatement')}, share sale {c('share_sale')}")
