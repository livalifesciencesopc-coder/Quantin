"""Does the idea behind v6 hold outside 2012-2026? Ken French's portfolios, 1963-2023 (US) and 1990-2025 (other regions).
Guesses, written first: guesses_long_history.md. Data: monthly value-weighted returns, no costs, from Ken French's data library
(mba.tuck.dartmouth.edu), copies in github.com/a91quaini/SparsePortfolioSelection. Usage: python long_history.py <folder with the csv files>"""
import re, sys
import numpy as np, pandas as pd
D = sys.argv[1] if len(sys.argv) > 1 else "data/french"

def load(name):
    d = pd.read_csv(f"{D}/{name}.csv", skipinitialspace=True); d.columns = [c.strip() for c in d.columns]; k = d.columns[0]
    d = d[d[k].astype(str).str.strip().str.fullmatch(r"\d{6}")]; d.index = pd.to_datetime(d[k].astype(str).str.strip(), format="%Y%m") + pd.offsets.MonthEnd(0)
    return d.drop(columns=k).apply(pd.to_numeric, errors="coerce").where(lambda x: x > -99) / 100

def growth(r): r = r.dropna(); return (1 + r).prod() ** (12 / len(r)) - 1
def fall(r): v = (1 + r.dropna()).cumprod(); v = pd.concat([pd.Series([1.0]), v]); return (v / v.cummax() - 1).min()
def sharpe(r, rf): x = (r - rf).dropna(); return x.mean() / x.std() * 12 ** .5
def tstat(x): x = x.dropna(); return x.mean() / x.std() * len(x) ** .5
def line(name, r, m, rf, a, b):
    r, m, rf = r[a:b], m[a:b], rf[a:b]; ok = r.notna() & m.notna(); r, m, rf = r[ok], m[ok], rf[ok]; g, gm = growth(r), growth(m)
    beta = np.polyfit(m - rf, r - rf, 1); alpha = ((r - rf) - beta[0] * (m - rf)); se = alpha.std() / len(alpha) ** .5
    return dict(what=name, months=len(r), growth=g, market=gm, points=100 * (g - gm), t=tstat(r - m), sharpe=sharpe(r, rf), market_sharpe=sharpe(m, rf), worst=fall(r), market_worst=fall(m), alpha=1200 * alpha.mean(), alpha_t=alpha.mean() / se, ahead_years=((1 + r).groupby(r.index.year).prod() > (1 + m).groupby(m.index.year).prod()).mean())
def show(rows, title):
    d = pd.DataFrame(rows); print(f"\n== {title}"); f = d.copy()
    for c in ("growth", "market", "worst", "market_worst", "ahead_years"): f[c] = (100 * f[c]).round(1)
    print(f.round(2).to_string(index=False)); return d

