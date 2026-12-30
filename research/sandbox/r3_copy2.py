"""Route 4, tests D7-D10 (and D1-D6 again) on whichever ledger is named: LEDGER=ledger (36 investors) or ledger80 (all of dataroma's list plus ours).
Usage: PYTHONPATH=. LEDGER=ledger python3 research/sandbox/r3_copy2.py prices|main|last|random|v6|growth        2024-26 not read."""
import sys; sys.path.insert(0, "research/sandbox")
import r3_lib as L
from r3_lib import *
import duckdb
NAME = os.environ.get("LEDGER", "ledger"); step = sys.argv[1]; f = f"{OUT}/copy_{NAME}.pkl"; c = duckdb.connect(); c.execute("SET memory_limit='1500MB'"); PANEL_ADV = F["adv"]; HAIR0, LAST0 = HAIR.copy(), LAST.copy()
q = c.execute(f"""SELECT investor, period, ticker, sum(weight) w, bool_or(coverage_jump) cj, any_value(qn) qn FROM 'data/{NAME}_quarters.parquet'
   WHERE ticker IS NOT NULL AND period <= DATE '2023-09-30' AND NOT small_book GROUP BY 1,2,3""").df(); q["period"] = pd.to_datetime(q.period)
def quarter_end(d):
    """Some reports carry the last trading day (29 Sep) or the filing date (12 Aug) instead of the quarter-end. Within 5 days of a quarter-end: that one; otherwise the quarter-end before."""
    e = d + pd.offsets.QuarterEnd(0); return e if (e - d).days <= 5 else d - pd.offsets.QuarterEnd(1)
sn = {d: quarter_end(d) for d in q.period.unique()}; q["src"] = q.period; q["period"] = q.src.map(sn); cnt_ = q.groupby(["investor", "period", "src"]).size().reset_index(name="c"); cnt_["exact"] = cnt_.src == cnt_.period
best = cnt_.sort_values(["exact", "c"], ascending=False).drop_duplicates(["investor", "period"])[["investor", "period", "src"]]; q = q.merge(best, on=["investor", "period", "src"]).drop(columns="src"); q["rk"] = q.sort_values("w", ascending=False).groupby(["investor", "period"]).cumcount()
if step == "prices":
    tl = q[(q.w >= .005) | (q.rk < 5)].ticker.unique(); print("investors", q.investor.nunique(), "stocks", len(tl)); A = np.full((len(DAYS), len(tl)), np.nan, "float32"); V = A.copy(); dv = DAYS.values
    for a in range(0, len(tl), 700):
        part = tl[a:a + 700]; c.register("tl", pd.DataFrame({"ticker": part, "j": np.arange(a, a + len(part))}))
        r = c.execute(f"SELECT s.date, t.j, s.closeadj::FLOAT a, (s.close*s.volume)::FLOAT v FROM 'data/sharadar/stocks.parquet' s JOIN tl t USING (ticker) WHERE s.date>=DATE '1999-01-01' AND s.date<=DATE '{END}' AND s.closeadj>0").df(); c.unregister("tl")
        d = pd.to_datetime(r.date).values; i = np.minimum(np.searchsorted(dv, d), len(dv) - 1); ok = dv[i] == d; A[i[ok], r.j.values[ok]] = r.a.values[ok]; V[i[ok], r.j.values[ok]] = r.v.values[ok]
    m = c.execute("SELECT ticker, max(lastpricedate) l FROM 'data/sharadar/tickers.parquet' WHERE \"table\"='SEP' GROUP BY 1").df().set_index("ticker").l; l = pd.to_datetime(m.reindex(tl))
    ac = c.execute("SELECT ticker, date, action FROM 'data/sharadar/actions.parquet' WHERE action IN ('bankruptcyliquidation','regulatorydelisting')").df(); ac["date"] = pd.to_datetime(ac.date); hair = np.ones(len(tl)); ix = {t: j for j, t in enumerate(tl)}
    for t, d, a in ac.values:
        if t in ix and abs((l.iloc[ix[t]] - d).days) <= 60: hair[ix[t]] = min(hair[ix[t]], 0.0 if a == "bankruptcyliquidation" else .7)
    P = [p for p in sorted(q.period.unique()) if pd.Timestamp("2000-06-01") <= pd.Timestamp(p)]; B = np.array([np.searchsorted(dv, np.datetime64(pd.Timestamp(p) + pd.Timedelta(days=47))) for p in P]); ADVQ = np.full((len(P), len(tl)), np.nan)
    for a, e in enumerate(B): x = V[e - 63:e]; ADVQ[a] = np.nanmedian(np.where(np.isnan(x), 0, x), 0)
    pickle.dump(dict(tl=tl, A=A, P=P, B=B, ADVQ=ADVQ, last=np.searchsorted(dv, l.fillna(pd.Timestamp("1990-01-01")).values, side="right") - 1, hair=hair), open(f, "wb"), protocol=4); print("saved"); sys.exit()
