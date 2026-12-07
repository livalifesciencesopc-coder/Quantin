"""Winner patterns with an out-of-sample check. Contains the future. Mac only.
Unit: company x full scan. Outcome: 5-year total return relative to the S&P 500 (to last trade if it stopped trading).
Discovery scans 2012-03..2015-09 (outcomes end by 2020). Validation scans 2016-03..2018-09 (outcomes end by 2023-09).
2024-26 is never touched. All features use only data public on the scan date."""
import csv, glob, sys, tempfile, datetime as dt, duckdb, pandas as pd, numpy as np
sys.path.insert(0, "research/sandbox"); from spx import spy_level
ROOT = "data/sandbox_v4"   # v4 (25 Nov 2026): rebuilt screens on the fixed data; non-financial companies only, as before
dates = {1 + 2 * i: f"{2012 + i // 2}-{'03-31' if i % 2 == 0 else '09-30'}" for i in range(14)}
scans = sorted(dates)
nonfin = set(duckdb.connect().execute("SELECT DISTINCT cik FROM 'data/doors.parquet'").df().cik)
rows = []
for q in scans:
    key = {r["id"]: r for r in csv.DictReader(open(f"{ROOT}/{dates[q]}/key.csv"))}
    for r in csv.DictReader(open(f"{ROOT}/{dates[q]}/screen.csv")):
        if r["id"] in key and int(key[r["id"]]["cik"]) in nonfin: r.update(q=q, d=dates[q], cik=int(key[r["id"]]["cik"]), ticker=key[r["id"]]["ticker"], name=key[r["id"]]["co_name"]); rows.append(r)
df = pd.DataFrame(rows); df["d"] = pd.to_datetime(df["d"]); df["rid"] = range(len(df))
num = ["sales_growth_1y","op_margin","op_income_vs_prior_avg","years_margin_10pct_plus","earnings_yield","cash_flow_yield","ev_to_normal_op_income","price_to_book","net_cash_pct_of_mcap","net_debt_to_normal_op_income","price_change_1y","price_vs_3y_high"]
for c in num: df[c] = pd.to_numeric(df[c], errors="coerce")
con = duckdb.connect(); con.execute(f"SET temp_directory='{tempfile.gettempdir()}/qd'")
con.register("rows_df", df[["rid","ticker","cik","d"]]); con.execute("CREATE TABLE r AS SELECT * FROM rows_df")
con.execute("CREATE TABLE px AS SELECT ticker,date,closeadj c FROM 'data/_work/px_v3.parquet' WHERE ticker IN (SELECT DISTINCT ticker FROM r) AND date>=DATE '2008-01-01' AND date<=DATE '2023-10-05' AND closeadj>0")
con.execute("""CREATE TABLE tg AS SELECT rid,ticker,'p0' k,d t FROM r UNION ALL SELECT rid,ticker,'m6',d-INTERVAL 182 DAY FROM r
 UNION ALL SELECT rid,ticker,'m36',d-INTERVAL 1095 DAY FROM r UNION ALL SELECT rid,ticker,'e5',d+INTERVAL 1826 DAY FROM r""")
pp = con.execute("""SELECT tg.rid, tg.k, p.c, p.date FROM tg ASOF LEFT JOIN px p ON tg.ticker=p.ticker AND p.date<=tg.t""").df()
w = pp.pivot(index="rid", columns="k", values="c"); wd = pp.pivot(index="rid", columns="k", values="date")
df = df.join(w, on="rid").join(wd.add_suffix("_dt"), on="rid")
df = df[(df.p0_dt >= df.d - pd.Timedelta(days=10)) & df.e5.notna()].copy()
df["mult5"] = df.e5 / df.p0
sp = {}
def spx(a, b):
    k = (a, b)
    if k not in sp: sp[k] = spy_level(str(b)[:10]) / spy_level(str(a)[:10])
    return sp[k]
