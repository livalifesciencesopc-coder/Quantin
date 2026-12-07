"""Short-term trial: seven published short-horizon strategies, rules as written, no tuning. Guesses: data/sandbox/shortterm_trial_guesses.md.
1999-2023, benchmark S&P 500 with dividends (SPY, adjusted). 2024-26 not read. Verdict judged AFTER costs: 2 bps a trade on SPY, 10 bps on stocks. Cash earns zero. Mac only."""
import csv, duckdb, pandas as pd, numpy as np
END = "2023-12"; SPLIT = pd.Period("2015-01"); C_SPY = 2e-4; C_STK = 10
rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 4 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]
s = pd.DataFrame([(r[0][:10], float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows], columns=["d", "c", "h", "l", "o"])
s["d"] = pd.to_datetime(s.d); s = s[s.d <= "2023-12-31"].set_index("d"); s["r"] = s.c.pct_change()
mon = lambda r: ((1 + r).groupby(r.index.to_period("M")).prod() - 1).loc["1999-01":END]
b = mon(s.r)
def stats(r, name, bench=None):
    r = r.dropna(); n = len(r) / 12; v = (1 + r).cumprod(); cagr = v.iloc[-1] ** (1 / n) - 1; dd = (v / v.cummax() - 1).min(); sh = r.mean() / r.std() * np.sqrt(12)
    out = dict(name=name, cagr=cagr, dd=dd, sharpe=sh)
    if bench is not None:
        ok = []
        for a, z in ((r.index.min(), SPLIT - 1), (SPLIT, r.index.max())):
            x = r[(r.index >= a) & (r.index <= z)]; y = bench[(bench.index >= a) & (bench.index <= z)]
            cg = lambda q: (1 + q).prod() ** (12 / len(q)) - 1; shp = lambda q: q.mean() / q.std() * np.sqrt(12)
            ok.append((cg(x) > cg(y), shp(x) > shp(y), cg(x), cg(y), shp(x), shp(y)))
        out["verdict"] = "VALIDATED" if all(o[0] and o[1] for o in ok) else ("TRADE-OFF" if all(o[0] or o[1] for o in ok) else "NO EDGE")
        out["halves"] = " | ".join(f"{o[2]:.1%} vs {o[3]:.1%}, Sharpe {o[4]:.2f} vs {o[5]:.2f}" for o in ok)
    return out
def show(o): print(f"  {o['name']:44s} growth {o['cagr']:6.1%}  worst fall {o['dd']:5.0%}  Sharpe {o['sharpe']:5.2f} " + (f" {o['verdict']:9s} [{o['halves']}]" if "verdict" in o else ""))
def both(gross, net, label, extra=""):
    show(stats(gross, label + ", before costs")); show(stats(net, label + ", AFTER costs", b))
    if extra: print("  " + extra)
def since(r, a): x = r[r.index >= a]; return (1 + x).prod() ** (12 / len(x)) - 1
print("Short-term trial, 1999-2023. Verdict is on the after-costs line. Halves: 1999-2014 | 2015-2023, strategy vs S&P."); show(stats(b, "S&P 500 with dividends"))
# 1 Overnight only
ov = s.o / s.c.shift() - 1; intr = s.c / s.o - 1
print("\n1 OVERNIGHT ONLY (Cooper, Cici, Gulen 2008): own SPY from the close to the next open, every day"); both(mon(ov), mon(ov - 2 * C_SPY), "overnight only", f"daytime only (open to close), before costs: growth {stats(mon(intr), '')['cagr']:.1%} | after publication (2009-23): overnight net {since(mon(ov - 2 * C_SPY), '2009-01'):.1%}, gross {since(mon(ov), '2009-01'):.1%}, S&P {since(b, '2009-01'):.1%} | about 504 trades a year")
# 2 RSI-2 (Connors): buy at close when 2-day RSI < 10 and close above 200-day average; sell at close when close above 5-day average
d = s.c.diff(); ag = d.clip(lower=0).ewm(alpha=.5, adjust=False).mean(); al = (-d.clip(upper=0)).ewm(alpha=.5, adjust=False).mean(); rsi = 100 - 100 / (1 + ag / al)
sma200 = s.c.rolling(200).mean(); sma5 = s.c.rolling(5).mean(); pos = np.zeros(len(s)); held = 0; trades = []; entry = None
for i in range(200, len(s)):
    if not held and rsi.iloc[i] < 10 and s.c.iloc[i] > sma200.iloc[i]: held = 1; entry = i
    elif held and s.c.iloc[i] > sma5.iloc[i]: held = 0; trades.append((s.index[entry], s.c.iloc[i] / s.c.iloc[entry] - 1, i - entry))
    pos[i] = held
pos = pd.Series(pos, index=s.index); g = pos.shift().fillna(0) * s.r; net = g - pos.diff().abs().fillna(0) * C_SPY
tr = pd.DataFrame(trades, columns=["d", "ret", "days"]); tr = tr[tr.d >= "1999-01-01"]
print("\n2 RSI-2 DIP BUYING ON SPY (Connors 2008)"); both(mon(g), mon(net), "RSI-2", f"{len(tr)} trades, {(tr.ret > 0).mean():.0%} won, average {tr.ret.mean():.2%} over {tr.days.mean():.1f} days, in the market {pos.loc['1999':].mean():.0%} of days | won by half: {(tr[tr.d < '2015'].ret > 0).mean():.0%}, {(tr[tr.d >= '2015'].ret > 0).mean():.0%} | after publication (2009-23): net {since(mon(net), '2009-01'):.1%}, S&P {since(b, '2009-01'):.1%}")
# 3 Turn of the month: last trading day of the month plus first three of the next
per = s.index.to_period("M"); rk = pd.Series(np.arange(len(s)), index=s.index).groupby(per).rank(); rkr = pd.Series(np.arange(len(s)), index=s.index).groupby(per).rank(ascending=False)
inwin = ((rk <= 3) | (rkr == 1)).astype(float); g = inwin * s.r; p = inwin.shift(-1).fillna(0); net = g - p.diff().abs().fillna(0) * C_SPY
x = s.r.loc["1999":]; w = inwin.loc["1999":]
print("\n3 TURN OF THE MONTH (Ariel 1987; Lakonishok & Smidt 1988)"); both(mon(g), mon(net), "turn of the month", f"average day in the window {x[w == 1].mean():.3%}, other days {x[w == 0].mean():.3%} | rest of the month only, before costs: growth {stats(mon((1 - inwin) * s.r), '')['cagr']:.1%} | window days by half: {x[(w == 1) & (x.index < '2015')].mean():.3%}, {x[(w == 1) & (x.index >= '2015')].mean():.3%}")
# 6 Faber 10-month average
mc = s.c.groupby(per).last(); sig = (mc > mc.rolling(10).mean()).astype(float); mr = mc.pct_change(); g = (sig.shift() * mr).loc["1999-01":END]; net = (sig.shift() * mr - sig.diff().abs().shift() * C_SPY).loc["1999-01":END]
faber = (g, net, f"in the market {sig.shift().loc['1999-01':END].mean():.0%} of months, {int(sig.diff().abs().loc['1999-01':END].sum())} trades | after publication (2008-23): net {since(net, '2008-01'):.1%}, S&P {since(b, '2008-01'):.1%}")
# Stocks: liquid universe = 1,000 most-traded US stocks priced $5+, set from the 12 months to the prior month-end
c = duckdb.connect()
c.execute("""CREATE TABLE u AS WITH mu AS (SELECT ticker, m, px, sum(dollar_volume) OVER w dv12, count(*) OVER w n FROM 'data/_work/monthly_sep.parquet' WHERE m <= DATE '2023-12-01' WINDOW w AS (PARTITION BY ticker ORDER BY m ROWS 11 PRECEDING))
  SELECT ticker, m FROM mu WHERE n = 12 AND px >= 5 QUALIFY rank() OVER (PARTITION BY m ORDER BY dv12 DESC) <= 1000""")
# 4 Weekly reversal
wk = c.execute("""WITH w AS (SELECT ticker, wk, last_day, adj / lag(adj) OVER t - 1 r, lag(wk) OVER t pwk, lead(adj) OVER t / adj - 1 nxt, lead(wk) OVER t nwk FROM 'data/_work/weekly_sep.parquet' WINDOW t AS (PARTITION BY ticker ORDER BY wk))
  SELECT w.wk, w.ticker, w.r, CASE WHEN nwk IS NOT NULL AND nwk <= wk + 14 THEN nxt ELSE 0 END nxt FROM w JOIN u ON u.ticker = w.ticker AND u.m = date_trunc('month', w.last_day) - INTERVAL 1 MONTH
  WHERE pwk = wk - 7 AND r IS NOT NULL AND w.wk >= DATE '1998-12-21' AND w.wk <= DATE '2023-12-18' ORDER BY 1""").df()
res = {}; prev = {"lo": set(), "hi": set()}; turn = {"lo": [], "hi": []}
for k, x in wk.groupby("wk"):
    n = len(x) // 10; lo = x.nsmallest(n, "r"); hi = x.nlargest(n, "r"); row = {"all": x.nxt.mean()}
    for nm, q in (("lo", lo), ("hi", hi)):
        t = set(q.ticker); to = len(t - prev[nm]) / n; prev[nm] = t; turn[nm].append(to); row[nm] = q.nxt.mean(); row[nm + "_net"] = q.nxt.mean() - 2 * to * C_STK / 1e4; row[nm + "_25"] = q.nxt.mean() - 2 * to * 25 / 1e4
    res[pd.Timestamp(k) + pd.Timedelta(days=11)] = row
W = pd.DataFrame(res).T; wm = lambda col: ((1 + W[col]).groupby(W.index.to_period("M")).prod() - 1).loc["1999-01":END]
print("\n4 WEEKLY REVERSAL (Lehmann 1990; Jegadeesh 1990): each Friday buy last week's worst tenth of the liquid 1,000, hold one week"); both(wm("lo"), wm("lo_net"), "last week's losers", f"turnover {np.mean(turn['lo']) * 52:.0%} a year | at 25 bps a trade: growth {stats(wm('lo_25'), '')['cagr']:.1%} | last week's winners, before costs: {stats(wm('hi'), '')['cagr']:.1%} | all 1,000: {stats(wm('all'), '')['cagr']:.1%} | losers before costs by half: {since(wm('lo')[:'2014-12'], '1999-01'):.1%}, {since(wm('lo'), '2015-01'):.1%}")
# 5 and 7 Monthly reversal and momentum
m = c.execute("SELECT s.*, (u.ticker IS NOT NULL) inu FROM 'data/_work/monthly_sep.parquet' s LEFT JOIN u USING (ticker, m) WHERE s.m <= DATE '2023-12-01' ORDER BY ticker, m").df()
m["p"] = pd.to_datetime(m.m).dt.to_period("M"); gb = m.groupby("ticker", sort=False); m["r1"] = m.adj / gb.adj.shift(1) - 1; m["r6"] = m.adj / gb.adj.shift(6) - 1
m["nxt"] = gb.adj.shift(-1) / m.adj - 1; m.loc[(gb.p.shift(-1) - m.p).apply(lambda q: getattr(q, "n", 99)) != 1, "nxt"] = 0.0
R = m.pivot(index="p", columns="ticker", values="nxt").fillna(0.0)
# universe at month p uses the 12 months to p (as in the first trial)
c.execute("""CREATE TABLE u0 AS WITH mu AS (SELECT ticker, m, px, sum(dollar_volume) OVER w dv12, count(*) OVER w n FROM 'data/_work/monthly_sep.parquet' WHERE m <= DATE '2023-12-01' WINDOW w AS (PARTITION BY ticker ORDER BY m ROWS 11 PRECEDING)) SELECT ticker, m FROM mu WHERE n = 12 AND px >= 5 QUALIFY rank() OVER (PARTITION BY m ORDER BY dv12 DESC) <= 1000""")
U = m[m.inu].copy()
P = pd.period_range("1998-12", END, freq="M")
def run_monthly(col, top, hold, bps=0):
    coh = {}; ret = {}; turn = []
    for p in P[:-1]:
        x = U[(U.p == p) & U[col].notna()]; n = len(x) // 10; coh[p] = list((x.nlargest(n, col) if top else x.nsmallest(n, col)).ticker)
        live = [coh[q] for q in pd.period_range(p - (hold - 1), p, freq="M") if q in coh]; prev = coh.get(p - hold)
        to = 1.0 if prev is None else len(set(coh[p]) - set(prev)) / max(1, len(coh[p])); turn.append(to / hold)
        ret[p + 1] = np.mean([R.loc[p, t].mean() for t in live]) - 2 * turn[-1] * bps / 1e4
    return pd.Series(ret), np.mean(turn) * 12
g, to = run_monthly("r1", False, 1); net, _ = run_monthly("r1", False, 1, C_STK); hi, _ = run_monthly("r1", True, 1)
print("\n5 MONTHLY REVERSAL (Jegadeesh 1990): each month-end buy last month's worst tenth, hold one month"); both(g, net, "last month's losers", f"turnover {to:.0%} a year | last month's winners, before costs: {stats(hi, '')['cagr']:.1%}")
print("\n6 10-MONTH AVERAGE ON SPY (Faber 2007): own SPY when its month-end price is above its 10-month average, else cash"); both(faber[0], faber[1], "10-month average", faber[2])
g, to = run_monthly("r6", True, 6); net, _ = run_monthly("r6", True, 6, C_STK); lo, _ = run_monthly("r6", False, 6)
print("\n7 MOMENTUM 6/6 (Jegadeesh & Titman 1993): each month buy the best tenth by last 6 months' return, hold 6 months"); both(g, net, "6-month winners", f"turnover {to:.0%} a year | 6-month losers, before costs: {stats(lo, '')['cagr']:.1%} | winners in 2009: {((1 + g[g.index.year == 2009]).prod() - 1):.0%}, S&P {((1 + b[b.index.year == 2009]).prod() - 1):.0%}")