Z = pickle.load(open(f, "rb")); tl, A, P, BUYQ, ADVQ = Z["tl"], Z["A"], Z["P"], Z["B"], Z["ADVQ"]; ix = {t: j for j, t in enumerate(tl)}; m = len(P)
q = q[q.ticker.isin(ix)]; q["j"] = q.ticker.map(ix); q["k"] = q.period.map({p: a for a, p in enumerate(P)}); q = q.dropna(subset=["k"]); q["k"] = q.k.astype(int)
pr = np.array([(~np.isnan(A[e - 5:e + 1])).any(0) for e in BUYQ]); q = q[pr[q.k.values, q.j.values]].copy(); q["rk"] = q.sort_values("w", ascending=False).groupby(["investor", "k"]).cumcount()
prev = q[["investor", "k", "j", "w"]].assign(k=q.k + 1).rename(columns={"w": "w0"}); q = q.merge(prev, on=["investor", "k", "j"], how="left"); had = set(zip(q.investor, q.k)); q["prior"] = [(a, b - 1) in had for a, b in zip(q.investor, q.k)]; q["new"] = q.w0.isna() & q.prior & ~q.cj.astype(bool)
use_copy = lambda: (setattr(L, "ADJ", A), setattr(L, "LAST", Z["last"]), setattr(L, "HAIR", Z["hair"])); use_panel = lambda: (setattr(L, "ADJ", ADJ), setattr(L, "LAST", LAST0), setattr(L, "HAIR", HAIR0)); SPL = pd.Timestamp("2011-12-31"); K0 = [i for i, p in enumerate(P) if pd.Timestamp(p) == pd.Timestamp("2011-12-31")][0]
def W_from(rows):
    W = [{} for _ in range(m)]
    for k, g in rows.groupby("k"): s = g.groupby("j").x.sum(); W[k] = (s / s.sum()).to_dict()
    return W
def run(label, W, start=0, split=SPL):
    r = report(label, W, split=split, start=start, checks_buy=BUYQ, adv=ADVQ); sp = spy_row(DAYS[BUYQ[start]], split=split); print(line(r, f"{verdict(r, sp)} vs S&P ({sp['g1']:.1%} | {sp['g2']:.1%}; Sharpe {sp['sh1']:.2f} | {sp['sh2']:.2f})"), flush=True); return r
def series(start, minq=20, share=.9):
    """each investor's five largest, copied, from quarter `start`"""
    out = {}
    for inv, g in q[q.rk < 5].groupby("investor"):
        ks = set(g.k); st = next((k for k in range(start, m) if k in ks), None)
        if st is None or m - st < minq or len([k for k in range(st, m) if k in ks]) < share * (m - st): continue
        out[inv] = simulate(W_from(g.assign(x=1.0)), start=st, checks_buy=BUYQ, adv=ADVQ)[0]
    return out
