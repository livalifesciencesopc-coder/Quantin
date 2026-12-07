"""Follow-up to hindsight_rules.py, written AFTER seeing its results (so these are second-look tests and count as such).
1. Market-cap errors removed: a company's cap is trusted only if its last 12 months' trading was at least 15% of that cap (ENLK, HUTC, POLY etc. were false giants).
2. Rules C and D re-run on clean caps. 3. New: E = the ten largest good businesses (passes screen v4, ranked by size). 4. Size-weighted baskets, including all non-financials as the reference. Mac only."""
import duckdb
exec(open("research/sandbox/hindsight_rules.py").read().split("RULES = {")[0])
c2 = duckdb.connect(); mm = c2.execute("SELECT ticker, m, sum(dollar_volume) OVER (PARTITION BY ticker ORDER BY m ROWS 11 PRECEDING) dv12 FROM 'data/_work/monthly_sep.parquet' WHERE m <= DATE '2023-12-01'").df(); mm["m"] = pd.to_datetime(mm.m)
drop = {}
for D in DATES:
    g = G[D]; dv = mm[mm.m == pd.Timestamp(D[:8] + "01")].set_index("ticker").dv12; g["dv12"] = dv.reindex(g.index); g["cap"] = g.mcap.where(g.dv12 >= .15 * g.mcap)
    drop[D] = list(g[g.nonfin & g.cap.isna() & (g.mcap.rank(ascending=False) <= 60)].index); g["capr"] = g.cap.where(g.nonfin).rank(ascending=False); g["gcapr"] = g.cap.where(g.GOOD).rank(ascending=False)
print("largest caps not trusted (examples):", sorted({t for v in drop.values() for t in v})[:40])
RULES = {
 "A  screen v4, top ten by grade then margin":     (lambda g: g.GOOD, ["grades", "op_margin", "mcap"]),
 "C  growing giants (clean): 50 largest, sales +10%": (lambda g: (g.capr <= 50) & (g.sales_growth_1y >= .10), ["sales_growth_1y", "cap"]),
 "D  ten largest (clean), held while in top 20":   (lambda g: g.capr <= 20, ["cap"]),
 "E  ten largest good businesses (screen v4 by size)": (lambda g: g.GOOD & g.cap.notna(), ["cap"]),
 "E2 same, must also be among the 100 largest":    (lambda g: g.GOOD & (g.capr <= 100), ["cap"]),
}
print(f"\nS&P 500: {SP['g']:.1%} a year ({SP['g1']:.1%} | {SP['g2']:.1%}), worst half-year {SP['worst']:.1%}, $1 -> ${(s1 / s0):.2f}\n")
print(f"{'rule':52s} {'growth':>7s} {'1st half':>9s} {'2nd half':>9s} {'worst 6m':>9s} {'$1 ->':>7s} {'eligible':>9s} {'bought':>7s}")
OUT = {}
for k, (e, cols) in RULES.items():
    r = run(e, cols); OUT[k] = r
    print(f"{k:52s} {r['g']:7.1%} {r['g1']:9.1%} {r['g2']:9.1%} {r['worst']:9.1%} {r['fin']:7.2f} {r['nel']:9d} {len(r['first']):7d}   {'beats S&P in both halves' if r['g1'] > SP['g1'] and r['g2'] > SP['g2'] else ''}")
def basket(elig, wcol):
    v = [1.0]
    for i, D in enumerate(DATES):
        g = G[D]; x = g[elig(g).fillna(False).astype(bool) & g.cap.notna()]; x = x[[fresh(D, t) for t in x.index]]; w = x[wcol] if wcol else pd.Series(1.0, index=x.index)
        r = pd.Series({t: P[bounds[i + 1]].c.get(t, np.nan) / P[D].c[t] - 1 for t in x.index}).fillna(0); v.append(v[-1] * (1 + (w * r).sum() / w.sum()))
    return dict(g=v[-1] ** (1 / T) - 1, g1=v[iM] ** (1 / T1) - 1, g2=(v[-1] / v[iM]) ** (1 / T2) - 1, worst=min(v[i + 1] / v[i] - 1 for i in range(len(v) - 1)), fin=v[-1])
print("\nWhole baskets, re-weighted at each scan:")
for k, e, w in (("all non-financial companies, weighted by size", lambda g: g.nonfin, "cap"), ("all good businesses (screen v4), weighted by size", lambda g: g.GOOD, "cap"), ("all good businesses, equal money", lambda g: g.GOOD, None),
                ("good businesses among the 100 largest, by size", lambda g: g.GOOD & (g.capr <= 100), "cap"), ("good businesses among the 100 largest, equal money", lambda g: g.GOOD & (g.capr <= 100), None), ("the 100 largest that are NOT good businesses, by size", lambda g: ~g.GOOD & (g.capr <= 100), "cap")):
    r = basket(e, w); print(f"{k:52s} {r['g']:7.1%} {r['g1']:9.1%} {r['g2']:9.1%} {r['worst']:9.1%} {r['fin']:7.2f}   {'beats S&P in both halves' if r['g1'] > SP['g1'] and r['g2'] > SP['g2'] else ''}")
e = RULES["E  ten largest good businesses (screen v4 by size)"][0]; rs = [run(e, None, seed=i) for i in range(100)]; gg = np.array([x["g"] for x in rs])
NAMES = ["NVDA", "GOOGL", "META", "AAPL", "MSFT", "AMZN", "NFLX", "TSLA", "AVGO", "MA", "LLY", "COST", "ADBE", "ASML"]
print("\nFirst scan in the good-business list / first scan among the 100 largest good businesses / bought by E / bought by E2:")
for t in NAMES:
    f1 = next((D[:7] for D in DATES if t in G[D].index and bool(G[D].GOOD.get(t, False))), "-"); f2 = next((D[:7] for D in DATES if t in G[D].index and bool(G[D].GOOD.get(t, False)) and G[D].capr.get(t, 999) <= 100), "-")
    print(f"  {t:6s} {f1:9s} {f2:9s} {OUT['E  ten largest good businesses (screen v4 by size)']['first'].get(t, '-')[:7]:9s} {OUT['E2 same, must also be among the 100 largest']['first'].get(t, '-')[:7]:9s}")
for k in ("D  ten largest (clean), held while in top 20", "E  ten largest good businesses (screen v4 by size)", "E2 same, must also be among the 100 largest"):
    r = OUT[k]; byd = {}
    for t, D in r["first"].items(): byd.setdefault(D, []).append(t)
    print(f"\n{k}\n  purchases: " + "; ".join(f"{D[:7]}: {', '.join(v)}" for D, v in sorted(byd.items()))); print("  holdings at the end: " + ", ".join(f"{t} {w:.0%}" for w, t in r["top"]) + f" | cash {r['cashend']:.0%}")
print("\nwhy the good-business list missed some of them at a given scan (2016-03 and 2019-03):")
for D in ("2016-03-31", "2019-03-31", "2023-03-31"):
    print(" ", D[:7], {t: ("in list" if bool(G[D].GOOD.get(t, False)) else "not in list") for t in ["NVDA", "GOOGL", "META", "AAPL", "MSFT", "AMZN", "NFLX", "TSLA"] if t in G[D].index})
