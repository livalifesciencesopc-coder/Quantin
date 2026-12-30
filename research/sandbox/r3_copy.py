"""Route 4: copying 36 famous investors from their 13F filings, bought after the filing deadline. Train to 2011, validate 2012-2023. 2024-26 not read.
Guesses: research/sandbox/guesses_route4_copying.md (written first)."""
import sys; sys.path.insert(0, "research/sandbox")
import r3_lib as L
from r3_lib import *
import duckdb
c = duckdb.connect(); c.execute("SET memory_limit='1800MB'")
f = f"{OUT}/copy_px.pkl"
q = c.execute(f"""SELECT investor, period, ticker, sum(weight) w, bool_or(coverage_jump) cj, any_value(qn) qn, min(first_period) fp FROM 'data/ledger_quarters.parquet'
   WHERE ticker IS NOT NULL AND period <= DATE '2023-09-30' AND NOT small_book GROUP BY 1,2,3""").df(); q["period"] = pd.to_datetime(q.period)
if not os.path.exists(f):
    tl = q[q.w >= .005].ticker.unique(); c.register("tl", pd.DataFrame({"ticker": tl, "j": np.arange(len(tl))}))
    r = c.execute(f"SELECT s.date, t.j, s.closeadj::FLOAT a, (s.close*s.volume)::FLOAT v FROM 'data/sharadar/stocks.parquet' s JOIN tl t USING (ticker) WHERE s.date>=DATE '1999-01-01' AND s.date<=DATE '{END}' AND s.closeadj>0").df()
    i = np.searchsorted(DAYS.values, pd.to_datetime(r.date).values); A = np.full((len(DAYS), len(tl)), np.nan, "float32"); V = A.copy(); ok = (i < len(DAYS)); ok &= DAYS.values[np.minimum(i, len(DAYS) - 1)] == pd.to_datetime(r.date).values
    A[i[ok], r.j.values[ok]] = r.a.values[ok]; V[i[ok], r.j.values[ok]] = r.v.values[ok]
    m = c.execute("SELECT ticker, max(lastpricedate) l FROM 'data/sharadar/tickers.parquet' WHERE \"table\"='SEP' GROUP BY 1").df().set_index("ticker").l
    ac = c.execute("SELECT ticker, date, action FROM 'data/sharadar/actions.parquet' WHERE action IN ('bankruptcyliquidation','regulatorydelisting')").df(); ac["date"] = pd.to_datetime(ac.date)
    l = pd.to_datetime(m.reindex(tl)); hair = np.ones(len(tl)); ix = {t: j for j, t in enumerate(tl)}
    for t, d, a in ac.values:
        if t in ix and abs((l.iloc[ix[t]] - d).days) <= 60: hair[ix[t]] = min(hair[ix[t]], 0.0 if a == "bankruptcyliquidation" else .7)
    pickle.dump(dict(tl=tl, A=A, V=V, last=np.searchsorted(DAYS.values, l.fillna(pd.Timestamp("1990-01-01")).values, side="right") - 1, hair=hair), open(f, "wb"), protocol=4)
Z = pickle.load(open(f, "rb")); tl, A = Z["tl"], Z["A"]; ix = {t: j for j, t in enumerate(tl)}; L.ADJ, L.LAST, L.HAIR = A, Z["last"], Z["hair"]
P = [p for p in sorted(q.period.unique()) if pd.Timestamp("2000-06-01") <= pd.Timestamp(p)]
BUYQ = np.array([np.searchsorted(DAYS.values, np.datetime64(pd.Timestamp(p) + pd.Timedelta(days=47))) for p in P]); ADVQ = np.full((len(P), len(tl)), np.nan)
for a, e in enumerate(BUYQ): V = Z["V"][e - 63:e]; ADVQ[a] = np.nanmedian(np.where(np.isnan(V), 0, V), 0)
q = q[q.ticker.isin(ix)]; q["j"] = q.ticker.map(ix); q["k"] = q.period.map({p: a for a, p in enumerate(P)}); q = q.dropna(subset=["k"]); q["k"] = q.k.astype(int)
pr = np.array([~np.isnan(np.nan_to_num(A[e - 5:e + 1], nan=np.nan)).all(0) for e in BUYQ]) if False else np.array([(~np.isnan(A[e - 5:e + 1])).any(0) for e in BUYQ]); q = q[pr[q.k.values, q.j.values]]
prev = q[["investor", "k", "j", "w"]].assign(k=q.k + 1).rename(columns={"w": "w0"}); q = q.merge(prev, on=["investor", "k", "j"], how="left"); had = set(zip(q.investor, q.k)); q["prior"] = [(a, b - 1) in had for a, b in zip(q.investor, q.k)]
q["new"] = q.w0.isna() & q.prior & ~q.cj.astype(bool); SPL = pd.Timestamp("2011-12-31"); m = len(P); count = 0
def W_from(rows):   # rows: DataFrame k, j, x (stake units) -> equal unit money
    W = [{} for _ in range(m)]
    for k, g in rows.groupby("k"): s = g.groupby("j").x.sum(); W[k] = (s / s.sum()).to_dict()
    return W
