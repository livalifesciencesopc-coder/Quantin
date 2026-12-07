"""Hindsight rule search, kept honest: a few one-line rules that could have been written in 2012, each run as a ten-stock portfolio with the hold rule
(sell only after failing the rule at two scans in a row; never trim; equal money into each new purchase; cash allowed). 31 Mar 2012 to 29 Dec 2023. 2024-26 not read.
Shows growth vs S&P in both halves, neighbouring settings, a random-pick baseline, and when each rule first caught the well-known winners. Mac only."""
import sys, pandas as pd, numpy as np
src = open("research/sandbox/good_business_sim.py").read().split("V = {")[0]
a = 'k = key.merge(scr[["id", "sector", "size", "sales_growth_1y"]], on="id")'; b = 'return d[["ticker", "size", "base", "GOOD", "GOODnc", "grades", "tech", "heavy", "roc25"]].drop_duplicates("ticker")'
assert a in src and b in src
src = src.replace(a, 'k = key.merge(scr[["id", "sector", "size", "sales_growth_1y", "op_margin", "price_vs_3y_high"]], on="id")')
src = src.replace(b, 'd["nonfin"] = ~fin\n    return d[d.ticker != "GOOG"][["ticker", "cik", "mcap", "base", "GOOD", "grades", "heavy", "nonfin", "sales_growth_1y", "op_margin", "price_vs_3y_high", "industry"]].drop_duplicates("ticker").drop_duplicates("cik")')
exec(src)
bounds = DATES + [END]; T = (pd.Timestamp(END) - pd.Timestamp(DATES[0])).days / 365.25; MID = "2018-03-31"; iM = DATES.index(MID); T1 = 6.0; T2 = T - 6.0
G = {}
for D in DATES:
    g = good(D).set_index("ticker"); g["score"] = g.sales_growth_1y + g.op_margin; g["capr"] = g.mcap.where(g.nonfin).rank(ascending=False); G[D] = g
P = {D: at(D) for D in bounds}
fresh = lambda D, t: (t in P[D].index) and (pd.Timestamp(D) - pd.Timestamp(P[D].dt[t])).days <= 10
def run(elig, cols, seed=None):
    cash = 1.0; H = {}; fails = {}; vals = []; first = {}; rng = np.random.default_rng(seed); nel = []
    for D in DATES:
        g = G[D]; ok = g[elig(g).fillna(False).astype(bool)]; ok = ok[[fresh(D, t) for t in ok.index]]; nel.append(len(ok))
        rank = list(ok.assign(z=rng.random(len(ok))).sort_values("z").index) if seed is not None else list(ok.sort_values(cols, ascending=False).index)
        for t in list(H):
            if not fresh(D, t): cash += H[t] * P[D].c.get(t, 0.0); H.pop(t); continue
            fails[t] = fails.get(t, 0) + 1 if t not in ok.index else 0
            if fails[t] >= 2: cash += H[t] * P[D].c[t]; H.pop(t)
        new = [t for t in rank if t not in H][: 10 - len(H)]
        if new and cash > 0:
            per = cash / len(new)
            for t in new: H[t] = per / P[D].c[t]; first.setdefault(t, D)
            cash = 0.0
        vals.append(cash + sum(u * P[D].c[t] for t, u in H.items()))
    fin = cash + sum(u * P[END].c.get(t, 0.0) for t, u in H.items()); vals.append(fin)
    top = sorted(((u * P[END].c.get(t, 0.0) / fin, t) for t, u in H.items()), reverse=True)
    return dict(g=fin ** (1 / T) - 1, g1=vals[iM] ** (1 / T1) - 1, g2=(fin / vals[iM]) ** (1 / T2) - 1, worst=min(vals[i + 1] / vals[i] - 1 for i in range(len(vals) - 1)), first=first, top=top, fin=fin, nel=int(np.mean(nel)), cashend=cash / fin)