df["rel5"] = [m / spx(d, e) for m, d, e in zip(df.mult5, df.d, df.e5_dt)]
df["mom6"] = df.p0 / df.m6 - 1; df["mom36"] = np.where(df.m36_dt >= df.d - pd.Timedelta(days=1110), df.p0 / df.m36 - 1, np.nan)
# fundamentals history from the earnings panel (only reports public on the scan date)
con.execute("""CREATE TABLE pan AS SELECT *, lag(rev,1) OVER w rev1, lag(rev,2) OVER w rev2, lag(rev,3) OVER w rev3, lag(ebit,1) OVER w ebit1, lag(ebit,3) OVER w ebit3,
  lag(shares,3) OVER w sh3, lag(fy_end,1) OVER w fy1, lag(fy_end,3) OVER w fy3
  FROM (SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, rev, debt, cash, equity, shares FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1)
  WINDOW w AS (PARTITION BY cik ORDER BY fy_end)""")
f = con.execute("""SELECT r.rid, p.* EXCLUDE (cik) FROM r ASOF LEFT JOIN pan p ON r.cik=p.cik AND p.decided<=r.d""").df()
f = f[(pd.to_datetime(f.fy_end) >= pd.to_datetime(df.set_index("rid").d.reindex(f.rid).values) - pd.Timedelta(days=460))]
ok1 = (pd.to_datetime(f.fy_end) - pd.to_datetime(f.fy1)).dt.days.between(300, 430); ok3 = (pd.to_datetime(f.fy_end) - pd.to_datetime(f.fy3)).dt.days.between(1000, 1190)
f["g1"] = np.where(ok1 & (f.rev1 > 0), f.rev / f.rev1 - 1, np.nan); f["g1p"] = np.where(ok1 & (f.rev2 > 0), f.rev1 / f.rev2 - 1, np.nan)
f["cagr3"] = np.where(ok3 & (f.rev3 > 0) & (f.rev > 0), (f.rev / f.rev3) ** (1/3) - 1, np.nan)
f["mar"] = np.where(f.rev > 0, f.ebit / f.rev, np.nan); f["mar1"] = np.where(ok1 & (f.rev1 > 0), f.ebit1 / f.rev1, np.nan); f["mar3"] = np.where(ok3 & (f.rev3 > 0), f.ebit3 / f.rev3, np.nan)
cap = f.equity.fillna(0) + f.debt.fillna(0) - f.cash.fillna(0); f["roic"] = np.where((cap > 0) & f.equity.notna(), f.ebit / cap, np.nan)
f["sh3c"] = np.where(ok3 & (f.sh3 > 0), f.shares / f.sh3 - 1, np.nan); f["ocfm"] = np.where(f.rev > 0, f.ocf / f.rev, np.nan)
f["incm"] = np.where(ok3 & (f.rev - f.rev3 > 0.1 * f.rev3.abs()), (f.ebit - f.ebit3) / (f.rev - f.rev3), np.nan)
df = df.merge(f[["rid","g1","g1p","cagr3","mar","mar1","mar3","roic","sh3c","ocfm","incm","ebit","ebit1","rev"]], on="rid", how="left")
ind = con.execute("SELECT ticker, any_value(industry) industry FROM 'data/sharadar/tickers.parquet' GROUP BY 1").df(); df = df.merge(ind, on="ticker", how="left")
g = df.groupby(["q","industry"]); df["ind_n"] = g.rid.transform("count")
df["ind_g"] = g.g1.transform("median"); df["ind_p"] = g.price_change_1y.transform("median"); df["ind_gshare"] = g.g1.transform(lambda s: (s > .15).mean())
for c in ("ind_g","ind_p","ind_gshare"): df[c+"_r"] = np.where(df.ind_n >= 8, df.groupby("q")[c].rank(pct=True), np.nan)
df["mom12_r"] = df.groupby("q").price_change_1y.rank(pct=True); df["mom6_r"] = df.groupby("q").mom6.rank(pct=True)
df["set"] = np.where(df.d <= "2015-09-30", "D", "V"); df["win"] = df.rel5 >= 3; df["win2"] = df.rel5 >= 2; df["dis"] = df.mult5 <= .5
df.to_pickle(f"{tempfile.gettempdir()}/wp.pkl")
C = {
 "large": df["size"]=="large", "mid": df["size"]=="mid", "small": df["size"]=="small",
 "sales growth 15%+ (1y)": df.g1>=.15, "sales growth 25%+ (1y)": df.g1>=.25, "sales CAGR 15%+ (3y)": df.cagr3>=.15, "sales CAGR 25%+ (3y)": df.cagr3>=.25,
 "growth accelerating (+5pts)": (df.g1-df.g1p>=.05)&(df.g1>=.10), "growth 10%+ each of last 2 yrs": (df.g1>=.10)&(df.g1p>=.10),
 "margin up 3+ pts in 3y": df.mar-df.mar3>=.03, "margin up 3+ pts in 1y": df.mar-df.mar1>=.03, "margin down 3+ pts in 3y": df.mar-df.mar3<=-.03,
 "just turned profitable": (df.ebit>0)&(df.ebit1<=0), "losing money, losses narrowing, sales +20%": (df.ebit<0)&(df.mar>df.mar1)&(df.g1>=.2),
 "losing money (any)": df.ebit<0, "ROIC 20%+": df.roic>=.2, "ROIC 10-20%": (df.roic>=.1)&(df.roic<.2), "ROIC <5% (profitable)": (df.roic<.05)&(df.roic>0),
 "incremental margin 25%+ (3y)": df.incm>=.25, "op income growing faster than sales": (df.ebit>0)&(df.ebit1>0)&(df.g1>=.05)&(df.ebit/df.ebit1>df.rev/(df.rev/(1+df.g1))),
 "share count down 5%+ (3y)": (df.sh3c<=-.05)&(df.sh3c>=-.4), "share count up 20%+ (3y)": (df.sh3c>=.2)&(df.sh3c<=.9),
 "op margin 20%+": df.mar>=.2, "op margin 5-15%": (df.mar>=.05)&(df.mar<.15), "margin 10%+ in 3+ of 4 yrs": df.years_margin_10pct_plus>=3,
 "cheap: EV<=10x normal": (df.ev_to_normal_op_income>0)&(df.ev_to_normal_op_income<=10), "fair: EV 10-25x": (df.ev_to_normal_op_income>10)&(df.ev_to_normal_op_income<=25), "expensive: EV 40x+": df.ev_to_normal_op_income>=40,
 "price top 20% (12m)": df.mom12_r>=.8, "price top 20% (6m)": df.mom6_r>=.8, "price bottom 20% (12m)": df.mom12_r<=.2, "price 3y: doubled+": df.mom36>=1, "50%+ below 3y high": df.price_vs_3y_high<=-.5, "within 10% of 3y high": df.price_vs_3y_high>=-.1,
 "industry top 20% sales growth": df.ind_g_r>=.8, "industry top 20% price (12m)": df.ind_p_r>=.8, "industry top 20% share of growers": df.ind_gshare_r>=.8, "industry bottom 20% price (12m)": df.ind_p_r<=.2,
 "net cash": df.net_cash_pct_of_mcap>0, "debt > 3x normal income": df.net_debt_to_normal_op_income>3,
}
def stats(mask, s):
    x = df[mask & (df.set == s)]; b = df[df.set == s]
    if len(x) < 50: return None
    return len(x) / b.q.nunique(), x.win.mean(), x.win.mean() / b.win.mean(), x.dis.mean(), x.rel5.median(), x.win.sum() / b.win.sum()
print(f"rows D {sum(df.set=='D')} V {sum(df.set=='V')}; base win rate (3x S&P over 5y) D {df[df.set=='D'].win.mean():.1%} V {df[df.set=='V'].win.mean():.1%}; halved D {df[df.set=='D'].dis.mean():.1%} V {df[df.set=='V'].dis.mean():.1%}; median rel D {df[df.set=='D'].rel5.median():.2f} V {df[df.set=='V'].rel5.median():.2f}")
print(f"{'condition':44s} | {'D: n/scan':>9s} {'win%':>6s} {'lift':>5s} {'halv%':>6s} {'med':>5s} | {'V: n/scan':>9s} {'win%':>6s} {'lift':>5s} {'halv%':>6s} {'med':>5s}")
for k, m in C.items():
    a, b = stats(m.fillna(False), "D"), stats(m.fillna(False), "V")
    if a and b: print(f"{k:44s} | {a[0]:9.0f} {a[1]:6.1%} {a[2]:5.2f} {a[3]:6.1%} {a[4]:5.2f} | {b[0]:9.0f} {b[1]:6.1%} {b[2]:5.2f} {b[3]:6.1%} {b[4]:5.2f}")
