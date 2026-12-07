"""The hunting sleeve as a real portfolio, and blended with core v5. 2012-2023 only; 2024-26 not read. Mac only.
Sleeve rule (fixed from the earlier pattern test, not tuned here): non-financial, not biotech, share price 40%+ below its 3-year high, sales up 20%+ in the last year, more cash than debt.
Each half-yearly check: equal stakes in every company newly meeting the rule. Each stake is held 5 years (or to the end of 2023), whatever happens, then sold."""
exec(open("research/sandbox/core_v5_base.py").read())
W, _ = core_weights(); Vc = path(W)
def cands(D):
    g = G[D]; ok = g[(g.nonfin & ~g.biotech & (g.price_vs_3y_high <= -.4) & (g.sales_growth_1y >= .2) & (g.net_cash_pct_of_mcap > 0)).fillna(False)]; return [t for t in ok.index if fresh(D, t)]
C = {D: cands(D) for D in DATES}; yr = lambda D: (pd.Timestamp(D) - pd.Timestamp(DATES[0])).days / 365.25
def irr(flows):
    lo, hi = -.9, 2.0
    for _ in range(90):
        mid = (lo + hi) / 2; v = sum(x / (1 + mid) ** t for t, x in flows); lo, hi = (mid, hi) if v > 0 else (lo, mid)
    return mid
def tickets(hold):
    held = {}; rows = []
    for i, D in enumerate(DATES):
        for t in list(held):
            if i - held[t] >= hold: held.pop(t)
        for t in C[D]:
            if t in held: continue
            held[t] = i; j = min(i + hold, len(DATES)); Dx = bounds[j]; m = P[Dx].c.get(t, np.nan) / P[D].c[t]; rows.append(dict(d=D, t=t, n=None, out=Dx, mult=(0.0 if pd.isna(m) else m), sp=spy_level(Dx) / spy_level(D), name=G[D].co_name.get(t, ""), mcap=G[D].mcap.get(t), yrs=yr(Dx) - yr(D)))
    X = pd.DataFrame(rows); X["n"] = X.groupby("d").t.transform("size"); X["stake"] = 1 / X.n; return X
for hold, lab in ((10, "each stake held 5 years"), (99, "never sold")):
    X = tickets(hold); fl = [(yr(r.d), -r.stake) for r in X.itertuples()] + [(yr(r.out), r.stake * r.mult) for r in X.itertuples()]; fs = [(yr(r.d), -r.stake) for r in X.itertuples()] + [(yr(r.out), r.stake * r.sp) for r in X.itertuples()]
    prof = (X.stake * (X.mult - 1)); top = prof.sort_values(ascending=False)
    print(f"\nSLEEVE, {lab}: {len(X)} stakes in {X.t.nunique()} companies over {X.d.nunique()} checks (per check: median {int(X.groupby('d').size().median())}, min {X.groupby('d').size().min()}, max {X.groupby('d').size().max()})")
    print(f"  return on the money {irr(fl):.1%} a year; the same money in the S&P over the same windows {irr(fs):.1%}")
    print(f"  per stake: typical result {X.mult.median():.2f}x (S&P {X.sp.median():.2f}x) | lost half or more {(X.mult <= .5).mean():.0%} | lost money {(X.mult < 1).mean():.0%} | beat the S&P {(X.mult > X.sp).mean():.0%} | 3x+ {(X.mult >= 3).mean():.0%} | 10x+ {(X.mult >= 10).mean():.0%}")
    print(f"  profit: total {prof.sum():.1f} on {X.stake.sum():.0f} put in; the best 5 stakes made {top.head(5).sum():.1f}, the best 10 made {top.head(10).sum():.1f}; without the best 5 the return is {irr([(yr(r.d), -r.stake) for r in X.drop(top.head(5).index).itertuples()] + [(yr(r.out), r.stake * r.mult) for r in X.drop(top.head(5).index).itertuples()]):.1%}")
    print("  best 10: " + ", ".join(f"{X.t[i]} {X.d[i][:7]} {X.mult[i]:.1f}x" for i in top.head(10).index)); print("  worst 5: " + ", ".join(f"{X.t[i]} {X.d[i][:7]} {X.mult[i]:.2f}x" for i in top.tail(5).index))
    for nm, sel in (("bought 2012-2015", X.d < "2016"), ("bought 2016-2018", (X.d >= "2016") & (X.d < "2019")), ("bought 2019-2023", X.d >= "2019"), ("worth under $1bn", X.mcap < 1e9), ("worth $1bn+", X.mcap >= 1e9)):
        Z = X[sel]; print(f"    {nm:18s} {len(Z):4d} stakes | return {irr([(yr(r.d), -r.stake) for r in Z.itertuples()] + [(yr(r.out), r.stake * r.mult) for r in Z.itertuples()]):6.1%} vs S&P {irr([(yr(r.d), -r.stake) for r in Z.itertuples()] + [(yr(r.out), r.stake * r.sp) for r in Z.itertuples()]):6.1%} | lost half {(Z.mult <= .5).mean():.0%} | 3x+ {(Z.mult >= 3).mean():.0%}")
def fund(x, hold=10):
    units = 0.0; pos = []; vals = []; rets = []; prev = None
    for i, D in enumerate(DATES):
        val = lambda: units * Vc[i] + sum(p["sh"] * P[D].c.get(p["t"], 0.0) for p in pos)
        if prev is not None: rets.append(val() / prev - 1)
        for p in list(pos):
            if i - p["i"] >= hold or not fresh(D, p["t"]): units += p["sh"] * P[D].c.get(p["t"], 0.0) / Vc[i]; pos.remove(p)
        new = [t for t in C[D] if t not in {p["t"] for p in pos}]; sm = x if new else 0.0; units += (1 - sm) / Vc[i]
        for t in new: pos.append(dict(t=t, i=i, sh=sm / len(new) / P[D].c[t]))
        prev = val()
    end = units * Vc[-1] + sum(p["sh"] * P[END].c.get(p["t"], 0.0) for p in pos); rets.append(end / prev - 1)
    return irr([(yr(D), -1.0) for D in DATES] + [(T, end)]), end, min(rets), np.std(rets) * np.sqrt(2)
sp_end = sum(spy_level(END) / spy_level(D) for D in DATES)
print(f"\nBLENDED FUND, equal deposits at each of the {len(DATES)} checks (sleeve stakes held 5 years, proceeds go back into the core):")
print(f"  S&P 500, same deposits: return on the money {irr([(yr(D), -1.0) for D in DATES] + [(T, sp_end)]):.1%}, 24 put in -> {sp_end:.1f}")
for x in (0, .1, .2, .3, .5, 1.0):
    r, end, worst, vol = fund(x); print(f"  sleeve {x:4.0%}: return on the money {r:.1%} a year | 24 put in -> {end:.1f} | worst half-year {worst:.1%} | swings (yearly) {vol:.0%}")
