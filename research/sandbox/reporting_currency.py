"""Which currency does each company report its accounts in?

Reads the SEC company-facts file for every company in a screen's key.csv and counts, for the
core money tags, how many values are in US dollars and how many in another currency. Companies
that report in another currency give impossible ratios when set against a US-dollar share
price, so build_screen.py leaves them out.

Output: data/reference/reporting_currency.csv (cik, usd_n, other_n, other_units). Resumable:
companies already in the file are skipped, and the run stops itself after --seconds.
Run from ~/quantin:  python research/sandbox/reporting_currency.py data/sandbox/2012-03-31/key.csv
"""
import csv
import json
import os
import sys
import time

KEY = sys.argv[1]
LIMIT = float(sys.argv[2]) if len(sys.argv) > 2 else 1e9
OUT = "data/reference/reporting_currency.csv"
CORE = ("NetIncomeLoss", "OperatingIncomeLoss", "Revenues", "StockholdersEquity", "Assets",
        "NetCashProvidedByUsedInOperatingActivities", "CashAndCashEquivalentsAtCarryingValue")

os.makedirs(os.path.dirname(OUT), exist_ok=True)
done = set()
if os.path.exists(OUT):
    done = {r["cik"] for r in csv.DictReader(open(OUT))}
ciks = [r["cik"] for r in csv.DictReader(open(KEY)) if r["cik"] not in done]
t0 = time.time()
new = not os.path.exists(OUT)
with open(OUT, "a", newline="") as f:
    w = csv.writer(f)
    if new:
        w.writerow(["cik", "usd_n", "other_n", "other_units"])
    n = 0
    for cik in ciks:
        if time.time() - t0 > LIMIT:
            break
        p = f"data/edgar/companyfacts/CIK{int(cik):010d}.json"
        usd = other = 0
        units = set()
        if os.path.exists(p):
            gaap = (json.load(open(p)).get("facts") or {}).get("us-gaap") or {}
            for tag in CORE:
                for unit, rows in ((gaap.get(tag) or {}).get("units") or {}).items():
                    if unit == "USD":
                        usd += len(rows)
                    else:
                        other += len(rows)
                        units.add(unit)
        w.writerow([cik, usd, other, "|".join(sorted(units))])
        n += 1
print(f"added {n}; {len(ciks) - n} left")
