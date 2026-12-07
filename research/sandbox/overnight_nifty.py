"""Overnight effect on the Nifty: index vs the NIFTYBEES ETF (the thing you can actually trade), year by year, and cost break-even. Mac only."""
import pandas as pd, numpy as np
d=pd.read_csv("data/reference/nifty.csv",header=[0,1],index_col=0); d.index=pd.to_datetime(d.index,errors="coerce"); d=d[d.index.notna()]
def get(t):
    s=pd.DataFrame({k:pd.to_numeric(d[(k.capitalize(),t)],errors="coerce") for k in ("close","open","volume")}).dropna(); s.columns=["c","o","v"]; return s[(s.o>0)&(s.c>0)]
for t in ("^NSEI","NIFTYBEES.NS"):
    s=get(t); s=s[s.index>="2008-09-01"]
    if t!="^NSEI": s=s[s.v>0]
    ov=(s.o/s.c.shift()-1).dropna(); da=(s.c/s.o-1); yrs=(s.index[-1]-s.index[0]).days/365.25
    gross=(1+ov).prod()**(1/yrs)-1; hold=(s.c.iloc[-1]/s.c.iloc[0])**(1/yrs)-1; n=len(ov)/yrs
    print(f"\n{t}: {s.index[0].date()} to {s.index[-1].date()}, {len(s)} days | just holding {hold:.1%} a year | overnight only, no cost {gross:.1%} | daytime only {(1+da).prod()**(1/yrs)-1:.1%}")
    for bp in (1,2,3,4,5,8):
        net=(1+ov-2*bp/1e4).prod()**(1/yrs)-1; print(f"   cost {bp} bp a side: {net:6.1%} a year")
    be=next((bp/10 for bp in range(0,200) if (1+ov-2*bp/1e5).prod()**(1/yrs)-1 < hold), None); print(f"   break-even vs just holding: about {be:.1f} bp a side")
    yo=(1+ov).groupby(ov.index.year).prod()-1; yd=(1+da).groupby(da.index.year).prod()-1; yh=s.c.groupby(s.index.year).last().pct_change()
    print("   by year, overnight (no cost) / daytime / just holding: "+" ".join(f"{y}:{yo[y]:+.0%}/{yd[y]:+.0%}/{yh.get(y,np.nan):+.0%}" for y in yo.index))
    if t!="^NSEI": print(f"   median daily traded value: about Rs {np.median(s.v*s.c)/1e7:.0f} crore")
