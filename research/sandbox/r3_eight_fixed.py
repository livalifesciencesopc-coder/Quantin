"""'Eight' with the two sales errors the reviewer found put right (figures from SEC filings, first-filed): Microsoft FY2016 sales were $85.3bn when filed (the panel used $91.2bn, published Aug 2018);
Mastercard's 2018-2021 sales were taken before rebates ($21.8/25.0/23.6/29.8bn instead of $14.95/16.88/15.30/18.88bn). V7_END=2023-12-29 or 2026-11-16."""
import os, sys; sys.path.insert(0, "research/sandbox")
from v7_lib import *
import r3_conc3 as C
g = A["sg3"].copy(); f = lambda a, b: (a / b) ** (1 / 3) - 1
FIX = {("MSFT", "2016-09-30"): f(85.32, 77.8), ("MSFT", "2017-03-31"): f(85.32, 77.8)}
REV = {2015: 9.67, 2016: 10.78, 2017: 12.50, 2018: 14.95, 2019: 16.88, 2020: 15.30, 2021: 18.88, 2022: 22.24, 2023: 25.10, 2024: 28.17, 2025: 32.79}
for y in range(2019, 2027):
    for md in ("03-31", "09-30"): FIX[("MA", f"{y}-{md}")] = f(REV[y - 1], REV[y - 4])
for (t, d), v in FIX.items():
    if d in DATES: i = DATES.index(d); old = g[i, IX[t]]; g[i, IX[t]] = v; print(f"  {t} {d}: growth used {old:.1%}, corrected {v:.1%}" + ("   <- crosses the 5% line" if (np.nan_to_num(old, nan=-9) >= .05) != (v >= .05) else "")) if abs(np.nan_to_num(old) - v) > .005 else None
M = members(); before = C.pick(8, .05, M); C.g3 = g; after = C.pick(8, .05, M); base = (np.nan_to_num(A["capr"], nan=1e9) <= 100) & B["present"]; big = np.zeros_like(M)
for i in range(n): o = np.flatnonzero(base[i]); big[i, o[np.argsort(np.nan_to_num(A["capr"][i, o], nan=1e9), kind="stable")[:8]]] = True
four = np.zeros_like(M); four[:, [IX[t] for t in ("AAPL", "MSFT", "GOOGL", "AMZN")]] = True
rows = (("v6 (frozen)", weights(M)), ("Eight as first reported", C.eq(before)), ("Eight with the two errors fixed", C.eq(after)), ("8 largest companies, no rule, equal", C.eq(big)), ("Apple, Microsoft, Google, Amazon, equal (hindsight)", C.eq(four)))
if END == "2023-12-29":
    print(HEAD); print(line(bench(), False)); [print(line(score(W, l))) for l, W in rows]
else:
    sp = SPY[DAYS[BOUND[0]]:]["2023-12-29":]; print(f"already-seen period from 29 Dec 2023: S&P {sp.iloc[-1] / sp.iloc[0] - 1:+.1%}")
    for l, W in rows: s = value(W)[0]["2023-12-29":]; st = stats(s); print(f"  {l:52s} {s.iloc[-1] / s.iloc[0] - 1:+7.1%}  a year {st['g']:.1%}  Sharpe {st['sh']:.2f}  worst fall {st['dd']:.1%}")