ff = load("F-F_Research_Data_5_Factors_2x3"); rf = ff["RF"]; mk = ff["Mkt-RF"] + rf
op = load("25_Portfolios_ME_OP_5x5"); inv = load("25_Portfolios_OP_INV_5x5"); me = load("Portfolios_Formed_on_ME"); mom = load("25_Portfolios_ME_Prior_12_2")
print("US columns:", list(op.columns)[-5:], "|", list(inv.columns)[-5:], "|", list(me.columns)[-3:], "|", list(mom.columns)[-5:]); print("US data", op.index[0].date(), "to", op.index[-1].date())
big = op[[c for c in op.columns][-5:]]; chk = big.mean(axis=1); print("check: the five big portfolios, plain average, against 'Hi 20' by size: correlation %.4f; 'Hi 20' growth %.2f%%, average %.2f%%" % (chk.corr(me["Hi 20"]), 100 * growth(me["Hi 20"]["1963-07":"2023-12"]), 100 * growth(chk)))
P = [("1963-2011", "1963-07", "2011-12"), ("2012-2023", "2012-01", "2023-12"), ("1963-2023", "1963-07", "2023-12")]
best = big.iloc[:, -1]; h20 = me["Hi 20"]
show([line(f"{n}: big, most profitable fifth", best, mk, rf, a, b) for n, a, b in P] + [line(f"{n}: big, least profitable fifth", big.iloc[:, 0], mk, rf, a, b) for n, a, b in P], "L1, L2 against the whole market")
show([line(f"{n}: big, most profitable fifth", best, h20, rf, a, b) for n, a, b in P], "The same against the largest fifth of companies (closer to the S&P 500)")
dec = [("1963-69", "1963-07", "1969-12")] + [(f"{y}s", f"{y}-01", f"{y + 9}-12") for y in (1970, 1980, 1990, 2000)] + [("2010-11", "2010-01", "2011-12"), ("2012-19", "2012-01", "2019-12"), ("2020-23", "2020-01", "2023-12")]
show([line(n, best, mk, rf, a, b) for n, a, b in dec], "L3 by decade")
def drop(r, a, b): return (1 + r[a:b]).prod() - 1
print("\n== L4 crashes: fund / market"); [print(f"{n}: {100 * drop(best, a, b):.1f}% / {100 * drop(mk, a, b):.1f}%") for n, a, b in (("Jan 1973 - Sep 1974", "1973-01", "1974-09"), ("Sep - Nov 1987", "1987-09", "1987-11"), ("Sep 2000 - Sep 2002", "2000-09", "2002-09"), ("Nov 2007 - Feb 2009", "2007-11", "2009-02"), ("Jan - Sep 2022", "2022-01", "2022-09"))]
hi = inv.iloc[:, -5:]; names = ["slowest", "2", "3", "4", "fastest"]
show([line(f"{n}: most profitable, asset growth {names[j]}", hi.iloc[:, j], mk, rf, a, b) for n, a, b in P[:2] for j in range(5)], "L5 most profitable fifth (all sizes, weighted by size), by how fast assets grow")
sp = hi.iloc[:, 4] - hi.iloc[:, 0]; print("fastest minus slowest, average a year: " + "; ".join(f"{n} {1200 * sp[a:b].mean():+.1f} points (t {tstat(sp[a:b]):.1f})" for n, a, b in P[:2]))
show([line(f"{n}: largest tenth", me["Hi 10"], mk, rf, a, b) for n, a, b in P[:2]], "L7 the very largest")
show([line(f"{n}: big, best past year", mom.iloc[:, -1], mk, rf, a, b) for n, a, b in P[:2]], "L8 big winners of the past year")
rows = []
for reg in ("Europe", "Japan", "Asia_Pacific_ex_Japan", "North_America"):
    f3 = load(f"{reg}_3_Factors"); r0 = f3["RF"]; m = f3["Mkt-RF"] + r0; o = load(f"{reg}_25_Portfolios_ME_OP")
    for n, a, b in (("1990-2011", "1990-07", "2011-12"), ("2012-2025", "2012-01", "2025-12")): rows.append(line(f"{reg} {n}: big, most profitable", o.iloc[:, -1], m, r0, a, b))
show(rows, "L6 other regions (US dollars), against the region's market")
# rolling 10-year windows, US
r, m = best.align(mk, join="inner"); w = 120; g = lambda x: (1 + x).rolling(w).apply(np.prod, raw=True) ** (12 / w) - 1; d = (g(r) - g(m)).dropna() * 100
print(f"\n10-year windows, US: ahead in {100 * (d > 0).mean():.0f}% of {len(d)}; median {d.median():+.1f} points a year, best {d.max():+.1f} (ending {d.idxmax().date()}), worst {d.min():+.1f} (ending {d.idxmin().date()}); windows ending before 2012: ahead in {100 * (d[:'2011-12'] > 0).mean():.0f}%, median {d[:'2011-12'].median():+.1f}")
print("twelve years to Dec 2023:", round(100 * (growth(best['2012-01':'2023-12']) - growth(mk['2012-01':'2023-12'])), 1), "| every earlier 12-year window: best", end=" ")
w = 144; d = (g(r) - g(m)).dropna() * 100; print(f"{d[:'2011-12'].max():+.1f}, median {d[:'2011-12'].median():+.1f}, worst {d[:'2011-12'].min():+.1f}")
