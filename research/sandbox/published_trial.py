"""Trial of published strategies on the years after publication, rules as written, no tuning. Guesses are in data/sandbox/published_trial_guesses.md.
Price-only strategies: 1998 to Dec 2023. Accounts-based: Mar 2012 to Dec 2023. 2024-26 not read. Benchmark: S&P 500 with dividends (SPY, adjusted).
Gross of costs unless stated. Sharpe uses a zero cash rate for every series. Mac only."""
import csv, duckdb, pandas as pd, numpy as np
END = "2023-12"
spy = pd.DataFrame([(r[0][:10], float(r[1])) for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]], columns=["d", "c"])
spy["d"] = pd.to_datetime(spy.d); spy = spy.set_index("d").c
spm = spy.resample("ME").last(); spm.index = spm.index.to_period("M"); spr = spm.pct_change()
c = duckdb.connect()
m = c.execute("SELECT * FROM 'data/_work/monthly_sep.parquet' WHERE m <= DATE '2023-12-01' ORDER BY ticker, m").df()
m["p"] = pd.to_datetime(m.m).dt.to_period("M"); g = m.groupby("ticker", sort=False)
m["hi12"] = g.hi.transform(lambda s: s.rolling(12, min_periods=12).max()); m["dv12"] = g.dollar_volume.transform(lambda s: s.rolling(12, min_periods=12).sum())
m["vol12"] = np.sqrt(g.ssq.transform(lambda s: s.rolling(12, min_periods=12).sum()) / g.nd.transform(lambda s: s.rolling(12, min_periods=12).sum()))
m["nxt"] = g.adj.shift(-1) / m.adj - 1; nxt_p = g.p.shift(-1); m.loc[(nxt_p - m.p).apply(lambda x: getattr(x, "n", 99)) != 1, "nxt"] = 0.0   # stops trading: out at last price
R = m.pivot(index="p", columns="ticker", values="nxt").fillna(0.0)
u = m[(m.px >= 5) & m.dv12.notna()].copy(); u["rk"] = u.groupby("p").dv12.rank(ascending=False); u = u[u.rk <= 1000]
def stats(r, name, bench=None, split=None):
    r = r.dropna(); n = len(r) / 12; v = (1 + r).cumprod(); cagr = v.iloc[-1] ** (1 / n) - 1; dd = (v / v.cummax() - 1).min(); sh = r.mean() / r.std() * np.sqrt(12)
    yr = (1 + r).groupby(r.index.year).prod() - 1; out = dict(name=name, years=round(n, 1), cagr=cagr, dd=dd, sharpe=sh, worst=f"{yr.idxmin()} {yr.min():.0%}")
    if bench is not None:
        b = bench.reindex(r.index); ok = []
        for a, z in ((r.index.min(), split - 1), (split, r.index.max())):
            x = r[(r.index >= a) & (r.index <= z)]; y = b[(b.index >= a) & (b.index <= z)]
            cg = lambda s: (1 + s).prod() ** (12 / len(s)) - 1; shp = lambda s: s.mean() / s.std() * np.sqrt(12)
            ok.append((cg(x) > cg(y), shp(x) > shp(y), cg(x), cg(y), shp(x), shp(y)))
        both = all(o[0] and o[1] for o in ok); one = all(o[0] or o[1] for o in ok)
        out["verdict"] = "VALIDATED" if both else ("TRADE-OFF" if one else "NO EDGE")
        out["halves"] = " | ".join(f"{o[2]:.1%} vs {o[3]:.1%}, Sharpe {o[4]:.2f} vs {o[5]:.2f}" for o in ok)
    return out
def show(o): print(f"{o['name']:46s} {o['years']:5.1f}y  growth {o['cagr']:6.1%}  worst fall {o['dd']:6.0%}  Sharpe {o['sharpe']:.2f}  worst year {o['worst']:10s} " + (f" {o['verdict']:10s} [{o['halves']}]" if 'verdict' in o else ""))
P98 = pd.period_range("1998-12", END, freq="M")   # first holdings formed end-Dec 1998 (needs 12 months of history)
def run_monthly(pick, hold=1, cost_bps=0):
    cohorts = {}; ret = {}; turn = []
    for p in P98[:-1]:
        x = u[u.p == p]; cohorts[p] = pick(x)
        live = [cohorts[q] for q in pd.period_range(p - (hold - 1), p, freq="M") if q in cohorts]
        r = np.mean([R.loc[p, t].mean() for t in live]); prev = cohorts.get(p - hold); 
        to = 1.0 if prev is None else len(set(cohorts[p]) - set(prev)) / max(1, len(cohorts[p])); turn.append(to / hold)
        ret[p + 1] = r - 2 * turn[-1] * cost_bps / 1e4
    return pd.Series(ret), np.mean(turn) * 12