if step == "main":
    use_copy(); print("investors:", q.investor.nunique()); print(HEAD); hold4 = lambda r: pd.concat([r.assign(k=r.k + d) for d in range(4)]).query("k < @m")
    run("D1 single largest holding of each", W_from(q[q.rk < 1].assign(x=1.0))); run("D2 five largest of each", W_from(q[q.rk < 5].assign(x=1.0)))
    n1 = q[q.w >= .01].groupby(["k", "j"]).agg(x=("investor", "nunique"), w=("w", "sum")).reset_index().sort_values(["k", "x", "w"], ascending=[True, False, False]); run("D3 twenty most widely held", W_from(n1[n1.groupby("k").cumcount() < 20].assign(x=1.0)))
    run("D4 new buys of 3%+, held a year", W_from(hold4(q[q.new & (q.w >= .03)].assign(x=1.0)[["k", "j", "x"]]))); cl = q[q.new & (q.w >= .01)].groupby(["k", "j"]).investor.nunique().reset_index(name="c"); run("D5 new buys by 2+ investors, held a year", W_from(hold4(cl[cl.c >= 2].assign(x=1.0)[["k", "j", "x"]])))
    pat = q.investor.str.contains("Buffett|Munger|Akre|Ruane|Li Lu|Pabrai|Spier|Terry Smith|Russo|Weitz|Hawkins|Klarman|Ackman|ValueAct|Gayner"); run("D6 patient investors' five largest", W_from(q[pat & (q.rk < 5)].assign(x=1.0)))