def run(label, W, start=0, split=SPL):
    global count; count += 1
    r = report(label, W, split=split, start=start, checks_buy=BUYQ, adv=ADVQ); sp = spy_row(DAYS[BUYQ[start]], split=split)
    print(line(r, f"{verdict(r, sp)} vs S&P ({sp['g1']:.1%} | {sp['g2']:.1%}; Sharpe {sp['sh1']:.2f} | {sp['sh2']:.2f})"), flush=True); return r
def hold4(rows):    # stay 4 quarters
    return pd.concat([rows.assign(k=rows.k + d) for d in range(4)]).query("k < @m")
if __name__ == "__main__":
    print(HEAD); rk = q.sort_values("w", ascending=False).groupby(["investor", "k"]).cumcount(); q["rk"] = rk
    run("D1 single largest holding of each", W_from(q[q.rk < 1].assign(x=1.0))); run("D2 five largest of each", W_from(q[q.rk < 5].assign(x=1.0)))
    n1 = q[q.w >= .01].groupby(["k", "j"]).agg(x=("investor", "nunique"), w=("w", "sum")).reset_index().sort_values(["k", "x", "w"], ascending=[True, False, False]); n1 = n1[n1.groupby("k").cumcount() < 20]
    run("D3 twenty most widely held", W_from(n1.assign(x=1.0)))
    run("D4 new buys of 3%+, held a year", W_from(hold4(q[q.new & (q.w >= .03)].assign(x=1.0)[["k", "j", "x"]])))
    cl = q[q.new & (q.w >= .01)].groupby(["k", "j"]).investor.nunique().reset_index(name="c"); run("D5 new buys by 2+ investors, held a year", W_from(hold4(cl[cl.c >= 2].assign(x=1.0)[["k", "j", "x"]])))
    pat = q.investor.str.contains("Buffett|Munger|Akre|Ruane|Li Lu|Pabrai|Spier|Smith|Russo|Weitz|Hawkins|Klarman|Ackman|ValueAct|Gayner"); run("D6 patient investors' five largest", W_from(q[pat & (q.rk < 5)].assign(x=1.0)))
    print("variants:", count, "| average names matched per quarter:", int(q.groupby("k").j.nunique().mean()))
    print("\nBy investor: five largest holdings copied, 2012-2023 (growth a year; S&P %.1f%%)" % (100 * spy_row(DAYS[BUYQ[P.index(np.datetime64('2011-12-31'))]] if False else DAYS[BUYQ[[i for i, p in enumerate(P) if pd.Timestamp(p) == pd.Timestamp('2011-12-31')][0]]])["g"]))
    k0 = [i for i, p in enumerate(P) if pd.Timestamp(p) == pd.Timestamp("2011-12-31")][0]; res = []
    for inv, g in q[(q.rk < 5)].groupby("investor"):
        ks = set(g.k); st = next((k for k in range(k0, m) if k in ks), None)
        if st is None or m - st < 20 or len([k for k in range(st, m) if k in ks]) < .9 * (m - st): continue
        W = W_from(g.assign(x=1.0)); s, *_ = simulate(W, start=st, checks_buy=BUYQ, adv=ADVQ); sp = SPY[s.index[0]:]; a, b = stats(s), stats(sp); res.append((a[0] - b[0], inv, a[0], b[0], a[1], b[1], a[2]))
    for d, inv, g, sp, s1, s2, dd in sorted(res, reverse=True): print(f"   {inv[:44]:44s} {g:6.1%} vs {sp:5.1%} ({d:+5.1%})  Sharpe {s1:.2f} vs {s2:.2f}  worst fall {dd:.0%}")