b98 = spr[(spr.index >= "1999-01") & (spr.index <= END)]
print("S&P 500 month-end data from", spm.index.min(), "| liquid universe: 1,000 most-traded US stocks priced $5+ each month"); show(stats(b98, "S&P 500 with dividends, 1999-2023"))
# 1. Santa Claus Rally: last 5 trading days of December plus first 2 of January, S&P 500, cash otherwise
d = spy[(spy.index >= "1998-01-01") & (spy.index <= "2023-12-31")]; dr = d.pct_change(); win = []
for y in range(1998, 2023):
    a = d[d.index.year == y].index[-6]; z = d[d.index.year == y + 1].index[1]; win.append((y, d[z] / d[a] - 1))
w = pd.Series(dict(win)); allw = (d.shift(-7) / d - 1).dropna()
print(f"\n1 SANTA CLAUS RALLY (1972): {len(w)} windows 1998-2022 | average {w.mean():.2%} | rose in {(w > 0).mean():.0%} | any 7-day stretch: average {allw.mean():.2%}, rose in {(allw > 0).mean():.0%} | first half avg {w[:12].mean():.2%}, second half {w[12:].mean():.2%}")
sc = pd.Series(0.0, index=b98.index)
for y, v in win:
    if pd.Period(f"{y+1}-01") in sc.index: sc[pd.Period(f"{y+1}-01")] = v