s0, sm, s1 = spy_level(DATES[0]), spy_level(MID), spy_level(END); SP = dict(g=(s1 / s0) ** (1 / T) - 1, g1=(sm / s0) ** (1 / T1) - 1, g2=(s1 / sm) ** (1 / T2) - 1)
spv = [spy_level(D) for D in bounds]; SP["worst"] = min(spv[i + 1] / spv[i] - 1 for i in range(len(spv) - 1))
big = lambda g, x: g.base & ~g.heavy & (g.mcap >= x)
RULES = {
 "A  screen v4 (reference)":                         (lambda g: g.GOOD, ["grades", "op_margin", "mcap"]),
 "B  growth + margin >= 40, $10bn+":                 (lambda g: big(g, 1e10) & (g.score >= .40), ["score", "mcap"]),
 "B- same, threshold 30":                            (lambda g: big(g, 1e10) & (g.score >= .30), ["score", "mcap"]),
 "B+ same, threshold 50":                            (lambda g: big(g, 1e10) & (g.score >= .50), ["score", "mcap"]),
 "Bs same at 40, $2bn+":                             (lambda g: big(g, 2e9) & (g.score >= .40), ["score", "mcap"]),
 "Bl same at 40, $50bn+":                            (lambda g: big(g, 5e10) & (g.score >= .40), ["score", "mcap"]),
 "Bg growth only: sales +20%, $10bn+":               (lambda g: big(g, 1e10) & (g.sales_growth_1y >= .20), ["sales_growth_1y", "mcap"]),
 "Bm margin only: margin 25%+, $10bn+":              (lambda g: big(g, 1e10) & (g.op_margin >= .25), ["op_margin", "mcap"]),
 "C  growing giants: 50 largest, sales +10%":        (lambda g: (g.capr <= 50) & (g.sales_growth_1y >= .10), ["sales_growth_1y", "mcap"]),
 "D  ten largest, held while in the top 20":         (lambda g: g.capr <= 20, ["mcap"]),
}
print(f"31 Mar 2012 to 29 Dec 2023. Halves: Mar 2012-Mar 2018 | Mar 2018-Dec 2023. S&P 500: {SP['g']:.1%} a year ({SP['g1']:.1%} | {SP['g2']:.1%}), worst half-year {SP['worst']:.1%}, $1 -> ${(s1 / s0):.2f}\n")
print(f"{'rule':52s} {'growth':>7s} {'1st half':>9s} {'2nd half':>9s} {'worst 6m':>9s} {'$1 ->':>7s} {'eligible':>9s} {'bought':>7s}")
OUT = {}
for k, (e, cols) in RULES.items():
    r = run(e, cols); OUT[k] = r
    print(f"{k:52s} {r['g']:7.1%} {r['g1']:9.1%} {r['g2']:9.1%} {r['worst']:9.1%} {r['fin']:7.2f} {r['nel']:9d} {len(r['first']):7d}   {'beats S&P in both halves' if r['g1'] > SP['g1'] and r['g2'] > SP['g2'] else ''}")
for k in ("B  growth + margin >= 40, $10bn+", "C  growing giants: 50 largest, sales +10%"):
    e = RULES[k][0]; rs = [run(e, None, seed=i) for i in range(100)]; gg = np.array([x["g"] for x in rs])
    print(f"\nrandom ten from the eligible list instead of the top-ranked ten, {k[:2].strip()}: middle {np.median(gg):.1%} (range {gg.min():.1%} to {gg.max():.1%}); beat S&P in {(gg > SP['g']).mean():.0%} of draws; beat it in both halves in {np.mean([x['g1'] > SP['g1'] and x['g2'] > SP['g2'] for x in rs]):.0%}")
NAMES = ["NVDA", "GOOGL", "META", "AAPL", "MSFT", "AMZN", "NFLX", "TSLA", "AVGO", "MA", "LLY", "COST", "ADBE", "ASML"]
print("\nWhen each rule first caught the well-known winners (first scan eligible / first scan bought; '-' = never):")
print(f"{'':8s}" + "".join(f"{k[:2].strip():>22s}" for k in ("A ", "B ", "C ", "D ")))
for t in NAMES:
    line = f"{t:8s}"
    for k in ("A  screen v4 (reference)", "B  growth + margin >= 40, $10bn+", "C  growing giants: 50 largest, sales +10%", "D  ten largest, held while in the top 20"):
        e = RULES[k][0]; el = next((D[:7] for D in DATES if t in G[D].index and bool(e(G[D]).fillna(False).get(t, False))), "-"); line += f"{el + ' / ' + OUT[k]['first'].get(t, '-')[:7]:>22s}"
    print(line)
for k in ("B  growth + margin >= 40, $10bn+", "C  growing giants: 50 largest, sales +10%", "D  ten largest, held while in the top 20"):
    r = OUT[k]; byd = {}
    for t, D in r["first"].items(): byd.setdefault(D, []).append(t)
    print(f"\n{k}\n  purchases: " + "; ".join(f"{D[:7]}: {', '.join(v)}" for D, v in sorted(byd.items())))
    print("  holdings at the end: " + ", ".join(f"{t} {w:.0%}" for w, t in r["top"]) + f" | cash {r['cashend']:.0%}")
