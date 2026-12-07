#!/usr/bin/env python3
"""Download the SEC's quarterly insider-transaction data sets (Forms 3, 4, 5) for 2011-2018, so insider buying can be tested as a trigger.
cd ~/quantin && SEC_UA="Your Name you@example.com" python3 research/watch/insider_bulk.py"""
import os, ssl, sys, time, urllib.request
try:
    import certifi; CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); D = os.path.join(ROOT, "data/watch/history/insider"); os.makedirs(D, exist_ok=True)
UA = os.environ.get("SEC_UA", "").strip()
if not UA: sys.exit("Set SEC_UA first")
ok = bad = 0
for y in range(2011, 2019):
    for q in range(1, 5):
        name = f"{y}q{q}_form345.zip"; path = os.path.join(D, name)
        if os.path.exists(path) and os.path.getsize(path) > 100000: ok += 1; continue
        url = f"https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{name}"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180, context=CTX) as r: data = r.read()
            open(path, "wb").write(data); ok += 1; print(f"{name}: {len(data) / 1e6:.1f} MB", flush=True)
        except Exception as e:
            bad += 1; print(f"{name}: FAILED {type(e).__name__}: {e}", flush=True)
        time.sleep(0.5)
print(f"insider data sets: {ok} saved, {bad} failed. Folder: {D}")
