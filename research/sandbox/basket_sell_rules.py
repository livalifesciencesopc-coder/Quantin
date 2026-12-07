"""The size-weighted basket of good businesses among the 100 largest: what to do when a company shrinks, leaves the top 100 or fails the screen.
Four membership rules, same entry (passes screen v4 and is among the 100 largest non-financial companies), weights by size at every scan. Mar 2012-Dec 2023; 2024-26 not read. Mac only."""
import duckdb
exec(open("research/sandbox/hindsight_rules.py").read().split("RULES = {")[0])
c2 = duckdb.connect(); mm = c2.execute("SELECT ticker, m, sum(dollar_volume) OVER (PARTITION BY ticker ORDER BY m ROWS 11 PRECEDING) dv12 FROM 'data/_work/monthly_sep.parquet' WHERE m <= DATE '2023-12-01'").df(); mm["m"] = pd.to_datetime(mm.m)
for D in DATES:
    g = G[D]; dv = mm[mm.m == pd.Timestamp(D[:8] + "01")].set_index("ticker").dv12; g["cap"] = g.mcap.where(dv.reindex(g.index) >= .15 * g.mcap)
    if D == "2021-09-30": g.loc["NVDA", "cap"] = G["2021-03-31"].loc["NVDA", "cap"] * P[D].c["NVDA"] / P["2021-03-31"].c["NVDA"]
    g["capr"] = g.cap.where(g.nonfin).rank(ascending=False)
def sim(rule, buf=150):
    M = set(); fails = {}; V = [1.0]; wprev = {}; turn = []; exits = []; n = []; entered = set()
    for i, D in enumerate(DATES):
        g = G[D]; good_ = lambda t: t in g.index and bool(g.GOOD.get(t, False)); rk = lambda t: g.capr.get(t, np.nan) if t in g.index else np.nan
        enter = {t for t in g.index[(g.GOOD & (g.capr <= 100)).fillna(False)] if fresh(D, t)}
        keep = set()
        for t in M:
            if not fresh(D, t) or t not in g.index: exits.append((D[:7], t, "stopped trading / left the data")); continue
            fails[t] = fails.get(t, 0) + 1 if not good_(t) else 0; r_ = rk(t); out_size = not (r_ <= 100)
            if rule == "strict": why = "failed the screen" if not good_(t) else ("left the top 100" if out_size else None)
            elif rule == "buffer": why = "failed the screen twice" if fails[t] >= 2 else ("fell below 150th" if not (r_ <= buf) and not np.isnan(r_) else None)
            elif rule == "screen-only": why = "failed the screen twice" if fails[t] >= 2 else None
            else: why = None
            if why: exits.append((D[:7], t, why))
            else: keep.add(t)
        M = keep | enter; entered |= enter
        cap = pd.Series({t: (g.cap.get(t) if pd.notna(g.cap.get(t)) else g.mcap.get(t)) for t in M}); w = (cap / cap.sum()).to_dict()
        turn.append(.5 * sum(abs(w.get(t, 0) - wprev.get(t, 0)) for t in set(w) | set(wprev)) if i else 0.0); n.append(len(M))
        r = {t: P[bounds[i + 1]].c.get(t, np.nan) / P[D].c[t] - 1 for t in M}; r = {t: (0.0 if pd.isna(v) else v) for t, v in r.items()}
        port = sum(w[t] * r[t] for t in M); V.append(V[-1] * (1 + port)); wprev = {t: w[t] * (1 + r[t]) / (1 + port) for t in M}
    return dict(g=V[-1] ** (1 / T) - 1, g1=V[iM] ** (1 / T1) - 1, g2=(V[-1] / V[iM]) ** (1 / T2) - 1, worst=min(V[i + 1] / V[i] - 1 for i in range(len(V) - 1)), fin=V[-1], turn=np.mean(turn[1:]) * 2, n=np.mean(n), nend=n[-1], exits=exits, entered=len(entered), M=M, w=w)
print(f"S&P 500: {SP['g']:.1%} a year ({SP['g1']:.1%} | {SP['g2']:.1%}), worst half-year {SP['worst']:.1%}\n")
print(f"{'selling rule':58s} {'growth':>7s} {'1st half':>9s} {'2nd half':>9s} {'worst 6m':>9s} {'$1 ->':>6s} {'holdings':>9s} {'traded/yr':>10s} {'ever held':>10s} {'sales':>6s}")
R = {}
for k, rule in (("1 strict: out the day it fails the screen or leaves the top 100", "strict"), ("2 buffer: out after failing twice, or falling below 150th", "buffer"), ("3 screen only: out after failing twice; size never forces a sale", "screen-only"), ("4 hold forever: never sold", "forever")):
    r = sim(rule); R[rule] = r
    print(f"{k:58s} {r['g']:7.1%} {r['g1']:9.1%} {r['g2']:9.1%} {r['worst']:9.1%} {r['fin']:6.2f} {r['n']:9.0f} {r['turn']:10.0%} {r['entered']:10d} {len(r['exits']):6d}")
for rule in ("strict", "buffer", "screen-only"):
    ex = pd.DataFrame(R[rule]["exits"], columns=["d", "t", "why"]); print(f"\n{rule}: reasons for sales:", ex.why.value_counts().to_dict())
    print("  " + "; ".join(f"{a} {b} ({c})" for a, b, c in R[rule]["exits"])[:1500])
# what happened to companies after the strict rule sold them: return from sale date to end, vs S&P
ex = pd.DataFrame(R["strict"]["exits"], columns=["d", "t", "why"]); ex = ex[ex.why != "stopped trading / left the data"]; rows = []
for _, e in ex.iterrows():
    D = next(x for x in DATES if x[:7] == e.d)
    if e.t in P[END].index and e.t in P[D].index: rows.append((e.why, P[END].c[e.t] / P[D].c[e.t], spy_level(END) / spy_level(D)))
q = pd.DataFrame(rows, columns=["why", "stock", "spx"]); q["ahead"] = q.stock > q.spx
print("\nafter a strict-rule sale, did the stock go on to beat the S&P to the end of 2023?"); print(q.groupby("why").agg(sales=("ahead", "size"), beat_sp=("ahead", "mean"), median_stock=("stock", "median"), median_sp=("spx", "median")).round(2).to_string())
r = R["buffer"]; print("\nbuffer rule, holdings at the last scan:", ", ".join(f"{t} {v:.0%}" for t, v in sorted(r["w"].items(), key=lambda kv: -kv[1])[:15]), f"... {len(r['w'])} in all")
