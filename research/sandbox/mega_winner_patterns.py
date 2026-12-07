"""What did the biggest winners look like BEFORE they rose, and how often did the same look lead nowhere?
Unit: company x scan (Mar/Sep 2012-2018), all non-financial companies incl. unprofitable and biotech. Outcome over the next 5 years.
BIG = ended 3x ahead of the S&P 500; LOST = share price ended below half. For each trait: how common it is, the chance of BIG given the trait
(vs the base chance), and the chance of LOST given the trait. Two periods. Mac only (contains the future)."""
import tempfile, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_good.pkl"); df = df[df.rel5.notna()].copy()
df["mega"] = df.mult5 >= 10
gp = lambda c: df[c] if c in df else np.nan
T = {
 "small company": df["size"] == "small", "mid-size company": df["size"] == "mid", "large company": df["size"] == "large",
 "not yet profitable": df.ebit <= 0, "profitable": df.ebit > 0,
 "just turned profitable (loss last year)": (df.ebit > 0) & (df.ebit1 <= 0),
 "loss-making, sales growing 20%+": (df.ebit <= 0) & (df.g1 >= .20),
 "loss-making, margin improving 5pts+": (df.ebit <= 0) & (df.mar >= df.mar1 + .05),
 "sales growing 20%+": df.g1 >= .20, "sales growing 40%+": df.g1 >= .40, "sales shrinking": df.g1 < 0,
 "sales growth speeding up 10pts+": df.g1 >= df.g1p + .10,
 "sales grew 20%+ a year for 3 years": df.cagr3 >= .20,
 "profitable, margin up 3pts+ on last year": (df.ebit > 0) & (df.mar >= df.mar1 + .03),
 "profitable, margin up 5pts+ on 3 yrs ago": (df.ebit > 0) & (df.mar >= df.mar3 + .05),
 "growth 15%+ AND margin up 3pts+": (df.g1 >= .15) & (df.mar >= df.mar1 + .03) & (df.ebit > 0),
 "extra sales turn 30%+ into profit (3 yrs)": df.incm >= .30,
 "return on capital 15%+": df.roic >= .15, "return on capital 25%+ for 4 yrs": (df.roic >= .25) & (df.r1 >= .25) & (df.r2 >= .25) & (df.r3 >= .25),
 "return on capital rising 5pts+ on last year": df.roic >= df.r1 + .05,
 "good business (four musts)": df.GOOD,
 "more cash than debt": df.net_cash_pct_of_mcap > 0, "debt over 3x normal profit": df.net_debt_to_normal_op_income >= 3,
 "share count up 10%+ in 3 yrs": df.sh3c >= .10, "share count down 5%+ in 3 yrs": df.sh3c <= -.05,
 "price up 50%+ in the past year": df.price_change_1y >= .5, "price down 20%+ in the past year": df.price_change_1y <= -.2,
 "price doubled or more in 3 yrs": df.mom36 >= 1.0, "price 40%+ below its 3-yr high": df.price_vs_3y_high <= -.4, "price within 10% of 3-yr high": df.price_vs_3y_high >= -.1,
 "price 30x+ normal profit": df.ev_to_normal_op_income >= 30, "price under 10x normal profit": (df.ev_to_normal_op_income > 0) & (df.ev_to_normal_op_income <= 10),
 "industry in top third by sales growth": df.ind_g_r >= 2 / 3,
 "technology": df.sector == "Technology", "healthcare (incl. biotech)": df.sector == "Healthcare", "consumer": df.sector.isin(["Consumer Cyclical", "Consumer Defensive"]), "industrial": df.sector == "Industrials", "energy, materials, utilities": df.sector.isin(["Energy", "Basic Materials", "Utilities"]),
}
base = {s: (df[df.set == s].win.mean(), df[df.set == s].dis.mean(), df[df.set == s].mega.mean()) for s in "DV"}
print(f"rows {len(df)}; base chance of BIG: {base['D'][0]:.1%} / {base['V'][0]:.1%}; of LOST: {base['D'][1]:.1%} / {base['V'][1]:.1%}; of 10x in 5 yrs: {base['D'][2]:.2%} / {base['V'][2]:.2%}; BIG rows {int(df.win.sum())}, 10x rows {int(df.mega.sum())}, 10x companies {df[df.mega].cik.nunique()}")
print(f"{'trait at the scan':44s} | how common | chance BIG (x base)        | chance LOST          | share of all BIG winners with it | verdict")
out = []
for k, m in T.items():
    m = m.fillna(False); r = [k]; mult = []; lost = []
    for s in "DV":
        y = df[m & (df.set == s)]; a = df[df.set == s]
        if len(y) < 60: r += [None] * 4; continue
        r += [len(y) / len(a), y.win.mean(), y.dis.mean(), (m & df.win & (df.set == s)).sum() / max(1, (df.win & (df.set == s)).sum())]; mult.append(y.win.mean() / base[s][0]); lost.append(y.dis.mean() / base[s][1])
    if None in r: continue
    v = "MORE big winners, fewer lost" if min(mult) >= 1.3 and max(lost) <= 1.0 else "more big winners, but more lost too" if min(mult) >= 1.3 else "fewer big winners" if max(mult) <= 0.75 else "safer only" if max(lost) <= 0.7 else "-"
    out.append((min(mult), f"{k:44s} | {r[1]:4.0%} / {r[5]:4.0%} | {r[2]:5.1%} ({mult[0]:.1f}x) / {r[6]:5.1%} ({mult[1]:.1f}x) | {r[3]:5.1%} / {r[7]:5.1%} | {r[4]:4.0%} / {r[8]:4.0%} | {v}"))
for _, l in sorted(out, reverse=True): print(l)
df.to_pickle(f"{tempfile.gettempdir()}/wp_mega.pkl")
