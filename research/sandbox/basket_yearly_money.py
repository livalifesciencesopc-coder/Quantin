"""The size-weighted basket (good businesses among the 100 largest; sold only after failing the screen twice) with $1m added every 31 March, 2012 to 2023 ($12m in all).
New money is spread across the whole basket at its size weights. Compared with the same deposits into the S&P 500. Ends 29 Dec 2023; 2024-26 not read. Mac only."""
exec(open("research/sandbox/basket_sell_rules.py").read().split("def sim(")[0])
def irr(flows):   # flows: list of (years from start, amount); negative = money in
    lo, hi = -.5, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2; v = sum(a / (1 + mid) ** t for t, a in flows); lo, hi = (mid, hi) if v > 0 else (lo, mid)
    return mid
yr = lambda D: (pd.Timestamp(D) - pd.Timestamp(DATES[0])).days / 365.25
M = set(); fails = {}; V = 0.0; S = 0.0; put = 0.0; flows = []; hprev = {}; stat = {}; rows = []
for i, D in enumerate(DATES):
    g = G[D]
    if D[5:7] == "03": V += 1e6; S += 1e6; put += 1e6; flows.append((yr(D), -1e6))
    enter = {t for t in g.index[(g.GOOD & (g.capr <= 100)).fillna(False)] if fresh(D, t)}; keep = set()
    for t in M:
        if not fresh(D, t) or t not in g.index: continue
        fails[t] = fails.get(t, 0) + 1 if not bool(g.GOOD.get(t, False)) else 0
        if fails[t] < 2: keep.add(t)
    M = keep | enter; cap = pd.Series({t: (g.cap.get(t) if pd.notna(g.cap.get(t)) else g.mcap.get(t)) for t in M}); w = cap / cap.sum()
    r = pd.Series({t: P[bounds[i + 1]].c.get(t, np.nan) / P[D].c[t] - 1 for t in M}).fillna(0.0)
    for t in set(M) | set(hprev):
        h = w.get(t, 0.0) * V; tr = h - hprev.get(t, 0.0); s = stat.setdefault(t, dict(bought=0.0, sold=0.0, profit=0.0, first=None, end=0.0))
        if tr > 0: s["bought"] += tr; s["first"] = s["first"] or D[:7]
        else: s["sold"] += -tr
        s["profit"] += h * r.get(t, 0.0)
    hprev = {t: w[t] * V * (1 + r[t]) for t in M}; V = sum(hprev.values()); S *= spy_level(bounds[i + 1]) / spy_level(D); rows.append((D[:7], put, V, S))
for t in hprev: stat[t]["end"] = hprev[t]
TT = yr(END); print(f"$1m every 31 March, 2012-2023: ${put / 1e6:.0f}m put in")
print(f"  basket: ${V / 1e6:.1f}m at end of 2023, profit ${(V - put) / 1e6:.1f}m, return on the money {irr(flows + [(TT, V)]):.1%} a year")
print(f"  S&P 500, same deposits: ${S / 1e6:.1f}m, profit ${(S - put) / 1e6:.1f}m, return on the money {irr(flows + [(TT, S)]):.1%} a year")
print("  year by year (after that March's deposit and six months): " + " | ".join(f"{a[:4]} put ${b / 1e6:.0f}m, basket ${c / 1e6:.1f}m, S&P ${d / 1e6:.1f}m" for a, b, c, d in rows if a[5:] == "09"))
tot = V - put; s = pd.DataFrame(stat).T; s["net_in"] = s.bought - s.sold
print("\ncompany   first bought   total bought   sold along the way   held at end     profit   share of profit")
for t in ["NVDA", "AAPL", "MSFT", "GOOGL", "META", "AMZN", "MA", "LLY", "COST", "ADBE"]:
    if t in s.index: x = s.loc[t]; print(f"{t:8s} {str(x['first']):>10s} {x.bought:14,.0f} {x.sold:18,.0f} {x.end:14,.0f} {x.profit:12,.0f} {x.profit / tot:10.1%}")
print("\nten biggest profits:", ", ".join(f"{t} ${v / 1e6:.2f}m" for t, v in s.profit.astype(float).nlargest(10).items())); print("five biggest losses:", ", ".join(f"{t} ${v / 1e6:.2f}m" for t, v in s.profit.astype(float).nsmallest(5).items()))
print("holdings at end:", ", ".join(f"{t} ${v / 1e6:.2f}m" for t, v in sorted(hprev.items(), key=lambda kv: -kv[1])[:12]), f"... {len(hprev)} in all")
