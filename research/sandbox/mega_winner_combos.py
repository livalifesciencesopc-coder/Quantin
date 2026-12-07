"""Combinations of the traits that ran ahead of big winners, and case rows for the named winners. Mac only."""
import tempfile, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_mega.pkl")
nc = df.net_cash_pct_of_mcap > 0; tech = df.sector == "Technology"; loss = df.ebit <= 0; prof = df.ebit > 0; notlarge = df["size"] != "large"
bio = df.industry.fillna("").str.contains("Biotech"); heavy = df.sector.isin(["Energy", "Basic Materials", "Utilities"])
C = {
 "everything": df.rid >= 0,
 "A fast growth 20%+, more cash than debt": (df.g1 >= .2) & nc,
 "B same, technology": (df.g1 >= .2) & nc & tech,
 "C same, not technology, not biotech": (df.g1 >= .2) & nc & ~tech & ~bio,
 "D growth 40%+, small or mid, more cash than debt": (df.g1 >= .4) & nc & notlarge,
 "E loss-making, growth 20%+, losses narrowing, net cash": loss & (df.g1 >= .2) & (df.mar >= df.mar1 + .05) & nc,
 "F loss-making, growth 20%+, NOT biotech": loss & (df.g1 >= .2) & ~bio,
 "G loss-making biotech": loss & bio,
 "H profitable, growth 20%+ for 3 yrs, return on capital 15%+": prof & (df.cagr3 >= .2) & (df.roic >= .15),
 "I profitable, growth 20%+, margin up 3pts+": prof & (df.g1 >= .2) & (df.mar >= df.mar1 + .03),
 "J technology, growth 20%+": tech & (df.g1 >= .2),
 "K technology, growth 20%+, price 40%+ below 3-yr high": tech & (df.g1 >= .2) & (df.price_vs_3y_high <= -.4),
 "L growth 20%+, industry top third by growth, net cash": (df.g1 >= .2) & (df.ind_g_r >= 2 / 3) & nc,
 "M growth 20%+, debt over 3x profit": (df.g1 >= .2) & (df.net_debt_to_normal_op_income >= 3),
 "N good business (four musts) + growth 20%+": df.GOOD & (df.g1 >= .2),
 "O good business + technology": df.GOOD & tech,
}
print(f"{'':58s} | 2012-15: n/scan  BIG   LOST  typical  average | 2016-18: n/scan  BIG   LOST  typical  average")
for k, m in C.items():
    out = f"{k:58s} |"
    for s in "DV":
        y = df[m.fillna(False) & (df.set == s)]; n = df[df.set == s].q.nunique()
        out += f" {len(y)/n:13.0f} {y.win.mean():5.1%} {y.dis.mean():5.1%} {y.rel5.median():7.2f} {y.rel5.clip(upper=30).mean():8.2f} |" if len(y) >= 60 else " (too few)" + " " * 36 + "|"
    print(out)
print("\ncase rows: each named winner at the scan that started its best 5 years (traits known that day)")
names = ["NVDA","TSLA","AMD","BLDR","AXON","MPWR","FICO","SAIA","DXCM","HZNP","ENPH","CELH","NFLX","MELI","LLY","TTD","ANET","SHOP","PAYC","ALGN","LULU","ODFL","CDNS","LRCX","AMZN","MSFT","AAPL","GOOGL","META"]
print(f"{'':6s} scan     5yr   size  profit? sales g  prev g  margin  marg-1y  ROC    1y price  vs 3y high  net cash  price/profit  good?  industry")
for t in names:
    y = df[df.ticker == t]
    if y.empty: print(f"{t:6s} not in the 2012-18 scans (too small, not listed, or missing)"); continue
    r = y.sort_values("mult5", ascending=False).iloc[0]; f = lambda v, p=True: ("  n/a" if pd.isna(v) else (f"{v:5.0%}" if p else f"{v:5.1f}"))
    print(f"{t:6s} {str(r.d)[:7]} {r.mult5:5.1f}x {r['size']:5s} {'yes' if r.ebit > 0 else 'NO ':3s}     {f(r.g1)}  {f(r.g1p)}  {f(r.mar)}   {f(r.mar1)}  {f(r.roic)}   {f(r.price_change_1y)}     {f(r.price_vs_3y_high)}     {'yes' if r.net_cash_pct_of_mcap > 0 else 'no ':3s}      {f(r.ev_to_normal_op_income, False)}     {'yes' if r.GOOD else 'no '}   {str(r.industry)[:28]}")
