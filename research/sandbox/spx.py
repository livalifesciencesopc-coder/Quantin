"""S&P 500 total return (SPY, dividends reinvested) from data/reference/spy.csv (yfinance download).

spy_level(date) -> the adjusted close on or before date. Returns None if the file is missing.
"""
import bisect
import csv
import os

PATH = "data/reference/spy.csv"
_D, _P = [], []
if os.path.exists(PATH):
    rows = list(csv.reader(open(PATH)))
    ci = rows[0].index("Close") if "Close" in rows[0] else rows[0].index("Adj Close")
    for r in rows[1:]:
        if len(r) > ci and len(r[0]) >= 10 and r[0][4] == "-" and r[ci]:
            _D.append(r[0][:10])
            _P.append(float(r[ci]))


def spy_level(date):
    if not _D:
        return None
    i = bisect.bisect_right(_D, str(date)[:10]) - 1
    return _P[i] if i >= 0 else None