if step == "last":
    use_copy(); s = series(0, 24, .85); print("investors with a usable record:", len(s)); R = pd.DataFrame({k: v[v.index.isin(DAYS[BUYQ])].reindex(DAYS[BUYQ]) for k, v in s.items()}); sp = SPY[DAYS[BUYQ]]
    a, b, z = DAYS[BUYQ[K0]], DAYS[BUYQ[K0 + 24]], DAYS[-1]; X = pd.DataFrame(s).reindex([a, b, z]); y1 = (X.loc[b] / X.loc[a]) ** (1 / 6) - 1; y2 = (X.loc[z] / X.loc[b]) ** (365.25 / (z - b).days) - 1; ok = y1.notna() & y2.notna(); g1, g2 = (SPY[b] / SPY[a]) ** (1 / 6) - 1, (SPY[z] / SPY[b]) ** (365.25 / (z - b).days) - 1
    rc = y1[ok].rank().corr(y2[ok].rank()); T = y1[ok].rank(ascending=False) <= ok.sum() / 4; print(f"D9 {a.date()}-{b.date()} against {b.date()}-{z.date()}, {ok.sum()} investors: rank correlation {rc:+.2f}. Best quarter in the first half made {y1[ok][T].mean():.1%} (S&P {g1:.1%}), then {y2[ok][T].mean():.1%} (S&P {g2:.1%}, everyone {y2[ok].mean():.1%}); {np.mean(y2[ok][T] > g2):.0%} of them beat the S&P in the second half, against {np.mean(y2[ok][~T] > g2):.0%} of the rest")
    for lab, side in (("best", -1), ("worst", 1)):
        rows = []
        for k in range(20, m, 4):
            past = (R.iloc[k] / R.iloc[k - 20]).dropna(); past = past[[(i, k) in had for i in past.index]]
            if len(past) < 8: continue
            pick = past.sort_values(ascending=side > 0).index[:max(2, len(past) // 4)]; rows.append(q[(q.rk < 5) & q.investor.isin(pick) & (q.k >= k) & (q.k < k + 4)])
        W = W_from(pd.concat(rows).assign(x=1.0)); st = next(i for i in range(m) if W[i]); run(f"D9 copy the {lab} quarter by past 5 years", W, start=st)
    st = next(i for i in range(m) if i >= 20); run("   (copy everyone, same dates)", W_from(q[q.rk < 5].assign(x=1.0)), start=st)
    res = sorted(((stats(v[DAYS[BUYQ[K0]]:])[0] - stats(SPY[max(v.index[0], DAYS[BUYQ[K0]]):])[0], k, *stats(v[DAYS[BUYQ[K0]]:]), max(v.index[0], DAYS[BUYQ[K0]]).year) for k, v in series(K0).items()), reverse=True)
    print(f"D10 five largest copied since 2012 (or first report): {sum(r[0] > 0 for r in res)} of {len(res)} beat the S&P; with a better Sharpe too: {sum(r[0] > 0 and r[3] > stats(SPY[DAYS[BUYQ[K0]]:])[1] for r in res)}"); [print(f"   {r[1][:46]:46s} {r[2]:6.1%} ({r[0]:+5.1%} against the S&P)  Sharpe {r[3]:.2f}  worst fall {r[4]:.0%}  from {r[5]}") for r in res]
if step == "random":                        # D10: how many would beat it by luck? random five-stock holders from the 500 largest companies
    use_panel(); rng = np.random.default_rng(5); big = pd.DataFrame(np.where((F["nd"] >= 200) & ~np.isnan(np.stack([np.asarray(ADJ[e]) for e in BUY])), F["mcap"], np.nan)).rank(axis=1, ascending=False).values <= 500; g0 = stats(SPY[DAYS[BUY[0]]:])[0]; out = []; dd = []
    for t in range(150):
        held = []; W = []
        for i in range(n): held = [j for j in held if big[i, j] and rng.random() > .25]; pool = np.setdiff1d(np.flatnonzero(big[i]), held); held = held + list(rng.choice(pool, 5 - len(held), replace=False)); W.append({int(j): .2 for j in held})
        g, _, d = stats(simulate(W)[0]); out.append(g); dd.append(d)
    out = np.array(out); print(f"D10 luck: 150 random five-stock holders from the 500 largest: {np.mean(out > g0):.0%} beat the S&P ({g0:.1%}); median {np.median(out):.1%}, best tenth above {np.percentile(out, 90):.1%}, worst tenth below {np.percentile(out, 10):.1%}; typical worst fall {np.median(dd):.0%}")
if step == "v6":
    import v7_lib as V; M = V.members(); per = {d: (f"{int(d[:4]) - 1}-12-31" if d[5:7] == "03" else f"{d[:4]}-06-30") for d in V.DATES}; cnt = q[q.w >= .03].groupby(["period", "ticker"]).investor.nunique(); print(V.HEAD); print(V.line(V.v6(), False))
    H = np.zeros_like(M, dtype=int)
    for i, d in enumerate(V.DATES):
        for t, x in cnt.loc[pd.Timestamp(per[d])].items():
            if t in V.IX: H[i, V.IX[t]] = x
    eq = lambda K: K / np.maximum(K.sum(1, keepdims=True), 1)
    for k in (1, 2, 3): K = M & (H >= k); print(V.line(V.score(V.weights(K), f"D7 v6 names {k}+ of them hold at 3%+, by size"))); print(V.line(V.score(eq(K), "   the same, equal money")))
    print(V.line(V.score(V.weights(M & (H == 0)), "   v6 names none of them hold at 3%+")))
if step == "growth":
    gi = q.investor.str.contains("Viking|Tiger Global|Coatue|Lone Pine|Baillie|Druckenmiller"); pt = {t: j for j, t in enumerate(TK)}; cks = pd.DatetimeIndex(CHECKS); x = q[gi & q.new & (q.w >= .02) & (q.k >= K0)]; ent = []
    for r in x.itertuples():
        i = int(np.searchsorted(cks.values, np.datetime64(r.period), side="right")) - 1; j = pt.get(r.ticker)
        if j is not None and i >= 0 and 1e9 <= np.nan_to_num(F["mcap"][i, j]) <= 2e10: ent.append((r.investor, r.k, r.j))
    rows = []
    for inv, k, j in ent:
        kk = k
        while kk < m and len(q[(q.investor == inv) & (q.k == kk) & (q.j == j)]): rows.append((kk, j, 1.0)); kk += 1
    use_copy(); print("new positions:", len(ent)); print(HEAD); run("D8 $1-20bn new buys by growth investors, until sold", W_from(pd.DataFrame(rows, columns=["k", "j", "x"]).drop_duplicates(["k", "j"])), start=K0, split=SPLIT)
