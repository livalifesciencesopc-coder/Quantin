"""Which companies the investment-gamble rule kept: holdings the plain rule sold (or would have) that the gamble rule held on to, and how they did while kept. 2012-2023. Mac only."""
import duckdb
exec(open("research/sandbox/core_v6_sweep.py").read().split('if __name__ == "__main__":')[0])
with np.errstate(invalid="ignore"): DEBT[2] = A["netdebt"] <= 2 * A["ebit"]
nm = duckdb.connect().execute("SELECT ticker, name FROM 'data/sharadar/tickers.parquet' WHERE \"table\"='SEP' QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY isdelisted, lastpricedate DESC)=1").df().set_index("ticker").name
def members(c, gamble):
    good = B["base"] & rocpass(c["roc"], c["years"], c["strictness"]) & CASH[c["cash_rule"]] & DEBT[c["debt_x"]] & HEAVY[c["excl_heavy"]]; gam = (GROW & DEBT[c["debt_x"]] & B["base"]) if gamble else None
    V, nh, log = sim(good, UNI[c["largest"]], True, c["sell_after"], gam, trace=True); return [l[2] > 0 for l in log], [l[2] for l in log], good, V
for name, c in (("VERSION 2 (15%, 4 years, sell after 2 failed checks)", dict(roc=.15, years=4, strictness="every year", cash_rule=True, debt_x=3, excl_heavy=True, largest=100, sell_after=2)),
                ("VERSION 4 (30%, 5 years, sell after 4 failed checks)", dict(roc=.30, years=5, strictness="every year", cash_rule=False, debt_x=2, excl_heavy=True, largest=100, sell_after=4))):
    M1, W1, good, V1 = members(c, True); M0, W0, _, V0 = members(c, False); rows = []
    extra = np.array([M1[i] & ~M0[i] for i in range(n)])   # held only because of the gamble rule
    for j in np.flatnonzero(extra.any(0)):
        idx = np.flatnonzero(extra[:, j]); stock = np.prod(1 + ret[idx, j]); sp = np.prod([spv[i + 1] / spv[i] for i in idx]); wavg = np.mean([W1[i][j] for i in idx])
        back = bool(good[idx[-1] + 1:, j].any()) if idx[-1] + 1 < n else False; still = bool(M1[-1][j])
        rows.append(dict(t=TK[j], name=str(nm.get(TK[j], ""))[:28], first=DATES[idx[0]][:7], last=DATES[idx[-1]][:7], checks=len(idx), stock=stock - 1, sp=sp - 1, w=wavg, passed_again=back, held_at_end=still, gain=wavg * (stock - sp)))
    X = pd.DataFrame(rows).sort_values("gain", ascending=False)
    print(f"\n{name}: with the gamble rule {V1[-1] ** (1 / T) - 1:.1%} a year, without {V0[-1] ** (1 / T) - 1:.1%}")
    print(f"  {len(X)} companies were kept at some point only because of the gamble rule | while kept, {int((X.stock > X.sp).sum())} beat the S&P and {int((X.stock <= X.sp).sum())} did not | {int(X.passed_again.sum())} later passed the full screen again")
    print("  company                        kept from-to    checks  return while kept   S&P same time   avg weight  passed again later")
    for r in X.itertuples(): print(f"  {r.t:6s} {r.name:28s} {r.first} to {r.last} {r.checks:6d} {r.stock:14.0%} {r.sp:14.0%} {r.w:12.1%}   {'yes' if r.passed_again else 'no'}{' (still held at end)' if r.held_at_end else ''}")
    # companies the gamble rule did NOT save: failed and sold even with it on
    sold = []
    for i in range(1, n):
        for j in np.flatnonzero(M1[i - 1] & ~M1[i] & present[i]): sold.append((DATES[i][:7], TK[j]))
    print(f"  sold even with the gamble rule on ({len(sold)}): " + ", ".join(f"{t} {d}" for d, t in sold)[:900])