show(stats(sc, "  held only in the window, cash otherwise", b98, pd.Period("2015-01")))
# 2. Low volatility: lowest fifth by 12-month daily volatility, equal weight, monthly
lv, lvt = run_monthly(lambda x: list(x.nsmallest(len(x) // 5, "vol12").ticker)); hv, _ = run_monthly(lambda x: list(x.nlargest(len(x) // 5, "vol12").ticker)); ew, _ = run_monthly(lambda x: list(x.ticker))
print("\n2 LOW VOLATILITY (1991)"); show(stats(lv, "  lowest-volatility fifth", b98, pd.Period("2015-01"))); show(stats(hv, "  highest-volatility fifth (for contrast)")); show(stats(ew, "  all 1,000 equal weight (for contrast)"))
lvc, _ = run_monthly(lambda x: list(x.nsmallest(len(x) // 5, "vol12").ticker), cost_bps=25); print(f"  turnover {lvt:.0%} a year; growth after 25 bps a trade: {stats(lvc, '')['cagr']:.1%}")
# 3. 52-week high: top 30% by price / 52-week high, equal weight, held 6 months (overlapping), as in George & Hwang
def near(x): x = x.assign(r=x.adj / x.hi12); return list(x.nlargest(int(len(x) * .3), "r").ticker)
def far(x): x = x.assign(r=x.adj / x.hi12); return list(x.nsmallest(int(len(x) * .3), "r").ticker)
nh, nht = run_monthly(near, hold=6); fh, _ = run_monthly(far, hold=6)
print("\n3 52-WEEK HIGH (2004)"); show(stats(nh, "  nearest their 52-week high (top 30%)", b98, pd.Period("2015-01"))); show(stats(fh, "  furthest below (bottom 30%, for contrast)"))
nhc, _ = run_monthly(near, hold=6, cost_bps=25); print(f"  turnover {nht:.0%} a year; growth after 25 bps a trade: {stats(nhc, '')['cagr']:.1%}")
show(stats(nh[nh.index < "2004-07"], "  52-week high, author's sample years 1999-2004 H1")); show(stats(b98[b98.index < "2004-07"], "  S&P 500 same years")); show(stats(nh[nh.index >= "2004-07"], "  52-week high, after publication")); show(stats(b98[b98.index >= "2004-07"], "  S&P 500 same years"))
# 4 and 5. Accounts-based, formed each 31 March 2012-2023, held one year, equal weight
pan = c.execute("""SELECT *, lag(ni) OVER w ni1, lag(ocf) OVER w ocf1, lag(rev) OVER w rev1, lag(debt) OVER w debt1, lag(equity) OVER w eq1, lag(shares) OVER w sh1, lag(ebit) OVER w ebit1, lag(fy_end) OVER w fy1
  FROM (SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, rev, debt, cash, equity, shares FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1)
  WINDOW w AS (PARTITION BY cik ORDER BY fy_end)""").df()
tk = c.execute("SELECT ticker, sector, industry FROM 'data/sharadar/tickers.parquet' WHERE \"table\"='SEP' QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY isdelisted, lastpricedate DESC)=1").df()
nonfin = set(c.execute("SELECT DISTINCT cik FROM 'data/doors.parquet'").df().cik)
mf = {}; pf = {}; ch = {}; n_mf = []; n_pf = []
for y in range(2012, 2024):
    D = f"{y}-03-31"; key = pd.read_csv(f"data/sandbox_v4/{D}/key.csv").drop_duplicates("ticker"); key = key[key.cik.isin(nonfin)]
    f = pan[(pan.decided <= pd.Timestamp(D)) & (pan.fy_end >= pd.Timestamp(D) - pd.Timedelta(days=460))].sort_values("fy_end").drop_duplicates("cik", keep="last")
    x = key[["cik", "ticker", "mcap"]].merge(f, on="cik").merge(tk, on="ticker", how="left"); x = x[~x.sector.isin(["Utilities", "Financial Services", "Real Estate"])]
    ev = x.mcap + x.debt.fillna(0) - x.cash.fillna(0); ic = x.equity.fillna(0) + x.debt.fillna(0) - x.cash.fillna(0)
    q = x[(x.ebit > 0) & (ev > 0) & (ic > 0) & x.equity.notna()].copy(); q["ey"] = q.ebit / ev[q.index]; q["roc"] = q.ebit / ic[q.index]; q["rank"] = q.ey.rank(ascending=False) + q.roc.rank(ascending=False)
    mf[y] = list(q.nsmallest(30, "rank").ticker); n_mf.append(len(q))
    z = x[(x.equity > 0) & x.ni1.notna() & ((x.fy_end - x.fy1).dt.days.between(300, 430))].copy(); cap = z.equity + z.debt.fillna(0); cap1 = z.eq1 + z.debt1.fillna(0)
    z["F"] = ((z.ni > 0).astype(int) + (z.ocf > 0) + (z.ni / cap > z.ni1 / cap1) + (z.ocf > z.ni) + (z.debt.fillna(0) / cap < z.debt1.fillna(0) / cap1) + (z.shares <= z.sh1 * 1.005) + (z.rev / cap > z.rev1 / cap1) + (z.ebit / z.rev > z.ebit1 / z.rev1)).astype(int)
    z["bm"] = z.equity / z.mcap; cheap = z[z.bm >= z.bm.quantile(.8)]; pf[y] = list(cheap[cheap.F >= 7].ticker); ch[y] = list(cheap.ticker); n_pf.append((len(cheap), len(pf[y])))
def run_annual(port):
    ret = {}
    for p in pd.period_range("2012-03", "2023-11", freq="M"):
        y = p.year if p.month >= 3 else p.year - 1; t = [k for k in port[y] if k in R.columns]; ret[p + 1] = R.loc[p, t].mean() if t else 0.0
    return pd.Series(ret)
b12 = spr[(spr.index >= "2012-04") & (spr.index <= END)]
print(f"\n4 MAGIC FORMULA (2005), our figures: operating profit / enterprise value and operating profit / (equity + debt - cash); top 30 of about {int(np.mean(n_mf))} companies worth $100m+")
show(stats(b12, "  S&P 500 with dividends, Apr 2012-2023")); show(stats(run_annual(mf), "  Magic Formula top 30", b12, pd.Period("2018-01")))
print(f"\n5 PIOTROSKI F-SCORE (2000), 8 of the 9 signals with capital standing in for total assets (no current-ratio signal; operating margin for gross margin); cheapest fifth by book value, score 7 or 8. Stocks held: {[b for a, b in n_pf]}")
show(stats(run_annual(pf), "  cheap + high score", b12, pd.Period("2018-01"))); show(stats(run_annual(ch), "  all cheap stocks (for contrast)"))
print("\n6 POST-EARNINGS DRIFT (1989): not run. It needs quarterly earnings, which are not built yet.")
