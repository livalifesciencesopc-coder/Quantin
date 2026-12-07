import pickle, numpy as np, pandas as pd
exec(open("research/sandbox/core_v6_sweep.py").read().split('if __name__ == "__main__":')[0])
R = pd.concat([pd.read_pickle(f"/tmp/core_v6_sweep_{p}.pkl") for p in (0, 1)], ignore_index=True); R.round(4).to_csv("data/sandbox/core_v6_sweep.csv", index=False)
PAR = ["roc", "years", "strictness", "cash_rule", "debt_x", "excl_heavy", "largest", "weights", "sell_after", "gamble"]; pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
R["both"] = (R.g1 > SP["g1"]) & (R.g2 > SP["g2"]); f = lambda x: f"{x:.1%}"
print(f"{len(R):,} versions. S&P 500: {SP['g']:.1%} ({SP['g1']:.1%} | {SP['g2']:.1%}).")
print(f"growth a year: lowest {R.g.min():.1%}, middle {R.g.median():.1%}, highest {R.g.max():.1%} | beat the S&P over the full period: {(R.g > SP['g']).mean():.0%} | beat it in both halves: {R.both.mean():.0%} | average holdings: middle {R.holdings.median():.0f}")
show = lambda d: print(d[PAR + ["g", "g1", "g2", "worst", "holdings"]].assign(g=d.g.map(f), g1=d.g1.map(f), g2=d.g2.map(f), worst=d.worst.map(f), holdings=d.holdings.round(0).astype(int)).to_string(index=False))
print("\nTOP 10 BY RETURN, any number of holdings:"); show(R.nlargest(10, "g"))
print("\nTOP 10 BY RETURN, at least 20 holdings on average:"); show(R[R.holdings >= 20].nlargest(10, "g"))
print("\nTOP 10 BY RETURN among versions that beat the S&P in both halves, 20+ holdings:"); show(R[(R.holdings >= 20) & R.both].nlargest(10, "g"))
cur = dict(roc=.15, years=4, strictness="every year", cash_rule=True, debt_x=3, excl_heavy=True, largest=100, weights="size", sell_after=2, gamble=False)
def pick(**kw): m = np.ones(len(R), bool); [m.__iand__((R[k] == v).values) for k, v in kw.items()]; return R[m]
c = pick(**cur); print("\nCURRENT RULE (core v5):"); show(c); print(f"  rank by return: better than {(R.g < c.g.iloc[0]).mean():.0%} of all versions"); print("  same with the investment-gamble rule on:"); show(pick(**{**cur, "gamble": True}))
print("\nWHAT EACH SETTING DOES ON AVERAGE (average over all versions with that setting): growth | first half | second half | share beating S&P in both halves | holdings")
for p in PAR:
    x = R.groupby(p).agg(g=("g", "mean"), g1=("g1", "mean"), g2=("g2", "mean"), both=("both", "mean"), hold=("holdings", "mean")); print(f"  {p}: " + " ; ".join(f"{k}: {v.g:.1%} | {v.g1:.1%} | {v.g2:.1%} | {v.both:.0%} | {v.hold:.0f}" for k, v in x.iterrows()))
print("\nDOES PICKING THE BEST WORK? (choose on the first half, see what the second half did)")
print(f"  link between first-half and second-half return across versions (rank correlation): {R.g1.rank().corr(R.g2.rank()):.2f}")
b1 = R.nlargest(1, "g1").iloc[0]; print(f"  the single best version in 2012-18 made {b1.g1:.1%} then; in 2018-23 it made {b1.g2:.1%}, better than {(R.g2 < b1.g2).mean():.0%} of versions (S&P {SP['g2']:.1%})")
for q in (.01, .10):
    t = R[R.g1 >= R.g1.quantile(1 - q)]; print(f"  top {q:.0%} in 2012-18: average {t.g1.mean():.1%} then, {t.g2.mean():.1%} in 2018-23 (all versions averaged {R.g2.mean():.1%}); {(t.g2 > SP['g2']).mean():.0%} beat the S&P in 2018-23")
b2 = R.nlargest(1, "g2").iloc[0]; print(f"  the single best version in 2018-23 made {b2.g2:.1%} then; in 2012-18 it made {b2.g1:.1%} (S&P {SP['g1']:.1%})")
def neigh(row):
    vals = {p: sorted(R[p].unique(), key=str) for p in PAR}; out = []
    for p in PAR:
        for v in vals[p]:
            if v != row[p]: out.append(pick(**{**{q: row[q] for q in PAR}, p: v}).g.iloc[0])
    return np.mean(out), np.min(out), np.mean(np.array(out) > SP["g"])
print("\nHOW FRAGILE IS EACH CANDIDATE? (change one setting at a time: average, worst, share of neighbours still beating the S&P)")
cands = {"best by return (any holdings)": R.nlargest(1, "g").iloc[0], "best by return, 20+ holdings": R[R.holdings >= 20].nlargest(1, "g").iloc[0], "best both-halves, 20+ holdings": R[(R.holdings >= 20) & R.both].nlargest(1, "g").iloc[0], "current rule": c.iloc[0], "current + gamble rule": pick(**{**cur, "gamble": True}).iloc[0]}
for k, row in cands.items(): a, b, s = neigh(row); print(f"  {k:32s} itself {row.g:.1%} | neighbours average {a:.1%}, worst {b:.1%}, {s:.0%} beat the S&P")
pickle.dump({k: {p: (v[p].item() if hasattr(v[p], 'item') else v[p]) for p in PAR} for k, v in cands.items()}, open("/tmp/core_v6_cands.pkl", "wb"))
